"""
Days YouTube itself was not showing Shorts (data/outages.json).

A Short that aired on such a day says nothing about what works, so it is left out of the
growth tests and the style lab's escalation (scripts/marketer.py Views.at_age), the
winners list (scripts/shelf.py), the music and voice averages (src/music.py, src/tts.py)
and the prune (scripts/prune_videos.py). First use: YouTube's Shorts outage of 2026-12-16
to 22, when the bot's own numbers read as "everything is failing".

    covers(day)        is this air day inside an outage?
    touches(day, n)    is any of the n days after it too? (a day-3 number needs three fair days)
    keep(rows)         the posts.csv rows that aired outside every outage
    lost_days(a, b)    how many days of [a, b] an outage took (both included)

Reading the file never raises: a missing or broken file means "no outages", because a
post, a test or a report must never stop over it (tests/test_outages.py checks the file).
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

FILE = Path(__file__).resolve().parent.parent / "data" / "outages.json"


def _day(value) -> dt.date | None:
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    try:
        return dt.date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def windows(path: Path | None = None) -> list[tuple[dt.date, dt.date]]:
    """[(first day, last day)] of every outage, both included."""
    try:
        entries = json.loads((path or FILE).read_text(encoding="utf-8")).get("outages") or []
    except (OSError, ValueError, AttributeError):
        return []
    out = []
    for e in entries:
        a, b = (_day(e.get("from")), _day(e.get("to"))) if isinstance(e, dict) else (None, None)
        if a and b and a <= b:
            out.append((a, b))
    return out


def covers(day, path: Path | None = None) -> bool:
    d = _day(day)
    return d is not None and any(a <= d <= b for a, b in windows(path))


def touches(day, days: int, path: Path | None = None) -> bool:
    """True when an outage took any day from the air day to `days` later: the views a Short
    had at that age are then the outage's number, not its own."""
    d = _day(day)
    if d is None:
        return False
    last = d + dt.timedelta(days=max(0, int(days)))
    return any(a <= last and d <= b for a, b in windows(path))


def keep(rows: list[dict], key: str = "date", path: Path | None = None) -> list[dict]:
    wins = windows(path)
    out = []
    for r in rows:
        d = _day(r.get(key))
        if d is None or not any(a <= d <= b for a, b in wins):
            out.append(r)
    return out


def lost_days(first, last, path: Path | None = None) -> int:
    a, b = _day(first), _day(last)
    if a is None or b is None:
        return 0
    return sum(covers(a + dt.timedelta(days=n), path) for n in range((b - a).days + 1))
