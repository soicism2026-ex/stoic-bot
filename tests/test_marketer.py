"""Cicero, the marketer (owner 2026-11-03: "Hire a marketing professional").

He reads how the channel reaches people, proposes one test at a time, and
ships nothing without the owner's yes."""
import datetime as dt
import json
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import hq_snapshot as hq  # noqa: E402
import marketer as mk  # noqa: E402

TODAY = dt.date(2026, 11, 3)


def _analytics(rows):
    """rows: (video, published 'YYYY-MM-DDTHH:MM', [(age_days, views, likes)])"""
    out = []
    for vid, pub, snaps in rows:
        day = dt.date.fromisoformat(pub[:10])
        for age, views, likes in snaps:
            out.append({"video_id": vid, "published_at": pub + ":00Z", "views": str(views), "likes": str(likes),
                        "pulled_on": (day + dt.timedelta(days=age)).isoformat()})
    return out


def test_views_are_read_at_the_age_asked_for():
    v = mk.Views(_analytics([("a", "2026-10-30T01:00", [(0, 10, 0), (1, 200, 9), (4, 250, 12)])]))
    assert v.at_age("a", 1) == 200 and v.at_age("a", 3) == 250 and v.at_age("a", 9) is None
    assert v.at_age("missing", 1) is None
    assert v.latest["a"] == ("2026-11-03", 250, 12)


def test_the_funnel_compares_this_week_with_last():
    stats = []
    for i in range(15):
        day = (TODAY - dt.timedelta(days=14 - i)).isoformat()
        stats.append({"pulled_on": day, "subscribers": str(200 + i), "total_views": str(10_000 + 300 * i)})
    stats.append({"pulled_on": TODAY.isoformat(), "subscribers": "214", "total_views": "14200"})  # last row of a day wins
    f = mk.funnel(stats, mk.Views([]), TODAY)
    assert f["subscribers"] == 214 and f["viewsPerDayBefore"] == 300
    assert f["viewsPerDay"] == round((14200 - (10_000 + 300 * 7)) / 7)
    assert f["subsPerDay"] == 1.0 and f["subsPer1kViews"] == round(1000 * 1.0 / ((14200 - 12100) / 7), 1)


def test_reach_by_upload_hour_is_judged_against_the_week():
    rows, posts = [], []
    for d in range(10):
        day = dt.date(2026, 10, 10) + dt.timedelta(days=d)
        rows.append((f"e{d}", f"{day}T01:00", [(1, 300, 10)]))     # evening Shorts do well
        rows.append((f"a{d}", f"{day}T16:00", [(1, 50, 2)]))       # afternoon Shorts don't
        posts += [{"date": day.isoformat(), "video_id": f"e{d}"}, {"date": day.isoformat(), "video_id": f"a{d}"}]
    bands = {b["band"]: b for b in mk.hour_bands(posts, mk.Views(_analytics(rows)))}
    assert bands["00-03"]["lift"] > 1.4 and bands["16-19"]["lift"] < 0.6
    assert bands["16-19"]["stalled"] == 10 and bands["00-03"]["stalled"] == 0


def test_a_posting_time_test_uses_the_days_first_short_as_its_control():
    rows, posts = [], []
    for d in range(20):
        day = dt.date(2026, 10, 19) + dt.timedelta(days=d)
        later = 300 if day >= dt.date(2026, 10, 29) else 120       # the change starts on 10-29
        rows.append((f"f{d}", f"{day}T01:00", [(1, 300, 0)]))
        rows.append((f"s{d}", f"{day}T{'08' if later == 300 else '16'}:00", [(1, later, 0)]))
        posts += [{"date": day.isoformat(), "video_id": f"f{d}"}, {"date": day.isoformat(), "video_id": f"s{d}"}]
    views = mk.Views(_analytics(rows))
    test = {"id": "t", "kind": "second_vs_first", "baselineSince": "2026-10-19", "status": "running",
            "started": "2026-10-29"}
    got = mk.judge(test, posts, views, dt.date(2026, 11, 12))
    assert got["before"] == {"days": 10, "median": 0.4}
    assert got["during"]["median"] == 1.0 and got["during"]["days"] == 10
    assert got["ratio"] == 2.5 and got["verdict"] == "win" and "change" not in got
    early = mk.judge(test, posts, views, dt.date(2026, 11, 5))
    assert "verdict" not in early                                    # not 14 days yet
    proposed = mk.judge({**test, "status": "proposed", "started": None}, posts, views, TODAY)
    assert proposed["before"]["days"] == 15 and "during" not in proposed


def test_the_ledger_proposes_before_it_ships():
    ledger = json.loads((ROOT / "data" / "marketing_tests.json").read_text())
    first = ledger["tests"][0]
    assert first["id"] == "second-post-morning" and first["kind"] == "second_vs_first"
    assert first["ask"] == "post-times"                              # the HQ question it waits on
    for t in ledger["tests"]:
        assert t["status"] in ("proposed", "queued", "running", "done", "declined")
        assert t.get("started") or t["status"] in ("proposed", "queued", "declined"), t["id"]
        for k in ("question", "change", "why", "measure"):
            assert t[k], (t["id"], k)
    assert {t["id"] for t in ledger["tests"]} >= {"pinned-question", "playlists"}   # ideas became tests
    # the third Short became a running test on 2026-11-13 (the owner's Go): it left the ideas list
    assert any(t["id"] == "third-short" and t["status"] in ("running", "done") for t in ledger["tests"])


def test_the_read_is_written_for_people_and_for_the_hq(tmp_path, monkeypatch):
    r = mk.read(today=TODAY)
    md = mk.markdown(r)
    for h in ("## The funnel", "## Reach by upload hour (UTC)", "## Tests"):
        assert h in md
    assert "free, no paid API" in md
    assert "views a day" in mk.note(r)
    monkeypatch.setattr(hq, "DATA", tmp_path)
    (tmp_path / "marketing.json").write_text(json.dumps({"note": "323 views a day"}))
    run = {"path": ".github/workflows/marketing.yml", "status": "completed", "conclusion": "success",
           "created_at": "2026-11-03T10:31:00Z"}
    bot = next(b for b in hq.bots([run], dt.datetime(2026, 11, 3, 12, tzinfo=dt.timezone.utc), "",
                                  fetch_missing=False) if b["id"] == "marketer")
    assert bot["note"] == "323 views a day" and bot["workflow"] == "marketing.yml"


def test_cicero_works_for_free_every_day_and_shows_in_the_hq():
    src = (ROOT / ".github" / "workflows" / "marketing.yml").read_text()
    wf = yaml.safe_load(src)
    assert wf["name"] == "marketing" and {c["cron"] for c in wf[True]["schedule"]} == {"30 10 * * *"}
    assert "scripts/marketer.py --write" in src and "secrets." not in src
    hs = (ROOT / ".github" / "workflows" / "hq-status.yml").read_text()
    assert "marketing]" in hs and '"marketing.yml"' in hs
    page = (ROOT / "hq" / "forged-hq.html").read_text(encoding="utf-8")
    assert 'marketer: { name: "Cicero", title: "Marketing", sprite: "orator"' in page
    assert "\n    orator: [" in page


# ------------------------------------------- "Get everyone working harder" (2026-11-06)

def test_the_description_test_compares_the_new_style_with_the_weeks_before():
    """2026-11-06: the owner wants his description style on every Short, so
    the Shorts before it are the control, each sorted by its own description."""
    start = dt.date(2026, 11, 6)
    posts, analytics = [], []
    for d in range(-14, 14):
        day = start + dt.timedelta(days=d)
        new = d >= 1                           # the first Short of the start day went out the old way
        posts.append({"date": day.isoformat(), "video_id": f"v{d}", "experiment": f"edit:e{d}",
                      "caption": ("Para.\n\n" + mk.NEW_STYLE + " Why? Share your thoughts in the comments.")
                      if new else "Hook.\n\nQuote."})
        # the channel's own comment is 1 of the count on every Short
        analytics.append({"video_id": f"v{d}", "pulled_on": (day + dt.timedelta(days=3)).isoformat(),
                          "views": "200", "likes": "10", "comments": str(1 + (1 if new else 0))})
    posts.append({"date": "2026-11-07", "video_id": "s", "experiment": "story:x", "caption": mk.NEW_STYLE})
    test = {"id": "pinned-question", "kind": "pinned_question", "status": "running", "started": start.isoformat()}
    got = mk.judge(test, posts, mk.Views(analytics), dt.date(2026, 11, 20), analytics, [])
    arms = got["during"]["arms"]
    assert arms["new style"] == {"shorts": 13, "views": 2600, "comments": 13, "likes": 130, "per1k": 5.0,
                                 "likesPer100": 5.0}
    assert arms["old style"]["shorts"] == 15 and arms["old style"]["comments"] == 0
    assert got["before"] == arms["old style"] and got["verdict"] == "win"
    assert "verdict" not in mk.judge(test, posts, mk.Views(analytics), dt.date(2026, 11, 19), analytics, [])
    flat = [dict(a, comments="1") for a in analytics]                        # nobody answers
    assert mk.judge(test, posts, mk.Views(flat), dt.date(2026, 11, 20), flat, [])["verdict"] == "loss"
    proposed = mk.judge({**test, "status": "proposed", "started": None}, posts, mk.Views(analytics),
                        dt.date(2026, 11, 6), analytics, [])
    assert "during" not in proposed and proposed["before"]["shorts"] == 14


def test_cicero_and_the_producer_mark_the_new_style_the_same_way():
    sys.path.insert(0, str(ROOT / "src"))
    import edits  # noqa: PLC0415
    assert mk.NEW_STYLE == edits.QUESTION_MARK
    assert mk.style_of({"caption": edits.QUESTION_LINE.format(question="Why?")}) == "new style"
    assert mk.style_of({"caption": "Hook.\n\nQuote"}) == mk.style_of({}) == "old style"


def test_the_playlist_test_reads_the_traffic_source_share():
    start = dt.date(2026, 11, 10)
    rows = []
    for d in range(-14, 14):
        day = (start + dt.timedelta(days=d)).isoformat()
        rows.append({"date": day, "source": "SHORTS", "views": "400"})
        rows.append({"date": day, "source": "PLAYLIST", "views": "20" if d >= 0 else "0"})
    test = {"id": "playlists", "kind": "traffic_source", "source": "PLAYLIST", "status": "running",
            "started": start.isoformat()}
    got = mk.judge(test, [], mk.Views([]), dt.date(2026, 11, 25), [], rows)
    assert got["before"]["share"] == 0.0 and got["during"]["share"] == round(20 / 420, 4)
    assert got["verdict"] == "win"


def test_the_owner_said_yes_to_tests_2_and_3_on_2026_11_06():
    ledger = json.loads((ROOT / "data" / "marketing_tests.json").read_text())
    by_id = {t["id"]: t for t in ledger["tests"]}
    two = by_id["pinned-question"]
    assert two["kind"] == "pinned_question" and two["ask"] == "pinned-question"
    assert two["status"] in ("running", "done") and two["started"] == "2026-11-06" and "inspiration" in two["approved"]
    assert by_id["playlists"]["kind"] == "traffic_source" and by_id["playlists"]["source"] == "PLAYLIST"
    assert by_id["playlists"]["status"] in ("running", "done") and by_id["playlists"]["started"] == "2026-11-06"
    assert by_id["second-post-morning"]["status"] in ("running", "done") and by_id["second-post-morning"]["started"] == "2026-11-06"
    # judged 2026-11-20: the second Short at 07:00 won and stays; the question loss is not reverted
    assert by_id["second-post-morning"]["verdict"] == "win" and by_id["playlists"]["adopted"] == "yes"
    assert two["verdict"] == "loss" and two["ended"] == "2026-11-20"


def test_the_read_shows_who_watches(tmp_path, monkeypatch):
    monkeypatch.setattr(mk, "DATA", tmp_path)
    (tmp_path / "audience.json").write_text(json.dumps({
        "pulled_on": "2026-11-06", "countries": [{"key": "US", "views": 500, "share": 0.4}],
        "sources": [{"key": "SHORTS", "views": 1100, "share": 0.9}], "subscribed": [],
        "searchTermsAllTime": [{"key": "stoicism", "views": 30, "share": 0.75}]}))
    md = mk.markdown({**mk.read(today=TODAY), "audience": mk.audience()})
    assert "## Who watches" in md and "US 40%" in md and "SHORTS 90%" in md
    assert '"stoicism" (30)' in md


def test_cicero_measures_his_tests_against_the_owners_goal(tmp_path, monkeypatch):
    """2026-11-07: "something we can work towards instead of aimlessly trying things"."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import goals as gl  # noqa: PLC0415
    r = mk.read(today=TODAY)
    assert "## The goal" in mk.markdown(r)
    if r["goal"].get("chosen") is None:
        assert "No goal picked yet" in mk.markdown(r)
    picked = {**json.loads((ROOT / "data" / "goals.json").read_text()), "chosen": "million"}
    (tmp_path / "goals.json").write_text(json.dumps(picked))
    monkeypatch.setattr(gl, "GOALS", tmp_path / "goals.json")
    r = mk.read(today=TODAY)
    md = mk.markdown(r)
    assert "**A million views and 1,000 subscribers in 2027**" in md and "Views in 2027" in md
    assert "Next checkpoint 2027-03-31" in md and "goal: " in mk.note(r)



def test_the_new_look_is_judged_by_age_matched_views_before_and_after():
    """Test 5 (owner 2026-11-11: "Switch to the new look"): every Short carries
    it, so the 14 days before are the control, each Short at 3 days old."""
    rows, posts = [], []
    for i in range(14):
        day = dt.date(2026, 10, 29) + dt.timedelta(days=i)                    # before: 200 views at 3 days
        rows.append((f"b{i}", f"{day}T03:00", [(0, 5, 0), (3, 200, 5)]))
        posts.append({"date": day.isoformat(), "video_id": f"b{i}", "experiment": "edit:x"})
    for i in range(14):
        day = dt.date(2026, 11, 12) + dt.timedelta(days=i)                    # after: 300
        rows.append((f"a{i}", f"{day}T03:00", [(0, 5, 0), (3, 300, 9)]))
        posts.append({"date": day.isoformat(), "video_id": f"a{i}", "experiment": "edit:x"})
    posts.append({"date": "2026-11-13", "video_id": "s1", "experiment": "story:y"})   # not an edit: ignored
    views = mk.Views(_analytics(rows))
    test = {"id": "new-look", "kind": "views_before_after", "age": 3, "status": "running", "started": "2026-11-12"}
    got = mk.judge(test, posts, views, dt.date(2026, 11, 29))
    assert got["before"] == {"shorts": 14, "median": 200}
    assert got["during"]["shorts"] == 14 and got["ratio"] == 1.5 and got["verdict"] == "win"
    assert "change" not in got                                               # the ledger's description stays
    early = mk.judge(test, posts, views, dt.date(2026, 11, 20))
    assert "verdict" not in early and early["during"]["median"] == 300
    ledger = json.loads((ROOT / "data" / "marketing_tests.json").read_text(encoding="utf-8"))
    t = next(t for t in ledger["tests"] if t["id"] == "new-look")
    assert t["kind"] == "views_before_after" and t["status"] in ("running", "done") and t["started"] == "2026-11-12"


# ---- test "hard-hooks": the hookSet against the same days' other Shorts ------

def _hs_world(hooks=None, set_views=(400, 600), other_views=(100, 100)):
    """Three air days (Dec 6-8): per day one hookSet Short and one other."""
    quotes = [{"id": f"q{i}", "hook": f"Hard hook {i}?", "hookSet": "hard-1"} for i in range(3)]
    quotes += [{"id": f"o{i}", "hook": "Plain"} for i in range(3)]
    rows, posts = [], []
    for i in range(3):
        day = dt.date(2026, 12, 6) + dt.timedelta(days=i)
        for vid, exp, hook, v1, v3 in ((f"h{i}", f"edit:q{i}", (hooks or {}).get(i, f"Hard hook {i}?"),
                                        set_views[0], set_views[1]),
                                       (f"o{i}", f"edit:o{i}", "Plain", other_views[0], other_views[1])):
            rows.append((vid, f"{day}T07:00", [(1, v1, 0), (3, v3, 0)]))
            posts.append({"date": day.isoformat(), "video_id": vid, "experiment": exp, "hook": hook})
    return quotes, posts, mk.Views(_analytics(rows))


def test_only_shorts_that_aired_with_the_shelf_hook_count():
    quotes, posts, views = _hs_world(hooks={0: "  hard HOOK 0? ", 1: "“Hard hook 1?”"})
    got = mk.hookset_same_day(posts, views, quotes, "hard-1", dt.date(2026, 12, 6), dt.date(2026, 12, 20))
    assert got["day1"]["set"]["shorts"] == 3 and got["replaced"] == []      # case, space, quotes normalised
    assert got["day3"]["set"]["median"] == 600 and got["day3"]["others"]["median"] == 100
    assert got["day3"]["ratio"] == 6.0 and got["days"] == 3


def test_a_replaced_hook_is_excluded_and_listed_not_counted_as_other():
    quotes, posts, views = _hs_world(hooks={0: "Stuck in a time loop?"})
    got = mk.hookset_same_day(posts, views, quotes, "hard-1", dt.date(2026, 12, 6), dt.date(2026, 12, 20))
    assert got["day1"]["set"]["shorts"] == 2 and got["day1"]["others"]["shorts"] == 2   # not 3: h0 is not "other"
    assert got["replaced"] == [{"date": "2026-12-06", "id": "q0", "aired": "Stuck in a time loop?",
                                "shelf": "Hard hook 0?"}]


def test_the_others_are_the_shorts_of_the_same_days_only():
    quotes, posts, views = _hs_world()
    rows = _analytics([("far", "2026-12-20T07:00", [(1, 9999, 0), (3, 9999, 0)]),
                       ("dayless", "2026-12-12T07:00", [(1, 9999, 0), (3, 9999, 0)])])
    views = mk.Views(_analytics([(f"{k}{i}", f"{dt.date(2026, 12, 6) + dt.timedelta(days=i)}T07:00",
                                  [(1, v, 0), (3, v, 0)]) for k, v in (("h", 500), ("o", 100)) for i in range(3)])
                     .__add__(rows))
    posts += [{"date": "2026-12-20", "video_id": "far", "experiment": "edit:o0", "hook": "Plain"},
              {"date": "2026-12-12", "video_id": "dayless", "experiment": "edit:o1", "hook": "Plain"}]
    got = mk.hookset_same_day(posts, views, quotes, "hard-1", dt.date(2026, 12, 6), dt.date(2026, 12, 25))
    assert got["day3"]["others"] == {"shorts": 3, "median": 100} and got["day3"]["ratio"] == 5.0


def test_the_hookset_verdict_needs_enough_shorts_and_waits_for_the_end():
    quotes, posts, views = _hs_world()
    test = {"id": "hard-hooks", "kind": "hookset_same_day", "hookSet": "hard-1", "status": "running",
            "started": "2026-12-06", "end": "2026-12-08"}
    early = mk.judge(test, posts, views, dt.date(2026, 12, 7), quotes=quotes)
    assert "verdict" not in early and early["during"]["day3"]["set"]["shorts"] >= 1
    few = mk.judge({**test, "end": "2026-12-20"}, posts, views, dt.date(2026, 12, 21), quotes=quotes)
    assert few["verdict"] == "inconclusive"                                  # 3 Shorts a side < 7
    many_q, many_p = list(quotes), list(posts)
    rows = []
    for i in range(3, 10):
        day = dt.date(2026, 12, 6) + dt.timedelta(days=i)
        many_q.append({"id": f"q{i}", "hook": f"Hard hook {i}?", "hookSet": "hard-1"})
        for vid, exp, hook, n in ((f"h{i}", f"edit:q{i}", f"Hard hook {i}?", 400), (f"o{i}", "edit:o0", "Plain", 100)):
            rows.append((vid, f"{day}T07:00", [(1, n, 0), (3, n, 0)]))
            many_p.append({"date": day.isoformat(), "video_id": vid, "experiment": exp, "hook": hook})
    v2 = mk.Views(_analytics(rows) + [r for r in _analytics([(f"{k}{i}", f"{dt.date(2026, 12, 6) + dt.timedelta(days=i)}T07:00",
                                       [(1, n, 0), (3, n, 0)]) for k, n in (("h", 400), ("o", 100)) for i in range(3)])])
    big = mk.judge({**test, "end": "2026-12-20"}, many_p, v2, dt.date(2026, 12, 21), quotes=many_q)
    assert big["verdict"] == "win" and big["ratio"] == 4.0 and big["during"]["day3"]["set"]["shorts"] == 10
    assert test["id"] == big["id"] and "change" not in big                   # the ledger's description is not clobbered


def test_the_real_hard_hooks_entry_loads_validates_and_prints():
    ledger = json.loads((ROOT / "data" / "marketing_tests.json").read_text(encoding="utf-8"))
    t = next(t for t in ledger["tests"] if t["id"] == "hard-hooks")
    assert t["kind"] == "hookset_same_day" and t["hookSet"] == "hard-1" and t["status"] == "running"
    assert t["started"] == "2026-12-06" and t["end"] == "2027-01-10" and t["ask"] == "idea-hard-hooks"
    quotes = json.loads((ROOT / "data" / "edit_quotes.json").read_text(encoding="utf-8"))
    assert sum(1 for q in quotes if q.get("hookSet") == "hard-1") == 14
    got = mk.judge(t, [], mk.Views([]), dt.date(2026, 12, 7), quotes=quotes)
    assert got["hookSet"] == "hard-1" and "verdict" not in got
    r = mk.read(dt.date(2026, 12, 7))
    text = mk.markdown(r)
    assert "hookSet hard-1" in text or "No hard-1 Short" in text
    assert "small_things_first" in text                                      # the replaced hook is listed
    assert "Change: 14 hooks" in text                                        # the description survives


# ---- the ledger's words stay words: the judged number is `ratio` -------------
# read() lays judge()'s keys over each ledger entry, whose `change` is the
# test's description. A judge that wrote its ratio under "change" replaced
# "Every Short ends with ..." with 0.22 in the read (fixed 2026-12-07).

def _read_of(tests):
    """The smallest read markdown() takes."""
    return {"updated": "2026-12-06", "funnel": {}, "hours": [], "audience": None, "goal": {},
            "tests": tests, "next": []}


def test_subscribers_per_1000_views_are_judged_14_days_against_14():
    """Tests follow-line and subscribe-line (kind subs_per_1k): subscribers
    gained per 1,000 views from the daily channel totals, the 14 days from the
    start against the 14 before."""
    start = dt.date(2026, 11, 22)
    stats, subs, views = [], 300, 100_000
    for i in range(-14, 15):                                   # one snapshot a day, Nov 8 to Dec 6
        stats.append({"pulled_on": (start + dt.timedelta(days=i)).isoformat(),
                      "subscribers": str(subs), "total_views": str(views)})
        subs += 1 if i < 0 else 3                              # 1 a day before the start, 3 from it
        views += 1000
    test = {"id": "follow-line", "kind": "subs_per_1k", "status": "running", "started": start.isoformat(),
            "question": "Does a follow line turn more viewers into subscribers?",
            "change": "The last line of every description: \"Follow for tomorrow's.\"", "why": "w", "measure": "m"}
    got = mk.judge(test, [], mk.Views([]), dt.date(2026, 12, 6), stats=stats)
    assert got["before"] == {"days": 14, "subs": 13, "views": 13_000, "per1k": 1.0}
    assert got["during"] == {"days": 15, "subs": 42, "views": 14_000, "per1k": 3.0, "ends": "2026-12-06"}
    assert got["ratio"] == 3.0 and got["verdict"] == "win" and "change" not in got
    early = mk.judge(test, [], mk.Views([]), dt.date(2026, 11, 30), stats=stats)
    assert early["ratio"] == 3.0 and "verdict" not in early                  # a number so far, no verdict yet
    flat = [dict(r, subscribers="400") if r["pulled_on"] >= start.isoformat() else r for r in stats]
    lost = mk.judge(test, [], mk.Views([]), dt.date(2026, 12, 6), stats=flat)
    assert lost["ratio"] == 0.0 and lost["verdict"] == "loss"               # nobody subscribed: still a number
    md = mk.markdown(_read_of([{**test, **lost}]))
    assert f"- Change: {test['change']}\n" in md
    assert "- Before: 1.0 subscribers per 1,000 views (13 on 13,000 views over 14 days)\n" in md
    assert "- During: 0.0 subscribers per 1,000 views (0 on 14,000 views over 15 days, ends 2026-12-06)\n" in md
    assert "- Ratio: **0.0x** (during over before; 1.2x or more is a win, 0.85x or less a loss)\n" in md
    assert "- Verdict: **loss**\n" in md


def _every_kind():
    """One small channel that gives every kind of test that computes a number
    its number, judged on Dec 3: two Shorts a day in October (second_vs_first),
    three a day in November (third_vs_others, views_before_after and, with a
    hard-1 hook on the 07:00 Short from Nov 15, hookset_same_day), the daily
    channel totals (subs_per_1k) and the traffic sources (traffic_source, which
    has no ratio), plus a test the ledger already closed."""
    rows, posts, stats, sources = [], [], [], []
    for i in range(28):                                        # Oct 1-28: the second Short 0.4x, then 1.0x
        day = dt.date(2026, 10, 1) + dt.timedelta(days=i)
        for vid, hh, n in ((f"f{i}", "01", 300), (f"s{i}", "07", 120 if i < 14 else 300)):
            rows.append((vid, f"{day}T{hh}:00", [(1, n, 3)]))
            posts.append({"date": day.isoformat(), "video_id": vid, "experiment": "edit:oct"})
    quotes = [{"id": f"h{k}", "hook": f"Hard hook {k}?", "hookSet": "hard-1"} for k in range(14)]
    for i in range(28):                                        # Nov 1-28: all 300, then 300 / 900 / 450
        day = dt.date(2026, 11, 1) + dt.timedelta(days=i)
        late = i >= 14
        for vid, hh, n, exp, hook in (
                (f"m{i}", "01", 300, "edit:plain", "Plain"),
                (f"h{i}", "07", 900 if late else 300, f"edit:h{i - 14}" if late else "edit:plain",
                 f"Hard hook {i - 14}?" if late else "Plain"),
                (f"e{i}", "19", 450 if late else 300, "edit:plain", "Plain")):
            rows.append((vid, f"{day}T{hh}:00", [(1, n, 3), (3, n, 9)]))
            posts.append({"date": day.isoformat(), "video_id": vid, "experiment": exp, "hook": hook})
        sources += [{"date": day.isoformat(), "source": "SHORTS", "views": "400"},
                    {"date": day.isoformat(), "source": "PLAYLIST", "views": "20" if late else "0"}]
    subs, views = 300, 100_000
    for i in range(29):                                        # Nov 1-29: 1 subscriber per 1,000 views, then 2
        stats.append({"pulled_on": (dt.date(2026, 11, 1) + dt.timedelta(days=i)).isoformat(),
                      "subscribers": str(subs), "total_views": str(views)})
        subs += 1 if i < 14 else 2
        views += 1000

    def entry(id_, kind, **kw):
        return {"id": id_, "kind": kind, "status": "running", "question": f"Does {id_} work?",
                "change": f"What {id_} changed, in words: one line for the owner.", "why": f"Why {id_}.",
                "measure": f"How {id_} is judged.", **kw}
    ledger = {"tests": [
        entry("second", "second_vs_first", baselineSince="2026-10-01", started="2026-10-15"),
        entry("third", "third_vs_others", baselineSince="2026-11-01", started="2026-11-15", end="2026-11-28", age=3),
        entry("look", "views_before_after", started="2026-11-15", age=3),
        entry("hooks", "hookset_same_day", hookSet="hard-1", started="2026-11-15", end="2026-11-28", age=3),
        entry("subs", "subs_per_1k", started="2026-11-15"),
        entry("playlists", "traffic_source", source="PLAYLIST", started="2026-11-15"),
        entry("closed", "views_before_after", status="done", started="2026-11-01", verdict="win",
              result="Median views 450 vs 300 before: 1.5x."),
    ], "next": []}
    world = {"posts.csv": posts, "analytics.csv": _analytics(rows), "channel_stats.csv": stats,
             "traffic_sources.csv": sources}
    return ledger, world, quotes


def test_every_judged_test_keeps_its_description_and_shows_its_ratio(tmp_path, monkeypatch):
    ledger, world, quotes = _every_kind()
    monkeypatch.setattr(mk, "DATA", tmp_path)                                # no audience.json; the hookSet's shelf:
    (tmp_path / "edit_quotes.json").write_text(json.dumps(quotes), encoding="utf-8")
    monkeypatch.setattr(mk, "load_tests", lambda: ledger)
    monkeypatch.setattr(mk, "_rows", lambda name: world.get(name, []))
    r = mk.read(dt.date(2026, 12, 3))
    got = {t["id"]: t for t in r["tests"]}
    for t in ledger["tests"]:
        assert got[t["id"]]["change"] == t["change"], t["id"]                # the ledger's words, never a number
        assert {k: got[t["id"]][k] for k in ("question", "why", "measure")} == {k: t[k] for k in ("question", "why", "measure")}
    assert {k: got[k].get("ratio") for k in got} == {"second": 2.5, "third": 0.75, "look": 1.5, "hooks": 2.4,
                                                     "subs": 2.0, "playlists": None, "closed": None}
    assert {k: got[k].get("verdict") for k in got} == {"second": "win", "third": "loss", "look": "win",
                                                       "hooks": "win", "subs": "win", "playlists": "win",
                                                       "closed": "win"}
    assert json.loads(json.dumps(r, ensure_ascii=False))["tests"] == r["tests"]      # as written for the HQ
    md = mk.markdown(r)
    for t in ledger["tests"]:
        assert f"- Change: {t['change']}\n" in md, t["id"]
    assert md.count("- Ratio: **") == 5
    assert "- Ratio: **2.5x** (during over before; 1.2x or more is a win, 0.85x or less a loss)\n" in md
    assert "- Ratio: **0.75x** (during over before; " in md
    assert ("- Ratio: **2.4x** (the hard-1 Shorts over the same days' others, at 3 days; "
            "1.2x or more is a win, 0.85x or less a loss)\n") in md
    verdicts = [x for x in md.splitlines() if x.startswith("- Verdict:")]
    assert len(verdicts) == 7 and set(verdicts) == {"- Verdict: **win**", "- Verdict: **loss**"}   # no words in it
    assert "- Result: Median views 450 vs 300 before: 1.5x.\n" in md


def test_no_judge_branch_writes_the_ledgers_words():
    """At the source, so a kind no test here builds a world for yet is held to
    it too: the number goes under `ratio`, the ledger's words stay its own."""
    import inspect  # noqa: PLC0415
    src = inspect.getsource(mk.judge)
    for word in ("question", "change", "why", "measure", "result"):
        assert f'out["{word}"]' not in src and f"out['{word}']" not in src, word


# ---- test "third-slot-formats": the third-slot lists and stories against the third posts before ----

def _third_world(n_before=14, n_new=14, before_v=(100, 100), new=None):
    """Before: three posts a day (Nov 29 - Dec 12 by default), the third is the one measured, the
    first two are huge decoys. New: from Dec 17, a list or a story on each day's third row."""
    rows, posts = [], []
    for i in range(n_before):
        day = dt.date(2026, 12, 3) + dt.timedelta(days=i)
        for j in range(3):
            vid, v = f"p{i}{j}", (9999, 9999) if j < 2 else before_v
            rows.append((vid, f"{day}T0{j * 4}:00", [(1, v[0], 0), (3, v[1], 0)]))
            posts.append({"date": day.isoformat(), "video_id": vid, "experiment": "edit:x"})
    for i in range(n_new):
        day = dt.date(2026, 12, 17) + dt.timedelta(days=i)
        kind, pre, v = (("list", "list:", (300, 400)) if i % 2 == 0 else ("story", "story3:", (200, 800)))
        for j in range(3):
            vid = f"n{i}{j}"
            if j == 2:
                rows.append((vid, f"{day}T08:00", [(1, v[0], 0), (3, v[1], 0)]))
                posts.append({"date": day.isoformat(), "video_id": vid, "experiment": f"{pre}t{i}"})
            else:
                rows.append((vid, f"{day}T0{j * 4}:00", [(1, 9999, 0), (3, 9999, 0)]))
                posts.append({"date": day.isoformat(), "video_id": vid, "experiment": "edit:y"})
    return posts, mk.Views(_analytics(rows))


def test_third_slot_posts_are_classified_by_experiment_prefix():
    assert mk.third_slot_kind("list:ten-things") == "lists"
    assert mk.third_slot_kind("story3:regulus") == "stories"
    for other in ("edit:q1", "story:y", "stories:z", "", None, "xlist:a"):
        assert mk.third_slot_kind(other) is None


def test_the_before_set_is_the_third_post_of_each_air_day_only():
    posts, views = _third_world()
    got = mk.third_slot_formats(posts, views, dt.date(2026, 12, 17), dt.date(2026, 12, 31))
    assert got["day3"]["before"] == {"shorts": 14, "median": 100}            # not the 9999 decoys
    assert got["day1"]["before"]["shorts"] == 14
    # the window is the 14 days before `started`: a third post 15 days back, and one on a 2-post day, are out
    extra = [("old3", "2026-12-02T08:00", [(1, 5, 0), (3, 5, 0)]), ("two2", "2026-12-04T08:00", [(1, 5, 0), (3, 5, 0)])]
    posts = posts + [{"date": "2026-12-02", "video_id": f"o{j}", "experiment": "edit:x"} for j in range(2)] + \
        [{"date": "2026-12-02", "video_id": "old3", "experiment": "edit:x"}]
    views = mk.Views(_analytics(extra))
    only_old = mk.third_slot_formats(posts, views, dt.date(2026, 12, 17), dt.date(2026, 12, 31))
    assert only_old["day3"]["before"] == {"shorts": 0, "median": None}


def test_the_new_side_splits_lists_from_stories_directional_only():
    posts, views = _third_world()
    got = mk.third_slot_formats(posts, views, dt.date(2026, 12, 17), dt.date(2026, 12, 31))
    d3 = got["day3"]
    assert d3["lists"] == {"shorts": 7, "median": 400} and d3["stories"] == {"shorts": 7, "median": 800}
    assert d3["third"]["shorts"] == 14 and d3["third"]["median"] == 600     # median of 7x400 and 7x800
    assert d3["ratio"] == 6.0 and got["day1"]["ratio"] == 2.5               # day 1: 300/200 -> median 250 over 100
    assert "change" not in d3


def test_the_third_slot_verdict_waits_for_the_end_and_needs_enough_shorts():
    posts, views = _third_world()
    test = {"id": "third-slot-formats", "kind": "third_slot_formats", "status": "running",
            "started": "2026-12-17", "end": "2026-12-31"}
    early = mk.judge(test, posts, views, dt.date(2026, 12, 23))
    assert "verdict" not in early and early["ratio"] == 4.0 and early["during"]["day3"]["third"]["shorts"] == 7
    done = mk.judge(test, posts, views, dt.date(2027, 1, 1))
    assert done["verdict"] == "win" and done["ratio"] == 6.0 and "change" not in done
    few_posts, few_views = _third_world(n_new=3)
    assert mk.judge(test, few_posts, few_views, dt.date(2027, 1, 1))["verdict"] == "inconclusive"
    thin_posts, thin_views = _third_world(n_before=3)
    assert mk.judge(test, thin_posts, thin_views, dt.date(2027, 1, 1))["verdict"] == "inconclusive"
    lose_posts, lose_views = _third_world(before_v=(5000, 5000))
    assert mk.judge(test, lose_posts, lose_views, dt.date(2027, 1, 1))["verdict"] == "loss"


def test_the_real_third_slot_entry_loads_validates_and_prints():
    ledger = json.loads((ROOT / "data" / "marketing_tests.json").read_text(encoding="utf-8"))
    t = next(t for t in ledger["tests"] if t["id"] == "third-slot-formats")
    assert t["kind"] == "third_slot_formats" and t["status"] == "running"
    assert t["started"] == "2026-12-17" and t["end"] == "2027-01-06" and "Okay, do it" in t["approved"] and t["judgedOn"] == "lists"
    for k in ("question", "change", "why", "measure"):
        assert t[k]
    got = mk.judge(t, [], mk.Views([]), dt.date(2026, 12, 17))
    assert got["ratio"] is None and "verdict" not in got
    text = mk.markdown(mk.read(dt.date(2026, 12, 17)))
    assert "Do lists and one-minute true stories" in text  # the numbers under it follow the live posts, so are not pinned here
    posts, views = _third_world()
    shown = {**t, **mk.judge(t, posts, views, dt.date(2026, 12, 23))}
    r = mk.read(dt.date(2026, 12, 23))
    r["tests"] = [shown]
    out = mk.markdown(r)
    assert "Judged on the lists: lists 400 over 4, stories 800 over 3 (" in out


def test_the_third_slot_is_judged_on_its_lists_once_the_stories_are_paused():
    """Owner, 2026-12-28 (his Duet chat): lists only in the 08 UTC slot; the verdict still runs, on the lists."""
    posts, views = _third_world()
    test = {"id": "third-slot-formats", "kind": "third_slot_formats", "status": "running",
            "started": "2026-12-17", "end": "2026-12-31", "judgedOn": "lists"}
    gone = [r for r in posts if r["experiment"].startswith("list:")][:2]
    posts_ = [r for r in posts if r not in gone]                         # 2 lists at 400, 3 stories at 800
    both = mk.judge({**test, "judgedOn": None}, posts_, views, dt.date(2026, 12, 23))
    lists = mk.judge(test, posts_, views, dt.date(2026, 12, 23))
    assert (both["ratio"], lists["ratio"], lists["during"]["day3"]["listsRatio"]) == (8.0, 4.0, 4.0)
    # with too few lists there is no verdict, however many stories aired
    few = [r for r in posts if not r["experiment"].startswith("list:")]
    assert mk.judge(test, few, views, dt.date(2027, 1, 2))["verdict"] == "inconclusive"
