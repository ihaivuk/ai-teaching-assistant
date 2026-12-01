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


if __name__ == "__main__":
    unittest.main()
