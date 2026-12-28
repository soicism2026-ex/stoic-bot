"""
Self-healing daily post orchestrator.

Loop (up to 3 attempts): render → QA → apply corrections → retry.

After the loop:
  - pass=true OR severity=low on last attempt  → upload + log issues to QA_LOG.md
  - all 3 attempts high-severity              → upload from backup bank + open GitHub issue

After a successful normal upload: if backup bank < 3 videos, render+QA one
evergreen short and add it to the bank.
"""
import importlib
import math
import json
import os
import time
import sys
import datetime
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from content import (generate_content, ContentUnavailable,  # noqa: E402
                     _load_rows as _load_post_rows)
import tts as tts_mod                      # noqa: E402
import llm                                 # noqa: E402
import storyboard                          # noqa: E402
from tts import synthesize_voice, synthesize_two_part, pick_voice  # noqa: E402
from publish import publish_short, set_thumbnail, post_comment  # noqa: E402
import publish_instagram                    # noqa: E402
from logbook import log_post              # noqa: E402
from experiments import pick_experiment   # noqa: E402
import render as render_mod               # noqa: E402
import master as master_mod               # noqa: E402
import edit_type                          # noqa: E402
import journal_cta                        # noqa: E402
import feedback_ask                       # noqa: E402
import promo                              # noqa: E402
import music as music_mod                 # noqa: E402
import backgrounds                        # noqa: E402
import stories                            # noqa: E402
import edits                              # noqa: E402
import third_slot                         # noqa: E402
import style_lab                          # noqa: E402
import epic_music                         # noqa: E402
import edit_music                         # noqa: E402
import listen_check                       # noqa: E402
import airday                             # noqa: E402
from preflight import review as preflight_review   # noqa: E402

from qa_check import run_qa               # noqa: E402  (scripts/ is on sys.path)
from visual_qa import run_visual_qa       # noqa: E402

BACKUPS_DIR = ROOT / "backups"
# Contact sheets from every render, so there is always evidence of what shipped.
FRAMES_DIR = ROOT / "data" / "frames"
QA_LOG = ROOT / "QA_LOG.md"
MAX_ATTEMPTS = int(os.environ.get("REEL_MAX_ATTEMPTS", "5"))
# WALL-CLOCK BUDGET for the whole post. The GitHub job cap is 60 minutes and
# hitting it cancels the run with nothing published — that cost the channel
# 2026-09-05, 09-08, 09-09, 09-10 and 09-13, five days out of fifteen.
# Per-process timeouts (src/proc.py) stop any single call hanging; this stops
# retries ACCUMULATING past the cap. At the budget we stop retrying and publish
# the best attempt so far rather than being killed mid-render with nothing.
# Pause before the voice reads the quote: a breath, not the old 2.4s silent
# read beat, because the viewer now hears the quote instead of reading it cold.
QUOTE_BREATH = float(os.environ.get("REEL_QUOTE_BREATH", "0.7"))
# Seconds of music + picture before the voice in an edit.
# Render and check everything, upload nothing (edit-preview workflow).
DRY_RUN = os.environ.get("DRY_RUN", "0") not in ("0", "", "false", "False")
EDIT_LEAD_IN = float(os.environ.get("REEL_EDIT_LEAD_IN", "1.2"))
POST_BUDGET_SECONDS = float(os.environ.get("POST_BUDGET_SECONDS", "2100"))  # 35 min
BACKUP_MIN = 3
# Per-DAY upload total (not per-run). The single 17:00 UTC cron slot posts once;
# this cap is the backstop against a same-day double-post.
# 3/day (2026-07-24): 1/day starved daily views (+1427 -> +114) and stalled
# subs. Restored volume; safe from the repetition flag because every video is
# now genuinely distinct (5 formats, statue guide, scene-matched b-roll,
# cinematic look). Env-tunable.
MAX_POSTS_PER_DAY = int(os.environ.get("MAX_POSTS_PER_DAY", "3"))
# How many posts were already out today when this run began (set in main()):
# the journal pitch (src/journal_cta.py) rides on the day's third Short only.
POSTS_TODAY = None

# SPREAD THE DAY'S POSTS (owner, 2026-10-18: 2 a day). Post N of the day may
# only go out from hour POST_SLOT_HOURS[N-1] (UTC). Without this the cap alone
# lets the first two cron slots that fire post, 4 hours apart (03:00, 07:00),
# so both videos compete for the same audience. "0,7" = first post any time
# (in practice ~01:00-02:30 UTC), second from 07:00 UTC, with MIN_GAP_HOURS
# keeping them 5+ hours apart (11:00 / 15:00 catch it if GitHub drops 07:00).
# It was "0,15" until 2026-11-03: the 12-19 UTC posts got 0.75x the reach of
# their week across 294 Shorts, against 1.0x for 04-11 UTC.
# Empty = no gating (the old behaviour).
POST_SLOT_HOURS = [int(h) for h in os.environ.get("POST_SLOT_HOURS", "").split(",")
                   if h.strip().isdigit()]


# ...and never two posts closer than this, whatever the slots say (a manual
# run at 22:30 followed by the 23:00 cron would otherwise post twice in 30
# minutes). Read from the publish times analytics.csv records after each run.
MIN_GAP_HOURS = float(os.environ.get("MIN_GAP_HOURS", "0"))


def _newest_upload_from_youtube() -> str | None:
    """publishedAt of the channel's newest upload, straight from YouTube
    (2 quota units). analytics.csv alone is not enough: on 2026-10-19 a run
    40 minutes after a post found the stats file still without it, saw "last
    post 45 h ago", and posted again in the same hour."""
    try:
        import analytics as _an
        yt = _an._service()
        ch = yt.channels().list(part="contentDetails", mine=True).execute()
        pl = ch["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
        items = yt.playlistItems().list(part="contentDetails", playlistId=pl,
                                        maxResults=5).execute().get("items", [])
        times = [i["contentDetails"].get("videoPublishedAt") for i in items]
        times = [t for t in times if t]
        return max(times) if times else None
    except Exception as e:  # noqa: BLE001
        print(f"  [gap] YouTube lookup failed ({e}); using analytics.csv", file=sys.stderr)
        return None


def hours_since_last_post(now=None, live: bool = True) -> float | None:
    """Hours since the channel's newest video went live: YouTube itself
    first, analytics.csv as the fallback. None when unknown."""
    import csv as _csv
    now = now or datetime.datetime.now(datetime.timezone.utc)
    newest = _newest_upload_from_youtube() if live else None
    try:
        for r in _csv.DictReader(open(ROOT / "data" / "analytics.csv", encoding="utf-8")):
            p = (r.get("published_at") or "").strip()
            if p and (newest is None or p > newest):
                newest = p
    except Exception:  # noqa: BLE001
        pass          # no stats file: YouTube's answer (if any) still stands
    if not newest:
        return None
    t = datetime.datetime.fromisoformat(newest.replace("Z", "+00:00"))
    return (now - t).total_seconds() / 3600


def slot_open(posts_today: int, hour_utc: int, slots: list = None) -> bool:
    """May post number posts_today+1 go out at this UTC hour?"""
    slots = POST_SLOT_HOURS if slots is None else slots
    if posts_today >= len(slots):
        return True   # beyond the listed slots, only the daily cap applies
    return hour_utc >= slots[posts_today]

# F3 "the question": seconds of REAL silence before the voice arrives. Long
# enough that the viewer registers there is nothing to hear and reads the
# question; short enough that it is tension rather than a broken video.
QUESTION_LEAD_SILENCE = float(os.environ.get("REEL_QUESTION_LEAD", "2.0"))

# Visual QA config — reads env vars at import time so GitHub Actions can override
# VQA_ENABLED=0         Skip visual QA entirely (default: 1 = enabled)
# VQA_BLOCK_ON_FAIL=1   Treat visual-QA hard-fail as a retry trigger (default: 0 = log only)
_VQA_ENABLED = os.environ.get("VQA_ENABLED", "1") not in ("0", "false", "False")
_VQA_BLOCK_ON_FAIL = os.environ.get("VQA_BLOCK_ON_FAIL", "0") not in ("0", "false", "False")


# ---------------------------------------------------------------------------
# Corrections
# ---------------------------------------------------------------------------

# Short-form cut rhythm. Reference edits in this niche cut every 1.5-2.5s. Past
# ~4-5s on one frame the video reads as a slideshow, and the visual reviewer
# says so: across 206 real reviews in QA_LOG.md, `pacing` is the channel's
# WORST dimension (mean 5.4 against 7.9 for legibility) and the most-flagged
# one (62 flags), with 273 separate remarks about frames being "visually
# identical" or having "no motion". This is the bar the shot list is sized to.
MAX_SECONDS_PER_CLIP = float(os.environ.get("REEL_MAX_SECONDS_PER_CLIP", "4.5"))

# Ceiling on how many times one shot intent may be requested. backgrounds.py
# only ever picks from the top-REEL_BG_TOP (=3) most relevant search results
# and render.py spaces consecutive slots 7 apart, so asking the same query 3
# times returns 3 DIFFERENT clips — while a 4th would repeat one exactly.
MAX_SHOTS_PER_BEAT = 3


def background_flavors(scene: list, guide: str, no_guide: bool,
                       seconds: float = 0.0) -> list:
    """The ordered background search queries, one per clip slot.

    Formats that keep the recurring statue GUIDE bookend it: the statue opens
    and closes, the scene shots sit between.

    Formats that opt out (`_no_guide`) run on their own scenes only, and the
    shot list is SIZED TO THE NARRATION so no single frame outstays
    MAX_SECONDS_PER_CLIP. A measured production run: 52.4 seconds of story
    across four shots left each background on screen for 13.1 SECONDS. Cutting
    the statue bookends was right, but it made the rhythm worse — it took the
    slot count from 6 to 4.

    Each shot intent is therefore requested as many times as the length needs.
    render.py spaces the pick per slot (REEL_BG_OFFSET = base + i*7) and
    backgrounds.py picks index (day + offset) % 3, so adjacent slots sharing a
    query come back with DIFFERENT footage from the same search rather than the
    same clip twice. Same story beats, several angles on each — which is how
    the beat gets three cuts instead of one thirteen-second hold.
    """
    if no_guide and scene:
        repeat = 1
        if seconds > 0:
            need = seconds / (MAX_SECONDS_PER_CLIP * len(scene))
            repeat = min(MAX_SHOTS_PER_BEAT, max(1, math.ceil(need)))
        return [q for q in scene for _ in range(repeat)]
    return ([guide] + scene + [guide]) if scene else [guide, guide]


# ---------------------------------------------------------------------------
# THE PAINTED LOOK. Owner, 2026-11-10, in the HQ: "Deploy agents to design
# higher quality videos." OFF until he picks: nothing here runs unless
# REEL_EDIT_LOOK=painted (the crew's whole new look) or REEL_PICTURE=painted
# (the new picture with today's type: the design lab's "picture" look).
# ---------------------------------------------------------------------------
# The picture's values (src/painter.py): colour (no black-and-white), its own
# grade, no drifting haze (the paintings carry their own atmosphere), and the
# stills cached so a retry repaints nothing.
PAINTED_PICTURE = {
    "REEL_PICTURE": "painted",
    "REEL_MONO": "0",
    "REEL_ATMOSPHERE": "0",
    "REEL_PAINT_SAT": "1.08",        # rich but restrained
    "REEL_PAINT_WARM": "0.05",       # warm mids and highlights
    "REEL_PAINT_BLOOM": "0.16",      # a soft highlight bloom
    "REEL_PAINT_GRAIN": "3",         # fine film grain
    "REEL_PAINT_VIGNETTE": "0.30",   # light (ffmpeg's default is 0.63)
    "REEL_PAINT_ZOOM": "0.08",       # push / pull travel per shot
    "REEL_PAINT_HOOK_ZOOM": "0.10",  # the first shot's push
    "REEL_PAINT_DRIFT": "0.05",      # drift travel per shot (of the frame)
}
# The whole look adds the typographer's type (Callimachus reads REEL_TYPE)
# and loudness mastering to YouTube's -14 LUFS (src/master.py).
PAINTED_LOOK = {"REEL_TYPE": "v2", "REEL_MASTER_LUFS": "-14"}
# The emotional look (owner 2026-11-24: "wow factor, get people emotional"): a
# stronger bible and a faster open, on top of the painted look. LIVE for every
# Short that airs from 2026-11-26 (owner 2026-11-25 in the HQ: "Switch every
# Short"): REEL_EMOTION_FROM in daily-short.yml and edit-preview.yml.
EMOTION_ENV = {
    "REEL_EMOTION": "1",
    "REEL_PAINT_HOOK_ZOOM": "0.16",        # the hook shot pushes in on the face
    "REEL_FIRST_SHOT_SECONDS": "1.5",      # the second shot arrives by about 1.5 s
    "REEL_PAINT_SAT": "1.12",
    "REEL_PAINT_VIGNETTE": "0.38",
}


explain_wanted = edit_type.explain_wanted     # one decision (src/edit_type.py), reused here


def emotion_wanted(day: "datetime.date | None" = None) -> bool:
    """Is the emotional look on for this render?

    REEL_EMOTION=1 turns it on (the design lab), REEL_EMOTION=0 turns it off.
    Otherwise REEL_EMOTION_FROM=<YYYY-MM-DD> turns it on once the AIR day
    (airday.today(): the post's own day, or a rehearsal's REEL_TODAY) reaches
    that date, so a Short rehearsed in one look airs in that same look and its
    painted stills come from the cache."""
    flag = os.environ.get("REEL_EMOTION", "").strip().lower()
    if flag in ("1", "true", "yes", "on"):
        return True
    if flag in ("0", "false", "no", "off"):
        return False
    start = os.environ.get("REEL_EMOTION_FROM", "").strip()
    if not start:
        return False
    try:
        start_day = datetime.date.fromisoformat(start)
    except ValueError:
        print(f"  [look] REEL_EMOTION_FROM={start!r} is not a date: the emotional look stays off")
        return False
    return (day or airday.today()) >= start_day
# A quote's own shots drive the cut when it has at least this many.
MIN_SCENES = 4
MAX_SCENES = 8


# The explained Short runs ~30-35 s: no shot may hold longer than about this
# (doctrine §7), so the painted shots are cycled (a revisit reuses the same
# painting, with its own move: no extra paintings) rather than stretched.
EXPLAIN_MAX_SHOT_SECONDS = 5.0
SUBSCRIBE_TAIL = "0.4"      # the subscribe line ends this long before the last frame


def _pick_third(post_rows: list, posts_today: int) -> dict | None:
    """The third-slot entry (a short list or a one-minute true story,
    src/third_slot.py) this post airs, or None: the day's normal edit airs.
    Only the day's third post and only while edit_type.third_format_wanted()
    (REEL_THIRD_FORMAT / REEL_THIRD_FORMAT_FROM) is on for the air day; the
    queue alternates list and story and never repeats an entry. An entry that
    breaks the shelf's rules (scripts/shelf.py third_problems) or any error is
    None too: a post must never be lost. A rehearsal's REEL_THIRD_ID (DRY_RUN
    only) forces an entry, the design lab's way to look at one. The day's SECOND
    post may be a five-rules entry, when the style lab calls for one."""
    if os.environ.get("REEL_FORMAT", "edit") != "edit":
        return None
    if DRY_RUN and os.environ.get("REEL_EDIT_ID", "").strip():
        return None            # the design lab asked for one edit
    try:
        if not edit_type.third_format_wanted():
            return None
        forced = os.environ.get("REEL_THIRD_ID", "").strip()
        if forced and DRY_RUN:
            entry = next((e for e in third_slot.load() if e.get("id") == forced), None)
            print(f"  [lab] REEL_THIRD_ID={forced}: " + ("rendering it" if entry else "not in the queue"))
        else:
            entry = third_slot.pick(post_rows, posts_today)
            if entry is None and not (DRY_RUN and style_lab.explicit_style()):
                entry = third_slot.pick_rules(post_rows, posts_today)
            if entry is None and posts_today == third_slot.THIRD_POST_INDEX:
                print("  [third] the queue holds nothing to air: today's normal edit")
        if entry is None:
            return None
        import shelf
        bad = shelf.third_problems(entry, [e for e in third_slot.load() if e.get("id") != entry["id"]],
                                   post_rows)
        if bad:
            print(f"  [third] {entry['id']} breaks the queue's rules ({bad[0]}): today's normal edit")
            return None
        return entry
    except Exception as e:  # noqa: BLE001  a post must never be lost
        print(f"  [third] could not pick an entry ({type(e).__name__}: {str(e)[:160]}): today's normal edit")
        return None


def _lab_safe_edit(post_rows: list, posts_today: int, edit: dict | None, third: dict | None,
                   forced: str = "") -> dict | None:
    """A quote carrying one of the owner's hard hooks never airs in the style lab's slot:
    the lab re-styles it, so the hard-hooks test would lose it. When the lab is due, such
    a quote waits for a normal slot and the lab takes the next quote without one."""
    if edit is None or third is not None or not edit.get("hookSet") or forced:
        return edit
    try:
        due = (style_lab.explicit_style() if DRY_RUN else None) or style_lab.pick(post_rows, posts_today)
        if not due:
            return edit
        alt = edits.pick_without_hookset(post_rows)
        if alt:
            print(f"  [style-lab] {edit['id']} carries a hard hook: it waits for a normal slot; the lab airs {alt['id']}")
            return alt
    except Exception as e:  # noqa: BLE001  a post must never be lost
        print(f"  [style-lab] could not check the hard hook ({type(e).__name__}): today's pick")
    return edit


def _pick_lab(post_rows: list, posts_today: int, edit: dict | None, third: dict | None) -> dict | None:
    """The style lab's pick for this post (src/style_lab.py; owner 2026-12-17): the day's
    SECOND post, inside REEL_STYLE_LAB_FROM..UNTIL, airs one of five bold styles on the
    normal shelf pick: {"style", "asked", "edit"} or None (the day's normal edit airs).
    REEL_LAB_STYLE (DRY_RUN only) renders one named style, whatever the slot: the design
    lab's way in. Any error is None: a post must never be lost."""
    if edit is None or third is not None or os.environ.get("REEL_FORMAT", "edit") != "edit":
        return None
    try:
        forced = style_lab.explicit_style() if DRY_RUN else None
        if forced:
            asked = forced
            print(f"  [lab] REEL_LAB_STYLE={forced}: rendering it")
        else:
            if DRY_RUN and os.environ.get("REEL_EDIT_ID", "").strip():
                return None            # the design lab asked for one edit in a look
            # a five-rules entry airs through _pick_third; here it has none left, or it broke a rule
            asked = style_lab.pick(post_rows, posts_today, rules=False)
            if asked is None:
                return None
        style = style_lab.resolve(asked, edit["id"])
        if style != asked:
            print(f"  [style-lab] {asked} has no hook for {edit['id']}: it airs as {style}")
        return {"style": style, "asked": asked, "edit": edit["id"]}
    except Exception as e:  # noqa: BLE001  a post must never be lost
        print(f"  [style-lab] could not pick a style ({type(e).__name__}: {str(e)[:160]}): today's normal edit")
        return None


def _fail_over(lab: dict | None, third: dict | None = None) -> None:
    """The narration failed: switch the lab (or the third slot) off for the re-run, so the
    day's normal edit airs. A five-rules Short is both: the lab's slot, the third slot's code."""
    if lab or (third or {}).get("kind") == third_slot.RULES:
        os.environ["REEL_STYLE_LAB"] = "0"
    if not lab:
        os.environ["REEL_THIRD_FORMAT"] = "0"


def _paint_edit(pack: dict, content: dict, fmt: str, broll: list, n_flavors: int,
                seconds: float = 0.0, lab: dict | None = None) -> None:
    """Turn an edit's style pack into the painted look when it is asked for.

    The shot list: the quote's `scenes` (the scene writer's 6-8 shots, in
    order) when it has them, every slot painted from one, with the stock
    keyword at the same position kept as that slot's fallback; otherwise the
    stock keywords, which src/painter.py turns into painted scenes. The type
    that goes with the whole look is set by _type_edit (below)."""
    if fmt != "edit":
        return
    look = os.environ.get("REEL_EDIT_LOOK", "").strip().lower()
    picture = os.environ.get("REEL_PICTURE", "").strip().lower()
    if look != "painted" and picture != "painted":
        return
    if lab and not style_lab.STYLES[lab["style"]]["paint"]:
        return                        # words on black: no paintings at all (saves Cloudflare neurons)
    pack.update(PAINTED_PICTURE)
    pack["REEL_PAINT_KEY"] = content.get("_edit_id") or ""
    pack["REEL_PAINT_BORROW"] = "1"          # a painting that cannot be made: another of this Short's, never stock
    shots = [s for s in (content.get("_scenes") or []) if isinstance(s, str) and s.strip()]
    emotional = emotion_wanted()
    if emotional:
        pack.update(EMOTION_ENV)
        # The face-first shots, when Plutarch wrote them for this quote.
        shots = [s for s in (content.get("_scenes_emotional") or []) if isinstance(s, str) and s.strip()] or shots
    # Five rules: two pictures a rule, cut on its number and on its quote (src/third_slot.py).
    ruled = third_slot.rule_shots(content, emotional) if content.get("_third_kind") == third_slot.RULES else []
    shots = ruled or shots
    fast = bool(lab) and lab["style"] == "fast_cut" and content.get("_lab_beats")
    if fast:
        # The fast cut: the quote's face-first variants then its scenes, at most 10 paintings,
        # 8-10 quick slots on the music's beat (a revisit reuses a painting: no new one).
        shots = style_lab.fast_cut_shots(content) or shots
    if len(shots) >= MIN_SCENES:
        shots = shots[:(style_lab.FAST_CUT_MAX_PAINTINGS if fast else len(shots) if ruled else MAX_SCENES)]
        fallback = list(broll) or [pack.get("REEL_BG_FLAVOR", "")]
        n_slots = len(shots)
        if (content.get("_explained") or content.get("_third")) and seconds > 0 and not ruled:
            n_slots = max(n_slots, math.ceil(seconds / EXPLAIN_MAX_SHOT_SECONDS))
        if fast:
            n_slots = content["_lab_beats"]["slots"]
        loop_back = bool(ruled) or (bool(lab) and style_lab.STYLES[lab["style"]]["env"].get("REEL_LOOP_BACK") == "1")
        if loop_back:
            n_slots += 1               # one more shot: the hook's own picture again, so the end loops into the start
        for i in range(max(n_flavors, n_slots)):
            for k in ("REEL_BG_FLAVOR", "REEL_PAINT_SCENE", "REEL_PAINT_REUSE"):
                pack.pop(f"{k}{i if i else ''}", None)
        pack["REEL_BG_CLIPS"] = str(n_slots)
        for i in range(n_slots):
            # Past the written shots, revisit them in order (never the hook shot).
            src = i if i < len(shots) else 1 + (i - len(shots)) % (len(shots) - 1)
            if loop_back and i == n_slots - 1:
                src = 0                # the last frame is the hook's picture
            pack[f"REEL_PAINT_SCENE{i if i else ''}"] = shots[src].strip()
            pack[f"REEL_BG_FLAVOR{i if i else ''}"] = fallback[src % len(fallback)]
            if src != i:
                pack[f"REEL_PAINT_REUSE{i if i else ''}"] = str(src)
        if ruled:
            pack["REEL_PAINT_MAX_PER_RUN"] = "20"     # eleven pictures and their repaints (the default 12 left two unpainted)
        if ruled and content.get("_cuts") and len(content["_cuts"]) == n_slots:
            pack["REEL_BG_SECONDS"] = ",".join(f"{x:.3f}" for x in content["_cuts"])
    print(f"  [painter] painted picture: "
          f"{len(shots) if len(shots) >= MIN_SCENES else 0} written shots, "
          f"{pack.get('REEL_BG_CLIPS')} slots")
    if look != "painted":
        return
    pack.update(PAINTED_LOOK)


def _type_edit(pack: dict, content: dict, fmt: str) -> None:
    """Callimachus's type (src/edit_type.py, REEL_TYPE=v2) with its gold words
    (data/edit_type.json, the one place they live) and the source line under
    the author: with the whole new look (REEL_EDIT_LOOK=painted), or alone
    (REEL_EDIT_TYPE=v2: the design lab's "type" look). Off otherwise."""
    if fmt != "edit":
        return
    look = os.environ.get("REEL_EDIT_LOOK", "").strip().lower()
    if look == "painted" or edit_type.enabled(os.environ.get("REEL_EDIT_TYPE")):
        pack.update(edit_type.style_env(content))
        if content.get("_journalCta") and (content.get("_pitch_spoken") or not content.get("_explained")):
            # no spoken pitch (the shorter ending, 2026-12-17) = no journal card either
            pack["REEL_END_CARD"] = journal_cta.card_text(explained=bool(content.get("_explained")))
            pack["REEL_END_CARD_ACCENT"] = journal_cta.CARD_ACCENT
            pack["REEL_END_CARD_SECONDS"] = str(journal_cta.CARD_SECONDS)
        if content.get("_explained"):
            # What the renderer finds in the narration after the quote (src/render.py).
            # The feedback round's spoken ask follows the explanation and is captioned like it.
            pack["REEL_EXPLAIN_TEXT"] = f"{content['_explain']} {content.get('_ask_spoken') or ''}".strip()
            pack["REEL_EXPLAIN_RED"] = ",".join(content.get("_explain_red") or [])
            if content.get("_pitch_spoken"):
                pack["REEL_PITCH_TEXT"] = content["_pitch_spoken"]
            if content.get("_subscribe"):
                # The spoken subscribe line after the pitch (src/tts.py): its words are
                # captioned, and the video ends just after it (the explained tail is 2 s).
                pack["REEL_SUBSCRIBE_TEXT"] = tts_mod.SUBSCRIBE_TEXT
                pack["REEL_TAIL"] = content.get("_subscribe_tail") or SUBSCRIBE_TAIL
        if content.get("_third"):
            # The third Short's formats (src/third_slot.py): what the renderer finds in the
            # narration after the hook, then the same subscribe outro the edits end on.
            pack["REEL_THIRD_PLAN"] = json.dumps(content["_third_plan"], ensure_ascii=False)
            pack["REEL_HOOK_EMPHASIS"] = content["_third"].get("hook_gold", "")
            if content.get("_subscribe"):
                pack["REEL_SUBSCRIBE_TEXT"] = tts_mod.SUBSCRIBE_TEXT
                pack["REEL_TAIL"] = content.get("_subscribe_tail") or SUBSCRIBE_TAIL
        if content.get("_lab") and content.get("_lab_plan"):
            # The style lab (src/style_lab.py): the same on-screen plan as the third slot's
            # (hook, quote, an optional line), with no outro; a contrast hook's own gold word.
            pack["REEL_THIRD_PLAN"] = json.dumps(content["_lab_plan"], ensure_ascii=False)
            if "_lab_hook_gold" in content:
                pack["REEL_HOOK_EMPHASIS"] = content["_lab_hook_gold"]
        top = content.get("_topical")
        if top and top.get("punch"):
            # Fama's hook has its own highlighted word; the quote's gold words stay.
            pack["REEL_HOOK_EMPHASIS"] = top["punch"]


INSPECTOR_LOG = ROOT / "data" / "inspector.csv"
TOPICAL_LOG = ROOT / "data" / "topical_log.csv"


def spoken_script(act1: str, act3: str, explain: str, ask: str = "", pitch: str = "") -> str:
    """What the explained narration says, for the listen-check. `pitch` is ""
    from the air day REEL_PITCH_OFF_FROM: it is no longer spoken."""
    return " ".join(x for x in (act1, act3, explain, ask, pitch) if x).replace("  ", " ")


class _ThirdFailed(Exception):
    """The third-slot narration could not be made: the day's normal edit airs."""


def _with_outro(p, timings: list, segments: dict, voice_id: str) -> tuple:
    """The owner's subscribe line after a third-slot narration, as the edits
    end (src/tts.py append_subscribe_outro): (timings, segments, outro?, the
    narration alone for the listen-check). The Short airs without the line if
    it cannot be made."""
    import shutil
    import tempfile
    alone = Path(tempfile.gettempdir()) / f"{Path(p).stem}.narration{Path(p).suffix}"
    try:
        shutil.copyfile(p, alone)
    except OSError:
        alone = None
    more = tts_mod.append_subscribe_outro(p, timings, segments, voice_id=voice_id)
    if not more:
        return timings, segments, False, None
    return more[0], more[1], True, alone


def listen_target(audio_path, spoken: str, outro: bool, narration_only=None) -> tuple:
    """(audio, script) the listen-check compares. The owner's subscribe line is
    one fixed clip, listened to once when it is made (src/tts.py), so a Short's
    check hears only its own narration; without that copy, the line joins the
    script (2026-12-07: the clip's "want to" heard as "wanna" blocked a post)."""
    if outro and narration_only and Path(narration_only).exists():
        return Path(narration_only), spoken
    return audio_path, (f"{spoken} {tts_mod.SUBSCRIBE_TEXT}" if outro else spoken)


def _log_topical(today: str, content: dict, upload_result: dict) -> None:
    """One row per LIVE Short that aired on Fama's plan (data/topical_log.csv:
    date, video_id, edit, trend, source, hook). Never stops a post."""
    top = content.get("_topical")
    if not top:
        return
    try:
        import csv
        new = not TOPICAL_LOG.exists()
        with open(TOPICAL_LOG, "a", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            if new:
                w.writerow(["date", "video_id", "edit", "trend", "source", "hook"])
            t = top.get("trend", {})
            w.writerow([today, (upload_result or {}).get("video_id") or (upload_result or {}).get("id", ""),
                        content.get("_edit_id", ""), t.get("topic", ""), t.get("source", ""),
                        top.get("hook", "")])
    except Exception as e:  # noqa: BLE001
        print(f"  [fama] topical log skipped: {e}", file=sys.stderr)


def _shots_summary() -> list[dict]:
    """The painted look's shots in this render: scene, seed, paintings tried
    and the inspector's verdict ([] for the old look or on any error)."""
    try:
        import painter
        out = []
        for i in sorted(painter.SLOTS):
            sl = painter.SLOTS[i]
            v = sl.get("inspect") or {}
            out.append({"slot": i, "painted": bool(sl.get("ok")), "scene": (sl.get("scene") or "")[:160],
                        "seed": sl.get("seed"), "tries": sl.get("tries", 1),
                        **({"animated": True} if sl.get("animated") else {}),
                        "inspector": {True: "pass", False: "flagged"}.get(v.get("ok"), "unseen"),
                        "problems": v.get("problems") or []})
        return out
    except Exception:  # noqa: BLE001
        return []


def _log_inspection(date: str, content: dict, upload_result) -> None:
    """One row per painted shot of a LIVE post: what the inspector
    (src/inspector.py) saw and did. The weekly crew review learns from it
    (owner 2026-11-11: "continuously improve the shorts utilizing the agents
    specific tasks"). Never raises: a log line must never cost a post."""
    try:
        import csv
        import painter
        slots = dict(painter.SLOTS)
        if not slots or content.get("format") != "edit":
            return
        new = not INSPECTOR_LOG.exists()
        with open(INSPECTOR_LOG, "a", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            if new:
                w.writerow(["date", "edit", "video_id", "slot", "tries", "verdict", "problems", "seed", "scene"])
            for i in sorted(slots):
                sl = slots[i]
                v = sl.get("inspect") or {}
                verdict = ("stock" if not sl.get("ok") else
                           {True: "pass", False: "flagged"}.get(v.get("ok"), "unseen"))
                w.writerow([date, content.get("_edit_id", ""), (upload_result or {}).get("video_id", ""),
                            i, sl.get("tries", 1), verdict, "; ".join(v.get("problems") or []),
                            sl.get("seed", ""), (sl.get("scene") or "")[:160]])
    except Exception as e:  # noqa: BLE001
        print(f"  [inspector] could not log this post's shots: {e}", flush=True)


def _apply_corrections(env: dict, issues: list, attempt: int) -> dict:
    """Return updated env-var dict based on QA issues for the next render."""
    env = dict(env)
    joined = " ".join(issues).lower()

    if "clip" in joined or "safe zone" in joined:
        # Push captions inward and shrink hook font
        marginv = int(env.get("REEL_CAPTION_MARGINV", "470"))
        env["REEL_CAPTION_MARGINV"] = str(min(marginv + 80 * attempt, 700))
        hook_fs = int(env.get("REEL_HOOK_FONTSIZE", "94"))
        env["REEL_HOOK_FONTSIZE"] = str(max(hook_fs - 15, 60))

    if "contrast" in joined or "unreadable" in joined:
        # Darken the grade so white text reads (render.py subtracts this
        # from the eq brightness)
        darken = float(env.get("REEL_EXTRA_DARKEN", "0"))
        env["REEL_EXTRA_DARKEN"] = f"{min(darken + 0.08, 0.30):.2f}"
        # ...and try a different clip — contrast failures are usually the
        # background's fault
        env["REEL_BG_OFFSET"] = str(attempt)

    if "frozen" in joined or "black frame" in joined or "tone" in joined or "mismatch" in joined:
        # Shift the deterministic background pick so the retry gets a new clip
        env["REEL_BG_OFFSET"] = str(attempt)

    if "too dark" in joined:
        # The preflight luma floor. Until 2026-09-28 retries never saw this
        # (only qa_check issues reached this function), so all five attempts
        # re-rendered the same 12% frame. Lift the exposure a step per attempt,
        # drop any extra darkening, and try different clips.
        br = float(env.get("REEL_BRIGHTNESS", "-0.06"))
        env["REEL_BRIGHTNESS"] = f"{min(br + 0.07, 0.20):.2f}"      # thumbnail
        # The VIDEO grade: +0.08 a step (one step lifts ~20/255 after the mono
        # contrast), capped so a retry can never wash a frame out.
        lift = float(env.get("REEL_BRIGHTNESS_LIFT", "0"))
        env["REEL_BRIGHTNESS_LIFT"] = f"{min(lift + 0.08, 0.30):.2f}"
        env["REEL_EXTRA_DARKEN"] = "0"
        env["REEL_BG_OFFSET"] = str(attempt)

    if "desync" in joined or "sync" in joined or "mispronounce" in joined:
        # Shift caption vertical margin slightly
        marginv = int(env.get("REEL_CAPTION_MARGINV", "470"))
        env["REEL_CAPTION_MARGINV"] = str(min(marginv + 40, 700))

    return env


def explained_plan(content: dict, spoken_quote: bool, lesson_text: str) -> tuple:
    """(explain, pitch) when this Short airs in the explained format, else
    ("", ""). All of: an edit that speaks its quote; the switch on for the air
    day (edit_type.explain_wanted: REEL_EXPLAIN, else REEL_EXPLAIN_FROM); the
    v2 type (the explanation's captions and the end card live there); and a
    quote with an `explain` that passes the shelf's rules. The pitch is the
    quote's own, else journal_cta.CLOSING_LINE. A quote without `explain`
    simply airs in today's format."""
    if content.get("format") != "edit" or not spoken_quote or lesson_text.strip():
        return "", ""
    if not edit_type.explain_wanted():
        return "", ""
    look = os.environ.get("REEL_EDIT_LOOK", "").strip().lower()
    if not (look == "painted" or edit_type.enabled(os.environ.get("REEL_EDIT_TYPE"))):
        print("  [explain] switch is on but the v2 type is not: today's format")
        return "", ""
    explain = (content.get("_explain") or "").strip()
    if not explain:
        return "", ""
    try:
        import shelf
        bad = shelf.explain_problems({"author": content.get("author", ""), "explain": explain,
                                      "explain_red": content.get("_explain_red") or []})
        pitch = (content.get("_pitch") or "").strip()
        if pitch and shelf.explain_problems({"pitch": pitch}):
            print(f"  [explain] the quote's pitch breaks the rules ({shelf.explain_problems({'pitch': pitch})[0]}): the standard line")
            pitch = ""
    except Exception as e:  # noqa: BLE001  a check that cannot run never stops a post
        print(f"  [explain] could not check the explanation ({e}): today's format")
        return "", ""
    if bad:
        print(f"  [explain] the explanation breaks the shelf's rules ({bad[0]}): today's format")
        return "", ""
    return explain, pitch or journal_cta.CLOSING_LINE


def apply_explained_journal(content: dict, pitch_text: str, ask_text: str = "",
                            spoken: bool = True) -> None:
    """The journal rides on EVERY explained Short (owner 2026-11-29): the
    description's tracking link and the pitch line as the pinned comment; and,
    while `spoken` (edit_type.pitch_wanted), the spoken pitch with its end card
    (via _journalCta, see _type_edit). From 2026-12-17 (the shorter ending)
    `spoken` is False: no spoken line, no card; the description and the pinned
    comment still carry the journal. During the feedback round
    (src/feedback_ask.py) Brian also says `ask_text` after the explanation and
    the pinned comment is the feedback question instead of the pitch."""
    content["_explained"] = True
    content["_ask_spoken"] = ask_text
    content["_journalCta"] = True
    content["_pitch_spoken"] = pitch_text if spoken else ""
    content["pinned_comment"] = feedback_ask.pinned() or journal_cta.pinned_for(pitch_text)


def _render_with_env(
    env_overrides: dict, *,
    quote: str, author: str, audio_path: Path, out_path: Path,
    theme: str, word_timings: list, hook: str, callout_words: list = None,
    music_path: Path = None, mission: str = "",
) -> Path:
    """Set env overrides, reload render module constants, call render_reel."""
    saved = {}
    for k, v in env_overrides.items():
        if k.startswith("_"):   # internal hint flags — skip
            continue
        saved[k] = os.environ.get(k)
        os.environ[k] = v

    try:
        importlib.reload(render_mod)
        rendered = render_mod.render_reel(
            quote=quote, author=author, audio_path=audio_path,
            out_path=out_path, theme=theme, word_timings=word_timings,
            hook=hook, callout_words=callout_words or [],
            music_path=music_path, mission=mission,
        )
        # Loudness mastering to YouTube's -14 LUFS, measured (src/master.py):
        # only when the style pack asks (the new look; owner's pick pending).
        target = master_mod.target_from_env()
        if target is not None:
            master_mod.master(rendered, target=target)
        return rendered
    finally:
        for k, orig in saved.items():
            if orig is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = orig


# ---------------------------------------------------------------------------
# QA log
# ---------------------------------------------------------------------------

def _append_qa_log(date: str, attempt: int, issues: list, severity: str, uploaded: bool):
    entry = (
        f"\n## {date} — attempt {attempt}\n"
        f"- uploaded: {uploaded}\n"
        f"- severity: {severity}\n"
        f"- issues:\n"
        + "".join(f"  - {i}\n" for i in issues)
    )
    with open(QA_LOG, "a", encoding="utf-8") as fh:
        fh.write(entry)


# ---------------------------------------------------------------------------
# GitHub issue
# ---------------------------------------------------------------------------

def _open_github_issue(title: str, body: str):
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    token = os.environ.get("GITHUB_TOKEN", "")
    if not repo or not token:
        print(f"  [issue] GITHUB_TOKEN/REPOSITORY missing; would open: {title}", file=sys.stderr)
        return
    data = json.dumps({"title": title, "body": body}).encode()
    req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/issues",
        data=data,
        headers={
            "Authorization": f"token {token}",
            "Content-Type": "application/json",
            "Accept": "application/vnd.github+json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req) as resp:
            issue = json.loads(resp.read())
            print(f"  [issue] opened #{issue['number']}: {issue['html_url']}")
    except Exception as e:
        print(f"  [issue] open failed: {e}", file=sys.stderr)


# ---------------------------------------------------------------------------
# Backup bank helpers
# ---------------------------------------------------------------------------

def _count_backups() -> int:
    BACKUPS_DIR.mkdir(exist_ok=True)
    return sum(1 for _ in BACKUPS_DIR.glob("*.json"))


BACKUP_MAX_AGE_DAYS = int(os.environ.get("BACKUP_MAX_AGE_DAYS", "3"))


def _load_backup():
    """Return (video_path, metadata_dict, meta_file) or None.

    EXPIRES stale backups instead of posting them: the bank once held videos
    rendered a MONTH earlier — every render/voice/caption fix since was missing
    from them, so a QA-failure day silently published outdated aesthetics
    ("my changes don't show up"). Anything older than BACKUP_MAX_AGE_DAYS is
    deleted here; the nightly top-up refills the bank with current-code
    renders.
    """
    BACKUPS_DIR.mkdir(exist_ok=True)
    today = datetime.date.today()
    for meta_file in sorted(BACKUPS_DIR.glob("*.json")):
        try:
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
            created = meta.get("created", "")
            try:
                age = (today - datetime.date.fromisoformat(created)).days
            except ValueError:
                age = 999  # unparseable = ancient; expire it
            if age > BACKUP_MAX_AGE_DAYS:
                print(f"  [backup] {meta.get('filename','?')} is {age}d old "
                      f"(> {BACKUP_MAX_AGE_DAYS}d) — expiring, not posting")
                _remove_backup(meta_file)
                continue
            vp = BACKUPS_DIR / meta["filename"]
            if vp.exists():
                return vp, meta, meta_file
        except Exception:
            continue
    return None


def _remove_backup(meta_file: Path):
    try:
        meta = json.loads(meta_file.read_text(encoding="utf-8"))
        (BACKUPS_DIR / meta["filename"]).unlink(missing_ok=True)
    except Exception:
        pass
    meta_file.unlink(missing_ok=True)


def _add_to_backup_bank(today: str, music_track: dict):
    """Render, QA, and store one evergreen short in the backup bank."""
    # The bank exists to cover a QA failure with a DIFFERENT video, so it can
    # only be topped up by the generator. With generation off there is nothing
    # to add; say so once instead of raising inside the try below.
    if not llm.available():
        print(f"  [backup] top-up skipped ({llm.reason()}) — bank stays as it is")
        return

    print("  [backup] rendering evergreen short...")
    try:
        content = generate_content()
        hook = content["hook"].strip()
        spoken = f"{hook.rstrip('.!? ')}. {content['voiceover_text']}"
        audio_path = ROOT / "data" / f"{today}_bk_voice.mp3"
        audio_path, word_timings = synthesize_voice(spoken, audio_path)

        video_name = f"{today}_bk_reel.mp4"
        video_path = BACKUPS_DIR / video_name
        bk_music = music_mod.fetch_music(music_track, ROOT / "data" / f"{today}_bk_music.mp3")
        # Backups are committed to git, and GitHub rejects pushes with files
        # over 100 MB — a 125 MB backup killed the whole 2026-07-12 22:00 run
        # (post never logged). Render backups at a higher CRF so they always
        # fit; visual difference at 1080x1920 CRF 27 is negligible.
        _render_with_env(
            {"REEL_CRF": os.environ.get("REEL_BACKUP_CRF", "27")},
            quote=content["quote"], author=content["author"],
            audio_path=audio_path, out_path=video_path,
            theme=content["theme"], word_timings=word_timings, hook=hook,
            callout_words=content.get("callout_words", []),
            music_path=bk_music,
        )

        # Render intermediates (background clips, caption/click sidecars) land
        # next to out_path in backups/ and must never reach git — one bg
        # intermediate hit 201 MB. Delete them here regardless of QA outcome.
        for junk in BACKUPS_DIR.glob(f"{today}_bk_reel.*"):
            if junk.suffix not in (".mp4", ".json") or ".bg" in junk.name:
                junk.unlink(missing_ok=True)

        qa = run_qa(video_path, content["quote"])
        if qa["pass"] and video_path.exists() and video_path.stat().st_size > 95_000_000:
            # Still too big even at backup CRF — discard rather than poison the
            # next git push (GitHub hard-rejects >100 MB).
            print("  [backup] rendered file exceeds git-safe size — discarding")
            video_path.unlink(missing_ok=True)
            audio_path.unlink(missing_ok=True)
            return
        if not qa["pass"] and qa["severity"] == "high":
            print("  [backup] QA high-severity — discarding")
            video_path.unlink(missing_ok=True)
            audio_path.unlink(missing_ok=True)
            return

        meta = {
            "filename": video_name,
            "title": f'{content["quote"][:70]} | {content["author"]}',
            "description": (
                content["caption"] + "\n\n" + " ".join(content["hashtags"])
                + promo.description_block()
            ),
            "tags": content["hashtags"],
            "created": today,
            "qa_issues": qa.get("issues", []),
            # kept so a backup upload can be logged to posts.csv like a normal
            # post (rotation history + quote dedup stay accurate)
            "theme": content["theme"],
            "quote": content["quote"],
            "author": content["author"],
        }
        (BACKUPS_DIR / f"{today}_bk_reel.json").write_text(
            json.dumps(meta, indent=2), encoding="utf-8"
        )
        audio_path.unlink(missing_ok=True)
        print(f"  [backup] added {video_name} (bank now {_count_backups()})")
    except Exception as e:
        print(f"  [backup] failed: {e}", file=sys.stderr)


# ---------------------------------------------------------------------------
# The hand-over to Echo (Instagram)
# ---------------------------------------------------------------------------

POSTED = ROOT / "data" / "posted"


def _citation(content: dict) -> str:
    """Where an edit's quote comes from (data/edit_quotes.json)."""
    if content.get("_third"):
        return "; ".join(q["citation"] for q in third_slot.entry_quotes(content["_third"]))
    if content.get("_edit_id"):
        return next((q.get("citation", "") for q in edits.load() if q["id"] == content["_edit_id"]), "")
    return content.get("citation", "") or ""


def _hand_to_echo(video: Path, result: dict, fields: dict) -> None:
    """Leave an uploaded Short for Echo, who posts it to Instagram
    (scripts/echo.py): daily-short uploads data/posted/ as the posted-short
    artifact, which Echo's job opens. Best effort: Instagram must never cost
    a YouTube post (owner 2026-10-28: Echo runs the Instagram account)."""
    vid = (result or {}).get("video_id")
    if not vid or not Path(video).exists():
        return
    try:
        import shutil
        d = POSTED / vid
        d.mkdir(parents=True, exist_ok=True)
        shutil.copy2(video, d / "reel.mp4")
        (d / "post.json").write_text(json.dumps({
            "video_id": vid, "url": result.get("url"),
            "uploadedAt": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "video": "reel.mp4", **fields}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"  [echo] handed {vid} to Echo for Instagram")
    except Exception as e:  # noqa: BLE001
        print(f"  [echo] hand-over failed: {e}", file=sys.stderr)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    # A rehearsal (DRY_RUN) renders for the day its post airs: src/airday.py.
    today = airday.today().isoformat()
    print(f"[{today}] daily_post starting")

    BACKUPS_DIR.mkdir(exist_ok=True)

    # Analytics-weighted voice and music selection; also used for duplicate-run
    # guard (check if today already has an entry in posts.csv).
    post_rows = _load_post_rows()
    posts_today = sum(1 for r in post_rows if r.get("date") == today)
    global POSTS_TODAY
    POSTS_TODAY = posts_today
    if posts_today >= MAX_POSTS_PER_DAY:
        print(f"[{today}] already posted {posts_today}/{MAX_POSTS_PER_DAY} times today — skipping")
        return
    since = hours_since_last_post() if MIN_GAP_HOURS else None
    if MIN_GAP_HOURS and since is not None and since < MIN_GAP_HOURS:
        print(f"[{today}] last video went live {since:.1f}h ago (minimum gap "
              f"{MIN_GAP_HOURS:g}h) — skipping")
        return
    hour_utc = datetime.datetime.now(datetime.timezone.utc).hour
    if not slot_open(posts_today, hour_utc):
        print(f"[{today}] post {posts_today + 1} waits for its slot "
              f"({POST_SLOT_HOURS[posts_today]:02d}:00 UTC; now {hour_utc:02d}:00) — skipping")
        return

    # The curated true-story bank comes FIRST. These are hand-written and
    # human-approved, and the spoken words are never model-generated — a model
    # asked for a moving Stoic story invents a fluent, plausible, false one,
    # and this channel's rule is that quotes are genuine public-domain text.
    # When the bank is exhausted, fall through to the generated pipeline
    # rather than repeating one: a viewer who sees the same story twice
    # learns it was never personal.
    # STOIC EDITS are the main format from 2026-10-01 (owner: pivot to edits —
    # grand music, cool visuals, no story to explain). REEL_FORMAT=story
    # switches back to the story bank. When the edit bank runs out, the story
    # bank is the fallback, then the generator.
    # THE THIRD SHORT OF THE DAY (decisions 2026-12-16): a short list or a one-minute true story.
    third = _pick_third(post_rows, posts_today)
    edit = (edits.pick(post_rows) if os.environ.get("REEL_FORMAT", "edit") == "edit" else None) if third is None else None
    # The design lab (design-lab.yml; owner 2026-11-10: "Deploy agents to
    # design higher quality videos") renders one chosen quote in each look.
    # Honoured only in DRY_RUN: a live run always airs the shelf's own pick.
    forced = os.environ.get("REEL_EDIT_ID", "").strip()
    if forced and DRY_RUN and os.environ.get("REEL_FORMAT", "edit") == "edit":
        edit = next((q for q in edits.load() if q["id"] == forced), None) or edit
        print(f"  [lab] REEL_EDIT_ID={forced}: rendering {edit['id'] if edit else 'nothing'}")
    edit = _lab_safe_edit(post_rows, posts_today, edit, third, forced)
    lab = _pick_lab(post_rows, posts_today, edit, third)
    story = None if (edit or third) else stories.pick(post_rows)
    if third is not None:
        content = third_slot.as_content(third)
        third_nar = third_slot.narration(third)
        content["_third_plan"] = third_nar["plan"]
        print(f"  {'STYLE LAB: ' + style_lab.RULES_STYLE if third['kind'] == third_slot.RULES else 'THIRD SLOT: ' + third['kind']} "
              f"{third['id']}  ({len(third_slot.candidates(post_rows, kinds=(third['kind'],))) - 1} more of its kind in the queue)")
    elif edit is not None:
        content = edits.as_content(edit)
        print(f"  EDIT: {edit['id']}  ({edits.remaining(post_rows) - 1} left in the bank)")
        if lab is not None:
            lab["style"] = style_lab.apply(content, lab["style"])
            lab_nar = style_lab.narration(lab["style"], content)
            content["_lab_plan"] = lab_nar["plan"]
            if lab["style"] == "fast_cut":
                content["_lab_beats"] = {}      # filled once the voice exists (the beat grid needs its length)
            print(f"  STYLE LAB: {lab['style']} on {edit['id']}  ({style_lab.STYLES[lab['style']]['label']})")
    elif story is not None:
        content = stories.as_content(story)
        print(f"  STORY: {story['id']}  "
              f"(power {story['power']}, leaves-him-better {story['s5']}; "
              f"{stories.remaining(post_rows) - 1} left in the bank)")
        if story.get("caveat"):
            print(f"  caveat: {story['caveat']}")
    else:
        print("  story bank exhausted — falling back to generated content")
        try:
            content = generate_content()
        except ContentUnavailable as e:
            # Not a render failure. Burning five attempts and the backup bank
            # on this would be spending compute to fix something that is not
            # broken: there is simply no script for today.
            print(f"  NO SCRIPT TODAY: {e}", file=sys.stderr)
            print("  Nothing published. Write more scripts into "
                  "data/stories.json and the next run picks them up.",
                  file=sys.stderr)
            return
    print(f"  theme: {content['theme']}")
    print(f"  quote: {content['quote'][:60]}...")

    voice = pick_voice(post_rows)
    # The style lab's new narrator (src/tts.py VOICE_OVERRIDE); every other post speaks as Brian.
    lab_voice = style_lab.STYLES[lab["style"]].get("voice") if lab else None
    tts_mod.VOICE_OVERRIDE = (lab_voice["id"], lab_voice["name"]) if lab_voice else None
    print(f"  voice: {voice['name']} ({voice['id']})" + (f"  [style lab: {lab_voice['name']}]" if lab_voice else ""))
    music_track = music_mod.pick_music(post_rows)
    music_path = music_mod.fetch_music(music_track, ROOT / "data" / f"{today}_music.mp3")
    if music_path:
        print(f"  music: {music_track['name']} → {music_path.name}")
    else:
        print(f"  music: {music_track['name']} unavailable — no background music today")

    hook = content["hook"].strip()
    cta = content.get("cta", "").strip()

    # THREE ACTS (owner's format change, 2026-08-07):
    #   1. hook + story narrated, NO quote on screen
    #   2. quote appears, narration STOPS — a silent beat to read it
    #   3. narration returns with the LESSON (the quote is not read aloud;
    #      act3 below is voiceover_lesson + cta only)
    # "I have a hard time reading the quote while also listening to the
    # dialogue." Reading and listening compete; nothing is narrated over the
    # quote's reading beat any more.
    # F3 "the question" INVERTS act 1: the question sits on screen in silence
    # and the voice answers it, so the hook is NOT spoken — reading it aloud
    # while the viewer reads it would destroy the exact pause the format is
    # built on.
    is_question = content.get("format") == "question"
    lead = QUESTION_LEAD_SILENCE if is_question else 0.0
    if content.get("format") == "edit":
        # The music and the first picture land before anyone speaks.
        lead = EDIT_LEAD_IN
    if is_question:
        act1 = content["voiceover_story"]
    else:
        act1 = f"{hook.rstrip('.!? ')}. {content['voiceover_story']}"
    act3 = content["voiceover_lesson"]
    if cta:
        act3 = f"{act3} {cta}"
    # THE VOICE READS THE QUOTE. Owner, 2026-09-24: "The end quote honestly
    # feels almost annoying to read when im trying to listen to what the voice
    # is saying ... have it show later and also talk over it and have it be
    # followed in." The card used to arrive in a 2.4s silence and then stay up
    # while the lesson was spoken over it — reading one thing while hearing
    # another. Now the voice speaks the quote, the card shows ONLY while it is
    # spoken and highlights word by word (render.py, REEL_QUOTE_SPOKEN), and
    # then hands over to the lesson's captions. One text, and it is the one
    # being heard.
    spoken_quote = (not is_question) and bool(content.get("quote", "").strip()) and third is None and lab is None
    if spoken_quote:
        act3 = f"{content['quote'].strip()} {act3}"
    # THE EXPLAINED FORMAT (owner 2026-11-29, behind REEL_EXPLAIN / REEL_EXPLAIN_FROM,
    # off by default): the hook, the quote, Brian explaining it in plain English,
    # then one line for the journal with its end card. The journal then rides on
    # EVERY explained Short (card, pinned comment, tracking link), not only the
    # day's third; a quote with no `explain` airs in today's format.
    explain_text, pitch_text = explained_plan(content, spoken_quote, f"{content.get('voiceover_lesson', '')}{cta}")
    orig_pinned = content.get("pinned_comment")
    # The feedback round (owner 2026-12-02): Brian asks what people enjoyed and
    # want next; a Short that speaks its quote says it (after the explanation
    # when explained, else closing the narration). Off outside the window.
    ask_text = feedback_ask.spoken() if (content.get("format") == "edit" and spoken_quote) else ""

    def _plain_journal():
        # Cicero's test "journal-cta" (owner 2026-11-24): the day's third Short
        # closes with one line for the journal; its card, comment and tracking
        # link follow below. Nothing changes unless the ledger test is running.
        nonlocal act3
        for k in ("_explained", "_journalCta", "_explain", "_pitch_spoken", "_ask_spoken"):
            content.pop(k, None)
        if orig_pinned is not None:
            content["pinned_comment"] = orig_pinned
        if ask_text and ask_text not in act3:
            act3 = f"{act3} {ask_text}".strip()
            print(f"  [feedback] ask added after the quote: {ask_text!r}")
        if content.get("format") == "edit" and journal_cta.active(POSTS_TODAY):
            content["_journalCta"] = True
            content["pinned_comment"] = journal_cta.PINNED
            act3 = f"{act3} {journal_cta.CLOSING_LINE}".strip()
            print(f"  [journal-cta] closing line added: {journal_cta.CLOSING_LINE!r}")
        if content.get("format") == "edit" and feedback_ask.pinned():
            content["pinned_comment"] = feedback_ask.pinned()

    pitch_spoken = edit_type.pitch_wanted()      # False from the air day REEL_PITCH_OFF_FROM
    if third is not None:
        # The journal stays in the description and the pinned comment (the shorter ending).
        content["pinned_comment"] = feedback_ask.pinned() or journal_cta.pinned_for(journal_cta.CLOSING_LINE)
    elif lab is not None:
        pass        # hook, quote, nothing: no explanation, no spoken pitch, no journal card, no ask
    elif explain_text:
        apply_explained_journal(content, pitch_text, ask_text, spoken=pitch_spoken)
        print(f"  [explain] explained format: {len(explain_text.split())}-word explanation, "
              + (f"pitch {pitch_text!r}" if pitch_spoken else "no spoken pitch (the journal stays in the pinned comment)"))
    else:
        _plain_journal()
    explained = {"on": bool(explain_text), "outro": False}

    # Voiceover once; reused across render attempts
    audio_path = ROOT / "data" / f"{today}_voice.mp3"
    nar = third_nar if third is not None else (lab_nar if lab is not None else None)

    def _voice_it(fresh: bool = False):
        # A rehearsal's narration is reused when this Short airs (src/tts.py,
        # the still cache); `fresh` voices it again (a bad listen-check read).
        explained["outro"] = False
        explained["narration_only"] = None
        if nar is not None:
            try:
                p, t, first_end, _seg = tts_mod.synthesize_parts(
                    nar["parts"], nar["gaps"], audio_path, voice_id=voice["id"],
                    lead_silence=lead, use_cache=not fresh)
                if lab_voice and tts_mod.LAST_VOICE_NAME != lab_voice["name"]:
                    raise RuntimeError(f"{tts_mod.LAST_VOICE_NAME} spoke, not the lab's {lab_voice['name']}")
                if third is not None and edit_type.subscribe_wanted():
                    t, _seg, explained["outro"], explained["narration_only"] = _with_outro(p, t, _seg, voice["id"])
                return p, t, first_end
            except Exception as e:  # noqa: BLE001  the day's normal edit beats a failed post
                print(f"  [{'style-lab' if lab is not None else 'third'}] narration failed "
                      f"({type(e).__name__}: {str(e)[:160]}): today's normal edit")
                raise _ThirdFailed() from e
        if explained["on"]:
            try:
                p, t, qa, _seg = tts_mod.synthesize_explained(
                    act1, content["quote"].strip(), explain_text, pitch_text if pitch_spoken else "", audio_path,
                    voice_id=voice["id"], lead_silence=lead, read_beat=QUOTE_BREATH,
                    use_cache=not fresh, ask=ask_text)
                if edit_type.subscribe_wanted():
                    # The owner's closing line, one cached clip (src/tts.py):
                    # the Short airs without it if it cannot be made. The
                    # narration alone is kept aside for the listen-check.
                    import shutil
                    import tempfile
                    alone = Path(tempfile.gettempdir()) / f"{Path(p).stem}.narration{Path(p).suffix}"
                    try:
                        shutil.copyfile(p, alone)
                    except OSError:
                        alone = None
                    more = tts_mod.append_subscribe_outro(p, t, _seg, voice_id=voice["id"])
                    if more:
                        t, _seg = more
                        explained["outro"] = True
                        explained["narration_only"] = alone
                return p, t, qa
            except Exception as e:  # noqa: BLE001  a plain Short beats a failed post
                print(f"  [explain] narration failed ({type(e).__name__}: {str(e)[:160]}): today's format")
                explained["on"] = False
                _plain_journal()
        return synthesize_two_part(
            act1, act3, audio_path, voice_id=voice["id"], lead_silence=lead,
            read_beat=QUOTE_BREATH if spoken_quote else None, use_cache=not fresh)
    def _note_subscribe():
        content["_subscribe"] = bool(explained["outro"])
        if content["_subscribe"]:
            # the last frame lands SUBSCRIBE_TAIL s after the last word, whatever silence the clip ends with
            slack = max(0.0, tts_mod._audio_duration(audio_path) - float(word_timings[-1][2]))
            content["_subscribe_tail"] = f"{max(0.15, float(SUBSCRIBE_TAIL) - slack):.2f}"
    try:
        audio_path, word_timings, quote_appear = _voice_it()
    except _ThirdFailed:
        _fail_over(lab, third)
        return main()
    _note_subscribe()
    print(f"  voiceover -> {audio_path.name} ({len(word_timings)} word timings, "
          f"quote appears at {quote_appear:.1f}s)")

    # LISTEN-CHECK (owner, 2026-10-21, in the HQ). Nothing ever listened to the
    # narration: a dropped or garbled word aired as-is. ElevenLabs Scribe now
    # transcribes it and the transcript must match the script. A bad read is
    # voiced again once (text-to-speech varies run to run); a second bad read
    # that misses DIFFERENT words means the voice is unstable on this text, so
    # nothing airs this run and the content is set aside after two blocked
    # runs. The same words missed twice is the listener's blind spot (an odd
    # name), not the voice's, so it airs. Any failure to listen fails open.
    def _script():
        if nar is not None:
            return listen_target(audio_path, nar["spoken"], explained["outro"], explained.get("narration_only"))
        if explained["on"]:
            spoken = spoken_script(act1, act3, explain_text, ask_text, pitch_text if pitch_spoken else "")
            return listen_target(audio_path, spoken, explained["outro"], explained.get("narration_only"))
        return audio_path, f"{act1} {act3}"
    heard_path, script = _script()
    heard = listen_check.check(heard_path, script)
    print(f"  [listen-check] {heard.summary()}")
    if heard.ok is False:
        print("  [listen-check] voicing it again")
        try:
            audio_path, word_timings, quote_appear = _voice_it(fresh=True)
        except _ThirdFailed:
            _fail_over(lab, third)
            return main()
        _note_subscribe()
        heard_path, script = _script()
        again = listen_check.check(heard_path, script)
        print(f"  [listen-check] second read: {again.summary()}")
        if again.ok is False and again.missing != heard.missing:
            print("  [listen-check] two different bad reads: publishing NOTHING this run")
            if DRY_RUN:
                # a rehearsal says WHY nothing was rendered (edit-preview reads it), so
                # a blocked read is never reported as "ElevenLabs did not speak"
                out = ROOT / "data" / "preview"
                out.mkdir(parents=True, exist_ok=True)
                (out / "blocked.txt").write_text(
                    f"the listen-check heard two different bad reads ({again.reason}; "
                    f"missing: {' '.join(again.missing[:8])})\n", encoding="utf-8")
            _append_qa_log(today, 0, [f"listen-check: {again.reason}"], "high", uploaded=False)
            if content.get("_story_id"):
                stories.record_block(content["_story_id"], today, f"listen-check: {again.reason}"[:200])
            if content.get("_edit_id"):
                edits.record_block(content["_edit_id"], today, f"listen-check: {again.reason}"[:200])
            return
        if again.ok is False:
            print("  [listen-check] the same words were missed twice: the listener's blind spot, airing")

    video_path = ROOT / "data" / f"{today}_reel.mp4"

    # ---------------------------------------------------------------------------
    # Metadata — optimised for discovery and click-through
    # ---------------------------------------------------------------------------
    day = content.get("day_number", "")
    hook_clean = hook.rstrip(".!? ")

    # Title: hook-first (the scroll-stopper) + author (trust signal) + niche tags.
    # "Day N" moves to the description — it's for loyal fans, not new viewers.
    # The Shorts player ellipsizes long titles in its UI (platform behaviour we
    # can't disable, and longer keyword-rich titles measurably out-view short
    # ones) — so keep the length but trim at a WORD boundary, never mid-word.
    title = f'"{hook_clean}" — {content["author"]} | Stoicism'
    if content.get("_searchUse") == "titles":
        # The search its quote answers, once the owner said yes to titles
        # (data/search_research.md, Cicero's test "search-phrases").
        phrase = content["_search"]["phrase"]
        title = f'"{hook_clean}" | {phrase[0].upper()}{phrase[1:]} — {content["author"]}'
    if third is not None:
        title = third["title"].strip()           # the entry's own (shelf-checked: at most 90 characters)
    elif lab is not None:
        title = style_lab.title(content)         # the winners' style: the payoff, then the philosopher
    if len(title) > 90:
        title = title[:90].rsplit(" ", 1)[0].rstrip(" —|")

    # Expanded tags: hashtag list + author/niche SEO terms the algorithm uses
    # for topic matching.  YouTube allows up to 500 chars total.
    base_tags = [t.lstrip("#") for t in content["hashtags"]]
    seo_tags = [
        "stoicism", "stoic philosophy", "stoic quotes", "stoic wisdom",
        "daily stoicism", "stoic mindset", "ancient wisdom",
        content["author"].lower(),
        content["author"].split()[0].lower(),  # e.g. "marcus" standalone
        content["theme"].replace("/", " ").replace(" ", ""),
        "motivation", "self improvement", "philosophy", "mindset",
    ]
    if content.get("_search"):
        # the exact search first: YouTube matches tags word for word
        seo_tags = [content["_search"]["phrase"], f'{content["author"].lower()} quotes'] + seo_tags
    if content.get("_topical"):
        # Fama's keywords for today's event first: YouTube matches tags word for word
        seo_tags = [str(t) for t in content["_topical"].get("tags", [])] + seo_tags
    all_tags = list(dict.fromkeys(base_tags + seo_tags))[:30]  # dedup, cap at 30

    # Mission counter — enrols the viewer in a streak they can root for.
    # Subscribers compound; a mission is the cheapest reason to subscribe.
    mission_phrase = os.environ.get(
        "MISSION_PHRASE", "posting Stoic wisdom until discipline becomes cool again"
    )
    mission_desc = f"Day {day} of {mission_phrase}. Subscribe to follow the streak."
    mission_overlay = f"DAY {day} · UNTIL DISCIPLINE IS COOL AGAIN" if day else ""

    description = (
        f'{hook_clean}.\n\n'
        f'{mission_desc + chr(10) + chr(10) if day else ""}'
        f'{content["caption"]}\n\n'
        f'{" ".join(content["hashtags"])}'
        f'{promo.description_block()}'
    )
    if content.get("format") == "edit":
        # The owner's style since 2026-11-06 (a viral Short's description he
        # sent): three short paragraphs, a question for the comments, then the
        # quote and its source. src/edits.py:description().
        description = edits.description(content) + promo.description_block()
        if content.get("_journalCta"):
            description = journal_cta.with_tracking(description)
        if third is not None:
            # every quote word for word with its source; the journal stays in the description
            description = journal_cta.with_tracking(third_slot.description(content) + promo.description_block())
    music_credit = ""   # a CC BY track's credit line, which Instagram needs too

    # Experiment agent: assign this post's intro-sound + colour-grade combo.
    # QA-retry corrections merge ON TOP of this base so the variant sticks.
    preflight_verdict = ""
    exp_name, exp_env = pick_experiment(post_rows)
    # A format-test post is tagged as such so scripts/format_test.py can count
    # it. Without this the test would run and be unmeasurable.
    if content.get("format") == "question":
        exp_name = "ftest:the_question"
    # Story posts carry their id so stories.pick() can tell what has aired.
    # Without this the bank would re-serve the same script every single day.
    if content.get("_story_id"):
        exp_name = f"story:{content['_story_id']}"
    if content.get("_edit_id"):
        exp_name = f"edit:{content['_edit_id']}"
    if third is not None:
        exp_name = third_slot.experiment(third)      # "list:<id>" / "story3:<id>", for the analytics
    if lab is not None:
        exp_name = style_lab.experiment(lab["style"], content["_edit_id"])     # "style:<name>:<edit id>"
    posted = third_slot.log_fields(third) if third is not None else {}
    if lab is not None:
        posted = style_lab.log_fields(lab["style"], content["_edit_id"])
    print(f"  experiment: {exp_name}")

    # ---- Style packs: each format gets its own full presentation ----------
    # caption_only = no quote card, big centred captions (modern viral clip
    # look); ambience = generated diegetic soundscape replacing the music bed.
    STYLE_PACKS = {
        "pov":       {"REEL_STYLE": "caption_only", "_ambience": "rain_night"},
        "challenge": {"REEL_STYLE": "caption_only", "_ambience": "wind_dawn"},
        # F3 "the question" — the point is that the first frame looks like
        # NOTHING else in the feed: one question, plain type, near-black, in
        # silence. Every default that makes the channel look cinematic works
        # against that here, so they are all turned off deliberately:
        #   no captions      — the question is the only text on screen
        #   no motion        — stillness is the interrupt
        #   no atmosphere    — nothing drifting to look at
        #   no hook sound    — the silence has to be real
        #   heavy darkening  — it should read as a black screen with words
        # TRUE STORIES (2026-08-25). These are confessional scripts about
        # ordinary human failure, and every default in this pipeline was built
        # for the opposite register:
        #   caps off      — ALL CAPS is shouting, and shouting is the grindset
        #                   vocabulary this channel is trying to stop speaking
        #   wrap 30       — a 20-word hook at the 12-char default renders as
        #                   ELEVEN lines filling 63% of the frame
        #   fontsize 56   — auto-fit takes it down from there
        #   no BRAAAM     — a trailer sting under "I'm not ill, and I'm not
        #                   well" is a promise the script does not make
        #   no statue     — the guide bookends open every video on a marble
        #                   bust, the single most reproduced image in this
        #                   niche. A story about a man lying awake at 2am
        #                   should open on a bedroom, not on Rome.
        # Measured on two REAL published videos pulled down and looked at
        # (2026-08-25): mean luminance was 21.5% on a normal post and 12.8%
        # on an F3 post, dropping to 10% mid-video — a black rectangle on a
        # phone at low brightness, which is where this viewer is. The gold
        # corner brackets plus gold Impact-style caps over an AI statue is
        # also, frame for frame, the house style of the category YouTube is
        # demoting. Both go for stories.
        # STOIC EDIT: real epic music up front and loud, monochrome high-
        # contrast picture, fast cuts, big caps hook, quote followed word by
        # word. No braam, no frame, no cinematic drone.
        "edit": {
            "REEL_HOOK_CAPS": "1",
            "REEL_HOOK_WRAP": "16",
            "REEL_HOOK_SOUND": "0",
            "REEL_FRAME": "0",
            "REEL_CINEMATIC": "0",
            "REEL_EXTRA_DARKEN": "0",
            "REEL_BRIGHTNESS": "-0.02",
            "REEL_MONO": "1",
            "MUSIC_VOLUME": "0.38",
            "REEL_IMAGE_TAGGED_ONLY": "1",
            # Big text: the first preview's hook (62px, lower-case) and quote
            # (70px) read as captions, not as an edit.
            "REEL_HOOK_ASS_FONTSIZE": "96",
            # Hook text on screen from frame 0 (stop the scroll), not ~1s in.
            "REEL_HOOK_FROM_START": "1",
            "REEL_QUOTE_ASS_FS": "84",
            # Off-tone stock: "boxer training" returned a fitness-model clip.
            "REEL_BG_AVOID_TAGS": "woman,women,girl,fitness model,yoga,dance,wedding,party,beach",
            # Higgsfield is cancelled (owner, 2026-09-29). The repo variable
            # still said 1, so every slot spent ~7s on a refused request.
            "REEL_KLING_BG": "0",
            # Let the music carry 2s past the quote instead of cutting dead.
            "REEL_TAIL": "2.0",
            "REEL_BG_STRICT": "1",
            # ElevenLabs sound effects (owner, 2026-10-22: "Use all four,
            # rotating"): an impact on the first frame, a whoosh into the quote.
            # Edits only: classic posts already open on their own hook sound.
            "REEL_SFX": os.environ.get("REEL_EDIT_SFX", "0"),
            "_no_guide": True,
            "_epic": True,
        },
        "truestory": {
            "REEL_HOOK_CAPS": "0",
            "REEL_HOOK_WRAP": "30",
            "REEL_HOOK_FONTSIZE": "56",
            "REEL_HOOK_SOUND": "0",
            "REEL_HOOK_COLOR": "0xF2F2F2",
            "REEL_FRAME": "0",          # no gold corner brackets
            "REEL_CINEMATIC": "0",      # no teal-orange grade or halation
            "REEL_EXTRA_DARKEN": "0",
            "REEL_BRIGHTNESS": "-0.06", # was -0.25; keep mood, stay visible
            "_no_guide": True,
        },
        "question": {
            "REEL_CAPTIONS": "0",
            "REEL_MOTION": "0",
            "REEL_ATMOSPHERE": "0",
            "REEL_HOOK_SOUND": "0",
            "REEL_EXTRA_DARKEN": "0.30",
            "REEL_HOOK_COLOR": "0xF0E6C8",   # parchment, not the gold accent
            "_lead_silence": QUESTION_LEAD_SILENCE,
            "_experiment": "ftest:the_question",
        },
    }
    cinematic = os.environ.get("REEL_CINEMATIC", "1") not in ("0", "false", "False")
    # Per-format visual world — fallback when the content engine's
    # scene-matched broll_queries are missing.
    FORMAT_BG_FLAVOR = {
        "story":     "ancient rome ruins torchlight dramatic cinematic",
        "pov":       "city night rain window moody lonely cinematic",
        "rule":      "single marble statue spotlight black background",
        "challenge": "sunrise athlete training silhouette determination",
    }
    fmt = content.get("format", "")
    pack = dict(STYLE_PACKS.get(fmt, {}))
    if fmt == "question":
        # The question has to stay on screen through the whole silence plus a
        # beat of the answer, or it vanishes before the viewer has read it.
        pack["REEL_HOOK_HOLD"] = f"{QUESTION_LEAD_SILENCE + 1.4:.2f}"

    # ---- Recurring guide character + real-time scene-matched b-roll ---------
    # A stoic marble statue OPENS and CLOSES every short — the channel's
    # recurring "guide" (same subject daily so it's recognizable, varied framing
    # so it never reads as a literal repeat). Between the bookends, one
    # scene-matched clip per beat of the voiceover, so the visuals track the
    # words in real time. 6 clips over ~18-20s ≈ a cut every ~3s.
    # "dramatic chiaroscuro" was doing real damage once backgrounds became
    # GENERATED: paired with a stoic marble bust it lands squarely on the
    # red/cyan gel-lit look that saturates this aesthetic online, and the model
    # produced exactly that. Each query now names a warm, natural light source
    # instead of a lighting style, which fixes the colour at the source.
    STATUE_GUIDE = [
        "marble bust ancient philosopher lit by warm candlelight, dark room",
        "stone statue stoic philosopher warm lantern glow, deep shade",
        "ancient greek marble head sculpture by firelight, quiet dark room",
        "weathered marble bust wise man, low warm window light at dusk",
    ]
    guide = STATUE_GUIDE[(day if isinstance(day, int) else 0) % len(STATUE_GUIDE)]
    broll = [q.strip() for q in (content.get("broll_queries") or []) if q and q.strip()]
    # An edit carries 8 visuals and cuts on every one; other formats write 4
    # narration beats. Slicing edits to 4 left the first preview with 4
    # shots held ~3s each instead of a cut every ~1.5s.
    scene = (broll if fmt == "edit" else broll[:4]) or ([FORMAT_BG_FLAVOR[fmt]] if FORMAT_BG_FLAVOR.get(fmt) else [])
    # Formats that opt out of the statue bookends run on their own scenes only.
    no_guide = bool(pack.pop("_no_guide", False))
    # The voiceover already exists, so the shot list can be sized to its real
    # length rather than to a guess about how long a story runs.
    spoken_seconds = float(word_timings[-1][2]) if word_timings else 0.0
    flavors = background_flavors(scene, guide, no_guide, spoken_seconds)
    pack["REEL_BG_CLIPS"] = str(len(flavors))
    for i, q in enumerate(flavors):
        pack[f"REEL_BG_FLAVOR{i if i else ''}"] = q
    # Tell backgrounds.py which slots ARE the guide, so a committed guide
    # library (assets/guide/) can serve them instead of stock search — same
    # character every day instead of a different bust. Harmless when empty.
    pack["REEL_GUIDE_SLOTS"] = "" if no_guide else f"0,{len(flavors) - 1}"
    if lab is not None and lab["style"] == "fast_cut":
        content["_lab_beats"] = style_lab.beat_plan(tts_mod._audio_duration(audio_path))
    if third is not None and third["kind"] == third_slot.RULES:
        content["_cuts"] = third_slot.rule_cuts(
            word_timings, third, tts_mod._audio_duration(audio_path) + float(content.get("_subscribe_tail") or SUBSCRIBE_TAIL))
        print("  [five-rules] " + (f"{len(content['_cuts'])} cuts, on every number and quote" if content["_cuts"]
                                   else "the words are not where the script puts them: even cuts"))
    _paint_edit(pack, content, fmt, broll, len(flavors), seconds=spoken_seconds + 1.5, lab=lab)
    _type_edit(pack, content, fmt)
    if lab is not None:
        pack.update(style_lab.env(lab["style"]))
        if content.get("_lab_beats"):
            pack["REEL_BG_SECONDS"] = ",".join(f"{x:.3f}" for x in content["_lab_beats"]["seconds"][:int(pack["REEL_BG_CLIPS"])])
            pack["REEL_TAIL"] = f"{content['_lab_beats']['tail']:.3f}"
            if int(pack["REEL_BG_CLIPS"]) != len(content["_lab_beats"]["seconds"]):
                pack.pop("REEL_BG_SECONDS")       # a count that does not match is ignored by the renderer anyway
        print(f"  [style-lab] {lab['style']}: tail {pack.get('REEL_TAIL')} s, {pack.get('REEL_BG_CLIPS')} shots")

    # ---- STORYBOARD: generated shots for stories with an approved board ------
    # Owner, 2026-09-24, on the first rendered storyboard: "the story board
    # looks promising. Work now". An approved board replaces stock search for
    # this post: every shot is generated to the script (hfgen: Wan 3.0 for
    # places, Soul -> Kling 2.5 for people), timed so the quote shot lands when
    # the quote card appears. A failed shot keeps its slot and falls back to a
    # stock search for the story's own b-roll, so a shot can never cost the post.
    backgrounds.PRESET.clear()
    board = storyboard.load(content.get("_story_id", "")) if content.get("_story_id") else None
    use_video = bool(board) and storyboard.enabled()
    use_stills = bool(board) and not use_video and storyboard.images_enabled()
    if use_video or use_stills:
        total = render_mod._audio_duration(audio_path) + 1.0
        secs = storyboard.plan_seconds(board, quote_appear, total)
        print(f"  [storyboard] {content['_story_id']}: generating "
              f"{len(board['shots'])} {'video shots' if use_video else 'stills (free)'}...",
              flush=True)
        clips = (storyboard.generate(board, ROOT / "data" / f"{today}_sb") if use_video
                 else storyboard.generate_images(board, ROOT / "data" / f"{today}_sb"))
        fallback = scene or [guide]
        pack["REEL_BG_CLIPS"] = str(len(clips))
        pack["REEL_BG_SECONDS"] = ",".join(f"{x:.3f}" for x in secs)
        for i in range(len(clips)):
            pack[f"REEL_BG_FLAVOR{i if i else ''}"] = fallback[i % len(fallback)]
            if clips[i] is not None:
                backgrounds.PRESET[i] = clips[i]
        pack["REEL_GUIDE_SLOTS"] = ""
        if backgrounds.PRESET:
            # Generated shots are already graded; stop the stock-footage grade
            # darkening them a second time.
            pack["REEL_BG_GENERATED"] = "1"
        print(f"  [storyboard] {len(backgrounds.PRESET)}/{len(clips)} shots "
              f"generated; the rest fall back to stock", flush=True)
    elif board:
        print("  [storyboard] approved board exists but generation is off "
              "(REEL_STORYBOARDS=0 or no HIGGSFIELD_API_KEY) — stock b-roll")

    # Diegetic ambience replaces the music bed for this style (falls back to
    # the normal generative music if synthesis ever fails).
    ambience = pack.pop("_ambience", "")
    epic = pack.pop("_epic", False)
    if epic:
        dur = (render_mod._audio_duration(audio_path)
               + float(pack.get("REEL_TAIL", "1.0")) + 0.5)
        # OWNED ORIGINALS FIRST (src/edit_music.py): tracks generated in the
        # style the owner asked for, shuffled, only once he has approved them.
        got = None
        # The style lab's fast cut airs one named APPROVED track (src/edit_music.py REEL_LAB_MUSIC).
        os.environ["REEL_LAB_MUSIC"] = style_lab.STYLES[lab["style"]].get("music", "") if lab else ""
        em = edit_music.pick(post_rows, seed=str(today))
        if em:
            got = edit_music.fetch(em, ROOT / "data" / f"{today}_editmusic.mp3", dur)
            if got:
                music_path = got
                music_track = {"name": f"{edit_music.PREFIX}{em['id']}"}
                print(f"  music: {em['id']} (original, owned) from {em.get('start', 0)}s"
                      f"{'' if em.get('approved') else '  [PREVIEW ONLY: not approved]'}")
        if not got:
            # Fallback until a track is approved: Kevin MacLeod, CC BY 4.0,
            # starting just before its loudest section (credited below).
            track = epic_music.pick(post_rows)
            got = epic_music.fetch(track, ROOT / "data" / f"{today}_epic.mp3", dur)
            if got:
                music_path = got
                music_track = {"name": f"epic:{track}"}
                music_credit = epic_music.credit(track)
                description += "\n\n" + music_credit
                print(f"  music: {track} (epic, CC BY) from {epic_music.TRACKS[track]}s")
            else:
                print("  music: epic track unavailable — keeping the default bed")
    elif ambience:
        amb_path = music_mod.fetch_ambience(ambience)
        if amb_path:
            music_path = amb_path
            music_track = {"name": f"amb_{ambience}"}
    elif cinematic:
        # CINEMATIC bed + the "BRAAAM" orchestral-swell intro on every classic
        # post — the single biggest lever on the feature-film feel.
        # The bed is LRU-rotated across five keys. Hardcoding one name here is
        # what made 30 of the last 30 posts ship a byte-identical score and
        # left pick_music()'s whole pool as dead code.
        score_track = music_mod.pick_cinematic_score(post_rows)
        score = music_mod.fetch_music(score_track,
                                      ROOT / "data" / f"{today}_score.mp3")
        if score:
            music_path = score
            music_track = score_track
        pack.setdefault("REEL_HOOK_SOUND", "1")
        pack.setdefault("REEL_HOOK_SOUND_PRESET", "cinematic")

    # Tell the renderer when the story narration ends, so the quote card fades
    # in on silence rather than over the voice.
    if quote_appear > 0:
        pack["REEL_QUOTE_APPEAR"] = f"{quote_appear:.2f}"
    if spoken_quote:
        pack["REEL_QUOTE_SPOKEN"] = "1"

    exp_env = {**exp_env, **pack}
    print(f"  style: {fmt or 'classic'} -> {pack.get('REEL_STYLE','classic')}"
          f"{' + cinematic score+braam' if cinematic and not ambience else ''}"
          f"{' + ' + ambience if ambience else ''}"
          f"{' + scene-matched b-roll' if broll else ''}")

    all_qa: list = []
    current_env: dict = dict(exp_env)
    upload_result = None
    used_backup = False

    _deadline = time.monotonic() + POST_BUDGET_SECONDS
    for attempt in range(1, MAX_ATTEMPTS + 1):
        pf = None      # this attempt's preflight result, if it ran
        left = _deadline - time.monotonic()
        # Under one render's worth of budget, treat THIS attempt as the last
        # one. Not a break: breaking here would abandon the run with nothing
        # published, which is the exact failure being fixed. Marking it final
        # lets the normal end-of-loop handling (backup bank, QA fail-open) do
        # its job before the job cap can cancel us.
        budget_spent = left < 600
        if budget_spent:
            print(f"  [budget] {left / 60:.1f} min left of "
                  f"{POST_BUDGET_SECONDS / 60:.0f} — final attempt")
        print(f"  [attempt {attempt}/{MAX_ATTEMPTS}] rendering... "
              f"({left / 60:.0f} min budget left)")
        # A RENDER THAT CRASHES IS A FAILED ATTEMPT, NOT A FAILED DAY.
        # This call used to be bare, inside a loop described as "self-healing"
        # that in fact only healed QA failures. One ffmpeg timeout escaped it
        # and killed the whole run — no retry, no backup, nothing published.
        # Every scheduled run from 2026-09-18 01:07 died exactly here.
        render_error = None
        try:
            _render_with_env(
                current_env,
                quote=content["quote"], author=content["author"],
                audio_path=audio_path, out_path=video_path,
                theme=content["theme"], word_timings=word_timings, hook=hook,
                callout_words=content.get("callout_words", []),
                music_path=music_path, mission=mission_overlay,
            )
        except Exception as e:  # noqa: BLE001
            render_error = f"render failed: {type(e).__name__}: {str(e)[:300]}"
            print(f"  [attempt {attempt}] {render_error}", file=sys.stderr)

        last_attempt = (attempt == MAX_ATTEMPTS) or budget_spent

        if render_error:
            qa = {"pass": False, "issues": [render_error], "severity": "high"}
            all_qa.append(qa)
            if not last_attempt:
                # Retry with corrections — a different clip pick often is the
                # difference between a pathological input and a clean one.
                current_env = _apply_corrections(current_env, [render_error],
                                                 attempt)
                continue
            # Out of attempts. Fall through with nothing to upload, which
            # hands the day to the backup bank below instead of returning
            # empty-handed.
            upload_this = False
        else:
            print(f"  [attempt {attempt}] QA check...")
            qa = run_qa(video_path, content["quote"])
            all_qa.append(qa)
            print(
                f"  [attempt {attempt}] pass={qa['pass']} "
                f"severity={qa['severity']} issues={qa['issues']}"
            )
            upload_this = qa["pass"] or (last_attempt and qa["severity"] == "low")

        # Visual QA (Claude Opus content-quality scoring) — only when technical QA
        # passes, so we don't waste Opus API calls on renders that are already broken.
        vqa = None
        if _VQA_ENABLED and upload_this:
            # PREFLIGHT — look at the file before it publishes. Not a
            # reminder to look: a gate. Six weeks of output shipped without a
            # single frame being inspected, and when one finally was it showed
            # a melted AI bust at 12.8% luminance. Both were invisible to
            # every metric and obvious in ten seconds of looking.
            pf = preflight_review(video_path, FRAMES_DIR / today,
                                  dark=current_env.get("REEL_DARK_ON_PURPOSE") == "1")
            preflight_verdict = pf["verdict"]
            print(f"  [preflight] {pf['verdict'].upper()} "
                  f"luma={pf.get('mean_pct', 0):.1%} "
                  f"text={pf.get('opening_text_frac', 0):.1%}")
            for f in pf["fails"]:
                print(f"  [preflight] FAIL {f}")
            for w in pf["warns"]:
                print(f"  [preflight] warn {w}")
            # BLOCK ON EVERY ATTEMPT, including the last. The other QA gates
            # fail OPEN on the final try — better a flawed post than none —
            # and at 3 posts/day that was the right trade. It is the wrong one
            # now. On 2026-09-02 this gate correctly failed a render, retried
            # five times, then published the failing video anyway; posts.csv
            # recorded reviewed=fail against a live URL. At one post a day,
            # with quality as the entire strategy, shipping a video we KNOW is
            # defective is worse than shipping nothing. Skipping also costs no
            # story: stories.pick() reads what was LOGGED, so an unpublished
            # script simply runs tomorrow.
            if pf["verdict"] == "fail":
                upload_this = False
                print("  [preflight] blocking upload"
                      + ("" if not last_attempt else " — final attempt, skipping today"))

            print(f"  [attempt {attempt}] visual QA...")
            vqa = run_visual_qa(video_path, content)
            print(
                f"  [visual_qa] verdict={vqa.verdict} "
                + (" ".join(f"{k}={v:.1f}" for k, v in vqa.scores.items())
                   or f"({vqa.reasoning[:120]})")
            )
            # Block upload only when explicitly enabled and we still have retries left
            if vqa.verdict == "fail" and _VQA_BLOCK_ON_FAIL and not last_attempt:
                upload_this = False

        if upload_this and DRY_RUN:
            # PREVIEW: the full real pipeline, stopped before anything public.
            # Nothing is uploaded and nothing is logged, so the content is not
            # consumed and airs normally later.
            import shutil
            out = ROOT / "data" / "preview"
            out.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(video_path, out / f"{exp_name.replace(':', '_')}.mp4")
            # The voice that really spoke, so a voice test can prove it
            # (edit-preview fails a brian run when this isn't "Brian").
            spoke = tts_mod.LAST_VOICE_NAME or voice["name"]
            (out / "voice.txt").write_text(spoke + "\n", encoding="utf-8")
            # Who should have spoken (edit-preview's check): Brian, or the style lab's narrator.
            (out / "voice_expected.txt").write_text((lab_voice["name"] if lab_voice else "Brian") + "\n", encoding="utf-8")
            # What was rendered, for the HQ's "Up next" (edit-preview's
            # rehearsal of the next post publishes it with the video).
            (out / "meta.json").write_text(json.dumps({
                "video": f"{exp_name.replace(':', '_')}.mp4",
                "edit": content.get("_edit_id") or "",
                "quote": content.get("quote", ""), "hook": hook,
                "author": content.get("author", ""),
                "citation": _citation(content),
                "format": posted.get("content_format", "edit"),
                "style": lab["style"] if lab else style_lab.RULES_STYLE if (third or {}).get("kind") == third_slot.RULES else None,
                "airDay": today, "voice": spoke, "title": title,
                "music": music_track.get("name", "") if isinstance(music_track, dict) else "",
                # Each painted shot and what the inspector did with it, for
                # Longinus's review of the rehearsal (src/inspector.py).
                "shots": _shots_summary(),
                # Fama's tie to today's event, for the HQ (None on a normal Short).
                "topical": ({"topic": content["_topical"].get("trend", {}).get("topic", ""),
                             "source": content["_topical"].get("trend", {}).get("source", ""),
                             "hook": content["_topical"].get("hook", ""),
                             "lead": content["_topical"].get("lead", "")}
                            if content.get("_topical") else None),
            }, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            print(f"  [preview] DRY_RUN — saved {out.name}/{exp_name.replace(':', '_')}.mp4, "
                  f"voice {spoke}, NOT uploaded, NOT logged")
            print(f"  [preview] description:\n{description}")
            return

        if upload_this:
            upload_result = publish_short(
                video_path=video_path, title=title,
                description=description, tags=all_tags,
            )
            print(f"  published: {upload_result.get('url', 'unknown')}")

            # Custom thumbnail — hook text on cinematic background.
            # Shown in the Shorts shelf and channel page BEFORE clicking.
            vid_id = upload_result.get("video_id")
            if vid_id:
                bg_path_for_thumb = video_path.with_suffix(".bg.mp4")
                thumb_path = video_path.with_suffix(".thumb.jpg")
                print(f"  [thumbnail] bg exists={bg_path_for_thumb.exists()} path={bg_path_for_thumb.name}")
                if bg_path_for_thumb.exists():
                    try:
                        t = render_mod.generate_thumbnail(
                            hook=hook, author=content["author"],
                            bg_path=bg_path_for_thumb, out_path=thumb_path,
                        )
                        if t and t.exists():
                            size_kb = t.stat().st_size // 1024
                            print(f"  [thumbnail] generated {t.name} ({size_kb}KB) — uploading...")
                            ok = set_thumbnail(vid_id, thumb_path)
                            if not ok:
                                print("  [thumbnail] upload returned False — check force-ssl scope in YOUTUBE_REFRESH_TOKEN", file=sys.stderr)
                        else:
                            print("  [thumbnail] generate_thumbnail returned None — check font paths and ffmpeg errors above", file=sys.stderr)
                    except Exception as e:
                        print(f"  [thumbnail] skipped: {e}", file=sys.stderr)
                else:
                    print("  [thumbnail] bg.mp4 not found — skipping thumbnail upload", file=sys.stderr)

            # Post engagement question as a comment
            pinned_q = content.get("pinned_comment", "").strip()
            if pinned_q and vid_id:
                try:
                    post_comment(vid_id, pinned_q)
                except Exception as e:
                    print(
                        f"  [comment] failed — re-run auth_setup.py to add "
                        f"force-ssl scope, then update YOUTUBE_REFRESH_TOKEN: {e}",
                        file=sys.stderr,
                    )

            # Post promo CTA as a second comment when enabled
            promo_txt = promo.comment_text()
            if promo_txt and vid_id:
                try:
                    post_comment(vid_id, promo_txt)
                    print("  [promo] comment posted")
                except Exception as e:
                    print(f"  [promo] comment skipped: {e}", file=sys.stderr)

            # Echo (scripts/echo.py, instagram.yml) posts it to Instagram
            # from his own job, so Instagram can never slow or break this one.
            _hand_to_echo(video_path, upload_result, {
                "date": today, "title": title, "hook": hook_clean,
                "quote": posted.get("quote", content["quote"]), "author": posted.get("author", content["author"]),
                "citation": _citation(content), "hashtags": content["hashtags"],
                "igCaption": publish_instagram.caption(
                    hook_clean, content["quote"], content["author"], _citation(content),
                    content["hashtags"], music_credit, body=content.get("_description", ""),
                    question=content.get("_question", "")),
            })

            if qa["issues"]:
                _append_qa_log(today, attempt, qa["issues"], qa["severity"], uploaded=True)

            log_post(
                date=today, theme=content["theme"], quote=posted.get("quote", content["quote"]),
                author=posted.get("author", content["author"]), caption=description,
                publish_result=upload_result,
                # the voice that actually spoke — ElevenLabs Brian and the edge
                # pool alternate by budget, and analytics must not mix them up
                voice_name=tts_mod.LAST_VOICE_NAME or voice["name"],
                music_track=music_track["name"],
                hook=content.get("hook", ""),
                experiment=exp_name,
                content_format=posted.get("content_format", content.get("format", "")),
                bg_source=backgrounds.LAST_BG_SOURCE or "",
                reviewed=preflight_verdict,
            )
            _log_inspection(today, content, upload_result)
            _log_topical(today, content, upload_result)
            try:
                import animator
                # airday is imported at module level (a second import here made it a
                # local of main() and crashed line 663 with UnboundLocalError, 2026-11-22).
                animator.record(content.get("_edit_id", ""),
                                (upload_result or {}).get("video_id", ""), airday.today())
            except Exception as e:  # noqa: BLE001
                print(f"  [animator] log skipped: {e}", flush=True)
            print("  logged. done.")
            break

        if last_attempt and preflight_verdict == "fail":
            # Do not reach for the backup bank either: the backups are older
            # renders of the same pipeline and would carry the same defect.
            print("  [preflight] every attempt failed the visual gate — "
                  "publishing NOTHING today. The story is not consumed and "
                  "runs tomorrow.")
            _append_qa_log(today, attempt,
                           [f"preflight: {f}" for f in pf["fails"]],
                           "high", uploaded=False)
            # A blocked story is not consumed, so it comes straight back as the
            # next pick. Twice now (the "wall of text" on 09-22, "too dark" on
            # 09-26..28) one story jammed the channel for days. Record the
            # block; stories.pick() skips a story blocked on STORY_MAX_BLOCKS
            # separate runs, so the channel moves on to the next one.
            if content.get("_story_id"):
                stories.record_block(content["_story_id"], today,
                                     "; ".join(pf["fails"])[:200])
            # Edits too: on 2026-10-19 one too-dark edit was re-picked and
            # blocked by all five runs of the day. Two blocked runs set it aside.
            if content.get("_edit_id"):
                edits.record_block(content["_edit_id"], today,
                                   "; ".join(pf["fails"])[:200])
            return

        if last_attempt:
            # All 3 failed with high severity — use backup
            print("  [all high-severity] uploading from backup bank...")
            for i, qa_r in enumerate(all_qa, 1):
                _append_qa_log(today, i, qa_r["issues"], qa_r["severity"], uploaded=False)

            backup = _load_backup()
            if backup:
                bk_video, bk_meta, bk_meta_file = backup
                # Today's CTA, not the one the backup was rendered with.
                bk_meta["description"] = promo.refresh(bk_meta["description"])
                upload_result = publish_short(
                    video_path=bk_video, title=bk_meta["title"],
                    description=bk_meta["description"], tags=bk_meta["tags"],
                )
                used_backup = True
                print(f"  [backup] published: {upload_result.get('url', 'unknown')}")
                # Log it like a normal post so rotation history, quote dedup,
                # and the day counter stay accurate. Older metadata files may
                # lack these fields — fall back to placeholders.
                log_post(
                    date=today,
                    theme=bk_meta.get("theme", "backup"),
                    quote=bk_meta.get("quote", bk_meta["title"]),
                    author=bk_meta.get("author", ""),
                    caption=bk_meta["description"],
                    publish_result=upload_result,
                    voice_name=bk_meta.get("voice_name", ""),
                    music_track=bk_meta.get("music_track", ""),
                    hook=bk_meta.get("hook", ""),
                )
                _hand_to_echo(bk_video, upload_result, {
                    "date": today, "title": bk_meta["title"], "hook": bk_meta.get("hook", ""),
                    "quote": bk_meta.get("quote", ""), "author": bk_meta.get("author", ""),
                    "hashtags": bk_meta.get("tags") or [],
                    "igCaption": publish_instagram.caption(
                        bk_meta.get("hook", ""), bk_meta.get("quote", ""),
                        bk_meta.get("author", ""), "", bk_meta.get("tags") or []),
                })
                _remove_backup(bk_meta_file)
            else:
                print("  [backup] bank empty — no upload today", file=sys.stderr)

            issue_body = (
                f"Daily render failed on {today}. "
                f"All {MAX_ATTEMPTS} attempts had high-severity QA issues.\n\n"
            )
            for i, qa_r in enumerate(all_qa, 1):
                issue_body += f"### Attempt {i}\n- severity: {qa_r['severity']}\n- issues:\n"
                issue_body += "".join(f"  - {iss}\n" for iss in qa_r["issues"])
                issue_body += "\n"

            _open_github_issue("Daily render failed - investigate", issue_body)
        else:
            # Preflight failures must reach the corrections too — otherwise a
            # too-dark render is retried unchanged five times.
            pf_issues = [f"preflight: {f}" for f in (pf or {}).get("fails", [])]
            current_env = _apply_corrections(current_env, qa["issues"] + pf_issues, attempt)
            # Supplement with corrections derived from visual QA when it blocked upload
            if vqa and vqa.verdict == "fail" and _VQA_BLOCK_ON_FAIL:
                if "text_legibility" in vqa.hard_fails or "text_legibility" in vqa.flags:
                    extra = float(current_env.get("REEL_EXTRA_DARKEN", "0"))
                    current_env["REEL_EXTRA_DARKEN"] = f"{min(extra + 0.08, 0.30):.2f}"
                current_env.setdefault("REEL_BG_OFFSET", str(attempt))
            print(f"  [attempt {attempt}] retrying with corrections: {current_env}")

    # Top up backup bank after a successful normal upload
    if not used_backup and upload_result:
        count = _count_backups()
        if count < BACKUP_MIN:
            print(f"  [backup bank] {count}/{BACKUP_MIN} — adding one...")
            _add_to_backup_bank(today, music_track)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        import traceback
        print(f"RUN FAILED: {exc}", file=sys.stderr)
        traceback.print_exc()
        sys.exit(1)
