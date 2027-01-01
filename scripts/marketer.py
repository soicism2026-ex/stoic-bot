"""
Cicero, the marketer (owner 2026-11-03: "Hire a marketing professional").

Frontinus (scripts/strategist.py) reads what the CONTENT does. Cicero works
on how the channel REACHES people: when the Shorts go out, how they are
packaged, how viewers turn into subscribers. Free: he reads numbers the bots
already keep (channel_stats.csv, analytics.csv, posts.csv), no paid API.

Every day (.github/workflows/marketing.yml) he writes data/marketing.md for
people and data/marketing.json for the HQ:

  1. the funnel: views a day this week against last week, subscribers a day,
     subscribers per 1,000 views, likes per 100 views
  2. reach by upload hour: each Short against the Shorts of its own week
     (reach swung tenfold between seasons, so raw views would blame the
     season), by UTC hour band
  3. his tests (data/marketing_tests.json): one change at a time, each with
     the question, the change, why, how it is judged and the verdict. A test
     ships only after the owner says yes in the HQ (owner's rule: "dont ship
     anything until i approve it"); Cicero proposes, measures and reports.

    python scripts/marketer.py            # print the read
    python scripts/marketer.py --write    # write data/marketing.{md,json}
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import outages  # noqa: E402
DATA = ROOT / "data"
TESTS = DATA / "marketing_tests.json"
REPORT_MD = DATA / "marketing.md"
REPORT_JSON = DATA / "marketing.json"

NEIGHBOUR_DAYS = 7        # a Short is compared with the Shorts aired within a week of it
MIN_NEIGHBOURS = 4
BANDS = [(0, 3), (4, 7), (8, 11), (12, 15), (16, 19), (20, 23)]
TEST_DAYS = 14            # how long a test runs before its verdict
MIN_TEST_DAYS = 7         # days with both Shorts needed for a verdict
WIN, LOSE = 1.2, 0.85     # the change in the median that counts as a win / a loss
# The line every description in the owner's style ends its paragraphs with
# (src/edits.py QUESTION_MARK, tests/test_marketer.py keeps them equal):
# posts.csv's caption column is the full description, so it tells a Short in
# the new style from one in the old.
NEW_STYLE = "\U0001F4AC Question:"


def _rows(name: str) -> list[dict]:
    p = DATA / name
    if not p.exists():
        return []
    with open(p, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _day(s: str) -> dt.date:
    return dt.date.fromisoformat(s[:10])


# ---------------------------------------------------------------- the numbers

class Views:
    """Each Short's upload time and its views at a given age, from analytics.csv."""

    def __init__(self, analytics: list[dict]):
        self.published: dict[str, dt.datetime] = {}
        self.snaps: dict[str, dict[str, int]] = defaultdict(dict)
        self.latest: dict[str, tuple[str, int, int]] = {}
        for r in analytics:
            v = (r.get("video_id") or "").strip()
            if not v:
                continue
            if r.get("published_at"):
                try:
                    self.published[v] = dt.datetime.fromisoformat(r["published_at"].replace("Z", "+00:00"))
                except ValueError:
                    pass
            try:
                n = int(r.get("views") or 0)
                likes = int(r.get("likes") or 0)
            except ValueError:
                continue
            day = r.get("pulled_on") or ""
            if day:
                self.snaps[v][day] = max(self.snaps[v].get(day, 0), n)
                if day >= self.latest.get(v, ("", 0, 0))[0]:
                    self.latest[v] = (day, n, likes)

    def at_age(self, video: str, days: int = 1) -> int | None:
        """Views at the first snapshot at least `days` after upload. None when YouTube's own
        outage took any of those days (src/outages.py): no test may read that number."""
        pub = self.published.get(video)
        if pub is None or outages.touches(pub.date(), days):
            return None
        for day, n in sorted(self.snaps.get(video, {}).items()):
            if (_day(day) - pub.date()).days >= days:
                return n
        return None


def funnel(stats: list[dict], views: Views, today: dt.date) -> dict:
    """This week against last week, from the daily channel totals."""
    by_day: dict[str, tuple[int, int]] = {}
    for r in stats:
        try:
            by_day[r["pulled_on"]] = (int(r.get("subscribers") or 0), int(r.get("total_views") or 0))
        except (KeyError, ValueError):
            continue
    days = sorted(d for d in by_day if _day(d) <= today)

    def window(end: int, length: int = 7):
        if end - length < 0:
            return None
        a, b = by_day[days[end - length]], by_day[days[end]]
        span = max(1, (_day(days[end]) - _day(days[end - length])).days)
        return {"views": (b[1] - a[1]) / span, "subs": (b[0] - a[0]) / span}

    now = window(len(days) - 1)
    before = window(len(days) - 8)
    recent = [v for v, pub in views.published.items() if 0 <= (today - pub.date()).days <= 14]
    seen = [views.latest[v] for v in recent if v in views.latest]
    total_views = sum(x[1] for x in seen)
    out = {
        "asOf": days[-1] if days else None,
        "subscribers": by_day[days[-1]][0] if days else None,
        "viewsPerDay": round(now["views"]) if now else None,
        "viewsPerDayBefore": round(before["views"]) if before else None,
        "subsPerDay": round(now["subs"], 1) if now else None,
        "subsPerDayBefore": round(before["subs"], 1) if before else None,
        "subsPer1kViews": round(1000 * now["subs"] / now["views"], 1) if now and now["views"] > 0 else None,
        "likesPer100Views": round(100 * sum(x[2] for x in seen) / total_views, 1) if total_views else None,
    }
    if out["viewsPerDay"] is not None and out["viewsPerDayBefore"]:
        out["viewsChange"] = round(out["viewsPerDay"] / out["viewsPerDayBefore"] - 1, 2)
    return out


def hour_bands(posts: list[dict], views: Views) -> list[dict]:
    """Each Short's day-1 views against the median of the Shorts aired within
    a week of it, grouped by UTC upload hour."""
    items = []
    for r in posts:
        v = r.get("video_id")
        pub = views.published.get(v or "")
        n = views.at_age(v or "", 1)
        if pub is not None and n is not None:
            items.append((pub, n))
    lifts: dict[int, list[float]] = defaultdict(list)
    for pub, n in items:
        nb = [m for t, m in items if t != pub and abs((t - pub).total_seconds()) <= NEIGHBOUR_DAYS * 86400]
        if len(nb) < MIN_NEIGHBOURS:
            continue
        band = next(i for i, (lo, hi) in enumerate(BANDS) if lo <= pub.hour <= hi)
        lifts[band].append(n / max(st.median(nb), 1))
    return [{"band": f"{lo:02d}-{hi:02d}", "posts": len(lifts[i]), "lift": round(st.median(lifts[i]), 2),
             "stalled": sum(1 for x in lifts[i] if x < 0.4)}
            for i, (lo, hi) in enumerate(BANDS) if lifts[i]]


def second_vs_first(posts: list[dict], views: Views, since: dt.date, until: dt.date) -> list[dict]:
    """For each day in [since, until) with two Shorts: the later one's day-1
    views over the earlier one's. The earlier Short is the day's control."""
    by_day: dict[str, list[str]] = defaultdict(list)
    for r in posts:
        v = r.get("video_id")
        if v and v in views.published and since <= _day(r["date"]) < until:
            by_day[r["date"]].append(v)
    out = []
    for day in sorted(by_day):
        if len(by_day[day]) != 2:
            continue
        first, second = sorted(by_day[day], key=lambda v: views.published[v])
        a, b = views.at_age(first, 1), views.at_age(second, 1)
        if a and b is not None:
            out.append({"date": day, "ratio": round(b / a, 2), "first": a, "second": b,
                        "secondAt": views.published[second].strftime("%H:%M")})
    return out


def third_vs_others(posts: list[dict], views: Views, since: dt.date, until: dt.date,
                    age: int = 3, exclude: list | None = None) -> list[dict]:
    """For each day in [since, until) with three or more edits: the day's third
    Short (by upload time: the 19:00 UTC one) at `age` days old over the median
    of the day's other Shorts at the same age. Days in `exclude` are left out
    (a pitch or a control that aired unpainted). Used by test "journal-cta"."""
    by_day: dict[str, list[str]] = defaultdict(list)
    for r in posts:
        v = r.get("video_id")
        if not v or not (r.get("experiment") or "").startswith("edit:") or v not in views.published:
            continue
        if since <= _day(r["date"]) < until and r["date"] not in (exclude or []):
            by_day[r["date"]].append(v)
    out = []
    for day in sorted(by_day):
        if len(by_day[day]) < 3:
            continue
        order = sorted(by_day[day], key=lambda v: views.published[v])
        pitch = order[2]
        others = [views.at_age(v, age) for v in order[:2] + order[3:]]
        a = views.at_age(pitch, age)
        others = [o for o in others if o]
        if a is not None and others:
            out.append({"date": day, "ratio": round(a / st.median(others), 2), "pitch": a,
                        "others": int(st.median(others))})
    return out


def views_by_age(posts: list[dict], views: Views, since: dt.date, until: dt.date,
                 days: int = 3) -> dict:
    """The edits aired in [since, until) that are at least `days` old: how
    many, and their median views at that age (age-matched, so a Short from
    yesterday is not compared with one from last week)."""
    vals = []
    for r in posts:
        v = r.get("video_id")
        if not v or not (r.get("experiment") or "").startswith("edit:"):
            continue
        try:
            if not since <= _day(r["date"]) < until:
                continue
        except (KeyError, ValueError):
            continue
        n = views.at_age(v, days)
        if n is not None:
            vals.append(n)
    return {"shorts": len(vals), "median": int(st.median(vals)) if vals else None}


def held(test: dict, posts: list[dict], rows: list[dict], today: dt.date) -> dict | None:
    """Who stayed past the first seconds, per arm of a running format test: YouTube's engaged
    views over its views (data/retention.csv), summed over the arm's Shorts. YouTube widens a
    Short's reach when people stay, and this number means something long before the views do.
    {arm: {"shorts", "views", "stayed", "share"}}; None for other tests or without data."""
    kind = test.get("kind")
    if kind not in ("style_lab", "third_slot_formats") or not test.get("started"):
        return None
    got = {}
    for r in rows:
        try:
            n, e = int(float(r.get("views") or 0)), int(float(r["engaged_views"]))
        except (KeyError, TypeError, ValueError):
            continue
        if n > 0:
            got[r["video_id"]] = (n, min(e, n))
    since = _day(test["started"])
    by_date: dict[str, list[dict]] = defaultdict(list)
    for r in outages.keep(posts):
        if r.get("date"):
            by_date[r["date"]].append(r)
    arms: dict[str, list[str]] = defaultdict(list)
    for date, day in sorted(by_date.items()):
        d = _day(date)
        if since <= d <= today:
            for r in day:
                exp = r.get("experiment") or ""
                if kind == "style_lab" and exp.startswith("style:") and len(day) >= 2 and r is day[1]:
                    arms[exp.split(":")[1]].append(r.get("video_id"))
                    arms["00 UTC control"].append(day[0].get("video_id"))
                elif kind == "third_slot_formats" and third_slot_kind(exp):
                    arms[third_slot_kind(exp)].append(r.get("video_id"))
                elif kind == "third_slot_formats" and exp.startswith("style:five_rules:") and len(day) >= 3 and r is day[2]:
                    arms["5 rules"].append(r.get("video_id"))
        elif kind == "third_slot_formats" and since - dt.timedelta(days=TEST_DAYS) <= d < since and len(day) >= 3:
            arms["the third posts before"].append(day[2].get("video_id"))
    out = {}
    for arm, vids in arms.items():
        x = [got[v] for v in dict.fromkeys(vids) if v in got]
        if x:
            n, e = sum(a for a, _ in x), sum(b for _, b in x)
            out[arm] = {"shorts": len(x), "views": n, "stayed": e, "share": round(e / n, 2)}
    return out or None


def subs_per_1k(stats: list[dict], since: dt.date, until: dt.date) -> dict:
    """Subscribers gained per 1,000 views gained in [since, until), from the
    daily channel totals (the first and last snapshot inside the window). What
    was gained on a day YouTube was not showing Shorts is taken out (src/outages.py)."""
    by_day: dict[str, tuple[int, int]] = {}
    for r in stats:
        try:
            if since <= _day(r["pulled_on"]) < until:
                by_day[r["pulled_on"]] = (int(r.get("subscribers") or 0), int(r.get("total_views") or 0))
        except (KeyError, ValueError):
            continue
    days = sorted(by_day)
    if len(days) < 2:
        return {"days": len(days), "subs": None, "views": None, "per1k": None}
    fair = [(x, y) for x, y in zip(days, days[1:]) if not outages.covers(y)]
    subs = sum(by_day[y][0] - by_day[x][0] for x, y in fair)
    views = sum(by_day[y][1] - by_day[x][1] for x, y in fair)
    days = [d for d in days if not outages.covers(d)]
    return {"days": len(days), "subs": subs, "views": views,
            "per1k": round(1000 * subs / views, 2) if views > 0 else None}


def _norm_hook(s: str | None) -> str:
    """A hook for comparing: case, whitespace and quote marks do not count."""
    t = (s or "").translate({ord(c): None for c in "\"'\u2018\u2019\u201c\u201d`"})
    return " ".join(t.lower().split())


def hookset_same_day(posts: list[dict], views: Views, quotes: list[dict], hook_set: str,
                     since: dt.date, until: dt.date, ages: tuple = (1, 3)) -> dict:
    """Shorts of a hook experiment against the other Shorts of the SAME days.
    A Short is in the set only when its quote carries `hookSet` == hook_set AND
    it aired with that quote's shelf hook (posts.csv `hook`). One that aired
    with another hook (a trend hook took its place) is in neither arm: it is
    listed under `replaced`. The others are the day's remaining edits, so a
    channel-wide swing (a new subscribe line) hits both sides alike."""
    shelf = {q.get("id"): q for q in quotes}
    days: dict[str, dict[str, list[str]]] = defaultdict(lambda: {"set": [], "other": []})
    replaced = []
    for r in posts:
        v, exp = r.get("video_id"), r.get("experiment") or ""
        if not v or not exp.startswith("edit:") or v not in views.published:
            continue
        try:
            if not since <= _day(r["date"]) < until:
                continue
        except (KeyError, ValueError):
            continue
        q = shelf.get(exp[5:])
        if q and q.get("hookSet") == hook_set:
            if _norm_hook(r.get("hook")) == _norm_hook(q.get("hook")):
                days[r["date"]]["set"].append(v)
            else:
                replaced.append({"date": r["date"], "id": q["id"], "aired": r.get("hook"), "shelf": q.get("hook")})
        else:
            days[r["date"]]["other"].append(v)
    out: dict = {"days": 0, "replaced": replaced}
    for age in ages:
        a, b = [], []
        for d in days.values():
            if not d["set"]:
                continue
            a += [n for n in (views.at_age(v, age) for v in d["set"]) if n is not None]
            b += [n for n in (views.at_age(v, age) for v in d["other"]) if n is not None]
        out[f"day{age}"] = {
            "set": {"shorts": len(a), "median": int(st.median(a)) if a else None},
            "others": {"shorts": len(b), "median": int(st.median(b)) if b else None},
            "ratio": round(st.median(a) / st.median(b), 2) if a and b and st.median(b) else None}
    out["days"] = sum(1 for d in days.values() if d["set"])
    return out


THIRD_PREFIX = {"list:": "lists", "story3:": "stories"}   # posts.csv `experiment`, as src/third_slot.py writes it


def third_slot_kind(experiment: str | None) -> str | None:
    """"lists" / "stories" for a third-slot experiment tag, else None."""
    e = experiment or ""
    return next((k for pre, k in THIRD_PREFIX.items() if e.startswith(pre)), None)


def third_slot_formats(posts: list[dict], views: Views, since: dt.date, until: dt.date,
                       ages: tuple = (1, 3), before_days: int = TEST_DAYS) -> dict:
    """The third-slot lists and one-minute stories aired in [since, until)
    against the THIRD post of each air day in the `before_days` before `since`
    (the third posts.csv row of a date, whatever it was: the edit that slot
    aired before the formats). Median views at 1 and 3 days on each side, the
    ratio and N; `lists` and `stories` split the new side, directional only."""
    by_date: dict[str, list[dict]] = defaultdict(list)
    for r in posts:
        if r.get("date"):
            by_date[r["date"]].append(r)
    new: dict[str, list[str]] = {"lists": [], "stories": []}
    base: list[str] = []
    for date, rows in by_date.items():
        try:
            d = _day(date)
        except ValueError:
            continue
        if since <= d < until:
            for r in rows:
                k = third_slot_kind(r.get("experiment"))
                if k and r.get("video_id") in views.published:
                    new[k].append(r["video_id"])
        elif since - dt.timedelta(days=before_days) <= d < since and len(rows) >= 3:
            v = rows[2].get("video_id")
            if v and v in views.published and not third_slot_kind(rows[2].get("experiment")):
                base.append(v)

    def side(vids: list[str], age: int) -> dict:
        n = [x for x in (views.at_age(v, age) for v in vids) if x is not None]
        return {"shorts": len(n), "median": int(st.median(n)) if n else None}

    out: dict = {}
    for age in ages:
        third = side(new["lists"] + new["stories"], age)
        before = side(base, age)
        only = side(new["lists"], age)
        out[f"day{age}"] = {
            "listsRatio": round(only["median"] / before["median"], 2) if only["median"] and before["median"] else None,
            "third": third, "before": before,
            "lists": side(new["lists"], age), "stories": side(new["stories"], age),
            "ratio": round(third["median"] / before["median"], 2) if third["median"] and before["median"] else None}
    return out


def style_lab_styles(posts: list[dict], views: Views, since: dt.date, until: dt.date,
                     ages: tuple = (1, 3)) -> dict:
    """The style lab (src/style_lab.py, decisions 2026-12-17): the 04 UTC Shorts that aired in
    [since, until) in a lab style (posts.csv experiment "style:<name>:<edit id>"), per style,
    against the SAME day's first post: median day-1 and day-3 views on each side, the ratio
    and N. `all` pools the five styles. `escalated` = the styles that qualify now for the
    next three lab slots (day-3 median 2x the controls over at least 2 airings, or any lab
    Short past 5,000 views); `next` = the style the next lab slot airs."""
    sys.path.insert(0, str(ROOT / "src"))
    import style_lab
    rows = [r for r in posts if not r.get("date") or _day(r["date"]) < until]
    got = style_lab.style_numbers(rows, views)
    out: dict = {"styles": {}, "escalated": style_lab.escalated(rows, views),
                 "next": style_lab.choose(rows, views)}
    pooled = {a: {"lab": [], "control": []} for a in ages}
    for name, d in got.items():
        entry = {"airings": d["airings"], "top_views": d["top_views"]}
        for a in ages:
            arm = d.get(f"day{a}") or {}
            entry[f"day{a}"] = {k: arm.get(k) for k in ("shorts", "lab_median", "control_median", "ratio")}
            pooled[a]["lab"] += arm.get("lab", [])
            pooled[a]["control"] += arm.get("control", [])
        out["styles"][name] = entry
    out["all"] = {"airings": sum(d["airings"] for d in got.values()),
                  "top_views": max([d["top_views"] for d in got.values()] or [0])}
    for a in ages:
        lab, ctl = pooled[a]["lab"], pooled[a]["control"]
        out["all"][f"day{a}"] = {
            "shorts": len(lab), "lab_median": int(st.median(lab)) if lab else None,
            "control_median": int(st.median(ctl)) if ctl else None,
            "ratio": round(st.median(lab) / st.median(ctl), 2) if lab and ctl and st.median(ctl) else None}
    return out


# ---------------------------------------------------------------- the tests

def load_tests() -> dict:
    try:
        return json.loads(TESTS.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {"tests": [], "next": []}


def style_of(post: dict) -> str:
    """"new style" for a Short whose description is in the owner's style
    (2026-11-06: paragraphs and a question), "old style" otherwise."""
    return "new style" if NEW_STYLE in (post.get("caption") or "") else "old style"


def viewer_comments(posts: list[dict], analytics: list[dict], since: dt.date, until: dt.date,
                    arm_of=style_of) -> dict:
    """Per arm: Shorts, views, likes and comments from viewers (the channel
    posts one comment of its own under each, which is taken off) for edits
    aired in [since, until), at their latest snapshot. `arm_of(post)` names
    the arm a posts.csv row belongs to."""
    latest: dict[str, tuple[str, int, int, int]] = {}
    for r in analytics:
        v = r.get("video_id")
        try:
            row = (r.get("pulled_on") or "", int(r.get("views") or 0), int(r.get("comments") or 0),
                   int(r.get("likes") or 0))
        except ValueError:
            continue
        if v and row[0] >= latest.get(v, ("", 0, 0, 0))[0]:
            latest[v] = row
    arms: dict[str, dict] = {}
    for r in posts:
        if not (r.get("experiment") or "").startswith("edit:") or r.get("video_id") not in latest:
            continue
        if not since <= _day(r["date"]) < until:
            continue
        _, n, c, likes = latest[r["video_id"]]
        a = arms.setdefault(arm_of(r), {"shorts": 0, "views": 0, "comments": 0, "likes": 0})
        a["shorts"] += 1
        a["views"] += n
        a["comments"] += max(0, c - 1)
        a["likes"] += likes
    for a in arms.values():
        a["per1k"] = round(1000 * a["comments"] / a["views"], 2) if a["views"] else None
        a["likesPer100"] = round(100 * a["likes"] / a["views"], 1) if a["views"] else None
    return arms


def source_share(rows: list[dict], source: str, since: dt.date, until: dt.date) -> dict:
    """Views from one traffic source as a share of all, over [since, until),
    from data/traffic_sources.csv."""
    total = part = 0
    for r in rows:
        try:
            day, n = _day(r["date"]), int(r.get("views") or 0)
        except (KeyError, ValueError):
            continue
        if since <= day < until:
            total += n
            part += n if r.get("source") == source else 0
    return {"views": part, "of": total, "share": round(part / total, 4) if total else None}


def judge(test: dict, posts: list[dict], views: Views, today: dt.date,
          analytics: list[dict] | None = None, sources: list[dict] | None = None,
          stats: list[dict] | None = None, quotes: list[dict] | None = None) -> dict:
    """Where a test stands, in numbers. Kinds: `second_vs_first` (a posting
    time, against the day's other Short), `pinned_question` (the owner's
    description style with its question, viewer comments per 1,000 views on
    the edits of the 14 days before against those after, each Short sorted by
    its own description), `traffic_source` (a source's share of views,
    the 14 days before against the 14 after), `views_before_after` (a
    change every Short carries: the edits' median views at the same age,
    the 14 days before against the 14 after) and `subs_per_1k` (subscribers
    gained per 1,000 views, the 14 days before against the 14 after) and
    `hookset_same_day` (the Shorts that aired with a shelf hook of a `hookSet`,
    against the other Shorts of the same days, median views at 1 and 3 days)
    and `third_slot_formats` (the third-slot lists and stories against the
    third posts of the 14 days before, median views at 1 and 3 days) and
    `style_lab` (each style-lab Short of the 04 UTC slot against the same day's
    first post, median views at 1 and 3 days, with the escalation flag).

    The judged number is `ratio` in every kind (during over before, or the
    hookSet over the same days' others; the verdict reads it against WIN and
    LOSE). Never `change`: read() lays these keys over the ledger entry, and
    the ledger's `change` is the test's description in words (a number there
    once replaced "Every Short ends with ..." in the read)."""
    out = {"id": test["id"], "status": test.get("status")}
    start = _day(test["started"]) if test.get("started") else today
    end = start + dt.timedelta(days=TEST_DAYS)
    if test.get("end"):
        # A dated, self-ending test (undo-nov16, journal-cta): `end` is the last air day.
        end = _day(test["end"]) + dt.timedelta(days=1)
    running = test.get("status") == "running" and bool(test.get("started"))
    if test.get("kind") == "pinned_question":
        # Not an A/B: the owner wants it on every Short (2026-11-06), so the
        # Shorts before the change are the control.
        arms = viewer_comments(posts, analytics or [], start - dt.timedelta(days=TEST_DAYS),
                               min(end, today) if running else start)
        out["before"] = arms.get("old style")
        if running:
            out["during"] = {"arms": arms, "ends": end.isoformat()}
            new, old = arms.get("new style"), arms.get("old style") or {}
            if today >= end and new:
                before = old.get("per1k") or 0
                if new["comments"] >= 3 and new["per1k"] is not None and new["per1k"] >= 2 * before:
                    out["verdict"] = "win"
                elif (new["per1k"] or 0) <= before:
                    out["verdict"] = "loss"
                else:
                    out["verdict"] = "no clear change"
        return out
    if test.get("kind") == "traffic_source":
        src = test.get("source", "PLAYLIST")
        out["before"] = source_share(sources or [], src, start - dt.timedelta(days=TEST_DAYS), start)
        if running:
            out["during"] = {**source_share(sources or [], src, start, min(end, today)), "ends": end.isoformat()}
            if today >= end and out["during"]["share"] is not None:
                b = out["before"]["share"] or 0
                out["verdict"] = ("win" if out["during"]["share"] >= max(0.01, 2 * b) else "no clear change")
        return out
    if test.get("kind") == "subs_per_1k":
        stats = stats if stats is not None else _rows("channel_stats.csv")
        out["before"] = subs_per_1k(stats, start - dt.timedelta(days=TEST_DAYS), start)
        if running:
            during = subs_per_1k(stats, start, min(end, today) + dt.timedelta(days=1))
            out["during"] = {**during, "ends": end.isoformat()}
            b, d = out["before"]["per1k"], during["per1k"]
            if b and d is not None:
                out["ratio"] = round(d / b, 2)
                if today >= end and during["days"] >= MIN_TEST_DAYS:
                    out["verdict"] = ("win" if out["ratio"] >= WIN else "loss" if out["ratio"] <= LOSE
                                      else "no clear change")
        return out
    if test.get("kind") == "views_before_after":
        # A change every Short carries (the new look, 2026-11-12): the edits of
        # the 14 days before are the control, each judged at the same age.
        age = int(test.get("age", 3))
        b_since, b_until = start - dt.timedelta(days=TEST_DAYS), start
        if test.get("before"):
            # Explicit control window, first and last day inclusive.
            b_since, b_until = _day(test["before"][0]), _day(test["before"][1]) + dt.timedelta(days=1)
        out["before"] = views_by_age(posts, views, b_since, b_until, age)
        if running:
            during = views_by_age(posts, views, start, min(end, today), age)
            out["during"] = {**during, "ends": end.isoformat()}
            b, d = out["before"]["median"], during["median"]
            if b and d is not None:
                out["ratio"] = round(d / b, 2)
                need = min(MIN_TEST_DAYS, (end - start).days) if test.get("end") else MIN_TEST_DAYS
                if today >= end and during["shorts"] >= need:
                    out["verdict"] = ("win" if out["ratio"] >= WIN else "loss" if out["ratio"] <= LOSE
                                      else "no clear change")
        return out
    if test.get("kind") == "third_slot_formats":
        # The third Short of each air day (08 UTC) from `started` is a list or a
        # one-minute story (data/third_slot.json); the third posts of the 14
        # days before are the control, each judged at the same age.
        age = int(test.get("age", 3))
        got = third_slot_formats(posts, views, start, min(end, today + dt.timedelta(days=1)) if running else end)
        out["during"] = {**got, "age": age, "ends": (end - dt.timedelta(days=1)).isoformat()}
        arm = got.get(f"day{age}") or {}
        out["before"] = arm.get("before")
        # judged on the lists alone since the stories were paused (owner, 2026-12-28)
        lists = test.get("judgedOn") == "lists"
        out["ratio"] = arm.get("listsRatio" if lists else "ratio")
        need = min(MIN_TEST_DAYS, max(1, (end - start).days // 2))
        enough = (arm.get("lists" if lists else "third") or {}).get("shorts", 0) >= need and (arm.get("before") or {}).get("shorts", 0) >= need
        if running and today >= end:
            if not enough or out["ratio"] is None:
                out["verdict"] = "inconclusive"
            else:
                out["verdict"] = ("win" if out["ratio"] >= WIN else "loss" if out["ratio"] <= LOSE
                                  else "no clear change")
        return out
    if test.get("kind") == "style_lab":
        # The 04 UTC Short of each air day from `started` airs a lab style (src/style_lab.py); each
        # style is judged by its day-3 views against the same day's first post (the control).
        age = int(test.get("age", 3))
        got = style_lab_styles(posts, views, start, min(end, today + dt.timedelta(days=1)) if running else end)
        out["during"] = {**got, "age": age, "ends": (end - dt.timedelta(days=1)).isoformat()}
        arm = got["all"].get(f"day{age}") or {}
        out["ratio"] = arm.get("ratio")
        out["escalated"] = got["escalated"]
        need = min(MIN_TEST_DAYS, max(1, (end - start).days // 2))
        if running and today >= end:
            if arm.get("shorts", 0) < need or out["ratio"] is None:
                out["verdict"] = "inconclusive"
            else:
                out["verdict"] = ("win" if out["ratio"] >= WIN else "loss" if out["ratio"] <= LOSE
                                  else "no clear change")
        return out
    if test.get("kind") == "hookset_same_day":
        # Test "hard-hooks": a Short counts only with its shelf hook aired; the
        # same days' other Shorts are the control (no before/after: channel-wide
        # changes such as the Dec 7 subscribe line hit both sides).
        if quotes is None:
            try:
                quotes = json.loads((DATA / "edit_quotes.json").read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                quotes = []
        age = int(test.get("age", 3))
        got = hookset_same_day(posts, views, quotes, test["hookSet"], start,
                               min(end, today + dt.timedelta(days=1)) if running else end)
        out["hookSet"] = test["hookSet"]
        out["replaced"] = got["replaced"]
        out["during"] = {**got, "age": age, "ends": (end - dt.timedelta(days=1)).isoformat()}
        arm = got.get(f"day{age}") or {}
        out["ratio"] = arm.get("ratio")
        need = min(MIN_TEST_DAYS, max(1, (end - start).days // 2))
        enough = (arm.get("set") or {}).get("shorts", 0) >= need and (arm.get("others") or {}).get("shorts", 0) >= need
        if running and today >= end:
            if not enough or out["ratio"] is None:
                out["verdict"] = "inconclusive"
            else:
                out["verdict"] = ("win" if out["ratio"] >= WIN else "loss" if out["ratio"] <= LOSE
                                  else "no clear change")
        return out
    if test.get("kind") == "third_vs_others":
        # Test "journal-cta": the day's third Short carries the pitch; the
        # day's other Shorts are its control; the same ratio on the days
        # before the test is the baseline. Sales are read by the owner in
        # Gumroad's dashboard (?ref=short-cta): the bot has no Gumroad key.
        age = int(test.get("age", 3))
        ex = test.get("exclude") or []
        base_since = _day(test.get("baselineSince", "2026-11-13"))
        base = third_vs_others(posts, views, base_since, start, age, ex)
        out["before"] = {"days": len(base), "median": round(st.median([d["ratio"] for d in base]), 2) if base else None}
        if not running:
            return out
        during = third_vs_others(posts, views, start, min(end, today), age, ex)
        med = round(st.median([d["ratio"] for d in during]), 2) if during else None
        out["during"] = {"days": len(during), "median": med, "ends": (end - dt.timedelta(days=1)).isoformat()}
        need = min(MIN_TEST_DAYS, max(1, (end - start).days // 2))
        if med is not None and out["before"]["median"] and len(during) >= need:
            out["ratio"] = round(med / out["before"]["median"], 2)
            if today >= end:
                out["verdict"] = ("win" if out["ratio"] >= WIN else "loss" if out["ratio"] <= LOSE
                                  else "no clear change")
        return out
    if test.get("kind") != "second_vs_first":
        return out
    base = second_vs_first(posts, views, _day(test.get("baselineSince", "2026-01-01")), start)
    out["before"] = {"days": len(base), "median": round(st.median([d["ratio"] for d in base]), 2) if base else None}
    if not running:
        return out
    during = second_vs_first(posts, views, start, min(end, today))
    med = round(st.median([d["ratio"] for d in during]), 2) if during else None
    out["during"] = {"days": len(during), "median": med, "ends": end.isoformat()}
    if med is not None and out["before"]["median"] and len(during) >= MIN_TEST_DAYS:
        ratio = med / out["before"]["median"]
        out["ratio"] = round(ratio, 2)
        if today >= end:
            out["verdict"] = "win" if ratio >= WIN else "loss" if ratio <= LOSE else "no clear change"
    return out


# ---------------------------------------------------------------- the audience

def audience() -> dict | None:
    """Glaux's pull (scripts/audience.py): countries, traffic sources and
    subscribers' share of views over the last 28 days."""
    try:
        return json.loads((DATA / "audience.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None


# ---------------------------------------------------------------- the goal

def goal(today: dt.date) -> dict:
    """The goal the owner picked for 2027 (scripts/goals.py, asked in the HQ),
    measured today; {"chosen": None} until he picks. Every test is judged by
    whether it moves these numbers."""
    try:
        sys.path.insert(0, str(ROOT / "scripts"))
        import goals as goals_mod  # noqa: PLC0415
        s = goals_mod.summary(today=today)
    except Exception:  # noqa: BLE001
        return {"chosen": None}
    picked = next((o for o in s["options"] if o["id"] == s.get("chosen")), None)
    return {"chosen": s.get("chosen"), "ask": s.get("ask"), **({"progress": picked} if picked else {})}


# ---------------------------------------------------------------- the read

def read(today: dt.date | None = None) -> dict:
    today = today or dt.datetime.now(dt.timezone.utc).date()
    posts = _rows("posts.csv")
    analytics = _rows("analytics.csv")
    views = Views(analytics)
    sources = _rows("traffic_sources.csv")
    ledger = load_tests()
    tests = [{**t, **judge(t, posts, views, today, analytics, sources)} for t in ledger.get("tests", [])]
    watch = _rows("retention.csv")
    for t in tests:
        if t.get("status") == "running":
            t["held"] = held(t, posts, watch, today)
    return {
        "audience": audience(),
        "updated": today.isoformat(),
        "source": "scripts/marketer.py (Cicero, free)",
        "funnel": funnel(_rows("channel_stats.csv"), views, today),
        "hours": hour_bands(posts, views),
        "tests": tests,
        "next": ledger.get("next", []),
        "goal": goal(today),
    }


def _pct(x: float | None) -> str:
    return "–" if x is None else f"{x:+.0%}"


def note(r: dict) -> str:
    """One line for Cicero's card in the HQ."""
    f = r["funnel"]
    bits = []
    if f.get("viewsPerDay") is not None:
        bits.append(f"{f['viewsPerDay']:,} views a day ({_pct(f.get('viewsChange'))} on last week)")
    if f.get("subsPerDay") is not None:
        bits.append(f"{f['subsPerDay']} new subscribers a day")
    running = [t for t in r["tests"] if t.get("status") == "running"]
    waiting = [t for t in r["tests"] if t.get("status") == "proposed"]
    g = (r.get("goal") or {}).get("progress")
    if g and g.get("onTrack") is not None:
        bits.append("goal: " + ("on track" if g["onTrack"] else "behind"))
    if running:
        bits.append(f"testing: {running[0]['question']}"
                    + (f" (+{len(running) - 1} more)" if len(running) > 1 else ""))
    elif waiting:
        bits.append(f"{len(waiting)} test waiting for your yes")
    return " · ".join(bits)


def _arms(t: dict) -> dict:
    return (t.get("during") or {}).get("arms") or {}


def _ratio_of(t: dict) -> str:
    """What a test's judged `ratio` divides, in words."""
    if t.get("kind") == "hookset_same_day":
        age = (t.get("during") or {}).get("age", t.get("age", 3))
        return f"the {t.get('hookSet')} Shorts over the same days' others, at {age} days"
    if t.get("kind") == "third_slot_formats":
        age = (t.get("during") or {}).get("age", t.get("age", 3))
        what = "lists" if t.get("judgedOn") == "lists" else "lists and stories"
        return f"the third-slot {what} over the third posts of the 14 days before, at {age} days"
    if t.get("kind") == "style_lab":
        age = (t.get("during") or {}).get("age", t.get("age", 3))
        return f"the lab Shorts (04 UTC) over the same days' first posts, at {age} days"
    return "during over before"


def markdown(r: dict) -> str:
    f = r["funnel"]
    lines = [
        "# Marketing: how the channel reaches people",
        "",
        f"_Updated {r['updated']} by Cicero (scripts/marketer.py, free, no paid API)._",
        "",
        "## The funnel",
        "",
        f"- Views a day, last 7 days: **{f.get('viewsPerDay')}** (the 7 before: {f.get('viewsPerDayBefore')}, "
        f"{_pct(f.get('viewsChange'))})",
        f"- New subscribers a day: **{f.get('subsPerDay')}** (the 7 before: {f.get('subsPerDayBefore')}); "
        f"{f.get('subscribers')} in all",
        f"- Subscribers per 1,000 views: {f.get('subsPer1kViews')}",
        f"- Likes per 100 views (Shorts of the last 14 days): {f.get('likesPer100Views')}",
        "",
        "## Reach by upload hour (UTC)",
        "",
        "Each Short's day-1 views against the Shorts aired within a week of it.",
        "",
        "| Hour (UTC) | Shorts | Reach vs its week | Stalled (<0.4x) |",
        "|---|---|---|---|",
    ]
    lines += [f"| {h['band']} | {h['posts']} | {h['lift']}x | {h['stalled']} |" for h in r["hours"]]
    a = r.get("audience")
    if a:
        top = lambda xs, k=5: ", ".join(f"{x['key']} {x['share']:.0%}" for x in xs[:k])  # noqa: E731
        lines += ["", f"## Who watches (last 28 days, pulled {a.get('pulled_on')})", "",
                  f"- Countries: {top(a.get('countries') or [], 6)}",
                  f"- How they find the Shorts: {top(a.get('sources') or [])}",
                  f"- Subscribed or not: {top(a.get('subscribed') or [])}"]
        found = a.get("searchTermsAllTime") or a.get("searchTerms") or []
        if found:
            lines.append("- What they typed into YouTube before watching (since June): "
                         + ", ".join(f"\"{t['key']}\" ({t['views']})" for t in found[:10]))
    lines += ["", "## The goal", ""]
    g = (r.get("goal") or {}).get("progress")
    if not g:
        lines.append(f"- No goal picked yet: the options wait in the HQ (asks/{(r.get('goal') or {}).get('ask') or 'goal-2027'}).")
    else:
        lines.append(f"- **{g['title']}** (by {g['deadline']})")
        per = lambda x: f"{x:,.1f}" if abs(x) < 100 else f"{x:,.0f}"  # noqa: E731
        for t in g["targets"]:
            pace = (f"; {per(t['pace'])} a day now, {per(t['needed'])} needed"
                    if t.get("pace") is not None and t.get("needed") is not None else "")
            lines.append(f"- {t['label']}: {format(t['have'], ',') if t['have'] is not None else '–'} of {t['target']:,} "
                         f"({t['status']}{pace})")
        if g.get("next"):
            state = {True: "on track", False: "behind", None: "open"}[g.get("onTrack")]
            lines.append(f"- Next checkpoint {g['next']['by']}: {state}")
        lines.append("- Every test below is judged by whether it moves these numbers.")
    lines += ["", "## Tests (one change at a time, each only with the owner's yes)", ""]
    for t in r["tests"]:
        lines.append(f"### {t['question']}")
        lines.append("")
        lines.append(f"- Status: **{t.get('status')}**" + (f" since {t['started']}" if t.get("started") else ""))
        lines.append(f"- Change: {t.get('change')}")
        lines.append(f"- Why: {t.get('why')}")
        lines.append(f"- Judged by: {t.get('measure')}")
        b = t.get("before") or {}
        if b.get("comments") is not None and not _arms(t):
            lines.append(f"- Before: {b['comments']} viewer comments on {b['shorts']} Shorts "
                         f"({b['per1k']} per 1,000 views)")
        d = t.get("during") or {}
        if t.get("held"):
            lines.append("- Stayed past the first seconds: " + ", ".join(
                f"{k} {v['share']:.0%} ({v['stayed']} of {v['views']} views)"
                for k, v in sorted(t["held"].items(), key=lambda kv: -kv[1]["share"])))
        if t.get("kind") == "third_slot_formats":
            for n in (1, 3):
                x = d.get(f"day{n}") or {}
                th, bf = x.get("third") or {}, x.get("before") or {}
                if th.get("median") is None:
                    continue
                lines.append(f"- Day {n}: third-slot lists and stories median {th['median']:,} views over "
                             f"{th['shorts']} Shorts, the third posts before "
                             + (f"{bf['median']:,} over {bf['shorts']}" if bf.get("median") is not None else "none yet")
                             + (f" ({x['ratio']}x)" if x.get("ratio") is not None else ""))
                split = [f"{k} {x[k]['median']:,} over {x[k]['shorts']}" for k in ("lists", "stories")
                         if (x.get(k) or {}).get("median") is not None]
                if split and t.get("judgedOn") == "lists":
                    lines.append("  - Judged on the lists: " + ", ".join(split)
                                 + (f" ({x['listsRatio']}x)" if x.get("listsRatio") is not None else ""))
                elif split:
                    lines.append(f"  - Split, directional only: " + ", ".join(split))
            if not any(((d.get(f"day{n}") or {}).get("third") or {}).get("median") is not None for n in (1, 3)):
                lines.append(f"- No third-slot list or story has a view count yet (ends {d.get('ends')}).")
        elif t.get("kind") == "style_lab":
            for n in (1, 3):
                for name, x in [("all styles", d.get("all") or {})] + sorted((d.get("styles") or {}).items()):
                    arm = x.get(f"day{n}") or {}
                    if arm.get("lab_median") is None:
                        continue
                    lines.append(f"- Day {n}, {name}: lab median {arm['lab_median']:,} views over {arm['shorts']} Shorts, "
                                 f"the same days' first posts "
                                 + (f"{arm['control_median']:,}" if arm.get("control_median") is not None else "none yet")
                                 + (f" ({arm['ratio']}x)" if arm.get("ratio") is not None else ""))
            airings = ", ".join(f"{k} {v['airings']}" for k, v in sorted((d.get("styles") or {}).items()) if v.get("airings"))
            lines.append(f"- Aired so far: {airings or 'nothing yet'}; next lab slot: {d.get('next')}")
            if t.get("escalated"):
                lines.append(f"- ESCALATED (2x the control, or past 5,000 views): {', '.join(t['escalated'])}: takes the next three lab slots")
            if not any((((d.get('all') or {}).get(f'day{n}') or {}).get('lab_median')) is not None for n in (1, 3)):
                lines.append(f"- No lab Short has a view count yet (ends {d.get('ends')}).")
        elif t.get("kind") == "hookset_same_day":
            for n in (1, 3):
                x = d.get(f"day{n}") or {}
                if (x.get("set") or {}).get("median") is None:
                    continue
                o = x.get("others") or {}
                lines.append(f"- Day {n}: hookSet {t.get('hookSet')} median {x['set']['median']:,} views over "
                             f"{x['set']['shorts']} Shorts, the same days' others "
                             + (f"{o['median']:,} over {o['shorts']}" if o.get("median") is not None else "none yet")
                             + (f" ({x['ratio']}x)" if x.get("ratio") is not None else ""))
            if not any(((d.get(f"day{n}") or {}).get("set") or {}).get("median") is not None for n in (1, 3)):
                lines.append(f"- No {t.get('hookSet')} Short has a view count yet (ends {d.get('ends')}).")
            for rp in t.get("replaced") or []:
                lines.append(f"- Not counted: {rp['id']} ({rp['date']}) aired \"{rp['aired']}\" instead of \"{rp['shelf']}\"")
        elif t.get("kind") == "views_before_after":
            age = t.get("age", 3)
            if b.get("median") is not None:
                lines.append(f"- Before: median {b['median']:,} views at {age} days over {b['shorts']} Shorts")
            if d.get("median") is not None:
                lines.append(f"- During: median {d['median']:,} views at {age} days over {d['shorts']} Shorts "
                             f"(ends {d['ends']})")
        elif t.get("kind") == "subs_per_1k":
            for label, x in (("Before", b), ("During", d)):
                if x.get("per1k") is not None:
                    lines.append(f"- {label}: {x['per1k']} subscribers per 1,000 views ({x['subs']} on "
                                 f"{x['views']:,} views over {x['days']} days"
                                 + (f", ends {x['ends']}" if x.get("ends") else "") + ")")
        else:
            if b.get("median") is not None:
                lines.append(f"- Before: median {b['median']}x over {b['days']} days")
            if d.get("median") is not None:
                lines.append(f"- During: median {d['median']}x over {d['days']} days (ends {d['ends']})")
        for name, arm in (d.get("arms") or {}).items():
            lines.append(f"- {name.capitalize()}: {arm['comments']} viewer comments on {arm['shorts']} Shorts "
                         f"({arm['per1k']} per 1,000 views; {arm.get('likesPer100')} likes per 100 views)")
        if b.get("share") is not None or d.get("share") is not None:
            lines.append(f"- Share of views: {b.get('share')} before"
                         + (f", {d['share']} during" if d.get("share") is not None else ""))
        # The judged number is `ratio`; `change` is the description printed above.
        if t.get("ratio") is not None:
            lines.append(f"- Ratio: **{t['ratio']}x** ({_ratio_of(t)}; {WIN}x or more is a win, "
                         f"{LOSE}x or less a loss)")
        if t.get("verdict"):
            lines.append(f"- Verdict: **{t['verdict']}**")
        if t.get("result"):
            lines.append(f"- Result: {t['result']}")
        lines.append("")
    if r["next"]:
        lines += ["## Next ideas (each is proposed in the HQ first)", ""]
        lines += [f"- {n['idea']}" for n in r["next"]]
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    r = read()
    r["note"] = note(r)
    if a.write:
        REPORT_JSON.write_text(json.dumps(r, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        REPORT_MD.write_text(markdown(r), encoding="utf-8")
    print(markdown(r))
    print("HQ:", r["note"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
