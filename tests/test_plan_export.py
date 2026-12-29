"""Tests for scripts/plan_export.py: Mriia topics, filling the template without breaking it, class notes."""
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
import plan_export as K  # noqa: E402
import profiles as P  # noqa: E402
from lib import storage as ST  # noqa: E402

SEM = "2026-27-s1"


def make_template(path, header):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment
    wb = Workbook()
    ws = wb.active
    ws.title = " sheet"
    ws.append(header)
    for i in range(1, 401):
        ws.cell(i + 1, 1, i)
        for col in (2, 3):
            ws.cell(i + 1, col).alignment = Alignment(wrap_text=True)  # styled empty cells, as in Mriia's file
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    with zipfile.ZipFile(path, "a") as z:  # a picture the filling must keep
        z.writestr("xl/media/image1.png", b"png")


class Topics(unittest.TestCase):
    def setUp(self):
        self.cfg = K.settings()

    def test_suffix_only_with_every_lesson_briefing(self):
        every = {"safety_briefing": "every_lesson"}
        self.assertEqual(K.mriia_topic("Topic  one.", every, self.cfg), "Topic one. " + self.cfg["suffix"])
        self.assertEqual(K.mriia_topic("Topic one.", {}, self.cfg), "Topic one.")
        self.assertEqual(K.mriia_topic("Topic " + self.cfg["suffix"], every, self.cfg), "Topic " + self.cfg["suffix"])

    def test_no_suffix_when_topic_is_about_safety(self):
        every = {"safety_briefing": "every_lesson"}
        topic = f"Rules {self.cfg['skip'][0]} in the lab."
        self.assertEqual(K.mriia_topic(topic, every, self.cfg), topic)


class Export(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.env = mock.patch.dict(os.environ, {"ATA_LIB": str(self.root)})
        self.env.start()
        self.cfg = K.settings()
        self.template = self.root / ST.storage()[0]["plan_template"]
        make_template(self.template, self.cfg["header"])

    def tearDown(self):
        self.env.stop()

    def test_rows_in_plan_order_written_into_template(self):
        r = K.export("11", SEM)
        self.assertTrue(r["written"])
        _, topics = P.locate("11", SEM)
        self.assertEqual([x["n"] for x in r["rows"]], sorted(topics))
        from openpyxl import load_workbook
        ws = load_workbook(r["file"]).worksheets[0]
        self.assertEqual([ws.cell(1, i + 1).value for i in range(3)], self.cfg["header"])
        self.assertEqual(ws.cell(2, 2).value, r["rows"][0]["topic"])
        self.assertEqual(ws.cell(len(r["rows"]) + 1, 2).value, r["rows"][-1]["topic"])
        self.assertIsNone(ws.cell(len(r["rows"]) + 2, 2).value)
        self.assertEqual(ws.cell(2, 1).value, 1)
        self.assertIn("xl/media/image1.png", zipfile.ZipFile(r["file"]).namelist())
        self.assertTrue(ws.cell(2, 2).alignment.wrap_text)             # cell style kept

    def test_file_named_for_mriia_import_with_two_digit_grade(self):
        f = Path(K.export("5", SEM, write=False)["file"])
        self.assertEqual((f.parent.parent.name, f.parent.name, f.name),
                         ("mriia-plan-import", SEM, "mriia-plan-import_grade-05.xlsx"))

    def test_first_lesson_without_suffix_others_with(self):
        rows = K.export("11", SEM, write=False)["rows"]
        self.assertFalse(rows[0]["topic"].endswith(self.cfg["suffix"]))   # lesson 1 is about safety rules
        self.assertTrue(all(r["topic"].endswith(self.cfg["suffix"]) for r in rows[1:]))

    def test_classes_with_fewer_lessons_than_plan(self):
        notes = {c["class"]: c for c in K.export("11", SEM, write=False)["classes"]}
        short = [c for c in notes.values() if c["uncovered"]]
        self.assertTrue(short)
        self.assertTrue(all(c["lessons_in_term"] < c["plan_rows"] for c in short))

    def test_changed_template_refused(self):
        make_template(self.template, ["x", "y", "z"])
        r = K.export("11", SEM)
        self.assertFalse(r["written"])
        self.assertTrue(r["problems"])

    def test_too_long_topic_refused(self):
        with mock.patch.object(K, "settings", return_value=dict(self.cfg, topic_max=10)):
            r = K.export("11", SEM)
        self.assertFalse(r["written"])
        self.assertFalse(Path(r["file"]).exists())

    def test_dry_run_without_template_notes_it(self):
        self.template.unlink()
        r = K.export("11", SEM, write=False)
        self.assertFalse(r["written"])
        self.assertEqual(r["problems"], [])
        self.assertTrue(r["rows"])
        self.assertEqual(len(r["notes"]), 1)
        with self.assertRaises(SystemExit):
            K.export("11", SEM)

    def test_dry_run_without_root_notes_it(self):
        with mock.patch.object(ST, "find_root", return_value=None):
            r = K.export("11", SEM, write=False)
            self.assertTrue(r["notes"])
            self.assertTrue(r["file"].endswith("mriia-plan-import_grade-11.xlsx"))
            with self.assertRaises(SystemExit):
                K.export("11", SEM)


if __name__ == "__main__":
    unittest.main()
