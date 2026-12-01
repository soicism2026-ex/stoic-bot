"""The "Follow for tomorrow's" closing line (owner's Go on the HQ idea card
idea-end-follow, 2026-11-29): OFF by default; on, a small line in the v2 type
under the author for the last 1.5 s; never on the journal pitch Short."""
import datetime
import importlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
import edit_type as T  # noqa: E402

TIMES = [(3.0, 3.4), (3.4, 3.8), (3.8, 4.2), (4.2, 4.6)]


def _events(render, end=14.0):
    return render._type_v2_events("Stop fearing.", [0.2, 0.5], 2.0, "Fear is a habit.", "Seneca",
                                  TIMES, 0.0, None, end)


def _render(monkeypatch, **env):
    for k in ("REEL_END_FOLLOW", "REEL_END_FOLLOW_FROM", "REEL_END_CARD", "REEL_TODAY", "DRY_RUN"):
        monkeypatch.delenv(k, raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    import render
    return importlib.reload(render)


def test_off_by_default_the_events_are_unchanged(monkeypatch):
    r = _render(monkeypatch)
    base = _events(r)
    assert FOLLOW not in "\n".join(base)
    explicit_off = _render(monkeypatch, REEL_END_FOLLOW="0", REEL_END_FOLLOW_FROM="2020-01-01")
    assert _events(explicit_off) == base


FOLLOW = "Follow for tomorrow's"


def test_on_the_line_is_exact_and_only_in_the_last_1_5_seconds(monkeypatch):
    base = _events(_render(monkeypatch))
    on = _events(_render(monkeypatch, REEL_END_FOLLOW="1"))
    extra = [e for e in on if e not in base]
    assert [e for e in base if e not in on] == []
    assert extra and all("0:00:12.50,0:00:14.00" in e for e in extra)
    shown = [e for e in extra if "TypeQuote" in e]
    assert len(shown) == 1 and shown[0].endswith(FOLLOW) and "\\fad(200,0)" in shown[0]
    m = re.search(r"\\pos\(540,(\d+)\)", shown[0])
    assert 900 < int(m.group(1)) <= T.FOLLOW_MAX_BASE        # under the block, above the @handle
    assert T.FOLLOW_MAX_BASE < T.MARK_Y - 40 * 0.7            # clear of the watermark's caps
    assert "\\1c" in shown[0] and T.GOLD not in shown[0] and T.RED not in shown[0]


def test_the_air_day_switch(monkeypatch):
    for k in ("REEL_END_FOLLOW", "REEL_TODAY", "DRY_RUN"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("REEL_END_FOLLOW_FROM", "2026-12-01")
    assert T.end_follow_wanted(datetime.date(2026, 11, 30)) is False
    assert T.end_follow_wanted(datetime.date(2026, 12, 1)) is True
    # a rehearsal's REEL_TODAY is the air day
    monkeypatch.setenv("DRY_RUN", "1")
    monkeypatch.setenv("REEL_TODAY", "2026-12-02")
    assert T.end_follow_wanted() is True
    monkeypatch.setenv("REEL_TODAY", "2026-11-30")
    assert T.end_follow_wanted() is False
    monkeypatch.setenv("REEL_END_FOLLOW_FROM", "not-a-date")
    assert T.end_follow_wanted() is False


def test_explicit_flag_beats_the_date(monkeypatch):
    monkeypatch.setenv("REEL_END_FOLLOW_FROM", "2020-01-01")
    monkeypatch.setenv("REEL_END_FOLLOW", "0")
    assert T.end_follow_wanted() is False
    monkeypatch.setenv("REEL_END_FOLLOW_FROM", "2999-01-01")
    monkeypatch.setenv("REEL_END_FOLLOW", "1")
    assert T.end_follow_wanted() is True


def _card_env(**extra):
    import journal_cta as jc
    return dict(REEL_END_CARD=jc.card_text(), REEL_END_CARD_ACCENT=jc.CARD_ACCENT,
                REEL_END_CARD_SECONDS="2.5", **extra)


def test_under_the_journal_card_in_the_last_1_5_seconds(monkeypatch):
    off = _events(_render(monkeypatch, **_card_env()))
    on = _events(_render(monkeypatch, **_card_env(REEL_END_FOLLOW="1")))
    shown = [e for e in on if FOLLOW in e and "TypeQuote" in e]
    assert len(shown) == 1 and "0:00:12.50,0:00:14.00" in shown[0] and "\\fad(200,0)" in shown[0]
    y = int(re.search(r"\\pos\(540,(\d+)\)", shown[0]).group(1))
    sub_ys = [int(re.search(r"\\pos\(540,(\d+)\)", e).group(1)) for e in on
              if "Dialogue: 2" in e and "TypeAuthor" in e and "0:00:11.50" in e]
    assert sub_ys and max(sub_ys) < y <= T.FOLLOW_MAX_BASE + 20   # under the card, above the @handle
    assert T.FOLLOW_MAX_BASE < T.MARK_Y - 40 * 0.7
    assert all(FOLLOW not in e for e in off)


def test_switch_off_leaves_the_card_byte_for_byte(monkeypatch):
    import journal_cta as jc
    a = T.end_card_events(list(jc.CARD_LINES), jc.CARD_ACCENT, 11.5, 14.0)
    assert a == T.end_card_events(list(jc.CARD_LINES), jc.CARD_ACCENT, 11.5, 14.0, follow=False)
    assert FOLLOW not in "\n".join(a)
    f = T.end_card_events(list(jc.CARD_LINES), jc.CARD_ACCENT, 11.5, 14.0, follow=True)
    text = lambda evs: [e for e in evs if "Dialogue: 2" in e and FOLLOW not in e]
    assert text(f) == text(a)                                   # the card's own text is untouched
    off = _events(_render(monkeypatch, **_card_env(REEL_END_FOLLOW="0")))
    assert FOLLOW not in "\n".join(off)


def test_without_a_card_the_old_placement_is_unchanged(monkeypatch):
    on = _events(_render(monkeypatch, REEL_END_FOLLOW="1"))
    shown = [e for e in on if FOLLOW in e and "TypeQuote" in e]
    assert len(shown) == 1 and "0:00:12.50,0:00:14.00" in shown[0]


def test_the_design_lab_look(monkeypatch):
    import design_lab as lab
    assert lab.LOOKS["follow"]["REEL_END_FOLLOW"] == "1"
    assert lab.LABELS["follow"] == "With the follow line"
    assert lab.LOOKS["current"]["REEL_END_FOLLOW"] == "1" and lab.LOOKS["before"]["REEL_END_FOLLOW"] == "0"


def test_the_explained_follow_look():
    import design_lab as lab
    assert lab.LOOKS["explained_follow"] == {**lab.LOOKS["explained"], "REEL_END_FOLLOW": "1"}
    assert lab.LABELS["explained_follow"] == "Explained, journal card + follow line"


def test_the_tallest_block_still_clears_the_watermark(monkeypatch):
    long_q = " ".join(["the obstacle is the way and what stands in the way becomes the way"] * 2)
    block = T.layout_quote(long_q, "Marcus Aurelius", "", "Meditations 5.20")
    ev = T.follow_events(block, 12.5, 14.0)
    y = int(re.search(r"\\pos\(540,(\d+)\)", ev[-1]).group(1))
    assert y <= T.FOLLOW_MAX_BASE + 20 and y > block.bottom - 20
