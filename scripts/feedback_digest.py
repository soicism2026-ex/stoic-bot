#!/usr/bin/env python3
"""The feedback round's digest (owner 2026-12-02): the comments viewers left
(data/audience_comments.csv) on the Shorts that aired in the window
(data/feedback_ask.json), grouped by Short (its hook as title and its quote,
from data/posts.csv), most-liked first. Writes data/feedback_digest.md and one
HQ outbox line.  python3 scripts/feedback_digest.py [--no-outbox]"""
from __future__ import annotations

import argparse
import csv
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import audience_comments  # noqa: E402
import feedback_ask  # noqa: E402

OUT = ROOT / "data" / "feedback_digest.md"


def window_shorts(posts_csv: Path, win) -> list[dict]:
    """The window's Shorts from posts.csv, oldest first."""
    rows = []
    with open(posts_csv, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r.get("video_id") and win[0].isoformat() <= r.get("date", "") <= win[1].isoformat():
                rows.append(r)
    return sorted(rows, key=lambda r: r["date"])


def group(shorts: list[dict], comments: list[dict]) -> list[dict]:
    """[{short, comments}] per Short, comments most-liked first (then oldest)."""
    by_vid: dict[str, list[dict]] = {}
    for c in comments:
        by_vid.setdefault(c["video_id"], []).append(c)

    def likes(c):
        try:
            return int(c.get("like_count") or 0)
        except ValueError:
            return 0
    out = []
    for s in shorts:
        cs = sorted(by_vid.get(s["video_id"], []), key=lambda c: (-likes(c), c.get("published_at", "")))
        out.append({"short": s, "comments": cs})
    return out


def render(groups: list[dict], win) -> str:
    total = sum(len(g["comments"]) for g in groups)
    lines = [f"# Audience feedback, {win[0]} to {win[1]}", "",
             f"{total} comment(s) on {len(groups)} Short(s). No author names are kept. Most-liked first.", ""]
    for g in groups:
        s = g["short"]
        lines += [f"## {s['date']}: {s.get('hook') or s['video_id']}",
                  f"> {s.get('quote', '').strip()} ({s.get('author', '')})",
                  f"https://youtube.com/shorts/{s['video_id']}  -  {len(g['comments'])} comment(s)", ""]
        for c in g["comments"]:
            lines.append(f"- [{c.get('like_count') or 0} likes] {c['text']}")
        if not g["comments"]:
            lines.append("- (no comments yet)")
        lines.append("")
    return "\n".join(lines)


def build(posts_csv: Path | None = None, comments_csv: Path | None = None, out: Path | None = None):
    win = feedback_ask.window()
    if not win:
        raise SystemExit("data/feedback_ask.json has no window")
    shorts = window_shorts(posts_csv or ROOT / "data" / "posts.csv", win)
    vids = {s["video_id"] for s in shorts}
    comments = [c for c in audience_comments.read(comments_csv) if c.get("video_id") in vids]
    groups = group(shorts, comments)
    (out or OUT).write_text(render(groups, win), encoding="utf-8")
    return groups, len(comments), win


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-outbox", action="store_true")
    ns = ap.parse_args(argv)
    groups, n, _win = build()
    print(f"{n} comment(s) on {len(groups)} Short(s) -> {OUT.relative_to(ROOT)}")
    if not ns.no_outbox:
        text = (f"Audience feedback: {n} comments on the {len(groups)} feedback Shorts; "
                "the digest is in data/feedback_digest.md.")
        subprocess.run([sys.executable, str(ROOT / "scripts" / "hq_outbox.py"), "log", "--who", "Cicero",
                        "--kind", "done", "--text", text], check=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
