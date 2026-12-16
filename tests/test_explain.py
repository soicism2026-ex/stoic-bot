"""The explained Short (owner 2026-11-29, decisions.md, doctrine §12): the hook,
the quote read, Brian explaining it in plain English, then one line for the
journal with its end card. Behind REEL_EXPLAIN / REEL_EXPLAIN_FROM, OFF by
default. Also the voice reuse (a rehearsal's narration is what airs) and the
lab look."""
import copy
import datetime as dt
import importlib
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import daily_post  # noqa: E402
import design_lab as lab  # noqa: E402
import edit_type as T  # noqa: E402
import edits  # noqa: E402
import journal_cta  # noqa: E402
import shelf  # noqa: E402
import tts  # noqa: E402

needs_ffmpeg = pytest.mark.skipif(
    subprocess.run(["which", "ffmpeg"], capture_output=True).returncode != 0, reason="ffmpeg not installed")

EXPLAIN = ("Your mind keeps replaying the thing you cannot change. Notice that, take the shame off it, "
           "and ask what is actually yours to do about it before you go to bed tonight.")
PITCH = "If this one landed, the Stoic Reset gives you thirty days of practice."
QUOTE = "You have power over your mind, not outside events."
Q = {"id": "x_quote", "author": "Marcus Aurelius", "explain": EXPLAIN, "pitch": PITCH, "explain_red": ["shame"]}


# ---- the switch --------------------------------------------------------------
def test_off_by_default(monkeypatch):
    for k in ("REEL_EXPLAIN", "REEL_EXPLAIN_FROM"):
        monkeypatch.delenv(k, raising=False)
    assert T.explain_wanted(dt.date(2030, 1, 1)) is False
    assert daily_post.explain_wanted is T.explain_wanted          # one decision, reused


def test_the_air_day_decides(monkeypatch):
    monkeypatch.delenv("REEL_EXPLAIN", raising=False)
    monkeypatch.setenv("REEL_EXPLAIN_FROM", "2026-12-01")
    assert T.explain_wanted(dt.date(2026, 11, 30)) is False
    assert T.explain_wanted(dt.date(2026, 12, 1)) is True
    assert T.explain_wanted(dt.date(2027, 1, 1)) is True


def test_a_rehearsals_air_day_keys_it(monkeypatch):
    monkeypatch.delenv("REEL_EXPLAIN", raising=False)
    monkeypatch.setenv("REEL_EXPLAIN_FROM", "2026-12-01")
    monkeypatch.setenv("DRY_RUN", "1")
    monkeypatch.setenv("REEL_TODAY", "2026-12-02")
    assert T.explain_wanted() is True
    monkeypatch.setenv("REEL_TODAY", "2026-11-29")
    assert T.explain_wanted() is False


def test_explicit_flag_beats_the_date(monkeypatch):
    monkeypatch.setenv("REEL_EXPLAIN_FROM", "2026-12-01")
    monkeypatch.setenv("REEL_EXPLAIN", "0")
    assert T.explain_wanted(dt.date(2027, 1, 1)) is False
    monkeypatch.setenv("REEL_EXPLAIN", "1")
    assert T.explain_wanted(dt.date(2026, 1, 1)) is True


def test_a_bad_date_keeps_it_off(monkeypatch):
    monkeypatch.delenv("REEL_EXPLAIN", raising=False)
    monkeypatch.setenv("REEL_EXPLAIN_FROM", "soon")
    assert T.explain_wanted(dt.date(2030, 1, 1)) is False


def test_live_in_both_shorts_workflows_on_the_same_air_day():
    """Owner 2026-12-01: "Switch on, with the follow line". The posts and their
    rehearsals switch on the same air day, the explained Short and its follow line
    together; no other workflow sets them."""
    import yaml

    def find(node, key):
        if isinstance(node, dict):
            for k, v in node.items():
                if k == key:
                    yield v
                else:
                    yield from find(v, key)
        elif isinstance(node, list):
            for v in node:
                yield from find(v, key)

    days = {}
    for wf in (ROOT / ".github" / "workflows").glob("*.yml"):
        doc = yaml.safe_load(wf.read_text(encoding="utf-8"))
        got = set(find(doc, "REEL_EXPLAIN_FROM")) | set(find(doc, "REEL_END_FOLLOW_FROM"))
        if wf.name in ("daily-short.yml", "edit-preview.yml"):
            assert len(got) == 1, (wf.name, got)
            days[wf.name] = got
        else:
            assert not got, wf.name
    assert days["daily-short.yml"] == days["edit-preview.yml"]
    (day,) = days["daily-short.yml"]
    dt.date.fromisoformat(day)


# ---- the shelf rules ----------------------------------------------------------
def _p(**change):
    q = copy.deepcopy(Q)
    q.update(change)
    return " | ".join(shelf.explain_problems(q))


def test_a_quote_without_the_fields_is_untouched():
    assert shelf.explain_problems({"author": "Seneca"}) == []


def test_a_good_explanation_and_pitch_pass():
    assert shelf.explain_problems(Q) == []


def test_explain_length_and_voice():
    assert "words; 25-35" in _p(explain="Too short to explain anything at all.")
    assert "words; 25-35" in _p(explain=" ".join(["word"] * 36))
    assert "quotation marks" in _p(explain=EXPLAIN.replace("Notice", '"Notice"'))
    assert "quotation marks" in _p(explain=EXPLAIN.replace("Notice", "“Notice”"))
    for old in ("thee", "Thou", "thy", "thine", "doth", "hath"):
        assert "plain modern English" in _p(explain=EXPLAIN.replace("mind", old))
    assert "'Your mind" not in _p(explain=EXPLAIN.replace("keeps", "doesn't stop"))   # contractions are fine
    for opener in ("This quote is about the mind and what you can change, so notice that and take the shame off it "
                   "and ask what is yours to do tonight please.",
                   "He means your mind keeps replaying what you cannot change, so notice it and take the shame "
                   "off it and ask what is yours to do tonight.",
                   "In other words your mind keeps replaying what you cannot change, so notice it and take the "
                   "shame off it and ask what is yours to do."):
        assert "do not open with" in _p(explain=opener), opener
    assert "author's name" in _p(explain="Marcus keeps telling you that your mind replays what you cannot change, "
                                         "so notice it, take the shame off it, and ask what is yours to do tonight.")
    assert "author's name" in _p(explain="Marcus Aurelius says your mind keeps replaying what you cannot change, "
                                         "so notice it, take the shame off it, and ask what is yours to do tonight.")


def test_the_explained_card_has_its_own_copy_and_the_journal_test_card_is_unchanged(monkeypatch):
    assert journal_cta.EXPLAINED_CARD_LINES == ("THE STOIC RESET", "30 days to the man you keep promising to be",
                                                "Day one starts tonight. Link on our channel page")
    assert journal_cta.CARD_LINES == ("THE STOIC RESET", "30 days. One page a day.", "Link on our channel page")
    assert journal_cta.card_text() == "|".join(journal_cta.CARD_LINES)
    monkeypatch.setenv("REEL_EDIT_LOOK", "painted")
    for explained, want in ((True, journal_cta.EXPLAINED_CARD_LINES), (False, journal_cta.CARD_LINES)):
        c = _content()
        c["_journalCta"] = True
        c["_explained"] = explained
        c.update(_explain="e", _pitch_spoken="p", _explain_red=[])
        pack = {}
        daily_post._type_edit(pack, c, "edit")
        assert pack["REEL_END_CARD"] == "|".join(want)
    # the longer lines fit 1080 px inside the safe margins, with the follow line under the card
    f = T.font(T.AUTHOR_FONT)
    sub_fs = T.END_CARD_SUB_FS
    while sub_fs > 36 and max(f.width(l, sub_fs) for l in journal_cta.EXPLAINED_CARD_LINES[1:]) > T.END_CARD_MAX_W:
        sub_fs -= 2
    assert sub_fs >= 36 and max(f.width(l, sub_fs) for l in journal_cta.EXPLAINED_CARD_LINES[1:]) <= T.END_CARD_MAX_W
    ev = "\n".join(T.end_card_events(list(journal_cta.EXPLAINED_CARD_LINES), journal_cta.CARD_ACCENT, 20.0, 24.0, follow=True))
    assert "30 days to the man you" in ev and "keep promising to be" in ev and "Day one starts tonight." in ev   # wrapped to the crop
    assert "tomorrow" in ev.lower()


def test_the_explained_card_has_its_own_copy_and_the_journal_test_card_is_unchanged(monkeypatch):
    assert journal_cta.EXPLAINED_CARD_LINES == ("THE STOIC RESET", "30 days to the man you keep promising to be",
                                                "Day one starts tonight. Link on our channel page")
    assert journal_cta.CARD_LINES == ("THE STOIC RESET", "30 days. One page a day.", "Link on our channel page")
    assert journal_cta.card_text() == "|".join(journal_cta.CARD_LINES)
    monkeypatch.setenv("REEL_EDIT_LOOK", "painted")
    for explained, want in ((True, journal_cta.EXPLAINED_CARD_LINES), (False, journal_cta.CARD_LINES)):
        c = _content()
        c["_journalCta"] = True
        c["_explained"] = explained
        c.update(_explain="e", _pitch_spoken="p", _explain_red=[])
        pack = {}
        daily_post._type_edit(pack, c, "edit")
        assert pack["REEL_END_CARD"] == "|".join(want)
    # the longer lines fit 1080 px inside the safe margins, with the follow line under the card
    f = T.font(T.AUTHOR_FONT)
    sub_fs = T.END_CARD_SUB_FS
    while sub_fs > 36 and max(f.width(l, sub_fs) for l in journal_cta.EXPLAINED_CARD_LINES[1:]) > T.END_CARD_MAX_W:
        sub_fs -= 2
    assert sub_fs >= 36 and max(f.width(l, sub_fs) for l in journal_cta.EXPLAINED_CARD_LINES[1:]) <= T.END_CARD_MAX_W
    ev = "\n".join(T.end_card_events(list(journal_cta.EXPLAINED_CARD_LINES), journal_cta.CARD_ACCENT, 20.0, 24.0, follow=True))
    assert "30 days to the man you" in ev and "keep promising to be" in ev and "Day one starts tonight." in ev
    assert "tomorrow" in ev.lower()


def test_pitch_rules():
    assert "words; 10-24" in _p(pitch="The Stoic Reset is here.")
    assert "words; 10-24" in _p(pitch="The Stoic Reset " + " ".join(["more"] * 22))      # 25 words
    assert "words" not in " ".join(_p(pitch="The Stoic Reset " + " ".join(["more"] * 21)))   # 24 words
    assert "Stoic Reset" in _p(pitch="If this one landed, the journal has thirty days of practice for you.")
    for bad in ("forever", "guarantee", "guaranteed", "transform", "last chance", "limited",
                "only today", "hurry", "overnight", "instantly", "100%", "spots left"):
        assert bad in _p(pitch=f"If this landed, the Stoic Reset will {bad} things for you today."), bad
    assert "will change" in _p(pitch="Thirty days of the Stoic Reset will change your life, so start tonight with page one.")
    for ok in ("Thirty days of practice with the Stoic Reset can change your life, so start tonight with page one.",
               "Do this for thirty days and it stops being advice. It becomes who you are. The Stoic Reset. Day one is tonight.",
               "The Stoic Reset is thirty days of showing up. Day one starts tonight, and you decide who you become."):
        assert _p(pitch=ok) == [] or all("pitch" not in x for x in _p(pitch=ok)), ok
    assert "Day <number>" in _p(pitch="The Stoic Reset is thirty days of showing up, and Day 9 is where it gets real for you.")
    assert "Day <number>" in _p(pitch="If this landed, the Stoic Reset starts with Day 1 of thirty days.")
    assert "Day <number>" in _p(pitch="If this landed, the Stoic Reset starts at day 12 of thirty days.")


def test_explain_red_rules():
    assert _p(explain_red=[]) == ""
    assert _p(explain_red=["shame", "tonight"]) == ""
    assert "at most 2" in _p(explain_red=["shame", "tonight", "mind"])
    assert "not a single word of explain" in _p(explain_red=["courage"])
    assert "not a single word of explain" in _p(explain_red=["take the"])
    assert "needs explain" in " | ".join(shelf.explain_problems({"author": "Seneca", "explain_red": ["x"]}))


def test_the_shelf_door_applies_the_rules_only_when_present():
    bank = edits.load()
    base = next(q for q in bank if q.get("description"))
    good = {k: copy.deepcopy(base[k]) for k in shelf.KEYS}
    others = [q for q in bank if q["id"] != good["id"]]
    assert not any("explain" in p or "pitch" in p for p in shelf.problems(good, others, []))
    bad = dict(good, explain="short", pitch="no mention")
    why = " | ".join(shelf.problems(bad, others, []))
    assert "explain is 1 words" in why and "pitch is 2 words" in why
    # the explain keys may sit anywhere after the standard ones; before them they may not
    assert shelf.keys_in_order(dict(good, explain=EXPLAIN, pitch=PITCH))
    assert not shelf.keys_in_order({"explain": EXPLAIN, **good})


def test_every_shelved_explanation_passes():
    for q in edits.load():
        assert shelf.explain_problems(q) == [], q["id"]


# ---- the narration ------------------------------------------------------------
def _fake_engine(monkeypatch, calls):
    def fake(text, out, voice_id=None):
        calls.append(text)
        secs = max(1.0, len(text.split()) * 0.4)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"sine=f=200:d={secs}",
                        "-c:a", "libmp3lame", str(out)], check=True)
        w = text.split()
        step = secs / max(1, len(w))
        return out, [(x, i * step, (i + 1) * step) for i, x in enumerate(w)]
    monkeypatch.setattr(tts, "synthesize_voice", fake)


@needs_ffmpeg
def test_the_narration_is_hook_quote_explanation_pitch(monkeypatch, tmp_path):
    calls = []
    _fake_engine(monkeypatch, calls)
    monkeypatch.delenv("REEL_STILL_CACHE", raising=False)
    out = tmp_path / "v.mp3"
    hook = "Stop replaying it."
    path, timings, appear, seg = tts.synthesize_explained(
        hook, QUOTE, EXPLAIN, PITCH, out, voice_id="v", lead_silence=1.2, read_beat=0.7, explain_beat=0.4)
    assert calls == [hook, QUOTE, f"{EXPLAIN} {PITCH}"]            # the order, and the explanation + pitch as one take
    words = [w for w, _, _ in timings]
    assert " ".join(words) == f"{hook} {QUOTE} {EXPLAIN} {PITCH}"   # timings for every part
    assert all(a2 >= a1 for (_, a1, _), (_, a2, _) in zip(timings, timings[1:]))
    n_h, n_q, n_e = len(hook.split()), len(QUOTE.split()), len(EXPLAIN.split())
    assert timings[0][1] == pytest.approx(1.2, abs=0.01)            # the lead-in before the voice
    assert appear == pytest.approx(timings[n_h - 1][2], abs=0.05)   # the quote appears when the hook ends
    assert timings[n_h][1] - timings[n_h - 1][2] == pytest.approx(0.7, abs=0.06)         # the quote's breath
    assert seg["quote_start"] == pytest.approx(timings[n_h][1])
    assert seg["quote_end"] == pytest.approx(timings[n_h + n_q - 1][2])
    assert seg["explain_start"] - seg["quote_end"] == pytest.approx(0.4, abs=0.06)       # the short beat
    assert seg["explain_start"] == pytest.approx(timings[n_h + n_q][1])
    assert seg["explain_end"] == pytest.approx(timings[n_h + n_q + n_e - 1][2])
    assert seg["pitch_start"] == pytest.approx(timings[n_h + n_q + n_e][1])
    assert seg["pitch_end"] == pytest.approx(timings[-1][2], abs=0.01)
    assert tts._audio_duration(path) >= seg["pitch_end"] - 0.1


def test_an_explained_narration_needs_all_its_parts(tmp_path):
    for args in (("", QUOTE, EXPLAIN, PITCH), ("h", QUOTE, "", PITCH)):      # an empty pitch is the shorter ending (2026-12-17)
        with pytest.raises(ValueError):
            tts.synthesize_explained(*args, tmp_path / "v.mp3")


# ---- voice reuse ------------------------------------------------------------------
@needs_ffmpeg
def test_a_second_synth_of_the_same_text_makes_no_api_call(monkeypatch, tmp_path):
    calls = []
    _fake_engine(monkeypatch, calls)
    monkeypatch.setenv("REEL_STILL_CACHE", str(tmp_path / "still_cache"))
    monkeypatch.setattr(tts, "_EL_KEY", "k")
    monkeypatch.setattr(tts, "_EL_VOICE_ID", "brian")
    monkeypatch.setattr(tts, "LAST_VOICE_NAME", "ElevenLabs")
    monkeypatch.setattr(tts, "_VOICE_PRUNED", set())
    one = tts.synthesize_explained("Hook line.", QUOTE, EXPLAIN, PITCH, tmp_path / "a.mp3", voice_id="v", lead_silence=1.2)
    assert len(calls) == 3
    (voice,) = [d for d in (tmp_path / "still_cache").iterdir() if d.name == "voice"]
    assert len(list(voice.glob("*.mp3"))) == 1 and len(list(voice.glob("*.json"))) == 1
    monkeypatch.setattr(tts, "LAST_VOICE_NAME", "")
    two = tts.synthesize_explained("Hook line.", QUOTE, EXPLAIN, PITCH, tmp_path / "b.mp3", voice_id="v", lead_silence=1.2)
    assert len(calls) == 3                                         # no new synth: reused
    assert (tmp_path / "b.mp3").exists() and tts.LAST_VOICE_NAME == "ElevenLabs"
    assert [list(t) for t in two[1]] == [list(t) for t in one[1]] and two[2] == one[2] and two[3] == one[3]
    # other text, another voice, another silence, or a bad read voiced again: a real synth
    tts.synthesize_explained("Hook line.", QUOTE, EXPLAIN + " Again.", PITCH, tmp_path / "c.mp3", voice_id="v", lead_silence=1.2)
    assert len(calls) == 6
    tts.synthesize_explained("Hook line.", QUOTE, EXPLAIN, PITCH, tmp_path / "d.mp3", voice_id="v", lead_silence=0.0)
    assert len(calls) == 9
    tts.synthesize_explained("Hook line.", QUOTE, EXPLAIN, PITCH, tmp_path / "e.mp3", voice_id="v", lead_silence=1.2,
                             use_cache=False)
    assert len(calls) == 12


@needs_ffmpeg
def test_every_short_reuses_its_voice_not_only_explained_ones(monkeypatch, tmp_path):
    calls = []
    _fake_engine(monkeypatch, calls)
    monkeypatch.setenv("REEL_STILL_CACHE", str(tmp_path / "sc"))
    monkeypatch.setattr(tts, "_EL_KEY", "k")
    monkeypatch.setattr(tts, "_EL_VOICE_ID", "brian")
    monkeypatch.setattr(tts, "LAST_VOICE_NAME", "ElevenLabs")
    monkeypatch.setattr(tts, "_VOICE_PRUNED", set())
    a = tts.synthesize_two_part("Hook line.", QUOTE, tmp_path / "a.mp3", voice_id="v", lead_silence=1.2, read_beat=0.7)
    assert len(calls) == 2
    b = tts.synthesize_two_part("Hook line.", QUOTE, tmp_path / "b.mp3", voice_id="v", lead_silence=1.2, read_beat=0.7)
    assert len(calls) == 2 and [list(t) for t in b[1]] == [list(t) for t in a[1]] and b[2] == a[2]
    tts.synthesize_two_part("Hook line.", QUOTE, tmp_path / "c.mp3", voice_id="v", lead_silence=1.2, read_beat=0.7,
                            use_cache=False)
    assert len(calls) == 4                                          # a bad read is voiced again, not replayed


@needs_ffmpeg
def test_a_free_voice_is_never_kept_for_the_live_post(monkeypatch, tmp_path):
    calls = []
    _fake_engine(monkeypatch, calls)
    monkeypatch.setenv("REEL_STILL_CACHE", str(tmp_path / "sc"))
    monkeypatch.setattr(tts, "_EL_KEY", "k")
    monkeypatch.setattr(tts, "_EL_VOICE_ID", "brian")
    monkeypatch.setattr(tts, "LAST_VOICE_NAME", "Guy (edge-tts)")
    monkeypatch.setattr(tts, "_VOICE_PRUNED", set())
    tts.synthesize_explained("Hook line.", QUOTE, EXPLAIN, PITCH, tmp_path / "a.mp3", voice_id="v")
    assert list((tmp_path / "sc" / "voice").glob("*.mp3")) == []


def test_old_takes_are_pruned_and_the_still_prune_leaves_the_folder_alone(monkeypatch, tmp_path):
    import os
    import time
    d = tmp_path / "sc"
    monkeypatch.setenv("REEL_STILL_CACHE", str(d))
    monkeypatch.setattr(tts, "_VOICE_PRUNED", set())
    voice = d / "voice"
    voice.mkdir(parents=True)
    old, new = voice / "old.mp3", voice / "new.mp3"
    old.write_bytes(b"x")
    new.write_bytes(b"x")
    ancient = time.time() - 40 * 86400
    os.utime(old, (ancient, ancient))
    assert tts._voice_cache_dir() == voice
    assert not old.exists() and new.exists()
    import imagegen
    monkeypatch.setattr(imagegen, "_PRUNED", set())
    imagegen.still_cache_dir()
    assert voice.is_dir() and new.exists()


def test_both_workflows_cache_the_folder_the_voice_lives_in():
    import yaml
    for name in ("daily-short.yml", "edit-preview.yml"):
        text = (ROOT / ".github" / "workflows" / name).read_text()
        assert re.search(r"actions/cache@v4\s+with:\s+path: data/still_cache\b", text) or "path: data/still_cache" in text, name
        assert "REEL_STILL_CACHE: data/still_cache" in text, name
        yaml.safe_load(text)


# ---- the content and the narration plan ---------------------------------------
def _content(**over):
    q = {"id": "x", "author": "Marcus Aurelius", "citation": "Meditations 8.47, trans. George Long", "quote": QUOTE,
         "hook": "Stop replaying it.", "theme": "control", "description": "d", "question": "q?",
         "visuals": ["a", "b", "c", "d", "e", "f"], "explain": EXPLAIN, "pitch": PITCH, "explain_red": ["shame"]}
    q.update(over)
    return edits.as_content(q)


def _on(monkeypatch, look="painted"):
    monkeypatch.setenv("REEL_EXPLAIN", "1")
    monkeypatch.setenv("REEL_EDIT_LOOK", look)
    monkeypatch.delenv("REEL_EDIT_TYPE", raising=False)


def test_the_content_carries_the_fields():
    c = _content()
    assert c["_explain"] == EXPLAIN and c["_pitch"] == PITCH and c["_explain_red"] == ["shame"]
    c = edits.as_content({k: v for k, v in _content().items() if False} or {
        "id": "y", "author": "Seneca", "citation": "c", "quote": "q", "hook": "h", "theme": "time",
        "visuals": ["a"]})
    assert c["_explain"] == "" and c["_pitch"] == "" and c["_explain_red"] == []


def test_the_plan_needs_the_switch_the_type_and_a_good_explanation(monkeypatch):
    c = _content()
    monkeypatch.delenv("REEL_EXPLAIN", raising=False)
    monkeypatch.delenv("REEL_EXPLAIN_FROM", raising=False)
    monkeypatch.setenv("REEL_EDIT_LOOK", "painted")
    assert daily_post.explained_plan(c, True, "") == ("", "")                     # off by default
    _on(monkeypatch)
    assert daily_post.explained_plan(c, True, "") == (EXPLAIN, PITCH)
    assert daily_post.explained_plan(_content(explain=""), True, "") == ("", "")  # no explain: today's format
    assert daily_post.explained_plan(_content(explain="too short"), True, "") == ("", "")
    assert daily_post.explained_plan(c, False, "") == ("", "")                    # the quote is not spoken
    assert daily_post.explained_plan(c, True, "a lesson") == ("", "")             # not an edit's shape
    _on(monkeypatch, look="")
    assert daily_post.explained_plan(c, True, "") == ("", "")                     # the v2 type is needed
    monkeypatch.setenv("REEL_EDIT_TYPE", "v2")
    assert daily_post.explained_plan(c, True, "") == (EXPLAIN, PITCH)
    c2 = dict(c, format="story")
    assert daily_post.explained_plan(c2, True, "") == ("", "")


def test_a_missing_or_bad_pitch_is_the_standard_line(monkeypatch):
    _on(monkeypatch)
    assert daily_post.explained_plan(_content(pitch=""), True, "")[1] == journal_cta.CLOSING_LINE
    assert daily_post.explained_plan(_content(pitch="This will change your life, the Stoic Reset, forever and ever."),
                                     True, "")[1] == journal_cta.CLOSING_LINE
    assert shelf.explain_problems({"pitch": journal_cta.CLOSING_LINE}) == []     # the fallback itself passes the rules


# ---- the journal on every Short ---------------------------------------------------
def test_the_journal_rides_every_explained_short_and_only_the_third_otherwise(monkeypatch):
    # off: the ledger test's third-Short gating, untouched
    tests = ROOT / "data" / "marketing_tests.json"
    monkeypatch.setattr(journal_cta, "MARKETING_TESTS", tests)
    monkeypatch.setattr(journal_cta, "_test", lambda: {"status": "running", "started": "2026-11-25", "end": "2026-12-09"})
    day = dt.date(2026, 11, 30)
    assert [journal_cta.active(n, day) for n in (0, 1, 2)] == [False, False, True]
    # on: every Short, whichever slot, carries the card, the tracked link and the pitch as the pinned comment
    for _slot in (0, 1, 2):
        c = _content()
        daily_post.apply_explained_journal(c, PITCH)
        assert c["_journalCta"] and c["_explained"] and c["pinned_comment"].startswith(PITCH)
        assert "C$5.99" in c["pinned_comment"] and "channel page" in c["pinned_comment"]
        assert journal_cta.with_tracking("see https://soicism.gumroad.com/l/cslosv").endswith("?ref=short-cta")
        _on(monkeypatch)
        pack = {}
        daily_post._type_edit(pack, c, "edit")
        assert pack["REEL_END_CARD"] == journal_cta.card_text(explained=True)
        assert pack["REEL_EXPLAIN_TEXT"] == EXPLAIN and pack["REEL_PITCH_TEXT"] == PITCH
        assert pack["REEL_EXPLAIN_RED"] == "shame"
    # a Short that is not explained sets none of it
    pack = {}
    daily_post._type_edit(pack, _content(), "edit")
    assert "REEL_EXPLAIN_TEXT" not in pack and "REEL_END_CARD" not in pack


def test_the_source_wires_the_description_and_the_fallback():
    src = (ROOT / "scripts" / "daily_post.py").read_text()
    assert "if content.get(\"_journalCta\"):\n            description = journal_cta.with_tracking(description)" in src
    assert "_voice_it(fresh=True)" in src                                          # a bad read is not replayed
    assert "today's format" in src


# ---- the captions ------------------------------------------------------------------
WORDS = EXPLAIN.split()


def _times(start=10.0, per=0.3):
    return [(start + i * per, start + i * per + per * 0.9) for i in range(len(WORDS))]


def test_chunks_are_two_to_four_words_and_fit_the_safe_width():
    chunks = T.explain_chunks(WORDS)
    assert [i for c in chunks for i in c] == list(range(len(WORDS)))             # every word, once, in order
    assert all(2 <= len(c) <= 4 for c in chunks), [len(c) for c in chunks]
    fs = T.explain_size(WORDS)
    roman = T.font(T.QUOTE_FONT)
    assert all(roman.width(" ".join(WORDS[i] for i in c), fs) <= T.TEXT_W for c in chunks)
    assert all(len(c) >= 2 for c in T.explain_chunks(["a", "b", "c", "d", "e"]))


def test_the_captions_follow_the_spoken_words_and_light_the_red_ones():
    times = _times()
    ev = T.explain_events(WORDS, times, ["shame"], hard_end=40.0)
    assert ev
    shown = [e for e in ev if "TypeQuote" in e]
    # white, and the spoken word fills (a \k per word), exactly as the quote's
    assert all("\\1c&HFFFFFF&" in e for e in shown) and all("\\k" in e for e in shown)
    text = " ".join(re.sub(r"\{[^}]*\}", "", e.split(",,")[-1]) for e in shown)
    assert text.split() == WORDS                                                  # the whole explanation, in order
    red = T._c(T.emphasis_colour())
    red_events = [e for e in shown if red in e]
    assert len(red_events) == 1 and re.search(r"\\1c%s\\2c%s\}shame" % (re.escape(red), re.escape(red)), red_events[0])
    # no other word is red
    assert all(red not in e for e in shown if e is not red_events[0])
    # each chunk shows as its first word starts (a hair before) and never overlaps the next
    spans = []
    for e in shown:
        m = re.match(r"Dialogue: 2,(\d+):(\d+):([\d.]+),(\d+):(\d+):([\d.]+)", e)
        a = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])
        b = int(m[4]) * 3600 + int(m[5]) * 60 + float(m[6])
        spans.append((a, b))
    assert spans[0][0] == pytest.approx(times[0][0] - T.EXPLAIN_LEAD_S, abs=0.011)
    assert all(b2 >= a1 for (a1, b1), (a2, b2) in zip(spans, spans[1:])) and all(b1 <= a2 + 0.001 for (a1, b1), (a2, b2) in zip(spans, spans[1:]))
    assert spans[-1][1] <= times[-1][1] + T.EXPLAIN_TAIL_S + 0.011
    # centred on the quote's centre, and clear of the iPhone crop's edges
    assert all("\\an2\\pos(540," in e for e in shown)


def test_nothing_is_shown_after_the_hard_end_and_mismatched_times_draw_nothing():
    times = _times()
    ev = T.explain_events(WORDS, times, [], hard_end=times[10][0])
    ends = [float(re.match(r"Dialogue: \d,[\d:.]+,(\d+):(\d+):([\d.]+)", e)[3]) + 60 * int(re.match(r"Dialogue: \d,[\d:.]+,(\d+):(\d+):([\d.]+)", e)[2])
            for e in ev]
    assert max(ends) <= times[10][0] + 0.011
    assert T.explain_events(WORDS, times[:-1], [], 99) == []
    assert T.explain_events([], [], [], 99) == []


# ---- the render: the quote steps aside, the card takes the pitch -----------------------
def _render(monkeypatch, **env):
    for k in ("REEL_END_FOLLOW", "REEL_END_FOLLOW_FROM", "REEL_END_CARD", "REEL_TODAY", "DRY_RUN", "REEL_EXPLAIN_TEXT",
              "REEL_EXPLAIN_RED", "REEL_PITCH_TEXT", "REEL_EXPLAIN"):
        monkeypatch.delenv(k, raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    import render
    return importlib.reload(render)


def _narration():
    """Word timings for hook + quote + explanation + pitch, 0.35 s a word."""
    hook = "Stop replaying it.".split()
    q = QUOTE.split()
    t, out = 1.2, []
    for part, gap in ((hook, 0.7), (q, 0.4), (WORDS, 0.0), (PITCH.split(), 0.0)):
        for w in part:
            out.append((w, t, t + 0.3))
            t += 0.35
        t += gap
    return out


def _t(stamp):
    h, m, s = stamp.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def _span(e):
    m = re.match(r"Dialogue: \d+,([\d:.]+),([\d:.]+),", e)
    return _t(m[1]), _t(m[2])


def _env(**over):
    base = {"REEL_END_CARD": journal_cta.card_text(), "REEL_END_CARD_ACCENT": journal_cta.CARD_ACCENT,
            "REEL_END_CARD_SECONDS": "2.5", "REEL_EXPLAIN_TEXT": EXPLAIN, "REEL_EXPLAIN_RED": "shame",
            "REEL_PITCH_TEXT": PITCH}
    base.update(over)
    return base


def _events(r, timings, end):
    q_times = r._phrase_times(QUOTE, timings, 3.0)
    q_end = q_times[-1][1]
    plan = r._explain_plan(timings, q_end)
    hide = max(q_end + 0.3, plan["times"][0][0] - 0.1) if plan else end
    return plan, q_times, hide, r._type_v2_events("Stop replaying it.", [1.2, 1.5, 1.9], 2.2, QUOTE, "Marcus Aurelius",
                                                  q_times, hide, None, end, None, plan)


def test_the_plan_finds_the_explanation_and_the_pitch_in_the_narration(monkeypatch):
    r = _render(monkeypatch, **_env())
    timings = _narration()
    n_before = len("Stop replaying it.".split()) + len(QUOTE.split())
    q_end = timings[n_before - 1][2]
    plan = r._explain_plan(timings, q_end)
    assert plan["words"] == WORDS and len(plan["times"]) == len(WORDS)
    assert plan["times"][0][0] == pytest.approx(timings[n_before][1])
    pitch_first = timings[n_before + len(WORDS)][1]
    assert plan["card_start"] == pytest.approx(pitch_first - 0.1)
    assert plan["red"] == ["shame"]
    # words that are not there, or no pitch text: today's format
    assert r._explain_plan(timings[:n_before + 5], q_end) is None
    assert _render(monkeypatch, **_env(REEL_PITCH_TEXT=""))._explain_plan(timings, q_end)["card_start"] is None
    assert _render(monkeypatch, **_env(REEL_EXPLAIN_TEXT=""))._explain_plan(timings, q_end) is None


def test_the_quote_fades_the_explanation_plays_and_the_card_holds_the_pitch(monkeypatch):
    r = _render(monkeypatch, **_env())
    timings = _narration()
    end = timings[-1][2] + 1.0
    plan, q_times, hide, ev = _events(r, timings, end)
    # the quote block ends where the explanation begins, with a fade out (not held to the last frame)
    q = [e for e in ev if e.startswith("Dialogue: 2") and "TypeQuote" in e and "\\1c&HFFFFFF&" not in e and
         "power" in re.sub(r"\{[^}]*\}", "", e)]
    assert q and all(_span(e)[1] == pytest.approx(hide, abs=0.011) for e in q)
    assert all("\\fad(220,300)" in e for e in q) and hide < plan["times"][0][0] + 0.02
    assert hide < end - 8
    # the explanation's chunks sit between the quote and the card
    chunk_events = [e for e in ev if e.startswith("Dialogue: 2") and "TypeQuote" in e and "\\1c&HFFFFFF&" in e]
    assert chunk_events
    first = min(_span(e)[0] for e in chunk_events)
    last = max(_span(e)[1] for e in chunk_events)
    assert first >= hide - 0.3 and first == pytest.approx(plan["times"][0][0] - T.EXPLAIN_LEAD_S, abs=0.02)
    # the end card starts with the pitch and runs to the end, at least 2.5 s
    card = [e for e in ev if "THE STOIC" in e or "30 days" in e or "Link on our channel" in e]
    assert card
    a, b = _span(card[0])
    assert a == pytest.approx(plan["card_start"], abs=0.011) and b == pytest.approx(end, abs=0.011)
    assert b - a >= 2.5
    assert last <= a + 0.001                                                      # captions clear the frame for the card
    # the @handle watermark runs the whole video, untouched
    marks = [e for e in ev if "@forged.in.stoicism".upper() in e.upper() or "forged.in.stoicism" in e]
    assert marks and _span(marks[0]) == (0.0, pytest.approx(end, abs=0.011))


def test_a_short_pitch_still_gets_a_card_of_at_least_two_and_a_half_seconds(monkeypatch):
    r = _render(monkeypatch, **_env(REEL_PITCH_TEXT="Stoic Reset."))
    base = _narration()
    timings = [t for t in base if t[0] != "If"][:]
    # pitch of one word starting 0.3 s before the end
    timings = base[:len(base) - len(PITCH.split())] + [("Stoic", base[-1][1] + 5.0, base[-1][1] + 5.2),
                                                       ("Reset.", base[-1][1] + 5.25, base[-1][1] + 5.5)]
    end = timings[-1][2] + 1.0
    plan, q_times, hide, ev = _events(r, timings, end)
    card = [e for e in ev if "THE STOIC" in e]
    a, b = _span(card[0])
    assert b - a >= 2.5 and b == pytest.approx(end, abs=0.011)


def test_without_the_plan_the_events_are_todays(monkeypatch):
    r = _render(monkeypatch, **_env(REEL_EXPLAIN_TEXT="", REEL_PITCH_TEXT="", REEL_EXPLAIN_RED=""))
    timings = _narration()
    end = 30.0
    q_times = r._phrase_times(QUOTE, timings, 3.0)
    plain = r._type_v2_events("Stop replaying it.", [1.2, 1.5, 1.9], 2.2, QUOTE, "Marcus Aurelius", q_times, end, None, end)
    none_plan = r._type_v2_events("Stop replaying it.", [1.2, 1.5, 1.9], 2.2, QUOTE, "Marcus Aurelius", q_times, end, None,
                                  end, None, None)
    assert plain == none_plan
    assert not any("\\1c&HFFFFFF&" in e and "\\k" in e for e in plain)           # no explanation captions


# ---- the shots ---------------------------------------------------------------------
def test_a_long_explained_short_cycles_its_shots_and_paints_nothing_new(monkeypatch):
    monkeypatch.setenv("REEL_EDIT_LOOK", "painted")
    monkeypatch.setenv("REEL_EXPLAIN", "1")
    scenes = [f"scene {i} of an old man in a plain room" for i in range(6)]
    c = _content()
    c["_scenes"] = scenes
    c["_explained"] = True
    pack = {"REEL_BG_CLIPS": "6"}
    daily_post._paint_edit(pack, c, "edit", c["broll_queries"], 6, seconds=34.0)
    n = int(pack["REEL_BG_CLIPS"])
    assert n == 7 and 34.0 / n <= 5.0                                             # no shot holds past ~5 s
    assert [pack[f"REEL_PAINT_SCENE{i if i else ''}"] for i in range(6)] == scenes
    assert pack["REEL_PAINT_SCENE6"] == scenes[1]                                  # a revisit, never the hook shot
    assert pack["REEL_PAINT_REUSE6"] == "1" and "REEL_PAINT_REUSE" not in pack and "REEL_PAINT_REUSE5" not in pack
    # not explained: the cut is untouched
    c2 = dict(c)
    c2.pop("_explained")
    pack2 = {"REEL_BG_CLIPS": "6"}
    daily_post._paint_edit(pack2, c2, "edit", c["broll_queries"], 6, seconds=34.0)
    assert pack2["REEL_BG_CLIPS"] == "6" and not any(k.startswith("REEL_PAINT_REUSE") for k in pack2)


def test_a_revisited_slot_is_the_same_painting(monkeypatch):
    import painter
    monkeypatch.setenv("REEL_PAINT_SCENE1", "an old man at a window at dusk")
    monkeypatch.setenv("REEL_PAINT_SCENE6", "an old man at a window at dusk")
    monkeypatch.setenv("REEL_PAINT_REUSE6", "1")
    monkeypatch.setenv("REEL_PAINT_KEY", "k")
    a, b = painter._slot_request(1, "control"), painter._slot_request(6, "control")
    assert a[1] == b[1] and a[2] == b[2]                                           # same seed, same prompt: one painting
    monkeypatch.delenv("REEL_PAINT_REUSE6")
    assert painter._slot_request(6, "control")[1] != a[1]


def test_eight_shots_at_thirty_five_seconds_need_no_more_slots(monkeypatch):
    monkeypatch.setenv("REEL_EDIT_LOOK", "painted")
    c = _content()
    c["_scenes"] = [f"scene {i} of an old man in a plain room" for i in range(8)]
    c["_explained"] = True
    pack = {"REEL_BG_CLIPS": "8"}
    daily_post._paint_edit(pack, c, "edit", c["broll_queries"], 8, seconds=35.0)
    assert pack["REEL_BG_CLIPS"] == "8"


# ---- the lab ----------------------------------------------------------------------
def test_the_lab_look_is_the_live_look_plus_the_switch():
    assert lab.LOOKS["explained"]["REEL_EXPLAIN"] == "1" and lab.LOOKS["explained"]["REEL_EMOTION"] == "1"
    assert lab.LOOKS["current"]["REEL_EXPLAIN"] == "1" and lab.LOOKS["before"]["REEL_EXPLAIN"] == "0"  # live since 2026-12-01
    assert lab.LABELS["explained"] == "Explained, with the journal"
    assert "REEL_EXPLAIN=1" in lab.env_lines("explained")
    m = lab.matrix("current,explained", "life_in_rome", ids=["life_in_rome"])
    assert [j["look"] for j in m["include"]] == ["current", "explained"]


# ---- no second caption layer under the explanation ---------------------------------
@pytest.fixture
def v2_render_restored(monkeypatch):
    """These tests reload render with REEL_TYPE=v2; put it back for later tests."""
    yield
    monkeypatch.undo()
    import render
    importlib.reload(render)


def _ass_events(ass_text):
    return [ln for ln in ass_text.split("[Events]")[1].splitlines() if ln.startswith("Dialogue:")]


def test_only_explain_events_and_the_card_caption_the_explanation_and_pitch(monkeypatch, tmp_path, v2_render_restored):
    r = _render(monkeypatch, REEL_TYPE="v2", **_env())
    timings = _narration()
    end = timings[-1][2] + 1.0
    q_times = r._phrase_times(QUOTE, timings, 3.0)
    plan = r._explain_plan(timings, q_times[-1][1])
    hide = max(q_times[-1][1] + 0.3, plan["times"][0][0] - 0.1)
    args = dict(hook="Stop replaying it.", hook_starts=[1.2, 1.5, 1.9], hook_hold=2.2, captions_from=2.2,
                quote=QUOTE, author="Marcus Aurelius", quote_times=q_times, quote_hide=hide, video_end=end)
    on = _ass_events(r._build_ass(timings, tmp_path / "on.ass", explain=plan, **args).read_text())
    t0 = plan["times"][0][0]
    late = [e for e in on if _span(e)[0] >= t0 - 0.35 and "Karaoke," in e]
    assert late == []                                           # no old uppercase layer from the explanation on
    assert any("\\k" in e for e in on if _span(e)[0] >= t0 - 0.05)   # explain_events + card still there
    assert any("THE STOIC" in e for e in on)
    # the hook's own captions before the quote are untouched
    off = _ass_events(r._build_ass(timings, tmp_path / "off.ass", **args).read_text())
    assert [e for e in on if _span(e)[0] < t0 - 0.35 and "Karaoke," in e] == \
           [e for e in off if _span(e)[0] < t0 - 0.35 and "Karaoke," in e]


def test_with_the_format_off_the_caption_events_are_unchanged(monkeypatch, tmp_path, v2_render_restored):
    r = _render(monkeypatch, REEL_TYPE="v2", **_env(REEL_EXPLAIN_TEXT="", REEL_PITCH_TEXT="", REEL_EXPLAIN_RED=""))
    timings = _narration()
    end = timings[-1][2] + 1.0
    q_times = r._phrase_times(QUOTE, timings, 3.0)
    kw = dict(hook="Stop replaying it.", hook_starts=[1.2, 1.5, 1.9], hook_hold=2.2, captions_from=2.2,
              quote=QUOTE, author="Marcus Aurelius", quote_times=q_times, quote_hide=q_times[-1][1] + 0.35, video_end=end)
    a = r._build_ass(timings, tmp_path / "a.ass", **kw).read_text()
    b = r._build_ass(timings, tmp_path / "b.ass", explain=None, **kw).read_text()
    assert a == b
    assert any("Karaoke," in e and _span(e)[0] > q_times[-1][1] for e in _ass_events(a))   # lesson captions kept
