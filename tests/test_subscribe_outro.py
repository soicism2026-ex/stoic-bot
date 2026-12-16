"""The subscribe outro (owner 2026-12-06: "add to the end of each reel if you
liked this content and want to learn more about stoicism consider subscribing").
After the journal pitch Brian says one fixed line, voiced once and reused from
the voice cache; its words are captioned like the explanation, "subscribing"
red; the video ends just after it. Behind REEL_SUBSCRIBE / REEL_SUBSCRIBE_FROM,
OFF by default."""
import base64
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
import tts  # noqa: E402

needs_ffmpeg = pytest.mark.skipif(
    subprocess.run(["which", "ffmpeg"], capture_output=True).returncode != 0, reason="ffmpeg not installed")

LINE = "If you liked this content and want to learn more about Stoicism, consider subscribing."
EXPLAIN = ("Your mind keeps replaying the thing you cannot change. Notice that, take the shame off it, "
           "and ask what is actually yours to do about it before you go to bed tonight.")
PITCH = "If this one landed, the Stoic Reset gives you thirty days of practice."
QUOTE = "You have power over your mind, not outside events."


def _clean(monkeypatch, **env):
    for k in ("REEL_SUBSCRIBE", "REEL_SUBSCRIBE_FROM", "REEL_TODAY", "DRY_RUN", "REEL_END_FOLLOW",
              "REEL_END_FOLLOW_FROM", "REEL_END_CARD", "REEL_EXPLAIN_TEXT", "REEL_PITCH_TEXT",
              "REEL_SUBSCRIBE_TEXT", "REEL_EXPLAIN_RED"):
        monkeypatch.delenv(k, raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)


# ---- the switch --------------------------------------------------------------------
def test_off_by_default(monkeypatch):
    _clean(monkeypatch)
    assert T.subscribe_wanted() is False
    monkeypatch.setenv("REEL_SUBSCRIBE_FROM", "")
    assert T.subscribe_wanted() is False


def test_the_air_day_decides(monkeypatch):
    _clean(monkeypatch, REEL_SUBSCRIBE_FROM="2026-12-10")
    assert T.subscribe_wanted(dt.date(2026, 12, 9)) is False
    assert T.subscribe_wanted(dt.date(2026, 12, 10)) is True
    assert T.subscribe_wanted(dt.date(2026, 12, 11)) is True


def test_a_rehearsals_air_day_keys_it(monkeypatch):
    _clean(monkeypatch, REEL_SUBSCRIBE_FROM="2026-12-10", DRY_RUN="1", REEL_TODAY="2026-12-09")
    assert T.subscribe_wanted() is False
    monkeypatch.setenv("REEL_TODAY", "2026-12-10")
    assert T.subscribe_wanted() is True
    monkeypatch.delenv("DRY_RUN")                       # a live post ignores REEL_TODAY
    assert T.subscribe_wanted() == (dt.date.today() >= dt.date(2026, 12, 10))


def test_explicit_flag_beats_the_date(monkeypatch):
    _clean(monkeypatch, REEL_SUBSCRIBE_FROM="2099-01-01", REEL_SUBSCRIBE="1")
    assert T.subscribe_wanted() is True
    _clean(monkeypatch, REEL_SUBSCRIBE_FROM="2020-01-01", REEL_SUBSCRIBE="0")
    assert T.subscribe_wanted() is False


def test_a_bad_date_keeps_it_off(monkeypatch):
    _clean(monkeypatch, REEL_SUBSCRIBE_FROM="soon")
    assert T.subscribe_wanted() is False


def test_on_from_dec_7_in_both_shorts_workflows_and_the_lab_looks():
    for wf in ("daily-short.yml", "edit-preview.yml"):
        text = (ROOT / ".github" / "workflows" / wf).read_text()
        assert re.search(r'^\s+REEL_SUBSCRIBE_FROM: "2026-12-07"\s*$', text, re.M), wf   # owner 2026-12-06
        assert text.index("REEL_END_FOLLOW_FROM") < text.index("REEL_SUBSCRIBE_FROM")
    assert lab.LOOKS["subscribe"]["REEL_SUBSCRIBE"] == "1"
    assert lab.LOOKS["current"] == {"REEL_EDIT_LOOK": "painted", "REEL_EMOTION": "1", "REEL_EXPLAIN": "1",
                                    "REEL_END_FOLLOW": "1", "REEL_SUBSCRIBE": "1", "REEL_PITCH": "0"}   # Dec 7, no pitch from Dec 17
    assert lab.LOOKS["before"]["REEL_SUBSCRIBE"] == "0"
    assert "REEL_SUBSCRIBE=1" in lab.env_lines("subscribe")


def test_the_line_is_the_owners_words():
    assert tts.SUBSCRIBE_TEXT == LINE


# ---- the voice: one clip, reused -----------------------------------------------------
class _Resp:
    def __init__(self, body):
        self._b = body

    def raise_for_status(self):
        pass

    def json(self):
        return self._b


def _mp3_b64(secs):
    p = Path("/tmp") / f"_sub_{secs}.mp3"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"sine=f=220:d={secs}",
                    "-c:a", "libmp3lame", str(p)], check=True)
    return base64.b64encode(p.read_bytes()).decode()


def _http(monkeypatch, posts, fail=False):
    """Mock the ElevenLabs HTTP layer: every request is recorded in `posts`."""
    def post(url, headers=None, params=None, json=None, timeout=None):
        posts.append(json["text"])
        if fail:
            raise RuntimeError("boom")
        text = json["text"]
        words = text.split()
        chars, starts, ends, t = [], [], [], 0.0
        for i, w in enumerate(words):
            for ch in w + (" " if i < len(words) - 1 else ""):
                chars.append(ch)
                starts.append(t)
                ends.append(t + 0.05)
                t += 0.05
        return _Resp({"audio_base64": _mp3_b64(round(max(t, 1.0) + 0.1, 2)),
                      "alignment": {"characters": chars, "character_start_times_seconds": starts,
                                    "character_end_times_seconds": ends}})
    monkeypatch.setattr(tts.requests, "post", post)
    monkeypatch.setattr(tts, "_EL_KEY", "k")
    monkeypatch.setattr(tts, "_EL_VOICE_ID", "brian")
    monkeypatch.setattr(tts, "_el_voices", lambda: [("brian", "Brian")])
    monkeypatch.setattr(tts, "_el_budget_allows", lambda text: True)
    monkeypatch.setattr(tts, "LAST_VOICE_NAME", "Brian")
    monkeypatch.setattr(tts, "_VOICE_PRUNED", set())


def _narration(tmp_path, name):
    """A narration in the explained shape, a little silence after the last word."""
    out = tmp_path / name
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=f=300:d=11.6",
                    "-c:a", "libmp3lame", str(out)], check=True)
    words = [(f"w{i}", 0.5 + i * 0.5, 0.9 + i * 0.5) for i in range(22)]       # last word ends at 11.4
    return out, words, {"pitch_start": 8.0, "pitch_end": 11.4}


@needs_ffmpeg
def test_the_clip_is_voiced_once_and_the_next_short_reuses_it(monkeypatch, tmp_path):
    _clean(monkeypatch)
    posts = []
    _http(monkeypatch, posts)
    monkeypatch.setenv("REEL_STILL_CACHE", str(tmp_path / "sc"))
    a, t, seg = _narration(tmp_path, "a.mp3")
    one = tts.append_subscribe_outro(a, t, seg, voice_id="v")
    assert posts == [LINE]                                            # one request, the fixed line
    (voice,) = [d for d in (tmp_path / "sc").iterdir() if d.name == "voice"]
    assert len(list(voice.glob("*.mp3"))) == 1
    # the second Short, another day, another narration: no API call
    monkeypatch.setattr(tts, "LAST_VOICE_NAME", "Brian")
    b, t2, seg2 = _narration(tmp_path, "b.mp3")
    two = tts.append_subscribe_outro(b, t2, seg2, voice_id="v")
    assert posts == [LINE]
    assert two[1]["outro_start"] == pytest.approx(one[1]["outro_start"])
    assert [w for w, _, _ in two[0]][-14:] == LINE.split()
    # a month of Shorts at three a day: still the one request (the clip is kept fresh while it is used)
    for i in range(10):
        monkeypatch.setattr(tts, "LAST_VOICE_NAME", "Brian")
        c, t3, s3 = _narration(tmp_path, f"c{i}.mp3")
        assert tts.append_subscribe_outro(c, t3, s3, voice_id="v")
    assert posts == [LINE]


@needs_ffmpeg
def test_the_outro_comes_after_the_pitch_and_the_audio_grows(monkeypatch, tmp_path):
    _clean(monkeypatch)
    _http(monkeypatch, [])
    monkeypatch.setenv("REEL_STILL_CACHE", str(tmp_path / "sc"))
    a, t, seg = _narration(tmp_path, "a.mp3")
    before = tts._audio_duration(a)
    timings, out = tts.append_subscribe_outro(a, t, seg, voice_id="v")
    assert out["pitch_end"] == seg["pitch_end"] and out["outro_start"] > out["pitch_end"]
    assert out["outro_start"] - out["pitch_end"] == pytest.approx(tts.SUBSCRIBE_BEAT, abs=0.1)   # the beat
    assert out["outro_end"] > out["outro_start"]
    assert timings[:len(t)] == t and len(timings) == len(t) + 14
    assert all(b2 >= a1 for (_, a1, _), (_, b2, _) in zip(timings, timings[1:]))
    assert tts._audio_duration(a) >= out["outro_end"] - 0.05 and tts._audio_duration(a) > before + 3
    assert "outro_start" not in seg                                  # the caller's segments are not changed


@needs_ffmpeg
def test_a_failed_synthesis_gives_a_normal_short_without_it(monkeypatch, tmp_path):
    _clean(monkeypatch)
    posts = []
    _http(monkeypatch, posts, fail=True)
    monkeypatch.setenv("REEL_STILL_CACHE", str(tmp_path / "sc"))
    monkeypatch.setattr(tts, "synthesize_voice", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("down")))
    a, t, seg = _narration(tmp_path, "a.mp3")
    raw = a.read_bytes()
    assert tts.append_subscribe_outro(a, t, seg, voice_id="v") is None
    assert a.read_bytes() == raw                                      # the narration is untouched
    assert not list(tmp_path.glob("a.outro*"))                        # and no stray files


@needs_ffmpeg
def test_another_voice_at_the_end_is_left_out(monkeypatch, tmp_path):
    _clean(monkeypatch)
    _http(monkeypatch, [])
    monkeypatch.setenv("REEL_STILL_CACHE", str(tmp_path / "sc"))

    def fallback(text, out, voice_id=None):                           # ElevenLabs down: a free voice answers
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=f=200:d=6",
                        "-c:a", "libmp3lame", str(out)], check=True)
        monkeypatch.setattr(tts, "LAST_VOICE_NAME", "Guy (edge-tts)")
        return out, [(w, i * 0.4, i * 0.4 + 0.3) for i, w in enumerate(text.split())]
    monkeypatch.setattr(tts, "synthesize_voice", fallback)
    a, t, seg = _narration(tmp_path, "a.mp3")
    assert tts.append_subscribe_outro(a, t, seg, voice_id="v") is None


# ---- daily_post: the wiring -----------------------------------------------------------
def test_the_pack_carries_the_line_and_the_short_tail_only_when_the_voice_has_it(monkeypatch):
    src = (ROOT / "scripts" / "daily_post.py").read_text()
    assert "append_subscribe_outro(p, t, _seg" in src and "subscribe_wanted()" in src
    assert "_note_subscribe()" in src and "_subscribe_tail" in src
    import test_explain as ex
    monkeypatch.setenv("REEL_EXPLAIN", "1")
    monkeypatch.setenv("REEL_EDIT_LOOK", "painted")
    monkeypatch.delenv("REEL_EDIT_TYPE", raising=False)
    c = ex._content()
    daily_post.apply_explained_journal(c, ex.PITCH)
    pack = {"REEL_TAIL": "2.0"}
    daily_post._type_edit(pack, c, "edit")
    assert "REEL_SUBSCRIBE_TEXT" not in pack and pack["REEL_TAIL"] == "2.0"        # nothing changes without it
    c["_subscribe"] = True
    pack = {"REEL_TAIL": "2.0"}
    daily_post._type_edit(pack, c, "edit")
    assert pack["REEL_SUBSCRIBE_TEXT"] == LINE and float(pack["REEL_TAIL"]) == 0.4


# ---- the captions ---------------------------------------------------------------------
WORDS = LINE.split()


def _times(start=30.0, per=0.3):
    return [(start + i * per, start + i * per + per * 0.9) for i in range(len(WORDS))]


def _t(e):
    m = re.match(r"Dialogue: (\d+),(\d+):(\d+):([\d.]+),(\d+):(\d+):([\d.]+),(\w+)", e)
    return int(m[1]), int(m[2]) * 3600 + int(m[3]) * 60 + float(m[4]), int(m[5]) * 3600 + int(m[6]) * 60 + float(m[7]), m[8]


def test_the_captions_are_timed_to_the_words_and_subscribing_is_red():
    times = _times()
    ev = T.outro_events(WORDS, times, times[-1][1] + 0.4)
    shown = [e for e in ev if "TypeQuote" in e and "Follow for" not in e]
    text = " ".join(re.sub(r"\{[^}]*\}", "", e.split(",,")[-1]) for e in shown)
    assert text.split() == WORDS and all("\\k" in e for e in shown)
    assert _t(shown[0])[1] == pytest.approx(times[0][0] - T.EXPLAIN_LEAD_S, abs=0.011)
    red = T._c(T.emphasis_colour())
    reds = [e for e in shown if red in e]
    assert len(reds) == 1 and re.search(r"\\1c%s\\2c%s\}subscribing" % (re.escape(red), re.escape(red)), reds[0])
    assert shown[-1] is reds[0]                                       # it is the last word on screen
    assert all("\\an2\\pos(540," in e and "\\fn" + T.QUOTE_FONT in e for e in shown)          # the explanation's face


def test_the_follow_line_sits_clear_of_the_outro_and_the_handle():
    times = _times()
    end = times[-1][1] + 0.4
    ev = T.outro_events(WORDS, times, end)
    follow = [e for e in ev if e.endswith("Follow for tomorrow's")]
    assert follow and all(_t(e)[1] == pytest.approx(end - T.FOLLOW_SECONDS, abs=0.011) for e in follow)
    f_y = int(re.search(r"\\pos\(540,(\d+)\)", follow[-1])[1])
    c_y = int(re.search(r"\\pos\(540,(\d+)\)", [e for e in ev if "TypeQuote" in e][0])[1])
    fs = T.explain_size(WORDS)
    assert f_y - c_y >= fs * 0.5 + T.FOLLOW_FS                          # a clear line between them
    assert f_y <= T.FOLLOW_MAX_BASE < T.MARK_Y - T.MARK_FS * 0.7        # above the @handle
    assert not [e for e in T.outro_events(WORDS, times, end, follow=False) if "Follow for" in e]
    assert T.outro_events(WORDS, times[:-1], end) == []


def _render(monkeypatch, **env):
    _clean(monkeypatch, **env)
    import render
    return importlib.reload(render)


def _plan_words():
    ex = EXPLAIN.split()
    pitch = PITCH.split()
    return ex, pitch


def _narr_timings(subscribe=True):
    words = QUOTE.split() + EXPLAIN.split() + PITCH.split()
    out = [(w, 2.0 + i * 0.33, 2.0 + i * 0.33 + 0.28) for i, w in enumerate(words)]
    if subscribe:                                                     # the 0.35 s beat, then the line
        t0 = out[-1][2] + 0.35
        out += [(w, t0 + i * 0.33, t0 + i * 0.33 + 0.28) for i, w in enumerate(LINE.split())]
    return out


def _events(render, outro=True, end=None):
    timings = _narr_timings(outro)
    q_n, e_n, p_n = len(QUOTE.split()), len(EXPLAIN.split()), len(PITCH.split())
    qt = [(a, b) for _, a, b in timings[:q_n]]
    plan = render._explain_plan(timings, qt[-1][1])
    end = end or (timings[-1][2] + (0.4 if outro else 2.0))
    ev = render._type_v2_events("Stop replaying it.", [0.2, 0.5, 0.8], 2.0, QUOTE, "Marcus Aurelius", qt,
                                qt[-1][1] + 0.2, None, end, explain=plan)
    return ev, plan, timings, end


ENV = dict(REEL_EXPLAIN_TEXT=EXPLAIN, REEL_PITCH_TEXT=PITCH, REEL_EXPLAIN_RED="shame",
           REEL_END_CARD="Day one|The Stoic Reset|30 days, C$5.99", REEL_END_FOLLOW="1")


def test_flag_off_changes_nothing_at_all(monkeypatch):
    base_r = _render(monkeypatch, **ENV)
    ev0, plan0, _, _ = _events(base_r, outro=False)
    assert "outro" not in plan0
    # the line is in the narration but REEL_SUBSCRIBE_TEXT is unset: the same events
    ev1, plan1, _, _ = _events(base_r, outro=True, end=_events(base_r, outro=False)[3])
    assert plan1 == plan0 and ev1 == ev0


def test_the_plan_finds_the_outro_after_the_pitch(monkeypatch):
    r = _render(monkeypatch, **ENV, REEL_SUBSCRIBE_TEXT=LINE)
    ev, plan, timings, end = _events(r)
    assert plan["outro"]["words"] == WORDS and len(plan["outro"]["times"]) == 14
    assert plan["outro"]["times"][0][0] > plan["card_start"]
    assert plan["outro"]["times"][-1][1] == pytest.approx(timings[-1][2])
    # a narration without the line (the voice failed): a plain explained Short, no outro
    ev2, plan2, _, _ = _events(r, outro=False)
    assert "outro" not in plan2


def _spans(ev, pred):
    return [(_t(e)[1], _t(e)[2], e) for e in ev if pred(e)]


def test_no_two_texts_overlap_and_the_card_is_whole_through_the_pitch(monkeypatch):
    r = _render(monkeypatch, **ENV, REEL_SUBSCRIBE_TEXT=LINE)
    ev, plan, timings, end = _events(r)
    o_start = T.outro_start(plan["outro"]["times"])
    card = _spans(ev, lambda e: "Dialogue: 2" in e and ("TypeHook" in e or "TypeAuthor" in e) and "\\fad(260,200)" in e)
    assert card
    pitch_end = timings[-len(WORDS) - 1][2]
    assert min(c[0] for c in card) == pytest.approx(plan["card_start"], abs=0.011)
    assert max(c[1] for c in card) >= pitch_end                          # the journal card is up for the whole pitch
    assert max(c[1] for c in card) <= o_start + 1e-6                     # and is gone before the outro's first chunk
    # the outro's chunks, the card, the explanation and the follow line: no two on screen at once
    texts = (_spans(ev, lambda e: "TypeQuote" in e and "Follow for" not in e and _t(e)[0] == 2)
             + card
             + _spans(ev, lambda e: e.endswith("Follow for tomorrow's") and _t(e)[0] == 2))
    texts = sorted(x for x in texts if x[1] > plan["card_start"] - 0.04)       # from the pitch on (the quote and explanation end before)
    for (a1, b1, e1), (a2, b2, e2) in zip(texts, texts[1:]):
        same_place = abs(int(re.search(r"\\pos\(540,(\d+)", e1)[1]) - int(re.search(r"\\pos\(540,(\d+)", e2)[1])) < 80
        assert b1 <= a2 + 1e-6 or not same_place, (e1[:90], e2[:90])
    # the follow line is only in the last 1.5 s and under, not on, the outro text
    follow = _spans(ev, lambda e: e.endswith("Follow for tomorrow's") and _t(e)[0] == 2)
    assert len(follow) == 1 and follow[0][0] == pytest.approx(end - T.FOLLOW_SECONDS, abs=0.011)
    assert follow[0][1] == pytest.approx(end)
    # the outro is the last thing said and the last text up: the video ends 0.4 s after it
    last_chunk = max(_spans(ev, lambda e: "TypeQuote" in e and "Follow for" not in e and _t(e)[0] == 2))
    assert last_chunk[1] == pytest.approx(end, abs=0.011)


def test_everything_stays_inside_the_safe_zone(monkeypatch):
    r = _render(monkeypatch, **ENV, REEL_SUBSCRIBE_TEXT=LINE)
    ev, plan, _, _ = _events(r)
    import edit_type
    fs = edit_type.explain_size(WORDS)
    f = edit_type.font(edit_type.QUOTE_FONT)
    for chunk in edit_type.explain_chunks(WORDS, fs):
        w = f.width(" ".join(WORDS[i] for i in chunk), fs)
        assert 540 - w / 2 >= edit_type.CROP_L + 60 - 1 and 540 + w / 2 <= edit_type.CROP_R - 60 + 1
    ys = [int(re.search(r"\\pos\(540,(\d+)", e)[1]) for e in ev if "\\pos(540," in e and "Dialogue: 2" in e]
    assert max(ys) < edit_type.MARK_Y - 20                              # nothing on the @handle's row except the handle


def test_the_video_extends_to_cover_the_outro(monkeypatch):
    r = _render(monkeypatch, **ENV, REEL_SUBSCRIBE_TEXT=LINE)
    ev, plan, timings, end = _events(r)
    assert end - plan["outro"]["times"][-1][1] == pytest.approx(0.4)
    # the render's tail comes from REEL_TAIL, and the pack sets it to 0.4 with the line
    assert daily_post.SUBSCRIBE_TAIL == "0.4"
    assert 'float(os.environ.get("REEL_TAIL", "1.0"))' in (ROOT / "src" / "render.py").read_text()


# ---- the listen-check (2026-12-07: "want to" heard as "wanna" blocked a rehearsal) ------
@needs_ffmpeg
def test_a_misheard_clip_is_never_cached_and_the_short_airs_without_it(monkeypatch, tmp_path):
    _clean(monkeypatch)
    posts = []
    _http(monkeypatch, posts)
    monkeypatch.setenv("REEL_STILL_CACHE", str(tmp_path / "sc"))
    import listen_check
    monkeypatch.setattr(listen_check, "check",
                        lambda path, script: listen_check.Result(ok=False, reason="2 words in a row not heard"))
    a, t, seg = _narration(tmp_path, "a.mp3")
    assert tts.append_subscribe_outro(a, t, seg, voice_id="v") is None
    voice = tmp_path / "sc" / "voice"
    assert not voice.exists() or not list(voice.glob("*.mp3"))      # never cached
    monkeypatch.setattr(listen_check, "check", lambda path, script: listen_check.Result(ok=True))
    monkeypatch.setattr(tts, "LAST_VOICE_NAME", "Brian")
    b, t2, seg2 = _narration(tmp_path, "b.mp3")
    assert tts.append_subscribe_outro(b, t2, seg2, voice_id="v")     # heard right: voiced again, kept
    assert len(posts) == 2 and len(list(voice.glob("*.mp3"))) == 1


def test_the_listen_check_hears_only_the_narration_when_the_outro_is_on(tmp_path):
    full, alone = tmp_path / "v.mp3", tmp_path / "v.narration.mp3"
    full.write_bytes(b"x")
    alone.write_bytes(b"y")
    assert daily_post.listen_target(full, "spoken words", True, alone) == (alone, "spoken words")
    assert daily_post.listen_target(full, "spoken words", True, None) == (full, f"spoken words {LINE}")
    assert daily_post.listen_target(full, "spoken words", True, tmp_path / "gone.mp3") == \
        (full, f"spoken words {LINE}")
    assert daily_post.listen_target(full, "spoken words", False, alone) == (full, "spoken words")


def test_the_owners_line_passes_the_listen_check_when_heard_as_wanna():
    import listen_check
    r = listen_check.compare(LINE, LINE.replace("want to", "wanna").lower())
    assert r.ok is True and r.missing == []


def test_a_blocked_rehearsal_says_why_instead_of_blaming_elevenlabs():
    src = (ROOT / "scripts" / "daily_post.py").read_text()
    i = src.index("two different bad reads: publishing NOTHING this run")
    assert "blocked.txt" in src[i:i + 900] and "if DRY_RUN:" in src[i:i + 300]
    wf = (ROOT / ".github" / "workflows" / "edit-preview.yml").read_text()
    assert wf.index("data/preview/blocked.txt") < wf.index("ElevenLabs did not speak")
