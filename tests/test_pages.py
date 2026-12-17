"""Tests for pages/ (published to GitHub Pages by .github/workflows/pages.yml): static pages with no data."""
import re
import unittest
from pathlib import Path

PAGES = Path(__file__).resolve().parent.parent / "pages"
VIBER = PAGES / "viber" / "index.html"


class Pages(unittest.TestCase):
    def test_pages_are_ascii_and_load_nothing_from_elsewhere(self):
        files = [p for p in PAGES.rglob("*") if p.is_file()]
        self.assertIn(VIBER, files)
        for p in files:
            text = p.read_text(encoding="utf-8")
            self.assertTrue(text.isascii(), f"{p}: no Cyrillic in code, texts as \\uXXXX")
            # no scripts, styles, images or fonts from other sites: the number must not leak
            self.assertIsNone(re.search(r"""(?:src|href)\s*=\s*["']?(?:https?:)?//""", text), p)
            self.assertNotIn("@import", text)

    def test_viber_page(self):
        text = VIBER.read_text(encoding="utf-8")
        # the number comes from the fragment (never sent to the server) and goes to viber://chat
        self.assertIn("location.hash", text)
        self.assertNotIn("location.search", text)
        self.assertIn('"viber://chat?number=%2B" + digits', text)
        self.assertIn(r"/^\d{10,15}$/", text)
        self.assertIn('name="referrer" content="no-referrer"', text)
        self.assertIn('name="robots" content="noindex, nofollow"', text)


if __name__ == "__main__":
    unittest.main()
