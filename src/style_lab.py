"""
The STYLE LAB: the second Short of each air day (the 04 UTC slot) tries a bold
new style from 2026-12-18 to 2026-12-31 (owner, 2026-12-17, in his Claude Duet
chat: "take some risks and play around with the styles of our shorts dont be
afraid to go off thats how we coudl potentially get a outlier video";
data/decisions.md). The first Short of the day is the control and the third is
the lists / true stories (src/third_slot.py): both untouched.

Evidence behind it: the Oct/Nov Shorts ran about 12 s and were watched 91-105% of
the way (they looped); the explained Shorts since Dec 1 run about 31 s and are
watched 71%. No Short has passed 1,255 views.

    STYLES / ORDER           the five styles and the order they air in
    enabled(day)             REEL_STYLE_LAB (1/0, explicit) else REEL_STYLE_LAB_FROM..._UNTIL
    pick(rows, posts_today)  the style the next post airs, or None (= the normal edit)
    next_style(rows, day)    the same for the rehearsal's fingerprint (scripts/up_next.py)
    narration(...)           the takes the voice speaks, the gaps and the on-screen plan
    apply(content, style)    the edit's content with the lab's hook and flags
    env(...)                 the style's env pack, applied on top of the edit's own
    title(...), experiment(...), log_fields(...)

Every lab Short uses the normal edit shelf (edits.pick), so its quote is verified
and verbatim. Posts are logged with experiment "style:<name>:<edit id>", so
Cicero (scripts/marketer.py `style_lab_styles`) can judge each style by its day-3
views against the same day's first Short.

Rotation: one_punch, words_on_black, fast_cut, new_voice, contrast, then again.
Five rules (2026-12-26): from RULES_FROM to RULES_UNTIL the slot airs "5 rules ..." lists
(data/third_slot.json, kind "rules": five plain rules, each with the verbatim quote behind
it) while the queue holds one; the rotation then resumes where it stood. Why: the two most
viewed Shorts ever are June's "5 Rules ..." lists; those five held 54% of the people the
feed showed them to, against 40% for the other Shorts of the same days, and beat them in
views on 4 days of 5 (825 against 672 on median). Other small Stoic channels' breakouts
include the same shape (data/scout.md). June's rules were invented; these are quoted.
Escalation: a style whose day-3 views beat the same day's control by 2x on median
over at least 2 airings, or any lab Short past 5,000 views, takes the next 3 lab
slots (once per style); then the rotation resumes where it left off.
Fallback: anything that fails airs the day's normal edit (scripts/daily_post.py).
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import os
import re
import statistics as st
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_FILE = ROOT / "data" / "style_lab.json"      # the contrast hooks, written by hand

PREFIX = "style:"                                  # posts.csv `experiment`: style:<name>:<edit id>
LAB_POST_INDEX = 1                                 # the second post of an air day: one already aired
ORDER = ["one_punch", "words_on_black", "fast_cut", "new_voice", "contrast"]
RULES_STYLE = "five_rules"                         # not in the rotation: a dated run, then on its numbers
RULES_FROM, RULES_UNTIL = dt.date(2026, 12, 27), dt.date(2026, 12, 31)
# Dated runs: on these air days the slot airs this style, ahead of the rotation and any boost, and
# the run moves neither. Words on black (31 and 108 views, the other lab style people watched) has
# the slots after the five rules, to the lab's last day (owner, 2026-12-28, through his Duet chat).
RUNS = [(RULES_STYLE, RULES_FROM, RULES_UNTIL),
        ("words_on_black", dt.date(2027, 1, 1), dt.date(2027, 1, 5))]
ALL = ORDER + [RULES_STYLE]
ESCALATE_RATIO = 2.0                               # day-3 median vs the same days' controls
ESCALATE_MIN_AIRINGS = 2
ESCALATE_VIEWS = 5000                              # any lab Short past this
ESCALATE_SLOTS = 3
EXPLAIN_MAX_WORDS = 15

# The new voice (owner's brief: a deep, older male narrator who is not Brian, already
# available on the current plan): ElevenLabs' premade "Bill - Wise, Mature, Balanced"
# (labels: male, old, american, crisp). Premade voices are on every plan; the cache key,
# the listen-check and the fallback (a different voice speaking = the day's normal edit)
# work as Brian's do (src/tts.py VOICE_OVERRIDE).
NEW_VOICE = {"id": "pqHfZKP75CvOlQylNhV4", "name": "Bill"}

# The most percussive APPROVED track in the library (data/edit_music.json): "felt piano
# motif over pounding low drums", "taiko and braams", "relentless driving energy", 90 BPM.
FAST_CUT_TRACK = "el_bass_felt_dark"
FAST_CUT_BPM = 90
FAST_CUT_SHOTS = (8, 10)                           # quick painted shots
FAST_CUT_MAX_PAINTINGS = 10

GAP_AFTER_HOOK = 0.35
GAP_AFTER_QUOTE = 0.45

# Env packs applied on top of the edit's own (like scripts/design_lab.py LOOKS).
_ONE_PUNCH = {"REEL_LOOP_BACK": "1", "REEL_TAIL": "0.7"}
STYLES = {
    "one_punch": {
        "label": "One punch: hook, quote, nothing; built to loop (12-15 s)",
        "env": dict(_ONE_PUNCH), "explain": False, "paint": True,
    },
    "words_on_black": {
        "label": "Words on black, timed to the voice; no paintings (15-20 s)",
        "env": {"REEL_BG_BLACK": "1", "REEL_BG_CLIPS": "1", "REEL_TAIL": "1.2", "REEL_EXTRA_DARKEN": "0",
                "REEL_DARK_ON_PURPOSE": "1"},
        "explain": True, "paint": False,
    },
    "fast_cut": {
        "label": "Fast cut: 8-10 painted shots on the beat, harder music (12-15 s)",
        "env": {"MUSIC_VOLUME": "0.52", "REEL_HOOK_MOTION_AMP": "0.22"},
        "explain": False, "paint": True, "music": FAST_CUT_TRACK,
    },
    "new_voice": {
        "label": f"One punch in a new narrator ({NEW_VOICE['name']})",
        "env": dict(_ONE_PUNCH), "explain": False, "paint": True, "voice": dict(NEW_VOICE),
    },
    "contrast": {
        "label": "One punch on a contrast hook",
        "env": dict(_ONE_PUNCH), "explain": False, "paint": True, "needs_contrast": True,
    },
    # Its content and narration are src/third_slot.py's (kind "rules"), not an edit's.
    RULES_STYLE: {
        "label": "Five rules: a plain rule, then the quote behind it, five times (about 45 s)",
        "env": {}, "explain": False, "paint": True,
    },
}


# ------------------------------------------------------------------ the switches

def _today() -> dt.date:
    import airday
    return airday.today()


def _as_day(day) -> dt.date:
    if isinstance(day, dt.datetime):
        return day.date()
    if isinstance(day, dt.date):
        return day
    if isinstance(day, str):
        try:
            return dt.date.fromisoformat(day[:10])
        except ValueError:
            pass
    return _today()


def enabled(day=None) -> bool:
    """REEL_STYLE_LAB=1/0 is explicit (the design lab); else the lab is on for the
    air days REEL_STYLE_LAB_FROM..REEL_STYLE_LAB_UNTIL (both inclusive). Unset = off."""
    flag = os.environ.get("REEL_STYLE_LAB", "").strip().lower()
    if flag in ("1", "true", "yes", "on"):
        return True
    if flag in ("0", "false", "no", "off"):
        return False
    start = os.environ.get("REEL_STYLE_LAB_FROM", "").strip()
    until = os.environ.get("REEL_STYLE_LAB_UNTIL", "").strip()
    if not start:
        return False
    try:
        start_day = dt.date.fromisoformat(start)
        end_day = dt.date.fromisoformat(until) if until else None
    except ValueError:
        return False
    d = _as_day(day)
    return d >= start_day and (end_day is None or d <= end_day)


def explicit_style() -> str | None:
    """REEL_LAB_STYLE=<name>: the design lab's way to render one style (DRY_RUN only,
    which scripts/daily_post.py enforces). The brief called it REEL_STYLE; that name is
    the renderer's own pack switch (src/render.py), so the lab's is REEL_LAB_STYLE."""
    s = os.environ.get("REEL_LAB_STYLE", "").strip().lower()
    return s if s in STYLES else None


# ------------------------------------------------------------------ the numbers

def load_views():
    """scripts/marketer.py's Views over data/analytics.csv ([] numbers = empty)."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import marketer
    return marketer.Views(marketer._rows("analytics.csv"))


def lab_airings(rows: list[dict]) -> list[dict]:
    """Every lab Short already posted, oldest first, from posts.csv's experiment
    "style:<name>:<edit id>": {style, edit, date, video_id}."""
    out = []
    for r in rows:
        exp = r.get("experiment") or ""
        if exp.startswith(PREFIX):
            _, _, rest = exp.partition(PREFIX)
            name, _, eid = rest.partition(":")
            if name == RULES_STYLE and r.get("date") and _as_day(r["date"]) > RULES_UNTIL:
                continue                  # from Jan 2 the five rules air in the third slot, not in the lab's
            if name in STYLES:
                out.append({"style": name, "edit": eid, "date": r.get("date", ""),
                            "video_id": r.get("video_id", "")})
    return out


def controls(rows: list[dict]) -> dict:
    """{date: video_id} of each air day's FIRST post (the control)."""
    first: dict = {}
    for r in rows:
        if r.get("date") and r["date"] not in first:
            first[r["date"]] = r.get("video_id", "")
    return first


def style_numbers(rows: list[dict], views, upto: int | None = None) -> dict:
    """Per style: its airings (the first `upto` lab airings if given), day-3 and day-1
    views of each lab Short and of its day's control, the medians and ratios, and the
    most views any of them has. `views` is marketer.Views (at_age(video, days), latest)."""
    air = lab_airings(rows)
    if upto is not None:
        air = air[:upto]
    ctrl = controls(rows)
    out = {s: {"airings": 0, "day1": {"lab": [], "control": []}, "day3": {"lab": [], "control": []},
               "top_views": 0} for s in ALL}
    for a in air:
        d = out[a["style"]]
        d["airings"] += 1
        v, c = a["video_id"], ctrl.get(a["date"])
        if not v:
            continue
        latest = (getattr(views, "latest", {}) or {}).get(v)
        if latest:
            d["top_views"] = max(d["top_views"], int(latest[1]))
        for age in (1, 3):
            lab_v = views.at_age(v, age)
            ctl_v = views.at_age(c, age) if c and c != v else None
            if lab_v is not None and ctl_v is not None:
                d[f"day{age}"]["lab"].append(lab_v)
                d[f"day{age}"]["control"].append(ctl_v)
    for d in out.values():
        for age in (1, 3):
            arm = d[f"day{age}"]
            lab, ctl = arm["lab"], arm["control"]
            arm["shorts"] = len(lab)
            arm["lab_median"] = int(st.median(lab)) if lab else None
            arm["control_median"] = int(st.median(ctl)) if ctl else None
            arm["ratio"] = (round(arm["lab_median"] / arm["control_median"], 2)
                            if lab and arm["control_median"] else None)
    return out


def escalated(rows: list[dict], views, upto: int | None = None) -> list[str]:
    """Styles that qualify now: day-3 median at least ESCALATE_RATIO x the same days'
    controls over at least ESCALATE_MIN_AIRINGS, or any lab Short past ESCALATE_VIEWS."""
    got = style_numbers(rows, views, upto)
    out = []
    for s in ALL:
        d = got[s]
        d3 = d["day3"]
        if (d3["shorts"] >= ESCALATE_MIN_AIRINGS and d3["ratio"] is not None
                and d3["ratio"] >= ESCALATE_RATIO) or d["top_views"] > ESCALATE_VIEWS:
            out.append(s)
    return out


def _state(rows: list[dict], views) -> dict:
    """Replay the lab Shorts aired so far: the rotation pointer, any boost running and
    the styles already boosted. A boost starts when a style qualified (on the numbers of
    the lab Shorts before that slot) and runs for ESCALATE_SLOTS slots without moving
    the rotation. A Short of a dated run (RUNS) moves neither the rotation nor another
    style's boost: both wait for it."""
    air = lab_airings(rows)
    pointer, boost, left, done = 0, None, 0, []
    for k, a in enumerate(air):
        if run_style(a["date"]) == a["style"] or (a["style"] == RULES_STYLE and not (left > 0 and boost == RULES_STYLE)):
            continue
        if left == 0 and views is not None:
            for s in escalated(rows, views, upto=k):
                if s not in done:
                    boost, left = s, ESCALATE_SLOTS
                    done.append(s)
                    break
        if left > 0:
            left -= 1
        elif a["style"] in ORDER:
            pointer = (ORDER.index(a["style"]) + 1) % len(ORDER)
    return {"pointer": pointer, "boost": boost, "left": left, "boosted": done, "n": len(air)}


def run_style(day) -> str | None:
    """The style a dated run (RUNS) gives that air day's lab slot, or None."""
    d = _as_day(day)
    return next((s for s, a, b in RUNS if a <= d <= b), None)


def rules_left(rows: list[dict], day=None) -> bool:
    """Does the queue hold a five-rules entry that may air that day?"""
    import third_slot
    return third_slot.rules_entry(rows, _as_day(day)) is not None


def choose(rows: list[dict], views=None, day=None, rules: bool = True) -> str:
    """The style the next lab slot airs. `rules` False = the rotation without the
    five-rules Shorts (their entry could not air)."""
    rules = rules and rules_left(rows, day)
    due = run_style(day)
    if due and (rules or due != RULES_STYLE):
        return due
    stt = _state(rows, views)
    if stt["left"] == 0 and views is not None:
        for s in escalated(rows, views):
            if s not in stt["boosted"] and (rules or s != RULES_STYLE):
                return s
    if stt["left"] > 0 and stt["boost"] and (rules or stt["boost"] != RULES_STYLE):
        return stt["boost"]
    return ORDER[stt["pointer"]]


def pick(rows: list[dict], posts_today: int, day=None, views=None, rules: bool = True) -> str | None:
    """The style the next post airs, or None (the normal edit). Only the day's SECOND
    post (one already aired that air day) and only while the lab is on for the air day.
    `views` defaults to the repo's analytics (a failure to read them = plain rotation)."""
    if posts_today != LAB_POST_INDEX or not enabled(day):
        return None
    if views is None:
        try:
            views = load_views()
        except Exception:  # noqa: BLE001  numbers that cannot be read never stop a post
            views = None
    return choose(rows, views, day, rules)


def next_style(rows: list[dict], air_day, cap: int = 3) -> str | None:
    """The style the NEXT post would air, for the rehearsal's fingerprint
    (scripts/up_next.py plan), counted from posts.csv as the live run counts."""
    done = sum(1 for r in rows if r.get("date") == str(air_day))
    return pick(rows, done, air_day) if done < cap else None


# ------------------------------------------------------------------ the content

def load_data() -> dict:
    try:
        d = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def contrast_for(edit_id: str, data: dict | None = None) -> dict | None:
    """{hook, gold} written by hand for this edit, or None."""
    e = ((data if data is not None else load_data()).get("contrast") or {}).get(edit_id)
    return e if isinstance(e, dict) and str(e.get("hook", "")).strip() else None


def resolve(style: str, edit_id: str, data: dict | None = None) -> str:
    """The style that really airs for this edit: contrast needs a hand-written hook
    for the quote; without one the post airs as one_punch (never lost)."""
    if style == "contrast" and not contrast_for(edit_id, data):
        return "one_punch"
    return style


def explain_line(explain: str, max_words: int = EXPLAIN_MAX_WORDS) -> str:
    """One plain-English line of at most 15 words: the first sentence of the quote's
    `explain`, or its first 15 words when that sentence is longer."""
    text = " ".join((explain or "").split())
    if not text:
        return ""
    first = re.split(r"(?<=[.!?])\s+", text, maxsplit=1)[0].strip()
    words = first.split()
    if len(words) > max_words:
        words = words[:max_words]
        first = " ".join(words).rstrip(",;:—- ")
        if not first.endswith((".", "!", "?")):
            first += "."
    return first


def hook_sentence(hook: str) -> str:
    """The spoken hook, one trailing full stop (inner sentences kept)."""
    return hook.strip().rstrip(".!? ") + "."


def narration(style: str, content: dict, source_line=None) -> dict:
    """What the voice says and what the screen shows, in order, like
    third_slot.narration: {"parts", "gaps", "spoken", "plan"}. Every style speaks the
    hook then the quote; words_on_black adds one plain-English line. No explanation, no
    subscribe outro, no journal in the rest."""
    if source_line is None:
        import edit_type
        source_line = edit_type.source_line
    quote = content["quote"].strip()
    parts = [hook_sentence(content["hook"]), quote]
    gaps = [GAP_AFTER_HOOK]
    plan = [{"t": "q", "quote": quote, "author": content["author"],
             "source": source_line(content.get("_citation", "")), "gold": content.get("_lab_quote_gold", "")}]
    if STYLES[style]["explain"]:
        line = explain_line(content.get("_explain", ""))
        if line:
            parts.append(line)
            gaps.append(GAP_AFTER_QUOTE)
            plan.append({"t": "c", "text": line, "red": []})
    return {"parts": parts, "gaps": gaps, "spoken": " ".join(parts).replace("  ", " "), "plan": plan}


def apply(content: dict, style: str, data: dict | None = None) -> str:
    """Make `content` (edits.as_content) the lab Short: the contrast hook where the style
    has one, the lab flags, and no explanation, pitch or journal. Returns the style that
    really airs (see resolve)."""
    style = resolve(style, content.get("_edit_id", ""), data)
    if style == "contrast":
        c = contrast_for(content["_edit_id"], data)
        content["hook"] = c["hook"].strip()
        content["_lab_hook_gold"] = str(c.get("gold") or "")
    for k in ("_explain", "_explain_red", "_pitch"):
        if k == "_explain" and STYLES[style]["explain"]:
            continue                      # words_on_black reads one line of it
        content[k] = [] if k == "_explain_red" else ""
    try:
        import edit_type
        content["_lab_quote_gold"] = edit_type.emphasis_for(content.get("_edit_id", ""))[1]
    except Exception:  # noqa: BLE001  no emphasis is still a Short
        content["_lab_quote_gold"] = ""
    content["_lab"] = style
    return style


def env(style: str) -> dict:
    return dict(STYLES[style]["env"])


def beat_plan(audio_seconds: float, bpm: float = FAST_CUT_BPM, tail_min: float = 0.6,
              shots: tuple = FAST_CUT_SHOTS) -> dict:
    """The fast cut's timing on the music's beat grid: the Short ends on a beat, every
    shot is a whole number of beats long. {"tail", "slots", "seconds" [per shot], "beats"}."""
    beat = 60.0 / bpm
    total = max(14, int(-(-(audio_seconds + tail_min) // beat)))     # never under ~9 s
    n = min(shots[1], max(shots[0], total // 2))
    base, extra = divmod(total, n)
    lengths = [base + (1 if i < extra else 0) for i in range(n)]
    return {"tail": round(total * beat - audio_seconds, 3), "slots": n,
            "seconds": [round(x * beat, 3) for x in lengths], "beats": lengths}


def fast_cut_shots(content: dict) -> list[str]:
    """The fast cut's painted shots: the quote's emotional (face-first) variants, then its
    scenes, distinct, at most FAST_CUT_MAX_PAINTINGS."""
    out: list[str] = []
    for key in ("_scenes_emotional", "_scenes"):
        for s in content.get(key) or []:
            if isinstance(s, str) and s.strip() and s.strip() not in out:
                out.append(s.strip())
    return out[:FAST_CUT_MAX_PAINTINGS]


# ------------------------------------------------------------------ title, log

_SMALL = {"a", "an", "the", "and", "or", "of", "to", "in", "on", "at", "for", "but", "is", "it", "as", "by"}


def _titlecase(text: str) -> str:
    """Capitalise each word's first letter (small words stay lower case after the first)."""
    out = []
    for i, w in enumerate(text.split()):
        out.append(w.lower() if (i and w.lower() in _SMALL) else w[:1].upper() + w[1:])
    return " ".join(out)


def title(content: dict, limit: int = 90) -> str:
    """A lab Short's title, in the winners' style (data/scout.md: "Stop Letting Others
    Control Your Emotions / Marcus Aurelius"): the payoff, then the philosopher; no
    "| How to ..." tail. Trimmed at a word boundary, the author always kept."""
    author = content["author"].strip()
    payoff = _titlecase(" ".join(content["hook"].split()).rstrip(" .!"))
    full = f"{payoff} / {author}"
    if len(full) <= limit:
        return full
    room = limit - len(author) - 3
    cut = payoff[:room].rsplit(" ", 1)[0].rstrip(" ,;:—-.")
    return f"{cut} / {author}"


def experiment(style: str, edit_id: str) -> str:
    return f"{PREFIX}{style}:{edit_id}"


def log_fields(style: str, edit_id: str) -> dict:
    """What posts.csv records: the experiment, so Cicero can judge each style. The quote,
    author and format stay the edit's (the quote dedup reads the quote column)."""
    return {"experiment": experiment(style, edit_id)}
