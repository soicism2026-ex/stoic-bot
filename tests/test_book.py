"""The Stoic Reset novel (product/stoic-reset/book/days.json): every written day
is complete and every passage is word for word from the public-domain sources."""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("check_book", ROOT / "product" / "stoic-reset" / "check_book.py")
check_book = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_book)


def _book():
    return json.loads(check_book.DAYS.read_text(encoding="utf-8"))


def test_the_written_days_pass_the_checker():
    book = _book()
    written = sum(1 for d in book["days"] if "story" in d)
    assert written >= 1
    assert check_book.check(book, partial=written < 30) == []


def test_the_checker_catches_an_altered_ancient_word():
    d = json.loads(json.dumps(_book()["days"][0]))
    assert check_book.day_problems(d) == []
    d["letter"]["text"] = d["letter"]["text"].replace("filched", "stolen")
    assert any("word for word" in p for p in check_book.day_problems(d))


def test_the_checker_catches_a_short_story_and_a_bad_cite():
    d = json.loads(json.dumps(_book()["days"][0]))
    d["n"] = 2
    p = check_book.day_problems(d)
    assert any("story is" in x for x in p)
    d["letter"]["cite"] = "Seneca, Moral Letters to Lucilius, Letter 1"
    assert any("translator" in x for x in check_book.day_problems(d))
