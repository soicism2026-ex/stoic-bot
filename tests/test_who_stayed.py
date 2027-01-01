"""Who stayed past the first seconds, for EVERY Short (scripts/retention.py -> data/retention.csv),
and the same number beside the views in Cicero's format tests (scripts/marketer.py held).

Found 2026-12-30: the pull asked for the 200 most viewed videos; with 360+ uploads none of the 45
Shorts from Dec 16 to 30 was among them, so the crew judged every new format without watch data."""
import datetime as dt
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))
import marketer as mk  # noqa: E402
import retention as rt  # noqa: E402
import strategist  # noqa: E402


class FakeAPI:
    def __init__(self):
        self.asked = []

    def reports(self):
        return self

    def query(self, **kw):
        self.kw = kw
        self.asked.append(kw["filters"].removeprefix("video==").split(","))
        return self

    def execute(self):
        return {"rows": [[v, 10 + i, 20.0, 71.5, 6] for i, v in enumerate(self.asked[-1])]}


def test_every_short_is_asked_for_by_id_in_batches_newest_first(monkeypatch):
    api = FakeAPI()
    monkeypatch.setattr(rt, "_analytics_service", lambda: api)
    rows = rt.fetch_retention([f"v{i}" for i in range(250)])
    assert [len(b) for b in api.asked] == [100, 100, 50] and len(rows) == 250
    assert api.kw["metrics"] == rt.METRICS and "engagedViews" in rt.METRICS and "maxResults" not in api.kw
    assert set(rows[0]) == set(rt.FIELDS) - {"pulled_on"} and rows[0]["engaged_views"] == 6
    assert [r["views"] for r in rows] == sorted((r["views"] for r in rows), reverse=True)


def test_the_newest_shorts_are_in_the_list_it_asks_for():
    import csv
    posts = [r for r in csv.DictReader(open(ROOT / "data" / "posts.csv", encoding="utf-8")) if r.get("video_id")]
    ids = rt.known_ids()
    assert len(ids) == len(set(ids)) > 200                       # past the old limit
    assert {r["video_id"] for r in posts[-45:]} <= set(ids[:60])


def test_an_api_error_still_costs_nothing(monkeypatch, capsys):
    def boom():
        raise RuntimeError("insufficient authentication scopes")
    monkeypatch.setattr(rt, "_analytics_service", boom)
    assert rt.fetch_retention(["a"]) == [] and "TOKEN_SCOPE" in capsys.readouterr().err


def test_a_handful_of_views_never_sets_a_retention_figure():
    rows = [{"video_id": "few", "views": "4", "avg_view_pct": "900", "pulled_on": "2026-12-30"},
            {"video_id": "enough", "views": "92", "avg_view_pct": "54", "pulled_on": "2026-12-30"},
            {"video_id": "old_file", "avg_view_pct": "61", "pulled_on": "2026-12-30"}]
    assert strategist.retention(rows) == {"enough": 54.0, "old_file": 61.0}


POSTS = [("2026-12-10", "edit:a", "a"), ("2026-12-10", "edit:b", "b"), ("2026-12-10", "edit:c", "before"),
         ("2026-12-27", "edit:d", "ctl"), ("2026-12-27", "style:five_rules:x", "rules"), ("2026-12-27", "list:y", "list"),
         ("2026-12-28", "edit:e", "ctl2"), ("2026-12-28", "style:five_rules:z", "rules2"), ("2026-12-28", "story3:w", "story")]
ROWS = [{"date": d, "experiment": e, "video_id": v} for d, e, v in POSTS]
WATCH = [{"video_id": v, "views": str(n), "engaged_views": str(s)} for v, n, s in
         (("ctl", 45, 15), ("ctl2", 23, 8), ("rules", 93, 52), ("rules2", 27, 13), ("list", 55, 24), ("story", 58, 18), ("before", 200, 50))]


def test_each_arm_shows_who_stayed_summed_over_its_shorts():
    lab = {"id": "style-lab", "kind": "style_lab", "status": "running", "started": "2026-12-18"}
    got = mk.held(lab, ROWS, WATCH, dt.date(2026, 12, 30))
    assert got["five_rules"] == {"shorts": 2, "views": 120, "stayed": 65, "share": 0.54}
    assert got["00 UTC control"] == {"shorts": 2, "views": 68, "stayed": 23, "share": 0.34}
    third = {"id": "third-slot-formats", "kind": "third_slot_formats", "status": "running", "started": "2026-12-17"}
    got = mk.held(third, ROWS, WATCH, dt.date(2026, 12, 30))
    assert got["lists"]["share"] == 0.44 and got["stories"]["share"] == 0.31
    assert got["the third posts before"] == {"shorts": 1, "views": 200, "stayed": 50, "share": 0.25}


def test_no_watch_data_or_another_kind_of_test_shows_nothing(monkeypatch):
    lab = {"id": "style-lab", "kind": "style_lab", "status": "running", "started": "2026-12-18"}
    assert mk.held(lab, ROWS, [], dt.date(2026, 12, 30)) is None
    assert mk.held(lab, ROWS, [{"video_id": "rules", "views": "93"}], dt.date(2026, 12, 30)) is None      # the old file
    assert mk.held({**lab, "kind": "subs_per_1k"}, ROWS, WATCH, dt.date(2026, 12, 30)) is None
    import outages
    monkeypatch.setattr(outages, "keep", lambda rows, **k: [r for r in rows if r["date"] != "2026-12-27"])
    assert mk.held(lab, ROWS, WATCH, dt.date(2026, 12, 30))["five_rules"]["shorts"] == 1                 # an outage day is out


def test_the_marketing_report_prints_it_best_first():
    r = mk.read(dt.date(2026, 12, 30))
    lab = next(t for t in r["tests"] if t["id"] == "style-lab")
    lab["status"], lab["held"] = "running", mk.held({**lab, "status": "running"}, ROWS, WATCH, dt.date(2026, 12, 30))
    r["tests"] = [lab]
    out = mk.markdown(r)
    assert "Stayed past the first seconds: five_rules 54% (65 of 120 views), 00 UTC control 34% (23 of 68 views)" in out


def test_the_daily_pull_fetches_and_commits_it():
    yaml = pytest.importorskip("yaml")
    text = (ROOT / ".github/workflows/pull-analytics.yml").read_text(encoding="utf-8")
    steps = next(iter(yaml.safe_load(text)["jobs"].values()))["steps"]
    step = next(s for s in steps if "scripts/retention.py" in s.get("run", ""))
    assert step["continue-on-error"] is True
    assert "data/retention.csv" in next(s["run"] for s in steps if s.get("name") == "Commit analytics")


def test_five_rules_in_the_third_slot_count_there_and_not_in_the_lab():
    rows = [{"date": "2027-01-02", "experiment": e, "video_id": v} for e, v in
            (("edit:d", "ctl"), ("style:words_on_black:w", "story"), ("style:five_rules:x", "rules"))]
    third = {"id": "third-slot-formats", "kind": "third_slot_formats", "status": "running", "started": "2026-12-17"}
    assert mk.held(third, rows, WATCH, dt.date(2027, 1, 3))["5 rules"]["share"] == 0.56
    lab = {"id": "style-lab", "kind": "style_lab", "status": "running", "started": "2026-12-18"}
    got = mk.held(lab, rows, WATCH, dt.date(2027, 1, 3))
    assert set(got) == {"words_on_black", "00 UTC control"}
    import style_lab
    assert [a["style"] for a in style_lab.lab_airings(rows)] == ["words_on_black"]
