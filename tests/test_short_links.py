"""Tests for scripts/short_links.py: aliases, the registry, taken aliases, the redirect check; never on the network.
And validate.py check_short_links."""
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _data  # noqa: E402,F401  (examples/data before the scripts are imported)
import short_links as SL  # noqa: E402
import validate as V  # noqa: E402

FORM = "https://docs.google.com/forms/d/e/P1/viewform"


class ShortLinks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.registry = Path(self.tmp.name) / "short-links.md"
        shutil.copyfile(SL.REGISTRY, self.registry)   # the empty registry of examples/data
        self.patch = mock.patch.object(SL, "REGISTRY", self.registry)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def test_tests_never_reach_the_network(self):
        self.assertTrue(os.environ.get("ATA_OFFLINE"))
        with self.assertRaises(SL.ShortError):
            SL.request(FORM, "inf9123")
        with self.assertRaises(SL.ShortError):
            SL.target("https://tinyurl.com/inf9123")

    def test_alias_from_config(self):
        template, digits = SL.config()
        self.assertEqual((template, digits), ("inf{grade}{code}", 3))
        self.assertRegex(SL.new_alias(9, template, digits), r"^inf9\d{3}$")
        self.assertRegex(SL.new_alias(11, template, digits), r"^inf11\d{3}$")
        self.assertRegex(SL.new_alias(None, template, digits), r"^inf\d{3}$")   # not for a grade
        with self.assertRaises(SL.ShortError):
            SL.new_alias(9, "Inf{grade}{code}", 3)   # upper case: students type it
        self.assertEqual(SL.display("https://tinyurl.com/inf9123"), "tinyurl.com/inf9123")

    def test_made_once_per_url_in_the_registry(self):
        with mock.patch.object(SL, "request", side_effect=lambda url, alias: f"https://tinyurl.com/{alias}") as req, \
                mock.patch.object(SL, "target", return_value=FORM):
            self.assertEqual(SL.ensure(FORM, grade=9, dry=True), ("would_make", None))
            self.assertEqual(SL.rows(), [])
            state, short = SL.ensure(FORM, grade=9, title="Form | one")
            self.assertEqual(state, "made")
            self.assertRegex(short, r"^https://tinyurl\.com/inf9\d{3}$")
            self.assertEqual(SL.find(FORM), short)
            row = SL.rows()[0]
            self.assertEqual((row["short"], row["url"], row["title"], row["grade"]), (short, FORM, "Form / one", "9"))
            self.assertEqual(SL.ensure(FORM, grade=9), ("kept", short))
            self.assertEqual(req.call_count, 1)
        self.assertIsNone(SL.find("https://docs.google.com/forms/d/e/P2/viewform"))

    def test_taken_alias_tries_another(self):
        answers = iter([None, None, "https://tinyurl.com/x"])
        with mock.patch.object(SL, "request", side_effect=lambda url, alias: next(answers)) as req, \
                mock.patch.object(SL, "target", return_value=FORM):
            self.assertEqual(SL.ensure(FORM), ("made", "https://tinyurl.com/x"))
        self.assertEqual(req.call_count, 3)
        with mock.patch.object(SL, "request", return_value=None), self.assertRaises(SL.ShortError):
            SL.ensure("https://docs.google.com/document/d/D/edit")   # every alias taken

    def test_wrong_redirect_not_saved(self):
        with mock.patch.object(SL, "request", return_value="https://tinyurl.com/inf9123"), \
                mock.patch.object(SL, "target", return_value="https://tinyurl.com/preview"), self.assertRaises(SL.ShortError):
            SL.ensure(FORM)
        self.assertEqual(SL.rows(), [])

    def test_only_links_to_google_drive(self):
        with mock.patch.object(SL, "request") as req:
            for url in ("http://docs.google.com/forms/d/e/P1/viewform", "https://example.com/x", ""):
                with self.assertRaises(SL.ShortError):
                    SL.ensure(url)
            req.assert_not_called()

    def test_validate(self):
        tmp = Path(self.tmp.name) / "data"
        shutil.copytree(V.DATA / "config", tmp / "config")
        shutil.copyfile(self.registry, tmp / "short-links.md")

        def check(config=("", ""), row=None):
            p = tmp / "config/short-links.md"
            p.write_text(p.read_text(encoding="utf-8").replace(*config, 1), encoding="utf-8") if config[0] else None
            if row:
                with open(tmp / "short-links.md", "a", encoding="utf-8") as f:
                    f.write(row + "\n")
            V.errors.clear()
            with mock.patch.object(V, "DATA", tmp):
                V.check_short_links()
            return " ".join(V.errors)

        self.assertEqual(check(), "")
        self.assertEqual(check(row=f"| https://tinyurl.com/inf9123 | {FORM} | T | 9 | 2026-12-15 |"), "")
        self.assertIn("listed twice", check(row=f"| https://tinyurl.com/inf9124 | {FORM} | T | 9 | 2026-12-15 |"))
        self.assertIn("Not a link to Google Drive", check(row="| https://tinyurl.com/inf9125 | https://example.com | T | 9 | 2026-12-15 |"))
        self.assertIn("lower case", check(('alias: "inf{grade}{code}"', 'alias: "Inf{grade}{code}"')))
        self.assertIn("needs {code}", check(('alias: "Inf{grade}{code}"', 'alias: "inf{grade}"')))
        V.errors.clear()


if __name__ == "__main__":
    unittest.main()
