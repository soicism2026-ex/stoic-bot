"""The YouTube health check prints and never writes; one failing section never hides the others."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import yt_health  # noqa: E402


def test_recent_rows_are_uploads_on_or_after_the_day():
    rows = yt_health.recent_rows("2026-12-15")
    assert rows and all(r["date"] >= "2026-12-15" and r["video_id"].strip() for r in rows)


def test_a_failing_section_prints_failed_and_the_next_one_runs(capsys):
    yt_health.section("one", lambda: (_ for _ in ()).throw(RuntimeError("boom")))
    yt_health.section("two", lambda: print("  ran"))
    out = capsys.readouterr().out
    assert "FAILED: RuntimeError: boom" in out and "== two" in out and "ran" in out


def test_no_credentials_means_failed_sections_not_a_crash(monkeypatch, capsys):
    for k in ("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN"):
        monkeypatch.delenv(k, raising=False)
    assert yt_health.main(["--since", "2026-12-15"]) == 0
    assert "FAILED" in capsys.readouterr().out


def test_the_workflow_is_manual_and_read_only():
    wf = (ROOT / ".github" / "workflows" / "youtube-health.yml").read_text()
    assert "workflow_dispatch" in wf and "schedule" not in wf and "contents: read" in wf
    assert "python scripts/yt_health.py" in wf
