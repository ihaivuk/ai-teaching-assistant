"""Tests for scripts/public_check.py: private values and general patterns are found, examples pass."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _data  # noqa: E402,F401  (examples/data before the scripts are imported)
import public_check as C  # noqa: E402

NAME = "\u041f\u0440\u0456\u0437\u0432\u0438\u0449\u0435 \u0406\u043c'\u044f"  # a made-up teacher
TEACHER = (f"teacher: {NAME}   # c\nonline_lesson_link: https://meet.google.com/qwe-rtyu-iop\n"  # public-check: fake
           "parallels:\n  - {class: 5-A, mriia_epy_id: 54321, mriia_class_id: 4321}\n")
SALT = "| a | b | c | d |\n| --- | --- | --- | --- |\n| k | n | a very particular trick text here | seen |\n"
SCHEDULE = "| n | t |\n| --- | --- |\n| 1 | 07:45\u201308:30 |\n"
TESTS = "| id | form | link |\n| --- | --- | --- |\n| 5/unit-1 | 1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789ab | https://docs.google.com/forms/d/e/1FAIpQLSabc/viewform |\n"  # public-check: fake


class PrivateValues(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        for rel, text in (("config/teacher.yaml", TEACHER), ("config/test-salt.md", SALT),
                          ("config/journal-source.md", "---\nsource_id: SHEET-123   # c\n---\n"),  # public-check: fake
                          ("schedule/2026-27-s1.md", SCHEDULE), ("tests/2026-27-s1.md", TESTS)):
            (d / rel).parent.mkdir(parents=True, exist_ok=True)
            (d / rel).write_text(text, encoding="utf-8")
        self.values = C.private_values(d)

    def tearDown(self):
        self.tmp.cleanup()

    def found(self, text):
        return {what for _, _, what, _ in C.scan(text, "f", self.values)}

    def test_values_from_data(self):
        labels = {label for label, _ in self.values}
        self.assertTrue({"teacher's name", "teacher's surname", "Meet link", "Mriia journal ID", "Mriia class ID",
                         "grades table ID", "test form ID", "test form link", "AI salt text", "real bell time"} <= labels)

    def test_private_values_found(self):
        self.assertEqual(self.found(f"author {NAME.split()[0]}"), {"teacher's surname"})
        self.assertEqual(self.found("const EPY = 54321;"), {"Mriia journal ID"})
        self.assertEqual(self.found("...&classId=4321"), {"Mriia class ID"})
        self.assertEqual(self.found("source_id: SHEET-123"), {"grades table ID"})  # public-check: fake
        self.assertIn("AI salt text", self.found("x a very particular trick text here x"))
        self.assertEqual(self.found('(9, "2026-11-05", 3, "07:45\\u201308:30")'), {"real bell time"})

    def test_numbers_match_whole_values_only(self):
        self.assertEqual(self.found("version 1543210 and 54321.5"), set())

    def test_no_data_no_values(self):
        self.assertEqual(C.private_values(Path(self.tmp.name) / "none"), [])


class GeneralPatterns(unittest.TestCase):
    def found(self, text, author=""):
        return [what for _, _, what, _ in C.scan(text, "f", [], author)]

    def test_email_and_allowed(self):
        self.assertEqual(self.found("write to someone@gmail.com"), ["e-mail address"])  # public-check: fake
        self.assertEqual(self.found("Co-Authored-By: Claude <noreply@anthropic.com>"), [])
        self.assertEqual(self.found("Author: T <t@mail.org>", author="t@mail.org"), [])  # public-check: fake

    def test_google_links_and_ids(self):
        self.assertEqual(self.found("https://meet.google.com/qwe-rtyu-iop"), ["Google Meet link"])  # public-check: fake
        self.assertEqual(self.found("https://meet.google.com/abc-defg-hij"), [])
        self.assertEqual(self.found("https://docs.google.com/forms/d/e/EXAMPLE/viewform"), [])
        self.assertIn("Google Sheets link", self.found("docs.google.com/spreadsheets/d/1AbCdEfGh/edit"))  # public-check: fake
        self.assertEqual(self.found("id 1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789ab"), ["Google file ID"])  # public-check: fake
        self.assertEqual(self.found("sha 1f3e5a7c9b1d3f5a7c9b1d3f5a7c9b1d3f5a7c9b"), [])

    def test_stream_names_commit_and_file(self):
        log = "commit 0123456789abcdef\nAuthor: x\n\ndiff --git a/s.md b/s.md\n+++ b/s.md\n+mail a@gmail.com\n"  # public-check: fake
        (where, _, what, _), = C.stream_scan(log, [])
        self.assertEqual((where, what), ("0123456789 s.md", "e-mail address"))

    def test_fake_mark_and_decorators(self):
        self.assertEqual(self.found("x@gmail.com  # public-check: fake"), [])
        self.assertEqual(self.found("+@contextlib.contextmanager"), [])

    def test_examples_are_clean(self):
        files = [p for p in (C.REPO / "examples").rglob("*") if p.is_file()]
        self.assertTrue(files)
        found = [f for p in files for f in C.scan(p.read_text(encoding="utf-8"), str(p), [])]
        self.assertEqual(found, [])


if __name__ == "__main__":
    unittest.main()
