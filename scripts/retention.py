"""
Retention agent — pulls the REAL Shorts ranking signal: average view duration
and average view percentage per video, via the YouTube Analytics API.

Views (what analytics.py pulls from the Data API) is a lagging, weak signal.
The algorithm promotes Shorts on RETENTION — how much of each video people
actually watch. This agent surfaces that so content can be optimised for what
the algorithm rewards, not just raw views.

Writes data/retention.csv:  pulled_on, video_id, views, avg_view_seconds, avg_view_pct, engaged_views

IMPORTANT — one-time setup: the Analytics API needs the extra OAuth scope
    https://www.googleapis.com/auth/yt-analytics.readonly
which older refresh tokens do NOT have. If you see a 403 / insufficient scope
below, re-run  python src/auth_setup.py  (it now requests that scope) and update
YOUTUBE_REFRESH_TOKEN. Until then this exits cleanly and changes nothing.
"""
import csv
import datetime
import os
import sys
from pathlib import Path

TOKEN_URI = "https://oauth2.googleapis.com/token"
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "retention.csv"
FIELDS = ["pulled_on", "video_id", "views", "avg_view_seconds", "avg_view_pct", "engaged_views"]
METRICS = "views,averageViewDuration,averageViewPercentage,engagedViews"
BATCH = 100

SCOPES = [
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]


def _analytics_service():
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    creds = Credentials(
        token=None,
        refresh_token=os.environ["YOUTUBE_REFRESH_TOKEN"],
        token_uri=TOKEN_URI,
        client_id=os.environ["YOUTUBE_CLIENT_ID"],
        client_secret=os.environ["YOUTUBE_CLIENT_SECRET"],
        scopes=SCOPES,
    )
    return build("youtubeAnalytics", "v2", credentials=creds, cache_discovery=False)


def known_ids() -> list[str]:
    """Every video this channel has posted, newest first (posts.csv, then analytics.csv)."""
    ids: dict = {}
    for name in ("posts.csv", "analytics.csv"):
        path = ROOT / "data" / name
        if path.exists():
            with open(path, newline="", encoding="utf-8") as f:
                for r in reversed(list(csv.DictReader(f))):
                    v = (r.get("video_id") or "").strip()
                    if v:
                        ids.setdefault(v)
    return list(ids)


def fetch_retention(ids: list[str] | None = None) -> list[dict]:
    """Query per-video retention and who stayed past the first seconds (YouTube's engaged
    views; a view counts from the first frame). Returns [] (and prints guidance) on any
    error, so this can run in the pipeline without ever breaking a build.

    Asked by id, every Short, in batches. Until 2026-12-30 it asked for the 200 most viewed
    videos; past 200 uploads the newest ones never made that list, and none of the 45 Shorts
    from Dec 16 to 30 had any watch data for the crew to read."""
    ids = known_ids() if ids is None else ids
    got: list = []
    try:
        ya = _analytics_service()
        today = datetime.date.today().isoformat()
        for i in range(0, len(ids), BATCH):
            got += ya.reports().query(
                ids="channel==MINE",
                startDate="2020-01-01",
                endDate=today,
                metrics=METRICS,
                dimensions="video",
                filters="video==" + ",".join(ids[i:i + BATCH]),
            ).execute().get("rows", [])
    except Exception as e:
        msg = str(e)
        low = msg.lower()
        # Same 403, two different fixes — name the right one in the log.
        if "accessnotconfigured" in low or "has not been used" in low or "is disabled" in low:
            print(
                "[retention] CAUSE=API_DISABLED — the 'YouTube Analytics API' is "
                "not enabled in Google Cloud Console (note: the 'YouTube Reporting "
                "API' is a different product). Enable: APIs & Services > Library > "
                "'YouTube Analytics API' > Enable. Skipping for now.",
                file=sys.stderr,
            )
        elif "insufficient" in low or "scope" in low or "invalid_scope" in low:
            print(
                "[retention] CAUSE=TOKEN_SCOPE — the refresh token lacks "
                "yt-analytics.readonly. Run 'git pull' FIRST (an old auth_setup.py "
                "does not request the scope), then re-run 'python src/auth_setup.py' "
                "and update YOUTUBE_REFRESH_TOKEN. Skipping for now.",
                file=sys.stderr,
            )
        else:
            print(f"[retention] pull failed ({msg[:300]}); skipping.", file=sys.stderr)
        return []

    rows = []
    for vid, views, avg_sec, avg_pct, engaged in sorted(got, key=lambda r: -int(r[1] or 0)):
        rows.append({
            "video_id": vid,
            "views": int(views or 0),
            "avg_view_seconds": round(float(avg_sec or 0), 1),
            "avg_view_pct": round(float(avg_pct or 0), 1),
            "engaged_views": int(engaged or 0),
        })
    return rows


def write_rows(rows: list[dict]) -> None:
    pulled = datetime.date.today().isoformat()
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for r in rows:
            r["pulled_on"] = pulled
            w.writerow(r)


# Below this many views, averageViewPercentage is a handful of sessions and
# swings wildly — one viewer leaving a Short looping produces figures like the
# 2128% this line used to headline. Matches content._winning_hooks(min_views).
REPORT_MIN_VIEWS = 60
# Shorts loop, so >100% is normal and real. Past this it is a freak session,
# not a signal. Same ceiling content.py caps the feedback list at.
PLAUSIBLE_MAX_PCT = 300.0


# SECONDS WATCHED, not percentage, is the number to steer on.
# avg_view_pct is watched/duration, so it mechanically rewards short videos.
# Measured 2026-09-17: story posts sit at 40% retention but 19.0s watched;
# everything before them sits at 64% but 18.0s. The percentage says the stories
# are far worse, the seconds say they hold attention slightly better — and
# seconds are what the 3,000-watch-hour monetisation door actually counts.
# A retention-percentage target would have killed the format for being long.
# CAVEAT: YouTube also uses completion rate as a Shorts ranking signal, so a
# low percentage can still cost distribution even when seconds are healthy.
# Report both; steer on seconds.


def seconds_line(rows: list[dict]) -> str:
    """Median seconds actually watched — the length-neutral measure."""
    usable = [r for r in rows if int(r.get("views") or 0) >= REPORT_MIN_VIEWS]
    if not usable:
        return ""
    import statistics
    secs = [float(r.get("avg_view_seconds") or 0) for r in usable]
    secs = [s for s in secs if s > 0]
    if not secs:
        return ""
    return (f"[retention] median SECONDS watched: {statistics.median(secs):.1f}s "
            f"across {len(secs)} videos (length-neutral; steer on this, not %)")


def report_line(rows: list[dict]) -> str:
    """A headline that means something.

    This used to print max(avg_view_pct) over every row, which reported
    "Best retention: qzLbKJVZfbw at 2128.7%" — a 108-view video someone left
    looping. It reads as a broken pipeline and sent me hunting a bug that was
    not there, while saying nothing about how the channel is doing. The
    content engine already ignores rows like that; the log should too.
    """
    usable = [r for r in rows
              if int(r.get("views") or 0) >= REPORT_MIN_VIEWS
              and r["avg_view_pct"] <= PLAUSIBLE_MAX_PCT]
    head = f"[retention] wrote {len(rows)} rows to {OUT.name}."
    if not usable:
        return f"{head} No video yet has {REPORT_MIN_VIEWS}+ views at a " \
               f"plausible retention — nothing to rank."
    best = max(usable, key=lambda r: r["avg_view_pct"])
    excluded = len(rows) - len(usable)
    return (f"{head} Best retention (>={REPORT_MIN_VIEWS} views): "
            f"{best['video_id']} at {best['avg_view_pct']}% "
            f"on {best['views']} views. {excluded} row(s) excluded as "
            f"low-sample or implausible.")


def main():
    rows = fetch_retention()
    if not rows:
        print("[retention] no data written.")
        return
    write_rows(rows)
    print(report_line(rows))
    extra = seconds_line(rows)
    if extra:
        print(extra)


if __name__ == "__main__":
    main()
