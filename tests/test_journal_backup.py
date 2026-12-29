"""Tests for scripts/journal_backup.py on temporary folders (fictional students)."""
import contextlib
import io
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from openpyxl import Workbook, load_workbook
from openpyxl.comments import Comment
from openpyxl.styles import PatternFill

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _data  # noqa: E402,F401  (examples/data before the scripts are imported)
import journal_backup as B  # noqa: E402
from lib import storage as ST  # noqa: E402
from lib import config as LC  # noqa: E402

C5, C9 = "5-\u0412", "9-\u0410"           # classes of examples/data
FM = {"journal_backup_dir": "backups/journal/{semester}", "journal_backup_file": "journal_{semester}_{time}.xlsx"}
TITLE = "journal_2026-27-s1"
END = B.J.load_format()["end_marker"]
STUDENT = "\u0406\u0432\u0430\u043d\u0435\u043d\u043a\u043e \u041f\u0435\u0442\u0440\u043e"


def table(path, marks=((10, 11), (9, None)), sheets=("5\u0412", "9A"), extra=None):
    """An export: a title sheet and class sheets (titles as the teacher writes them), two students each."""
    wb = Workbook()
    wb.active.title = "Title"
    for title in sheets:
        ws = wb.create_sheet(title)
        for c, d in enumerate((datetime(2026, 9, 4), datetime(2026, 9, 11)), start=4):
            ws.cell(1, c, c - 3)
            ws.cell(2, c, d)
        for r, row in enumerate(marks, start=3):
            ws.cell(r, 1, r - 2)
            ws.cell(r, 2, STUDENT)
            ws.cell(r, 3, f"=AVERAGE(D{r}:E{r})")
            for c, v in enumerate(row, start=4):
                ws.cell(r, c, v)
        ws.cell(6, 2, END)
        ws.cell(7, 2, "a line of the block")
        ws.cell(7, 1, 1)
        ws.cell(7, 4, "not a mark")
    if extra:
        extra(wb)
    wb.save(path)
    return path


class Take(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name, "root")
        self.root.mkdir()
        self.src = Path(self.tmp.name, "journals.xlsx")
        self.known = [C5, C9]
        for p in (mock.patch.object(B, "settings", lambda: (self.root, FM)),
                  mock.patch.object(LC, "teacher_config", lambda: ({c: {} for c in self.known}, {}))):
            p.start()
            self.addCleanup(p.stop)

    def take(self, hour=10, title=TITLE, **kw):
        return B.take(table(self.src, **kw), title, now=datetime(2026, 12, 29, hour))

    def test_first_copy(self):
        r = self.take()
        self.assertEqual(r["path"], self.root / "backups/journal/2026-27-s1/journal_2026-27-s1_2026-12-29_100000.xlsx")
        self.assertEqual(r["path"].read_bytes(), self.src.read_bytes())
        self.assertTrue(self.src.exists())
        # the average formulas and the block under the list are not marks
        self.assertEqual(r["classes"], {C5: (2, 3), C9: (2, 3)})
        self.assertEqual((r["missing"], r["fewer"], r["newest"]), ([], [], None))

    def test_same_table_is_not_copied_again(self):
        first = self.take()["path"]
        # the same cells saved again: other bytes, the same table
        r = B.take(self.resaved(), TITLE, now=datetime(2026, 12, 29, 11))
        self.assertNotEqual(self.src.read_bytes(), first.read_bytes())
        self.assertIsNone(r["path"])
        self.assertIn("no changes", B.text_take(r))
        self.assertEqual(B.copies(self.root, FM), [first])

    def resaved(self):
        wb = load_workbook(self.src)
        wb.properties.title = "saved again"
        wb.save(self.src)
        return self.src

    def test_changes_that_make_a_copy(self):
        def note(wb):
            wb["9A"]["D3"].comment = Comment("a remark", "teacher")

        def fill(wb):
            wb["9A"]["B3"].fill = PatternFill("solid", fgColor="FFFFFF00")

        def family(wb):
            wb["Title"]["A1"] = "text"

        self.take(hour=1)
        for hour, kw in enumerate(({"marks": ((10, 12), (9, None))}, {"extra": note}, {"extra": fill}, {"extra": family}, {}), start=2):
            with self.subTest(hour=hour):
                self.assertIsNotNone(self.take(hour=hour, **kw)["path"])
        self.assertEqual(len(B.copies(self.root, FM)), 6)

    def test_deleted_marks_and_sheet_are_reported(self):
        self.take(hour=10)
        r = self.take(hour=11, marks=((10, None), (None, None)), sheets=("5\u0412",))
        self.assertIsNotNone(r["path"])
        self.assertEqual((r["fewer"], r["missing"]), ([(C5, 3, 1)], [C9]))
        text = B.text_take(r)
        self.assertIn(f"{C5} 3 -> 1", text)
        self.assertIn(f"no sheet for {C9}", text)
        self.assertNotIn(STUDENT, text)
        self.assertEqual(len(B.copies(self.root, FM)), 2)

    def test_semesters_are_apart(self):
        self.take(hour=10)
        r = self.take(hour=11, title="journal_2026-27-s2")
        self.assertEqual(r["path"].parent.name, "2026-27-s2")
        self.assertIsNone(r["newest"])
        self.assertEqual(len(B.copies(self.root, FM)), 2)

    def test_not_a_journal(self):
        self.src.write_text("not a workbook")
        with self.assertRaisesRegex(SystemExit, "does not open"):
            B.take(self.src, TITLE)
        with self.assertRaisesRegex(SystemExit, "no sheet of a class"):
            self.take(sheets=("Sheet",))
        with self.assertRaisesRegex(SystemExit, "does not end with a semester"):
            self.take(title="journal")
        self.assertFalse((self.root / "backups").exists())

    def test_nothing_is_overwritten(self):
        first = self.take()["path"]
        before = first.read_bytes()
        with self.assertRaisesRegex(SystemExit, "already exists"):
            self.take(marks=((1, 1), (1, 1)))
        self.assertEqual(first.read_bytes(), before)

    def test_broken_newest_copy_does_not_stop(self):
        self.take(hour=10)["path"].write_text("broken")
        with contextlib.redirect_stdout(io.StringIO()) as out:
            r = self.take(hour=11)
        self.assertIsNotNone(r["path"])
        self.assertIn("cannot be read", out.getvalue())

    def run_main(self, *argv):
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["x", *argv]), contextlib.redirect_stdout(out), \
                mock.patch.object(B.backup_lessons, "after_work") as after:
            B.main()
        return out.getvalue(), after

    def test_command_line(self):
        table(self.src)
        out, after = self.run_main("take", str(self.src), "--title", TITLE)
        self.assertIn("2 classes, 4 students, 6 marks", out)
        after.assert_called_once_with(only=["records"])
        out, after = self.run_main("take", str(self.src), "--title", TITLE)
        self.assertIn("no changes", out)
        after.assert_not_called()
        out, _ = self.run_main("list")
        self.assertIn("1 copies", out)
        with self.assertRaisesRegex(SystemExit, "no such file"):
            self.run_main("take", str(self.src) + "x")


class Settings(unittest.TestCase):
    def test_example_settings(self):
        fm = ST.storage()[0]
        self.assertEqual({k: fm[k] for k in FM}, FM)
        self.assertEqual(B.semester_of(B.J.load_format()["source_title"]), "2026-27-s1")


if __name__ == "__main__":
    unittest.main()
