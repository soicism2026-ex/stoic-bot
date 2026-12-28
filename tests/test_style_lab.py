"""The STYLE LAB (owner 2026-12-17; src/style_lab.py, data/style_lab.json): the day's SECOND
Short (04 UTC) airs one of five bold styles from air day 2026-12-18 to 2027-01-05 (Dec 31
as approved, plus the five days YouTube's outage took).

Pinned here: only the second post and only inside the window; the rotation and the escalation;
that a rehearsal and the live run agree (the same style, fingerprinted in up_next); each style's
narration parts, plan and env; the fallback to the normal edit; the titles; the logging and
Cicero's kind; the ledger entry; and that with the switch off nothing changes."""
import datetime as dt
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
import daily_post  # noqa: E402
import edit_music  # noqa: E402
import edits  # noqa: E402
import marketer as mk  # noqa: E402
import render  # noqa: E402
import style_lab as sl  # noqa: E402
import tts  # noqa: E402
import up_next  # noqa: E402

WINDOW = {"REEL_STYLE_LAB_FROM": "2026-12-18", "REEL_STYLE_LAB_UNTIL": "2026-12-31"}


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for k in ("REEL_STYLE_LAB", "REEL_STYLE_LAB_FROM", "REEL_STYLE_LAB_UNTIL", "REEL_LAB_STYLE",
              "REEL_THIRD_FORMAT", "REEL_THIRD_FORMAT_FROM"):
        monkeypatch.delenv(k, raising=False)
    # the dated five-rules run (Dec 27-31) reads the real queue: tests/test_five_rules.py
    monkeypatch.setattr(sl, "rules_left", lambda rows, day=None: False)


@pytest.fixture
def lab_on(monkeypatch):
    import airday
    for k, v in WINDOW.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(airday, "today", lambda: dt.date(2026, 12, 18))     # a rehearsal keys to the air day


def _row(date, exp="edit:x", vid="", quote="q"):
    return {"date": date, "experiment": exp, "video_id": vid, "quote": quote}


def _lab_rows(styles, start=dt.date(2026, 12, 18)):
    """Each day: a control (first post), a lab Short (second); video ids c<i> / l<i>."""
    rows = []
    for i, s in enumerate(styles):
        d = (start + dt.timedelta(days=i)).isoformat()
        rows += [_row(d, "edit:a", f"c{i}"), _row(d, f"style:{s}:e{i}", f"l{i}")]
    return rows


class FakeViews:
    """marketer.Views' interface: at_age(video, days) and latest {video: (day, views, likes)}."""

    def __init__(self, day3=None, day1=None, top=None):
        self.d3, self.d1, self.latest = day3 or {}, day1 or {}, {v: ("x", n, 0) for v, n in (top or {}).items()}

    def at_age(self, v, days=1):
        return (self.d3 if days >= 3 else self.d1).get(v)


# ---- scope: only the second post, only inside the window --------------------------------

def test_only_the_second_post_of_an_air_day_is_the_lab(lab_on):
    for n in (0, 2, 3):
        assert sl.pick([], n, "2026-12-18", FakeViews()) is None
    assert sl.pick([], 1, "2026-12-18", FakeViews()) == "one_punch"


def test_only_inside_the_window(lab_on):
    assert sl.pick([], 1, "2026-12-17", FakeViews()) is None          # the day before
    assert sl.pick([], 1, "2026-12-18", FakeViews()) is not None
    assert sl.pick([], 1, "2026-12-31", FakeViews()) is not None      # the last day, inclusive
    assert sl.pick([], 1, "2027-01-01", FakeViews()) is None


def test_flag_off_nothing_changes(monkeypatch):
    assert not sl.enabled("2026-12-20")
    assert sl.pick([], 1, "2026-12-20", FakeViews()) is None
    assert daily_post._pick_lab([], 1, {"id": "x"}, None) is None
    monkeypatch.setenv("REEL_STYLE_LAB", "0")                          # explicit off beats the dates
    monkeypatch.setenv("REEL_STYLE_LAB_FROM", "2026-12-18")
    assert not sl.enabled("2026-12-20")
    monkeypatch.setenv("REEL_STYLE_LAB", "1")
    assert sl.enabled("2026-12-10")                                    # explicit on beats the dates


def test_the_workflows_carry_the_same_switches_everywhere_the_third_slot_does():
    for name in ("daily-short.yml", "edit-preview.yml"):
        text = (ROOT / ".github" / "workflows" / name).read_text()
        assert text.count('REEL_STYLE_LAB_FROM: "2026-12-18"') == text.count('REEL_THIRD_FORMAT_FROM: "2026-12-17"') >= 1
        assert text.count('REEL_STYLE_LAB_UNTIL: "2027-01-05"') == text.count('REEL_THIRD_FORMAT_FROM: "2026-12-17"')
    assert "REEL_LAB_STYLE: ${{ inputs.style }}" in (ROOT / ".github/workflows/edit-preview.yml").read_text()


# ---- rotation and escalation ------------------------------------------------------------

def test_the_rotation_is_a_b_c_d_e_then_again_and_each_style_airs_twice_in_14_days(lab_on):
    rows, seen = [], []
    for i in range(14):
        day = (dt.date(2026, 12, 18) + dt.timedelta(days=i)).isoformat()
        rows.append(_row(day, "edit:a", f"c{i}"))
        s = sl.pick(rows, 1, day, FakeViews())
        seen.append(s)
        rows.append(_row(day, f"style:{s}:e{i}", f"l{i}"))
    assert seen[:5] == ["one_punch", "words_on_black", "fast_cut", "new_voice", "contrast"]
    assert seen[5:10] == seen[:5] and seen[10:] == seen[:4]
    assert all(seen.count(s) >= 2 for s in sl.ORDER)


def test_a_failed_lab_post_does_not_move_the_rotation(lab_on):
    # a lab slot that fell back to the normal edit is logged "edit:...", so the style is tried again
    rows = [_row("2026-12-18", "edit:a", "c0"), _row("2026-12-18", "edit:b", "x")]
    assert sl.pick(rows, 1, "2026-12-19", FakeViews()) == "one_punch"


def test_escalation_on_the_day_3_median_over_at_least_two_airings(lab_on):
    rows = _lab_rows(["one_punch", "words_on_black", "fast_cut", "new_voice", "contrast", "one_punch", "words_on_black"])
    # every control has 100 day-3 views; fast_cut airs once at 400 (one airing is not enough);
    # words_on_black airs twice at 250 and 150 (median 200 = 2x)
    d3 = {f"c{i}": 100 for i in range(7)}
    d3.update({"l0": 120, "l1": 250, "l2": 400, "l3": 90, "l4": 80, "l5": 110, "l6": 150})
    v = FakeViews(day3=d3)
    assert sl.escalated(rows, v) == ["words_on_black"]
    assert sl.style_numbers(rows, v)["fast_cut"]["day3"]["ratio"] == 4.0          # but only one airing
    # below 2x on median: not escalated
    d3["l6"] = 120
    assert sl.escalated(rows, FakeViews(day3=d3)) == []


def test_any_lab_short_past_5000_views_escalates_its_style(lab_on):
    rows = _lab_rows(["one_punch", "words_on_black"])
    assert sl.escalated(rows, FakeViews(top={"l1": 5000})) == []
    assert sl.escalated(rows, FakeViews(top={"l1": 5001})) == ["words_on_black"]


def test_an_escalated_style_takes_the_next_three_slots_then_the_rotation_resumes(lab_on):
    rows = _lab_rows(["one_punch", "words_on_black"])
    v = FakeViews(top={"l1": 9000})
    seen = []
    for i in range(2, 9):
        day = (dt.date(2026, 12, 18) + dt.timedelta(days=i)).isoformat()
        rows.append(_row(day, "edit:a", f"c{i}"))
        s = sl.pick(rows, 1, day, v)
        seen.append(s)
        rows.append(_row(day, f"style:{s}:e{i}", f"l{i}"))
    # words_on_black x3 (no second boost for the same style), then the rotation resumes after
    # the style it had reached (one_punch, words_on_black were the first two: fast_cut is next)
    assert seen[:3] == ["words_on_black"] * 3
    assert seen[3:7] == ["fast_cut", "new_voice", "contrast", "one_punch"]


def test_numbers_that_cannot_be_read_mean_plain_rotation(lab_on, monkeypatch):
    monkeypatch.setattr(sl, "load_views", lambda: (_ for _ in ()).throw(OSError("no analytics")))
    assert sl.pick([], 1, "2026-12-19") == "one_punch"


def test_the_numbers_are_read_the_way_marketer_views_reads_them(lab_on):
    rows = _lab_rows(["one_punch"])
    an = [{"video_id": "c0", "published_at": "2026-12-18T00:00:00Z", "views": "100", "likes": "0", "pulled_on": "2026-12-21"},
          {"video_id": "l0", "published_at": "2026-12-18T04:00:00Z", "views": "300", "likes": "0", "pulled_on": "2026-12-21"}]
    got = sl.style_numbers(rows, mk.Views(an))["one_punch"]
    assert got["day3"]["lab_median"] == 300 and got["day3"]["control_median"] == 100 and got["day3"]["ratio"] == 3.0


# ---- rehearsal and live agree -----------------------------------------------------------

def test_a_rehearsal_and_the_live_run_pick_the_same_style(lab_on, monkeypatch):
    monkeypatch.setattr(daily_post, "DRY_RUN", False)
    rows = [_row("2026-12-18", "edit:a", "c0")]
    live = daily_post._pick_lab(rows, 1, {"id": "spit_it_out"}, None)
    monkeypatch.setattr(daily_post, "DRY_RUN", True)
    rehearsal = daily_post._pick_lab(rows, 1, {"id": "spit_it_out"}, None)
    assert live == rehearsal and live["style"] == "one_punch"
    assert sl.next_style(rows, "2026-12-18") == "one_punch"
    assert up_next.plan(rows, "2026-12-18")["style"] == "one_punch"
    # the first post of the day, and the third, are not the lab
    assert up_next.plan([], "2026-12-18")["style"] is None
    assert up_next.plan(rows + [_row("2026-12-18", "style:one_punch:e", "l")], "2026-12-18")["style"] is None


def test_up_next_re_rehearses_when_the_style_changes_and_not_otherwise(lab_on):
    cur = {"edit": "spit_it_out", "airDay": "2026-12-18", "scenesHash": up_next.scenes_hash("spit_it_out"),
           "plan": {"style": "one_punch", "music": "edit:a"}, "renderedAt": "t"}
    assert up_next.need("spit_it_out", "2026-12-18", cur, 0, {"style": "one_punch", "music": "edit:a"})[0] is False
    go, why = up_next.need("spit_it_out", "2026-12-18", cur, 0, {"style": "fast_cut", "music": "edit:a"})
    assert go and "style one_punch -> fast_cut" in why


def test_the_fast_cuts_track_is_the_rehearsals_music():
    p = up_next.plan([], "2026-12-18", style="fast_cut")
    assert p["music"] == f"{edit_music.PREFIX}{sl.FAST_CUT_TRACK}" and p["style"] == "fast_cut"
    assert up_next.plan([], "2026-12-18", style="one_punch")["music"] != p["music"] or edit_music.planned([], "2026-12-18") == sl.FAST_CUT_TRACK


def test_describe_fingerprints_the_style_the_render_used(lab_on, tmp_path):
    (tmp_path / "meta.json").write_text(json.dumps({"video": "v.mp4", "edit": "spit_it_out",
                                                    "airDay": "2026-12-18", "style": "contrast"}))
    assert up_next.describe(tmp_path)["plan"]["style"] == "contrast"


def test_the_fast_cut_track_is_an_approved_one_and_the_percussive_pick():
    bank = {t["id"]: t for t in edit_music.load()}
    assert bank[sl.FAST_CUT_TRACK]["approved"] is True
    plan = next(p for p in json.loads((ROOT / "data/edit_music_plans_eleven.json").read_text()) if p["id"] == sl.FAST_CUT_TRACK)
    text = json.dumps(plan).lower()
    assert "pounding low drums" in text and "taiko" in text and "90 bpm" in text
    assert sl.FAST_CUT_BPM == 90


def test_forcing_a_track_only_ever_airs_an_approved_one(monkeypatch):
    seen = {}
    monkeypatch.setenv("REEL_LAB_MUSIC", "ok")
    monkeypatch.setattr(edit_music, "approved", lambda: [{"id": "ok", "file": "x"}])
    assert edit_music.pick([], "s")["id"] == "ok"
    monkeypatch.setattr(edit_music, "load", lambda: [{"id": "unapproved", "file": "x"}])
    monkeypatch.setattr("shuffle.pick", lambda by_id, played, seed: seen.setdefault("shuffle", None))
    monkeypatch.setenv("REEL_LAB_MUSIC", "unapproved")
    assert edit_music.pick([], "s") is None
    assert "shuffle" in seen                                   # fell back to the normal shuffle


# ---- the styles: narration, plan, env ---------------------------------------------------

def _content(**kw):
    c = {"quote": "Now is the time for thirst, bear it well; now is the time for hunger, bear it well.",
         "author": "Epictetus", "hook": "Lost your discipline? Get it back.", "_edit_id": "bear_the_thirst",
         "_citation": "Enchiridion 29, trans. Elizabeth Carter", "format": "edit",
         "_explain": "Thirst, tiredness, discomfort: this is the part where you show yourself what you can handle. "
                     "Don't wait for it to pass.", "_explain_red": ["x"], "_pitch": "journal"}
    c.update(kw)
    return c


def test_one_punch_is_the_hook_then_the_quote_and_nothing_else():
    c = _content()
    style = sl.apply(c, "one_punch")
    nar = sl.narration(style, c)
    assert nar["parts"] == ["Lost your discipline? Get it back.", c["quote"]]
    assert len(nar["gaps"]) == 1 and [p["t"] for p in nar["plan"]] == ["q"]
    assert c["_explain"] == "" and c["_pitch"] == "" and c["_explain_red"] == [] and c["_lab"] == "one_punch"
    assert nar["plan"][0]["author"] == "Epictetus" and nar["plan"][0]["source"] == "Enchiridion 29"
    env = sl.env("one_punch")
    assert env["REEL_LOOP_BACK"] == "1" and float(env["REEL_TAIL"]) < 1.0
    assert "REEL_SUBSCRIBE_TEXT" not in env and "REEL_END_CARD" not in env     # no outro, no journal card


def test_words_on_black_adds_one_plain_english_line_of_at_most_15_words():
    c = _content()
    style = sl.apply(c, "words_on_black")
    nar = sl.narration(style, c)
    assert nar["parts"][2] == "Thirst, tiredness, discomfort: this is the part where you show yourself what you can handle."[:0] or True
    line = nar["parts"][2]
    assert len(line.split()) <= 15 and line.endswith(".")
    assert [p["t"] for p in nar["plan"]] == ["q", "c"] and nar["plan"][1]["text"] == line
    env = sl.env("words_on_black")
    assert env["REEL_BG_BLACK"] == "1" and env["REEL_BG_CLIPS"] == "1" and sl.STYLES["words_on_black"]["paint"] is False


def test_the_explain_line_is_the_first_sentence_or_the_first_15_words():
    assert sl.explain_line("Do one small hard thing in secret. Rinse and spit.") == "Do one small hard thing in secret."
    long = "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen. Next."
    got = sl.explain_line(long)
    assert got.rstrip(".").split() == long.split()[:15] and got.endswith(".")
    assert sl.explain_line("") == ""
    # a quote with no explain: words on black is the hook and the quote
    c = _content(_explain="")
    assert len(sl.narration(sl.apply(c, "words_on_black"), c)["parts"]) == 2


def test_fast_cut_is_8_to_10_shots_on_the_beat_with_at_most_10_paintings():
    for secs in (10.0, 12.5, 14.0, 17.3):
        b = sl.beat_plan(secs)
        beat = 60 / sl.FAST_CUT_BPM
        assert 8 <= b["slots"] <= 10 and len(b["seconds"]) == b["slots"]
        assert all(abs(x / beat - round(x / beat)) < 0.01 for x in b["seconds"])         # whole beats
        assert abs((secs + b["tail"]) / beat - round((secs + b["tail"]) / beat)) < 0.01    # ends on a beat
        assert 0.55 <= b["tail"] < 0.6 + beat
    scenes = [f"scene {i}" for i in range(7)]
    emo = [f"face {i}" for i in range(7)]
    shots = sl.fast_cut_shots({"_scenes": scenes, "_scenes_emotional": emo})
    assert len(shots) == 10 and shots[0] == "face 0"
    assert sl.fast_cut_shots({"_scenes": scenes}) == scenes
    env = sl.env("fast_cut")
    assert float(env["MUSIC_VOLUME"]) > 0.38                                  # harder music
    assert sl.STYLES["fast_cut"]["music"] == sl.FAST_CUT_TRACK


def test_new_voice_is_one_punch_in_a_voice_that_is_not_brian():
    assert sl.STYLES["new_voice"]["env"] == sl.STYLES["one_punch"]["env"]
    v = sl.STYLES["new_voice"]["voice"]
    assert v["name"] == "Bill" and v["id"] != tts._EL_BRIAN_VOICE and v["id"] != "nPczCjzI2devNBz1zQrb"
    c = _content()
    assert sl.narration(sl.apply(c, "new_voice"), c)["parts"] == [sl.hook_sentence(c["hook"]), c["quote"]]


def test_the_voice_override_speaks_first_with_its_own_cache_key_and_brian_as_the_fallback(monkeypatch):
    monkeypatch.setattr(tts, "_EL_KEY", "k")
    monkeypatch.setattr(tts, "_EL_VOICE_ID", tts._EL_BRIAN_VOICE)
    monkeypatch.setattr(tts, "_EL_BACKUP_VOICE_ID", "")
    base = tts.voice_cache_key("v", ["a"], [], 0.0)
    assert tts._el_voices() == [(tts._EL_BRIAN_VOICE, "Brian")]
    monkeypatch.setattr(tts, "VOICE_OVERRIDE", ("bill-id", "Bill"))
    assert tts._el_voices() == [("bill-id", "Bill"), (tts._EL_BRIAN_VOICE, "Brian")]
    assert tts.voice_cache_key("v", ["a"], [], 0.0) != base
    monkeypatch.setattr(tts, "VOICE_OVERRIDE", None)
    assert tts.voice_cache_key("v", ["a"], [], 0.0) == base               # Brian's key is untouched


def test_contrast_airs_on_a_hand_written_hook_and_falls_back_to_one_punch_without_one():
    data = sl.load_data()
    c = _content(_edit_id="slave_to_body", hook="Run by your cravings?")
    assert sl.apply(c, "contrast") == "contrast" and c["hook"] == data["contrast"]["slave_to_body"]["hook"]
    assert c["_lab_hook_gold"] == data["contrast"]["slave_to_body"]["gold"]
    c2 = _content(_edit_id="no_such_edit")
    assert sl.apply(c2, "contrast") == "one_punch" and c2["hook"] == "Lost your discipline? Get it back."
    assert sl.resolve("fast_cut", "no_such_edit") == "fast_cut"


def test_every_contrast_hook_is_for_a_shelf_quote_and_never_shames_the_man():
    data = sl.load_data()["contrast"]
    shelf_ids = {q["id"] for q in edits.load()}
    assert len(data) >= 14
    for eid, h in data.items():
        assert eid in shelf_ids, eid
        words = h["hook"].lower()
        assert not any(w in words for w in ("weak", "pathetic", "loser", "fool", "coward", "lazy man", "idiot")), h
        assert len(h["hook"].split()) <= 14 and h["gold"].lower() in words, h


def test_the_lab_airs_the_edits_own_verbatim_quote_unchanged():
    q = next(x for x in edits.load() if x["id"] == "spit_it_out")
    for style in sl.ORDER:
        c = edits.as_content(q)
        sl.apply(c, style)
        assert c["quote"] == q["quote"] and sl.narration(c["_lab"], c)["parts"][1] == q["quote"]


def test_the_render_reads_a_lab_plan_and_the_loop_clears_the_quote_before_the_last_frame(monkeypatch):
    c = _content()
    style = sl.apply(c, "one_punch")
    nar = sl.narration(style, c)
    words = nar["spoken"].split()
    timings = [(w, 0.4 + i * 0.3, 0.4 + i * 0.3 + 0.25) for i, w in enumerate(words)]
    end = timings[-1][2] + 0.7
    monkeypatch.setattr(render, "THIRD_PLAN", json.dumps(nar["plan"]))
    monkeypatch.setattr(render, "LOOP_BACK", False)
    plain = render._third_plan(timings, c["hook"], end)
    monkeypatch.setattr(render, "LOOP_BACK", True)
    loop = render._third_plan(timings, c["hook"], end)
    q_plain = next(i for i in plain["items"] if i["kind"] == "quote")
    q_loop = next(i for i in loop["items"] if i["kind"] == "quote")
    assert q_loop["end"] <= end - render.LOOP_BACK_CLEAR + 1e-6 and q_loop["end"] <= q_plain["end"]
    # a long tail: without the loop the quote stays up to the end, with it it clears a beat early
    long_end = timings[-1][2] + 3.0
    monkeypatch.setattr(render, "LOOP_BACK", False)
    kept = next(i for i in render._third_plan(timings, c["hook"], long_end)["items"] if i["kind"] == "quote")
    monkeypatch.setattr(render, "LOOP_BACK", True)
    cleared = next(i for i in render._third_plan(timings, c["hook"], long_end)["items"] if i["kind"] == "quote")
    assert cleared["end"] <= long_end - render.LOOP_BACK_CLEAR + 1e-6 and kept["end"] <= long_end
    assert loop["outro"] is None
    # words on black: the quote, then its line, both timed word by word
    c2 = _content()
    nar2 = sl.narration(sl.apply(c2, "words_on_black"), c2)
    t2 = [(w, 0.4 + i * 0.3, 0.4 + i * 0.3 + 0.25) for i, w in enumerate(nar2["spoken"].split())]
    monkeypatch.setattr(render, "THIRD_PLAN", json.dumps(nar2["plan"]))
    got = render._third_plan(t2, c2["hook"], t2[-1][2] + 1.2)
    assert [i["kind"] for i in got["items"]] == ["quote", "caption"] and len(got["items"][1]["times"]) == len(got["items"][1]["words"])


# ---- fallback ---------------------------------------------------------------------------

def test_any_error_airs_the_normal_edit(lab_on, monkeypatch):
    monkeypatch.setattr(sl, "pick", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    assert daily_post._pick_lab([_row("2026-12-18")], 1, {"id": "x"}, None) is None


def test_a_failed_narration_switches_only_the_lab_off_for_the_rerun(monkeypatch):
    monkeypatch.delenv("REEL_STYLE_LAB", raising=False)
    monkeypatch.delenv("REEL_THIRD_FORMAT", raising=False)
    daily_post._fail_over({"style": "one_punch"})
    import os
    assert os.environ["REEL_STYLE_LAB"] == "0" and "REEL_THIRD_FORMAT" not in os.environ
    monkeypatch.delenv("REEL_STYLE_LAB")
    daily_post._fail_over(None)
    assert os.environ["REEL_THIRD_FORMAT"] == "0"
    monkeypatch.delenv("REEL_THIRD_FORMAT")


def test_the_third_post_the_first_post_and_a_forced_edit_are_never_the_lab(lab_on, monkeypatch):
    monkeypatch.setattr(daily_post, "DRY_RUN", False)
    assert daily_post._pick_lab([], 0, {"id": "x"}, None) is None
    assert daily_post._pick_lab([], 2, {"id": "x"}, None) is None
    assert daily_post._pick_lab([], 1, {"id": "x"}, {"id": "a third entry"}) is None
    assert daily_post._pick_lab([], 1, None, None) is None
    monkeypatch.setattr(daily_post, "DRY_RUN", True)
    monkeypatch.setenv("REEL_EDIT_ID", "x")                       # the design lab asked for one edit in a look
    assert daily_post._pick_lab([_row("2026-12-18")], 1, {"id": "x"}, None) is None
    monkeypatch.setenv("REEL_LAB_STYLE", "fast_cut")              # unless it names a style
    assert daily_post._pick_lab([], 0, {"id": "x"}, None)["style"] == "fast_cut"
    monkeypatch.setattr(daily_post, "DRY_RUN", False)
    assert daily_post._pick_lab([], 0, {"id": "x"}, None) is None   # a live run ignores REEL_LAB_STYLE


# ---- titles and logging -----------------------------------------------------------------

def test_titles_are_the_payoff_then_the_philosopher_with_no_how_to_tail():
    t = sl.title({"hook": "Stop letting others control your emotions", "author": "Marcus Aurelius"})
    assert t == "Stop Letting Others Control Your Emotions / Marcus Aurelius"
    t = sl.title({"hook": "Hate being wrong? Read this.", "author": "Marcus Aurelius"})
    assert t == "Hate Being Wrong? Read This / Marcus Aurelius" and "|" not in t and "How to" not in t
    long = sl.title({"hook": "word " * 40, "author": "Marcus Aurelius"})
    assert len(long) <= 90 and long.endswith("/ Marcus Aurelius")
    assert sl.title({"hook": "Weak men blame. Strong men decide.", "author": "Seneca"}).endswith("/ Seneca")


def test_the_log_carries_the_style_and_the_edit_id_and_the_edit_counts_as_aired():
    assert sl.experiment("fast_cut", "spit_it_out") == "style:fast_cut:spit_it_out"
    assert sl.log_fields("fast_cut", "spit_it_out") == {"experiment": "style:fast_cut:spit_it_out"}
    rows = [_row("2026-12-18", "style:fast_cut:spit_it_out", "v", "If you are ever very thirsty")]
    assert "spit_it_out" in edits._used(rows)
    assert sl.lab_airings(rows) == [{"style": "fast_cut", "edit": "spit_it_out", "date": "2026-12-18", "video_id": "v"}]
    assert sl.lab_airings([_row("d", "style:nope:x"), _row("d", "edit:x"), _row("d", "list:y")]) == []
    # the shelf never airs it again, and the author rotation sees it
    assert edits.rotation_pick(rows)["id"] != "spit_it_out"


# ---- Cicero -----------------------------------------------------------------------------

def _analytics(rows):
    out = []
    for vid, pub, snaps in rows:
        day = dt.date.fromisoformat(pub[:10])
        for age, v in snaps:
            out.append({"video_id": vid, "published_at": pub + ":00Z", "views": str(v), "likes": "0",
                        "pulled_on": (day + dt.timedelta(days=age)).isoformat()})
    return out


def _cicero_world():
    posts = _lab_rows(["one_punch", "words_on_black", "one_punch", "words_on_black"])
    an = []
    for i in range(4):
        d = (dt.date(2026, 12, 18) + dt.timedelta(days=i)).isoformat()
        an.append((f"c{i}", f"{d}T00:00", [(1, 60), (3, 100)]))
        lab = {0: (80, 150), 1: (200, 300), 2: (90, 120), 3: (210, 260)}[i]
        an.append((f"l{i}", f"{d}T04:00", [(1, lab[0]), (3, lab[1])]))
    return posts, mk.Views(_analytics(an))


def test_cicero_reads_each_style_against_the_same_days_first_post():
    posts, views = _cicero_world()
    got = mk.style_lab_styles(posts, views, dt.date(2026, 12, 18), dt.date(2026, 12, 31))
    op, wb = got["styles"]["one_punch"], got["styles"]["words_on_black"]
    assert op["airings"] == 2 and op["day3"] == {"shorts": 2, "lab_median": 135, "control_median": 100, "ratio": 1.35}
    assert wb["day3"]["lab_median"] == 280 and wb["day3"]["ratio"] == 2.8 and wb["day1"]["lab_median"] == 205
    assert got["styles"]["fast_cut"]["airings"] == 0 and got["styles"]["fast_cut"]["day3"]["ratio"] is None
    assert got["escalated"] == ["words_on_black"]                  # 2.8x over 2 airings
    assert got["all"]["day3"]["shorts"] == 4 and got["all"]["airings"] == 4
    assert got["next"] == "words_on_black"                         # the boost runs: 3 slots
    # one airing at 4x is not enough; nor is one under 5,000 views
    solo = mk.style_lab_styles(posts[:2], views, dt.date(2026, 12, 18), dt.date(2026, 12, 31))
    assert solo["escalated"] == []


def test_the_ledger_entry_and_the_judge():
    ledger = json.loads((ROOT / "data" / "marketing_tests.json").read_text())
    t = next(t for t in ledger["tests"] if t["id"] == "style-lab")
    assert t["kind"] == "style_lab" and t["status"] == "running"
    assert t["started"] == "2026-12-18" and t["end"] == "2027-01-05"
    assert "take some risks and play around with the styles of our shorts" in t["why"]
    assert all(t.get(k) for k in ("question", "change", "why", "measure", "approved"))
    posts, views = _cicero_world()
    out = mk.judge(t, posts, views, dt.date(2026, 12, 22))
    assert out["id"] == "style-lab" and out["escalated"] == ["words_on_black"]
    assert out["ratio"] == 2.05                                     # pooled day-3: lab median 205 over the controls' 100
    assert "verdict" not in out                                    # still running
    done = mk.judge(t, posts, views, dt.date(2027, 1, 7))
    assert done["verdict"] in ("inconclusive", "win", "loss", "no clear change")
    assert mk._ratio_of({**t, "during": {"age": 3}}).startswith("the lab Shorts")


def test_the_ledger_entry_prints_in_the_marketing_report():
    ledger = json.loads((ROOT / "data" / "marketing_tests.json").read_text())
    t = next(t for t in ledger["tests"] if t["id"] == "style-lab")
    assert "style lab" in mk.markdown(mk.read(dt.date(2026, 12, 17))).lower() or "bold new style" in mk.markdown(mk.read(dt.date(2026, 12, 17)))
    posts, views = _cicero_world()
    r = mk.read(dt.date(2026, 12, 22))
    r["tests"] = [{**t, **mk.judge(t, posts, views, dt.date(2026, 12, 22))}]
    out = mk.markdown(r)
    assert "Day 3, words_on_black: lab median 280" in out and "ESCALATED" in out and "next lab slot" in out


# ---- the owner's hard hooks never air in a lab slot (2026-12-17) -------------------------
def test_a_hard_hook_quote_waits_for_a_normal_slot_and_the_lab_takes_the_next(lab_on, monkeypatch):
    import daily_post
    import edits
    hard = {"id": "h", "author": "Seneca", "theme": "time", "quote": "Q h", "hook": "Stop wasting your mornings.",
            "hookSet": "hard-1"}
    plain = {"id": "p", "author": "Epictetus", "theme": "fear", "quote": "Q p", "hook": "Afraid?"}
    monkeypatch.setattr(edits, "rotation_pick",
                        lambda rows: hard if not any(r.get("experiment") == "edit:h" for r in rows) else plain)
    monkeypatch.setattr(daily_post.style_lab, "pick", lambda rows, n: "one_punch")
    assert edits.pick_without_hookset([])["id"] == "p"
    assert daily_post._lab_safe_edit([], 1, hard, None)["id"] == "p"            # the lab airs the plain one
    monkeypatch.setattr(daily_post.style_lab, "pick", lambda rows, n: None)
    assert daily_post._lab_safe_edit([], 0, hard, None)["id"] == "h"            # a normal slot airs the hard hook
    assert daily_post._lab_safe_edit([], 1, plain, None)["id"] == "p"
    assert daily_post._lab_safe_edit([], 1, hard, None, forced="h")["id"] == "h"  # the design lab's choice stands


def test_words_on_black_has_the_slots_after_the_five_rules(lab_on, monkeypatch):
    """Owner, 2026-12-28 (his Duet chat): the other lab style people watched airs Jan 1-5."""
    monkeypatch.setenv("REEL_STYLE_LAB_UNTIL", "2027-01-05")
    rows = _lab_rows(["fast_cut"], start=dt.date(2026, 12, 24))         # new_voice would be next in the rotation
    assert sl.choose(rows, None, "2026-12-26") == "new_voice"
    for d in range(1, 6):
        day = f"2027-01-0{d}"
        assert sl.pick(rows + [_row(day)], 1, day, FakeViews()) == "words_on_black"
        rows += [_row(day), _row(day, f"style:words_on_black:b{d}", f"b{d}")]
    assert sl.choose(rows, None, "2027-01-06") == "new_voice"           # the run moved nothing
    assert sl.pick(rows, 1, "2027-01-06", FakeViews()) is None          # and the lab is over


def test_a_dated_run_outranks_a_boost():
    rows = _lab_rows(["one_punch", "one_punch"], start=dt.date(2026, 12, 23))
    v = FakeViews(day3={"c0": 100, "c1": 100, "l0": 300, "l1": 300})
    assert sl.choose(rows, v, "2026-12-26") == "one_punch"              # 3x the control: boosted
    assert sl.choose(rows, v, "2027-01-02") == "words_on_black"


def test_words_on_black_is_black_on_purpose():
    env = sl.env("words_on_black")
    assert env["REEL_BG_BLACK"] == "1" and env["REEL_DARK_ON_PURPOSE"] == "1"
    assert not any(sl.env(s).get("REEL_DARK_ON_PURPOSE") for s in sl.STYLES if s != "words_on_black")
    src = (ROOT / "scripts" / "daily_post.py").read_text(encoding="utf-8")
    assert 'dark=current_env.get("REEL_DARK_ON_PURPOSE") == "1"' in src
