"""Tests for scripts/student_card.py on a temporary root folder with fictional names."""
import datetime as dt
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _data  # noqa: E402,F401  (examples/data before the scripts are imported)
import annual_grades as A  # noqa: E402
import student_card as SC  # noqa: E402
from lib import pdf as PDF  # noqa: E402

GRADES = """---
school_year: 2025-26
columns: [\u0423\u0447\u0435\u043d\u044c, \u041a\u043b\u0430\u0441]
group_prefix: "\u0433\u0440. "
teachers_columns: [\u0412\u0447\u0438\u0442\u0435\u043b\u044c, \u041f\u043e\u0432\u043d\u0435 \u0456\u043c'\u044f, \u041f\u0440\u0435\u0434\u043c\u0435\u0442\u0438]
absences_columns: [\u0423\u0447\u0435\u043d\u044c, \u041a\u043b\u0430\u0441, \u041f\u0440\u043e\u043f\u0443\u0449\u0435\u043d\u043e \u0443\u0440\u043e\u043a\u0456\u0432, \u0411\u0435\u0437 \u043f\u0440\u0438\u0447\u0438\u043d\u0438 (\u043d), \u0425\u0432\u043e\u0440\u0456\u0432 (\u0445\u0432), \u0417 \u043f\u043e\u0432\u0430\u0436\u043d\u043e\u0457 \u043f\u0440\u0438\u0447\u0438\u043d\u0438 (\u043f/\u043f), \u0417\u0430\u0443\u0432\u0430\u0436\u0435\u043d\u043d\u044f, \u0417\u0430 \u043f\u0440\u0435\u0434\u043c\u0435\u0442\u0430\u043c\u0438]
absences_period: 2 \u0441\u0435\u043c\u0435\u0441\u0442\u0440
not_assessed: \u043d/\u0430
levels: {\u041f: \u043f\u043e\u0447\u0430\u0442\u043a\u043e\u0432\u0438\u0439, \u0421: \u0441\u0435\u0440\u0435\u0434\u043d\u0456\u0439, \u0414: \u0434\u043e\u0441\u0442\u0430\u0442\u043d\u0456\u0439, \u0412: \u0432\u0438\u0441\u043e\u043a\u0438\u0439}
---

| \u0423\u0447\u0435\u043d\u044c | \u041a\u043b\u0430\u0441 | \u0410\u043b\u0433\u0435\u0431\u0440\u0430 | \u0424\u0456\u0437\u0438\u043a\u0430 | \u0406\u043d\u0444\u043e\u0440\u043c\u0430\u0442\u0438\u043a\u0430 |
| --- | --- | --- | --- | --- |
| \u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e \u0413\u0430\u043d\u043d\u0430 | 9-\u0411 | 8 (\u041f\u0440\u0438\u043a\u043b\u0430\u0434\u043a\u043e \u041e. \u041c.) | \u043d/\u0430 (\u041f\u0440\u0438\u043a\u043b\u0430\u0434\u043a\u043e \u041e. \u041c.) | (\u0417\u0440\u0430\u0437\u043a\u043e\u0432\u0430 \u041b. \u0406., \u0433\u0440. 2) |
| \u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e \u0413\u0430\u043d\u043d\u0430 | 9-\u0412 | 5 (\u041f\u0440\u0438\u043a\u043b\u0430\u0434\u043a\u043e \u041e. \u041c.) |  |  |
| \u0414\u0435\u043c'\u044f\u043d\u0435\u043d\u043a\u043e \u0406\u0440\u0438\u043d\u0430 | 11-\u0410 | 12 (\u041f\u0440\u0438\u043a\u043b\u0430\u0434\u043a\u043e \u041e. \u041c.) |  | 11 (\u0417\u0440\u0430\u0437\u043a\u043e\u0432\u0430 \u041b. \u0406., \u0433\u0440. \u00ab\u0406 \u043f\u0456\u0434\u0433\u0440\u0443\u043f\u0430\u00bb) |

| \u0423\u0447\u0435\u043d\u044c | \u041a\u043b\u0430\u0441 | \u041c\u0430\u0442\u0435\u043c\u0430\u0442\u0438\u043a\u0430 |
| --- | --- | --- |
| \u0417\u0440\u0430\u0437\u043a\u043e \u041c\u0430\u0440\u043a\u043e | 4-\u0413 | \u0412 \u0414 \u2013 \u0421 (\u0417\u0440\u0430\u0437\u043a\u043e\u0432\u0430 \u041b. \u0406.) |

| \u0423\u0447\u0435\u043d\u044c | \u041a\u043b\u0430\u0441 | \u041f\u0440\u043e\u043f\u0443\u0449\u0435\u043d\u043e \u0443\u0440\u043e\u043a\u0456\u0432 | \u0411\u0435\u0437 \u043f\u0440\u0438\u0447\u0438\u043d\u0438 (\u043d) | \u0425\u0432\u043e\u0440\u0456\u0432 (\u0445\u0432) | \u0417 \u043f\u043e\u0432\u0430\u0436\u043d\u043e\u0457 \u043f\u0440\u0438\u0447\u0438\u043d\u0438 (\u043f/\u043f) | \u0417\u0430\u0443\u0432\u0430\u0436\u0435\u043d\u043d\u044f | \u0417\u0430 \u043f\u0440\u0435\u0434\u043c\u0435\u0442\u0430\u043c\u0438 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| \u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e \u0413\u0430\u043d\u043d\u0430 | 9-\u0411 | 5 | 1 | 4 | 0 | 2 | \u0410\u043b\u0433\u0435\u0431\u0440\u0430 5 (\u043d 1, \u0445\u0432 4), \u0437\u0430\u0443\u0432 2 |

| \u0412\u0447\u0438\u0442\u0435\u043b\u044c | \u041f\u043e\u0432\u043d\u0435 \u0456\u043c'\u044f | \u041f\u0440\u0435\u0434\u043c\u0435\u0442\u0438 |
| --- | --- | --- |
| \u041f\u0440\u0438\u043a\u043b\u0430\u0434\u043a\u043e \u041e. \u041c. | \u041f\u0440\u0438\u043a\u043b\u0430\u0434\u043a\u043e \u041e\u043b\u0435\u0433 \u041c\u0438\u043a\u043e\u043b\u0430\u0439\u043e\u0432\u0438\u0447 | \u0410\u043b\u0433\u0435\u0431\u0440\u0430, \u0424\u0456\u0437\u0438\u043a\u0430 |
| \u0417\u0440\u0430\u0437\u043a\u043e\u0432\u0430 \u041b. \u0406. | \u0417\u0440\u0430\u0437\u043a\u043e\u0432\u0430 \u041b\u0435\u0441\u044f \u0406\u0432\u0430\u043d\u0456\u0432\u043d\u0430 | \u0406\u043d\u0444\u043e\u0440\u043c\u0430\u0442\u0438\u043a\u0430, \u041c\u0430\u0442\u0435\u043c\u0430\u0442\u0438\u043a\u0430 |
"""

TODAY = dt.date(2026, 12, 9)


class StudentCard(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "materials").mkdir()
        (self.root / "grades").mkdir()
        (self.root / "grades" / "annual-grades_2025-26.md").write_text(GRADES, encoding="utf-8")
        self.env = mock.patch.dict(os.environ, {"ATA_LIB": str(self.root)})
        self.env.start()
        self.year = mock.patch.object(A, "current_year", return_value="2026-27")
        self.year.start()
        self.card = SC.config()

    def tearDown(self):
        self.year.stop()
        self.env.stop()
        self.tmp.cleanup()

    def texts(self, name, cls=None, absences=True):
        info, student = SC.pick(name, cls)
        return SC.texts(student, info, self.card, TODAY, absences)

    def test_rows_grades_teachers_groups(self):
        t = self.texts("\u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e", "9-\u0411")
        self.assertEqual(t["rows"], [
            ("\u0410\u043b\u0433\u0435\u0431\u0440\u0430", "8", "\u041f\u0440\u0438\u043a\u043b\u0430\u0434\u043a\u043e \u041e\u043b\u0435\u0433 \u041c\u0438\u043a\u043e\u043b\u0430\u0439\u043e\u0432\u0438\u0447"),
            ("\u0424\u0456\u0437\u0438\u043a\u0430", "\u043d\u0435 \u0430\u0442\u0435\u0441\u0442\u043e\u0432\u0430\u043d\u043e", "\u041f\u0440\u0438\u043a\u043b\u0430\u0434\u043a\u043e \u041e\u043b\u0435\u0433 \u041c\u0438\u043a\u043e\u043b\u0430\u0439\u043e\u0432\u0438\u0447"),
            ("\u0406\u043d\u0444\u043e\u0440\u043c\u0430\u0442\u0438\u043a\u0430", "\u0440\u0456\u0447\u043d\u043e\u0457 \u043d\u0435\u043c\u0430\u0454", "\u0417\u0440\u0430\u0437\u043a\u043e\u0432\u0430 \u041b\u0435\u0441\u044f \u0406\u0432\u0430\u043d\u0456\u0432\u043d\u0430, \u043f\u0456\u0434\u0433\u0440\u0443\u043f\u0430 2")])
        self.assertEqual(t["title"], "\u0420\u0456\u0447\u043d\u0456 \u043e\u0446\u0456\u043d\u043a\u0438, 2025/2026 \u043d\u0430\u0432\u0447\u0430\u043b\u044c\u043d\u0438\u0439 \u0440\u0456\u043a")
        self.assertEqual(t["now"][1], "10-\u0411")
        self.assertIsNone(t["levels_note"])

    def test_unclear_subgroup_not_shown_graduated(self):
        t = self.texts("\u0414\u0435\u043c'\u044f\u043d\u0435\u043d\u043a\u043e")
        self.assertEqual(t["rows"][1], ("\u0406\u043d\u0444\u043e\u0440\u043c\u0430\u0442\u0438\u043a\u0430", "11", "\u0417\u0440\u0430\u0437\u043a\u043e\u0432\u0430 \u041b\u0435\u0441\u044f \u0406\u0432\u0430\u043d\u0456\u0432\u043d\u0430"))
        self.assertEqual(t["now"][1], self.card["graduated_text"])

    def test_levels_note(self):
        t = self.texts("\u0417\u0440\u0430\u0437\u043a\u043e")
        self.assertIn("\u041f \u2014 \u043f\u043e\u0447\u0430\u0442\u043a\u043e\u0432\u0438\u0439", t["levels_note"])
        self.assertEqual(t["rows"][0][1], "\u0412 \u0414 \u2013 \u0421")

    def test_absences_on_and_off(self):
        t = self.texts("\u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e", "9-\u0411")
        self.assertEqual(t["absences"]["title"], "\u041f\u0440\u043e\u043f\u0443\u0441\u043a\u0438 \u0439 \u0437\u0430\u0443\u0432\u0430\u0436\u0435\u043d\u043d\u044f, 2 \u0441\u0435\u043c\u0435\u0441\u0442\u0440")
        self.assertEqual([v for _, v in t["absences"]["rows"]], [5, 1, 4, 0, 2])
        self.assertIsNone(self.texts("\u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e", "9-\u0411", absences=False)["absences"])
        self.assertIsNone(self.texts("\u0417\u0440\u0430\u0437\u043a\u043e")["absences"])  # no row in the table of absences

    def test_several_matches_need_the_class(self):
        with self.assertRaises(SystemExit), mock.patch("builtins.print"):
            SC.pick("\u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e")
        with self.assertRaises(SystemExit), mock.patch("builtins.print"):
            SC.pick("\u041d\u0435\u0432\u0456\u0434\u043e\u043c\u043a\u043e")

    def test_document_escapes_and_file_name(self):
        t = self.texts("\u0414\u0435\u043c'\u044f\u043d\u0435\u043d\u043a\u043e")
        doc = SC.document(t, self.card)
        self.assertIn("\u0414\u0435\u043c&apos;\u044f\u043d\u0435\u043d\u043a\u043e" if "&apos;" in doc else "\u0414\u0435\u043c'\u044f\u043d\u0435\u043d\u043a\u043e", doc)
        self.assertIn("<table:table table:name=\"grades\"", doc)
        cfg = SC.settings()
        self.assertEqual(SC.file_name(cfg, {"name": "\u0414\u0435\u043c'\u044f\u043d\u0435\u043d\u043a\u043e \u0406\u0440\u0438\u043d\u0430", "class": "11-\u0410"}),
                         "\u041a\u0430\u0440\u0442\u043a\u0430_11-\u0410_\u0414\u0435\u043c\u044f\u043d\u0435\u043d\u043a\u043e_\u0406\u0440\u0438\u043d\u0430.docx")

    def test_dry_run_writes_nothing(self):
        out = SC.run("\u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e", "9-\u0411", dry_run=True, today=TODAY)
        self.assertEqual(out["file"], "grades/cards/2025-26/\u041a\u0430\u0440\u0442\u043a\u0430_9-\u0411_\u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e_\u0413\u0430\u043d\u043d\u0430.docx")
        self.assertFalse(out["written"])
        self.assertFalse((self.root / "grades" / "cards").exists())

    @unittest.skipUnless(PDF.tool("soffice", PDF.SOFFICE_MAC), "LibreOffice is needed")
    def test_docx_written(self):
        out = SC.run("\u0417\u0440\u0430\u0437\u043a\u043e", today=TODAY)
        path = self.root / out["file"]
        self.assertTrue(out["written"] and path.exists())
        with zipfile.ZipFile(path) as z:
            xml = z.read("word/document.xml").decode("utf-8")
        self.assertIn("\u0417\u0440\u0430\u0437\u043a\u043e \u041c\u0430\u0440\u043a\u043e", xml)
        self.assertIn("\u0417\u0440\u0430\u0437\u043a\u043e\u0432\u0430 \u041b\u0435\u0441\u044f \u0406\u0432\u0430\u043d\u0456\u0432\u043d\u0430", xml)


if __name__ == "__main__":
    unittest.main()
