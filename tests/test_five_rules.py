"""FIVE RULES (2026-12-26): the style lab's sixth style. "5 rules ..." lists air in the day's
SECOND slot from Dec 27 to 31, five plain rules, each followed by the verbatim quote behind it.

Why it exists: June's five "5 Rules ..." Shorts kept 54% of the people the feed showed them to
(40% for the others of the same days) and hold the two highest view counts of the channel."""
import datetime as dt
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
import daily_post  # noqa: E402
import edit_type  # noqa: E402
import edits  # noqa: E402
import render  # noqa: E402
import shelf  # noqa: E402
import style_lab as sl  # noqa: E402
import third_slot as ts  # noqa: E402
import tts  # noqa: E402
import up_next  # noqa: E402

BANK = ts.load()
RULES = [e for e in BANK if e["kind"] == ts.RULES]
NEW_YEAR = next(e for e in RULES if e.get("air_day"))
FREE = [e for e in RULES if not e.get("air_day")]
FIRST = FREE[0]


@pytest.fixture(autouse=True)
def _switches(monkeypatch):
    for k in ("REEL_STYLE_LAB", "REEL_LAB_STYLE", "REEL_THIRD_FORMAT", "REEL_THIRD_ID", "REEL_EDIT_ID"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("REEL_STYLE_LAB_FROM", "2026-12-18")
    monkeypatch.setenv("REEL_STYLE_LAB_UNTIL", "2027-01-05")
    monkeypatch.setenv("REEL_THIRD_FORMAT_FROM", "2026-12-17")
    monkeypatch.setattr(sl, "load_views", lambda: None)


def _on(monkeypatch, day):
    import airday
    monkeypatch.setattr(airday, "today", lambda: dt.date.fromisoformat(day))


def _aired(e, day):
    return {"date": day, "experiment": ts.experiment(e), "quote": ts.log_fields(e)["quote"], "video_id": e["id"]}


def _control(day):
    return {"date": day, "experiment": "edit:x", "quote": "q", "video_id": f"c{day}"}


def _timings(entry, outro=True):
    n, out, t = ts.narration(entry), [], 0.0
    for i, p in enumerate(n["parts"] + ([tts.SUBSCRIBE_TEXT] if outro else [])):
        for w in p.split():
            out.append((w, round(t, 3), round(t + 0.35, 3)))
            t += 0.4
        t += (n["gaps"] + [0.35])[i] if i < len(n["gaps"]) + 1 else 0
    return out, t


# ---- the entries -----------------------------------------------------------------------

@pytest.mark.parametrize("e", RULES, ids=[e["id"] for e in RULES])
def test_every_entry_passes_the_shelf_quotes_and_citations_included(e, monkeypatch):
    # third_problems checks each quote word for word against its source, and its citation; the aired
    # log is left out, because an entry that has aired is in it
    assert shelf.third_problems(e, [b for b in BANK if b["id"] != e["id"]], []) == []
    n = ts.narration(e)
    assert len(n["parts"]) == 11 and len(n["gaps"]) == 10
    assert len(n["spoken"].split()) <= shelf.RULES_SPOKEN_MAX
    assert not any(w in e["hook"].lower() for w in ("seneca", "marcus", "stoic"))    # it promises the viewer something


def test_the_shelf_refuses_a_broken_five_rules_entry():
    def bad(**kw):
        return " / ".join(shelf.third_problems({**FIRST, "id": "a_new_one", **kw}, [], []))
    assert "exactly 5" in bad(items=FIRST["items"][:3])
    assert "starts with '5 rules'" in bad(hook="Seneca's best rules")
    assert "exactly 6 shots" in bad(scenes=FIRST["scenes"] + ["{man} walking home on a wet stone road, dusk light"])
    fake = [dict(FIRST["items"][0], quote="Bad luck never lasts, my friend.")] + FIRST["items"][1:]
    assert "not word for word" in bad(items=fake)
    moved = [dict(FIRST["items"][0], citation="Moral Letters 14, trans. Richard M. Gummere")] + FIRST["items"][1:]
    assert "citation: WRONG" in bad(items=moved)
    assert "air_day" in bad(air_day="tomorrow")
    a_list = next(e for e in BANK if e["kind"] == "list")
    assert any("air_day" in p for p in shelf.third_problems({**a_list, "id": "another", "air_day": "2026-12-31"}, [], []))


# ---- when it airs ----------------------------------------------------------------------

def test_the_run_takes_the_second_slot_from_dec_27_to_31_only(monkeypatch):
    for day, want in (("2026-12-26", False), ("2026-12-27", True), ("2026-12-31", True), ("2027-01-01", False)):
        _on(monkeypatch, day)
        assert (ts.pick_rules([_control(day)], 1) is not None) is want, day
        assert ts.pick_rules([], 0) is None and ts.pick_rules([_control(day)] * 2, 2) is None     # never the first or third post


def test_five_days_air_five_different_entries_and_new_year_gets_its_own_day(monkeypatch):
    rows, got = [], []
    for d in range(27, 32):
        day = f"2026-12-{d}"
        _on(monkeypatch, day)
        rows.append(_control(day))
        e = ts.pick_rules(rows, 1)
        assert ts.next_id(rows, day) == e["id"]            # the rehearsal and the live run agree
        assert (e["id"] == NEW_YEAR["id"]) == (day == NEW_YEAR["air_day"])
        got.append(e["id"])
        rows.append(_aired(e, day))
    assert len(set(got)) == 5
    # nothing left to air: the lab goes back to its rotation, never a repeat
    _on(monkeypatch, "2026-12-31")
    monkeypatch.setattr(ts, "load", lambda: [e for e in BANK if e["id"] in got])      # the queue as it stood then
    assert ts.rules_entry(rows) is None and sl.choose(rows, None, "2026-12-31") in sl.ORDER


def test_the_rotation_and_the_third_slot_wait_for_the_run_untouched(monkeypatch):
    rows = []
    for d, s in ((25, "one_punch"), (26, "words_on_black")):
        rows += [_control(f"2026-12-{d}"), {"date": f"2026-12-{d}", "experiment": f"style:{s}:e{d}", "video_id": f"l{d}"}]
    rows += [{"date": "2026-12-26", "experiment": "story3:alexander_and_the_cup", "video_id": "t"}]
    before = ts.wanted_kind(rows, "2026-12-26")
    for d, e in zip(range(27, 32), RULES):
        rows += [_control(f"2026-12-{d}"), _aired(e, f"2026-12-{d}")]
    assert sl.choose(rows, None, "2027-01-06") == "fast_cut"           # what was due after words_on_black
    assert ts.wanted_kind(rows, "2026-12-26") == before == "list"                    # lists and stories still alternate
    assert all(e["kind"] in ts.KINDS for e in ts.candidates(rows))     # and the third slot never airs one


class _Views:
    latest: dict = {}

    def __init__(self, day3):
        self.d3 = day3

    def at_age(self, v, days=1):
        return self.d3.get(v)


def test_its_numbers_can_win_it_three_more_slots(monkeypatch):
    rows, day3 = [], {}
    for d, e in zip((27, 28), FREE):
        rows += [_control(f"2026-12-{d}"), _aired(e, f"2026-12-{d}")]
        day3.update({f"c2026-12-{d}": 100, e["id"]: 260})
    v = _Views(day3)
    assert sl.escalated(rows, v) == [sl.RULES_STYLE]
    assert sl.style_numbers(rows, v)[sl.RULES_STYLE]["day3"]["ratio"] == 2.6
    assert sl.choose(rows, v, "2027-01-06") == sl.RULES_STYLE          # past the run, on its numbers
    monkeypatch.setattr(sl, "rules_left", lambda rows, day=None: False)
    assert sl.choose(rows, v, "2027-01-06") in sl.ORDER                # but never without an entry to air


# ---- what is said and shown --------------------------------------------------------------

def test_the_plain_rule_comes_first_then_the_quote_behind_it():
    n = ts.narration(FIRST)
    assert n["parts"][0] == "5 rules that make you hard to break."
    assert n["parts"][1] == "One. Expect bad luck to change." and n["parts"][2] == "Even bad fortune is fickle."
    assert [p["t"] for p in n["plan"]] == ["r", "q"] * 5 and n["plan"][0]["red"] == "bad luck"
    assert [p["lead"] for p in n["plan"] if p["t"] == "r"] == ["One.", "Two.", "Three.", "Four.", "Five."]
    assert n["plan"][5]["source"] == "Of Providence 2" and all(p["n"] for p in n["plan"])


@pytest.mark.parametrize("e", RULES, ids=[e["id"] for e in RULES])
def test_the_render_puts_a_number_over_each_rule_and_its_quote(monkeypatch, e):
    timings, end = _timings(e)
    monkeypatch.setattr(render, "THIRD_PLAN", json.dumps(ts.narration(e)["plan"]))
    monkeypatch.setattr(render, "SUBSCRIBE_TEXT", tts.SUBSCRIBE_TEXT)
    plan = render._third_plan(timings, e["hook"], end + 0.4)
    assert plan and plan["outro"]
    nums = sorted((i for i in plan["items"] if i["kind"] == "numeral"), key=lambda i: i["text"])
    body = [i for i in plan["items"] if i["kind"] != "numeral"]
    assert [i["text"] for i in nums] == list("12345") and [i["kind"] for i in body] == ["rule", "quote"] * 5
    for k, num in enumerate(nums):
        rule, quote = body[2 * k], body[2 * k + 1]
        assert num["start"] < rule["times"][0][0] and num["end"] >= quote["times"][-1][1]
        assert rule["start"] <= num["start"] + 0.01 and rule["times"][-1][0] < rule["end"] <= quote["times"][0][0] - 0.15
    ev = "\n".join(edit_type.third_events(plan["items"]))
    assert all(i["author"].upper() in ev for i in e["items"])
    # every rule is set in the hook's poster type, big, inside the frame and under its numeral
    for i, red in zip(e["items"], e["rule_red"]):
        b = edit_type.layout_rule(i["line"], red)
        assert b.fs >= edit_type.HOOK_FS_MIN and len(b.lines) <= 3 and any(b.emph)
        assert b.top >= edit_type.NUMERAL_BASE + 40 and b.bottom <= edit_type.TEXT_BOTTOM
        assert not any(b.emph[ln[-1]] and b.emph[ln[-1] + 1] for ln in b.lines[:-1]), i["line"]     # red words stay together
        assert "".join(w for w in i["line"].upper().split()[0]) in ev


@pytest.mark.parametrize("e", RULES, ids=[e["id"] for e in RULES])
def test_the_picture_changes_on_every_number_and_every_quote(e):
    timings, end = _timings(e)
    cuts = ts.rule_cuts(timings, e, end + 0.4)
    shots = ts.rule_shots(ts.as_content(e))
    assert len(shots) == 11 and len(set(shots)) == 11 and shots[0] == e["scenes_emotional"][0]
    assert shots[1:3] == [e["scenes_emotional"][1], e["scenes"][1]]
    assert len(cuts) == len(shots) + 1 and sum(cuts) == pytest.approx(end + 0.4, abs=0.02)
    edges = [sum(cuts[:k]) for k in range(1, 12)]
    words = {t for w, t, _ in timings if w in ("One.", "Two.", "Three.", "Four.", "Five.")}
    assert all(any(abs(t - ts.RULE_CUT_LEAD - x) < 0.02 for x in edges) for t in words)       # with the number
    assert max(cuts[:-1]) < 7.5                                                  # no picture outstays its line


def test_cuts_fall_back_to_even_ones_when_the_words_are_elsewhere():
    timings, end = _timings(FIRST)
    assert ts.rule_cuts(timings[3:], FIRST, end) is None and ts.rule_cuts([], FIRST, end) is None
    no_outro, end = _timings(FIRST, outro=False)
    assert len(ts.rule_cuts(no_outro, FIRST, end + 1.0)) == 12                   # it still closes on the hook's picture


def test_the_painter_gets_eleven_pictures_twelve_slots_and_a_loop(monkeypatch):
    monkeypatch.setenv("REEL_EDIT_LOOK", "painted")
    monkeypatch.setenv("REEL_EMOTION", "1")
    content, (timings, end) = ts.as_content(FIRST), _timings(FIRST)
    content["_cuts"] = ts.rule_cuts(timings, FIRST, end + 0.4)
    pack = {}
    daily_post._paint_edit(pack, content, "edit", [], 6, seconds=end)
    assert pack["REEL_BG_CLIPS"] == "12" and len(pack["REEL_BG_SECONDS"].split(",")) == 12
    assert pack["REEL_PAINT_SCENE"] == pack["REEL_PAINT_SCENE11"] == FIRST["scenes_emotional"][0]
    assert pack["REEL_PAINT_REUSE11"] == "0"                                     # the last frame is the first picture
    assert [k for k in pack if k.startswith("REEL_PAINT_REUSE")] == ["REEL_PAINT_REUSE11"]
    monkeypatch.setenv("REEL_BG_SECONDS", pack["REEL_BG_SECONDS"])
    assert render._segment_durations(end + 0.4, 12) == pytest.approx(content["_cuts"], abs=0.02)
    # a list keeps its own even, capped rhythm
    a_list = next(e for e in BANK if e["kind"] == "list")
    pack = {}
    daily_post._paint_edit(pack, ts.as_content(a_list), "edit", [], 6, seconds=48.0)
    assert "REEL_BG_SECONDS" not in pack and int(pack["REEL_BG_CLIPS"]) <= 10


def test_a_painting_that_cannot_be_made_borrows_another_never_stock(monkeypatch, tmp_path):
    """2026-12-26: the day's free paint ran out at the eighth of eleven pictures and three
    stock clips aired in a painted Short (the first rehearsal)."""
    import painter
    monkeypatch.setenv("REEL_EDIT_LOOK", "painted")
    monkeypatch.setenv("REEL_EMOTION", "1")
    pack, chosen = {}, {}
    daily_post._paint_edit(pack, ts.as_content(FIRST), "edit", [], 6, seconds=36.0)
    assert pack["REEL_PAINT_BORROW"] == "1"
    for k, v in pack.items():
        monkeypatch.setenv(k, str(v))
    monkeypatch.setattr(painter, "_CHOSEN", chosen)
    asked = []

    def still(prompt, seed, scene=""):
        asked.append(prompt)
        return chosen.get((prompt, seed))
    monkeypatch.setattr(painter, "painted_still", still)
    monkeypatch.setattr(painter, "prepare_still", lambda src, out: {"luma": (30, 36), "from": str(src)} if src else None)
    for i in range(8):
        scene, seed, prompt, _, _ = painter._slot_request(i, "")
        chosen[(prompt, seed)] = {"path": str(tmp_path / f"{i}.png"), "seed_used": seed, "model": "m", "neurons": 0}
    asked.clear()
    got = painter._borrowed(9, "")
    assert got["path"].endswith("7.png") and asked == []                 # the nearest one, nothing newly asked for
    monkeypatch.setattr(painter, "_CHOSEN", {})
    assert painter._borrowed(9, "") is None                              # nothing painted: the stock chain as before
    monkeypatch.setattr(painter, "_CHOSEN", chosen)
    monkeypatch.delenv("REEL_PAINT_BORROW")
    assert painter._borrowed(9, "") is None


def test_the_description_gives_each_rule_its_quote_and_source():
    content = ts.as_content(FIRST)
    text = ts.description(content)
    assert "1. Expect bad luck to change.\n“Even bad fortune is fickle.”\n— Seneca, Moral Letters 13" in text
    assert "5. Look for what it opens." in text and text.count("— Seneca") == 5


# ---- the log, the rehearsal, the fallback --------------------------------------------------

def test_it_is_logged_as_a_lab_style_and_its_quotes_are_spent():
    f = ts.log_fields(FIRST)
    assert f["experiment"] == f"style:five_rules:{FIRST['id']}" and f["content_format"] == "rules"
    row = _aired(FIRST, "2026-12-27")
    assert sl.lab_airings([row]) == [{"style": "five_rules", "edit": FIRST["id"], "date": "2026-12-27", "video_id": FIRST["id"]}]
    seen = edits._aired_quotes([row])
    assert all(edits._already_aired({"quote": i["quote"]}, seen) for i in FIRST["items"])


def test_the_live_run_picks_it_as_the_days_second_post_and_the_lab_stands_aside(monkeypatch):
    monkeypatch.setattr(daily_post, "DRY_RUN", False)
    _on(monkeypatch, "2026-12-27")
    rows = [_control("2026-12-27")]
    got = daily_post._pick_third(rows, 1)
    assert got and got["id"] == FIRST["id"]
    assert daily_post._pick_lab(rows, 1, None, got) is None
    # an entry that breaks a rule on the day: the slot airs a rotation style on a normal edit
    monkeypatch.setattr(shelf, "third_problems", lambda *a, **k: ["broken"])
    assert daily_post._pick_third(rows, 1) is None
    lab = daily_post._pick_lab(rows, 1, edits.load()[0], None)
    assert lab and lab["asked"] in sl.ORDER


def test_a_failed_narration_switches_both_doors_off(monkeypatch):
    monkeypatch.setenv("REEL_STYLE_LAB", "")
    monkeypatch.setenv("REEL_THIRD_FORMAT", "")
    daily_post._fail_over(None, FIRST)
    _on(monkeypatch, "2026-12-27")
    rows = [_control("2026-12-27")]
    assert daily_post._pick_third(rows, 1) is None and daily_post._pick_lab(rows, 1, edits.load()[0], None) is None


def test_the_rehearsal_plan_names_the_style_so_it_is_never_rendered_twice(monkeypatch):
    rows = [_control("2026-12-27")]
    _on(monkeypatch, "2026-12-27")
    plan = up_next.plan(rows, "2026-12-27")
    assert plan["style"] == "five_rules" and up_next.plan(rows, "2026-12-27", style="five_rules") == plan
    assert up_next.scenes_hash(FIRST["id"])
    src = (ROOT / "scripts" / "daily_post.py").read_text(encoding="utf-8")
    assert '"style": lab["style"] if lab else style_lab.RULES_STYLE if' in src      # the render's own meta says so too


def test_the_ledger_says_what_airs_and_why_the_dates_moved():
    t = {x["id"]: x for x in json.loads((ROOT / "data/marketing_tests.json").read_text(encoding="utf-8"))["tests"]}["style-lab"]
    assert "five_rules" in t["change"] and "outage" in t["extended"]
