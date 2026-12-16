"""third_format_wanted must accept the air day as an ISO string: up_next passes one
(it crashed edit-preview from 2026-12-16 04:37 UTC: str >= date)."""
import datetime
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import edit_type  # noqa: E402


def test_iso_string_day_is_compared_as_a_date(monkeypatch):
    monkeypatch.delenv("REEL_THIRD_FORMAT", raising=False)
    monkeypatch.setenv("REEL_THIRD_FORMAT_FROM", "2026-12-17")
    assert edit_type.third_format_wanted("2026-12-16") is False
    assert edit_type.third_format_wanted("2026-12-17") is True
    assert edit_type.third_format_wanted(datetime.date(2026, 12, 18)) is True
