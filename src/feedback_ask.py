"""The feedback round (owner 2026-12-02: "ask our audience in the enxt shorts
what they want to see next to get actual feedback on the videos tell them to
share in the comments what you enjoyed"). For the Shorts that AIR from
`from` to `to` (inclusive, data/feedback_ask.json), Brian asks, the pinned
comment asks and the description's question line asks the same thing. Keyed
to the AIR day (airday.today(): the post's own day, or a rehearsal's
REEL_TODAY), so a rehearsal matches the live post. Outside the window every
helper returns "" / False and nothing changes."""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import airday

CONFIG = Path(__file__).resolve().parent.parent / "data" / "feedback_ask.json"


def _load() -> dict:
    try:
        return json.loads(CONFIG.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001  no file / bad file = off
        return {}


def window(cfg: dict | None = None):
    cfg = _load() if cfg is None else cfg
    try:
        return dt.date.fromisoformat(cfg["from"]), dt.date.fromisoformat(cfg["to"])
    except Exception:  # noqa: BLE001
        return None


def active(day=None) -> bool:
    win = window()
    if not win:
        return False
    day = day or airday.today()
    if isinstance(day, dt.datetime):
        day = day.date()
    return win[0] <= day <= win[1]


def _text(key: str, day=None) -> str:
    return str(_load().get(key) or "").strip() if active(day) else ""


def spoken(day=None) -> str:
    """The line Brian says, or "" outside the window."""
    return _text("spoken", day)


def pinned(day=None) -> str:
    """The pinned comment, or "" outside the window."""
    return _text("pinned", day)


def description(day=None) -> str:
    """The description's question line, or "" outside the window."""
    return _text("description", day)
