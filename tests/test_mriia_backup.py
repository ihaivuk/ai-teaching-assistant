"""Tests for scripts/mriia_backup.py on temporary folders (fake exports, no student data)."""
import contextlib
import io
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from openpyxl import Workbook

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _data  # noqa: E402,F401  (examples/data before the scripts are imported)
import mriia_backup as B  # noqa: E402
from lib import config as LC  # noqa: E402

CLS = "5-\u0412"
OTHER = "9-\u0411"
FM = {"mriia_backup_dir": "backups/mriia/{semester}/{date}", "mriia_backup_file": "journal_{class}.xlsx"}
CLASSES = {
    CLS: {"group": "1", "mriia_epy_id": "10007", "mriia_class_id": "507"},
    OTHER: {"group": "2", "mriia_epy_id": "10011", "mriia_class_id": "511"},
    "3-\u0410": {"group": "1", "mriia_epy_id": None, "mriia_class_id": None},
}
DAY = "2026-11-24"
SHEETS = ["attendance", "grades", "planning"]
EXPORT = ("{class}, {subject}, group {group}.xlsx", SHEETS, "informatics")


def name(cls=CLS):
    return f"{cls}, informatics, group {CLASSES[cls]['group']}.xlsx"


def export(path, sheets=SHEETS, rows=3):
    wb = Workbook()
    wb.remove(wb.active)
    for title in sheets:
        ws = wb.create_sheet(title)
        ws.append(["title"])
        for i in range(rows - 1):
            ws.append([i + 1, "student", 10])
    wb.save(path)


class TakeCommand(unittest.TestCase):
    """The command line of take: one JSON line on stdout, then a copy of the records outside iCloud."""

    def run_main(self, **take):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(sys, "argv", ["x", "take", CLS, "--since", "1"]), mock.patch.object(B, "take", **take), \
                mock.patch.object(B.backup_lessons, "backup", return_value=[Path("/x/records_1.zip")]) as copy, \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                B.main()
                code = 0
            except SystemExit as e:
                code = e.code
        return code, out.getvalue(), err.getvalue(), copy

    def test_copy_after_take(self):
        code, out, err, copy = self.run_main(return_value={"class": CLS})
        self.assertEqual((code, json.loads(out)), (0, {"class": CLS}))
        self.assertIn("records_1.zip", err)
        copy.assert_called_once_with(only=["records"])

    def test_no_copy_while_waiting(self):
        code, out, _, copy = self.run_main(side_effect=B.Wait("nothing new"))
        self.assertEqual(code, 2)
        self.assertTrue(out.startswith("WAIT"))
        copy.assert_not_called()


class Backup(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name, "root")
        self.down = Path(self.tmp.name, "Downloads")
        self.root.mkdir()
        self.down.mkdir()
        self.since = int(time.time()) - 10
        patches = [mock.patch.object(B, "settings", lambda: (self.root, FM, self.down)),
                   mock.patch.object(LC, "teacher_config", lambda: (CLASSES, {})),
                   mock.patch.object(B, "export_settings", lambda: EXPORT)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def tearDown(self):
        self.tmp.cleanup()

    def target(self):
        return self.root / "backups/mriia/2026-27-s1" / DAY

    def test_plan_lists_classes_with_ids(self):
        out = B.plan(day=DAY, now=123)
        self.assertEqual([c["class"] for c in out["classes"]], [CLS, OTHER])
        self.assertEqual(out["skipped"], ["3-\u0410"])
        self.assertEqual(out["since"], 123)
        self.assertTrue(out["classes"][0]["url"].endswith("educationalPlanYearID=10007&classId=507"))
        self.assertEqual(out["classes"][0]["file"], f"journal_{CLS}.xlsx")
        self.assertEqual(out["classes"][0]["export"], name())
        self.assertEqual(Path(out["folder"]), self.target())

    def test_plan_unknown_class(self):
        with self.assertRaises(SystemExit):
            B.plan(["7-A"], day=DAY)

    def test_take_moves_export_and_records_it(self):
        export(self.down / name())
        rec = B.take(CLS, self.since, day=DAY)
        dest = self.target() / f"journal_{CLS}.xlsx"
        self.assertTrue(dest.exists())
        self.assertFalse((self.down / name()).exists())
        self.assertEqual(rec["sheets"], [[t, 3] for t in SHEETS])
        self.assertFalse(rec["replaced"])
        index = json.loads((self.target() / "backup.json").read_text(encoding="utf-8"))
        self.assertEqual(index[CLS]["source"], name())
        self.assertNotIn("student", json.dumps(index))

    def test_take_replaces_copy_of_same_day(self):
        export(self.down / name())
        B.take(CLS, self.since, day=DAY)
        export(self.down / name())
        self.assertTrue(B.take(CLS, self.since, day=DAY)["replaced"])

    def test_old_files_are_ignored(self):
        old = self.down / name()
        export(old)
        os.utime(old, (self.since - 3600, self.since - 3600))
        with self.assertRaises(B.Wait):
            B.take(CLS, self.since, day=DAY)

    def test_download_in_progress_waits(self):
        (self.down / "Export.xlsx.crdownload").write_bytes(b"x")
        with self.assertRaises(B.Wait):
            B.take(CLS, self.since, day=DAY)

    def test_zip_is_refused(self):
        (self.down / "journals.zip").write_bytes(b"PK")
        with self.assertRaises(SystemExit):
            B.take(CLS, self.since, day=DAY)
        self.assertTrue((self.down / "journals.zip").exists())

    def test_two_new_files_are_refused(self):
        export(self.down / "a.xlsx")
        export(self.down / "b.xlsx")
        with self.assertRaises(SystemExit):
            B.take(CLS, self.since, day=DAY)

    def test_other_class_is_refused(self):
        export(self.down / name(OTHER))
        with self.assertRaises(SystemExit):
            B.take(CLS, self.since, day=DAY)
        self.assertTrue((self.down / name(OTHER)).exists())
        self.assertFalse(self.target().exists())

    def test_missing_or_empty_sheet_is_refused(self):
        export(self.down / name(), sheets=SHEETS[1:])
        with self.assertRaises(SystemExit):
            B.take(CLS, self.since, day=DAY)
        (self.down / name()).unlink()
        export(self.down / name(), rows=1)
        with self.assertRaises(SystemExit):
            B.take(CLS, self.since, day=DAY)
        self.assertFalse(self.target().exists())

    def test_broken_file_is_refused(self):
        (self.down / name()).write_bytes(b"not a workbook")
        with self.assertRaises(SystemExit):
            B.take(CLS, self.since, day=DAY)
        self.assertTrue((self.down / name()).exists())

    def test_status_shows_today_and_latest(self):
        export(self.down / name())
        B.take(CLS, self.since, day="2026-11-20")
        s = B.status(day=DAY)
        rows = {c["class"]: c for c in s["classes"]}
        self.assertEqual(rows[CLS], {"class": CLS, "today": False, "latest": "2026-11-20"})
        self.assertIsNone(rows[OTHER]["latest"])



class Prune(unittest.TestCase):
    """Backups of 2025-26 (finished) and 2026-27 (current school year)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name, "root")
        self.trash = Path(self.tmp.name, "Trash")
        self.trash.mkdir()
        self.base = self.root / "backups/mriia"
        layout = {
            "2025-26-s1": {"2025-10-01": [CLS, OTHER], "2025-11-01": [CLS, OTHER], "2025-12-20": [CLS]},
            "2025-26-s2": {"2026-03-01": [CLS]},
            "2026-27-s1": {"2026-10-01": [CLS], "2026-11-01": [CLS]},
        }
        for sem, days in layout.items():
            for day, classes in days.items():
                d = self.base / sem / day
                d.mkdir(parents=True)
                index = {}
                for c in classes:
                    (d / f"journal_{c}.xlsx").write_bytes(b"x")
                    index[c] = {"class": c, "file": f"journal_{c}.xlsx"}
                (d / "backup.json").write_text(json.dumps(index), encoding="utf-8")
        patches = [mock.patch.object(B, "settings", lambda: (self.root, FM, None)),
                   mock.patch.object(B.L, "semester_for", lambda day=None: "2026-27-s1")]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def tearDown(self):
        self.tmp.cleanup()

    def test_plan_keeps_newest_copy_of_each_class(self):
        plan = {s["semester"]: s for s in B.prune_plan()}
        self.assertEqual(sorted(plan), ["2025-26-s1", "2025-26-s2"])
        s1 = plan["2025-26-s1"]
        self.assertEqual(s1["keep"], [["2025-11-01", f"journal_{OTHER}.xlsx"], ["2025-12-20", f"journal_{CLS}.xlsx"]])
        self.assertEqual(s1["remove"], [["2025-10-01", f"journal_{CLS}.xlsx"], ["2025-10-01", f"journal_{OTHER}.xlsx"],
                                        ["2025-11-01", f"journal_{CLS}.xlsx"]])
        self.assertEqual(s1["empty"], ["2025-10-01"])
        self.assertEqual(plan["2025-26-s2"]["remove"], [])

    def test_plan_moves_nothing(self):
        B.prune_plan()
        self.assertEqual(list(self.trash.iterdir()), [])
        self.assertTrue((self.base / "2025-26-s1/2025-10-01").exists())

    def test_prune_moves_old_copies_to_trash(self):
        B.prune(trash=self.trash)
        s1 = self.base / "2025-26-s1"
        self.assertEqual(sorted(p.name for p in s1.iterdir()), ["2025-11-01", "2025-12-20"])
        self.assertEqual(sorted(p.name for p in (s1 / "2025-11-01").iterdir()), ["backup.json", f"journal_{OTHER}.xlsx"])
        index = json.loads((s1 / "2025-11-01/backup.json").read_text(encoding="utf-8"))
        self.assertEqual(list(index), [OTHER])
        self.assertEqual(sorted(p.name for p in self.trash.iterdir()),
                         ["mriia-backup_2025-26-s1_2025-10-01", f"mriia-backup_2025-26-s1_2025-11-01_journal_{CLS}.xlsx"])
        self.assertEqual(len(list((self.base / "2026-27-s1").iterdir())), 2)
        self.assertEqual(B.prune_plan()[0]["remove"], [])

    def test_no_trash_no_move(self):
        with self.assertRaises(SystemExit):
            B.prune(trash=Path(self.tmp.name, "missing"))
        self.assertTrue((self.base / "2025-26-s1/2025-10-01").exists())


if __name__ == "__main__":
    unittest.main()
