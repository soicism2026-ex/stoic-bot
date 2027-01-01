"""
Apelles' rehearsal goes to the HQ: the next Short, rendered before it airs.

    python scripts/up_next.py need                     # edit-preview: is the next Short rehearsed?
    python scripts/up_next.py publish data/preview     # edit-preview, after the render
    python scripts/up_next.py fetch /tmp/upnext        # the HQ sync, in a Claude session

`need` (2026-10-25) lets edit-preview run right after every Producer run
instead of only on its two crons, which GitHub fired 2-5 hours late (the
19:40 rehearsal of 10-24 started at 21:50, three hours before its post). It
prints `go` or `skip: <why>`: skip when the release already holds the next
edit for its air day with the sounds the live run will pick (`plan`: music
and sound effects, so approving new music re-rehearses it), or when two
rehearsals failed today (a broken render must not burn a Brian read on every
retry; Apelles already shows as failed).

`publish` (GitHub Actions, GH_TOKEN) puts two files in the `up-next` release,
a prerelease that only ever holds these two:
  up-next.mp4    the rehearsal, re-encoded for a phone (720 px wide, ~2-3 MB)
  up-next.json   what it is: the edit id, quote, hook, author, citation, the
                 day it airs, the voice that spoke, when, the run, and the
                 planned sounds it was made with
Release assets live outside git, so no video enters the repo's history (the
"never commit video files" rule).

`fetch` downloads both from the release's public URLs (no token: the HQ sync
session has no GitHub API access) and prints one JSON line: the metadata with
"ok": true and "file": the local video, or {"ok": false, "error": ...}. The
sync then uploads the video to the HQ's asset store and writes `hq/upnext`
(CLAUDE.md "HQ app").
"""
from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = "soicism2026-ex/stoic-bot"
TAG = "up-next"
VIDEO, META = "up-next.mp4", "up-next.json"
PUBLIC = f"https://github.com/{REPO}/releases/download/{TAG}/"


def phone_cut(src: Path, dst: Path) -> Path:
    """720 px wide H.264 + AAC with the index up front, so it starts at once on
    a phone. The 1080x1920 master is ~15 MB; this is ~2-3 MB."""
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-vf", "scale=720:-2",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "26",
                    "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(dst)],
                   check=True)
    return dst


def _rows() -> list[dict]:
    import csv
    p = ROOT / "data" / "posts.csv"
    return list(csv.DictReader(open(p, encoding="utf-8"))) if p.exists() else []


def plan(rows: list[dict], air_day: str, style: str | None = "auto") -> dict:
    """The sounds the live run will pick for the Short airing on `air_day`,
    from the repo alone (no MUSIC_KEY): the music track by its approval flag,
    and the opening impact and whoosh. Stored with each rehearsal, so `need`
    re-renders when they change, e.g. when the owner approves new music
    (2026-10-27: nine tracks joined the shuffle the day after a rehearsal)."""
    sys.path.insert(0, str(ROOT / "src"))
    import airday  # noqa: PLC0415
    import edit_music  # noqa: PLC0415
    import sfx  # noqa: PLC0415
    music = edit_music.planned(rows, seed=air_day)
    # The style lab (src/style_lab.py, decisions 2026-12-17): the 04 UTC Short airs one of five
    # styles, fingerprinted like a third-slot entry so a change of style re-rehearses. "auto" =
    # the style the live run would pick now (REEL_STYLE_LAB_FROM/UNTIL); describe() passes the
    # style the render actually used. The fast cut airs its own track.
    import style_lab  # noqa: PLC0415
    if style == "auto":
        try:
            style = style_lab.next_style(rows, air_day, airday.live_cap())
            # a "5 rules" list in the third slot is rendered, and remembered, as that style too
            import third_slot  # noqa: PLC0415
            nxt = third_slot.next_id(rows, air_day, airday.live_cap()) if not style else None
            if nxt and any(e["id"] == nxt and e["kind"] == third_slot.RULES for e in third_slot.load()):
                style = style_lab.RULES_STYLE
        except Exception:  # noqa: BLE001  a fingerprint never stops a rehearsal
            style = None
    if style in style_lab.STYLES and style_lab.STYLES[style].get("music"):
        music = style_lab.STYLES[style]["music"]
    out = {"music": f"{edit_music.PREFIX}{music}" if music else None, "style": style or None}
    for role in sfx.ROLES:
        t = sfx.pick(role, air_day, audition=False)
        out[role] = t["id"] if t else None
    # Fama's hook for the next post (None on a normal Short): a new topical
    # plan re-rehearses it.
    import edits  # noqa: PLC0415
    top = edits.topical_for(rows)
    out["topical"] = top["hook"] if top else None
    return out


def scenes_hash(edit_id: str | None) -> str:
    """A short fingerprint of the quote's `scenes` (and its stills) as shelved
    now. Stored with each rehearsal: when Longinus or the crew rewrite a shot
    and push, the next edit-preview run sees the change and re-rehearses
    (only the changed shot is repainted; the rest comes from the stills cache)."""
    if not edit_id:
        return ""
    import hashlib
    bank = []
    for name in ("edit_quotes.json", "third_slot.json"):       # the day's third Short may be a list or a story
        try:
            bank += json.loads((ROOT / "data" / name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
    q = next((x for x in bank if x.get("id") == edit_id), None)
    if not q:
        return ""
    fields = {"scenes": q.get("scenes"), "still": q.get("still"), "visuals": q.get("visuals")}
    # The emotional look's face-first shots (live from 2026-11-26) count too, but
    # only when a quote has them, so every other quote keeps its stored hash.
    if q.get("scenes_emotional"):
        fields["scenes_emotional"] = q.get("scenes_emotional")
    key = json.dumps(fields, sort_keys=True, ensure_ascii=False)
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:12]


def describe(preview: Path, now: dt.datetime | None = None) -> dict:
    meta = json.loads((preview / "meta.json").read_text(encoding="utf-8"))
    meta["renderedAt"] = (now or dt.datetime.now(dt.timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")
    meta["run"] = os.environ.get("RUN_URL", "")
    if meta.get("airDay"):
        meta["plan"] = plan(_rows(), meta["airDay"], style=meta.get("style"))
    meta["scenesHash"] = scenes_hash(meta.get("edit"))
    meta["topical"] = meta.get("topical") or None
    return meta


def need(next_edit: str | None, air_day: str, current: dict | None,
         failures_today: int, planned: dict | None = None) -> tuple[bool, str]:
    """Should a scheduled or post-triggered rehearsal render now? `planned`
    is plan() for the next Short; a rehearsal made with other sounds is stale."""
    if not next_edit:
        return False, "skip: no edit left to rehearse (the shelf is empty)"
    same = bool(current) and current.get("edit") == next_edit and current.get("airDay") == air_day
    was = (current or {}).get("plan") or {}
    changed = [f"{k} {was.get(k)} -> {v}" for k, v in (planned or {}).items() if was.get(k) != v]
    if same and current.get("scenesHash") and current.get("scenesHash") != scenes_hash(next_edit):
        changed.append("scenes rewritten since the rehearsal")
    if same and not changed:
        return False, f"skip: {next_edit} for {air_day} is already rehearsed ({current.get('renderedAt')})"
    if failures_today >= 2:
        return False, f"skip: {failures_today} rehearsals failed today; waiting for a fix"
    if same:
        return True, f"go: re-rehearse {next_edit} for {air_day}: " + "; ".join(changed)
    return True, f"go: rehearse {next_edit} for {air_day}"


def _failures_today(now: dt.datetime) -> int:
    """Failed edit-preview runs today (UTC), from the Actions API; 0 if unknown."""
    try:
        out = _gh("api", "-X", "GET", f"repos/{os.environ.get('GITHUB_REPOSITORY', REPO)}/actions/workflows/"
                  f"edit-preview.yml/runs", "-f", f"created=>={now.date().isoformat()}",
                  "-f", "status=failure", "--jq", ".total_count", check=False, repo=False)
        return int((out.stdout or "0").strip() or 0)
    except Exception:  # noqa: BLE001
        return 0


def _need_cli() -> int:
    sys.path.insert(0, str(ROOT / "src"))
    import airday  # noqa: PLC0415
    import edits  # noqa: PLC0415
    import third_slot  # noqa: PLC0415
    rows = _rows()
    day = airday.next_air_day(rows, airday.live_cap()).isoformat()
    q = edits.pick(rows, day)     # an entry's `air_day` is keyed to the day the post airs
    # The day's third Short may be a list or a story (decisions 2026-12-16): its entry id
    # is what the rehearsal must hold, exactly as the live run will pick it.
    third = third_slot.next_id(rows, day, airday.live_cap())
    if third:
        q = {"id": third}
    elif q and q.get("hookSet"):
        # the style lab's slot never airs a hard-hook quote (daily_post._lab_safe_edit)
        import style_lab  # noqa: PLC0415
        if style_lab.next_style(rows, day, airday.live_cap()):
            q = edits.pick_without_hookset(rows, day=day) or q
    current = None
    try:
        with urllib.request.urlopen(urllib.request.Request(
                PUBLIC + META, headers={"User-Agent": "stoic-bot-hq"}), timeout=30) as r:
            current = json.loads(r.read())
    except Exception:  # noqa: BLE001
        pass   # no release yet, or GitHub didn't answer: rehearse
    go, why = need(q and q["id"], day, current, _failures_today(dt.datetime.now(dt.timezone.utc)),
                   plan(rows, day))
    print(why)
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a", encoding="utf-8") as fh:
            fh.write(f"go={'1' if go else '0'}\n")
    return 0


def _gh(*args: str, check: bool = True, repo: bool = True) -> subprocess.CompletedProcess:
    extra = ["--repo", os.environ.get("GITHUB_REPOSITORY", REPO)] if repo else []
    return subprocess.run(["gh", *args, *extra], capture_output=True, text=True, check=check)


def publish(preview: Path) -> dict:
    meta = describe(preview)
    src = preview / meta["video"]
    if not src.exists():
        raise SystemExit(f"no rehearsal video at {src}")
    out = preview / "up-next"
    out.mkdir(exist_ok=True)
    phone_cut(src, out / VIDEO)
    meta["bytes"] = (out / VIDEO).stat().st_size
    (out / META).write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if _gh("release", "view", TAG, check=False).returncode != 0:
        _gh("release", "create", TAG, "--prerelease", "--title", "Up next (HQ)",
            "--notes", "The next Short, rehearsed by edit-preview before it airs, for the "
                       "owner's HQ app. Never posted. Replaced twice a day; holds only "
                       f"{VIDEO} and {META}. Auto-managed: do not delete.")
    _gh("release", "upload", TAG, str(out / VIDEO), str(out / META), "--clobber")
    print(f"up next: {meta.get('edit')} for {meta.get('airDay')} "
          f"({meta['bytes'] // 1024} KB) -> {PUBLIC}{VIDEO}")
    return meta


def _download(url: str, dst: Path) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": "stoic-bot-hq"})
    with urllib.request.urlopen(req, timeout=60) as r:
        dst.write_bytes(r.read())


def fetch(dest: Path) -> dict:
    dest.mkdir(parents=True, exist_ok=True)
    try:
        _download(PUBLIC + META, dest / META)
        meta = json.loads((dest / META).read_text(encoding="utf-8"))
        _download(PUBLIC + VIDEO, dest / VIDEO)
        if (dest / VIDEO).stat().st_size < 10_000:
            raise ValueError("the video is too small to be a render")
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"{type(e).__name__}: {e}"[:300]}
    return {**meta, "ok": True, "file": str(dest / VIDEO)}


def main() -> int:
    if sys.argv[1:] == ["need"]:
        return _need_cli()
    if len(sys.argv) != 3 or sys.argv[1] not in ("publish", "fetch"):
        print(__doc__)
        return 2
    if sys.argv[1] == "publish":
        publish(Path(sys.argv[2]))
        return 0
    got = fetch(Path(sys.argv[2]))
    print(json.dumps(got, ensure_ascii=False))
    return 0 if got["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
