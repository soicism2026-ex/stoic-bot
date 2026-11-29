"""The Shorts' still-cache chain (2026-11-29).

daily-short.yml and edit-preview.yml share ONE linear chain of GitHub cache
entries, `shorts-stills-<run_id>`. A run restores the newest entry, takes a
snapshot of data/still_cache here, and at the end saves a NEW entry only when
the run ADDED or CHANGED something (a new still, a voice take, the neuron
ledger). A run that painted nothing saves nothing, so an older snapshot can
never become the newest entry again (the bug that made the 03:28 post paint
all 7 shots the rehearsal had already painted).

    python3 scripts/still_cache_chain.py snapshot [DIR]
    python3 scripts/still_cache_chain.py finish   [DIR] [--gh-output]

`finish` compares with the snapshot, prints and (with --gh-output) writes
`changed=true|false` to $GITHUB_OUTPUT, and, only when changed, prunes
stills and voice takes older than 14 days (mtime) before the cache is saved.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

DEFAULT_DIR = ROOT / "data" / "still_cache"
PRUNE_DAYS = 14.0
LEDGER = "neurons.json"


def _snapshot_path() -> Path:
    base = os.environ.get("RUNNER_TEMP") or os.environ.get("TMPDIR") or "/tmp"
    return Path(base) / "still_cache.manifest.json"


def manifest(cache: Path) -> dict:
    """{relative path: size}, plus a content hash for the ledger (it changes
    without changing size: the day's spend rewrites a number)."""
    out: dict = {}
    if not cache.is_dir():
        return out
    for f in sorted(cache.rglob("*")):
        if not f.is_file():
            continue
        rel = f.relative_to(cache).as_posix()
        try:
            tag = f"{f.stat().st_size}"
            if f.name == LEDGER:
                tag += ":" + hashlib.sha256(f.read_bytes()).hexdigest()[:16]
        except OSError:
            continue
        out[rel] = tag
    return out


def changed(before: dict, after: dict) -> bool:
    """True when something was ADDED or CHANGED; deletions alone (the 21-day
    prune at the start of a run) never justify a new cache entry."""
    return any(after[k] != before.get(k) for k in after)


def prune(cache: Path, days: float = PRUNE_DAYS) -> int:
    """Delete stills (imagegen's own pruner) and voice takes older than `days`."""
    n = 0
    try:
        import imagegen
        n += imagegen.prune_still_cache(cache, days=days)
    except Exception as e:  # noqa: BLE001 - pruning must never block the save
        print(f"[still-cache] still prune skipped: {e}")
    voice = cache / "voice"
    cutoff = time.time() - days * 86400
    if voice.is_dir():
        for f in voice.iterdir():
            try:
                if f.suffix in (".mp3", ".json") and f.stat().st_mtime < cutoff:
                    f.unlink()
                    n += 1
            except OSError:
                continue
    return n


def main(argv: list[str]) -> int:
    args = [a for a in argv[1:] if not a.startswith("--")]
    gh = "--gh-output" in argv
    if not args or args[0] not in ("snapshot", "finish"):
        print(__doc__)
        return 2
    cache = Path(args[1]) if len(args) > 1 else DEFAULT_DIR
    if not cache.is_absolute():
        cache = ROOT / cache
    snap = _snapshot_path()
    if args[0] == "snapshot":
        m = manifest(cache)
        snap.write_text(json.dumps(m), encoding="utf-8")
        print(f"[still-cache] restored {len(m)} files")
        return 0
    try:
        before = json.loads(snap.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        before = {}
    after = manifest(cache)
    did = changed(before, after)
    pruned = prune(cache) if did else 0
    print(f"[still-cache] {len(before)} files restored, {len(after)} now, "
          f"changed={str(did).lower()}, pruned {pruned}")
    if gh and os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as fh:
            fh.write(f"changed={str(did).lower()}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
