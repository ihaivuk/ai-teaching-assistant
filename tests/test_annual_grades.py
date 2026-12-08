"""Tests for scripts/annual_grades.py on a temporary root folder with fictional names."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _data  # noqa: E402,F401  (examples/data before the scripts are imported)
import annual_grades as A  # noqa: E402

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "annual_grades.py"

GRADES = """---
school_year: 2025-26
columns: [\u0423\u0447\u0435\u043d\u044c, \u041a\u043b\u0430\u0441]
not_assessed: \u043d/\u0430
levels: {\u041f: \u043f\u043e\u0447\u0430\u0442\u043a\u043e\u0432\u0438\u0439, \u0421: \u0441\u0435\u0440\u0435\u0434\u043d\u0456\u0439, \u0414: \u0434\u043e\u0441\u0442\u0430\u0442\u043d\u0456\u0439, \u0412: \u0432\u0438\u0441\u043e\u043a\u0438\u0439}
---

# \u0420\u0456\u0447\u043d\u0456 \u043e\u0446\u0456\u043d\u043a\u0438

## 5\u201311 \u043a\u043b\u0430\u0441\u0438

| \u0423\u0447\u0435\u043d\u044c | \u041a\u043b\u0430\u0441 | \u0423\u043a\u0440\u0430\u0457\u043d\u0441\u044c\u043a\u0430 \u043c\u043e\u0432\u0430 | \u0410\u043b\u0433\u0435\u0431\u0440\u0430 | \u0406\u043d\u0444\u043e\u0440\u043c\u0430\u0442\u0438\u043a\u0430 |
| --- | --- | --- | --- | --- |
| \u0414\u0435\u043c\u2019\u044f\u043d\u0435\u043d\u043a\u043e \u0406\u0440\u0438\u043d\u0430 | 9-\u0411 | 10 | 9 | 12 |
| \u041f\u0440\u0438\u043a\u043b\u0430\u0434\u043a\u043e \u041e\u043b\u0435\u0433 | 11-\u0410 | 7 |  | \u043d/\u0430 |
| \u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e \u0413\u0430\u043d\u043d\u0430 | 9-\u0411 | 8 | 6 |  |
| \u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e \u0413\u0430\u043b\u0438\u043d\u0430 \u041f\u0435\u0442\u0440\u0456\u0432\u043d\u0430 | 10-\u0412 | 11 | 11 | 11 |

## 3\u20134 \u043a\u043b\u0430\u0441\u0438

| \u0423\u0447\u0435\u043d\u044c | \u041a\u043b\u0430\u0441 | \u041c\u0430\u0442\u0435\u043c\u0430\u0442\u0438\u043a\u0430 | \u0406\u043d\u0444\u043e\u0440\u043c\u0430\u0442\u0438\u043a\u0430 |
| --- | --- | --- | --- |
| \u0417\u0440\u0430\u0437\u043a\u043e \u041c\u0430\u0440\u043a\u043e | 4-\u0413 | \u0412 \u0414 \u2013 \u0421 | \u0414 \u0414 |
"""

OLDER = """---
school_year: 2024-25
columns: [\u0423\u0447\u0435\u043d\u044c, \u041a\u043b\u0430\u0441]
---

| \u0423\u0447\u0435\u043d\u044c | \u041a\u043b\u0430\u0441 | \u0423\u043a\u0440\u0430\u0457\u043d\u0441\u044c\u043a\u0430 \u043c\u043e\u0432\u0430 |
| --- | --- | --- |
| \u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e \u0413\u0430\u043d\u043d\u0430 | 8-\u0411 | 9 |
"""


class AnnualGrades(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "materials").mkdir()
        folder = self.root / "grades"
        folder.mkdir()
        (folder / "annual-grades_2025-26.md").write_text(GRADES, encoding="utf-8")
        (folder / "annual-grades_2024-25.md").write_text(OLDER, encoding="utf-8")
        (folder / "notes.md").write_text("not a grade file", encoding="utf-8")
        self.env = mock.patch.dict(os.environ, {"ATA_LIB": str(self.root)})
        self.env.start()
        self.year = mock.patch.object(A, "current_year", return_value="2026-27")
        self.year.start()

    def tearDown(self):
        self.year.stop()
        self.env.stop()
        self.tmp.cleanup()

    def test_years_and_newest_by_default(self):
        self.assertEqual(A.run("years", "")["years"], ["2024-25", "2025-26"])
        out = A.run("student", "\u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e")
        self.assertEqual((out["school_year"], out["years_since"]), ("2025-26", 1))
        self.assertEqual(out["file"], "grades/annual-grades_2025-26.md")

    def test_surname_finds_every_namesake(self):
        out = A.run("student", "\u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e")
        self.assertEqual([m["name"] for m in out["matches"]],
                         ["\u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e \u0413\u0430\u043d\u043d\u0430", "\u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e \u0413\u0430\u043b\u0438\u043d\u0430 \u041f\u0435\u0442\u0440\u0456\u0432\u043d\u0430"])

    def test_name_and_part_of_it(self):
        for q in ("\u0442\u0435\u0441\u0442\u0435\u043d\u043a\u043e \u0433\u0430\u043d\u043d\u0430", "\u0422\u0435\u0441\u0442 \u0413\u0430\u043d", "\u0413\u0430\u043d\u043d\u0430 \u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e"):
            out = A.run("student", q)
            self.assertEqual([m["name"] for m in out["matches"]], ["\u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e \u0413\u0430\u043d\u043d\u0430"], q)

    def test_apostrophe_any_form(self):
        for q in ("\u0414\u0435\u043c'\u044f\u043d\u0435\u043d\u043a\u043e", "\u0414\u0435\u043c\u2019\u044f\u043d\u0435\u043d\u043a\u043e", "\u0414\u0435\u043c\u02bc\u044f\u043d\u0435\u043d\u043a\u043e"):
            self.assertTrue(A.run("student", q)["found"], q)

    def test_empty_cells_are_left_out(self):
        m = A.run("student", "\u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e \u0413\u0430\u043d\u043d\u0430")["matches"][0]
        self.assertEqual(m["grades"], {"\u0423\u043a\u0440\u0430\u0457\u043d\u0441\u044c\u043a\u0430 \u043c\u043e\u0432\u0430": "8", "\u0410\u043b\u0433\u0435\u0431\u0440\u0430": "6"})
        self.assertFalse(m["levels"])

    def test_not_assessed_kept(self):
        out = A.run("student", "\u041f\u0440\u0438\u043a\u043b\u0430\u0434\u043a\u043e")
        self.assertEqual(out["matches"][0]["grades"]["\u0406\u043d\u0444\u043e\u0440\u043c\u0430\u0442\u0438\u043a\u0430"], "\u043d/\u0430")
        self.assertEqual(out["not_assessed"], "\u043d/\u0430")

    def test_class_now_and_graduated(self):
        m = A.run("student", "\u0414\u0435\u043c'\u044f\u043d\u0435\u043d\u043a\u043e")["matches"][0]
        self.assertEqual((m["class"], m["class_now"], m["graduated"]), ("9-\u0411", "10-\u0411", False))
        m = A.run("student", "\u041f\u0440\u0438\u043a\u043b\u0430\u0434\u043a\u043e")["matches"][0]
        self.assertEqual((m["class_now"], m["graduated"]), (None, True))

    def test_levels_of_grades_3_4(self):
        out = A.run("student", "\u0417\u0440\u0430\u0437\u043a\u043e")
        m = out["matches"][0]
        self.assertTrue(m["levels"])
        self.assertEqual(m["grades"]["\u041c\u0430\u0442\u0435\u043c\u0430\u0442\u0438\u043a\u0430"], "\u0412 \u0414 \u2013 \u0421")
        self.assertEqual(out["levels"]["\u0414"], "\u0434\u043e\u0441\u0442\u0430\u0442\u043d\u0456\u0439")

    def test_class_of_that_year_and_now(self):
        then = A.run("class", "9\u0431")
        self.assertEqual([m["name"] for m in then["matches"]], ["\u0414\u0435\u043c\u2019\u044f\u043d\u0435\u043d\u043a\u043e \u0406\u0440\u0438\u043d\u0430", "\u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e \u0413\u0430\u043d\u043d\u0430"])
        now = A.run("class", "10-\u0411", now=True)
        self.assertEqual(now["class_then"], "9-\u0411")
        self.assertEqual(len(now["matches"]), 2)
        self.assertTrue(A.run("class", "9")["whole_grade"])
        self.assertFalse(A.run("class", "7-\u0410")["found"])

    def test_other_year(self):
        out = A.run("student", "\u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e", year="2024-25")
        self.assertEqual(out["matches"][0]["class"], "8-\u0411")
        self.assertEqual(out["years_since"], 2)
        with self.assertRaises(SystemExit):
            A.run("student", "\u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e", year="2020-21")

    def test_no_match(self):
        out = A.run("student", "\u041d\u0435\u0432\u0456\u0434\u043e\u043c\u043a\u043e")
        self.assertEqual((out["found"], out["matches"]), (False, []))

    def test_missing_file(self):
        for p in (self.root / "grades").glob("annual-*.md"):
            p.unlink()
        with self.assertRaises(SystemExit):
            A.run("student", "\u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e")

    def test_cli_json(self):
        res = subprocess.run([sys.executable, str(SCRIPT), "student", "\u0417\u0440\u0430\u0437\u043a\u043e"], capture_output=True,
                             text=True, env={**os.environ, "ATA_LIB": str(self.root)})
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(json.loads(res.stdout)["matches"][0]["class"], "4-\u0413")


WITH_TEACHERS = """---
school_year: 2025-26
columns: [\u0423\u0447\u0435\u043d\u044c, \u041a\u043b\u0430\u0441]
teachers_columns: [\u0412\u0447\u0438\u0442\u0435\u043b\u044c, \u041f\u043e\u0432\u043d\u0435 \u0456\u043c'\u044f, \u041f\u0440\u0435\u0434\u043c\u0435\u0442\u0438]
levels: {\u041f: \u043f\u043e\u0447\u0430\u0442\u043a\u043e\u0432\u0438\u0439, \u0421: \u0441\u0435\u0440\u0435\u0434\u043d\u0456\u0439, \u0414: \u0434\u043e\u0441\u0442\u0430\u0442\u043d\u0456\u0439, \u0412: \u0432\u0438\u0441\u043e\u043a\u0438\u0439}
---

| \u0423\u0447\u0435\u043d\u044c | \u041a\u043b\u0430\u0441 | \u0410\u043b\u0433\u0435\u0431\u0440\u0430 | \u0406\u043d\u0444\u043e\u0440\u043c\u0430\u0442\u0438\u043a\u0430 |
| --- | --- | --- | --- |
| \u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e \u0413\u0430\u043d\u043d\u0430 | 9-\u0411 | 6 (\u041f\u0440\u0438\u043a\u043b\u0430\u0434\u043a\u043e \u041e. \u041c.) | (\u0417\u0440\u0430\u0437\u043a\u043e\u0432\u0430 \u041b. \u0406.) |
| \u0417\u0440\u0430\u0437\u043a\u043e \u041c\u0430\u0440\u043a\u043e | 4-\u0413 |  | \u0414 \u0412 (\u041d\u0435\u0432\u0456\u0434\u043e\u043c\u043a\u043e \u0410. \u0411.) |

## \u0412\u0447\u0438\u0442\u0435\u043b\u0456

| \u0412\u0447\u0438\u0442\u0435\u043b\u044c | \u041f\u043e\u0432\u043d\u0435 \u0456\u043c\u2019\u044f | \u041f\u0440\u0435\u0434\u043c\u0435\u0442\u0438 |
| --- | --- | --- |
| \u041f\u0440\u0438\u043a\u043b\u0430\u0434\u043a\u043e \u041e. \u041c. | \u041f\u0440\u0438\u043a\u043b\u0430\u0434\u043a\u043e \u041e\u043b\u0435\u0433 \u041c\u0438\u043a\u043e\u043b\u0430\u0439\u043e\u0432\u0438\u0447 | \u0410\u043b\u0433\u0435\u0431\u0440\u0430 |
| \u0417\u0440\u0430\u0437\u043a\u043e\u0432\u0430 \u041b. \u0406. | \u0417\u0440\u0430\u0437\u043a\u043e\u0432\u0430 \u041b\u0435\u0441\u044f \u0406\u0432\u0430\u043d\u0456\u0432\u043d\u0430 | \u0406\u043d\u0444\u043e\u0440\u043c\u0430\u0442\u0438\u043a\u0430 |
"""


class Teachers(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "materials").mkdir()
        (self.root / "grades").mkdir()
        (self.root / "grades" / "annual-grades_2025-26.md").write_text(WITH_TEACHERS, encoding="utf-8")
        self.env = mock.patch.dict(os.environ, {"ATA_LIB": str(self.root)})
        self.env.start()
        self.year = mock.patch.object(A, "current_year", return_value="2026-27")
        self.year.start()

    def tearDown(self):
        self.year.stop()
        self.env.stop()
        self.tmp.cleanup()

    def test_teacher_full_name_and_value_apart(self):
        m = A.run("student", "\u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e")["matches"][0]
        self.assertEqual(m["grades"], {"\u0410\u043b\u0433\u0435\u0431\u0440\u0430": "6"})
        self.assertEqual(m["teachers"]["\u0410\u043b\u0433\u0435\u0431\u0440\u0430"],
                         "\u041f\u0440\u0438\u043a\u043b\u0430\u0434\u043a\u043e \u041e\u043b\u0435\u0433 \u041c\u0438\u043a\u043e\u043b\u0430\u0439\u043e\u0432\u0438\u0447")

    def test_taught_without_annual_grade(self):
        m = A.run("student", "\u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e")["matches"][0]
        self.assertEqual(m["no_grade"], ["\u0406\u043d\u0444\u043e\u0440\u043c\u0430\u0442\u0438\u043a\u0430"])
        self.assertEqual(m["teachers"]["\u0406\u043d\u0444\u043e\u0440\u043c\u0430\u0442\u0438\u043a\u0430"],
                         "\u0417\u0440\u0430\u0437\u043a\u043e\u0432\u0430 \u041b\u0435\u0441\u044f \u0406\u0432\u0430\u043d\u0456\u0432\u043d\u0430")

    def test_levels_with_unlisted_teacher(self):
        m = A.run("student", "\u0417\u0440\u0430\u0437\u043a\u043e \u041c\u0430\u0440\u043a\u043e")["matches"][0]
        self.assertTrue(m["levels"])
        self.assertEqual(m["grades"]["\u0406\u043d\u0444\u043e\u0440\u043c\u0430\u0442\u0438\u043a\u0430"], "\u0414 \u0412")
        # a short name missing from the table of teachers is kept as it is
        self.assertEqual(m["teachers"]["\u0406\u043d\u0444\u043e\u0440\u043c\u0430\u0442\u0438\u043a\u0430"], "\u041d\u0435\u0432\u0456\u0434\u043e\u043c\u043a\u043e \u0410. \u0411.")

    def test_teacher_table_is_not_students(self):
        self.assertEqual(len(A.run("class", "9")["matches"]) + len(A.run("class", "4")["matches"]), 2)
        self.assertFalse(A.run("student", "\u041f\u0440\u0438\u043a\u043b\u0430\u0434\u043a\u043e")["found"])


FULL = """---
school_year: 2025-26
columns: [\u0423\u0447\u0435\u043d\u044c, \u041a\u043b\u0430\u0441]
group_prefix: "\u0433\u0440. "
teachers_columns: [\u0412\u0447\u0438\u0442\u0435\u043b\u044c, \u041f\u043e\u0432\u043d\u0435 \u0456\u043c'\u044f, \u041f\u0440\u0435\u0434\u043c\u0435\u0442\u0438]
absences_columns: [\u0423\u0447\u0435\u043d\u044c, \u041a\u043b\u0430\u0441, \u041f\u0440\u043e\u043f\u0443\u0449\u0435\u043d\u043e \u0443\u0440\u043e\u043a\u0456\u0432, \u0411\u0435\u0437 \u043f\u0440\u0438\u0447\u0438\u043d\u0438 (\u043d), \u0425\u0432\u043e\u0440\u0456\u0432 (\u0445\u0432), \u0417 \u043f\u043e\u0432\u0430\u0436\u043d\u043e\u0457 \u043f\u0440\u0438\u0447\u0438\u043d\u0438 (\u043f/\u043f), \u0417\u0430\u0443\u0432\u0430\u0436\u0435\u043d\u043d\u044f, \u0417\u0430 \u043f\u0440\u0435\u0434\u043c\u0435\u0442\u0430\u043c\u0438]
absences_period: 2 \u0441\u0435\u043c\u0435\u0441\u0442\u0440
---

| \u0423\u0447\u0435\u043d\u044c | \u041a\u043b\u0430\u0441 | \u0423\u043a\u0440\u0430\u0457\u043d\u0441\u044c\u043a\u0430 \u043c\u043e\u0432\u0430 | \u0406\u043d\u0444\u043e\u0440\u043c\u0430\u0442\u0438\u043a\u0430 |
| --- | --- | --- | --- |
| \u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e \u0413\u0430\u043d\u043d\u0430 | 7-\u0410 | 9 (\u041f\u0440\u0438\u043a\u043b\u0430\u0434\u043a\u043e \u041e. \u041c., \u0433\u0440. \u00ab\u0406 \u043f\u0456\u0434\u0433\u0440\u0443\u043f\u0430\u00bb) | 11 (\u0417\u0440\u0430\u0437\u043a\u043e\u0432\u0430 \u041b. \u0406., \u0433\u0440. 2) |
| \u0417\u0440\u0430\u0437\u043a\u043e \u041c\u0430\u0440\u043a\u043e | 7-\u0410 | 8 (\u041f\u0440\u0438\u043a\u043b\u0430\u0434\u043a\u043e \u041e. \u041c.) |  |

## \u041f\u0440\u043e\u043f\u0443\u0441\u043a\u0438

| \u0423\u0447\u0435\u043d\u044c | \u041a\u043b\u0430\u0441 | \u041f\u0440\u043e\u043f\u0443\u0449\u0435\u043d\u043e \u0443\u0440\u043e\u043a\u0456\u0432 | \u0411\u0435\u0437 \u043f\u0440\u0438\u0447\u0438\u043d\u0438 (\u043d) | \u0425\u0432\u043e\u0440\u0456\u0432 (\u0445\u0432) | \u0417 \u043f\u043e\u0432\u0430\u0436\u043d\u043e\u0457 \u043f\u0440\u0438\u0447\u0438\u043d\u0438 (\u043f/\u043f) | \u0417\u0430\u0443\u0432\u0430\u0436\u0435\u043d\u043d\u044f | \u0417\u0430 \u043f\u0440\u0435\u0434\u043c\u0435\u0442\u0430\u043c\u0438 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| \u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e \u0413\u0430\u043d\u043d\u0430 | 7-\u0410 | 6 | 1 | 3 | 2 | 1 | \u0423\u043a\u0440\u0430\u0457\u043d\u0441\u044c\u043a\u0430 \u043c\u043e\u0432\u0430 4 (\u043d 1, \u0445\u0432 3), \u0437\u0430\u0443\u0432 1; \u0406\u043d\u0444\u043e\u0440\u043c\u0430\u0442\u0438\u043a\u0430 2 (\u043f/\u043f 2) |
| \u0417\u0440\u0430\u0437\u043a\u043e \u041c\u0430\u0440\u043a\u043e | 7-\u0410 | 0 | 0 | 0 | 0 | 0 |  |

| \u0412\u0447\u0438\u0442\u0435\u043b\u044c | \u041f\u043e\u0432\u043d\u0435 \u0456\u043c'\u044f | \u041f\u0440\u0435\u0434\u043c\u0435\u0442\u0438 |
| --- | --- | --- |
| \u041f\u0440\u0438\u043a\u043b\u0430\u0434\u043a\u043e \u041e. \u041c. | \u041f\u0440\u0438\u043a\u043b\u0430\u0434\u043a\u043e \u041e\u043b\u0435\u0433 \u041c\u0438\u043a\u043e\u043b\u0430\u0439\u043e\u0432\u0438\u0447 | \u0423\u043a\u0440\u0430\u0457\u043d\u0441\u044c\u043a\u0430 \u043c\u043e\u0432\u0430 |
"""


class GroupsAndAbsences(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "materials").mkdir()
        (self.root / "grades").mkdir()
        (self.root / "grades" / "annual-grades_2025-26.md").write_text(FULL, encoding="utf-8")
        self.env = mock.patch.dict(os.environ, {"ATA_LIB": str(self.root)})
        self.env.start()
        self.year = mock.patch.object(A, "current_year", return_value="2026-27")
        self.year.start()

    def tearDown(self):
        self.year.stop()
        self.env.stop()
        self.tmp.cleanup()

    def test_subgroup_number_and_unclear_name(self):
        m = A.run("student", "\u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e")["matches"][0]
        self.assertEqual(m["groups"], {"\u0423\u043a\u0440\u0430\u0457\u043d\u0441\u044c\u043a\u0430 \u043c\u043e\u0432\u0430": "\u00ab\u0406 \u043f\u0456\u0434\u0433\u0440\u0443\u043f\u0430\u00bb", "\u0406\u043d\u0444\u043e\u0440\u043c\u0430\u0442\u0438\u043a\u0430": "2"})
        self.assertEqual(m["grades"], {"\u0423\u043a\u0440\u0430\u0457\u043d\u0441\u044c\u043a\u0430 \u043c\u043e\u0432\u0430": "9", "\u0406\u043d\u0444\u043e\u0440\u043c\u0430\u0442\u0438\u043a\u0430": "11"})
        self.assertEqual(m["teachers"]["\u0423\u043a\u0440\u0430\u0457\u043d\u0441\u044c\u043a\u0430 \u043c\u043e\u0432\u0430"], "\u041f\u0440\u0438\u043a\u043b\u0430\u0434\u043a\u043e \u041e\u043b\u0435\u0433 \u041c\u0438\u043a\u043e\u043b\u0430\u0439\u043e\u0432\u0438\u0447")

    def test_no_subgroup_when_class_not_split(self):
        m = A.run("student", "\u0417\u0440\u0430\u0437\u043a\u043e")["matches"][0]
        self.assertEqual(m["groups"], {})

    def test_absences_by_position(self):
        out = A.run("student", "\u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e")
        self.assertEqual(out["absences_period"], "2 \u0441\u0435\u043c\u0435\u0441\u0442\u0440")
        a = out["matches"][0]["absences"]
        self.assertEqual((a["missed"], a["unexcused"], a["ill"], a["excused"], a["remarks"]), (6, 1, 3, 2, 1))
        self.assertTrue(a["by_subject"].startswith("\u0423\u043a\u0440\u0430\u0457\u043d\u0441\u044c\u043a\u0430 \u043c\u043e\u0432\u0430 4"))
        self.assertEqual(A.run("student", "\u0417\u0440\u0430\u0437\u043a\u043e")["matches"][0]["absences"]["missed"], 0)

    def test_absences_table_is_not_students(self):
        self.assertEqual(len(A.run("class", "7-\u0410")["matches"]), 2)

    def test_file_without_absences(self):
        (self.root / "grades" / "annual-grades_2025-26.md").write_text(GRADES, encoding="utf-8")
        self.assertIsNone(A.run("student", "\u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e \u0413\u0430\u043d\u043d\u0430")["matches"][0]["absences"])


STATS = """---
school_year: 2025-26
columns: [\u0423\u0447\u0435\u043d\u044c, \u041a\u043b\u0430\u0441]
not_assessed: \u043d/\u0430
levels: {\u041f: \u043f\u043e\u0447\u0430\u0442\u043a\u043e\u0432\u0438\u0439, \u0421: \u0441\u0435\u0440\u0435\u0434\u043d\u0456\u0439, \u0414: \u0434\u043e\u0441\u0442\u0430\u0442\u043d\u0456\u0439, \u0412: \u0432\u0438\u0441\u043e\u043a\u0438\u0439}
absences_columns: [\u0423\u0447\u0435\u043d\u044c, \u041a\u043b\u0430\u0441, \u041f\u0440\u043e\u043f\u0443\u0449\u0435\u043d\u043e \u0443\u0440\u043e\u043a\u0456\u0432, \u0411\u0435\u0437 \u043f\u0440\u0438\u0447\u0438\u043d\u0438 (\u043d), \u0425\u0432\u043e\u0440\u0456\u0432 (\u0445\u0432), \u0417 \u043f\u043e\u0432\u0430\u0436\u043d\u043e\u0457 \u043f\u0440\u0438\u0447\u0438\u043d\u0438 (\u043f/\u043f), \u0417\u0430\u0443\u0432\u0430\u0436\u0435\u043d\u043d\u044f, \u0417\u0430 \u043f\u0440\u0435\u0434\u043c\u0435\u0442\u0430\u043c\u0438]
---

| \u0423\u0447\u0435\u043d\u044c | \u041a\u043b\u0430\u0441 | \u0410\u043b\u0433\u0435\u0431\u0440\u0430 | \u0406\u043d\u0444\u043e\u0440\u043c\u0430\u0442\u0438\u043a\u0430 | \u0424\u0456\u0437\u0438\u043a\u0430 |
| --- | --- | --- | --- | --- |
| \u0410\u043b\u044c\u0444\u0435\u043d\u043a\u043e \u0410\u0434\u0430 | 9-\u0411 | 2 (\u041f\u0440\u0438\u043a\u043b\u0430\u0434\u043a\u043e \u041e. \u041c.) | 12 (\u0417\u0440\u0430\u0437\u043a\u043e\u0432\u0430 \u041b. \u0406.) | 9 (\u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e \u0413. \u0406.) |
| \u0411\u0435\u0442\u0435\u043d\u043a\u043e \u0411\u043e\u0433\u0434\u0430\u043d | 9-\u0411 | 7 (\u041f\u0440\u0438\u043a\u043b\u0430\u0434\u043a\u043e \u041e. \u041c.) | 10 (\u0417\u0440\u0430\u0437\u043a\u043e\u0432\u0430 \u041b. \u0406.) | (\u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e \u0413. \u0406.) |
| \u0413\u0430\u043c\u0447\u0435\u043d\u043a\u043e \u0413\u043b\u0456\u0431 | 9-\u0411 | \u043d/\u0430 (\u041f\u0440\u0438\u043a\u043b\u0430\u0434\u043a\u043e \u041e. \u041c.) | 5 (\u0417\u0440\u0430\u0437\u043a\u043e\u0432\u0430 \u041b. \u0406.) | 6 (\u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e \u0413. \u0406.) |
| \u0414\u0435\u043b\u044c\u0442\u0435\u043d\u043a\u043e \u0414\u0430\u043d\u0430 | 9-\u0410 | 10 (\u041f\u0440\u0438\u043a\u043b\u0430\u0434\u043a\u043e \u041e. \u041c.) | 11 (\u0417\u0440\u0430\u0437\u043a\u043e\u0432\u0430 \u041b. \u0406.) | 10 (\u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e \u0413. \u0406.) |

| \u0423\u0447\u0435\u043d\u044c | \u041a\u043b\u0430\u0441 | \u041c\u0430\u0442\u0435\u043c\u0430\u0442\u0438\u043a\u0430 | \u0406\u043d\u0444\u043e\u0440\u043c\u0430\u0442\u0438\u043a\u0430 |
| --- | --- | --- | --- |
| \u0415\u043f\u0441\u0435\u043d\u043a\u043e \u0415\u0432\u0430 | 4-\u0413 | \u041f \u0421 \u0414 (\u0417\u0440\u0430\u0437\u043a\u043e\u0432\u0430 \u041b. \u0406.) | \u0412 \u0412 (\u0417\u0440\u0430\u0437\u043a\u043e\u0432\u0430 \u041b. \u0406.) |

| \u0423\u0447\u0435\u043d\u044c | \u041a\u043b\u0430\u0441 | \u041f\u0440\u043e\u043f\u0443\u0449\u0435\u043d\u043e \u0443\u0440\u043e\u043a\u0456\u0432 | \u0411\u0435\u0437 \u043f\u0440\u0438\u0447\u0438\u043d\u0438 (\u043d) | \u0425\u0432\u043e\u0440\u0456\u0432 (\u0445\u0432) | \u0417 \u043f\u043e\u0432\u0430\u0436\u043d\u043e\u0457 \u043f\u0440\u0438\u0447\u0438\u043d\u0438 (\u043f/\u043f) | \u0417\u0430\u0443\u0432\u0430\u0436\u0435\u043d\u043d\u044f | \u0417\u0430 \u043f\u0440\u0435\u0434\u043c\u0435\u0442\u0430\u043c\u0438 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| \u0410\u043b\u044c\u0444\u0435\u043d\u043a\u043e \u0410\u0434\u0430 | 9-\u0411 | 90 | 45 | 30 | 15 | 6 | \u0410\u043b\u0433\u0435\u0431\u0440\u0430 90 (\u043d 45, \u0445\u0432 30, \u043f/\u043f 15), \u0437\u0430\u0443\u0432 6 |
| \u0411\u0435\u0442\u0435\u043d\u043a\u043e \u0411\u043e\u0433\u0434\u0430\u043d | 9-\u0411 | 2 | 0 | 2 | 0 | 0 | \u0410\u043b\u0433\u0435\u0431\u0440\u0430 2 (\u0445\u0432 2) |
| \u0413\u0430\u043c\u0447\u0435\u043d\u043a\u043e \u0413\u043b\u0456\u0431 | 9-\u0411 | 0 | 0 | 0 | 0 | 0 |  |
| \u0414\u0435\u043b\u044c\u0442\u0435\u043d\u043a\u043e \u0414\u0430\u043d\u0430 | 9-\u0410 | 0 | 0 | 0 | 0 | 0 |  |
| \u0415\u043f\u0441\u0435\u043d\u043a\u043e \u0415\u0432\u0430 | 4-\u0413 | 0 | 0 | 0 | 0 | 0 |  |
"""


class Analysis(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        path = Path(self.tmp.name) / "annual-grades_2025-26.md"
        path.write_text(STATS, encoding="utf-8")
        self.fm, self.students, _ = A.load(path)
        self.levels = A.parse_levels(self.fm["levels"])

    def tearDown(self):
        self.tmp.cleanup()

    def of(self, cls):
        return A.select(self.students, cls)[0]

    def test_stats_of_a_class(self):
        rows, totals = A.stats(self.of("9-\u0411"), None, "\u043d/\u0430", self.levels)
        alg = next(r for r in rows if r["subject"] == "\u0410\u043b\u0433\u0435\u0431\u0440\u0430")
        self.assertEqual((alg["graded"], alg["numbers"], alg["not_assessed"], alg["mean"]), (3, 2, 1, 4.5))
        self.assertEqual(alg["bands"], {"initial": 1, "medium": 0, "sufficient": 1, "high": 0})
        self.assertEqual((alg["success_pct"], alg["quality_pct"]), (33.3, 33.3))
        phys = next(r for r in rows if r["subject"] == "\u0424\u0456\u0437\u0438\u043a\u0430")
        self.assertEqual((phys["students"], phys["no_grade"], phys["graded"]), (3, 1, 2))
        self.assertEqual(totals, [])  # one class: no totals

    def test_stats_totals_and_subject_filter(self):
        rows, totals = A.stats(self.of("9"), "\u0456\u043d\u0444\u043e\u0440\u043c\u0430\u0442\u0438\u043a\u0443", "\u043d/\u0430", self.levels)
        self.assertEqual({r["subject"] for r in rows}, {"\u0406\u043d\u0444\u043e\u0440\u043c\u0430\u0442\u0438\u043a\u0430"})
        self.assertEqual(totals[0]["classes"], ["9-\u0410", "9-\u0411"])
        self.assertEqual(totals[0]["graded"], 4)

    def test_stats_levels(self):
        rows, _ = A.stats(self.of("4-\u0413"), None, "\u043d/\u0430", self.levels)
        math = next(r for r in rows if r["subject"] == "\u041c\u0430\u0442\u0435\u043c\u0430\u0442\u0438\u043a\u0430")
        self.assertEqual(math["kind"], "levels")
        self.assertEqual(math["marks"], {"\u041f": 1, "\u0421": 1, "\u0414": 1, "\u0412": 0})
        self.assertEqual(math["students_with"]["\u041f"], 1)

    def test_attention_reasons(self):
        found = {s["name"]: [r["reason"] for r in s["reasons"]]
                 for s in A.attention(self.students, A.THRESHOLDS, None, "\u043d/\u0430", self.levels)}
        self.assertEqual(found["\u0410\u043b\u044c\u0444\u0435\u043d\u043a\u043e \u0410\u0434\u0430"], ["low", "spread", "missed", "unexcused", "remarks"])
        self.assertEqual(found["\u0411\u0435\u0442\u0435\u043d\u043a\u043e \u0411\u043e\u0433\u0434\u0430\u043d"], ["no_grade"])
        self.assertEqual(found["\u0413\u0430\u043c\u0447\u0435\u043d\u043a\u043e \u0413\u043b\u0456\u0431"], ["not_assessed"])
        self.assertEqual(found["\u0415\u043f\u0441\u0435\u043d\u043a\u043e \u0415\u0432\u0430"], ["initial_level"])
        self.assertNotIn("\u0414\u0435\u043b\u044c\u0442\u0435\u043d\u043a\u043e \u0414\u0430\u043d\u0430", found)

    def test_attention_limits_and_subject(self):
        limits = dict(A.THRESHOLDS, low=1, spread=20, missed=100, unexcused=100, remarks=100)
        self.assertNotIn("\u0410\u043b\u044c\u0444\u0435\u043d\u043a\u043e \u0410\u0434\u0430", {s["name"] for s in A.attention(self.students, limits, None, "\u043d/\u0430", self.levels)})
        only = A.attention(self.students, A.THRESHOLDS, "\u0444\u0456\u0437\u0438\u043a\u0430", "\u043d/\u0430", self.levels)
        self.assertEqual([(s["name"], [r["reason"] for r in s["reasons"]]) for s in only],
                         [("\u0411\u0435\u0442\u0435\u043d\u043a\u043e \u0411\u043e\u0433\u0434\u0430\u043d", ["no_grade"])])

    def test_roster_matches_last_year_class(self):
        lists = {"classes": {"10-\u0411": {"group": "1", "students": ["\u0410\u043b\u044c\u0444\u0435\u043d\u043a\u043e \u0410\u0434\u0430", "\u0411\u0435\u0442\u0435\u043d\u043a\u043e \u0411\u043e\u0433\u0434\u0430\u043d", "\u041d\u043e\u0432\u0438\u0447 \u041d\u0456\u043d\u0430"]},
                             "10-\u0410": {"group": "2", "students": ["\u0413\u0430\u043c\u0447\u0435\u043d\u043a\u043e \u0413\u043b\u0456\u0431"]},
                             "10-\u0412": {"group": "2", "students": ["\u0410\u043b\u044c\u0444\u0435\u043d\u043a\u043e \u0410\u043b\u0456\u043d\u0430"]}}}
        out = {c["class"]: c for c in A.roster(self.students, lists, 1)}
        b = out["10-\u0411"]
        self.assertEqual((b["class_then"], b["found"], b["count"]), ("9-\u0411", 2, 3))
        self.assertEqual(b["students"][0]["record"]["grades"]["\u0406\u043d\u0444\u043e\u0440\u043c\u0430\u0442\u0438\u043a\u0430"], "12")
        self.assertFalse(b["students"][2]["found"])
        # in another class a year ago
        self.assertEqual(out["10-\u0410"]["students"][0]["other_class"], ["9-\u0411"])
        # the same surname in the grade of that year: a hint, not a match
        self.assertEqual(out["10-\u0412"]["students"][0]["maybe"], [{"name": "\u0410\u043b\u044c\u0444\u0435\u043d\u043a\u043e \u0410\u0434\u0430", "class": "9-\u0411"}])
        self.assertEqual([c["class"] for c in A.roster(self.students, lists, 1, "10\u0431")], ["10-\u0411"])


if __name__ == "__main__":
    unittest.main()
