"""No quote airs unless it is found word for word in its public-domain source.

2026-10-01 audit against Long's Marcus Aurelius and Epictetus and Gummere's
Seneca (data/sources/, fetched by scripts/fetch_sources.py) found aired quotes
that were trimmed without marking, reworded, or — once — half invented
("Be content then in the rest of thy life" is not in Meditations 8.1). They all
came from memory. This test replaces memory.
"""
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))
import validate_quotes as v  # noqa: E402
import stories  # noqa: E402


def test_every_unaired_story_quote_is_verbatim_or_flagged():
    rows = list(csv.DictReader(open(ROOT / "data" / "posts.csv")))
    aired = stories._used_ids(rows)
    bad = []
    for s in stories.load():
        if s["id"] in aired or s.get("hold"):
            continue
        r = v.check(s["quote"], s["author"])
        if r == "MISSING" or (r.startswith("unverifiable") and not s.get("quote_unverified")):
            bad.append((s["id"], r, s["quote"]))
    assert bad == [], bad


def test_every_edit_quote_is_verbatim():
    p = ROOT / "data" / "edit_quotes.json"
    if not p.exists():
        return
    bad = [(q["id"], q["quote"]) for q in json.loads(p.read_text())
           if v.check(q["quote"], q["author"]) != "ok"]
    assert bad == [], bad


def test_the_checker_catches_a_real_misquote():
    assert v.check("Be content then in the rest of thy life, and let nothing else "
                   "distract thee.", "Marcus Aurelius") == "MISSING"
    assert v.check("Begin the morning by saying to thyself, I shall meet with the "
                   "busybody, the ungrateful, arrogant, deceitful, envious, unsocial.",
                   "Marcus Aurelius") == "ok", "drop-cap spacing must not cause a false alarm"


def test_sources_are_present():
    for f in ("marcus_long.txt", "seneca_gummere.txt", "epictetus_long.txt",
              "seneca_stewart_dialogues.txt"):
        assert (ROOT / "data" / "sources" / f).stat().st_size > 200_000, f


def test_every_edit_citation_matches_where_the_source_has_it():
    """A verbatim quote can still carry the wrong reference: "lay aside the
    burdens of the mind" was cited as Letter 104; the source has it only in
    Letter 28. Every edit's book/section, letter or chapter is read from the
    source text itself."""
    bank = json.loads((ROOT / "data" / "edit_quotes.json").read_text())
    results = {q["id"]: v.check_citation(q["quote"], q["author"], q["citation"]) for q in bank}
    assert all(r == "ok" for r in results.values()), {k: r for k, r in results.items() if r != "ok"}


def test_citation_checker_catches_the_mistakes_it_was_built_for():
    burdens = ("You must lay aside the burdens of the mind; until you do this, "
               "no place will satisfy you.")
    assert v.check_citation(burdens, "Seneca", "Moral Letters 104") == "WRONG (source: 28)"
    assert v.check_citation(burdens, "Seneca", "Moral Letters 28") == "ok"
    # Six opening words matched a different passage (3.11) than the quote's own.
    q = "On every occasion a man should ask himself, Is this one of the unnecessary things?"
    assert v.source_location(q, "Marcus Aurelius") == "4.24"
    # A quote that opens its section, and a drop-capped section opening.
    assert v.source_location("Let not future things disturb thee", "Marcus Aurelius") == "7.8"
    assert v.source_location("In the morning when thou risest unwillingly", "Marcus Aurelius") == "5.1"
    assert v.source_location("How long will you then still defer thinking yourself worthy "
                             "of the best things", "Epictetus") == "Enchiridion 50"


def test_citations_survive_footnote_markers_and_a_missing_chapter_heading():
    """2026-10-25 (found by the shelf restock): "XXIX. [ 20 ] In every act..."
    has a footnote marker after its heading, so Enchiridion 29 read as 28 and
    42 as 41; and the source has no "CHAPTER V." heading in Book I, so I.5
    read as I.4. Wikisource's running title on every chapter page now decides
    the chapter."""
    assert v.source_location("In every act observe the things which come first, and those "
                             "which follow it", "Epictetus") == "Enchiridion 29"
    assert v.source_location("When any person treats you ill or speaks ill of you, remember "
                             "that he does this", "Epictetus") == "Enchiridion 42"
    assert v.source_location("But this does not arise either from the", "Epictetus") == "Discourses I.5"
    # neighbours unchanged
    assert v.source_location("Every habit and faculty is maintained and increased by the "
                             "corresponding actions", "Epictetus") == "Discourses II.18"


# Seneca's Dialogues, Aubrey Stewart 1889 (Project Gutenberg #64576, stripped).
SHORT = ("We do not receive a short life, but we make it a short one, and we are "
         "not poor in days, but wasteful of them.")
ANGER = ("Anger will cease, and become more gentle, if it knows that every day it "
         "will have to appear before the judgment seat.")


def test_dialogues_source_is_stripped_of_the_gutenberg_wrapper():
    t = (ROOT / "data" / "sources" / "seneca_stewart_dialogues.txt").read_text(encoding="utf-8")
    assert "Project Gutenberg" not in t and "START OF" not in t and "END OF" not in t
    assert t.lstrip().startswith("THE FIRST BOOK OF THE DIALOGUES")


def test_the_validator_accepts_a_dialogues_line_with_its_citation():
    assert v.check(SHORT, "Seneca") == "ok"
    assert v.check(ANGER, "Seneca") == "ok"
    assert v.source_location(SHORT, "Seneca") == "Of the Shortness of Life 1"
    assert v.source_location(ANGER, "Seneca") == "Of Anger 3.36"
    # a line that straddles a page number "{289}" is still found and located
    assert v.source_location("life is long enough to carry out the most important "
                             "projects: we have an ample portion", "Seneca") == "Of the Shortness of Life 1"
    assert v.check_citation(SHORT, "Seneca", "Of the Shortness of Life 1, trans. Aubrey Stewart") == "ok"
    assert v.check_citation(ANGER, "Seneca", "Of Anger 3.36, trans. Aubrey Stewart") == "ok"
    # Book I and II chapter 1 carry no numeral in the source, later ones count on from it
    assert v.source_location("The greatest remedy for anger is delay.", "Seneca") == "Of Anger 2.29"
    assert v.source_location("Life is long enough, if you know how to use it.", "Seneca") == "Of the Shortness of Life 2"


def test_the_validator_rejects_an_altered_word_or_a_wrong_chapter():
    assert v.check(SHORT.replace("wasteful", "careless"), "Seneca") == "MISSING"
    assert v.check(ANGER.replace("gentle", "gentler"), "Seneca") == "MISSING"
    assert v.check_citation(SHORT, "Seneca", "Of the Shortness of Life 2, trans. Aubrey Stewart") == "WRONG (source: Of the Shortness of Life 1)"
    assert v.check_citation(ANGER, "Seneca", "Of Anger 3.35, trans. Aubrey Stewart") == "WRONG (source: Of Anger 3.36)"
    assert v.check_citation(ANGER, "Seneca", "Of Anger 2.36, trans. Aubrey Stewart") == "WRONG (source: Of Anger 3.36)"
    # a Letters quote cited as a dialogue is wrong too; the Letters still check as before
    burdens = "lay aside the burdens of the mind"
    assert v.check_citation(burdens, "Seneca", "Of Anger 3.1, trans. Aubrey Stewart") == "WRONG (source: 28)"


def test_shelf_accepts_the_dialogue_citation_formats_only_as_written():
    import shelf
    ok = ["Of Anger 3.36, trans. Aubrey Stewart", "Of the Shortness of Life 3, trans. Aubrey Stewart",
          "Moral Letters 12, trans. Richard M. Gummere"]
    bad = ["Of Anger 36, trans. Aubrey Stewart", "Of Anger 3.36", "Of Anger 4.1, trans. Aubrey Stewart",
           "Seneca, Of Anger 3.36, trans. Aubrey Stewart", "Of Anger 3.36, trans. Richard M. Gummere"]
    assert all(shelf.CITATION["Seneca"].match(c) for c in ok)
    assert not any(shelf.CITATION["Seneca"].match(c) for c in bad)


def test_the_chapter_counter_reads_every_numeral():
    """"XXXVIII." has seven letters and the counter's pattern stopped at six, so every line after
    chapter 37 of Of Anger III was called 37 (found 2026-12-28, before one aired)."""
    import validate_quotes as v
    assert v.source_location("Life is a matter which does not admit of waste, and we have no spare time to throw away.", "Seneca") == "Of Anger 3.42"
    assert v.source_location("Fire tries gold, misfortune tries brave men.", "Seneca") == "Of Providence 5"
