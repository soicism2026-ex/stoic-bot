"""The journal end card must sit inside the iPhone-visible width (x 120..960 of
1080, 24 px of air each side = 792 px): a long line wraps, it never runs off."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import edit_type as T  # noqa: E402
import journal_cta  # noqa: E402

MAX = T.END_CARD_SAFE_W
CARDS = (journal_cta.CARD_LINES, journal_cta.EXPLAINED_CARD_LINES)


def test_the_safe_width_is_the_crop_less_24px_each_side():
    assert MAX == (T.CROP_R - T.CROP_L) - 2 * 24 == 792


def test_every_card_line_fits_after_wrapping():
    fa, fh = T.font(T.AUTHOR_FONT), T.font(T.HOOK_FONT)
    for lines in CARDS:
        lay = T.card_layout(list(lines))
        assert fh.width(lay["title"], lay["fs"]) <= MAX
        assert lay["subs"] and all(fa.width(x, lay["sub_fs"]) <= MAX for x in lay["subs"])
        assert " ".join(lay["subs"]).split() == " ".join(lines[1:]).split()        # nothing lost
    lay = T.card_layout(list(journal_cta.EXPLAINED_CARD_LINES))
    assert lay["subs"][:2] == ["30 days to the man you", "keep promising to be"]
    assert lay["subs"][2:] == ["Day one starts tonight.", "Link on our channel page"]
    assert lay["sub_fs"] == T.END_CARD_SUB_FS                                      # wrapped, not shrunk


def test_a_short_card_is_unchanged():
    lay = T.card_layout(list(journal_cta.CARD_LINES))
    assert lay["subs"] == list(journal_cta.CARD_LINES[1:]) and lay["sub_fs"] == T.END_CARD_SUB_FS


def test_a_very_long_line_wraps_and_a_huge_word_shrinks_to_the_floor():
    f = T.font(T.AUTHOR_FONT)
    long = "one more line that is far too long to sit on a single line of this card at any size at all"
    lay = T.card_layout(["TITLE", long])
    assert len(lay["subs"]) >= 3 and all(f.width(x, lay["sub_fs"]) <= MAX for x in lay["subs"])
    lay = T.card_layout(["TITLE", "Supercalifragilisticexpialidocious" * 2])
    assert lay["sub_fs"] >= T.END_CARD_SUB_FS * T.END_CARD_FLOOR - 2


def _spans(ev):
    out = []
    for e in ev:
        m = re.match(r"Dialogue: (\d+),(\d+):(\d+):([\d.]+),(\d+):(\d+):([\d.]+),(\w+).*?\\pos\(540,(\d+)\)", e)
        if m and m[8] in ("TypeHook", "TypeAuthor", "TypeQuote"):
            out.append((int(m[2]) * 3600 + int(m[3]) * 60 + float(m[4]), int(m[5]) * 3600 + int(m[6]) * 60 + float(m[7]), int(m[9]), e))
    return out


def test_no_two_lines_collide_and_the_follow_line_clears_the_card_and_the_handle():
    for lines in CARDS:
        lay = T.card_layout(list(lines))
        ev = T.end_card_events(list(lines), journal_cta.CARD_ACCENT, 10.0, 14.0, follow=True)
        shown = [s for s in _spans(ev) if "\\fn" in s[3] and s[0] == 10.0 and "Follow" not in s[3]]
        ys = sorted(s[2] for s in shown if "TypeShade" not in s[3])
        assert len(ys) == 1 + len(lay["subs"])
        assert all(b - a >= lay["sub_fs"] * 1.2 for a, b in zip(ys, ys[1:]))      # a line apart, none on another
        follow = [s for s in _spans(ev) if s[3].endswith("Follow for tomorrow's") and "TypeQuote" in s[3]]
        assert follow and follow[0][2] - ys[-1] >= T.FOLLOW_FS * 0.7 + 20          # clear of the last card line
        assert follow[0][2] <= T.FOLLOW_MAX_BASE < T.MARK_Y - T.MARK_FS * 0.7      # and of the @handle
        assert ys[0] - lay["fs"] > 100


def test_the_card_never_meets_the_outro_text():
    # the outro's chunk and its follow line sit at CENTER_Y 820 + ~33 and under; the card is gone before it starts
    words = "If you liked this content".split()
    times = [(30 + i * 0.3, 30.25 + i * 0.3) for i in range(len(words))]
    outro = T.outro_events(words, times, 33.0)
    assert outro and min(s[0] for s in _spans(outro)) >= 29.9
    card_end = T.outro_start(times) - 0.04
    card = T.end_card_events(list(journal_cta.EXPLAINED_CARD_LINES), "RESET", 25.0, card_end, follow=False)
    assert max(s[1] for s in _spans(card)) <= T.outro_start(times)
