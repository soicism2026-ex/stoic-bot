"""What viewers write (owner 2026-12-02, the feedback round): every top-level
comment scripts/reply_to_comments.py fetches on a Short posted from FROM_DAY is
kept in data/audience_comments.csv, so the owner can see what people enjoyed
and what they want next. Privacy: the text, its likes and its times only, NO
author name and NO channel id. Deduped by comment_id; rows are never deleted."""
from __future__ import annotations

import csv
import datetime as dt
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSV = ROOT / "data" / "audience_comments.csv"
FIELDS = ["fetched", "video_id", "comment_id", "published_at", "like_count", "text"]
FROM_DAY = dt.date(2026, 12, 2)         # Shorts posted from this day on


def feedback_video_ids(posts_csv: Path | None = None, since: dt.date = FROM_DAY) -> set[str]:
    p = posts_csv or ROOT / "data" / "posts.csv"
    out: set[str] = set()
    try:
        with open(p, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                try:
                    if dt.date.fromisoformat(r.get("date", "")) >= since and r.get("video_id"):
                        out.add(r["video_id"])
                except ValueError:
                    continue
    except OSError:
        pass
    return out


def known_ids(path: Path | None = None) -> set[str]:
    try:
        with open(path or CSV, newline="", encoding="utf-8") as f:
            return {r["comment_id"] for r in csv.DictReader(f) if r.get("comment_id")}
    except OSError:
        return set()


def row_from_item(item: dict, video_id: str, fetched: dt.date | None = None) -> dict | None:
    """A CSV row from a commentThreads item; never touches the author fields."""
    try:
        top = item["snippet"]["topLevelComment"]
        snip = top["snippet"]
        cid = top["id"]
    except (KeyError, TypeError):
        return None
    text = " ".join(str(snip.get("textOriginal") or snip.get("textDisplay") or "").split())
    if not cid or not text:
        return None
    return {"fetched": (fetched or dt.date.today()).isoformat(), "video_id": video_id,
            "comment_id": cid, "published_at": snip.get("publishedAt", ""),
            "like_count": int(snip.get("likeCount") or 0), "text": text}


def store(rows: list[dict], path: Path | None = None) -> int:
    """Append the rows whose comment_id is new; returns how many were added."""
    path = path or CSV
    seen = known_ids(path)
    fresh = []
    for r in rows:
        if r and r["comment_id"] not in seen:
            seen.add(r["comment_id"])
            fresh.append(r)
    if not fresh:
        return 0
    new_file = not path.exists() or path.stat().st_size == 0
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        if new_file:
            w.writeheader()
        w.writerows(fresh)
    return len(fresh)


def read(path: Path | None = None) -> list[dict]:
    try:
        with open(path or CSV, newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))
    except OSError:
        return []
