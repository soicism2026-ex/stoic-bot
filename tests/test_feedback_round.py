"""The feedback round (owner 2026-12-02): Shorts airing 2026-12-02..04 ask the
audience what they enjoyed and want next; their comments are kept (no names)
and digested. Off outside the window, byte-for-byte as before."""
import csv
import datetime as dt
import importlib
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import audience_comments as ac  # noqa: E402
import daily_post  # noqa: E402
import edits  # noqa: E402
import feedback_ask as fa  # noqa: E402
import journal_cta  # noqa: E402
import tts  # noqa: E402
import feedback_digest as fd  # noqa: E402

QUOTE = "You have power over your mind, not outside events."
EXPLAIN = ("Your mind keeps replaying the thing you cannot change. Notice that, take the shame off it, "
           "and ask what is actually yours to do about it before you go to bed tonight.")
PITCH = "If this one landed, the Stoic Reset gives you thirty days of practice."
ASK = fa._load()["spoken"]
DESC = fa._load()["description"]


def _day(monkeypatch, day):
    monkeypatch.setenv("DRY_RUN", "1")
    monkeypatch.setenv("REEL_TODAY", day)


# ---- the window --------------------------------------------------------------
def test_window_before_inside_after_keyed_to_the_air_day(monkeypatch):
    for day, on in (("2026-12-01", False), ("2026-12-02", True), ("2026-12-03", True),
                    ("2026-12-04", True), ("2026-12-05", False)):
        _day(monkeypatch, day)
        assert fa.active() is on, day
        assert bool(fa.spoken()) is on and bool(fa.pinned()) is on and bool(fa.description()) is on
    # a live run ignores REEL_TODAY (the real clock decides), like every air-day switch
    monkeypatch.delenv("DRY_RUN")
    monkeypatch.setenv("REEL_TODAY", "2026-12-03")
    assert fa.active() == (dt.date(2026, 12, 2) <= dt.date.today() <= dt.date(2026, 12, 4))
    assert fa.active(dt.date(2026, 12, 3)) and not fa.active(dt.date(2026, 12, 5))


def test_the_configured_words():
    cfg = fa._load()
    assert (cfg["from"], cfg["to"]) == ("2026-12-02", "2026-12-04")
    assert "comments" in cfg["spoken"] and "next" in cfg["pinned"] and cfg["description"].startswith("\U0001F4AC")


# ---- the narration -----------------------------------------------------------
def _fake_engine(monkeypatch, calls):
    def fake(text, out, voice_id=None):
        calls.append(text)
        w = text.split()
        Path(out).write_bytes(b"x")
        return out, [(x, i * 0.4, i * 0.4 + 0.3) for i, x in enumerate(w)]
    monkeypatch.setattr(tts, "synthesize_voice", fake)
    monkeypatch.setattr(tts, "_audio_duration", lambda p: 100.0 if ".part" not in str(p) else 2.0)
    monkeypatch.setattr(tts, "_concat_with_gaps", lambda paths, gaps, lead, out: Path(out).write_bytes(b"x"))
    monkeypatch.setattr(tts, "voice_cache_load", lambda *a, **k: None)
    monkeypatch.setattr(tts, "voice_cache_save", lambda *a, **k: None)


def test_the_ask_is_spoken_after_the_explanation_and_before_the_pitch(monkeypatch, tmp_path):
    calls = []
    _fake_engine(monkeypatch, calls)
    _p, timings, _qa, seg = tts.synthesize_explained("Hook line.", QUOTE, EXPLAIN, PITCH, tmp_path / "v.mp3",
                                                     voice_id="v", ask=ASK)
    assert calls == ["Hook line.", QUOTE, f"{EXPLAIN} {ASK} {PITCH}"]      # one take, in this order
    words = " ".join(w for w, _, _ in timings)
    assert words.index(EXPLAIN) < words.index(ASK) < words.index(PITCH)
    assert seg["explain_end"] <= seg["ask_start"] < seg["ask_end"] <= seg["pitch_start"]
    n = len("Hook line.".split()) + len(QUOTE.split())
    assert seg["ask_start"] == pytest.approx(timings[n + len(EXPLAIN.split())][1])
    assert seg["pitch_start"] == pytest.approx(timings[n + len(EXPLAIN.split()) + len(ASK.split())][1])


def test_without_an_ask_the_narration_is_unchanged(monkeypatch, tmp_path):
    calls = []
    _fake_engine(monkeypatch, calls)
    _p, _t, _qa, seg = tts.synthesize_explained("Hook line.", QUOTE, EXPLAIN, PITCH, tmp_path / "v.mp3", voice_id="v")
    assert calls[-1] == f"{EXPLAIN} {PITCH}" and "ask_start" not in seg


def test_the_ask_changes_the_voice_cache_key():
    a = tts.voice_cache_key("v", ["h", QUOTE, f"{EXPLAIN} {PITCH}"], [0.5, 0.4], 0.0)
    b = tts.voice_cache_key("v", ["h", QUOTE, f"{EXPLAIN} {ASK} {PITCH}"], [0.5, 0.4], 0.0)
    assert a != b


def test_the_captions_show_the_ask_like_the_explanation(monkeypatch):
    for k in ("REEL_END_FOLLOW", "REEL_END_FOLLOW_FROM", "REEL_END_CARD", "REEL_TODAY", "DRY_RUN", "REEL_EXPLAIN"):
        monkeypatch.delenv(k, raising=False)
    shown = f"{EXPLAIN} {ASK}"
    monkeypatch.setenv("REEL_EXPLAIN_TEXT", shown)
    monkeypatch.setenv("REEL_PITCH_TEXT", PITCH)
    monkeypatch.setenv("REEL_EXPLAIN_RED", "shame")
    import render
    r = importlib.reload(render)
    t, out = 1.2, []
    for part in ("Stop replaying it.".split(), QUOTE.split(), EXPLAIN.split(), ASK.split(), PITCH.split()):
        for w in part:
            out.append((w, t, t + 0.3))
            t += 0.35
        t += 0.3
    q_end = out[len("Stop replaying it.".split()) + len(QUOTE.split()) - 1][2]
    plan = r._explain_plan(out, q_end)
    assert plan is not None and plan["words"] == shown.split() and len(plan["times"]) == len(plan["words"])
    pitch_first = out[-len(PITCH.split())][1]
    assert plan["card_start"] == pytest.approx(pitch_first - 0.1)      # the journal card still opens on the pitch
    assert plan["times"][-1][1] <= pitch_first


# ---- the pinned comment and the description ---------------------------------------
def test_the_pinned_comment_is_swapped_only_inside_the_window(monkeypatch):
    c = {}
    _day(monkeypatch, "2026-12-03")
    daily_post.apply_explained_journal(c, PITCH, ASK)
    assert c["pinned_comment"] == fa.pinned() and c["_ask_spoken"] == ASK
    _day(monkeypatch, "2026-12-05")
    c = {}
    daily_post.apply_explained_journal(c, PITCH)
    assert c["pinned_comment"] == journal_cta.pinned_for(PITCH) and c["_ask_spoken"] == ""


def test_the_explain_text_for_the_renderer_carries_the_ask(monkeypatch):
    pack, c = {}, {"_explained": True, "_explain": EXPLAIN, "_ask_spoken": ASK, "_pitch_spoken": PITCH,
                   "_explain_red": []}
    monkeypatch.setenv("REEL_EDIT_LOOK", "painted")
    daily_post._type_edit(pack, c, "edit")
    assert pack["REEL_EXPLAIN_TEXT"] == f"{EXPLAIN} {ASK}"
    c["_ask_spoken"] = ""
    daily_post._type_edit(pack, c, "edit")
    assert pack["REEL_EXPLAIN_TEXT"] == EXPLAIN


def _content():
    q = {"id": "t", "theme": "control", "author": "Epictetus", "citation": "Enchiridion 1", "quote": QUOTE,
         "hook": "Stop replaying it.", "visuals": ["x"], "description": "One.\n\nTwo.\n\nThree.",
         "question": "What is one worry you cannot control?", "explain": EXPLAIN}
    c = edits.as_content(q)
    c["_description"], c["_question"] = q["description"], q["question"]
    c["_citation"] = q["citation"]
    return c


def test_the_description_line_is_swapped_only_inside_the_window(monkeypatch):
    c = _content()
    _day(monkeypatch, "2026-12-04")
    d = edits.description(c)
    assert fa.description() in d and "What is one worry" not in d
    assert d.count("comments") == 1 and edits.ASK_SUFFIX.strip() not in d      # the ask once, no suffix
    _day(monkeypatch, "2026-12-05")
    d = edits.description(c)
    assert DESC not in d and edits.QUESTION_LINE.format(question=c["_question"]) in d


def test_the_suffix_is_not_added_twice_even_when_the_old_test_runs(monkeypatch):
    monkeypatch.setattr(edits, "undo_nov16_active", lambda day=None: True)
    _day(monkeypatch, "2026-12-03")
    d = edits.description(_content())
    assert edits.ASK_SUFFIX.strip() not in d and fa.description() in d


# ---- the kept comments -----------------------------------------------------------
def _item(cid, text, likes=0, author="Some Viewer", chan="UC123"):
    return {"snippet": {"topLevelComment": {"id": cid, "snippet": {
        "textDisplay": text, "textOriginal": text, "likeCount": likes, "publishedAt": "2026-12-03T10:00:00Z",
        "authorDisplayName": author, "authorChannelId": {"value": chan}}}}}


def test_comments_are_stored_without_names_and_deduped(tmp_path):
    path = tmp_path / "audience_comments.csv"
    rows = [ac.row_from_item(_item("c1", "Loved the part about\nthe hill", 3), "vid1", dt.date(2026, 12, 3)),
            ac.row_from_item(_item("c2", "More Marcus please", 1), "vid1", dt.date(2026, 12, 3)),
            ac.row_from_item({"bad": 1}, "vid1")]
    assert ac.store(rows, path) == 2
    assert ac.store(rows + [ac.row_from_item(_item("c3", "new one"), "vid2")], path) == 1      # deduped
    raw = path.read_text(encoding="utf-8")
    assert "Some Viewer" not in raw and "UC123" not in raw
    got = list(csv.DictReader(open(path, encoding="utf-8")))
    assert [r["comment_id"] for r in got] == ["c1", "c2", "c3"]                              # never deleted
    assert list(got[0]) == ["fetched", "video_id", "comment_id", "published_at", "like_count", "text"]
    assert got[0]["text"] == "Loved the part about the hill" and got[0]["like_count"] == "3"


def test_only_shorts_from_the_window_start_are_kept(tmp_path):
    p = tmp_path / "posts.csv"
    p.write_text("date,video_id\n2026-12-01,old\n2026-12-02,a\n2026-12-04,b\nbad,c\n", encoding="utf-8")
    assert ac.feedback_video_ids(p) == {"a", "b"}


def test_the_reply_bot_keeps_every_viewer_comment_but_not_our_own(tmp_path, monkeypatch):
    import reply_to_comments as rc

    class Req:
        def __init__(self, r): self.r = r
        def execute(self): return self.r

    class Threads:
        def list(self, **kw):
            own = _item("own1", "What did you enjoy? Tell us below.", chan="UCme")
            own["snippet"]["videoOwnerChannelId"] = "UCme"
            replied = _item("c9", "I liked the painting style a lot", 5)
            replied["snippet"]["totalReplyCount"] = 1
            return Req({"items": [own, replied, _item("c8", "ok", 0)]})

    class YT:
        def commentThreads(self): return Threads()

    keep = []
    out = rc._fetch_top_comments(YT(), "vid1", set(), own_channel_id="UCme", keep=keep)
    assert [r["comment_id"] for r in keep] == ["c9", "c8"]           # kept before the reply filters
    assert all("UC" not in str(r) and "Viewer" not in str(r) for r in keep)
    assert out == [] or all(i["snippet"]["topLevelComment"]["id"] != "own1" for i in out)
    assert rc._fetch_top_comments(YT(), "vid1", set(), own_channel_id="UCme") is not None   # keep is optional


def test_the_workflow_commits_the_comments_file():
    wf = (ROOT / ".github" / "workflows" / "daily-short.yml").read_text(encoding="utf-8")
    assert "scripts/reply_to_comments.py" in wf
    assert "if [ -f data/audience_comments.csv ]; then git add data/audience_comments.csv; fi" in wf


# ---- the digest ------------------------------------------------------------------------
def test_the_digest_groups_by_short_and_sorts_by_likes(tmp_path):
    posts = tmp_path / "posts.csv"
    with open(posts, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["date", "author", "quote", "video_id", "hook"])
        w.writeheader()
        w.writerow({"date": "2026-12-01", "author": "A", "quote": "before", "video_id": "v0", "hook": "Before"})
        w.writerow({"date": "2026-12-03", "author": "Seneca", "quote": "Second quote.", "video_id": "v2", "hook": "Hook two"})
        w.writerow({"date": "2026-12-02", "author": "Marcus", "quote": "First quote.", "video_id": "v1", "hook": "Hook one"})
        w.writerow({"date": "2026-12-06", "author": "A", "quote": "after", "video_id": "v9", "hook": "After"})
    cm = tmp_path / "c.csv"
    ac.store([ac.row_from_item(_item("a", "low", 1), "v1"), ac.row_from_item(_item("b", "top", 9), "v1"),
              ac.row_from_item(_item("c", "mid", 4), "v1"), ac.row_from_item(_item("d", "other", 2), "v2"),
              ac.row_from_item(_item("e", "outside", 99), "v0")], cm)
    out = tmp_path / "digest.md"
    groups, n, _w = fd.build(posts, cm, out)
    assert n == 4 and [g["short"]["video_id"] for g in groups] == ["v1", "v2"]          # the window only, oldest first
    assert [c["text"] for c in groups[0]["comments"]] == ["top", "mid", "low"]            # most-liked first
    md = out.read_text(encoding="utf-8")
    assert md.index("Hook one") < md.index("Hook two") and "First quote." in md
    assert md.index("top") < md.index("mid") < md.index("low") and "outside" not in md and "Some Viewer" not in md


def test_comments_are_kept_even_when_replies_are_off(monkeypatch):
    """The digest must not depend on the reply model: with replies off the bot
    still fetches and keeps the feedback Shorts' comments."""
    import importlib, sys as _sys
    _sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    rc = importlib.import_module("reply_to_comments")
    stored = []
    monkeypatch.setattr(rc.llm, "available", lambda feature: False)
    monkeypatch.setattr(rc.llm, "skip_note", lambda feature: "replies off")
    monkeypatch.setattr(rc.audience_comments, "feedback_video_ids", lambda path: {"vidA"})
    monkeypatch.setattr(rc, "_yt_service", lambda: object())
    monkeypatch.setattr(rc, "_get_own_channel_id", lambda yt: "me")

    def fake_fetch(yt, vid, replied, own_channel_id="", stats=None, keep=None):
        if keep is not None:
            keep.append({"comment_id": "c1", "video_id": vid, "text": "loved the explanation"})
        return []
    monkeypatch.setattr(rc, "_fetch_top_comments", fake_fetch)
    monkeypatch.setattr(rc.audience_comments, "store", lambda rows: stored.extend(rows) or len(rows))
    rc.main()
    assert stored and stored[0]["comment_id"] == "c1"
