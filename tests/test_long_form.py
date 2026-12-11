"""Long videos (scripts/long_form.py): no network, no paid voice."""
import copy
import datetime as dt
import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
import long_form as lf  # noqa: E402
import hq_outbox  # noqa: E402
import publish  # noqa: E402

FIRST = ROOT / "data" / "long_form" / "2026-11-24.json"


@pytest.fixture
def script():
    return json.loads(FIRST.read_text(encoding="utf-8"))


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    monkeypatch.setattr(lf, "DIR", tmp_path)
    monkeypatch.setattr(lf, "STATE", tmp_path / "state.json")
    monkeypatch.setattr(hq_outbox, "OUTBOX", tmp_path / "outbox.jsonl")
    return tmp_path


# ------------------------------------------------------------------ the first script
def test_the_first_script_is_valid_and_within_every_limit(script):
    assert lf.validate_script(script) == []
    text = lf.spoken_text(script)
    assert lf.MIN_WORDS <= len(text.split()) <= lf.MAX_WORDS and len(text) <= lf.MAX_CHARS
    assert 4 <= len(lf.quotes_of(script)) <= 6 and script["theme"] == "anger"
    assert script["parts"][0]["chapter"]                        # YouTube needs a chapter at 0:00


def test_every_quote_is_verbatim_from_the_sources_and_the_shelf(script):
    import validate_quotes as vq
    shelf = {q["quote"]: q for q in json.loads((ROOT / "data" / "edit_quotes.json").read_text())}
    for p in lf.quotes_of(script):
        assert vq.check(p["quote"], p["author"]) == "ok"
        assert vq.check_citation(p["quote"], p["author"], p["citation"]) == "ok"
        assert p["quote"] in shelf and shelf[p["quote"]]["citation"] == p["citation"]


def test_too_long_too_short_and_too_many_characters_are_rejected(script):
    long_ = copy.deepcopy(script)
    long_["parts"][0]["text"] += " word" * 200
    assert any("words" in p for p in lf.validate_script(long_))
    assert any("characters" in p for p in lf.validate_script(
        {**long_, "parts": [{**long_["parts"][0], "text": "x" * 4600}] + long_["parts"][1:]}))
    short = copy.deepcopy(script)
    short["parts"][0]["text"] = "Short."
    assert any("words" in p for p in lf.validate_script(short))


def test_an_invented_or_misquoted_quote_is_rejected(script):
    bad = copy.deepcopy(script)
    q = next(p for p in bad["parts"] if p["kind"] == "quote")
    q["quote"] = "Anger is a short madness that every wise man keeps in a locked drawer."
    assert any("not verbatim" in p for p in lf.validate_script(bad))
    wrong = copy.deepcopy(script)
    q = next(p for p in wrong["parts"] if p["kind"] == "quote")
    q["citation"] = "Enchiridion 1, trans. George Long"          # the first quote is Enchiridion 20
    assert any("citation" in p for p in lf.validate_script(wrong))


def test_quote_count_scenes_and_key_words_are_checked(script):
    few = copy.deepcopy(script)
    few["parts"] = [p for p in few["parts"] if p["kind"] != "quote"][:6]
    assert any("quotes" in p for p in lf.validate_script(few))
    nos = copy.deepcopy(script)
    nos["scenes"] = nos["scenes"][:5]
    assert any("scenes" in p for p in lf.validate_script(nos))
    key = copy.deepcopy(script)
    next(p for p in key["parts"] if p["kind"] == "quote")["key"] = "not in the quote at all"
    assert any("key words" in p for p in lf.validate_script(key))


def test_write_script_refuses_an_invalid_one(sandbox, script):
    script["parts"][0]["text"] = "Short."
    with pytest.raises(ValueError):
        lf.write_script(script)
    assert not list(sandbox.glob("2*.json"))


def test_the_crew_script_writer_copies_quotes_from_the_shelf_not_the_model(sandbox, script):
    shelf = {q["quote"]: q for q in json.loads((ROOT / "data" / "edit_quotes.json").read_text())}
    parts = []
    for p in script["parts"]:
        parts.append({"kind": "quote", "id": shelf[p["quote"]]["id"], "key": p["key"]} if p["kind"] == "quote" else p)
    reply = json.dumps({"title": script["title"], "lead": "x", "tags": ["a"], "thumbnail_text": "ANGER", "parts": parts,
                        "scenes": script["scenes"]})
    got = lf.generate_script("anger", dt.date(2026, 12, 13), chat=lambda *a, **k: "Sure:\n" + reply)
    assert [q["quote"] for q in lf.quotes_of(got)] == [q["quote"] for q in lf.quotes_of(script)]
    assert lf.validate_script(got) == []
    assert lf.write_script(got).name == "2026-12-13.json"


# ------------------------------------------------------------------ every other week
def test_the_alternate_week_gate():
    sun = dt.date(2026, 11, 29)
    assert lf.is_long_week(sun) and not lf.is_long_week(sun + dt.timedelta(days=7))
    assert lf.is_long_week(sun + dt.timedelta(days=14)) and lf.is_long_week(sun + dt.timedelta(days=28))
    # Friday and Saturday painting serves the coming Sunday
    assert lf.is_long_week(dt.date(2026, 11, 27)) and lf.is_long_week(dt.date(2026, 11, 28))
    assert not lf.is_long_week(dt.date(2026, 12, 4)) and not lf.is_long_week(dt.date(2026, 12, 5))
    assert not lf.is_long_week(dt.date(2026, 11, 22))                 # before the first one


def test_gate_prints_run_true_false(capsys, tmp_path, monkeypatch):
    monkeypatch.setattr(lf, "DIR", tmp_path)                      # no script waiting
    monkeypatch.setattr(lf, "STATE", tmp_path / "state.json")
    lf.main(["gate", "--date", "2026-11-29"])
    lf.main(["gate", "--date", "2026-12-06"])
    lf.main(["gate", "--date", "2026-12-06", "--force"])
    assert capsys.readouterr().out.split() == ["run=true", "run=false", "run=true"]


def test_the_workflow_schedules_paint_nights_and_the_sunday_render():
    wf = (ROOT / ".github" / "workflows" / "long-form.yml").read_text()
    for cron in ('"47 20 * * *"', '"47 21 * * *"', '"47 22 * * *"', '"17 14 * * 0"'):
        assert cron in wf                      # paint every evening of a long week, render Sunday
    assert "workflow_dispatch" in wf and "workflow_run" in wf and "spare_paint.py check" in wf
    assert "long_form.py gate" in wf and "render" in wf and "PRIVATE" in wf
    for secret in ("ELEVENLABS_API_KEY", "YOUTUBE_REFRESH_TOKEN", "CLOUDFLARE_API_TOKEN"):
        assert f"secrets.{secret}" in wf
    assert "data/still_cache" in wf


# ------------------------------------------------------------------ private by default
def _upload_setup(sandbox, monkeypatch, script):
    out = sandbox / "out"
    out.mkdir()
    (out / "long_form.mp4").write_bytes(b"x")
    (sandbox / "2026-11-24.json").write_text(json.dumps(script))
    (out / "meta.json").write_text(json.dumps({"script": "2026-11-24.json", "title": "T", "tags": ["a"],
                                              "description": "D", "chapters": [], "duration": 300}))
    seen = {}

    def fake(video, title, desc, tags, privacy="public"):
        seen["privacy"] = privacy
        return {"video_id": "VID1", "url": "https://youtube.com/watch?v=VID1"}
    monkeypatch.setattr(publish, "publish_longform", fake)
    monkeypatch.setattr(publish, "set_thumbnail", lambda *a, **k: True)
    return out, seen


def test_upload_is_private_by_default_and_files_the_preview_card_once(sandbox, monkeypatch, script):
    out, seen = _upload_setup(sandbox, monkeypatch, script)
    assert lf.privacy() == "private"
    lf.main(["upload", "--out", str(out)])
    assert seen["privacy"] == "private"
    cards = [json.loads(x) for x in (sandbox / "outbox.jsonl").read_text().splitlines()]
    assert len(cards) == 1 and cards[0]["ask"] == "long-form-preview"
    c = cards[0]["create"]
    assert c["title"] == "First long video: publish it?" and "https://youtube.com/watch?v=VID1" in c["pitch"]
    assert [o["id"] for o in c["options"]] == ["publish", "redo"] and c["crew"] == "review" and c["order"] == 0
    assert lf.load_state()["first_preview_sent"] and lf.load_state()["uploaded"][0]["privacy"] == "private"
    lf.main(["upload", "--out", str(out)])                      # a second private upload: no second card
    assert len((sandbox / "outbox.jsonl").read_text().splitlines()) == 1


def test_the_owners_yes_makes_later_uploads_public_and_redo_takes_it_back(sandbox, monkeypatch, script):
    out, seen = _upload_setup(sandbox, monkeypatch, script)
    lf.main(["approve"])
    assert lf.privacy() == "public"
    lf.main(["upload", "--out", str(out)])
    assert seen["privacy"] == "public"
    assert not (sandbox / "outbox.jsonl").exists()              # no preview card once approved
    lf.main(["approve", "--redo"])
    assert lf.privacy() == "private"


def test_publish_longform_sends_the_privacy_to_youtube(tmp_path):
    cap = {}

    def insert(part, body, media_body):
        cap["body"] = body
        req = MagicMock()
        req.next_chunk.return_value = (None, {"id": "V"})
        return req
    yt = MagicMock()
    yt.videos.return_value.insert.side_effect = insert
    v = tmp_path / "v.mp4"
    v.write_bytes(b"x")
    with patch.object(publish, "_service", lambda *a, **k: yt), patch("googleapiclient.http.MediaFileUpload", MagicMock()):
        publish.publish_longform(v, "T", "D", [], privacy="private")
        assert cap["body"]["status"]["privacyStatus"] == "private"
        publish.publish_longform(v, "T", "D", [])               # the Shorts-era default is untouched
        assert cap["body"]["status"]["privacyStatus"] == "public"


# ------------------------------------------------------------------ the voice guard
def test_the_voice_guard_stops_plainly(script):
    ok, why = lf.voice_check(script, 30000)
    assert ok and "budget ok" in why
    ok, why = lf.voice_check(script, 1000)
    assert not ok and "stopping" in why and "1000" in why
    ok, why = lf.voice_check(script, None)
    assert not ok and "not spending" in why


def test_render_stops_without_spending_when_the_month_cannot_cover_it(sandbox, monkeypatch, script, capsys):
    (sandbox / "2026-11-24.json").write_text(json.dumps(script))
    import tts
    monkeypatch.setattr(tts, "_EL_KEY", "k")
    monkeypatch.setattr(tts, "_el_credits_remaining", lambda: 500)
    monkeypatch.setattr(lf, "narrate", lambda *a, **k: pytest.fail("the voice must not be called"))
    assert lf.main(["render", "--out", str(sandbox / "o")]) == 1
    assert "stopping" in capsys.readouterr().out


# ------------------------------------------------------------------ chapters, description, shots
def test_chapters_and_the_description(script, monkeypatch):
    import promo
    monkeypatch.setattr(promo, "PROMO_ENABLED", True)
    starts = [i * 20.0 for i in range(len(script["parts"]))]
    chs = lf.chapters_from(script, starts)
    assert chs[0] == (0.0, script["parts"][0]["chapter"]) and len(chs) >= 3
    d = lf.description(script, chs)
    assert d.splitlines()[2] == "Chapters" and "0:00 The bill you keep paying" in d
    assert lf.stamp(65) == "1:05" and lf.stamp(3725) == "1:02:05"
    assert "Meditations 11.18" in d and "\n---\n" in d                  # the quotes' citations, then the journal line
    assert d.count("#Shorts") == 0


def test_shots_are_about_nine_seconds_and_gaps_reuse_a_neighbour(script):
    plan = lf.shot_plan(290.0)
    assert abs(sum(plan) - 290.0) < 1e-6 and all(8 <= d <= 10 for d in plan)
    a, b = Path("a.png"), Path("b.png")
    assert lf.fill_gaps([a, None, None, b]) == [a, a, b, b]
    with pytest.raises(RuntimeError):
        lf.fill_gaps([None, None])


def test_painting_stops_at_tonights_share_and_a_cache_hit_is_free(script):
    calls = []

    def fake(prompt, seed, scene):
        calls.append(scene)
        return {"path": f"/x/{len(calls)}.png", "cached": len(calls) <= 2}
    got = lf.paint_shots(script, 8, limit=3, painter_fn=fake)
    assert sum(1 for g in got if g) == 5 and got[5:] == [None, None, None]     # 2 free + 3 painted
    assert "16:9" not in json.dumps(script)


def test_the_graph_has_a_move_per_shot_and_a_card_per_quote(script):
    g = lf.video_graph(4, [9, 9, 9, 9], [(2.0, 8.0), (20.0, 30.0)])
    assert g.count("perspective=") == 4 and "concat=n=4" in g and g.count("overlay=") == 2
    assert "1920:1080" in g and g.endswith("[vout]") and "between(t,2.000,8.000)" in g


def _tone(path: Path, seconds: float):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=frequency=300:duration={seconds}",
                    str(path)], check=True)


def test_narration_joins_the_parts_and_times_each_one(sandbox, script):
    lengths = iter([1.0, 2.0] * 20)

    def synth(text, out):
        _tone(out, next(lengths))
        return out, []
    small = {"parts": script["parts"][:2]}
    got = lf.narrate(small, sandbox / "v", synth=synth)
    assert got["starts"][0] == 0.0 and got["starts"][1] == pytest.approx(1.0 + lf.GAP, abs=0.15) and got["ends"][1] == pytest.approx(1.0 + lf.GAP + 2.0, abs=0.15)
    assert got["duration"] == pytest.approx(3.0 + 2 * lf.GAP, abs=0.3) and got["audio"].exists()


def test_the_real_graph_renders_with_ffmpeg_and_a_card(sandbox, script):
    """Three tiny stills, one quote card: the graph must actually run and make 1920x1080."""
    from PIL import Image
    stills = []
    for i, c in enumerate([(120, 60, 40), (40, 90, 120), (90, 120, 50)]):
        p = sandbox / f"s{i}.png"
        Image.new("RGB", (1920, 1088), c).save(p)
        stills.append(p)
    card = lf.quote_card(next(p for p in script["parts"] if p["kind"] == "quote"), sandbox / "card.png")
    assert Image.open(card).size == (1920, 1080) and Image.open(card).mode == "RGBA"
    inputs = []
    for s in stills:
        inputs += ["-loop", "1", "-framerate", "30", "-t", "0.8", "-i", str(s)]
    inputs += ["-loop", "1", "-framerate", "30", "-t", "1.2", "-i", str(card)]
    out = sandbox / "t.mp4"
    graph = lf.video_graph(3, [0.8, 0.8, 0.8], [(0.2, 1.8)])
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", graph, "-map", "[vout]", "-t", "2.4",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", str(out)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-600:]
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                            "-of", "csv=p=0", str(out)], capture_output=True, text=True).stdout.strip()
    assert probe == "1920,1080"


def test_thumbnail_is_1280x720(sandbox, script):
    from PIL import Image
    still = sandbox / "s.png"
    Image.new("RGB", (1920, 1088), (90, 60, 40)).save(still)
    out = lf.thumbnail(script, still, sandbox / "t.jpg")
    assert Image.open(out).size == (1280, 720) and out.stat().st_size < 2_000_000


# ------------------------------------------------------------------ the spare-painting rule
import datetime as _dt  # noqa: E402


def _png(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 2000)
    return path


@pytest.fixture
def waiting(tmp_path, monkeypatch, script):
    """A script waiting in a sandboxed data/long_form, and an empty still cache."""
    d = tmp_path / "lf"
    d.mkdir()
    (d / "2026-11-24.json").write_text(json.dumps(script))
    monkeypatch.setattr(lf, "DIR", d)
    monkeypatch.setattr(lf, "STATE", d / "state.json")
    monkeypatch.setenv("REEL_STILL_CACHE", str(tmp_path / "cache"))
    monkeypatch.setenv("REEL_PAINT_SIZE", "1920x1088")
    return script


def _cache_scene(i, script):
    import imagegen
    import painter
    scene = lf.scene_for(script, i)
    seed = painter.seed_for(scene, "longform:" + script.get("date", ""), i, True)
    model = imagegen.paint_models()[0]
    w, h = imagegen.paint_size(model)
    key = imagegen.still_key(model, painter.build_prompt(scene), seed, w, h)
    _png(imagegen.still_cache_dir() / f"{key}.png")


def test_long_form_paints_on_a_tuesday_in_the_window_and_resumes(waiting, monkeypatch, capsys):
    import spare_paint
    n = lf.shot_count(waiting)
    monkeypatch.setattr(spare_paint, "check", lambda *a, **k: (True, "spare"))
    made = []

    def fake(prompt, seed, scene):
        made.append(scene)
        return {"path": "/x.png", "cached": False} if len(made) <= 3 else None     # the allowance ends
    monkeypatch.setattr(lf, "paint_shots", lambda script, n_, limit=None, painter_fn=None: [fake("p", 1, "s") for _ in range(n_)] and [])
    assert lf.cmd_paint(type("A", (), {"force": False, "limit": 24})()) == 0
    assert "left for the next night" in capsys.readouterr().out
    assert lf.unpainted(waiting) == (n, n)                       # nothing cached by the fake: it resumes tomorrow
    for i in range(n):
        _cache_scene(i, waiting)
    assert lf.unpainted(waiting) == (0, n)
    lf.cmd_paint(type("A", (), {"force": False, "limit": 24})())
    assert "nothing to paint" in capsys.readouterr().out


def test_paint_is_refused_outside_the_spare_window_with_one_log_line(waiting, monkeypatch, capsys):
    import spare_paint
    monkeypatch.setattr(spare_paint, "check", lambda *a, **k: (False, "it is 03:00 UTC"))
    called = []
    monkeypatch.setattr(lf, "paint_shots", lambda *a, **k: called.append(1))
    assert lf.cmd_paint(type("A", (), {"force": False, "limit": 24})()) == 0
    out = capsys.readouterr().out
    assert not called and out.count("\n") == 1 and "not painting now" in out


def test_wallpapers_yield_while_the_long_video_is_unfinished_then_run(waiting, monkeypatch):
    """Wallpapers restore their own cache, so the yield never reads the paintings: it holds while a
    script is written and not uploaded (the paint run that completes it renders the same night)."""
    day = _dt.date(2026, 11, 25)                                  # a Wednesday of the 11-29 long week
    busy, why = lf.paint_unfinished(day)
    assert busy and "not uploaded" in why
    n = lf.shot_count(waiting)
    for i in range(n):
        _cache_scene(i, waiting)
    assert lf.paint_unfinished(day)[0]                            # fully painted, not yet rendered: still yielding
    assert lf.paint_unfinished(_dt.date(2026, 12, 2))[0]          # and on an off week too: catch-up
    st = {"uploaded": [{"date": "2026-11-24", "video_id": "x"}]}
    monkeypatch.setattr(lf, "load_state", lambda: st)
    assert not lf.paint_unfinished(_dt.date(2026, 12, 2))[0]      # uploaded, off week: wallpapers run


def test_a_week_without_a_script_yields_monday_and_tuesday_only(tmp_path, monkeypatch):
    monkeypatch.setattr(lf, "DIR", tmp_path)
    monkeypatch.setattr(lf, "STATE", tmp_path / "state.json")
    assert lf.paint_unfinished(_dt.date(2026, 11, 23))[0]          # Monday of a long week: the script is due
    assert lf.paint_unfinished(_dt.date(2026, 11, 24))[0]          # Tuesday: still waiting for it
    busy, why = lf.paint_unfinished(_dt.date(2026, 11, 25))         # Wednesday and still no script (2026-12-11:
    assert not busy and "Wednesday" in why                          # no AI credit): the wallpapers stop waiting
    assert not lf.paint_unfinished(_dt.date(2026, 11, 29))[0]      # the Sunday itself
    assert not lf.paint_unfinished(_dt.date(2026, 12, 2))[0]       # the off week


def test_the_sunday_render_never_paints_and_counts_its_fallbacks(waiting, monkeypatch, capsys):
    n = lf.shot_count(waiting)
    _cache_scene(0, waiting)
    called = []
    import imagegen
    monkeypatch.setattr(imagegen, "generate_still", lambda *a, **k: called.append(1))
    got = lf.paint_shots(waiting, n, painter_fn=lf._cached_only)
    assert not called and got[0] and not any(got[1:])
    assert len(lf.fill_gaps(got)) == n


def test_sunday_has_backup_render_slots_that_map_to_render():
    wf = (ROOT / ".github" / "workflows" / "long-form.yml").read_text(encoding="utf-8")
    for cron in ('"17 15 * * 0"', '"17 16 * * 0"', '"17 18 * * 0"'):
        assert cron in wf
    assert wf.count("17 18 * * 0") >= 3          # the cron plus both STEP mappings (guard and long-video jobs)


def test_a_backup_render_after_the_upload_ends_green(monkeypatch):
    import types
    monkeypatch.setattr(lf, "current_script_path", lambda: None)
    monkeypatch.setattr(lf, "load_state", lambda: {"uploaded": [{"date": "2026-11-24", "video_id": "x"}]})
    assert lf.cmd_render(types.SimpleNamespace(out="/tmp/x")) == 0
    monkeypatch.setattr(lf, "load_state", lambda: {"uploaded": []})
    assert lf.cmd_render(types.SimpleNamespace(out="/tmp/x")) == 1


# ------------------------------------------------------------------ catch-up (2026-11-29)
def test_an_unfinished_script_paints_on_a_non_long_week(waiting, monkeypatch, capsys):
    import spare_paint
    off = _dt.date(2026, 12, 2)
    assert not lf.is_long_week(off)
    lf.main(["gate", "--date", "2026-12-02"])
    assert capsys.readouterr().out.strip() == "run=true"          # a script is waiting: the gate lets it through
    monkeypatch.setattr(spare_paint, "check", lambda *a, **k: (True, "spare"))
    got = []
    monkeypatch.setattr(lf, "paint_shots", lambda script, n, limit=None, painter_fn=None: got.append(n) or [None] * n)
    assert lf.cmd_paint(type("A", (), {"force": False, "limit": 24})()) == 0
    assert got                                                    # it painted on an off week


def test_the_gate_is_shut_on_an_off_week_once_the_video_is_uploaded(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(lf, "DIR", tmp_path)
    monkeypatch.setattr(lf, "STATE", tmp_path / "state.json")
    lf.main(["gate", "--date", "2026-12-02"])
    assert capsys.readouterr().out.strip() == "run=false"         # nothing waiting, off week


def test_a_new_script_is_written_only_in_a_long_week_and_never_after_that_weeks_upload():
    long_day, off_day = _dt.date(2026, 11, 25), _dt.date(2026, 12, 2)
    assert lf.may_write_script(long_day, {"uploaded": []})[0]
    assert not lf.may_write_script(off_day, {"uploaded": []})[0]
    done = {"uploaded": [{"date": "2026-11-24"}]}
    ok, why = lf.may_write_script(_dt.date(2026, 11, 29), done)   # the Sunday backup slots after the upload
    assert not ok and "already uploaded" in why
    assert lf.may_write_script(_dt.date(2026, 12, 13), done)[0]   # two weeks later: the next video


def test_script_if_needed_writes_nothing_on_an_off_week(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(lf, "DIR", tmp_path)
    monkeypatch.setattr(lf, "STATE", tmp_path / "state.json")
    monkeypatch.setattr(lf, "may_write_script", lambda day, st=None: (False, "not a long-video week"))
    monkeypatch.setattr(lf, "generate_script", lambda *a, **k: pytest.fail("must not write"))
    assert lf.main(["script", "--if-needed"]) == 0
    assert "no new script" in capsys.readouterr().out


def test_a_paint_run_that_completes_the_paintings_renders_in_the_same_run(waiting, monkeypatch, tmp_path):
    out = tmp_path / "gh_out"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    n = lf.shot_count(waiting)
    _cache_scene(0, waiting)
    lf.main(["ready", "--gh-output"])
    assert out.read_text().splitlines()[0] == "render=false"              # one scene cached, the rest to paint tonight
    out.write_text("")
    for i in range(n):
        _cache_scene(i, waiting)
    lf.main(["ready", "--gh-output"])
    assert out.read_text().splitlines()[0] == "render=true"
    out.write_text("")
    monkeypatch.setattr(lf, "current_script_path", lambda: None)
    lf.main(["ready", "--gh-output"])
    assert out.read_text().splitlines()[0] == "render=false"              # nothing waiting


def _preview_state(**over):
    st = {"public_after_approval": False, "uploaded": [{"date": "2026-11-24", "video_id": "x", "privacy": "private"}],
          "current_preview": {"date": "2026-11-24", "video_id": "y", "url": "u", "cut": 2}}
    st.update(over)
    return st


def test_an_unapproved_preview_short_of_paintings_is_unfinished_and_painted_in_the_spare_window(waiting, monkeypatch, capsys):
    import spare_paint
    lf.save_state(_preview_state())
    assert lf.current_script_path() is None                        # uploaded: not a script awaiting its first upload
    assert lf.paintable_script_path().stem == "2026-11-24"
    busy, why = lf.paint_unfinished(_dt.date(2026, 12, 2))          # an off week: wallpapers still yield
    assert busy and "preview" in why
    capsys.readouterr()
    assert lf.main(["gate", "--date", "2026-12-02"]) == 0 and "run=true" in capsys.readouterr().out
    # outside the spare rule nothing is painted
    monkeypatch.setattr(spare_paint, "check", lambda: (False, "busy"))
    called = []
    monkeypatch.setattr(lf, "paint_shots", lambda *a, **k: called.append(1) or [])
    lf.main(["paint"])
    assert not called
    # inside it, the preview's missing scenes are painted, resuming night by night
    monkeypatch.setattr(spare_paint, "check", lambda: (True, "ok"))
    monkeypatch.setattr(lf, "paint_shots", lambda script, n, limit=None: called.append(n) or [None] * n)
    lf.main(["paint", "--limit", "3"])
    assert called == [lf.shot_count(waiting)]


def test_ready_asks_for_a_rerender_only_once_the_preview_is_fully_painted(waiting, tmp_path, monkeypatch):
    out = tmp_path / "gh_out"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    lf.save_state(_preview_state())
    _cache_scene(0, waiting)
    lf.main(["ready", "--gh-output"])
    assert "rerender=false" in out.read_text() and "render=false" in out.read_text()
    out.write_text("")
    for i in range(lf.shot_count(waiting)):
        _cache_scene(i, waiting)
    lf.main(["ready", "--gh-output"])
    txt = out.read_text()
    assert "rerender=true" in txt and "rerender_date=2026-11-24" in txt and "render=false" in txt


def test_a_rerender_that_finds_every_scene_painted_marks_the_preview_complete(waiting, monkeypatch, tmp_path):
    import hq_outbox
    import publish
    lf.save_state(_preview_state())
    for i in range(lf.shot_count(waiting)):
        _cache_scene(i, waiting)
    out = tmp_path / "out"
    out.mkdir()
    (out / "meta.json").write_text(json.dumps({"title": "T", "description": "d", "tags": []}))
    monkeypatch.setattr(lf, "render_script", lambda path, o: 0)
    monkeypatch.setattr(publish, "publish_longform", lambda *a, **k: {"video_id": "z", "url": "https://youtube.com/watch?v=z"})
    monkeypatch.setattr(hq_outbox, "append", lambda *a, **k: None)
    assert lf.main(["rerender", "--date", "2026-11-24", "--out", str(out)]) == 0
    st = lf.load_state()
    assert st["current_preview"]["cut"] >= 2 and st["current_preview"]["complete"] is True
    assert lf.unfinished_preview_path() is None                    # nothing left to paint: wallpapers run again
    assert not lf.paint_unfinished(_dt.date(2026, 12, 2))[0]


def test_an_approved_preview_is_left_alone(waiting):
    lf.save_state(_preview_state(public_after_approval=True))
    assert lf.unfinished_preview_path() is None and lf.paintable_script_path() is None
    assert not lf.paint_unfinished(_dt.date(2026, 12, 2))[0]
    lf.save_state(_preview_state(current_preview={"date": "2026-11-24", "cut": 2, "complete": True}))
    assert lf.unfinished_preview_path() is None


def test_the_paint_run_goes_on_to_rerender_an_unfinished_preview():
    text, wf = _wf("long-form.yml")
    steps = wf["jobs"]["long-video"]["steps"]
    rr = next(s for s in steps if "long_form.py rerender" in s.get("run", ""))
    assert "steps.ready.outputs.rerender == 'true'" in rr["if"] and "env.STEP == 'rerender'" in rr["if"]
    assert "steps.ready.outputs.rerender_date" in rr["env"]["RERENDER_DATE"]


def _wf(name):
    import yaml
    text = (ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8")
    return text, yaml.safe_load(text)


def test_long_form_has_its_own_cache_namespace_and_never_the_bare_stills_prefix():
    text, wf = _wf("long-form.yml")
    step = next(s for s in wf["jobs"]["long-video"]["steps"] if "actions/cache" in s.get("uses", ""))
    assert step["with"]["key"] == "longform-stills-${{ github.run_id }}"
    assert step["with"]["restore-keys"].strip() == "longform-stills-"
    for line in text.splitlines():
        assert "stills-" not in line or "longform-stills-" in line or line.lstrip().startswith("#")


def test_a_workflow_run_guard_dispatches_a_normal_run_instead_of_painting():
    text, wf = _wf("long-form.yml")
    assert wf["permissions"]["actions"] == "write"
    guard = wf["jobs"]["guard"]
    assert guard["env"]["EVENT"] == "${{ github.event_name }}" and guard["env"]["GH_TOKEN"] == "${{ github.token }}"
    run = next(s for s in guard["steps"] if s.get("id") == "spare")["run"]
    wr = run[run.index("workflow_run"):run.index("elif")]
    assert 'echo "go=false"' in wr                                # the workflow_run run itself never paints
    assert "gh workflow run long-form.yml -f step=paint" in wr
    assert "spare_paint.py check" in wr and "long_form.py gate" in wr
    assert "gh workflow run" not in run[run.index("elif"):]       # the dispatched run does not dispatch again


def test_the_paint_run_goes_on_to_render_when_the_painting_is_complete():
    text, wf = _wf("long-form.yml")
    steps = wf["jobs"]["long-video"]["steps"]
    ready = next(s for s in steps if s.get("id") == "ready")
    assert "long_form.py ready --gh-output" in ready["run"]
    render = next(s for s in steps if "long_form.py render" in s.get("run", ""))
    assert "steps.ready.outputs.render == 'true'" in render["if"] and "env.STEP == 'render'" in render["if"]
    assert "long_form.py upload" in render["run"]
    assert next(i for i, s in enumerate(steps) if s is ready) < next(i for i, s in enumerate(steps) if s is render)


# ------------------------------------------------------------------ the edit (owner 2026-12-01: text with the voice, better edits)
import long_form_edit as lfe  # noqa: E402


def _words(text, start=0.0, per=0.3, pause_after=None):
    """Fake word timings: `per` s a word; a pause (s) after the tokens listed in pause_after."""
    out, t = [], start
    for w in text.split():
        out.append((w, round(t, 3), round(t + per * 0.9, 3)))
        t += per + (pause_after or {}).get(w, 0.0)
    return out


def _voice_for(script, per=0.3):
    """A voice dict as narrate() makes it, with fake word timings for every part."""
    words, starts, ends, t = [], [], [], 0.0
    for text in lf.spoken_parts(script):
        w = _words(text, per=per)
        words.append(w)
        starts.append(round(t, 3))
        d = w[-1][2] + 0.1
        ends.append(round(t + d, 3))
        t += d + lf.GAP
    return {"starts": starts, "ends": ends, "duration": round(t, 3), "words": words, "audio": None}


def test_caption_chunks_hold_six_to_nine_words_and_follow_the_timings():
    text = ("You know the feeling. Someone cuts you off in traffic and your whole body answers before you do. "
            "Ninety seconds later the anger is still there.")
    words = _words(text)
    chunks = lfe.caption_chunks(words)
    assert [w for c in chunks for w in c["words"]] == words                  # every word, in order, once
    assert all(lfe.CAP_MIN <= len(c["words"]) <= lfe.CAP_MAX for c in chunks[:-1])
    assert all(1 <= len(c["words"]) <= lfe.CAP_MAX + 2 for c in chunks)
    for c in chunks:                                                        # a chunk spans exactly its words
        assert c["start"] == c["words"][0][1] and c["end"] >= c["words"][-1][2]
    for a, b in zip(chunks, chunks[1:]):
        assert a["end"] <= b["start"] + 1e-9


def test_a_long_pause_ends_a_chunk_and_an_orphan_joins_the_one_before():
    words = _words("one two three four five six seven eight nine ten", pause_after={"four": 1.5})
    chunks = lfe.caption_chunks(words)
    assert [len(c["words"]) for c in chunks] == [4, 6]
    tail = lfe.caption_chunks(_words("a b c d e f g h Done."))                  # 9 words: one chunk, no orphan
    assert [len(c["words"]) for c in tail] == [9]
    orphan = lfe.caption_chunks(_words("a b c d e f g h i. Yes."))
    assert [len(c["words"]) for c in orphan] == [10]                            # the 2-word orphan joined


def test_captions_skip_quote_parts_and_sit_on_the_videos_clock(script):
    voice = _voice_for(script)
    chunks = lfe.caption_plan(script, voice)
    quote_ranges = [(voice["starts"][i], voice["ends"][i]) for i, p in enumerate(script["parts"]) if p["kind"] == "quote"]
    assert quote_ranges and chunks
    for c in chunks:
        assert script["parts"][c["part"]]["kind"] == "narration"
        assert not any(a - 1e-6 <= c["start"] < b for a, b in quote_ranges)  # no caption starts inside a quote part
        assert not any(c["start"] < b and c["end"] > a + 0.31 for a, b in quote_ranges)
    narr = [i for i, p in enumerate(script["parts"]) if p["kind"] == "narration"]
    n_words = sum(len(c["words"]) for c in chunks)
    assert n_words == sum(len(voice["words"][i]) for i in narr)


def test_the_ass_file_has_gold_spoken_words_part_cards_and_the_end_card(script):
    voice = _voice_for(script)
    total = voice["duration"] + lfe.END_SECONDS
    bounds = lfe.part_bounds(voice, total)
    cards = lfe.part_cards(script, voice, bounds)
    chapters = [p["chapter"] for p in script["parts"] if p.get("chapter")]
    assert [c["heading"] for c in cards] == chapters                          # a card at each section
    assert cards[0]["start"] == lfe.COLD_CARD_AT and 4 <= cards[0]["start"] <= 6   # the cold open: title by ~5 s
    assert all(c["start"] < c["end"] for c in cards) and cards[1]["start"] > bounds[1]
    ass = lfe.build_ass(lfe.caption_plan(script, voice), cards, (voice["duration"] + 0.6, total - 0.2))
    assert "PlayResX: 1920" in ass and "Cormorant Garamond Bold" in ass and "Cinzel SemiBold" in ass
    assert "&H4CBFF3&" in ass                                                # the spoken word in the channel gold
    for h in chapters:
        assert h.upper() in ass
    assert "FOLLOW FOR MORE" in ass and "30 days to the man you keep promising to be" in ass and "Link on our channel page" in ass
    for banned in ("guarantee", "last chance", "hurry", "forever", "overnight"):
        assert banned not in ass.lower()
    for line in ass.splitlines():                                           # captions stay inside the title-safe area
        if line.startswith("Dialogue: 2") and ",Cap," in line and "\\pos(960," in line:
            y = int(line.split("\\pos(960,")[1].split(")")[0])
            if y > 900:
                assert 1080 - 108 <= y <= 1080 - 54      # the caption baseline (the end card sits higher)


def test_no_shot_is_held_longer_than_the_limit_and_parts_open_on_a_dip(script):
    voice = _voice_for(script)
    total = voice["duration"] + lfe.END_SECONDS
    plan = lfe.plan_cuts(voice, total)
    cuts = plan["cuts"]
    assert cuts[0][0] == 0.0 and cuts[-1][1] == pytest.approx(total, abs=1e-3)
    assert all(b - a <= lfe.MAX_SHOT + 1e-6 for a, b, _ in cuts)             # the cut itself
    assert all(L <= lfe.MAX_SHOT + lfe.DIP + 1e-6 for L in plan["lengths"])
    # what the viewer sees of a shot: its cut plus half of each transition, still ~6 s at most
    for k, (a, b, _) in enumerate(cuts):
        seen = b - a + (plan["trans"][k - 1] / 2 if k else 0) + (plan["trans"][k] / 2 if k < len(plan["trans"]) else 0)
        assert seen <= 6.5
    for a, b in zip(cuts, cuts[1:]):
        assert b[0] == pytest.approx(a[1], abs=1e-3)                         # the cuts tile the timeline
    dips = [k for k, x in enumerate(plan["trans"]) if x == lfe.DIP]
    assert len(dips) == len(script["parts"]) - 1                             # a dip to dark between every two parts
    assert all(x in (lfe.FADE, lfe.DIP) for x in plan["trans"])
    assert len(cuts) >= 40                                                   # a ~5 min video is cut often


def test_stills_are_reused_in_story_order_and_a_repeat_is_mirrored():
    base = [Path(f"s{i}.png") for i in range(4)]
    got = lfe.assign_stills(base, 8)
    assert [s for s, _ in got] == [base[0], base[0], base[1], base[1], base[2], base[2], base[3], base[3]]
    assert [f for _, f in got] == [False, True] * 4
    assert [f for _, f in lfe.assign_stills(base, 4)] == [False] * 4          # no repeat, no mirror
    import painter
    assert len({painter.MOVES[k % len(painter.MOVES)] for k in range(8)}) >= 6    # the moves vary shot to shot
    assert all(painter.MOVES[k % 8] != painter.MOVES[(k + 1) % 8] for k in range(40))


def test_the_edit_graph_crossfades_dips_and_renders_with_captions(sandbox, script):
    """A real ffmpeg run of the new graph: 3 shots, a crossfade, a dip, a quote card, the .ass, the fades."""
    from PIL import Image
    stills = []
    for i, c in enumerate([(120, 60, 40), (40, 90, 120), (90, 120, 50)]):
        p = sandbox / f"e{i}.png"
        Image.new("RGB", (1920, 1088), c).save(p)
        stills.append(p)
    lengths, trans = [1.6, 2.1, 1.0], [lfe.FADE, lfe.DIP]
    g = lf.video_graph(3, lengths, [(0.2, 1.4)], trans=trans, flips=[False, True, False], total=3.4,
                       ass=str(sandbox / "t.ass"), fontsdir=str(ROOT / "assets" / "fonts" / "ttf"))
    assert g.count("xfade=") == 2 and "transition=fade:" in g and "transition=fadeblack" in g and g.count("hflip") == 1
    assert "ass='" in g and "fade=t=out" in g and g.endswith("[vout]")
    words = _words("Anger costs more than the insult ever did", per=0.3)
    (sandbox / "t.ass").write_text(lfe.build_ass(lfe.caption_chunks(words), [{"n": 1, "heading": "The bill", "start": 0.2, "end": 1.4}],
                                                 (2.4, 3.2)), encoding="utf-8")
    card = lf.quote_card(next(p for p in script["parts"] if p["kind"] == "quote"), sandbox / "card.png")
    inputs = []
    for s, L in zip(stills, lengths):
        inputs += ["-loop", "1", "-framerate", "30", "-t", f"{L}", "-i", str(s)]
    inputs += ["-loop", "1", "-framerate", "30", "-t", "1.4", "-i", str(card)]
    out = sandbox / "e.mp4"
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", g, "-map", "[vout]", "-t", "3.4",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", str(out)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-800:]
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,duration",
                            "-of", "csv=p=0", str(out)], capture_output=True, text=True).stdout.strip()
    assert probe.startswith("1920,1080")


def test_the_music_graph_ducks_under_the_voice_and_lifts_at_the_cards(sandbox):
    g = lfe.music_graph("0", "1", 0.10, 6.0, [(1.0, 3.0)])
    assert "sidechaincompress" in g and "clip(min((t-1.00)" in g and "eval=frame" in g and g.endswith("[aout]")
    inputs = ["-f", "lavfi", "-i", "sine=frequency=300:duration=6", "-f", "lavfi", "-i", "sine=frequency=110:duration=6"]
    out = sandbox / "a.m4a"
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", g, "-map", "[aout]", "-t", "6", str(out)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-600:]
    assert out.exists() and out.stat().st_size > 1000


# ------------------------------------------------------------------ voice takes and their word timings are kept
def test_narrate_keeps_every_take_with_its_words_and_a_second_run_spends_nothing(sandbox, script, monkeypatch):
    monkeypatch.setenv("REEL_STILL_CACHE", str(sandbox / "cache"))
    import tts
    monkeypatch.setattr(tts, "_VOICE_PRUNED", set(), raising=False)
    calls = []

    def synth(text, out):
        calls.append(text)
        _tone(out, 1.0)
        return out, _words(text, per=0.05)
    small = {"parts": script["parts"][:2]}
    assert not lf.voice_cached(small)
    first = lf.narrate(small, sandbox / "v1", synth=synth)
    assert len(calls) == 2 and first["words"][0][0][0] == script["parts"][0]["text"].split()[0]
    assert lf.voice_cached(small)
    second = lf.narrate(small, sandbox / "v2", synth=lambda *a: pytest.fail("a cached take must not be voiced again"))
    assert len(calls) == 2 and second["words"] == first["words"] and second["duration"] == pytest.approx(first["duration"], abs=0.05)


# ------------------------------------------------------------------ re-render an uploaded video
def test_rerender_picks_the_script_by_date_never_paints_and_records_the_new_preview(sandbox, monkeypatch, script, capsys):
    (sandbox / "2026-11-24.json").write_text(json.dumps(script))
    lf.save_state({"public_after_approval": True, "first_preview_sent": True,
                   "uploaded": [{"date": "2026-11-24", "video_id": "OLD1", "privacy": "private"}], "scripts": []})
    out = sandbox / "rr"
    seen = {}

    def fake_render(path, o):
        seen["path"] = path
        o.mkdir(parents=True, exist_ok=True)
        (o / "long_form.mp4").write_bytes(b"x")
        (o / "thumbnail.jpg").write_bytes(b"x")
        (o / "meta.json").write_text(json.dumps({"script": path.name, "title": "T", "tags": [], "description": "D"}))
        return 0
    monkeypatch.setattr(lf, "render_script", fake_render)
    import painter
    monkeypatch.setattr(painter, "painted_still", lambda *a, **k: pytest.fail("a re-render never paints"))

    def fake_pub(video, title, desc, tags, privacy="public"):
        seen["privacy"] = privacy
        return {"video_id": "NEW2", "url": "https://youtube.com/watch?v=NEW2"}
    monkeypatch.setattr(publish, "publish_longform", fake_pub)
    monkeypatch.setattr(publish, "set_thumbnail", lambda *a, **k: True)
    assert lf.main(["rerender", "--date", "2026-11-24", "--out", str(out)]) == 0
    assert seen["path"].name == "2026-11-24.json" and seen["privacy"] == "private"     # private even once approved
    st = lf.load_state()
    assert st["current_preview"]["video_id"] == "NEW2" and st["current_preview"]["cut"] == 2
    assert [p["video_id"] for p in st["previews"]] == ["OLD1", "NEW2"]                  # the old one is never dropped
    assert st["uploaded"] == [{"date": "2026-11-24", "video_id": "OLD1", "privacy": "private"}]   # no second upload row
    lines = [json.loads(x) for x in (sandbox / "outbox.jsonl").read_text().splitlines()]
    assert lines[0]["ask"] == "long-form-preview" and lines[0]["closed"] and "NEW2" in lines[0]["outcome"]
    assert lines[1]["ask"] == "long-form-preview-2" and "NEW2" in lines[1]["create"]["pitch"]
    assert [o["id"] for o in lines[1]["create"]["options"]] == ["publish", "redo"]
    assert lf.main(["rerender", "--date", "2030-01-01", "--out", str(out)]) == 1        # no such script
    assert "no script for 2030-01-01" in capsys.readouterr().out


def test_rerender_without_upload_renders_only(sandbox, monkeypatch, script):
    (sandbox / "2026-11-24.json").write_text(json.dumps(script))
    monkeypatch.setattr(lf, "render_script", lambda p, o: 0)
    monkeypatch.setattr(publish, "publish_longform", lambda *a, **k: pytest.fail("no upload with --no-upload"))
    assert lf.main(["rerender", "--date", "2026-11-24", "--no-upload"]) == 0


def test_the_rerender_workflow_step_dispatches_with_a_date_and_never_paints():
    wf = (ROOT / ".github" / "workflows" / "long-form.yml").read_text()
    assert "options: [all, script, paint, render, rerender, publish]" in wf and "      date:" in wf
    assert "long_form.py rerender --date" in wf and "env.STEP == 'rerender'" in wf
    step = wf[wf.index("Re-render an uploaded video"):wf.index("Commit the script, the state")]
    assert "ELEVENLABS_API_KEY" in step and "YOUTUBE_REFRESH_TOKEN" in step and "CLOUDFLARE" not in step   # no painting key
    assert "step=rerender" in wf and "FORCE=--force" in wf                       # the gate is forced open for it
    for name in ("Paint the stills", "Write the next script"):
        i = wf.index(name)
        assert "rerender" not in wf[i:wf.index("run:", i)]


def test_a_real_render_pass_captions_every_part_that_is_not_a_quote(sandbox, monkeypatch, script):
    """render_script end to end with fakes for the voice, the stills and mastering: the .ass, the graph and
    the meta are written, the video exists, and nothing is painted or voiced for real."""
    from PIL import Image
    script = {**script, "parts": script["parts"][:4]}      # narration, narration, quote, narration: all three kinds of part
    (sandbox / "s.json").write_text(json.dumps(script))
    still = sandbox / "still.png"
    Image.new("RGB", (1920, 1088), (60, 70, 80)).save(still)
    voice = _voice_for(script, per=0.004)
    voice["audio"] = sandbox / "n.m4a"
    _tone(voice["audio"], voice["duration"])
    monkeypatch.setattr(lf, "voice_cached", lambda s: True)
    monkeypatch.setattr(lf, "narrate", lambda s, w, synth=None: voice)
    monkeypatch.setattr(lf, "paint_shots", lambda s, n, limit=None, painter_fn=None: [still] * n)
    monkeypatch.setattr(lf, "_music", lambda w, s: None)
    import master
    monkeypatch.setattr(master, "master", lambda p: "ok")
    monkeypatch.setattr(lfe, "END_SECONDS", 1.0)
    monkeypatch.setattr(lfe, "MAX_SHOT", 100.0)            # few shots: the graph runs fast
    monkeypatch.setattr(lf, "validate_script", lambda s: [])
    monkeypatch.setattr(lf, "shot_count", lambda s: 3)
    out = sandbox / "o"
    assert lf.render_script(sandbox / "s.json", out) == 0
    ass = (out / "long_form.ass").read_text()
    assert ass.count("Dialogue:") > 20 and "FOLLOW FOR MORE" in ass
    meta = json.loads((out / "meta.json").read_text())
    assert meta["script"] == "s.json" and (out / "long_form.mp4").exists() and (out / "thumbnail.jpg").exists()


# ------------------------------------------------------------------ publish-preview (owner 2026-12-04: "go")
class _FakeYT:
    """videos().list(part=status) returns what YouTube holds; videos().update records the body."""
    STATUS = {"uploadStatus": "processed", "privacyStatus": "private", "license": "youtube",
              "embeddable": True, "publicStatsViewable": True, "madeForKids": False,
              "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True}

    def __init__(self, items=None):
        self.calls = []
        self.items = items

    def videos(self):
        return self

    def list(self, **kw):
        self.calls.append(("list", kw))
        m = MagicMock()
        m.execute.return_value = {"items": self.items if self.items is not None
                                  else [{"id": kw["id"], "status": dict(self.STATUS)}]}
        return m

    def update(self, **kw):
        self.calls.append(("update", kw))
        m = MagicMock()
        m.execute.return_value = {"id": kw["body"]["id"]}
        return m


# Everything the owner's upload set survives; only the visibility changes; YouTube's own fields stay out.
_PUBLIC_BODY = {"id": "NEW", "status": {"privacyStatus": "public", "license": "youtube", "embeddable": True,
                                        "publicStatsViewable": True, "selfDeclaredMadeForKids": False,
                                        "containsSyntheticMedia": True}}


def _pub_state(sandbox):
    lf.save_state({"public_after_approval": False, "first_preview_sent": True,
                   "uploaded": [{"date": "2026-11-24", "video_id": "OLD", "privacy": "private"}],
                   "previews": [{"video_id": "OLD", "cut": 1}, {"video_id": "NEW", "cut": 2}],
                   "current_preview": {"date": "2026-11-24", "video_id": "NEW",
                                       "url": "https://youtube.com/watch?v=NEW", "cut": 2}})


def test_publish_preview_makes_one_call_sets_state_and_is_idempotent(sandbox):
    _pub_state(sandbox)
    yt = _FakeYT()
    assert lf.cmd_publish_preview(None, yt=yt) == 0
    assert yt.calls == [("list", {"part": "status", "id": "NEW"}),
                        ("update", {"part": "status", "body": _PUBLIC_BODY})]
    st = lf.load_state()
    assert st["public_after_approval"] is True
    assert st["published"]["video_id"] == "NEW" and st["published"]["date"] == dt.date.today().isoformat()
    assert st["uploaded"][0]["privacy"] == "private" and len(st["previews"]) == 2   # untouched
    lines = [json.loads(x) for x in (sandbox / "outbox.jsonl").read_text().splitlines()]
    assert len(lines) == 1 and lines[0]["who"] == "Claude" and lines[0]["kind"] == "done"
    assert lines[0]["text"] == "The long video is public: https://youtube.com/watch?v=NEW"
    assert lf.cmd_publish_preview(None, yt=yt) == 0                    # second run: nothing
    assert len(yt.calls) == 2 and len((sandbox / "outbox.jsonl").read_text().splitlines()) == 1


def test_set_privacy_keeps_every_other_setting_and_drops_a_schedule():
    import publish
    yt = _FakeYT(items=[{"id": "V", "status": dict(_FakeYT.STATUS, publishAt="2026-12-24T12:00:00Z",
                                                   failureReason="x", rejectionReason="y")}])
    publish.set_privacy("V", "public", yt=yt)
    body = yt.calls[-1][1]["body"]
    assert body["id"] == "V" and body["status"] == _PUBLIC_BODY["status"]      # publishAt + read-only gone
    yt = _FakeYT(items=[{"id": "V", "status": dict(_FakeYT.STATUS, privacyStatus="public",
                                                   publishAt="2026-12-24T12:00:00Z")}])
    publish.set_privacy("V", "private", yt=yt)
    st = yt.calls[-1][1]["body"]["status"]
    assert st["privacyStatus"] == "private" and st["publishAt"] == "2026-12-24T12:00:00Z"


def test_set_privacy_refuses_a_missing_video_and_a_bad_value():
    import publish
    yt = _FakeYT(items=[])
    with pytest.raises(RuntimeError):
        publish.set_privacy("GONE", "public", yt=yt)
    assert [c[0] for c in yt.calls] == ["list"]                                 # nothing was updated
    with pytest.raises(ValueError):
        publish.set_privacy("V", "Public", yt=_FakeYT())


def test_a_failed_publish_records_nothing(sandbox):
    _pub_state(sandbox)
    with pytest.raises(RuntimeError):
        lf.cmd_publish_preview(None, yt=_FakeYT(items=[]))
    st = lf.load_state()
    assert "published" not in st and st["public_after_approval"] is False
    assert not (sandbox / "outbox.jsonl").exists() or not (sandbox / "outbox.jsonl").read_text().strip()


def test_publish_preview_without_a_preview_does_nothing(sandbox):
    yt = _FakeYT()
    assert lf.cmd_publish_preview(None, yt=yt) == 1 and yt.calls == []


def test_publish_step_in_the_workflow_runs_only_the_publish():
    wf = (ROOT / ".github/workflows/long-form.yml").read_text()
    assert "options: [all, script, paint, render, rerender, publish]" in wf
    i = wf.index("\n  publish:\n")
    j = wf.index("\n  guard:\n")
    job = "\n".join(l for l in wf[i:j].splitlines() if not l.strip().startswith("#"))
    assert "inputs.step == 'publish'" in job and "long_form.py publish-preview" in job
    for bad in ("paint", "render", "ffmpeg", "still_cache", "ELEVENLABS"):
        assert bad not in job
    assert "inputs.step != 'publish'" in wf[j:j + 200]                 # the long-video job never runs for it
