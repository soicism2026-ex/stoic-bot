"""YouTube health check (2026-12-20: the Shorts from Dec 16 on sit at 0-12 views in every slot).

Asks YouTube itself, with the bot's own credentials, and only prints (never writes, never prints a
secret): each recent upload's status and counts (Data API), the channel's status, and the Analytics
API's daily views, Shorts-feed traffic and per-video views. Run by .github/workflows/youtube-health.yml.
Each section stands alone: one failing section never hides the others.

    python scripts/yt_health.py [--since 2026-12-10] [--days 21]
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
TOKEN_URI = "https://oauth2.googleapis.com/token"


def _creds(scopes):
    from google.oauth2.credentials import Credentials
    return Credentials(token=None, refresh_token=os.environ["YOUTUBE_REFRESH_TOKEN"], token_uri=TOKEN_URI,
                       client_id=os.environ["YOUTUBE_CLIENT_ID"],
                       client_secret=os.environ["YOUTUBE_CLIENT_SECRET"], scopes=scopes)


def _data_api():
    from googleapiclient.discovery import build
    return build("youtube", "v3", cache_discovery=False,
                 credentials=_creds(["https://www.googleapis.com/auth/youtube.readonly"]))


def _analytics():
    from googleapiclient.discovery import build
    return build("youtubeAnalytics", "v2", cache_discovery=False,
                 credentials=_creds(["https://www.googleapis.com/auth/youtube.readonly",
                                     "https://www.googleapis.com/auth/yt-analytics.readonly"]))


def recent_rows(since: str) -> list[dict]:
    rows = list(csv.DictReader(open(ROOT / "data" / "posts.csv", encoding="utf-8")))
    return [r for r in rows if (r.get("date") or "") >= since and (r.get("video_id") or "").strip()]


def section(title, fn):
    print(f"\n== {title}")
    try:
        fn()
    except Exception as e:  # noqa: BLE001  one failing section never hides the others
        print(f"  FAILED: {type(e).__name__}: {str(e)[:300]}")


def uploads(yt, rows):
    ids = [r["video_id"] for r in rows]
    got = {}
    for i in range(0, len(ids), 50):
        res = yt.videos().list(part="status,statistics,contentDetails,snippet", id=",".join(ids[i:i + 50])).execute()
        got.update({it["id"]: it for it in res.get("items", [])})
    print("  air day | video | published (UTC) | privacy / upload / reason | made for kids (YT, self) | views likes | length | title")
    for r in rows:
        it = got.get(r["video_id"])
        if not it:
            print(f"  {r['date']} {r['video_id']} NOT RETURNED (deleted, or not on this channel)")
            continue
        s, st, cd, sn = it["status"], it.get("statistics", {}), it.get("contentDetails", {}), it["snippet"]
        reason = s.get("failureReason") or s.get("rejectionReason") or ""
        extra = " ".join(x for x in (json.dumps(cd.get("regionRestriction")) if cd.get("regionRestriction") else "",
                                     json.dumps(cd.get("contentRating")) if cd.get("contentRating") else "") if x)
        print(f"  {r['date']} {r['video_id']} {sn.get('publishedAt', '')[:16]} | {s.get('privacyStatus')} / "
              f"{s.get('uploadStatus')} / {reason or '-'} | {s.get('madeForKids')}, {s.get('selfDeclaredMadeForKids')} | "
              f"{st.get('viewCount')} {st.get('likeCount')} | {cd.get('duration')} {extra} | {sn.get('title', '')[:70]}")


def channel(yt):
    res = yt.channels().list(part="status,statistics,snippet", mine=True).execute()
    for it in res.get("items", []):
        print("  title:", it["snippet"].get("title"))
        print("  status:", json.dumps(it.get("status")))
        print("  statistics:", json.dumps(it.get("statistics")))


def daily(ya, start, end):
    res = ya.reports().query(ids="channel==MINE", startDate=start, endDate=end, dimensions="day",
                             metrics="views,estimatedMinutesWatched,subscribersGained,subscribersLost",
                             sort="day").execute()
    print("  day | views | minutes | subs + / -")
    for row in res.get("rows", []):
        print("  " + " | ".join(str(x) for x in row))


def traffic(ya, start, end):
    res = ya.reports().query(ids="channel==MINE", startDate=start, endDate=end,
                             dimensions="day,insightTrafficSourceType", metrics="views", sort="day").execute()
    by = {}
    for day, src, views in res.get("rows", []):
        by.setdefault(day, {})[src] = views
    for day in sorted(by):
        parts = ", ".join(f"{k} {v}" for k, v in sorted(by[day].items(), key=lambda kv: -kv[1]))
        print(f"  {day}: {parts}")


def content_type(ya, start, end):
    res = ya.reports().query(ids="channel==MINE", startDate=start, endDate=end,
                             dimensions="day,creatorContentType", metrics="views,engagedViews", sort="day").execute()
    for row in res.get("rows", []):
        print("  " + " | ".join(str(x) for x in row))


def per_video(ya, rows, start, end):
    ids = [r["video_id"] for r in rows][-40:]
    res = ya.reports().query(ids="channel==MINE", startDate=start, endDate=end, dimensions="video",
                             filters="video==" + ",".join(ids),
                             metrics="views,averageViewPercentage,averageViewDuration").execute()
    got = {row[0]: row[1:] for row in res.get("rows", [])}
    for r in rows[-40:]:
        print(f"  {r['date']} {r['video_id']} analytics views/avg%/avg s: {got.get(r['video_id'], 'none')}")


def holds(ya, start, end):
    """Stay or swipe: engaged views / views for every Short ever posted. YouTube counts a view the
    moment a Short starts; an ENGAGED view is someone who stayed. One CSV line per video."""
    ids = list(dict.fromkeys(r["video_id"] for r in recent_rows("2026-06-01")))
    print("  HOLDS video,views,engaged,avg_pct,avg_s,likes,shares,subs")
    for i in range(0, len(ids), 100):
        res = ya.reports().query(ids="channel==MINE", startDate=start, endDate=end, dimensions="video",
                                 filters="video==" + ",".join(ids[i:i + 100]),
                                 metrics="views,engagedViews,averageViewPercentage,averageViewDuration,"
                                         "likes,shares,subscribersGained").execute()
        for row in res.get("rows", []):
            print("  HOLDS " + ",".join(str(x) for x in row))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default=(dt.date.today() - dt.timedelta(days=10)).isoformat())
    ap.add_argument("--days", type=int, default=21)
    ap.add_argument("--holds", action="store_true", help="only the stay-or-swipe table, every Short ever")
    a = ap.parse_args(argv)
    if a.holds:
        section("Stay or swipe, every Short (Analytics API)",
                lambda: holds(_analytics(), "2026-06-01", dt.date.today().isoformat()))
        return 0
    end = dt.date.today().isoformat()
    start = (dt.date.today() - dt.timedelta(days=a.days)).isoformat()
    rows = recent_rows(a.since)
    print(f"YouTube health check {dt.datetime.now(dt.timezone.utc).isoformat(timespec='minutes')}: "
          f"{len(rows)} uploads since {a.since}; analytics {start}..{end}")
    yt = ya = None
    section("Data API client", lambda: globals().__setitem__("_yt", _data_api()))
    yt = globals().get("_yt")
    section("Analytics API client", lambda: globals().__setitem__("_ya", _analytics()))
    ya = globals().get("_ya")
    if yt:
        section("Recent uploads (Data API: status and public counts)", lambda: uploads(yt, rows))
        section("Channel", lambda: channel(yt))
    if ya:
        section("Daily views and subscribers (Analytics API, the true numbers)", lambda: daily(ya, start, end))
        section("Views by traffic source per day (Shorts feed = SHORTS)", lambda: traffic(ya, start, end))
        section("Views by content type per day", lambda: content_type(ya, start, end))
        section("Per-video views, recent uploads (Analytics API)", lambda: per_video(ya, rows, a.since, end))
    return 0


if __name__ == "__main__":
    sys.exit(main())
