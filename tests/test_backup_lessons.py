"""Tests for scripts/backup_lessons.py on temporary folders."""
import io
import json
import os
import sys
import tempfile
import time
import unittest
import zipfile
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _data  # noqa: E402,F401  (examples/data before the scripts are imported)
import backup_lessons as B  # noqa: E402
from lib import storage as ST  # noqa: E402


class Backup(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name, "root")
        self.target = Path(self.tmp.name, "backups")
        (self.root / "lessons/a").mkdir(parents=True)
        (self.root / "logs").mkdir()
        (self.root / "materials").mkdir()
        (self.root / "lessons/a/lesson.md").write_text("x", encoding="utf-8")
        (self.root / "logs/log.md").write_text("y", encoding="utf-8")
        (self.root / "materials/book.pdf").write_text("big", encoding="utf-8")
        (self.root / "lessons/.DS_Store").write_text("", encoding="utf-8")
        self.keep = {"all_days": 2, "days": 5, "minutes": 60}
        self.sets = {"lessons": ["lessons", "logs"]}
        self.patch = mock.patch.object(B, "settings", lambda: (self.root, self.sets, self.target, self.keep))
        self.patch.start()
        self.clock = datetime(2026, 11, 15, 10, 0, 0)

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def run_backup(self, **kw):
        self.clock += timedelta(minutes=1)
        with redirect_stdout(io.StringIO()) as out:
            made = B.backup(now=self.clock, **kw)
        self.output = out.getvalue()
        self.assertLessEqual(len(made), 1)
        return made[0] if made else None

    def test_first_copy_holds_lessons_and_logs_only(self):
        out = self.run_backup()
        names = zipfile.ZipFile(out).namelist()
        self.assertEqual(sorted(names), ["backup.json", "lessons/a/lesson.md", "logs/log.md"])
        self.assertEqual(json.loads(zipfile.ZipFile(out).read("backup.json"))["files"], 2)

    def test_folders_of_the_sets(self):
        self.patch.stop()
        try:
            with mock.patch.object(ST, "find_root", lambda fm=None: self.root):
                sets = B.settings()[1]
            self.assertEqual(sets, {"records": ["logs", "individual-tests", "family-tests", "students", "grades", "staff", "mriia-check", "backups"],
                                    "lessons": ["lessons"]})
            # every top folder of storage.md is copied or left out on purpose
            tops = {v.split("/")[0] for k, v in ST.storage()[0].items() if k.endswith("_dir") and k != "backup_dir"}
            self.assertEqual(tops - {f for folders in sets.values() for f in folders}, {"materials", "mriia-plan-import", "reports"})
        finally:
            self.patch.start()

    def two_sets(self):
        self.sets.clear()
        self.sets.update(records=["logs"], lessons=["lessons"])

    def test_only_the_changed_set_is_copied(self):
        self.two_sets()
        self.assertEqual([p.name.split("_")[0] for p in B.backup(now=self.clock)], ["records", "lessons"])
        f = self.root / "logs/log.md"
        f.write_text("another line", encoding="utf-8")
        later = self.clock + timedelta(hours=1)
        made = B.backup(now=later)
        self.assertEqual([p.name for p in made], ["records_2026-11-15_110000.zip"])
        self.assertEqual(sorted(zipfile.ZipFile(made[0]).namelist()), ["backup.json", "logs/log.md"])
        self.assertEqual((len(B.copies(self.target, "records")), len(B.copies(self.target))), (2, 1))

    def test_one_set_on_request(self):
        self.two_sets()
        self.assertEqual([p.name.split("_")[0] for p in B.backup(now=self.clock, only=["records"])], ["records"])

    def test_old_copies_of_a_set_do_not_touch_the_other(self):
        self.two_sets()
        B.backup(now=datetime(2026, 1, 1, 10))
        B.backup(now=self.clock, only=["records"], force=True)
        self.assertEqual([len(B.copies(self.target, n)) for n in ("records", "lessons")], [1, 1])

    def test_copy_is_readable_by_the_owner_only(self):
        self.assertEqual(self.run_backup().stat().st_mode & 0o777, 0o600)

    def test_empty_folders_never_replace_a_good_copy(self):
        good = self.run_backup()
        self.sets["lessons"] = ["gone"]
        self.assertIsNone(self.run_backup(force=True))
        self.assertIn("no files", self.output)
        self.assertEqual(B.copies(self.target), [good])

    def test_made_up_files_of_the_examples_are_not_copied(self):
        with mock.patch.object(B.L, "REPO", self.root.parent):
            self.assertIsNone(self.run_backup(force=True))
        self.assertFalse(self.target.exists())

    def test_after_work_never_stops_the_caller(self):
        for error in (OSError("disk full"), SystemExit("Root folder not found")):
            with mock.patch.object(B, "backup", side_effect=error), redirect_stdout(io.StringIO()) as out:
                B.after_work()
            self.assertIn("backup: not made", out.getvalue())

    def test_no_changes_no_copy(self):
        self.run_backup()
        self.assertIsNone(self.run_backup())
        self.assertIsNotNone(self.run_backup(force=True))

    def test_change_makes_a_copy(self):
        self.run_backup()
        f = self.root / "lessons/a/lesson.md"
        f.write_text("changed", encoding="utf-8")
        os.utime(f, (time.time() + 5, time.time() + 5))
        self.clock += timedelta(hours=1)
        self.assertIsNotNone(self.run_backup())
        self.assertEqual(len(B.copies(self.target)), 2)

    def test_copies_in_a_row_leave_the_newest_of_the_hour(self):
        f = self.root / "lessons/a/lesson.md"
        for hour in (14, 17):   # lessons recorded one after another
            self.clock = datetime(2026, 11, 15, hour, 29)
            for n in range(5):
                f.write_text(f"{hour} {'x' * n}", encoding="utf-8")
                self.assertIsNotNone(self.run_backup())
        kept = B.copies(self.target)
        self.assertEqual([p.name for p in kept], ["lessons_2026-11-15_143400.zip", "lessons_2026-11-15_173400.zip"])
        self.assertEqual([zipfile.ZipFile(p).read("lessons/a/lesson.md") for p in kept], [b"14 xxxx", b"17 xxxx"])   # the last state

    def test_same_hour_of_another_day_stays(self):
        for day in (14, 15):
            self.clock = datetime(2026, 11, day, 10)
            self.run_backup(force=True)
        self.assertEqual(len(B.copies(self.target)), 2)

    def test_older_days_keep_their_newest_copy_then_none(self):
        start = datetime(2026, 11, 15)
        for day in range(8):   # three copies a day for 8 days
            for hour in (9, 12, 15):
                self.clock = start + timedelta(days=day, hours=hour) - timedelta(minutes=1)
                self.run_backup(force=True)
        names = [p.name for p in B.copies(self.target)]
        days = [n[len("lessons_"):len("lessons_") + 10] for n in names]
        # today and yesterday: the newest of each hour; 2..4 days back: the newest of the day; older: none
        self.assertEqual(days.count("2026-11-22"), 3)
        self.assertEqual(days.count("2026-11-21"), 3)
        for d in ("2026-11-20", "2026-11-19", "2026-11-18"):
            self.assertEqual(days.count(d), 1, d)
        self.assertIn("lessons_2026-11-20_150000.zip", names)
        self.assertFalse(any(d < "2026-11-18" for d in days))

    def test_newest_copy_always_stays(self):
        old = self.target / "lessons_2025-01-01_100000.zip"
        self.target.mkdir()
        zipfile.ZipFile(old, "w").writestr("backup.json", json.dumps({"fingerprint": "x"}))
        self.assertEqual(B.to_remove([old], self.clock, self.keep), [])

    def test_broken_newest_copy_is_skipped(self):
        first = self.run_backup()
        broken = self.target / "lessons_2026-11-15_235959.zip"
        broken.write_bytes(b"not a zip")
        self.assertEqual(B.copies(self.target)[-1], broken)
        self.assertIsNone(self.run_backup())   # the fingerprint of the readable copy is the same
        self.assertIn("cannot be read", self.output)
        self.assertTrue(first.exists())

    def test_half_written_copy_is_never_listed(self):
        self.target.mkdir()
        stale = self.target / ".lessons_2026-11-15_090000.zip.part"
        stale.write_bytes(b"half")
        out = self.run_backup()
        self.assertEqual(B.copies(self.target), [out])
        self.assertFalse(stale.exists())
        with mock.patch.object(B.zipfile.ZipFile, "writestr", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                self.run_backup(force=True)
        self.assertEqual(B.copies(self.target), [out])
        self.assertEqual(list(self.target.glob("*.part")), [])

    def test_dataless_files_reported_not_copied(self):
        real = ST.is_dataless
        with mock.patch.object(ST, "is_dataless", lambda p: p.name == "lesson.md" or real(p)):
            out = self.run_backup()
        self.assertNotIn("lessons/a/lesson.md", zipfile.ZipFile(out).namelist())
        self.assertIn("1 file(s) are only in iCloud", self.output)

    def test_icloud_placeholders_reported_not_copied(self):
        (self.root / "lessons/a/.slides.pptx.icloud").write_text("stub", encoding="utf-8")
        out = self.run_backup()
        self.assertNotIn("lessons/a/.slides.pptx.icloud", zipfile.ZipFile(out).namelist())
        self.assertIn("1 file(s) are only in iCloud", self.output)


if __name__ == "__main__":
    unittest.main()
