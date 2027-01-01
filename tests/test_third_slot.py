"""The day's THIRD Short airs a short list or a one-minute true story
(decisions 2026-12-16, change 1; src/third_slot.py, data/third_slot.json).

Pinned here: the two new sources and their citations (a verbatim line is
accepted with its right citation, an altered word or a wrong chapter is not),
the queue's rules, the routing (only the third post, only when switched on,
list and story alternating, no repeats, the normal edit when the queue is empty
or an entry is bad), that a rehearsal and the live run pick the same entry, the
narration and its listen-check script for each kind, the render's reading of the
narration, and that with the switch off nothing changes."""
import copy
import datetime as dt
import json
import shutil
import subprocess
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
import third_slot  # noqa: E402
import tts  # noqa: E402
import up_next  # noqa: E402
import validate_quotes as vq  # noqa: E402

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is not installed")

BANK = third_slot.load()
LIST = next(e for e in BANK if e["kind"] == "list")
STORY = next(e for e in BANK if e["kind"] == "story")


def _on(monkeypatch):
    monkeypatch.setenv("REEL_THIRD_FORMAT", "1")


def _off(monkeypatch):
    for k in ("REEL_THIRD_FORMAT", "REEL_THIRD_FORMAT_FROM", "REEL_THIRD_ID", "REEL_EDIT_ID", "DRY_RUN", "REEL_TODAY"):
        monkeypatch.delenv(k, raising=False)


def _row(day, exp="", quote="x"):
    return {"date": day, "experiment": exp, "quote": quote}


# ---- the two sources and their citations ---------------------------------------------------
DIOGENES = "Strike, for you will not find any stick hard enough to drive me away as long as you continue to speak."
DL_CITE = "Lives of the Philosophers 6.2 (Diogenes), trans. C. D. Yonge"
SUN = "You can stand a little on one side, and not keep the sun off me."
PL_CITE = "Life of Alexander 14, trans. Aubrey Stewart"


def test_the_sources_are_saved_without_the_gutenberg_wrapper():
    for name in ("diogenes_laertius_yonge.txt", "plutarch_alexander_stewart.txt"):
        t = (ROOT / "data" / "sources" / name).read_text(encoding="utf-8")
        assert "PROJECT GUTENBERG" not in t.upper() and "Footnote" not in t and len(t) > 100_000
    assert "LIFE OF DIOGENES." in (ROOT / "data/sources/diogenes_laertius_yonge.txt").read_text(encoding="utf-8")
    assert "LIFE OF ALEXANDER." in (ROOT / "data/sources/plutarch_alexander_stewart.txt").read_text(encoding="utf-8")


def test_a_verbatim_line_is_accepted_with_its_right_citation():
    assert vq.check_cited(SUN, "Diogenes of Sinope", PL_CITE) == "ok"
    assert vq.check_citation(SUN, "Diogenes of Sinope", PL_CITE) == "ok"
    assert vq.check_cited(DIOGENES, "Diogenes of Sinope", DL_CITE) == "ok"
    assert vq.check_citation(DIOGENES, "Diogenes of Sinope", DL_CITE) == "ok"
    # the source authors themselves are registered too (as works, apart from the edit authors)
    assert vq.check(SUN, "Plutarch", work=True) == "ok" and vq.check(DIOGENES, "Diogenes Laertius", work=True) == "ok"
    assert vq.source_location(SUN, "Plutarch") == "14"
    assert vq.source_location(DIOGENES, "Diogenes Laertius") == "6.2 (Diogenes)"


def test_an_altered_word_is_rejected():
    assert vq.check_cited(SUN.replace("stand", "step"), "Diogenes of Sinope", PL_CITE) == "MISSING"
    assert vq.check_cited(DIOGENES.replace("stick", "staff"), "Diogenes of Sinope", DL_CITE) == "MISSING"


def test_a_wrong_chapter_book_or_life_is_rejected():
    assert vq.check_citation(SUN, "Diogenes of Sinope", "Life of Alexander 15, trans. Aubrey Stewart").startswith("WRONG")
    assert vq.check_citation(DIOGENES, "Diogenes of Sinope",
                             "Lives of the Philosophers 6.3 (Diogenes), trans. C. D. Yonge").startswith("WRONG")
    assert vq.check_citation(DIOGENES, "Diogenes of Sinope",
                             "Lives of the Philosophers 7.2 (Diogenes), trans. C. D. Yonge").startswith("WRONG")
    assert vq.check_citation(DIOGENES, "Diogenes of Sinope",
                             "Lives of the Philosophers 6.2 (Zeno), trans. C. D. Yonge").startswith("WRONG")


def test_the_citation_patterns_are_registered_in_the_shelf():
    assert shelf.CITATION["Plutarch"].match(PL_CITE)
    assert shelf.CITATION["Diogenes Laertius"].match(DL_CITE)
    assert not shelf.CITATION["Plutarch"].match("Life of Alexander 14")
    assert not shelf.CITATION["Diogenes Laertius"].match("Lives of the Philosophers 6.2, trans. C. D. Yonge")
    # the edits' own authors do not change: Plutarch cannot join the edit shelf
    assert "Plutarch" not in shelf.AUTHORS and "Diogenes Laertius" not in shelf.AUTHORS


def test_the_existing_audit_is_unchanged():
    # the old story bank quotes "Diogenes Laertius" from other translations: still unverifiable, not MISSING
    assert vq.check("He did not mind being called the ass", "Diogenes Laertius").startswith("unverifiable")
    assert vq.corpus("Plutarch") is None and vq.corpus("Seneca") is not None
    assert all(vq.check(q["quote"], q["author"]) == "ok" for q in edits.load())


# ---- the queue's rules ---------------------------------------------------------------------
def _why(entry, **change):
    e = copy.deepcopy(entry)
    for k, v in change.items():
        e[k] = v
    others = [b for b in BANK if b["id"] != e["id"]]
    return shelf.third_problems(e, others, [])


def test_the_two_samples_pass_every_rule():
    assert shelf.third_problems(LIST, [b for b in BANK if b is not LIST], []) == []
    assert shelf.third_problems(STORY, [b for b in BANK if b is not STORY], []) == []
    good, bad = shelf.check_third(copy.deepcopy(BANK), bank=[], rows=[])
    assert len(good) == len(BANK) and not bad


def test_a_list_has_exactly_three_cited_verbatim_items_with_short_lines():
    assert any("exactly 3" in w for w in _why(LIST, items=LIST["items"][:2]))
    items = copy.deepcopy(LIST["items"])
    items[0]["quote"] = items[0]["quote"].replace("first", "second")
    assert any("not word for word" in w for w in _why(LIST, items=items))
    items = copy.deepcopy(LIST["items"])
    items[1]["citation"] = "Meditations 3.6, trans. George Long"
    assert any("WRONG" in w for w in _why(LIST, items=items))
    items = copy.deepcopy(LIST["items"])
    items[2]["line"] = " ".join(["word"] * 21)
    assert any("line is 21 words" in w for w in _why(LIST, items=items))
    items = copy.deepcopy(LIST["items"])
    items[0]["line"] = "You are pathetic if you add a story to it."
    assert any("shames" in w for w in _why(LIST, items=items))
    items = copy.deepcopy(LIST["items"])
    items[0]["author"] = "Plato"
    assert any("author must be one of" in w for w in _why(LIST, items=items))


def test_a_story_is_90_to_130_words_with_one_marker_and_a_verbatim_quote():
    assert any("one {quote} marker" in w for w in _why(STORY, story="A short tale with no marker."))
    assert any("90-130" in w for w in _why(STORY, story="Alexander met Diogenes. {quote} Then he left."))
    assert any("not word for word" in w for w in _why(STORY, quote=SUN.replace("sun", "moon")))
    assert any("WRONG" in w for w in _why(STORY, citation="Life of Alexander 13, trans. Aubrey Stewart"))
    assert any("lesson is 21 words" in w for w in _why(STORY, lesson=" ".join(["word"] * 21)))
    assert any("quotation marks" in w for w in _why(STORY, story=STORY["story"].replace("Alexander went", '"Hello," Alexander went')))


def test_the_common_fields_follow_the_edits_rules():
    assert any("hook is 10 words" in w for w in _why(LIST, hook=" ".join(["word"] * 10)))
    assert any("shames" in w for w in _why(STORY, hook="You are a pathetic loser"))
    assert any("theme must be" in w for w in _why(LIST, theme="gossip"))
    assert any("scenes" in w for w in _why(LIST, scenes=LIST["scenes"][:3]))
    assert any("scenes_emotional" in w for w in _why(STORY, scenes_emotional=STORY["scenes_emotional"][:2]))
    assert any("question" in w for w in _why(LIST, question="Why"))
    assert any("id" in w for w in _why(LIST, id="Bad Id"))
    assert any("kind must be" in w for w in shelf.third_problems({"kind": "poem"}, [], []))
    assert any("title" in w for w in _why(LIST, title="x" * 91))


def test_an_entry_never_reuses_an_id_or_a_quote():
    other = copy.deepcopy(STORY)
    assert any("already taken" in w for w in shelf.third_problems(LIST, [{"id": LIST["id"]}] + [other], []))
    edit_id = edits.load()[0]["id"]
    assert any("already taken" in w for w in _why(LIST, id=edit_id))
    aired = [_row("2026-12-01", "edit:x", LIST["items"][0]["quote"])]
    assert any("already aired" in w for w in shelf.third_problems(LIST, [], aired))
    # a queued quote may not be shelved as an edit either
    shelved = copy.deepcopy(next(q for q in edits.load() if q.get("description")))
    shelved["quote"] = LIST["items"][1]["quote"]
    assert any("overlaps the third-slot" in w for w in shelf.problems(shelved, [], []))


def test_the_shelf_command_checks_and_adds_third_slot_entries(tmp_path, monkeypatch):
    bank = tmp_path / "third_slot.json"
    monkeypatch.setattr(third_slot, "BANK", bank)
    # The two samples have aired since (Dec 17-18): read an empty post log, so this test
    # checks the command itself, not today's history (test_an_entry_never_reuses_... covers that)
    monkeypatch.setattr(shelf, "_rows", lambda: [])
    f = tmp_path / "new.json"
    f.write_text(json.dumps([LIST, STORY]), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["shelf.py", "check", str(f)])
    assert shelf.main() == 0 and not bank.exists()
    monkeypatch.setattr(sys, "argv", ["shelf.py", "add", str(f)])
    assert shelf.main() == 0
    assert [e["id"] for e in json.loads(bank.read_text(encoding="utf-8"))] == [LIST["id"], STORY["id"]]
    monkeypatch.setattr(sys, "argv", ["shelf.py", "add", str(f)])
    assert shelf.main() == 1                                  # the same ids again: rejected
    assert len(json.loads(bank.read_text(encoding="utf-8"))) == 2


# ---- routing -------------------------------------------------------------------------------
def _queue():
    """Two lists and two stories, same content under new ids (routing only reads kind and id)."""
    out = []
    for i in range(2):
        l, s = copy.deepcopy(LIST), copy.deepcopy(STORY)
        l["id"], s["id"] = f"list_{i}_x", f"story_{i}_x"
        for k, it in enumerate(l["items"]):
            it["quote"] = f"unique quote {i} {k} alpha beta gamma"
        s["quote"] = f"story unique quote {i} delta"
        out += [l, s]
    return out


def test_it_is_off_unless_switched_on(monkeypatch):
    _off(monkeypatch)
    assert edit_type.third_format_wanted() is False
    assert third_slot.pick([], 2, bank=_queue()) is None
    monkeypatch.setenv("REEL_THIRD_FORMAT_FROM", "")
    assert edit_type.third_format_wanted() is False
    assert daily_post._pick_third([], 2) is None


def test_the_switch_follows_the_air_day_like_the_subscribe_line(monkeypatch):
    _off(monkeypatch)
    monkeypatch.setenv("REEL_THIRD_FORMAT_FROM", "2026-12-20")
    assert edit_type.third_format_wanted(dt.date(2026, 12, 19)) is False
    assert edit_type.third_format_wanted(dt.date(2026, 12, 20)) is True
    monkeypatch.setenv("DRY_RUN", "1")                          # a rehearsal keys to its air day
    monkeypatch.setenv("REEL_TODAY", "2026-12-21")
    assert edit_type.third_format_wanted() is True
    monkeypatch.setenv("REEL_TODAY", "2026-12-19")
    assert edit_type.third_format_wanted() is False
    monkeypatch.setenv("REEL_THIRD_FORMAT", "1")                # explicit wins
    assert edit_type.third_format_wanted() is True
    monkeypatch.setenv("REEL_THIRD_FORMAT", "0")
    monkeypatch.setenv("REEL_TODAY", "2026-12-25")
    assert edit_type.third_format_wanted() is False
    monkeypatch.setenv("REEL_THIRD_FORMAT", "")
    monkeypatch.setenv("REEL_THIRD_FORMAT_FROM", "soon")
    assert edit_type.third_format_wanted() is False


def test_only_the_third_post_of_the_day_airs_a_third_slot_entry(monkeypatch):
    _off(monkeypatch)
    _on(monkeypatch)
    q = _queue()
    assert [third_slot.pick([], n, bank=q) is not None for n in (0, 1, 2, 3, 4)] == [False, False, True, False, False]


PAUSED_FROM, TURNS_FROM = third_slot.STORIES_PAUSED_FROM, third_slot.RULES_TURNS_FROM


@pytest.fixture(autouse=True)
def _before_the_pause(monkeypatch):
    """These tests describe the alternation, which ran to Dec 28, 2026: whatever today is, the
    stories' pause has not come for them (the test below sets the real date back)."""
    monkeypatch.setattr(third_slot, "STORIES_PAUSED_FROM", dt.date(2099, 1, 1))
    monkeypatch.setattr(third_slot, "RULES_TURNS_FROM", dt.date(2099, 1, 1))


def test_from_dec_29_the_slot_airs_only_lists(monkeypatch):
    """Owner, 2026-12-28 (his Duet chat): the true stories are paused, lists only at 08 UTC."""
    monkeypatch.setenv("REEL_THIRD_FORMAT_FROM", "2026-12-17")
    monkeypatch.setattr(third_slot, "STORIES_PAUSED_FROM", PAUSED_FROM)
    assert third_slot.slot_kinds("2026-12-28") == ("list", "story") and third_slot.slot_kinds("2026-12-29") == ("list",)
    rows = [_row("2026-12-28", "list:last_one_aired")]                  # a story would be next
    assert third_slot.wanted_kind(rows, "2026-12-28") == "story" and third_slot.wanted_kind(rows, "2026-12-29") == "list"
    a, b, st = {**LIST, "id": "list_a"}, {**LIST, "id": "list_b"}, {**STORY, "id": "a_story"}
    assert third_slot.pick(rows, 2, "2026-12-28", [st, a])["id"] == "a_story"
    assert third_slot.pick(rows, 2, "2026-12-29", [st, a, b])["id"] == "list_a"
    assert third_slot.pick(rows, 2, "2026-12-29", [st]) is None         # out of lists: the normal edit, never a story
    # the rehearsal asks the same question with the ISO day and gets the same answer
    day = [_row("2026-12-29", "edit:x"), _row("2026-12-29", "style:five_rules:y")]
    monkeypatch.setattr(third_slot, "load", lambda: [st, b])
    assert third_slot.next_id(rows + day, "2026-12-29") == "list_b"


def test_from_jan_2_five_rules_and_lists_of_three_take_turns(monkeypatch):
    """Owner, 2027-01-01: the "5 rules" lists go on, in this slot."""
    monkeypatch.setenv("REEL_THIRD_FORMAT_FROM", "2026-12-17")
    monkeypatch.setattr(third_slot, "STORIES_PAUSED_FROM", PAUSED_FROM)
    monkeypatch.setattr(third_slot, "RULES_TURNS_FROM", TURNS_FROM)
    assert third_slot.slot_kinds("2027-01-01") == ("list",) and third_slot.slot_kinds("2027-01-02") == ("list", "rules")
    rules = [e for e in BANK if e["kind"] == "rules"]
    bank = [{**LIST, "id": "list_a"}, {**STORY, "id": "a_story"}, {**rules[0], "id": "rules_a", "air_day": "2026-12-31"}, rules[-1], {**LIST, "id": "list_b"}]
    rows = [_row("2027-01-01", "list:the_last_one")]
    first = third_slot.pick(rows, 2, "2027-01-02", bank)
    assert first["id"] == rules[-1]["id"]                                     # its turn; one dated for another day waits
    rows.append(_row("2027-01-02", third_slot.experiment(first)))
    assert third_slot.pick(rows, 2, "2027-01-03", bank)["id"] == "list_a"
    rows.append(_row("2027-01-03", "list:list_a"))
    assert third_slot.pick(rows, 2, "2027-01-04", bank)["id"] == "list_b"     # out of five rules: a list, never a story
    # the rehearsal picks the same one, and remembers it as the style it renders
    monkeypatch.setattr(third_slot, "load", lambda: bank)
    day = [_row("2027-01-02", "edit:x"), _row("2027-01-02", "style:words_on_black:y")]
    assert third_slot.next_id(rows[:1] + day, "2027-01-02") == rules[-1]["id"]
    monkeypatch.setenv("REEL_STYLE_LAB_FROM", "2026-12-18")
    monkeypatch.setenv("REEL_STYLE_LAB_UNTIL", "2027-01-05")
    assert up_next.plan(rows[:1] + day, "2027-01-02")["style"] == "five_rules"


def test_the_queue_holds_enough_lists_for_the_verdict():
    """The slot's test runs to Jan 6, 2027: a list for every day from Dec 29, no quote used twice."""
    lists = [e for e in BANK if e["kind"] == "list"]
    fresh = [e for e in lists if e["id"].startswith(("three_reminders", "three_signs_friendship", "three_reasons_to_walk", "three_ways_people",
                                                     "three_reasons_stop", "three_rules_being", "three_signs_making", "three_truths", "three_ways_stop",
                                                     "three_things_when"))]
    assert len(fresh) == 11
    quotes = [q["quote"] for e in BANK for q in third_slot.entry_quotes(e)]
    assert len(quotes) == len(set(quotes))


def test_lists_and_stories_alternate_and_nothing_repeats(monkeypatch):
    _off(monkeypatch)
    _on(monkeypatch)
    q, rows, seen = _queue(), [], []
    for _ in range(4):
        e = third_slot.pick(rows, 2, bank=q)
        seen.append((e["kind"], e["id"]))
        rows.append(_row("2026-12-17", third_slot.experiment(e), third_slot.log_fields(e)["quote"]))
    assert [k for k, _ in seen] == ["list", "story", "list", "story"]
    assert len({i for _, i in seen}) == 4
    assert third_slot.pick(rows, 2, bank=q) is None            # an empty queue: the normal edit airs


def test_when_one_kind_runs_out_the_other_airs(monkeypatch):
    _off(monkeypatch)
    _on(monkeypatch)
    lists = [e for e in _queue() if e["kind"] == "list"]
    rows = [_row("2026-12-17", "list:" + lists[0]["id"], "q")]
    assert third_slot.pick(rows, 2, bank=lists)["id"] == lists[1]["id"]    # a story is wanted, none left


def test_the_wanted_kind_follows_the_third_slot_shorts_only(monkeypatch):
    rows = [_row("2026-12-17", "edit:a"), _row("2026-12-17", "list:a"), _row("2026-12-17", "edit:b")]
    assert third_slot.wanted_kind(rows) == "story"
    assert third_slot.wanted_kind(rows + [_row("2026-12-18", "story3:z")]) == "list"
    assert third_slot.wanted_kind([_row("2026-12-17", "edit:a")]) == "list"


def test_an_entry_whose_quote_already_aired_or_that_is_jammed_is_skipped(monkeypatch, tmp_path):
    _off(monkeypatch)
    _on(monkeypatch)
    q = _queue()
    aired = [_row("2026-12-01", "edit:old", q[0]["items"][0]["quote"])]
    assert third_slot.pick(aired, 2, bank=q)["id"] == q[2]["id"]
    monkeypatch.setattr(edits, "jammed_ids", lambda: {q[0]["id"]})
    assert third_slot.pick([], 2, bank=q)["id"] == q[2]["id"]


def test_a_broken_entry_or_an_error_means_the_normal_edit(monkeypatch):
    _off(monkeypatch)
    _on(monkeypatch)
    bad = copy.deepcopy(STORY)
    bad["quote"] = SUN.replace("sun", "moon")
    monkeypatch.setattr(third_slot, "load", lambda: [bad])
    assert daily_post._pick_third([_row("2026-12-17"), _row("2026-12-17")], 2) is None
    monkeypatch.setattr(third_slot, "pick", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    assert daily_post._pick_third([_row("2026-12-17"), _row("2026-12-17")], 2) is None


def test_the_real_samples_are_picked_on_the_third_post_in_order(monkeypatch):
    _off(monkeypatch)
    _on(monkeypatch)
    rows = [_row("2026-12-17"), _row("2026-12-17")]
    first = daily_post._pick_third(rows, 2)
    assert first["kind"] == "list" and first["id"] == LIST["id"]
    rows2 = rows + [_row("2026-12-17", third_slot.experiment(first), third_slot.log_fields(first)["quote"])]
    assert daily_post._pick_third(rows2 + [_row("2026-12-18"), _row("2026-12-18")], 2)["id"] == STORY["id"]
    assert daily_post._pick_third(rows, 1) is None and daily_post._pick_third(rows, 0) is None


def test_the_design_labs_chosen_edit_and_a_forced_entry(monkeypatch):
    _off(monkeypatch)
    _on(monkeypatch)
    monkeypatch.setattr(daily_post, "DRY_RUN", True)
    monkeypatch.setenv("REEL_THIRD_ID", STORY["id"])
    assert daily_post._pick_third([], 0)["id"] == STORY["id"]                    # any post in a rehearsal
    monkeypatch.setenv("REEL_EDIT_ID", "something")
    assert daily_post._pick_third([], 0) is None                                  # the lab wants an edit
    monkeypatch.delenv("REEL_EDIT_ID")
    monkeypatch.setattr(daily_post, "DRY_RUN", False)
    assert daily_post._pick_third([], 0) is None                                  # a live run ignores it


# ---- the rehearsal and the live run pick the same entry -----------------------------------
def test_the_rehearsal_names_the_entry_the_live_run_picks(monkeypatch):
    _off(monkeypatch)
    _on(monkeypatch)
    day = "2026-12-17"
    rows = [_row(day, "edit:a"), _row(day, "edit:b")]
    live = daily_post._pick_third(rows, sum(1 for r in rows if r["date"] == day))
    assert live and third_slot.next_id(rows, day) == live["id"]
    # the first two posts of the day are rehearsed as the normal edit
    assert third_slot.next_id(rows[:1], day) is None and third_slot.next_id([], day) is None
    # after the third post the next post airs tomorrow, the first of its day
    done = rows + [_row(day, third_slot.experiment(live), third_slot.log_fields(live)["quote"])]
    assert third_slot.next_id(done, day) is None


def test_up_next_keeps_a_rehearsal_of_the_same_entry_and_re_rehearses_a_rewrite():
    h = up_next.scenes_hash(LIST["id"])
    assert h and h != up_next.scenes_hash(STORY["id"])
    current = {"edit": LIST["id"], "airDay": "2026-12-17", "scenesHash": h, "renderedAt": "t", "plan": {}}
    go, why = up_next.need(LIST["id"], "2026-12-17", current, 0, {})
    assert go is False and "already rehearsed" in why
    go, why = up_next.need(STORY["id"], "2026-12-17", current, 0, {})
    assert go is True and why.startswith("go: rehearse")
    current["scenesHash"] = "0" * 12
    assert up_next.need(LIST["id"], "2026-12-17", current, 0, {})[0] is True


def test_the_workflows_carry_the_same_switch_date():
    # ON from air day 2026-12-17 (chief, 2026-12-16, after a real rehearsal of the first list passed)
    for name in ("daily-short.yml", "edit-preview.yml"):
        t = (ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8")
        assert 'REEL_THIRD_FORMAT_FROM: "2026-12-17"' in t, name
        assert 'REEL_THIRD_FORMAT_FROM: ""' not in t, name
    prev = (ROOT / ".github" / "workflows" / "edit-preview.yml").read_text(encoding="utf-8")
    assert prev.count('REEL_THIRD_FORMAT_FROM: "2026-12-17"') == 2   # the render step and the "already rehearsed?" step


# ---- the narration -------------------------------------------------------------------------
def test_a_list_is_spoken_hook_then_number_quote_line_three_times():
    n = third_slot.narration(LIST)
    it = LIST["items"]
    assert n["parts"] == ["3 things a Stoic never does.",
                          f"One. {it[0]['quote']}", it[0]["line"],
                          f"Two. {it[1]['quote']}", it[1]["line"],
                          f"Three. {it[2]['quote']}", it[2]["line"]]
    assert len(n["gaps"]) == len(n["parts"]) - 1
    assert n["spoken"] == " ".join(n["parts"])
    assert [(p["t"], p.get("lead"), p["n"]) for p in n["plan"]] == [
        ("q", "One.", "1"), ("c", None, "1"), ("q", "Two.", "2"), ("c", None, "2"), ("q", "Three.", "3"), ("c", None, "3")]
    assert n["plan"][0]["source"] == "Meditations 8.49" and n["plan"][4]["source"] == "Enchiridion 33"
    assert n["plan"][0]["author"] == "Marcus Aurelius"


def test_a_story_is_spoken_hook_retelling_around_its_quote_then_the_lesson():
    n = third_slot.narration(STORY)
    before, after = third_slot.story_parts(STORY)
    assert n["parts"] == ["He told a king to step aside.", before, STORY["quote"], after, STORY["lesson"]]
    assert n["spoken"] == " ".join(n["parts"])
    assert n["spoken"].count(STORY["quote"]) == 1
    # the retelling reads as one piece with the quote where its marker sat
    assert STORY["quote"] in third_slot.story_text(STORY) and "{quote}" not in n["spoken"]
    assert [p["t"] for p in n["plan"]] == ["c", "q", "c", "c"]
    assert n["plan"][1]["source"] == "quoted by Plutarch, Life of Alexander 14" and n["plan"][1]["author"] == "Diogenes"
    assert n["plan"][1]["gold"] == STORY["quote_gold"] and n["plan"][3]["red"] == STORY["lesson_red"]


def test_the_listen_check_hears_every_spoken_word_and_the_outro_only_when_it_is_not_cut_off(tmp_path):
    for e in (LIST, STORY):
        n = third_slot.narration(e)
        words = [w for p in n["parts"] for w in p.split()]
        assert n["spoken"].split() == words
        a, script = daily_post.listen_target(tmp_path / "a.mp3", n["spoken"], False, None)
        assert script == n["spoken"]
        alone = tmp_path / "alone.mp3"
        alone.write_bytes(b"x")
        a, script = daily_post.listen_target(tmp_path / "a.mp3", n["spoken"], True, alone)
        assert a == alone and script == n["spoken"]                  # the outro was listened to once, when made
        a, script = daily_post.listen_target(tmp_path / "a.mp3", n["spoken"], True, None)
        assert script == f"{n['spoken']} {tts.SUBSCRIBE_TEXT}"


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
    monkeypatch.delenv("REEL_STILL_CACHE", raising=False)


@needs_ffmpeg
@pytest.mark.parametrize("entry", [LIST, STORY], ids=["list", "story"])
def test_the_takes_are_voiced_in_order_with_real_gaps_and_timings(monkeypatch, tmp_path, entry):
    calls = []
    _fake_engine(monkeypatch, calls)
    n = third_slot.narration(entry)
    path, timings, first_end, seg = tts.synthesize_parts(n["parts"], n["gaps"], tmp_path / "v.mp3",
                                                        voice_id="v", lead_silence=1.2)
    assert calls == n["parts"]
    assert [w for w, _, _ in timings] == n["spoken"].split()
    assert first_end == pytest.approx(1.2 + len(n["parts"][0].split()) * 0.4, abs=0.15)
    assert len(seg["parts"]) == len(n["parts"]) and seg["explain_end"] == pytest.approx(timings[-1][2])
    starts = [a for a, _ in seg["parts"]]
    assert starts == sorted(starts)
    # the silence after each take is really there
    for (a0, b0), (a1, b1), gap in zip(seg["parts"], seg["parts"][1:], n["gaps"]):
        assert a1 - b0 >= gap - 0.05
    assert tts._audio_duration(path) >= timings[-1][2] - 0.3


@needs_ffmpeg
def test_a_failed_take_raises_so_the_normal_edit_airs(monkeypatch, tmp_path):
    def broken(text, out, voice_id=None):
        raise RuntimeError("no voice")
    monkeypatch.setattr(tts, "synthesize_voice", broken)
    monkeypatch.delenv("REEL_STILL_CACHE", raising=False)
    n = third_slot.narration(LIST)
    with pytest.raises(RuntimeError):
        tts.synthesize_parts(n["parts"], n["gaps"], tmp_path / "v.mp3", voice_id="v")
    with pytest.raises(ValueError):
        tts.synthesize_parts(["only one"], [], tmp_path / "v.mp3")
    assert "_ThirdFailed" in (ROOT / "scripts" / "daily_post.py").read_text(encoding="utf-8")


@needs_ffmpeg
def test_the_subscribe_outro_ends_both_kinds_and_is_not_listen_checked_twice(monkeypatch, tmp_path):
    calls = []
    _fake_engine(monkeypatch, calls)
    monkeypatch.setattr(tts, "LAST_VOICE_NAME", "Brian")

    def clip(voice_id, out):
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=f=300:d=5",
                        "-c:a", "libmp3lame", str(out)], check=True)
        return [(w, i * 0.35, i * 0.35 + 0.3) for i, w in enumerate(tts.SUBSCRIBE_TEXT.split())], 5.0
    monkeypatch.setattr(tts, "_subscribe_clip", clip)
    for e in (LIST, STORY):
        n = third_slot.narration(e)
        p, t, _fe, seg = tts.synthesize_parts(n["parts"], n["gaps"], tmp_path / f"{e['kind']}.mp3", voice_id="v")
        t2, seg2, outro, alone = daily_post._with_outro(p, t, seg, "v")
        assert outro and alone and Path(alone).exists()
        assert [w for w, _, _ in t2][-len(tts.SUBSCRIBE_TEXT.split()):] == tts.SUBSCRIBE_TEXT.split()
        assert seg2["outro_start"] - seg["explain_end"] == pytest.approx(tts.SUBSCRIBE_BEAT, abs=0.2)   # the fake audio is a hair shorter than its timings
        assert [w for w, _, _ in t2][:len(n["spoken"].split())] == n["spoken"].split()
    monkeypatch.setattr(tts, "_subscribe_clip", lambda v, o: None)       # no clip: the Short airs without it
    p, t, _fe, seg = tts.synthesize_parts(n["parts"], n["gaps"], tmp_path / "again.mp3", voice_id="v")
    t3, seg3, outro, alone = daily_post._with_outro(p, t, seg, "v")
    assert (outro, alone) == (False, None) and t3 == t and seg3 == seg


# ---- the content, the log and the description ---------------------------------------------
def test_as_content_is_an_edit_the_whole_pipeline_already_airs():
    for e in (LIST, STORY):
        c = third_slot.as_content(e)
        assert c["format"] == "edit" and c["_edit_id"] == e["id"] and c["_third"] is e
        assert c["_scenes"] == e["scenes"] and c["_scenes_emotional"] == e["scenes_emotional"]
        assert c["hook"] == e["hook"] and c["theme"] == e["theme"] and c["_explain"] == ""
        assert c["voiceover_story"] == "" and c["voiceover_lesson"] == ""
    assert third_slot.as_content(STORY)["author"] == "Diogenes"


def test_a_post_is_logged_with_its_format_and_entry_id_and_every_quote():
    f = third_slot.log_fields(LIST)
    assert f["content_format"] == "list" and f["experiment"] == f"list:{LIST['id']}"
    assert f["quote"].count(" | ") == 2 and all(it["quote"] in f["quote"] for it in LIST["items"])
    assert f["author"] == "Marcus Aurelius / Epictetus"
    g = third_slot.log_fields(STORY)
    assert g["content_format"] == "story3" and g["experiment"] == f"story3:{STORY['id']}" and g["quote"] == STORY["quote"]
    # edits.pick reads this very column: none of those quotes can air again as an edit
    rows = [_row("2026-12-17", f["experiment"], f["quote"])]
    assert all(edits._already_aired({"quote": it["quote"]}, edits._aired_quotes(rows)) for it in LIST["items"])
    assert third_slot.aired(rows) == [("list", LIST["id"])]
    assert edits._used(rows) == set()                          # the edit rotation never sees them as edits


def test_the_description_carries_every_quote_word_for_word_with_its_source():
    d = third_slot.description(third_slot.as_content(LIST))
    for n, it in enumerate(LIST["items"], 1):
        assert f"{n}. “{it['quote']}”" in d and f"— {it['author']}, {it['citation']}" in d
    assert LIST["question"] in d and "#stoicism" in d
    s = third_slot.description(third_slot.as_content(STORY))
    assert f"“{STORY['quote']}”\n— Diogenes, {STORY['citation']}" in s


# ---- what the render makes of it -----------------------------------------------------------
def _timings(parts, start=1.2, gaps=None):
    """Word timings for takes joined with gaps, 0.4 s a word."""
    out, t = [], start
    for i, p in enumerate(parts):
        for w in p.split():
            out.append((w, t, t + 0.35))
            t += 0.4
        t += (gaps[i] if gaps and i < len(gaps) else 0.5)
    return out, t


@pytest.mark.parametrize("entry", [LIST, STORY], ids=["list", "story"])
def test_the_render_finds_every_part_in_the_narration_in_order(monkeypatch, entry):
    n = third_slot.narration(entry)
    timings, end = _timings(n["parts"] + [tts.SUBSCRIBE_TEXT], gaps=n["gaps"] + [0.35])
    monkeypatch.setattr(render, "THIRD_PLAN", json.dumps(n["plan"]))
    monkeypatch.setattr(render, "SUBSCRIBE_TEXT", tts.SUBSCRIBE_TEXT)
    plan = render._third_plan(timings, entry["hook"], end + 0.4)
    assert plan and plan["outro"] and len(plan["outro"]["times"]) == len(tts.SUBSCRIBE_TEXT.split())
    items = plan["items"]
    body = [i for i in items if i["kind"] != "numeral"]
    assert [i["kind"] for i in body] == [("quote" if p["t"] == "q" else "caption") for p in n["plan"]]
    starts = [(i["times"][0][0] if i["kind"] == "quote" else i["times"][0][0]) for i in body]
    assert starts == sorted(starts)
    stop = edit_type.outro_start(plan["outro"]["times"])
    assert all(i["end"] <= stop for i in body)
    if entry["kind"] == "list":
        nums = sorted((i for i in items if i["kind"] == "numeral"), key=lambda i: i["text"])
        assert [i["text"] for i in nums] == ["1", "2", "3"]
        quotes = [i for i in body if i["kind"] == "quote"]
        assert all(q["numbered"] for q in quotes)
        # the numeral lands on its "One." and stays through its line
        assert nums[0]["start"] < quotes[0]["times"][0][0] and nums[0]["end"] > body[1]["times"][-1][1]
    else:
        assert not any(i["kind"] == "numeral" for i in items)
        q = next(i for i in body if i["kind"] == "quote")
        assert q["quote"] == STORY["quote"] and q["emphasis"] == STORY["quote_gold"]


def test_a_part_missing_from_the_narration_means_a_plain_short(monkeypatch):
    n = third_slot.narration(LIST)
    timings, end = _timings(n["parts"][:4])                    # the narration stops after item two's quote
    monkeypatch.setattr(render, "THIRD_PLAN", json.dumps(n["plan"]))
    assert render._third_plan(timings, LIST["hook"], end) is None
    monkeypatch.setattr(render, "THIRD_PLAN", "not json")
    assert render._third_plan(timings, LIST["hook"], end) is None


@pytest.mark.parametrize("entry", [LIST, STORY], ids=["list", "story"])
def test_the_events_draw_numerals_quote_blocks_and_captions(monkeypatch, entry):
    n = third_slot.narration(entry)
    timings, end = _timings(n["parts"] + [tts.SUBSCRIBE_TEXT], gaps=n["gaps"] + [0.35])
    monkeypatch.setattr(render, "THIRD_PLAN", json.dumps(n["plan"]))
    monkeypatch.setattr(render, "SUBSCRIBE_TEXT", tts.SUBSCRIBE_TEXT)
    plan = render._third_plan(timings, entry["hook"], end + 0.4)
    ev = "\n".join(edit_type.third_events(plan["items"]))
    for q in third_slot.entry_quotes(entry):
        assert q["author"].upper() in ev
    assert ("\\fnAnton" in ev) == (entry["kind"] == "list")                       # the gold numeral is Anton
    assert (f"\\fs{edit_type.NUMERAL_FS}" in ev) == (entry["kind"] == "list")
    assert edit_type._c(edit_type.GOLD) in ev
    ass = "\n".join(edit_type.outro_events(plan["outro"]["words"], plan["outro"]["times"], end + 0.4, follow=True))
    assert edit_type.FOLLOW_TEXT in ass and "subscribing" in ass.lower()


def test_a_list_items_quote_block_sits_under_its_numeral_inside_the_safe_area():
    for it in LIST["items"] + [{"quote": STORY["quote"], "author": "Diogenes",
                                "citation": STORY["citation"]}]:
        b = edit_type.layout_third_quote(it["quote"], it["author"], "", edit_type.source_line(it["citation"]), True)
        assert b.top >= edit_type.NUMERAL_BASE + edit_type.NUMERAL_GAP - 1
        assert b.bottom <= edit_type.TEXT_BOTTOM + 1
        assert max(edit_type.font(edit_type.QUOTE_FONT).width(" ".join(b.words[i] for i in ln), b.fs)
                   for ln in b.lines) <= edit_type.TEXT_W
        plain = edit_type.layout_third_quote(it["quote"], it["author"], "", "", False)
        assert plain.top >= edit_type.TEXT_TOP
    assert edit_type.numeral_top() > edit_type.TEXT_TOP                          # the numeral clears the top UI


def test_the_normal_quote_layout_is_unchanged_by_the_new_floor():
    q = edits.load()[0]
    a = edit_type.layout_quote(q["quote"], q["author"], "", "Meditations 1.1")
    b = edit_type.layout_quote(q["quote"], q["author"], "", "Meditations 1.1", floor=edit_type.TEXT_TOP)
    assert (a.fs, a.lines, a.top, a.bottom) == (b.fs, b.lines, b.top, b.bottom)


# ---- the painted look and the type ride along ---------------------------------------------
def test_the_paint_and_the_type_take_the_entry_like_an_edit(monkeypatch):
    monkeypatch.setenv("REEL_EDIT_LOOK", "painted")
    monkeypatch.setenv("REEL_EMOTION", "1")
    for e in (LIST, STORY):
        n = third_slot.narration(e)
        content = third_slot.as_content(e)
        content["_third_plan"] = n["plan"]
        content["_subscribe"] = True
        pack = {}
        daily_post._paint_edit(pack, content, "edit", [], 6, seconds=48.0)
        assert pack["REEL_PAINT_KEY"] == e["id"]
        assert pack["REEL_PAINT_SCENE"] == e["scenes_emotional"][0]
        assert int(pack["REEL_BG_CLIPS"]) >= 8                                       # cycled, never stretched
        daily_post._type_edit(pack, content, "edit")
        assert pack["REEL_TYPE"] == "v2"
        assert json.loads(pack["REEL_THIRD_PLAN"]) == n["plan"]
        assert pack["REEL_HOOK_EMPHASIS"] == e["hook_gold"]
        assert pack["REEL_SUBSCRIBE_TEXT"] == tts.SUBSCRIBE_TEXT
        assert "REEL_END_CARD" not in pack and "REEL_EXPLAIN_TEXT" not in pack      # the shorter ending: no journal card
        assert pack["REEL_MASTER_LUFS"] == "-14"


def test_with_the_switch_off_an_edit_content_has_no_third_plan(monkeypatch):
    _off(monkeypatch)
    monkeypatch.setenv("REEL_EDIT_LOOK", "painted")
    q = edits.load()[0]
    content = edits.as_content(q)
    pack = {}
    daily_post._type_edit(pack, content, "edit")
    assert "REEL_THIRD_PLAN" not in pack
    assert render.THIRD_PLAN == "" or render.THIRD_PLAN.startswith("[")             # the environment's, never ours


# ---- a speaker quoted inside another author's book: "quoted by <author>, <work> <ref>" ------
QUOTED_PL = "quoted by Plutarch, " + PL_CITE
QUOTED_DL = "quoted by Diogenes Laertius, " + DL_CITE
NARRATION = "Alexander took the cup from him, and gave him the letter to read, while he firmly and cheerfully drank it off."


def test_a_quoted_speaker_line_is_accepted_with_quoted_by():
    assert vq.quoted_by(QUOTED_PL) == "Plutarch" and vq.quoted_by(QUOTED_DL) == "Diogenes Laertius"
    assert vq.quoted_by(PL_CITE) is None and vq.quoted_by("Meditations 4.1, trans. George Long") is None
    assert vq.work_author(QUOTED_PL) == "Plutarch" and vq.work_author(QUOTED_DL) == "Diogenes Laertius"
    assert vq.check_cited(SUN, "Diogenes", QUOTED_PL) == "ok" and vq.check_citation(SUN, "Diogenes", QUOTED_PL) == "ok"
    assert vq.check_cited(DIOGENES, "Diogenes", QUOTED_DL) == "ok" and vq.check_citation(DIOGENES, "Diogenes", QUOTED_DL) == "ok"
    # the lead never loosens the chapter, book or Life check
    assert vq.check_citation(SUN, "Diogenes", "quoted by Plutarch, Life of Alexander 15, trans. Aubrey Stewart").startswith("WRONG")
    assert vq.check_citation(DIOGENES, "Diogenes", "quoted by Diogenes Laertius, Lives of the Philosophers 6.3 (Diogenes), "
                             "trans. C. D. Yonge").startswith("WRONG")
    assert shelf.CITATION["Plutarch"].match(QUOTED_PL) and shelf.CITATION["Diogenes Laertius"].match(QUOTED_DL)
    assert not shelf.CITATION["Plutarch"].match("quoted by Epictetus, " + PL_CITE)
    assert not shelf.CITATION["Diogenes Laertius"].match("quoted by Plutarch, " + DL_CITE)
    assert shelf.third_problems(STORY, [b for b in BANK if b is not STORY], []) == []
    # the Life heading of Cleanthes carries no full stop in Yonge: its lines are located under their own Life
    cleanthes = next(e for e in BANK if e["id"] == "cleanthes_the_water_carrier")
    assert "(Cleanthes)" in cleanthes["citation"] and vq.check_citation(cleanthes["quote"], "Cleanthes", cleanthes["citation"]) == "ok"


def test_a_speaker_is_never_credited_with_a_book_he_did_not_write():
    # no lead: the bare citation names Plutarch's book, so Diogenes would read as its author
    assert any("must start 'quoted by Plutarch, '" in w for w in _why(STORY, citation=PL_CITE))
    # the wrong book's author in the lead
    assert any("must start 'quoted by Plutarch, '" in w for w in _why(
        STORY, citation="quoted by Diogenes Laertius, " + PL_CITE))
    # the book's author named as the speaker of another author's book
    assert any("did not write this text" in w for w in _why(STORY, author="Diogenes Laertius"))
    assert any("quoted as himself" in w for w in _why(STORY, author="Plutarch"))     # Plutarch needs no lead
    # a book's own author is quoted as himself, with no lead (Plutarch's narration of the cup)
    cup = next(e for e in BANK if e["id"] == "alexander_and_the_cup")
    assert cup["author"] == "Plutarch" and cup["quote"] == NARRATION and vq.quoted_by(cup["citation"]) is None
    assert any("quoted as himself" in w for w in _why(cup, citation="quoted by Plutarch, " + cup["citation"]))
    assert _why(cup) == []
    # a speaker outside the three edit authors still needs the quoted-by form
    assert any("must start 'quoted by Diogenes Laertius, '" in w for w in _why(
        STORY, author="Diogenes", citation="Lives of the Philosophers 6.2 (Diogenes), trans. C. D. Yonge"))


def test_the_credit_never_pairs_a_speaker_with_a_work_he_did_not_write():
    n = third_slot.narration(STORY)
    q = n["plan"][1]
    assert (q["author"], q["source"]) == ("Diogenes", "quoted by Plutarch, Life of Alexander 14")
    assert all("Diogenes of Sinope" not in (x["author"] + x["citation"]) for e in BANK for x in third_slot.entry_quotes(e))
    for e in BANK:
        for x in third_slot.entry_quotes(e):
            wa, lead = vq.work_author(x["citation"]), vq.quoted_by(x["citation"])
            source = edit_type.source_line(x["citation"])
            if wa is None:
                assert not lead and x["author"] in shelf.AUTHORS, e["id"]
            elif x["author"] == wa:
                assert lead is None and source.startswith(("Life of Alexander", "Lives of the Philosophers")), e["id"]
            else:
                # the lead names the book's author, and the credit line says so under the speaker
                assert lead == wa and source.startswith(f"quoted by {wa}, "), (e["id"], source)
                assert x["author"] not in shelf.BOOK_AUTHORS, e["id"]
    # what the screen and the description carry for the sample
    s = third_slot.description(third_slot.as_content(STORY))
    assert f"— Diogenes, quoted by Plutarch, Life of Alexander 14, trans. Aubrey Stewart" in s


# ---- the two weeks' queue: 7 lists and 7 stories, every one checked ------------------------
def test_the_queue_holds_two_weeks_of_lists_and_stories_that_alternate():
    queue = [e for e in BANK if e["kind"] in third_slot.KINDS][:14]     # "rules" entries are the style lab's
    assert [e["kind"] for e in queue] == ["list", "story"] * 7
    assert len({e["id"] for e in BANK}) == len(BANK)
    rows, aired_ids = [], []
    for day in range(14):
        want = third_slot.wanted_kind(rows)
        e = next(x for x in third_slot.candidates(rows, BANK) if x["kind"] == want)
        aired_ids.append(e["id"])
        rows.append({"date": f"2027-01-{day + 1:02d}", "experiment": third_slot.experiment(e),
                     "quote": third_slot.log_fields(e)["quote"]})
    assert aired_ids == [e["id"] for e in queue]


def test_every_story_is_at_most_120_spoken_words_and_every_hook_is_kind():
    for e in BANK:
        if e["kind"] != "story":
            continue
        spoken = " ".join([e["hook"], third_slot.story_text(e), e["lesson"]])
        assert len(spoken.split()) <= 120, (e["id"], len(spoken.split()))
    packaging = {"3 things a Stoic never tolerates", "3 signs you're stronger than you think", "3 habits Marcus Aurelius kept"}
    assert packaging <= {e["hook"] for e in BANK}
    for e in BANK:
        assert 2 <= len(e["hook"].split()) <= 9
        assert not any(w in e["hook"].lower() for w in shelf.SHAME)


# ---- the preview door: edit-preview's third_id input --------------------------------------
def _preview():
    import yaml
    t = (ROOT / ".github" / "workflows" / "edit-preview.yml").read_text(encoding="utf-8")
    return t, yaml.safe_load(t)


def test_edit_preview_has_a_third_id_dispatch_input_that_forces_that_entry():
    t, y = _preview()
    on = y.get("on") or y.get(True)
    ins = on["workflow_dispatch"]["inputs"]
    assert "third_id" in ins and ins["third_id"]["default"] == "" and not ins["third_id"].get("required")
    env = next(st["env"] for st in y["jobs"]["preview"]["steps"] if "python scripts/daily_post.py" in (st.get("run") or ""))
    # the explicit switch and the forced id come from the input; the date switch is the live one
    assert env["REEL_THIRD_FORMAT"] == "${{ inputs.third_id != '' && '1' || '' }}"
    assert env["REEL_THIRD_ID"] == "${{ inputs.third_id }}"
    assert env["REEL_THIRD_FORMAT_FROM"] == "2026-12-17"
    # a mistyped id fails the run at once instead of rendering the day's normal edit
    guard = next(st for st in y["jobs"]["check"]["steps"] if st.get("name") == "The third_id must name a queued entry")
    assert guard["if"] == "inputs.third_id != ''" and guard["env"]["THIRD_ID"] == "${{ inputs.third_id }}"
    assert "inputs.third_id }}" not in guard["run"]            # never pasted into the shell


def test_a_third_id_rehearsal_never_reaches_the_hq_unless_up_next_is_true():
    t, y = _preview()
    up = y["jobs"]["preview"]["env"]["UP_NEXT"]
    assert "inputs.up_next" in up and "third_id" not in up     # the same gate as every other dispatch
    step = next(st for st in y["jobs"]["preview"]["steps"] if st.get("name") == "Put it in the HQ as the next Short")
    assert step["if"] == "env.UP_NEXT == '1'"

    def evaluates(event, up_next, music="", third=""):
        # the expression above, evaluated for a trigger
        return bool((event in ("schedule", "workflow_run") or up_next) and music == "")
    assert evaluates("workflow_dispatch", False, third="zeno_shipwreck_philosophy") is False
    assert evaluates("workflow_dispatch", True, third="zeno_shipwreck_philosophy") is True
    assert evaluates("schedule", False) is True               # the scheduled rehearsals are unchanged
    # and the render itself never uploads or logs: a forced entry only runs under DRY_RUN
    assert "DRY_RUN" in (ROOT / ".github" / "workflows" / "edit-preview.yml").read_text(encoding="utf-8")


@pytest.mark.parametrize("entry", BANK, ids=[e["id"] for e in BANK])
def test_every_queued_entry_can_be_rehearsed_by_its_id_whatever_the_slot(monkeypatch, entry):
    _off(monkeypatch)
    monkeypatch.setenv("REEL_THIRD_FORMAT", "1")
    monkeypatch.setattr(daily_post, "DRY_RUN", True)
    monkeypatch.setenv("REEL_THIRD_ID", entry["id"])
    for posts_today in (0, 1, 2, 3):
        assert daily_post._pick_third([], posts_today)["id"] == entry["id"]
    # an id not in the queue renders nothing special (the workflow's guard stops it earlier)
    monkeypatch.setenv("REEL_THIRD_ID", "no_such_entry")
    assert daily_post._pick_third([], 0) is None
    # no input: the date switch decides, and it is off
    monkeypatch.delenv("REEL_THIRD_ID")
    monkeypatch.setenv("REEL_THIRD_FORMAT", "")
    assert daily_post._pick_third([], 2) is None
