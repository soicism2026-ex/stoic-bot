"""The shorter ending and no news-tied hooks (owner 2026-12-16, "Okay, do it":
the growth plan's changes 2 and 3), live from the AIR day 2026-12-17.

Change 2: no spoken journal pitch and no journal end card on any Short. Kept:
the plain-English explanation, "Follow for tomorrow's", the spoken subscribe
line (its beat now follows the explanation, or the ask). The journal stays in
the description and the pinned comment. REEL_PITCH=1/0 is explicit (the design
lab), else REEL_PITCH_OFF_FROM turns it off from that air day.
Change 3: REEL_TOPICAL=0 = edits.topical_for is None and Fama is not run."""
import datetime as dt
import importlib
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import daily_post  # noqa: E402
import design_lab as lab  # noqa: E402
import edit_type as T  # noqa: E402
import edits  # noqa: E402
import journal_cta  # noqa: E402
import tts  # noqa: E402

needs_ffmpeg = pytest.mark.skipif(
    subprocess.run(["which", "ffmpeg"], capture_output=True).returncode != 0, reason="ffmpeg not installed")

WF = {n: ROOT / ".github" / "workflows" / n for n in ("daily-short.yml", "edit-preview.yml")}
QUOTE = "You have power over your mind, not outside events."
EXPLAIN = ("Your mind keeps replaying the thing you cannot change. Notice that, take the shame off it, "
           "and ask what is actually yours to do about it before you go to bed tonight.")
PITCH = "If this one landed, the Stoic Reset gives you thirty days of practice."
SUB = tts.SUBSCRIBE_TEXT
WORDS = EXPLAIN.split()


def _clean(monkeypatch, **env):
    for k in ("REEL_PITCH", "REEL_PITCH_OFF_FROM", "REEL_TODAY", "DRY_RUN", "REEL_TOPICAL", "REEL_END_FOLLOW",
              "REEL_END_FOLLOW_FROM", "REEL_END_CARD", "REEL_EXPLAIN_TEXT", "REEL_PITCH_TEXT",
              "REEL_SUBSCRIBE_TEXT", "REEL_EXPLAIN_RED", "REEL_EXPLAIN"):
        monkeypatch.delenv(k, raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)


# ---- the switch ----------------------------------------------------------------------
def test_the_pitch_stays_on_when_nothing_is_set(monkeypatch):
    _clean(monkeypatch)
    assert T.pitch_wanted() is True
    monkeypatch.setenv("REEL_PITCH_OFF_FROM", "not a date")
    assert T.pitch_wanted() is True


def test_the_air_day_turns_the_pitch_off(monkeypatch):
    _clean(monkeypatch, REEL_PITCH_OFF_FROM="2026-12-17")
    assert T.pitch_wanted(dt.date(2026, 12, 16)) is True            # before: as today
    assert T.pitch_wanted(dt.date(2026, 12, 17)) is False           # on the day
    assert T.pitch_wanted(dt.date(2026, 12, 18)) is False           # after
    monkeypatch.setenv("DRY_RUN", "1")                              # a rehearsal keys to its air day
    monkeypatch.setenv("REEL_TODAY", "2026-12-17")
    assert T.pitch_wanted() is False
    monkeypatch.setenv("REEL_TODAY", "2026-12-16")
    assert T.pitch_wanted() is True


def test_explicit_wins_over_the_date(monkeypatch):
    _clean(monkeypatch, REEL_PITCH_OFF_FROM="2026-12-17")
    for v in ("1", "true", "on"):
        monkeypatch.setenv("REEL_PITCH", v)
        assert T.pitch_wanted(dt.date(2027, 1, 1)) is True
    for v in ("0", "false", "off"):
        monkeypatch.setenv("REEL_PITCH", v)
        assert T.pitch_wanted(dt.date(2026, 1, 1)) is False
    monkeypatch.delenv("REEL_PITCH_OFF_FROM")
    assert T.pitch_wanted() is False                                # "0" with no date


# ---- the narration -----------------------------------------------------------------------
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
def test_the_narration_has_no_pitch_and_the_segments_no_pitch_keys(monkeypatch, tmp_path):
    calls = []
    _fake_engine(monkeypatch, calls)
    monkeypatch.delenv("REEL_STILL_CACHE", raising=False)
    path, timings, appear, seg = tts.synthesize_explained(
        "Stop replaying it.", QUOTE, EXPLAIN, "", tmp_path / "v.mp3", voice_id="v", lead_silence=1.2)
    assert calls == ["Stop replaying it.", QUOTE, EXPLAIN]            # the explanation is the last take
    assert " ".join(w for w, _, _ in timings) == f"Stop replaying it. {QUOTE} {EXPLAIN}"
    assert "pitch_start" not in seg and "pitch_end" not in seg
    assert seg["explain_end"] == pytest.approx(timings[-1][2])
    assert seg["explain_start"] < seg["explain_end"]


@needs_ffmpeg
def test_the_ask_is_the_last_spoken_part_when_there_is_no_pitch(monkeypatch, tmp_path):
    calls = []
    _fake_engine(monkeypatch, calls)
    monkeypatch.delenv("REEL_STILL_CACHE", raising=False)
    _p, timings, _a, seg = tts.synthesize_explained(
        "Hook.", QUOTE, EXPLAIN, "", tmp_path / "v.mp3", voice_id="v", ask="What did you enjoy most?")
    assert calls[-1] == f"{EXPLAIN} What did you enjoy most?"
    assert "pitch_end" not in seg and seg["ask_end"] == pytest.approx(timings[-1][2])
    assert seg["ask_start"] >= seg["explain_end"]


@needs_ffmpeg
def test_the_pitch_path_is_unchanged_when_the_switch_is_off(monkeypatch, tmp_path):
    calls = []
    _fake_engine(monkeypatch, calls)
    monkeypatch.delenv("REEL_STILL_CACHE", raising=False)
    _p, timings, _a, seg = tts.synthesize_explained(
        "Hook.", QUOTE, EXPLAIN, PITCH, tmp_path / "v.mp3", voice_id="v")
    assert calls[-1] == f"{EXPLAIN} {PITCH}"
    assert " ".join(w for w, _, _ in timings).endswith(f"{EXPLAIN} {PITCH}")
    assert seg["pitch_start"] >= seg["explain_end"] and seg["pitch_end"] == pytest.approx(timings[-1][2])


def test_the_pitch_still_needs_hook_quote_and_explanation():
    for args in (("", QUOTE, EXPLAIN, ""), ("h", "", EXPLAIN, ""), ("h", QUOTE, "", "")):
        with pytest.raises(ValueError):
            tts.synthesize_explained(*args, Path("/nonexistent/v.mp3"))


def _stub_clip(monkeypatch, tmp_path):
    monkeypatch.setattr(tts, "LAST_VOICE_NAME", "Brian")
    def clip(voice_id, out):
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=f=300:d=5",
                        "-c:a", "libmp3lame", str(out)], check=True)
        return [(w, i * 0.35, i * 0.35 + 0.3) for i, w in enumerate(SUB.split())], 5.0
    monkeypatch.setattr(tts, "_subscribe_clip", clip)


def _narr(tmp_path, name, secs):
    out = tmp_path / name
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"sine=f=200:d={secs}",
                    "-c:a", "libmp3lame", str(out)], check=True)
    return out, [(f"w{i}", i * 0.5, i * 0.5 + 0.4) for i in range(int(secs / 0.5))]


@needs_ffmpeg
def test_the_outro_follows_the_explanation_with_its_beat(monkeypatch, tmp_path):
    _stub_clip(monkeypatch, tmp_path)
    a, t = _narr(tmp_path, "a.mp3", 12.0)
    seg = {"explain_start": 6.0, "explain_end": 11.6}                  # no pitch keys
    timings, out = tts.append_subscribe_outro(a, t, seg, voice_id="v")
    assert out["outro_start"] - out["explain_end"] == pytest.approx(tts.SUBSCRIBE_BEAT, abs=0.1)
    assert out["outro_end"] > out["outro_start"] and "pitch_end" not in out
    assert [w for w, _, _ in timings][-14:] == SUB.split()


@needs_ffmpeg
def test_the_outro_follows_the_ask_when_there_is_one(monkeypatch, tmp_path):
    _stub_clip(monkeypatch, tmp_path)
    a, t = _narr(tmp_path, "a.mp3", 14.0)
    seg = {"explain_start": 6.0, "explain_end": 10.0, "ask_start": 10.2, "ask_end": 13.6}
    _t, out = tts.append_subscribe_outro(a, t, seg, voice_id="v")
    assert out["outro_start"] - 13.6 == pytest.approx(tts.SUBSCRIBE_BEAT, abs=0.1)


@needs_ffmpeg
def test_the_outro_still_follows_the_pitch_when_there_is_one(monkeypatch, tmp_path):
    _stub_clip(monkeypatch, tmp_path)
    a, t = _narr(tmp_path, "a.mp3", 12.0)
    seg = {"explain_end": 8.0, "pitch_start": 8.3, "pitch_end": 11.6}
    _t, out = tts.append_subscribe_outro(a, t, seg, voice_id="v")
    assert out["outro_start"] - 11.6 == pytest.approx(tts.SUBSCRIBE_BEAT, abs=0.1)


# ---- the listen-check script and the pack --------------------------------------------------
def test_the_listen_check_script_has_no_pitch():
    script = daily_post.spoken_script("Hook.", QUOTE, EXPLAIN, "", "")
    assert PITCH not in script and script == f"Hook. {QUOTE} {EXPLAIN}"
    assert daily_post.spoken_script("Hook.", QUOTE, EXPLAIN, "Ask?", "") == f"Hook. {QUOTE} {EXPLAIN} Ask?"
    assert daily_post.spoken_script("Hook.", QUOTE, EXPLAIN, "", PITCH).endswith(f"{EXPLAIN} {PITCH}")


def _content(spoken):
    c = {"quote": QUOTE, "_explain": EXPLAIN, "_explain_red": ["shame"], "format": "edit"}
    daily_post.apply_explained_journal(c, PITCH, "", spoken=spoken)
    return c


def _pack(monkeypatch, content, **env):
    _clean(monkeypatch, REEL_EDIT_LOOK="painted", **env)
    pack = {}
    daily_post._type_edit(pack, content, "edit")
    return pack


def test_no_journal_card_and_no_pitch_text_in_the_render_pack(monkeypatch):
    pack = _pack(monkeypatch, _content(False))
    assert "REEL_END_CARD" not in pack and "REEL_PITCH_TEXT" not in pack
    assert pack["REEL_EXPLAIN_TEXT"] == EXPLAIN


def test_the_card_and_pitch_text_stay_when_the_switch_is_off(monkeypatch):
    pack = _pack(monkeypatch, _content(True))
    assert pack["REEL_END_CARD"] == journal_cta.card_text(explained=True)
    assert pack["REEL_PITCH_TEXT"] == PITCH


def test_the_pinned_comment_and_description_still_carry_the_journal(monkeypatch):
    c = _content(False)
    assert c["_journalCta"] is True and c["_pitch_spoken"] == ""
    assert c["pinned_comment"] == journal_cta.pinned_for(PITCH)
    assert "30-day guided journal" in c["pinned_comment"] and "C$5.99" in c["pinned_comment"]
    assert "channel page" in c["pinned_comment"]
    desc = journal_cta.with_tracking("The journal: " + journal_cta.BASE_URL)
    assert "?ref=short-cta" in desc
    src = (ROOT / "scripts" / "daily_post.py").read_text(encoding="utf-8")
    assert 'if content.get("_journalCta"):\n            description = journal_cta.with_tracking(description)' in src
    # the description's own journal line comes from promo, unchanged
    import promo
    monkeypatch.setattr(promo, "PROMO_ENABLED", True)
    assert "---" in promo.description_block()                          # the owner's own journal line


# ---- the render: no card, the follow line and the outro remain --------------------------------
def _render(monkeypatch, **env):
    _clean(monkeypatch)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    import render
    return importlib.reload(render)


def _narration(with_pitch):
    hook, q = "Stop replaying it.".split(), QUOTE.split()
    t, out = 1.2, []
    parts = [(hook, 0.7), (q, 0.4), (WORDS, 0.4 if with_pitch else 0.35)]
    if with_pitch:
        parts.append((PITCH.split(), 0.35))
    parts.append((SUB.split(), 0.0))
    marks = []
    for part, gap in parts:
        marks.append(t)
        for w in part:
            out.append((w, t, t + 0.3))
            t += 0.35
        t += gap
    return out, t


def _t(stamp):
    h, m, s = stamp.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def _span(e):
    m = re.match(r"Dialogue: \d+,([\d:.]+),([\d:.]+),", e)
    return _t(m[1]), _t(m[2])


def _events(r, timings, end, with_subscribe=True):
    q_times = r._phrase_times(QUOTE, timings, 3.0)
    plan = r._explain_plan(timings, q_times[-1][1])
    hide = max(q_times[-1][1] + 0.3, plan["times"][0][0] - 0.1)
    return plan, r._type_v2_events("Stop replaying it.", [1.2, 1.5, 1.9], 2.2, QUOTE, "Marcus Aurelius",
                                   q_times, hide, None, end, None, plan)


def _env(**over):
    base = {"REEL_EXPLAIN_TEXT": EXPLAIN, "REEL_EXPLAIN_RED": "shame", "REEL_SUBSCRIBE_TEXT": SUB,
            "REEL_END_FOLLOW": "1"}
    base.update(over)
    return base


def test_there_is_no_journal_card_but_the_follow_line_and_the_outro_remain(monkeypatch):
    r = _render(monkeypatch, **_env())
    timings, last = _narration(False)
    end = last + 0.4
    plan, ev = _events(r, timings, end)
    assert plan["card_start"] is None and "outro" in plan
    text = "\n".join(ev)
    assert "RESET" not in text and "thirty days" not in text.lower()
    follow = [e for e in ev if "Follow for tomorrow" in e]
    assert follow, "the follow line must remain"
    # the follow line is in the last 1.5 s and never overlaps the outro's caption chunk it sits under
    for e in follow:
        a, b = _span(e)
        assert a >= end - T.FOLLOW_SECONDS - 0.02 and b <= end + 0.02
    outro_chunks = [e for e in ev if re.search(r"liked", e, re.I)]
    assert outro_chunks
    o_start = min(_span(e)[0] for e in outro_chunks)
    assert abs(o_start - T.outro_start(plan["outro"]["times"])) < 0.2
    # the explanation clears before the outro starts
    ex = [e for e in ev if "shame" in e.lower() or "bed tonight" in e.lower()]
    assert ex and max(_span(e)[1] for e in ex) <= o_start + 0.001
    # the outro starts after the explanation's last word (+ the beat), nothing was said in between
    assert plan["outro"]["times"][0][0] >= plan["times"][-1][1]


def test_the_follow_line_stands_alone_when_there_is_no_outro_either(monkeypatch):
    r = _render(monkeypatch, **_env(REEL_SUBSCRIBE_TEXT=""))
    timings, _ = _narration(False)
    timings = timings[:-len(SUB.split())]
    end = timings[-1][2] + 2.0
    plan, ev = _events(r, timings, end)
    assert plan["card_start"] is None and "outro" not in plan
    follow = [e for e in ev if "Follow for tomorrow" in e]
    assert follow and all(_span(e)[0] >= end - T.FOLLOW_SECONDS - 0.02 for e in follow)
    ex = [e for e in ev if "bed tonight" in e.lower()]
    assert ex and max(_span(e)[1] for e in ex) <= timings[-1][2] + T.EXPLAIN_TAIL_S + 0.02   # the explanation is not stretched


def test_the_pitch_path_renders_the_card_when_the_switch_is_off(monkeypatch):
    r = _render(monkeypatch, **_env(REEL_PITCH_TEXT=PITCH, REEL_END_CARD=journal_cta.card_text(explained=True),
                                     REEL_END_CARD_ACCENT=journal_cta.CARD_ACCENT, REEL_END_CARD_SECONDS="2.5"))
    timings, last = _narration(True)
    plan, ev = _events(r, timings, last + 0.4)
    assert plan["card_start"] is not None
    assert any(journal_cta.CARD_ACCENT in e for e in ev)


# ---- change 3: news-tied hooks off ----------------------------------------------------------------
def test_topical_for_is_none_when_the_switch_is_off(monkeypatch, tmp_path):
    import json
    plan = {"forPost": 0, "decidedAt": dt.datetime.now(dt.timezone.utc).isoformat(),
            "edit": "x", "hook": "h", "trend": {"topic": "t"}}
    f = tmp_path / "topical.json"
    f.write_text(json.dumps(plan))
    monkeypatch.setattr(edits, "TOPICAL", f)
    monkeypatch.setattr(edits, "undo_nov16_active", lambda *a, **k: False)
    monkeypatch.setenv("REEL_TOPICAL", "0")
    assert edits.topical_off() is True
    assert edits.topical_for([]) is None
    monkeypatch.delenv("REEL_TOPICAL")                                 # unset = today's behaviour
    assert edits.topical_off() is False
    monkeypatch.setenv("REEL_TOPICAL", "1")
    assert edits.topical_off() is False


def _workflow(name):
    return yaml.safe_load(WF[name].read_text(encoding="utf-8"))


def _env_values(wf, key):
    out = []
    for job in wf["jobs"].values():
        out += [(st.get("env") or {})[key] for st in job.get("steps", []) if key in (st.get("env") or {})]
        if key in (job.get("env") or {}):
            out.append(job["env"][key])
    return out


def test_both_workflows_carry_the_same_two_switches():
    for key, want in (("REEL_PITCH_OFF_FROM", "2026-12-17"), ("REEL_TOPICAL", "0")):
        for name in WF:
            vals = _env_values(_workflow(name), key)
            assert vals and set(vals) == {want}, (name, key, vals)
    for name in WF:                                                     # next to REEL_SUBSCRIBE_FROM
        text = WF[name].read_text(encoding="utf-8")
        assert text.index("REEL_SUBSCRIBE_FROM") < text.index("REEL_PITCH_OFF_FROM")


def test_every_fama_step_is_skipped_while_topical_is_off():
    seen = 0
    for name in WF:
        wf = _workflow(name)
        for job in wf["jobs"].values():
            for st in job.get("steps", []):
                if "fama.py" in (st.get("run") or ""):
                    seen += 1
                    assert "REEL_TOPICAL != '0'" in str(st.get("if", "")), (name, st.get("name"))
                    assert job["env"]["REEL_TOPICAL"] == "0"           # the step's condition sees the switch
    assert seen >= 1
    assert "fama.py" not in WF["daily-short.yml"].read_text(encoding="utf-8")


def test_the_design_lab_current_look_has_no_pitch_and_before_keeps_it():
    assert lab.LOOKS["current"]["REEL_PITCH"] == "0"
    assert lab.LOOKS["before"]["REEL_PITCH"] == "1"
