"""Checks the novel's text (product/stoic-reset/book/days.json).

    python3 product/stoic-reset/check_book.py [--partial]

Every day must have the fields of Day 1: a story of 450-650 words (Day 1, the
model, is shorter: at least 400), the index of the paragraph the passage follows,
a letter (the Stoic passage, an EXACT contiguous substring of the named source
text in data/sources/ once whitespace is normalised; a cite that names the
translator; an optional pencilled margin note of at most 8 words), one practice
and three prompts. The ancient words are never invented or altered.

--partial lets days that are still stubs (title only) wait at the end of the
book while it is being written part by part; they must come after every
finished day.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
DAYS = HERE / "book" / "days.json"
SOURCES = {
    "Marcus Aurelius": ("marcus_long.txt", "George Long"),
    "Epictetus": ("epictetus_long.txt", "George Long"),
    "Seneca": ("seneca_gummere.txt", "Richard M. Gummere"),
}
STORY_WORDS = (450, 650)
STORY_WORDS_DAY1 = (400, 650)
MARGIN_MAX_WORDS = 8
FIELDS = ("n", "title", "story", "letterAfter", "letter", "practice", "prompts")
_cache: dict[str, str] = {}


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def _source(name: str) -> str:
    if name not in _cache:
        _cache[name] = _norm((ROOT / "data" / "sources" / name).read_text(encoding="utf-8"))
    return _cache[name]


def day_problems(d: dict) -> list[str]:
    n = d.get("n")
    out: list[str] = []
    for k in FIELDS:
        if k not in d:
            out.append(f"Day {n}: missing {k}")
    if out:
        return out
    story = d["story"]
    if not isinstance(story, list) or not story or not all(isinstance(p, str) and p.strip() for p in story):
        return [f"Day {n}: story must be a list of paragraphs"]
    words = len(" ".join(story).split())
    lo, hi = STORY_WORDS_DAY1 if n == 1 else STORY_WORDS
    if not lo <= words <= hi:
        out.append(f"Day {n}: story is {words} words; {lo}-{hi}")
    la = d["letterAfter"]
    if not isinstance(la, int) or not 0 <= la < len(story) - 1:
        out.append(f"Day {n}: letterAfter {la} must name a paragraph that is not the last")
    let = d["letter"]
    if not isinstance(let, dict) or not all(isinstance(let.get(k), str) and let[k].strip() for k in ("text", "cite")):
        return out + [f"Day {n}: letter needs text and cite"]
    cite = let["cite"]
    src = next((v for k, v in SOURCES.items() if cite.startswith(k)), None)
    if src is None:
        out.append(f"Day {n}: cite must start with Marcus Aurelius, Epictetus or Seneca")
    else:
        fname, translator = src
        if translator not in cite:
            out.append(f"Day {n}: cite must name the translator ({translator})")
        text = _norm(let["text"])
        if "​" in let["text"]:
            out.append(f"Day {n}: passage has a zero-width space")
        if text != let["text"]:
            out.append(f"Day {n}: passage has stray whitespace")
        if text not in _source(fname):
            out.append(f"Day {n}: passage is not word for word in {fname}")
        if len(re.findall(r"[.!?;:](?:\s|$)", text)) > 5:
            out.append(f"Day {n}: passage is longer than four sentences")
    m = let.get("margin")
    if m is not None and (not isinstance(m, str) or len(m.split()) > MARGIN_MAX_WORDS):
        out.append(f"Day {n}: margin is at most {MARGIN_MAX_WORDS} words")
    if not isinstance(d["practice"], str) or len(d["practice"].split()) < 10:
        out.append(f"Day {n}: practice is one thing with a shape (a sentence)")
    pr = d["prompts"]
    if not isinstance(pr, list) or len(pr) != 3 or not all(isinstance(p, str) and "?" in p for p in pr):
        out.append(f"Day {n}: three prompts, each with a question")
    return out


def check(book: dict, partial: bool = False) -> list[str]:
    days = book.get("days", [])
    out: list[str] = []
    if len(days) != 30 or [d.get("n") for d in days] != list(range(1, 31)):
        return ["the book has thirty days, numbered 1-30, in order"]
    seen_stub = False
    for d in days:
        stub = "story" not in d
        if stub:
            if not partial:
                out.append(f"Day {d['n']}: still a stub")
            seen_stub = True
            continue
        if seen_stub:
            out.append(f"Day {d['n']}: written after a stub")
        out += day_problems(d)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--partial", action="store_true")
    ns = ap.parse_args(argv)
    book = json.loads(DAYS.read_text(encoding="utf-8"))
    problems = check(book, partial=ns.partial)
    done = sum(1 for d in book["days"] if "story" in d)
    for p in problems:
        print(p)
    print(f"{done} of 30 days written; {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
