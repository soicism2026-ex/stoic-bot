"""Days YouTube itself was not showing Shorts (src/outages.py, data/outages.json): no growth
test, winners list or prune may read the Shorts that aired on them. First use: YouTube's
Shorts outage of 2026-12-16 to 22."""
import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
import marketer as mk  # noqa: E402
import outages  # noqa: E402
import shelf  # noqa: E402


def test_the_file_is_well_formed_and_every_window_has_its_evidence():
    d = json.loads((ROOT / "data" / "outages.json").read_text(encoding="utf-8"))
    assert len(outages.windows()) == len(d["outages"]) >= 1        # none silently dropped
    for o in d["outages"]:
        assert dt.date.fromisoformat(o["from"]) <= dt.date.fromisoformat(o["to"])
        assert o["what"].strip() and o["evidence"].strip() and all(s.startswith("https://") for s in o["sources"])


def test_the_december_outage_covers_its_first_and_last_day_and_nothing_else():
    assert [outages.covers(f"2026-12-{d}") for d in (15, 16, 22, 23)] == [False, True, True, False]
    assert outages.covers(dt.date(2026, 12, 18)) and outages.covers("2026-12-18T04:13:00Z")
    assert not outages.covers("") and not outages.covers(None) and not outages.covers("soon")
    assert outages.lost_days("2026-12-18", "2026-12-31") == 5 and outages.lost_days("2026-12-17", "2026-12-31") == 6


def test_a_number_needs_every_day_up_to_its_age_to_be_fair():
    assert not outages.touches("2026-12-12", 3)          # 12, 13, 14, 15
    assert outages.touches("2026-12-13", 3)              # its third day is Dec 16
    assert not outages.touches("2026-12-14", 1) and outages.touches("2026-12-15", 1)
    assert not outages.touches("2026-12-23", 3) and not outages.touches("", 3)


def test_a_broken_or_missing_file_means_no_outage_and_never_raises(tmp_path):
    bad = tmp_path / "bad.json"
    for text in ("not json", "[]", '{"outages": [{"from": "2026-12-20", "to": "2026-12-01"}, 7, {"from": "x"}]}'):
        bad.write_text(text)
        assert outages.windows(bad) == [] and not outages.covers("2026-12-18", bad)
    assert outages.windows(tmp_path / "missing.json") == []
    rows = [{"date": "2026-12-18"}, {"date": ""}, {}]
    assert outages.keep(rows, path=bad) == rows


def test_keep_drops_only_the_outage_rows_and_keeps_undated_ones():
    rows = [{"date": "2026-12-15"}, {"date": "2026-12-19"}, {"date": ""}, {"date": "2026-12-23"}]
    assert outages.keep(rows) == [rows[0], rows[2], rows[3]]


def _analytics(vid, day, views):
    d = dt.date.fromisoformat(day)
    return [{"video_id": vid, "published_at": f"{day}T01:00:00Z", "pulled_on": (d + dt.timedelta(days=n)).isoformat(),
             "views": str(views * n), "likes": "0"} for n in range(5)]


def test_no_growth_test_reads_a_short_from_the_outage():
    v = mk.Views(_analytics("fair", "2026-12-08", 100) + _analytics("cut", "2026-12-14", 100)
                 + _analytics("lost", "2026-12-18", 2) + _analytics("after", "2026-12-23", 50))
    assert v.at_age("fair", 3) == 300 and v.at_age("after", 1) == 50
    assert v.at_age("lost", 1) is None and v.at_age("lost", 3) is None
    assert v.at_age("cut", 1) == 100 and v.at_age("cut", 3) is None      # its first day was fair, its third was not
    assert v.latest["lost"][1] == 8                                      # what it has is still on record


def test_subscribers_per_1k_leaves_out_what_the_outage_days_gained():
    days = [("2026-12-14", 100, 1000), ("2026-12-15", 102, 1500), ("2026-12-16", 102, 1510),
            ("2026-12-22", 103, 1600), ("2026-12-23", 104, 2000)]
    stats = [{"pulled_on": d, "subscribers": str(s), "total_views": str(n)} for d, s, n in days]
    got = mk.subs_per_1k(stats, dt.date(2026, 12, 14), dt.date(2026, 12, 24))
    assert (got["subs"], got["views"], got["days"]) == (3, 900, 3)       # +2 on 500, then +1 on 400
    assert got["per1k"] == 3.33


def test_the_winners_list_skips_the_outage():
    now = dt.datetime(2026, 12, 27, tzinfo=dt.timezone.utc)
    rows = [{"date": d, "experiment": f"edit:{v}", "video_id": v, "author": "Seneca"}
            for d, v in (("2026-12-12", "a"), ("2026-12-18", "b"), ("2026-12-23", "c"))]
    stats = [{"video_id": r["video_id"], "pulled_on": "2026-12-26", "views": "10",
              "published_at": f"{r['date']}T01:00:00Z"} for r in rows]
    assert {w["date"] for w in shelf.winners(rows, stats, now)} == {"2026-12-12", "2026-12-23"}


def test_the_prune_never_unlists_a_short_nobody_was_shown(monkeypatch, capsys):
    import prune_videos as pv
    monkeypatch.setattr(pv, "_load_posts_dates", lambda: {"lost": "2026-12-18", "weak": "2026-12-01"})
    monkeypatch.setattr(pv, "_load_latest_views", lambda: {
        "lost": {"views": 2, "published_at": "2026-12-18T04:00:00Z", "title": "lost", "url": ""},
        "weak": {"views": 2, "published_at": "2026-12-01T04:00:00Z", "title": "weak", "url": ""}})
    monkeypatch.setattr(pv, "_age_days", lambda p: 30.0)
    monkeypatch.setattr(pv, "_service", lambda: object())
    monkeypatch.setattr(pv, "_public_only", lambda yt, ids: set(ids))
    gone = []
    monkeypatch.setattr(pv, "_unlist", lambda yt, v: gone.append(v) or True)
    monkeypatch.setattr(pv, "_delete", lambda yt, v: gone.append(v) or True)
    try:
        pv.main()
    except SystemExit:
        pass
    assert gone == ["weak"], capsys.readouterr().out
