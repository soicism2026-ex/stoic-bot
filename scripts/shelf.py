"""The quote shelf: how many days of verified edits are left, and the one door
new quotes come in through.

    python scripts/shelf.py status            # runway: fresh quotes, days left, per author
    python scripts/shelf.py status --json     # the same, for scripts/hq_snapshot.py
    python scripts/shelf.py winners           # aired edits by views: write more like the top
    python scripts/shelf.py check new.json    # every rule a new quote must pass; writes nothing
    python scripts/shelf.py add new.json      # check, then append the ones that pass
                                              # (entries with a "kind" key, the third slot's short lists and
                                              # one-minute true stories, go to data/third_slot.json instead)

Why it exists (2026-10-23): the edit bank had 36 unused quotes, 18 days at 2
posts a day; the story bank had 1; and the last fallback, generated content,
needs Anthropic API credit the account did not have. Nothing watched that
runway, so the channel would have gone quiet around 2026-11-10 while every bot
still reported success. The Librarian, a weekly Claude shift (CLAUDE.md "Quote
shelf"), keeps it at TARGET_DAYS or more; the HQ shows the runway and warns
below WARN_DAYS.

A new quote passes only if ALL of these hold (each one is a past failure or a
standing rule):
  * verbatim in the public-domain source, and cited where the source has it
    (scripts/validate_quotes.py; the bank once cited Letter 104 for a line
    that is only in Letter 28)
  * never aired in any format, and not overlapping a quote already shelved
    (rising_to_work re-aired a 2026-09-03 quote on 2026-10-19)
  * short enough for a ~15 s edit, with a hook of at most 9 words
  * stock searches are short keywords, and people shots ask for a man
    (doctrine §1; tests/test_edits.py)
  * no shame in the hook (doctrine §5)
  * a description and a question in the owner's style (2026-11-06, a viral
    Short's description he sent "as inspiration for our next shorts"): 2-3
    short paragraphs that speak to the viewer about his own life, and one
    question for the comments; no links, hashtags or shame
  * optional `scenes` (Plutarch, docs/scene_writing.md): 6-8 paintable shots,
    validated by scene_problems(). The gold words for the type live in ONE
    place, data/edit_type.json (Callimachus; tests/test_edit_type.py)
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
import airday  # noqa: E402
import edits  # noqa: E402
import outages  # noqa: E402
import painter  # noqa: E402
import third_slot  # noqa: E402
import prompt_lint  # noqa: E402
import validate_quotes as vq  # noqa: E402

TARGET_DAYS = 30      # the Librarian tops the shelf up to this
WARN_DAYS = 14        # the HQ raises an alert below this

AUTHORS = {"Marcus Aurelius", "Seneca", "Epictetus"}
THEMES = {"discipline", "control", "resilience", "time", "fear", "desire", "anger",
          "mortality", "ego", "friendship", "adversity", "duty"}
CITATION = {
    "Marcus Aurelius": re.compile(r"^Meditations \d{1,2}\.\d{1,3}, trans\. George Long$"),
    "Seneca": re.compile(r"^(?:Moral Letters \d{1,3}, trans\. Richard M\. Gummere"
                         r"|Of Anger [123]\.\d{1,2}, trans\. Aubrey Stewart"
                         r"|Of the Shortness of Life \d{1,2}, trans\. Aubrey Stewart"
                         r"|Of Providence \d, trans\. Aubrey Stewart)$"),
    "Epictetus": re.compile(r"^(?:Discourses [IV]{1,3}\.\d{1,2}|Enchiridion \d{1,2}), "
                            r"trans\. George Long$"),
    # The third daily Short's two extra sources (decisions 2026-12-16; sources in
    # data/sources, checked by validate_quotes): numbers exactly as the source marks
    # them. Diogenes Laertius, trans. C. D. Yonge: book, then the chapter inside the
    # Life (Roman numerals restart under each "LIFE OF NAME."), then the Life:
    # "Lives of the Philosophers 6.2 (Diogenes), trans. C. D. Yonge". Plutarch's
    # Life of Alexander, trans. Aubrey Stewart: its chapter, "Life of Alexander 14".
    # A speaker's line carries "quoted by <author of the book>, " in front, as the bot
    # always credits a speaker quoted inside another author's work ("Agrippinus, quoted
    # by Epictetus, Discourses I.1"): the lead is required whenever the speaker is not
    # the book's own author (_quote_source_problems), never allowed to name the wrong book.
    "Diogenes Laertius": re.compile(r"^(?:quoted by Diogenes Laertius, )?Lives of the Philosophers [67]\.\d{1,3} "
                                    r"\([A-Z][a-z]+\), trans\. C\. D\. Yonge$"),
    "Plutarch": re.compile(r"^(?:quoted by Plutarch, )?Life of Alexander \d{1,2}, trans\. Aubrey Stewart$"),
}
KEYS = ["id", "author", "citation", "quote", "hook", "theme", "description", "question", "visuals"]
# Plutarch's scene-writer fields (docs/scene_writing.md): optional, in this order
# after KEYS. Older quotes have none; the painter and the typographer read them.
SCENE_KEYS = ["scenes", "scenes_emotional"]
# The plain-English explanation and the journal pitch (owner 2026-11-29):
# optional, and anywhere after KEYS (Varro writes them; explain_problems()).
EXPLAIN_KEYS = ["explain", "explain_red", "pitch"]
# Which hook experiment a quote carries (Cicero's test, 2026-12-06): "hookSet": "hard-1"; anywhere after KEYS.
HOOKSET_KEYS = ["hookSet"]
# The owner's own thoughts (2026-11-19): optional, between KEYS and scenes; src/edits.py airs them first.
PERSONAL_KEYS = ["personal"]
# Air this quote on the FIRST post of one chosen day (owner 2026-12-20, topical Shorts): "air_day": "2026-12-21";
# optional, anywhere after KEYS. src/edits.py airs it ahead of every other pick that day, once.
AIRDAY_KEYS = ["air_day"]
# The same words tests/test_edits.py checks: these return women's fitness
# footage unless the query names a man.
PEOPLE = {"boxer", "boxing", "training", "weight", "weightlifting", "lifting",
          "running", "runner", "eyes", "breathing", "punching"}
SHAME = ("pathetic", "loser", "worthless", "coward", "nobody is coming",
         "nobody's coming", "no one is coming", "no one's coming")
QUOTE_WORDS = (3, 36)   # "Everywhere means nowhere." (3) to the bank's longest (36, ~13 s read)
DESC_WORDS = (35, 95)   # the owner's example is 82 words in 3 paragraphs
QUESTION_CHARS = 100    # one line in the comments
TAGS = re.compile(r"https?://|www\.|#\w|@\w|[<>]")   # YouTube refuses < and >


def _rows() -> list[dict]:
    p = ROOT / "data" / "posts.csv"
    with open(p, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def posts_per_day() -> int:
    return airday.live_cap()


def _fresh(bank: list[dict], rows: list[dict]) -> list[dict]:
    used, jammed, aired = edits._used(rows), edits.jammed_ids(), edits._aired_quotes(rows)
    return [q for q in bank if q["id"] not in used and q["id"] not in jammed
            and not edits._already_aired(q, aired)]


def status(today: dt.date | None = None, rows: list[dict] | None = None,
           bank: list[dict] | None = None) -> dict:
    today = today or dt.datetime.now(dt.timezone.utc).date()
    rows = _rows() if rows is None else rows
    bank = edits.load() if bank is None else bank
    fresh = _fresh(bank, rows)
    per_day = posts_per_day()
    days = len(fresh) // per_day
    by_author = {a: sum(1 for q in fresh if q["author"] == a) for a in sorted(AUTHORS)}
    return {
        "left": len(fresh),
        "perDay": per_day,
        "days": days,
        "runsOut": (today + dt.timedelta(days=days)).isoformat(),
        "byAuthor": by_author,
        "target": TARGET_DAYS,
        "warn": WARN_DAYS,
        "low": days < WARN_DAYS,
        "toTarget": max(0, TARGET_DAYS * per_day - len(fresh)),
    }


def _norm(t: str) -> str:
    return edits._norm(t)


NUMBER_WORD = third_slot.NUMBERS


def description_problems(q: dict) -> list[str]:
    """What is wrong with a quote's description and question (empty = fine):
    the layout of the owner's example, short, and kind (doctrine §5)."""
    out = []
    d, ask = q.get("description"), q.get("question")
    if not isinstance(d, str) or not d.strip():
        out.append("description: 2-3 short paragraphs about the viewer's own life")
    else:
        paras = d.split("\n\n")
        if not 2 <= len(paras) <= 3 or any(not p.strip() or "\n" in p for p in paras):
            out.append("description: 2-3 paragraphs, each one line, a blank line between them")
        n = len(d.split())
        if not DESC_WORDS[0] <= n <= DESC_WORDS[1]:
            out.append(f"description is {n} words; {DESC_WORDS[0]}-{DESC_WORDS[1]}")
        if TAGS.search(d):
            out.append("description: no links, hashtags, @names, < or > (the hashtags and links are added)")
    if not isinstance(ask, str) or not ask.strip():
        out.append("question: one question for the comments")
    else:
        if not ask.endswith("?") or "\n" in ask or len(ask) > QUESTION_CHARS or len(ask.split()) < 4:
            out.append(f"question: one line, 4+ words, at most {QUESTION_CHARS} characters, ending in '?'")
        if TAGS.search(ask):
            out.append("question: no links, hashtags, @names, < or >")
    text = f"{d if isinstance(d, str) else ''} {ask if isinstance(ask, str) else ''}".lower()
    if any(s in text for s in SHAME):
        out.append("description or question shames the viewer (doctrine §5)")
    return out


# --- scene fields (docs/scene_writing.md) -----------------------------------
CAST = {"marcus", "seneca", "epictetus", "man"}
SCENE_COUNT = (6, 8)
SCENE_WORDS = (8, 45)
# The code adds the look (colour, cinematic, painterly); a shot that names one fights it.
STYLE_WORDS = re.compile(
    r"\b(cinematic|4k|8k|hdr|photo-?realistic|hyper-?realistic|painting|painterly|"
    r"illustration|artstation|render(ed|ing)?|film grain|grainy|black and white|monochrome|"
    r"sepia|bokeh|lens flare|masterpiece|highly detailed|style of)\b", re.I)
# "not red" renders red: a shot says what is there, never what is not.
NEGATION = re.compile(r"\b(no|not|without|never|nor|none|nothing|nobody|neither|\w+n't)\b", re.I)
# The shot must name a physical light source (doctrine §6; the painter needs one).
LIGHT = re.compile(
    r"\b(lamps?|lamplight|lamplit|torch(es|light|lit)?|golden hour|moonlit|candles?|candlelight|firelight|fire|brazier|hearth|"
    r"embers|flames?|moonlight|sun|sunrise|sunset|sunlight|sunlit|dawn|dusk|daylight|noon|"
    r"overcast|window|doorway|skylight|lightning)\b", re.I)
# Rule 8 (the emotional look): shot 1 is a face, close, with one clear emotion.
FACE_OPENER = re.compile(r"\b(close-up|tight close-up|extreme close-up)\b", re.I)
EMOTION_WORD = re.compile(r"\b(grief|grieving|rage|raging|fury|furious|resolve|resolute|awe|fear|fearful|"
                          r"terror|longing|despair|shame|sorrow|tears|tearful|defiant|defiance|anguish|"
                          r"wonder|dread|anger|angry|devastated|weeping|clenched|haunted|calm|peace)\b", re.I)
STATUE_OPENER = re.compile(r"\b(statue|bust|sculpture|monument)\b", re.I)
TOKEN = re.compile(r"\{(\w+)\}")


def scene_problems(q: dict) -> list[str]:
    """Rules for `scenes`, and for `scenes_emotional` (the emotional look's
    face-first shots, rule 8), when present (optional: older quotes have none)."""
    out = list(_scene_problems(q, "scenes"))
    out += _scene_problems(q, "scenes_emotional")
    return out


def _scene_problems(q: dict, key: str) -> list[str]:
    out = []
    if key not in q:
        return out
    sc = q.get(key)
    if sc is not None:
        if not isinstance(sc, list) or not all(isinstance(s, str) for s in sc):
            out.append(f"{key}: a list of strings")
        else:
            lo, hi = SCENE_COUNT
            if not lo <= len(sc) <= hi:
                out.append(f"{key}: {lo}-{hi} shots, got {len(sc)}")
            if len({s.strip().lower() for s in sc}) != len(sc):
                out.append(f"{key}: two shots are identical")
            for i, s in enumerate(sc, 1):
                tag = f"{key} shot {i}"
                n = len(s.split())
                if not SCENE_WORDS[0] <= n <= SCENE_WORDS[1]:
                    out.append(f"{tag}: {n} words; one paintable shot is {SCENE_WORDS[0]}-{SCENE_WORDS[1]}")
                toks = TOKEN.findall(s)
                bad = sorted({t for t in toks if t not in CAST})
                if bad:
                    out.append(f"{tag}: unknown cast token {bad}; use {sorted('{' + c + '}' for c in CAST)}")
                if len(toks) > 2:
                    out.append(f"{tag}: more than two people ({len(toks)}) in one shot")
                plain = TOKEN.sub(" ", s)
                if re.search(r"[{}]", plain):
                    out.append(f"{tag}: stray brace")
                m = STYLE_WORDS.search(plain)
                if m:
                    out.append(f"{tag}: style word '{m.group(0)}': the code adds the look")
                m = NEGATION.search(plain)
                if m:
                    out.append(f"{tag}: negation '{m.group(0)}': say what is there, not what is not")
                if prompt_lint._has(prompt_lint.TEXT_ASK, plain):
                    out.append(f"{tag}: asks for writing, signs or words: image models garble letters")
                for a in prompt_lint.ANACHRONISMS:
                    if re.search(r"\b" + re.escape(a) + r"\b", plain, re.I):
                        out.append(f"{tag}: '{a}' did not exist in the ancient world")
                why = painter.refused(s)
                if why:
                    out.append(f"{tag}: the painter refuses it ({why[:80]}) and paints a stock template instead")
                if not LIGHT.search(plain):
                    out.append(f"{tag}: name a physical light source (oil lamp, torchlight, dawn, overcast noon...)")
                if key == "scenes_emotional" and i == 1 and not (FACE_OPENER.search(plain) and EMOTION_WORD.search(plain) and toks):
                    out.append(f"{tag}: the opener is a close-up of a named person's face showing one clear emotion (rule 8)")
                if i == 1 and STATUE_OPENER.search(plain):
                    out.append("scene 1: the stopper is a person in a situation, never a statue")
    return out


def keys_in_order(q: dict) -> bool:
    """KEYS first, in order; then personal / scenes / scenes_emotional in that
    order; the explain keys may sit anywhere after KEYS."""
    allk = list(q.keys())
    free = EXPLAIN_KEYS + HOOKSET_KEYS + AIRDAY_KEYS
    if any(k in free for k in allk[:len(KEYS)]):
        return False
    keys = [k for k in allk if k not in free]
    return keys == KEYS + [k for k in PERSONAL_KEYS + SCENE_KEYS if k in q]


# ---- `explain` and `pitch` (owner 2026-11-29, doctrine §12) -----------------
EXPLAIN_WORDS = (25, 35)
PITCH_WORDS = (10, 24)
EXPLAIN_RED_MAX = 2
QUOTE_MARKS = re.compile("[\"\u201c\u201d\u00ab\u00bb]")
ARCHAIC = re.compile(r"\b(thee|thou|thy|thine|doth|hath)\b", re.I)
EXPLAIN_OPENERS = ("this quote", "he means", "in other words")
PITCH_BANNED = re.compile(
    r"\b(will change|guarantee[ds]?|forever|overnight|instantly|last chance|limited|only today|hurry|"
    r"spots left|transform\w*)\b|100\s*%", re.I)
DAY_CLAIM = re.compile(r"\bday\s*\d+", re.I)   # "Day one" is allowed; "Day 9" is a claim


def _word_key(w: str) -> str:
    return re.sub(r"[^a-z0-9]", "", w.lower())


def explain_problems(q: dict) -> list[str]:
    """Rules for `explain`, `pitch` and `explain_red`, applied only to the
    fields that are present: a quote without them airs in today's format."""
    out = []
    if "explain" in q:
        e = q["explain"]
        if not isinstance(e, str) or not e.strip():
            out.append("explain: a non-empty string")
        else:
            n = len(e.split())
            if not EXPLAIN_WORDS[0] <= n <= EXPLAIN_WORDS[1]:
                out.append(f"explain is {n} words; {EXPLAIN_WORDS[0]}-{EXPLAIN_WORDS[1]}")
            if QUOTE_MARKS.search(e):
                out.append("explain: no quotation marks (the quote was just read)")
            if ARCHAIC.search(e):
                out.append("explain: plain modern English, no thee/thou/thy/thine/doth/hath")
            low = e.strip().lower()
            author = str(q.get("author", "")).strip().lower()
            if any(low.startswith(o) for o in EXPLAIN_OPENERS):
                out.append("explain: do not open with 'This quote', 'He means' or 'In other words'")
            if author and (low.startswith(author) or low.startswith(author.split()[0] + " ")):
                out.append("explain: do not open with the author's name")
    if "explain_red" in q:
        red = q["explain_red"]
        if "explain" not in q:
            out.append("explain_red needs explain")
        elif not isinstance(red, list) or not all(isinstance(w, str) and w.strip() for w in red):
            out.append("explain_red: a list of words")
        else:
            if len(red) > EXPLAIN_RED_MAX:
                out.append(f"explain_red: at most {EXPLAIN_RED_MAX} words")
            have = {_word_key(w) for w in str(q["explain"]).split()}
            for w in red:
                if len(w.split()) != 1 or _word_key(w) not in have:
                    out.append(f"explain_red '{w}' is not a single word of explain")
    if "pitch" in q:
        p = q["pitch"]
        if not isinstance(p, str) or not p.strip():
            out.append("pitch: a non-empty string")
        else:
            n = len(p.split())
            if not PITCH_WORDS[0] <= n <= PITCH_WORDS[1]:
                out.append(f"pitch is {n} words; {PITCH_WORDS[0]}-{PITCH_WORDS[1]}")
            if "stoic reset" not in p.lower():
                out.append("pitch must name 'Stoic Reset'")
            m = PITCH_BANNED.search(p)
            if m:
                out.append(f"pitch: no '{m.group(0)}' (true, no promises: decisions 2026-11-24)")
            if DAY_CLAIM.search(p):
                out.append("pitch: no 'Day <number>' claims")
    return out


def problems(q: dict, bank: list[dict], rows: list[dict], batch_ids: set | None = None) -> list[str]:
    """Every rule this candidate breaks; an empty list means it may go on the shelf."""
    out = []
    if not keys_in_order(q):
        out.append(f"keys must be exactly {KEYS} in that order (then optionally {PERSONAL_KEYS + SCENE_KEYS}, "
                   f"and {EXPLAIN_KEYS} anywhere after)")
        if not all(k in q for k in KEYS):
            return out
    qid = q["id"]
    if "personal" in q and q["personal"] is not True:
        out.append('personal: true or leave it out')
    if "air_day" in q:
        ad = q["air_day"]
        try:
            ok = isinstance(ad, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", ad) and dt.date.fromisoformat(ad)
        except ValueError:
            ok = False
        if not ok:
            out.append('air_day: a real date as "YYYY-MM-DD" or leave it out')
        elif any(b.get("air_day") == ad for b in bank):
            out.append(f"air_day {ad} already belongs to another shelf entry")
    if not re.fullmatch(r"[a-z][a-z0-9_]{2,40}", qid or ""):
        out.append("id: lowercase words joined by underscores")
    if qid in {b["id"] for b in bank} or (batch_ids and qid in batch_ids):
        out.append("id already taken")
    if q["author"] not in AUTHORS:
        out.append(f"author must be one of {sorted(AUTHORS)}")
        return out
    if not CITATION[q["author"]].match(q["citation"] or ""):
        out.append("citation format, e.g. 'Meditations 4.24, trans. George Long', "
                   "'Moral Letters 28, trans. Richard M. Gummere', "
                   "'Of Anger 3.36, trans. Aubrey Stewart', "
                   "'Of the Shortness of Life 3, trans. Aubrey Stewart', "
                   "'Discourses II.1, trans. George Long' or 'Enchiridion 5, trans. George Long'")
    if vq.check(q["quote"], q["author"]) != "ok":
        out.append("quote is not word for word in the source text")
    else:
        c = vq.check_citation(q["quote"], q["author"], q["citation"])
        if c != "ok":
            out.append(f"citation: {c if c.startswith('WRONG') else 'cannot be located in the source'}")
    n = len(q["quote"].split())
    if not QUOTE_WORDS[0] <= n <= QUOTE_WORDS[1]:
        out.append(f"quote is {n} words; an edit holds {QUOTE_WORDS[0]}-{QUOTE_WORDS[1]}")
    if edits._already_aired(q, edits._aired_quotes(rows)):
        out.append("this quote already aired")
    key = _norm(q["quote"])
    for b in bank:
        other = _norm(b["quote"])
        if key[:50] in other or other[:50] in key:
            out.append(f"overlaps the shelved quote '{b['id']}'")
            break
    for tb in third_slot.load():           # a quote airs once, in any format (the third slot's too)
        if any(key[:50] in _norm(tq["quote"]) or _norm(tq["quote"])[:50] in key
               for tq in third_slot.entry_quotes(tb)):
            out.append(f"overlaps the third-slot entry '{tb['id']}'")
            break
    hw = len(q["hook"].split())
    if not 2 <= hw <= 9:
        out.append(f"hook is {hw} words; 2-9")
    if any(s in q["hook"].lower() for s in SHAME):
        out.append("hook shames the viewer (doctrine §5)")
    if q["theme"] not in THEMES:
        out.append(f"theme must be one of {sorted(THEMES)}")
    out += description_problems(q)
    out += scene_problems(q)
    out += explain_problems(q)
    vis = q["visuals"]
    if not isinstance(vis, list) or not 6 <= len(vis) <= 10:
        out.append("visuals: 6-10 shots")
        return out
    stills = [v for v in vis if v.startswith("still:")]
    if not 1 <= len(stills) <= 3:
        out.append("visuals: 1-3 'still:' shots, the rest stock video")
    for v in vis:
        if v.startswith("still:"):
            continue
        if len(v.split()) > 3:
            out.append(f"stock search '{v}' is over 3 words: Pixabay matches tags, not sentences")
        if PEOPLE & set(v.split()) and v.split()[0] not in ("man", "men", "old"):
            out.append(f"stock search '{v}' shows people: start it with 'man'")
    return out


def check(cands: list[dict], bank: list[dict] | None = None,
          rows: list[dict] | None = None) -> tuple[list[dict], list[tuple[str, list[str]]]]:
    bank = edits.load() if bank is None else bank
    rows = _rows() if rows is None else rows
    good, bad, seen = [], [], set()
    for q in cands:
        why = problems(q, bank + good, rows, seen)
        seen.add(q.get("id"))
        if why:
            bad.append((q.get("id", "?"), why))
        else:
            good.append(q)
    return good, bad


def winners(rows: list[dict] | None = None, stats: list[dict] | None = None,
            now: dt.datetime | None = None, days: int = 21, min_age_hours: int = 48) -> list[dict]:
    """Aired edits from the last `days`, at least `min_age_hours` old (views
    settle in the first two days), most viewed first: doctrine §4, multiply
    the winner. Reach grew over October, so compare within this window only."""
    now = now or dt.datetime.now(dt.timezone.utc)
    rows = _rows() if rows is None else rows
    if stats is None:
        p = ROOT / "data" / "analytics.csv"
        with open(p, newline="", encoding="utf-8") as fh:
            stats = list(csv.DictReader(fh))
    latest: dict[str, dict] = {}
    for a in stats:
        vid = a.get("video_id")
        if vid and (vid not in latest or (a.get("pulled_on") or "") >= (latest[vid].get("pulled_on") or "")):
            latest[vid] = a
    bank = {q["id"]: q for q in edits.load()}
    out = []
    for r in rows:
        exp = r.get("experiment") or ""
        a = latest.get(r.get("video_id") or "")
        if not exp.startswith("edit:") or not a or not a.get("published_at"):
            continue
        if outages.covers(r.get("date")):
            continue               # YouTube was not showing Shorts: its views say nothing
        pub = dt.datetime.fromisoformat(a["published_at"].replace("Z", "+00:00"))
        age = (now - pub).total_seconds() / 3600
        if age < min_age_hours or age > days * 24:
            continue
        eid = exp.removeprefix("edit:")
        q = bank.get(eid, {})
        out.append({"id": eid, "date": r.get("date"), "author": r.get("author"),
                    "theme": q.get("theme") or r.get("theme"), "hook": q.get("hook") or r.get("hook"),
                    "views": int(float(a.get("views") or 0))})
    return sorted(out, key=lambda x: -x["views"])


# ---------------------------------------------------------------------------
# THE THIRD SLOT (data/third_slot.json, src/third_slot.py; decisions 2026-12-16,
# change 1): short lists and one-minute true stories for the day's third Short.
# `python scripts/shelf.py check FILE` / `add FILE` take these entries too (any
# entry with a "kind" key); the checks below are the only door in.
# ---------------------------------------------------------------------------
THIRD_KEYS = {
    "list": ["id", "kind", "hook", "title", "theme", "description", "question", "items",
             "scenes", "scenes_emotional"],
    "story": ["id", "kind", "hook", "title", "theme", "description", "question", "story",
              "quote", "author", "citation", "lesson", "scenes", "scenes_emotional"],
}
THIRD_KEYS[third_slot.RULES] = THIRD_KEYS["list"]     # five rules for the style lab's slot (src/style_lab.py)
THIRD_OPTIONAL = ["hook_gold", "quote_gold", "lesson_red", "air_day", "rule_red"]
RULES_COUNT = 5
RULE_WORDS = (2, 7)              # a rule: a short command, said before its quote
RULE_QUOTE_WORDS = (3, 14)
RULE_QUOTES_TOTAL = 60
RULES_SPOKEN_MAX = 100           # about 40 s, 45 with the subscribe line: June's lists ran 37-42 s
ITEM_KEYS = ["quote", "author", "citation", "line"]
LINE_WORDS = (4, 20)             # a list item's plain-English line
LESSON_WORDS = (4, 20)           # a story's closing lesson
STORY_WORDS = (90, 130)          # the retelling, the quote counted in
LIST_QUOTE_WORDS = (3, 28)       # each of a list's three quotes
LIST_QUOTES_TOTAL = 70
SPOKEN_WORDS_MAX = 150           # everything Brian says (before the subscribe line): about a minute
TITLE_CHARS = 90
THIRD_ID = re.compile(r"[a-z][a-z0-9_]{2,40}")
BOOK_AUTHORS = ("Plutarch", "Diogenes Laertius")


def _shame_problems(texts: dict) -> list[str]:
    out = []
    for name, t in texts.items():
        low = str(t).lower()
        if any(x in low for x in SHAME):
            out.append(f"{name} shames the viewer (doctrine §5)")
    return out


def _quote_source_problems(tag: str, quote: str, author: str, citation: str, words: tuple, rows: list[dict]) -> list[str]:
    """One verbatim, cited quote of a third-slot entry (a list item or a story's)."""
    out = []
    if not (isinstance(quote, str) and isinstance(author, str) and isinstance(citation, str)
            and quote.strip() and author.strip() and citation.strip()):
        return [f"{tag}: quote, author and citation are non-empty strings"]
    wa = vq.work_author(citation)
    pattern = CITATION.get(wa or author)
    lead = vq.quoted_by(citation)
    if wa is None and author not in AUTHORS:
        out.append(f"{tag}: author must be one of {sorted(AUTHORS)}, or the speaker of a line cited "
                   f"'quoted by Plutarch, Life of Alexander N, trans. Aubrey Stewart' or "
                   f"'quoted by Diogenes Laertius, Lives of the Philosophers 6.2 (Diogenes), trans. C. D. Yonge'")
    elif not pattern or not pattern.match(citation):
        out.append(f"{tag}: citation format, e.g. 'Meditations 4.24, trans. George Long', "
                   f"'Enchiridion 5, trans. George Long', 'quoted by Plutarch, Life of Alexander 14, trans. Aubrey Stewart' "
                   f"or 'quoted by Diogenes Laertius, Lives of the Philosophers 6.2 (Diogenes), trans. C. D. Yonge'")
    elif wa is None and not CITATION[author].match(citation):
        out.append(f"{tag}: citation does not fit its author")
    if wa:
        if author == wa:
            if lead:
                out.append(f"{tag}: {wa} is quoted as himself: no 'quoted by' lead")
        elif author in BOOK_AUTHORS:
            out.append(f"{tag}: {author} did not write this text; the book is {wa}'s")
        elif lead != wa:
            # a speaker who did not write the book is credited as quoted in it, never as its author
            out.append(f"{tag}: {author} did not write the {wa} text; the citation must start "
                       f"'quoted by {wa}, ' (never credit a speaker with another author's book)")
    if vq.check_cited(quote, author, citation) != "ok":
        out.append(f"{tag}: quote is not word for word in the source text")
    else:
        c = vq.check_citation(quote, wa or author, citation)
        if c != "ok":
            out.append(f"{tag}: citation: {c if c.startswith('WRONG') else 'cannot be located in the source'}")
    n = len(quote.split())
    if not words[0] <= n <= words[1]:
        out.append(f"{tag}: quote is {n} words; {words[0]}-{words[1]}")
    if edits._already_aired({"quote": quote}, edits._aired_quotes(rows)):
        out.append(f"{tag}: this quote already aired")
    return out


def _plain_line_problems(tag: str, text, words: tuple, opener: bool = True) -> list[str]:
    out = []
    if not isinstance(text, str) or not text.strip():
        return [f"{tag}: a non-empty string"]
    n = len(text.split())
    if not words[0] <= n <= words[1]:
        out.append(f"{tag} is {n} words; {words[0]}-{words[1]}")
    if QUOTE_MARKS.search(text):
        out.append(f"{tag}: no quotation marks (the quote is its own block on screen)")
    if ARCHAIC.search(text):
        out.append(f"{tag}: plain modern English, no thee/thou/thy/thine/doth/hath")
    if TAGS.search(text):
        out.append(f"{tag}: no links, hashtags, @names, < or >")
    if opener and text.strip().lower().startswith(EXPLAIN_OPENERS):
        out.append(f"{tag}: do not open with 'This quote', 'He means' or 'In other words'")
    return out


def third_problems(e: dict, bank: list[dict], rows: list[dict], batch_ids: set | None = None) -> list[str]:
    """Every rule a data/third_slot.json entry breaks; empty = it may go in the queue."""
    out = []
    kind = e.get("kind")
    if kind not in THIRD_KEYS:
        return [f"kind must be one of {sorted(THIRD_KEYS)}"]
    need, allowed = THIRD_KEYS[kind], THIRD_KEYS[kind] + THIRD_OPTIONAL
    missing = [k for k in need if k not in e]
    extra = [k for k in e if k not in allowed]
    if missing:
        return [f"missing keys {missing}"]
    if extra:
        out.append(f"unknown keys {extra}; a {kind} has {need} (+ optional {THIRD_OPTIONAL})")
    if [k for k in e if k in need] != need:
        out.append(f"keys must be in this order: {need}")
    eid = e["id"]
    if not isinstance(eid, str) or not THIRD_ID.fullmatch(eid):
        out.append("id: lowercase words joined by underscores")
    elif (eid in {b["id"] for b in bank} or (batch_ids and eid in batch_ids)
          or eid in {q["id"] for q in edits.load()}):
        out.append("id already taken (third-slot ids never reuse an edit's id)")
    hw = len(str(e["hook"]).split())
    if not 2 <= hw <= 9:
        out.append(f"hook is {hw} words; 2-9")
    title = e["title"]
    if not isinstance(title, str) or not title.strip() or len(title) > TITLE_CHARS:
        out.append(f"title: 1-{TITLE_CHARS} characters")
    elif TAGS.search(title):
        out.append("title: no links, hashtags, @names, < or >")
    if e["theme"] not in THEMES:
        out.append(f"theme must be one of {sorted(THEMES)}")
    out += description_problems(e)
    for key in ("scenes", "scenes_emotional"):
        if not isinstance(e.get(key), list):
            out.append(f"{key}: 6-8 shots, written per docs/scene_writing.md")
    if all(isinstance(e.get(k), list) for k in ("scenes", "scenes_emotional")):
        out += scene_problems(e)
    texts = {"hook": e["hook"], "title": title, "description": e["description"], "question": e["question"]}
    qs, spoken = [], [str(e["hook"])]
    ruled = kind == third_slot.RULES
    if "air_day" in e:
        try:
            ok = ruled and str(dt.date.fromisoformat(e["air_day"])) == e["air_day"]
        except (TypeError, ValueError):
            ok = False
        if not ok:
            out.append("air_day: a five-rules entry only, YYYY-MM-DD")
    if ruled:
        if not re.match(r"5 rules\b", str(e["hook"])):
            out.append("hook: starts with '5 rules' and promises the viewer something (never the philosopher)")
        for key in ("scenes", "scenes_emotional"):
            if isinstance(e.get(key), list) and len(e[key]) != RULES_COUNT + 1:
                out.append(f"{key}: exactly {RULES_COUNT + 1} shots for five rules (the hook, then one per rule, in order)")
    if kind in third_slot.NUMBERED:
        items = e["items"]
        count = RULES_COUNT if ruled else 3
        if not isinstance(items, list) or len(items) != count:
            return out + [f"items: exactly {count} {{quote, author, citation, line}}"]
        q_words, l_words = (RULE_QUOTE_WORDS, RULE_WORDS) if ruled else (LIST_QUOTE_WORDS, LINE_WORDS)
        q_total = RULE_QUOTES_TOTAL if ruled else LIST_QUOTES_TOTAL
        total = 0
        for n, it in enumerate(items, 1):
            tag = f"item {n}"
            if not isinstance(it, dict) or list(it) != ITEM_KEYS:
                out.append(f"{tag}: keys exactly {ITEM_KEYS} in that order")
                continue
            out += _quote_source_problems(tag, it["quote"], it["author"], it["citation"], q_words, rows)
            out += _plain_line_problems(f"{tag} line", it["line"], l_words)
            total += len(str(it["quote"]).split())
            qs.append(it["quote"])
            texts[f"{tag} line"] = it["line"]
            spoken += [NUMBER_WORD[n - 1], str(it["quote"]), str(it["line"])]
        if total > q_total:
            out.append(f"the {count} quotes hold {total} words; at most {q_total}")
        if len({edits._norm(q)[:50] for q in qs}) != len(qs):
            out.append("two items share a quote")
    else:
        st = e["story"]
        if not isinstance(st, str) or st.count("{quote}") != 1:
            return out + ["story: one {quote} marker where the verbatim quote is spoken"]
        out += _quote_source_problems("quote", e["quote"], e["author"], e["citation"], QUOTE_WORDS, rows)
        full = st.replace("{quote}", str(e["quote"]))
        n = len(full.split())
        if not STORY_WORDS[0] <= n <= STORY_WORDS[1]:
            out.append(f"story is {n} words (the quote counted in); {STORY_WORDS[0]}-{STORY_WORDS[1]}")
        if QUOTE_MARKS.search(st):
            out.append("story: no quotation marks; the quote is its own block, anything else is told, not quoted")
        if ARCHAIC.search(st):
            out.append("story: plain modern English, no thee/thou/thy/thine/doth/hath")
        if TAGS.search(st):
            out.append("story: no links, hashtags, @names, < or >")
        before, _, after = st.partition("{quote}")
        if not before.strip() or not after.strip():
            out.append("story: words before AND after the {quote} marker")
        out += _plain_line_problems("lesson", e["lesson"], LESSON_WORDS)
        texts["story"], texts["lesson"] = full, e["lesson"]
        qs.append(e["quote"])
        spoken += [full, str(e["lesson"])]
    out += _shame_problems(texts)
    words = sum(len(x.split()) for x in spoken)
    most = RULES_SPOKEN_MAX if ruled else SPOKEN_WORDS_MAX
    if words > most:
        out.append(f"{words} spoken words; at most {most} (before the subscribe line)")
    # No overlap with the edit shelf or another queued entry (a quote airs once, in any format).
    for q in qs:
        key = _norm(q)
        if len(key) < 12:
            continue
        for b in edits.load():
            other = _norm(b["quote"])
            if key[:50] in other or other[:50] in key:
                out.append(f"quote '{q[:30]}...' overlaps the edit shelf's '{b['id']}'")
                break
        for b in list(bank):
            for bq in third_slot.entry_quotes(b):
                other = _norm(bq["quote"])
                if key[:50] in other or other[:50] in key:
                    out.append(f"quote '{q[:30]}...' overlaps the queued entry '{b['id']}'")
    # gold words
    if "hook_gold" in e:
        hg = e["hook_gold"]
        if not isinstance(hg, str) or not hg.strip() or _norm(hg) not in _norm(e["hook"]):
            out.append("hook_gold: a word or short phrase of the hook")
    if "rule_red" in e:
        rr = e["rule_red"]
        if not ruled or not isinstance(rr, list) or len(rr) != RULES_COUNT or not all(
                isinstance(w, str) and w.strip() and _norm(w) in _norm(i["line"]) for w, i in zip(rr, e["items"])):
            out.append(f"rule_red: five-rules entries only; {RULES_COUNT} phrases, each a word or two of its rule, in order")
    if "quote_gold" in e:
        if kind != "story" or not isinstance(e["quote_gold"], str) or not all(
                p.strip() and _norm(p) in _norm(e["quote"]) for p in e["quote_gold"].split("|")):
            out.append("quote_gold: story only; 1-3 phrases of the quote, pipe-separated")
    if "lesson_red" in e:
        lr = e["lesson_red"]
        if kind != "story" or not isinstance(lr, list) or len(lr) > EXPLAIN_RED_MAX or not all(
                isinstance(w, str) and len(w.split()) == 1
                and _word_key(w) in {_word_key(x) for x in str(e["lesson"]).split()} for w in lr):
            out.append(f"lesson_red: story only; at most {EXPLAIN_RED_MAX} single words of the lesson")
    return out


def check_third(cands: list[dict], bank: list[dict] | None = None,
                rows: list[dict] | None = None) -> tuple[list[dict], list[tuple[str, list[str]]]]:
    bank = third_slot.load() if bank is None else bank
    rows = _rows() if rows is None else rows
    good, bad, seen = [], [], set()
    for e in cands:
        why = third_problems(e, bank + good, rows, seen)
        seen.add(e.get("id"))
        if why:
            bad.append((str(e.get("id", "?")), why))
        else:
            good.append(e)
    return good, bad


def save_third(bank: list[dict]) -> None:
    third_slot.BANK.write_text(json.dumps(bank, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def save(bank: list[dict]) -> None:
    # The file's own format (indent 1, real UTF-8, trailing newline), so a
    # top-up diff shows only the new entries.
    edits.BANK.write_text(json.dumps(bank, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("status")
    s.add_argument("--json", action="store_true")
    sub.add_parser("winners")
    for name in ("check", "add"):
        p = sub.add_parser(name)
        p.add_argument("file", type=Path)
    a = ap.parse_args()

    if a.cmd == "status":
        st = status()
        if a.json:
            print(json.dumps(st))
        else:
            by = ", ".join(f"{k} {v}" for k, v in st["byAuthor"].items())
            print(f"{st['left']} fresh quotes = {st['days']} days at {st['perDay']} a day "
                  f"(runs out {st['runsOut']}). By author: {by}.")
            if st["toTarget"]:
                print(f"{st['toTarget']} more needed for {st['target']} days.")
            if st["low"]:
                print(f"LOW: under {st['warn']} days.")
        return 0

    if a.cmd == "winners":
        for w in winners():
            print(f"{w['views']:>6}  {w['date']}  {w['author'][:9]:9}  {w['theme']:10}  {w['hook']}")
        return 0

    cands = json.loads(a.file.read_text(encoding="utf-8"))
    if isinstance(cands, dict):
        cands = [cands]
    if any(isinstance(c, dict) and "kind" in c for c in cands):
        # data/third_slot.json entries (lists and stories), validated by third_problems
        good, bad = check_third(cands)
        for qid, why in bad:
            print(f"REJECT {qid}: " + "; ".join(why))
        print(f"{len(good)} of {len(cands)} pass")
        if a.cmd == "add" and good:
            save_third(third_slot.load() + good)
            print(f"added {len(good)} to data/{third_slot.BANK.name}")
        return 1 if bad else 0
    good, bad = check(cands)
    for qid, why in bad:
        print(f"REJECT {qid}: " + "; ".join(why))
    print(f"{len(good)} of {len(cands)} pass")
    if a.cmd == "add" and good:
        save(edits.load() + good)
        print(f"added {len(good)} to {edits.BANK.relative_to(ROOT)}")
        print(json.dumps(status()))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
