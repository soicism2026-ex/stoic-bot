"""The Shorts' still-cache chain (2026-11-29): one linear chain of
`shorts-stills-<run_id>` entries, saved only when a run added something.
Before, every workflow saved `stills-<run>` and restored the bare `stills-`,
so a run that posted nothing could re-save an OLDER snapshot as the newest
entry, and the 03:28 post repainted all 7 shots its rehearsal had painted."""
import importlib.util
import os
import re
import sys
import time
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
WF = ROOT / ".github" / "workflows"
SHORTS = ("daily-short.yml", "edit-preview.yml")


def _load(name):
    return yaml.safe_load((WF / name).read_text(encoding="utf-8"))


def _steps(name):
    out = []
    for job in _load(name)["jobs"].values():
        out += job.get("steps", [])
    return out


def _cache_steps(name):
    return [s for s in _steps(name) if str(s.get("uses", "")).startswith("actions/cache")]


def _restore_lines(step):
    keys = (step.get("with") or {}).get("restore-keys", "") or ""
    return [k.strip() for k in str(keys).splitlines() if k.strip()]


def test_bare_stills_prefix_only_as_switchover_in_the_two_shorts():
    for f in sorted(WF.glob("*.y*ml")):
        for s in _cache_steps(f.name):
            lines = _restore_lines(s)
            if "stills-" in lines:
                assert f.name in SHORTS, f"{f.name} restores the bare 'stills-' prefix"
                assert lines == ["shorts-stills-", "stills-"], "fallback must come after shorts-stills-"
            key = str((s.get("with") or {}).get("key", ""))
            assert not key.startswith("stills-"), f"{f.name} saves into the old shared namespace"


@pytest.mark.parametrize("name", SHORTS)
def test_shorts_restore_then_save_only_on_change(name):
    steps = _steps(name)
    both = [s for s in steps if str(s.get("uses", "")).startswith("actions/cache@")
            and "still_cache" in str((s.get("with") or {}).get("path", ""))]
    assert not both, "the single restore+save cache step is gone"
    restore = [s for s in steps if str(s.get("uses", "")).startswith("actions/cache/restore@v4")]
    save = [s for s in steps if str(s.get("uses", "")).startswith("actions/cache/save@v4")]
    assert len(restore) == 1 and len(save) == 1
    assert restore[0]["with"]["key"] == "shorts-stills-${{ github.run_id }}"
    assert save[0]["with"]["key"] == "shorts-stills-${{ github.run_id }}"
    assert restore[0]["with"]["path"] == save[0]["with"]["path"] == "data/still_cache"
    cond = save[0]["if"]
    assert "always()" in cond and "steps.stills_done.outputs.changed == 'true'" in cond
    assert steps.index(restore[0]) < steps.index(save[0])
    snap = [i for i, s in enumerate(steps) if "still_cache_chain.py snapshot" in str(s.get("run", ""))]
    fin = [i for i, s in enumerate(steps) if "still_cache_chain.py finish --gh-output" in str(s.get("run", ""))]
    assert snap and fin
    assert steps.index(restore[0]) < snap[0] < fin[0] < steps.index(save[0])
    assert steps[fin[0]]["id"] == "stills_done" and steps[fin[0]].get("if") == "always()"


def test_namespaces_are_distinct():
    def key_of(name):
        ks = [str(s["with"]["key"]) for s in _cache_steps(name) if "still_cache" in str(s["with"].get("path", ""))]
        assert ks, name
        return ks
    assert all(k.startswith("shorts-stills-") for n in SHORTS for k in key_of(n))
    assert all(k.startswith("lab-stills-") for k in key_of("design-lab.yml"))
    assert all(k.startswith("longform-stills-") for k in key_of("long-form.yml"))
    assert all(k.startswith("wallpapers-stills-") for k in key_of("wallpapers.yml"))
    # nobody saves into another namespace; only the lab and the probe may READ the Shorts'
    for name in ("design-lab.yml", "edge-probe.yml"):
        for s in _cache_steps(name):
            for line in _restore_lines(s):
                assert line.startswith(("shorts-stills-", "lab-stills-", "probe-stills-")) or (
                        name == "design-lab.yml" and line.startswith("stills-lab-")), (name, line)  # the lab's one-time switch-over to its pre-rename paintings (2026-11-29)
    for name in ("long-form.yml", "wallpapers.yml"):
        for s in _cache_steps(name):
            for line in _restore_lines(s):
                assert line.startswith(("longform-stills-", "wallpapers-stills-")), (name, line)
    # prefixes must not shadow each other: no key starts with another namespace's prefix
    prefixes = ["shorts-stills-", "lab-stills-", "longform-stills-", "wallpapers-stills-", "probe-stills-"]
    for p in prefixes:
        for q in prefixes:
            assert p == q or not p.startswith(q)


def test_the_lab_never_saves_where_the_shorts_restore():
    for s in _cache_steps("design-lab.yml"):
        assert not str(s["with"]["key"]).startswith("shorts-")


# ---- the helper script ------------------------------------------------------

@pytest.fixture
def chain(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location("still_cache_chain", ROOT / "scripts" / "still_cache_chain.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    monkeypatch.setenv("RUNNER_TEMP", str(tmp_path))
    out = tmp_path / "gh_out"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    return m, out


def _run(m, cache, what, out):
    assert m.main(["x", what, str(cache), "--gh-output"]) == 0
    return out.read_text() if out.exists() else ""


def test_unchanged_run_does_not_save(chain, tmp_path):
    m, out = chain
    cache = tmp_path / "c"
    (cache / "voice").mkdir(parents=True)
    (cache / "a.png").write_bytes(b"x" * 2000)
    (cache / "neurons.json").write_text('{"d": 1}')
    _run(m, cache, "snapshot", out)
    assert "changed=false" in _run(m, cache, "finish", out)


def test_new_still_voice_take_or_ledger_change_saves(chain, tmp_path):
    m, out = chain
    cache = tmp_path / "c"
    (cache / "voice").mkdir(parents=True)
    (cache / "neurons.json").write_text('{"spent": 100}')
    for change in (lambda: (cache / "b.png").write_bytes(b"y" * 2000),
                   lambda: (cache / "voice" / "t.mp3").write_bytes(b"z" * 50),
                   lambda: (cache / "neurons.json").write_text('{"spent": 308}')):
        _run(m, cache, "snapshot", out)
        out.unlink(missing_ok=True)
        change()
        assert "changed=true" in _run(m, cache, "finish", out)
        out.unlink(missing_ok=True)


def test_deletions_alone_do_not_save_and_changed_prunes_old_files(chain, tmp_path):
    m, out = chain
    cache = tmp_path / "c"
    (cache / "voice").mkdir(parents=True)
    old = time.time() - 20 * 86400
    for p in (cache / "old.png", cache / "voice" / "old.mp3", cache / "keep.png"):
        p.write_bytes(b"q" * 2000)
    for p in (cache / "old.png", cache / "voice" / "old.mp3"):
        os.utime(p, (old, old))
    _run(m, cache, "snapshot", out)
    (cache / "keep.png").unlink()
    assert "changed=false" in _run(m, cache, "finish", out)
    assert (cache / "old.png").exists()          # nothing pruned when nothing is saved
    _run(m, cache, "snapshot", out)
    out.unlink()
    (cache / "new.png").write_bytes(b"n" * 2000)
    assert "changed=true" in _run(m, cache, "finish", out)
    assert not (cache / "old.png").exists() and not (cache / "voice" / "old.mp3").exists()
    assert (cache / "new.png").exists()
