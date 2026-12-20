"""A shelf entry may carry "air_day": it airs on the FIRST post of that air day (owner 2026-12-20)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
import edits  # noqa: E402
import shelf  # noqa: E402

BANK = [
    {"id": "a_plain", "author": "Seneca", "quote": "Alpha alpha alpha alpha alpha alpha alpha alpha.", "theme": "time"},
    {"id": "b_plain", "author": "Marcus Aurelius", "quote": "Bravo bravo bravo bravo bravo bravo bravo.", "theme": "fear"},
    {"id": "c_topical", "author": "Epictetus", "quote": "Charlie charlie charlie charlie charlie charlie.",
     "theme": "ego", "air_day": "2026-12-21"},
]


def _bank(monkeypatch, bank=BANK):
    monkeypatch.setattr(edits, "load", lambda: [dict(q) for q in bank])
    monkeypatch.setattr(edits, "jammed_ids", lambda: set())


def _row(day, qid, quote=""):
    return {"date": day, "experiment": f"edit:{qid}", "quote": quote, "author": "x", "theme": "time"}


def test_airs_on_the_first_post_of_its_day(monkeypatch):
    _bank(monkeypatch)
    assert edits.pick([], "2026-12-21")["id"] == "c_topical"
    assert edits.pick([_row("2026-12-20", "a_plain")], "2026-12-21")["id"] == "c_topical"


def test_not_on_a_later_post_of_that_day(monkeypatch):
    _bank(monkeypatch)
    rows = [dict(_row("2026-12-21", "a_plain"), author="Epictetus")]   # rotation now prefers another author
    assert edits.air_day_pick(rows, "2026-12-21") is None
    assert edits.pick(rows, "2026-12-21")["id"] == "b_plain"


def test_never_twice_and_ordinary_afterwards(monkeypatch):
    _bank(monkeypatch)
    rows = [_row("2026-12-21", "c_topical", BANK[2]["quote"])]
    for day in ("2026-12-21", "2026-12-22", "2026-12-30"):
        got = edits.pick(rows, day)
        assert got is None or got["id"] != "c_topical"
    # missed on its day: an ordinary unaired quote afterwards (the rotation may reach it)
    assert edits.air_day_pick([], "2026-12-22") is None
    seen, rows = set(), []
    while (q := edits.pick(rows, "2026-12-30")):
        seen.add(q["id"])
        rows.append(_row("2026-12-30", q["id"], q["quote"]))
    assert seen == {"a_plain", "b_plain", "c_topical"}


def test_held_back_before_its_day(monkeypatch):
    _bank(monkeypatch)
    for day in ("2026-12-19", "2026-12-20"):
        seen, rows = set(), []
        while (q := edits.pick(rows, day)):
            seen.add(q["id"])
            rows.append(_row("2026-12-01", q["id"], q["quote"]))
        assert "c_topical" not in seen


def test_nothing_changes_without_the_field(monkeypatch):
    bank = [{k: v for k, v in q.items() if k != "air_day"} for q in BANK]
    _bank(monkeypatch, bank)
    assert edits.air_day_pick([], "2026-12-21") is None
    assert edits.pick([], "2026-12-21") == edits.rotation_pick([], "2026-12-21")


def test_air_day_wins_over_personal_and_hookset(monkeypatch):
    bank = [dict(BANK[0], personal=True), dict(BANK[1], hookSet="hard-1"), BANK[2]]
    _bank(monkeypatch, bank)
    assert edits.pick([], "2026-12-21")["id"] == "c_topical"
    assert edits.pick([], "2026-12-20")["id"] == "a_plain"     # the owner's thought, its day not yet come


def test_rehearsal_and_live_agree(monkeypatch):
    """up_next.py need picks with the air day it computes; daily_post picks with airday.today()
    (REEL_TODAY in a DRY_RUN rehearsal). Same day, same rows, same entry."""
    import airday
    _bank(monkeypatch)
    rows = [_row("2026-12-20", "a_plain")]
    monkeypatch.setenv("DRY_RUN", "1")
    monkeypatch.setenv("REEL_TODAY", "2026-12-21")
    assert airday.today().isoformat() == "2026-12-21"
    assert edits.pick(rows)["id"] == edits.pick(rows, "2026-12-21")["id"] == "c_topical"
    src = (ROOT / "scripts" / "up_next.py").read_text()
    assert "edits.pick(rows, day)" in src


def test_style_lab_and_third_slot_never_see_it(monkeypatch):
    _bank(monkeypatch)
    rows = [dict(_row("2026-12-21", "a_plain"), author="Epictetus")]   # the day's first post is out
    assert edits.air_day_pick(rows, "2026-12-21") is None
    assert edits.pick_without_hookset(rows, day="2026-12-21")["id"] == "b_plain"


def test_shelf_validates_the_field():
    q = {"air_day": "2026-12-21"}
    assert shelf.AIRDAY_KEYS == ["air_day"]
    base = {k: v for k, v in next(x for x in edits.load() if x["id"] == "adorn_your_will").items() if k != "air_day"}
    base["id"] = "air_day_probe"
    base["quote"] = "Nothing here is a real quote."
    for bad in ("21/12/2026", "2026-02-30", 20261221):
        assert any("air_day" in p for p in shelf.problems({**base, "air_day": bad}, [], []))
    assert not any("air_day" in p for p in shelf.problems({**base, **q}, [], []))
    assert shelf.keys_in_order({**base, **q})
    taken = [{"id": "x", "quote": "zzz", "air_day": "2026-12-21"}]
    assert any("air_day" in p for p in shelf.problems({**base, **q}, taken, []))


def test_live_shelf_topical_entries():
    days = sorted(q["air_day"] for q in edits.load() if q.get("air_day"))
    assert days[:6] == [f"2026-12-{d}" for d in range(21, 27)]
