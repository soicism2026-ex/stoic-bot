"""Shared test setup.

Cicero's dated test "undo-nov16" (Nov 20-22, 2026) is live in the real ledger
and switches Fama's news tie-ins off and the comment ask back on. Every other
test describes the normal behaviour, so it runs with the test off, and only
tests/test_undo_nov16.py (which sets its own ledger) sees the real function.
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))


@pytest.fixture(autouse=True)
def _undo_nov16_off(request, monkeypatch):
    if request.module.__name__.endswith("test_undo_nov16"):
        return
    import edits
    monkeypatch.setattr(edits, "undo_nov16_active", lambda day=None: False)


@pytest.fixture(autouse=True)
def _feedback_round_off(request, monkeypatch):
    """The feedback round (Dec 2-4, 2026; data/feedback_ask.json) is live in the
    real config, and the real clock sits inside it today. Every other test
    describes the normal behaviour, so it runs with the round off; only
    tests/test_feedback_round.py sees the real file."""
    if request.module.__name__.endswith("test_feedback_round"):
        return
    import feedback_ask
    monkeypatch.setattr(feedback_ask, "CONFIG", ROOT / "data" / "_no_feedback_round.json")


@pytest.fixture(autouse=True)
def _no_outages(request, monkeypatch):
    """data/outages.json names real days (YouTube's Shorts outage, Dec 16-22, 2026) whose
    numbers no test of the channel may read. The unit tests' made-up numbers sit on the same
    dates, so they run with no outage; only tests/test_outages.py sees the real file."""
    if request.module.__name__.endswith("test_outages"):
        return
    import outages
    monkeypatch.setattr(outages, "FILE", ROOT / "data" / "_no_outages.json")
