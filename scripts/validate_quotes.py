"""Every published quote must appear WORD FOR WORD in the public-domain source.

    python scripts/validate_quotes.py            # audit story bank + edit bank

Standing rule: quotes are genuine public-domain text, never fabricated or
misattributed. Until 2026-10-01 that rule was enforced by memory. This checks
each quote against the downloaded translations (scripts/fetch_sources.py),
ignoring only case, punctuation and whitespace.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data" / "sources"
# Seneca has two sources: the Letters (Gummere) and the Dialogues (Aubrey Stewart,
# 1889: Of Anger, Of the Shortness of Life; Project Gutenberg #64576, header,
# footer, license and index stripped). A tuple is searched as one corpus.
FILES = {"Marcus Aurelius": "marcus_long.txt",
         "Seneca": ("seneca_gummere.txt", "seneca_stewart_dialogues.txt"),
         "Epictetus": "epictetus_long.txt"}
# The third daily Short's sources (decisions 2026-12-16): Diogenes Laertius, Lives of
# the Philosophers, trans. C. D. Yonge (Gutenberg #57342, Books VI and VII: the
# Cynics and the Stoics), and the Life of Alexander from Plutarch's Lives, vol. 3,
# trans. Aubrey Stewart (#14140). Header, footer, licence, translators' notes and
# index stripped. Kept apart from FILES: the old story bank quotes "Diogenes
# Laertius" from other translations, and that audit must not change.
WORK_FILES = {"Diogenes Laertius": "diogenes_laertius_yonge.txt",
              "Plutarch": "plutarch_alexander_stewart.txt"}
# A quote said by one person and found in another's book (Diogenes of Sinope in
# Plutarch) is checked against the WORK its citation names, not its speaker.
WORKS = {"Life of Alexander": "Plutarch", "Lives of the Philosophers": "Diogenes Laertius"}


def norm(s: str) -> str:
    s = s.lower().replace("’", "'").replace("‘", "'")
    s = re.sub(r"[^a-z0-9' ]+", " ", s)
    # Wikisource carries footnote markers inline ("Rusticus 6 I received");
    # standalone numbers are never part of a quote we publish.
    s = re.sub(r"(?<![a-z0-9])\d+(?![a-z0-9])", " ", s)
    return re.sub(r"\s+", " ", s).strip()


_cache = {}


def corpus(author: str, work: bool = False) -> str | None:
    for key, f in (WORK_FILES if work else FILES).items():
        if key.lower() in author.lower():
            names = (f,) if isinstance(f, str) else f
            if names not in _cache:
                ps = [SRC / n for n in names]
                _cache[names] = (" ".join(norm(p.read_text(encoding="utf-8")) for p in ps)
                                 if all(p.exists() for p in ps) else None)
            return _cache[names]
    return None


QUOTED_BY = re.compile(r"^quoted by ([A-Z][A-Za-z .]+?), (?=\S)")


def quoted_by(citation: str) -> str | None:
    """Whose book carries a speaker's line: "quoted by Plutarch, Life of Alexander
    14, trans. Aubrey Stewart" -> "Plutarch" (the bot's convention for a speaker
    quoted inside another author's work, e.g. "Agrippinus, quoted by Epictetus"),
    else None."""
    m = QUOTED_BY.match((citation or "").strip())
    return m.group(1) if m else None


def bare_citation(citation: str) -> str:
    """The citation without its "quoted by <author>, " lead."""
    c = (citation or "").strip()
    return QUOTED_BY.sub("", c, count=1)


def work_author(citation: str) -> str | None:
    """The source author whose book a citation names ("Life of Alexander 14,
    trans. Aubrey Stewart" or "quoted by Plutarch, Life of Alexander 14, ..."
    -> "Plutarch"), else None."""
    c = bare_citation(citation)
    return next((a for w, a in WORKS.items() if c.startswith(w + " ")), None)


def check_cited(quote: str, author: str, citation: str) -> str:
    """check(), but a citation to one of WORKS picks the text, whoever speaks."""
    wa = work_author(citation)
    return check(quote, wa, work=True) if wa else check(quote, author)


def check(quote: str, author: str, work: bool = False) -> str:
    """'ok' | 'MISSING' | 'unverifiable (<why>)'. `work`: `author` names one of
    WORK_FILES' books (Plutarch, Diogenes Laertius) instead of an edit author."""
    c = corpus(author, work)
    if c is None:
        return "unverifiable (no source text for this author)"
    if norm(quote) in c:
        return "ok"
    # Scan artefacts: drop caps ("B egin the morning") and "every thing" vs
    # "everything" split words differently. Comparing with spaces removed
    # tolerates spacing ONLY — every letter must still match in order.
    if norm(quote).replace(" ", "") in _nospace(c):
        return "ok"
    return "MISSING"


_ns = {}


def _nospace(c: str) -> str:
    k = id(c)
    if k not in _ns:
        _ns[k] = c.replace(" ", "")
    return _ns[k]


# ---------------------------------------------------------------------------
# CITATIONS. A verbatim quote can still carry the wrong reference: the bank
# had "lay aside the burdens of the mind" as Letter 104; the source has it
# only in Letter 28. These locate a quote in the raw text and read the book /
# section (Marcus) or letter (Seneca) it actually sits in.
# ---------------------------------------------------------------------------
_ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8,
          "IX": 9, "X": 10, "XI": 11, "XII": 12}
_raw = {}


def _flat(f: str) -> str:
    if f not in _raw:
        _raw[f] = re.sub(r"\s+", " ", (SRC / f).read_text(encoding="utf-8")).replace("\u200b", "")
    return _raw[f]


def _locate(text: str, quote: str) -> int:
    """Where the quote's opening words sit in the raw text, tolerating
    punctuation, footnote markers ("[ 3 ]") and drop caps ("I N the morning")."""
    # 12 words, not 6: "On every occasion a man should..." opens passages in
    # both 3.11 and 4.24, and six words located the wrong one.
    words = re.findall(r"[A-Za-z']+", quote)[:12]
    if not words:
        return -1
    # Footnote markers "[ 3 ]" / "[3]" and Gutenberg page numbers "{49}".
    sep = r"[^A-Za-z']+(?:(?:\[\s*\d+\s*\]|\{\d+\})[^A-Za-z']*)*"
    pat = sep.join([r"\s?".join(map(re.escape, words[0]))] + [re.escape(w) for w in words[1:]])
    m = re.search(pat, text, re.I)
    return m.start() if m else -1


def source_location(quote: str, author: str) -> str | None:
    """'book.section' of the Meditations, or the Seneca letter number."""
    if "Plutarch" in author:
        return _plutarch_location(quote)
    if "Diogenes Laertius" in author:
        return _dl_location(quote)
    if "Marcus" in author:
        t = _flat("marcus_long.txt")
        i = _locate(t, quote)
        books = [(m.start(), _ROMAN[m.group(1)]) for m in
                 re.finditer(r"Marcus Aurelius Antoninus — Book ([IVX]+)", t) if m.start() < i]
        if i < 0 or not books:
            return None
        start, b = books[-1]
        # +4: a quote that OPENS its section is preceded directly by "N. ".
        secs = re.findall(r"(?<![\d.])(\d{1,2})\. (?=[A-Z\[])", t[start:i + 4])
        return f"{b}.{secs[-1] if secs else 1}"
    if "Seneca" in author:
        t = _flat("seneca_gummere.txt")
        i = _locate(t, quote)
        if i < 0:
            return _dialogue_location(quote)
        letters = [m.group(1) for m in
                   re.finditer(r"Moral letters to Lucilius — Letter (\d+)\.", t[:max(i, 0)])]
        return letters[-1] if letters else None
    if "Epictetus" in author:
        t = _flat("epictetus_long.txt")
        i = _locate(t, quote)
        if i < 0:
            return None
        ench = t.find("THE ENCHEIRIDION, OR MANUAL")
        frag = t.find("FRAGMENTS", ench) if ench >= 0 else -1
        if ench >= 0 and i > ench and (frag < 0 or i < frag):
            # A heading may carry a footnote marker ("XXIX. [ 20 ] In every
            # act..."): without the "[" a quote in 29 read as 28, in 42 as 41.
            secs = re.findall(r"(?<![A-Za-z])([IVXLC]{1,7})\. (?=[A-Z\[])", t[ench:i + 4])
            return f"Enchiridion {_roman(secs[-1])}" if secs else None
        # Every chapter's page carries its own running title ("... Fragments
        # — Book 1, Chapter 5"). The "CHAPTER V." headings are not reliable:
        # Book I's chapter 5 has none in the source, so its quotes read as I.4.
        pages = [(int(m.group(1)), int(m.group(2))) for m in
                 re.finditer(r"Fragments — Book (\d), Chapter (\d+)", t[:i + 4])]
        if pages:
            book, chap = pages[-1]
            return f"Discourses {('I', 'II', 'III', 'IV')[book - 1]}.{chap}"
        books = re.findall(r"BOOK ([IVX]+)", t[:i])
        chaps = [(m.start(), m.group(1)) for m in re.finditer(r"CHAPTER ([IVXLC]+)", t[:i + 12])]
        if not books or not chaps:
            return None
        return f"Discourses {books[-1]}.{_roman(chaps[-1][1])}"
    return None


# Stewart's Dialogues: the Nth "BOOK OF THE DIALOGUES" heading names the work.
# Chapters are Roman numerals; chapter 1 of Of Anger I and II carries none, so
# only a marker that is exactly the next number counts ("I. " as a pronoun or
# a footnote's "ix." can never move the count).
_DIALOGUES = {"THIRD": ("Of Anger", 1), "FOURTH": ("Of Anger", 2), "FIFTH": ("Of Anger", 3),
              "TENTH": ("Of the Shortness of Life", None), "FIRST": ("Of Providence", None)}


def _dialogue_location(quote: str) -> str | None:
    """'Of Anger 3.36', 'Of the Shortness of Life 3' or 'Of Providence 5'; None if not found or not one of those."""
    t = _flat("seneca_stewart_dialogues.txt")
    i = _locate(t, quote)
    if i < 0:
        return None
    heads = [(m.start(), m.group(1)) for m in
             re.finditer(r"THE (\w+) BOOK OF THE DIALOGUES OF L\. ANNAEUS SENECA", t[:i + 1])]
    if not heads or heads[-1][1] not in _DIALOGUES:
        return None
    start, ordinal = heads[-1]
    work, book = _DIALOGUES[ordinal]
    cur = 1
    for m in re.finditer(r"(?<![A-Za-z])([IVXL]{1,6})\. (?=[A-Z“\[])", t[start:i + 4]):
        if _roman(m.group(1)) == cur + 1:
            cur += 1
    return f"{work} {book}.{cur}" if book else f"{work} {cur}"


def _count_chapters(t: str, start: int, i: int) -> int:
    """The chapter a position sits in, counting Roman numeral headings
    ("XIV. The Greeks...") from `start`, chapter 1: only the next numeral, or
    the one after it (Stewart's Alexander prints no "V."), moves the count, so
    "I. " the pronoun can never move it."""
    cur = 1
    for m in re.finditer(r"(?<![A-Za-z])([IVXLC]{1,7})\. (?=[A-Z\u201c\[])", t[start:i + 4]):
        if _roman(m.group(1)) in (cur + 1, cur + 2):
            cur = _roman(m.group(1))
    return cur


def _plutarch_location(quote: str) -> str | None:
    """Chapter number of the Life of Alexander (Stewart), as the source marks it."""
    t = _flat("plutarch_alexander_stewart.txt")
    i = _locate(t, quote)
    if i < 0:
        return None
    return str(_count_chapters(t, t.find("LIFE OF ALEXANDER."), i))


def _dl_location(quote: str) -> str | None:
    """'6.2 (Diogenes)': Yonge's book (VI or VII), chapter inside the Life
    (Roman numerals restart under each "LIFE OF NAME." heading) and the Life."""
    t = _flat("diogenes_laertius_yonge.txt")
    i = _locate(t, quote)
    if i < 0:
        return None
    books = [(m.start(), _roman(m.group(1))) for m in re.finditer(r"BOOK ([IVX]+)\.", t) if m.start() < i]
    lives = [(m.start(), m.end(), m.group(1)) for m in re.finditer(r"LIFE OF ([A-Z]+)\.?", t) if m.start() < i]
    if not books or not lives:
        return None
    start, end, name = lives[-1]
    return f"{books[-1][1]}.{_count_chapters(t, end, i)} ({name.title()})"


def _roman(r: str) -> int:
    vals = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}
    n = 0
    for a, b in zip(r, r[1:] + " "):
        n += -vals[a] if b != " " and vals[b] > vals[a] else vals[a]
    return n


def check_citation(quote: str, author: str, citation: str) -> str:
    """'ok' | 'WRONG (source: X)' | 'unchecked' (an author or work not covered)."""
    wa = work_author(citation)
    if wa:
        bare = bare_citation(citation)
        m = (re.search(r"^Life of Alexander (\d+)(?=,)", bare) if wa == "Plutarch"
             else re.search(r"^Lives of the Philosophers (\d\.\d+ \([A-Za-z]+\))(?=,)", bare))
        got = source_location(quote, wa)
        if not m or got is None:
            return "unchecked"
        return "ok" if got == m.group(1) else f"WRONG (source: {got})"
    m = (re.search(r"Meditations (\d+\.\d+)", citation) if "Marcus" in author else
         re.search(r"(Of Anger \d\.\d+|Of the Shortness of Life \d+|Of Providence \d)(?=,)", citation)
         or re.search(r"Letters? (\d+)", citation) if "Seneca" in author else
         re.search(r"((?:Enchiridion|Discourses) [IVX]*\.?\d+)", citation) if "Epictetus" in author
         else None)
    if not m:
        return "unchecked"
    got = source_location(quote, author)
    if got is None:
        return "unchecked"
    return "ok" if got == m.group(1) else f"WRONG (source: {got})"


def main() -> int:
    bad = 0
    sets = [("stories", json.loads((ROOT / "data" / "stories.json").read_text()))]
    eb = ROOT / "data" / "edit_quotes.json"
    if eb.exists():
        sets.append(("edits", json.loads(eb.read_text())))
    for name, items in sets:
        for s in items:
            r = check(s["quote"], s["author"])
            if r == "MISSING":
                bad += 1
            if r != "ok" or "--all" in sys.argv:
                print(f"[{name}] {s['id']:26s} {r:10s} {s['author'][:22]:22s} {s['quote'][:70]}")
    print(f"{bad} quote(s) not found word for word in their source")
    wrong = 0
    if eb.exists():
        for q in json.loads(eb.read_text()):
            r = check_citation(q["quote"], q["author"], q.get("citation", ""))
            if r.startswith("WRONG"):
                wrong += 1
                print(f"[citation] {q['id']:26s} cited {q['citation']!r}: {r}")
    print(f"{wrong} edit citation(s) disagree with the source")
    return 1 if bad or wrong else 0


if __name__ == "__main__":
    sys.exit(main())
