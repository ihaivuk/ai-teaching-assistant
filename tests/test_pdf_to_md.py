"""Tests for scripts/pdf_to_md.py: offset between PDF pages and printed page numbers."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import pdf_to_md as P  # noqa: E402


def book(n_pages, offset, every=1):
    """Pages with body text and the printed number (index - offset + 1) on its own line."""
    pages = []
    for i in range(n_pages):
        printed = i - offset + 1
        lines = ["Some text", "1.2 not a page number line"]
        if printed > 0 and i % every == 0:
            lines.insert(1, str(printed))
        pages.append("\n".join(lines))
    return pages


class PrintedOffset(unittest.TestCase):
    def test_offset_found(self):
        self.assertEqual(P.printed_offset(book(30, 2), 0, 30, set()), 2)

    def test_no_offset(self):
        self.assertEqual(P.printed_offset(book(30, 0), 0, 30, set()), 0)

    def test_numbers_on_every_other_page(self):
        self.assertEqual(P.printed_offset(book(30, 3, every=2), 0, 30, set()), 3)

    def test_stray_numbers_do_not_win(self):
        pages = book(30, 2)
        pages[10] += "\n4\n7"   # list numbers in the text
        pages[11] += "\n5"
        self.assertEqual(P.printed_offset(pages, 0, 30, set()), 2)

    def test_skipped_pages_and_too_few_votes(self):
        pages = book(30, 2)
        self.assertEqual(P.printed_offset(pages, 0, 30, set(range(28))), 0)
        self.assertEqual(P.printed_offset(["text"] * 5, 0, 5, set()), 0)


class FixLegacy(unittest.TestCase):
    """cp1251 bytes shown as Latin-1: whole legacy pages, or a few legacy words in normal text."""

    def test_legacy_page(self):
        word = "\u0420\u0435\u043a\u043e\u043c\u0435\u043d\u0434\u043e\u0432\u0430\u043d\u043e"   # a Ukrainian word
        self.assertEqual(P.fix_legacy(word.encode("cp1251").decode("latin-1")), word)

    def test_legacy_word_in_normal_text(self):
        good = "\u0447\u0435\u0440\u0432\u043e\u043d\u0438\u0439"   # 'red' in Ukrainian
        mixed = good[:1].encode("cp1251").decode("latin-1") + good[1:3] + good[3:].encode("cp1251").decode("latin-1")
        text = ("\u0442\u0435\u043a\u0441\u0442 " * 30) + mixed
        self.assertTrue(P.fix_legacy(text).endswith(good))

    def test_signs_and_latin_words_stay(self):
        normal = "\u0442\u0435\u043a\u0441\u0442 " * 30
        for keep in ("1280 \u00d7 720", "1280\u00d7720", "Pok\u00e9mon", "fr. \u00e9tiquette"):
            self.assertEqual(P.fix_legacy(normal + keep), normal + keep)

    def test_word_after_latin_prefix(self):
        word = "\u043a\u043e\u0434\u043e\u043c"
        text = ("\u0442\u0435\u043a\u0441\u0442 " * 30) + "QR-" + word.encode("cp1251").decode("latin-1") + "."
        self.assertTrue(P.fix_legacy(text).endswith("QR-" + word + "."))


if __name__ == "__main__":
    unittest.main()
