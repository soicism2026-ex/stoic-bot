"""
The third Short of each air day: a short LIST or a one-minute TRUE STORY.

Owner's decision 2026-12-16 ("Three changes from the growth plan", change 1,
data/decisions.md): the formats that win on other Stoic channels (data/scout.md:
"5 Things You Must NEVER Give A Woman / Stoicism", 780k views; "He Told the Most
Powerful Man to Move", 234k) air as the day's THIRD Short, with every quote still
verbatim and cited. The first two Shorts of the day are untouched; nothing else
changes (painted look, Brian, music, type, posting times).

    data/third_slot.json     the queue (scripts/shelf.py check / add validates it)
    edit_type.third_format_wanted()   the date switch (REEL_THIRD_FORMAT / _FROM)
    pick()                   which entry the third post airs, or None (= the edit)
    as_content()             the entry as an edit's content dict (render, QA, upload)
    narration()              the takes Brian speaks, the gaps, the listen-check script
                             and the on-screen order (src/render.py REEL_THIRD_PLAN)

An entry (`kind` "list" or "story"):

    list   id, kind, hook, title, theme, description, question,
           items [3 x {quote, author, citation, line}], scenes, scenes_emotional
    story  id, kind, hook, title, theme, description, question,
           story (90-130 words, one "{quote}" marker), quote, author, citation,
           lesson (at most 20 words), scenes, scenes_emotional
    both   optional: hook_gold (the hook's red word); story: quote_gold, lesson_red

Narration, list: the hook; then for each item "One." / "Two." / "Three." and the
quote, and its plain-English line; then the subscribe outro (src/tts.py). Story:
the hook; the retelling, with the quote spoken where the marker sits; the lesson;
then the outro. Posts are logged with format "list" / "story3" and experiment
"list:<id>" / "story3:<id>", so the analytics can set them against the edits.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BANK = ROOT / "data" / "third_slot.json"

KINDS = ("list", "story")
FORMAT = {"list": "list", "story": "story3"}          # posts.csv `format`
PREFIX = {"list": "list:", "story": "story3:"}        # posts.csv `experiment`
NUMBERS = ("One", "Two", "Three")
THIRD_POST_INDEX = 2                                  # the third post of an air day: two already aired
QUOTE_MARKER = "{quote}"

# Silences between the takes, in seconds (Brian's natural pace inside each take).
GAP_AFTER_HOOK = 0.35
GAP_QUOTE_LINE = 0.45
GAP_ITEM = 0.6
GAP_AROUND_QUOTE = 0.3
GAP_BEFORE_LESSON = 0.55

DEFAULT_VISUALS = ["ancient columns", "sunrise", "man walking", "mountain peak", "wind trees", "sunset"]
HASHTAGS = ["#stoicism", "#motivation", "#discipline", "#stoic", "#shorts"]


def load() -> list[dict]:
    try:
        return json.loads(BANK.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def experiment(entry: dict) -> str:
    return PREFIX[entry["kind"]] + entry["id"]


def aired(post_rows: list[dict]) -> list[tuple[str, str]]:
    """(kind, id) of every third-slot Short already posted, oldest first, from
    posts.csv's experiment column ("list:<id>" / "story3:<id>")."""
    out = []
    for r in post_rows:
        exp = (r.get("experiment") or "")
        for kind, pre in PREFIX.items():
            if exp.startswith(pre):
                out.append((kind, exp[len(pre):]))
    return out


def wanted_kind(post_rows: list[dict]) -> str:
    """Lists and stories alternate by the third-slot Shorts already aired:
    a list first, then the other kind than the last one aired."""
    done = aired(post_rows)
    if not done:
        return "list"
    return "story" if done[-1][0] == "list" else "list"


def candidates(post_rows: list[dict], bank: list[dict] | None = None) -> list[dict]:
    """Entries that may still air: never aired (by id), not jammed (blocked on
    two separate runs, edits.jammed_ids), and none of their quotes already aired
    in any format (the edits' dedup, src/edits.py)."""
    import edits
    bank = load() if bank is None else bank
    used = {i for _, i in aired(post_rows)}
    jammed = edits.jammed_ids()
    seen = edits._aired_quotes(post_rows)
    return [e for e in bank
            if e.get("kind") in KINDS and e.get("id") not in used and e.get("id") not in jammed
            and not any(edits._already_aired({"quote": q["quote"]}, seen) for q in entry_quotes(e))]


def pick(post_rows: list[dict], posts_today: int, day=None, bank: list[dict] | None = None) -> dict | None:
    """The entry the next post airs, or None (the normal edit airs). Only the
    day's THIRD post (two already aired that air day: the count the slot logic
    uses) and only when the switch is on for the air day. It alternates list and
    story, never repeats an entry, and falls back to the other kind when the
    wanted one has run out; an empty queue is None."""
    import edit_type
    if posts_today != THIRD_POST_INDEX or not edit_type.third_format_wanted(day):
        return None
    left = candidates(post_rows, bank)
    if not left:
        return None
    want = wanted_kind(post_rows)
    return next((e for e in left if e["kind"] == want), None) or left[0]


def next_id(post_rows: list[dict], air_day, cap: int = 3) -> str | None:
    """The id the NEXT post would air as a third-slot Short, for the rehearsal's
    "is the next Short rehearsed?" check (scripts/up_next.py): the air day's
    posts so far are counted from posts.csv, as the live run counts them."""
    done = sum(1 for r in post_rows if r.get("date") == str(air_day))
    e = pick(post_rows, done, air_day) if done < cap else None
    return e["id"] if e else None


def entry_quotes(entry: dict) -> list[dict]:
    """The quotes an entry airs: [{quote, author, citation}] (a list's three, a story's one)."""
    if entry.get("kind") == "list":
        return [{"quote": i.get("quote", ""), "author": i.get("author", ""), "citation": i.get("citation", "")}
                for i in (entry.get("items") or [])]
    return [{"quote": entry.get("quote", ""), "author": entry.get("author", ""),
             "citation": entry.get("citation", "")}]


def story_parts(entry: dict) -> tuple[str, str]:
    """The retelling before and after its verbatim quote."""
    before, _, after = (entry.get("story") or "").partition(QUOTE_MARKER)
    return before.strip(), after.strip()


def story_text(entry: dict) -> str:
    """The retelling as spoken: the quote where its marker sits."""
    return (entry.get("story") or "").replace(QUOTE_MARKER, entry.get("quote", "")).replace("  ", " ").strip()


def hook_sentence(entry: dict) -> str:
    return entry["hook"].strip().rstrip(".!? ") + "."


def narration(entry: dict, source_line=None) -> dict:
    """What Brian says and what the screen shows, in order.

    {"parts": [take, ...], "gaps": [silence after each take but the last],
     "spoken": every word of the narration (the listen-check's script, before
     the subscribe outro), "plan": the on-screen order (REEL_THIRD_PLAN, JSON-ready)}.
    `source_line` turns a citation into the line under the author (edit_type.source_line)."""
    if source_line is None:
        import edit_type
        source_line = edit_type.source_line
    parts, gaps, plan = [hook_sentence(entry)], [], []
    if entry["kind"] == "list":
        for n, item in enumerate(entry["items"]):
            lead = NUMBERS[n] + "."
            gaps.append(GAP_AFTER_HOOK if n == 0 else GAP_ITEM)
            parts.append(f"{lead} {item['quote'].strip()}")
            gaps.append(GAP_QUOTE_LINE)
            parts.append(item["line"].strip())
            plan.append({"t": "q", "lead": lead, "n": str(n + 1), "quote": item["quote"].strip(),
                         "author": item["author"], "source": source_line(item["citation"])})
            plan.append({"t": "c", "text": item["line"].strip(), "n": str(n + 1)})
    else:
        before, after = story_parts(entry)
        quote = entry["quote"].strip()
        parts += [before, quote, after, entry["lesson"].strip()]
        gaps += [GAP_AFTER_HOOK, GAP_AROUND_QUOTE, GAP_AROUND_QUOTE, GAP_BEFORE_LESSON]
        plan += [{"t": "c", "text": before},
                 {"t": "q", "quote": quote, "author": entry["author"],
                  "source": source_line(entry["citation"]), "gold": entry.get("quote_gold", "")},
                 {"t": "c", "text": after},
                 {"t": "c", "text": entry["lesson"].strip(), "red": entry.get("lesson_red") or []}]
    return {"parts": parts, "gaps": gaps, "spoken": " ".join(parts).replace("  ", " "), "plan": plan}


def description(content: dict) -> str:
    """The YouTube description of a third-slot Short: its paragraphs, the
    question for the comments, every quote word for word with its source (the
    channel's promise), the follow line while its test runs, the hashtags."""
    import edits
    e = content["_third"]
    body = (e.get("description") or "").strip()
    ask = (e.get("question") or "").strip()
    blocks = []
    for q in entry_quotes(e):
        src = ", ".join(x for x in (q["author"], q["citation"]) if x)
        blocks.append(f"“{q['quote'].strip()}”\n— {src}")
    if e["kind"] == "list":
        blocks = [f"{n + 1}. {b}" for n, b in enumerate(blocks)]
    parts = [body, edits.QUESTION_LINE.format(question=ask) if ask else "", "\n\n".join(blocks),
             edits.follow_line(), " ".join(content["hashtags"])]
    return "\n\n".join(p for p in parts if p)


def as_content(entry: dict) -> dict:
    """The entry in the shape every edit has (edits.as_content), so the painter,
    the type, QA, upload and the log run unchanged. `format` stays "edit" inside
    the run; it is logged as "list" / "story3"."""
    qs = entry_quotes(entry)
    first = qs[0]
    caption = "\n".join(f"{q['quote']}\n— {q['author']}, {q['citation']}" for q in qs)
    return {
        "theme": entry["theme"],
        "quote": first["quote"],
        "author": first["author"] if entry["kind"] == "story" else "Stoic wisdom",
        "caption": caption,
        "hook": entry["hook"],
        "format": "edit",
        "hashtags": list(HASHTAGS),
        "voiceover_story": "",
        "voiceover_lesson": "",
        "broll_queries": list(DEFAULT_VISUALS),
        "cta": "",
        "pinned_comment": (entry.get("question") or "").strip(),
        "callout_words": [],
        "_edit_id": entry["id"],
        "_citation": first["citation"],
        "_description": entry.get("description", ""),
        "_question": entry.get("question", ""),
        "_topical": None,
        "_search": None,
        "_searchUse": None,
        "_scenes": [s for s in (entry.get("scenes") or []) if isinstance(s, str) and s.strip()],
        "_scenes_emotional": [s for s in (entry.get("scenes_emotional") or []) if isinstance(s, str) and s.strip()],
        "_explain": "",
        "_explain_red": [],
        "_pitch": "",
        "_third": entry,
        "_third_kind": entry["kind"],
    }


def log_fields(entry: dict) -> dict:
    """What posts.csv records for a third-slot Short: its format, the experiment
    "list:<id>" / "story3:<id>", and every quote (so no edit ever airs the same
    line later: edits.pick reads the quote column) with its authors."""
    qs = entry_quotes(entry)
    return {"content_format": FORMAT[entry["kind"]], "experiment": experiment(entry),
            "quote": " | ".join(q["quote"].strip() for q in qs),
            "author": " / ".join(dict.fromkeys(q["author"] for q in qs))}
