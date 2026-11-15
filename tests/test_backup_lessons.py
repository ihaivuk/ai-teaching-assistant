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
        self.keep = 3
        self.patch = mock.patch.object(B, "settings", lambda: (self.root, ["lessons", "logs"], self.target, self.keep))
        self.patch.start()
        self.clock = datetime(2026, 11, 15, 10, 0, 0)

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def run_backup(self, **kw):
        self.clock += timedelta(minutes=1)
        with redirect_stdout(io.StringIO()) as out:
            path = B.backup(now=self.clock, **kw)
        self.output = out.getvalue()
        return path

    def test_first_copy_holds_lessons_and_logs_only(self):
        out = self.run_backup()
        names = zipfile.ZipFile(out).namelist()
        self.assertEqual(sorted(names), ["backup.json", "lessons/a/lesson.md", "logs/log.md"])
        self.assertEqual(json.loads(zipfile.ZipFile(out).read("backup.json"))["files"], 2)

    def test_no_changes_no_copy(self):
        self.run_backup()
        self.assertIsNone(self.run_backup())
        self.assertIsNotNone(self.run_backup(force=True))

    def test_change_makes_a_copy(self):
        self.run_backup()
        f = self.root / "lessons/a/lesson.md"
        f.write_text("changed", encoding="utf-8")
        os.utime(f, (time.time() + 5, time.time() + 5))
        self.assertIsNotNone(self.run_backup())
        self.assertEqual(len(B.copies(self.target)), 2)

    def test_keeps_newest(self):
        for _ in range(5):
            self.run_backup(force=True)
        kept = B.copies(self.target)
        self.assertEqual(len(kept), self.keep)
        self.assertTrue(kept[-1].name.endswith("100500.zip"))

    def test_icloud_placeholders_reported_not_copied(self):
        (self.root / "lessons/a/.slides.pptx.icloud").write_text("stub", encoding="utf-8")
        out = self.run_backup()
        self.assertNotIn("lessons/a/.slides.pptx.icloud", zipfile.ZipFile(out).namelist())
        self.assertIn("1 file(s) are only in iCloud", self.output)


if __name__ == "__main__":
    unittest.main()
