"""Tests for scripts/drive_sync.py on temporary folders."""
import io
import os
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _data  # noqa: E402,F401  (examples/data before the scripts are imported)
import drive_sync as D  # noqa: E402
from lib import drive as DR  # noqa: E402
from lib import storage as ST  # noqa: E402

T0 = 1_790_000_000.0
SKIP = [".DS_Store", "~$*", ".~lock.*"]


def put(path, text="x", mtime=T0):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    os.utime(path, (mtime, mtime))
    return path


class Compare(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.src = put(self.dir / "src.docx", "abc")
        self.dst = self.dir / "dst.docx"

    def tearDown(self):
        self.tmp.cleanup()

    def test_new(self):
        self.assertEqual(DR.compare(self.src, self.dst), "new")

    def test_same_size_and_time(self):
        put(self.dst, "abc", T0 + 1)
        self.assertEqual(DR.compare(self.src, self.dst), "same")

    def test_newer_in_icloud_is_updated(self):
        put(self.dst, "ab", T0 - 3600)
        self.assertEqual(DR.compare(self.src, self.dst), "updated")

    def test_newer_on_drive_is_conflict(self):
        put(self.dst, "abc", T0 + 3600)
        self.assertEqual(DR.compare(self.src, self.dst), "conflict")

    def test_same_time_other_size_is_conflict(self):
        put(self.dst, "abcdef", T0)
        self.assertEqual(DR.compare(self.src, self.dst), "conflict")


class Folder(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.src = Path(self.tmp.name, "icloud/day/slot1_grade-05")
        self.dst = Path(self.tmp.name, "drive/day/slot1_grade-05")
        put(self.src / "class/a.pptx")
        put(self.src / "teacher/b.docx")
        put(self.src / ".DS_Store")
        put(self.src / "class/~$a.pptx")
        put(self.src / "class/.c.docx.icloud")

    def tearDown(self):
        self.tmp.cleanup()

    def states(self):
        return {str(i["dst"].relative_to(self.dst)): i["state"] for i in DR.plan_folder(self.src, self.dst, SKIP)}

    def test_first_copy(self):
        self.assertEqual(self.states(), {"class/a.pptx": "new", "teacher/b.docx": "new", "class/c.docx": "cloud"})

    def test_apply_copies_with_times_and_skips_junk(self):
        DR.apply(DR.plan_folder(self.src, self.dst, SKIP))
        self.assertEqual(sorted(str(p.relative_to(self.dst)) for p in self.dst.rglob("*") if p.is_file()),
                         ["class/a.pptx", "teacher/b.docx"])
        self.assertAlmostEqual((self.dst / "class/a.pptx").stat().st_mtime, T0, delta=1)
        self.assertEqual(self.states(), {"class/a.pptx": "same", "teacher/b.docx": "same", "class/c.docx": "cloud"})

    def test_dataless_file_is_cloud_and_not_copied(self):
        with mock.patch.object(ST, "is_dataless", lambda p: p.name == "b.docx"):
            items = DR.plan_folder(self.src, self.dst, SKIP)
            DR.apply(items)
        self.assertEqual({str(i["dst"].relative_to(self.dst)): i["state"] for i in items},
                         {"class/a.pptx": "new", "teacher/b.docx": "cloud", "class/c.docx": "cloud"})
        self.assertFalse((self.dst / "teacher/b.docx").exists())

    def test_drive_edit_is_kept(self):
        DR.apply(DR.plan_folder(self.src, self.dst, SKIP))
        put(self.dst / "teacher/b.docx", "edited in class", T0 + 600)
        items = DR.plan_folder(self.src, self.dst, SKIP)
        DR.apply(items)
        self.assertEqual(self.states()["teacher/b.docx"], "conflict")
        self.assertEqual((self.dst / "teacher/b.docx").read_text(encoding="utf-8"), "edited in class")

    def test_icloud_change_updates_copy(self):
        DR.apply(DR.plan_folder(self.src, self.dst, SKIP))
        put(self.src / "class/a.pptx", "v2", T0 + 600)
        self.assertEqual(self.states()["class/a.pptx"], "updated")
        DR.apply(DR.plan_folder(self.src, self.dst, SKIP))
        self.assertEqual((self.dst / "class/a.pptx").read_text(encoding="utf-8"), "v2")

    def test_file_only_on_drive_is_reported_not_deleted(self):
        DR.apply(DR.plan_folder(self.src, self.dst, SKIP))
        put(self.dst / "class/old_name.pptx")
        put(self.dst / ".DS_Store")
        self.assertEqual(self.states()["class/old_name.pptx"], "extra")
        self.assertNotIn(".DS_Store", self.states())
        DR.apply(DR.plan_folder(self.src, self.dst, SKIP))
        self.assertTrue((self.dst / "class/old_name.pptx").exists())


class Run(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name, "icloud")
        self.drive = Path(self.tmp.name, "drive/copies")
        day = self.root / "lessons/s1/days/2026-11-23"
        put(day / "00_day_note.docx")
        self.ready, self.other = day / "slot1_grade-05", day / "slot2_grade-09"
        put(self.ready / "class/a.pptx")
        put(self.other / "class/b.pptx")
        put(self.root / "lessons/s1/base/grade-05/lesson-01/test/results.xlsx")

        def entry(folder, state):
            return {"dir": str(folder), "exists": True, "state": state,
                    "day_files": {"day_note": str(day / "00_day_note.docx")}}
        self.entries = {"2026-11-23": [entry(self.ready, "ready"), entry(self.other, "incomplete")]}
        self.patch = mock.patch.object(D.PD, "status", lambda d: self.entries.get(d, []))
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def run_sync(self, *args, **kw):
        with redirect_stdout(io.StringIO()) as out:
            totals = D.run(*args, drive=self.drive, root=self.root, **kw)
        return totals, out.getvalue()

    def copied(self):
        return sorted(str(p.relative_to(self.drive)) for p in self.drive.rglob("*") if p.is_file())

    def test_ready_lessons_day_note_and_readme(self):
        totals, out = self.run_sync("2026-11-22", "2026-11-24")
        self.assertEqual(totals, {"new": 2})
        _, readme = DR.settings()
        self.assertEqual(self.copied(), sorted([DR.settings()[0]["readme"], "lessons/s1/days/2026-11-23/00_day_note.docx",
                                                "lessons/s1/days/2026-11-23/slot1_grade-05/class/a.pptx"]))
        self.assertIn("skipped: state incomplete", out)
        self.assertTrue(readme.strip())

    def test_any_state(self):
        totals, _ = self.run_sync("2026-11-23", "2026-11-23", any_state=True)
        self.assertEqual(totals, {"new": 3})

    def test_test_documents_of_a_pack_that_is_not_ready(self):
        docs = {"test_links": self.other / "test/links.docx", "test_board": self.other / "class/board.pdf"}
        put(docs["test_links"])
        self.entries["2026-11-23"][1]["files"] = {k: str(p) for k, p in docs.items()}   # the board file is not made
        totals, out = self.run_sync("2026-11-23", "2026-11-23")
        self.assertEqual(totals, {"new": 3})
        self.assertEqual([p for p in self.copied() if "slot2" in p], [str(docs["test_links"].relative_to(self.root))])
        self.assertIn("slot2_grade-09 (test documents): new 1", out)

    def test_track_folder_without_base_material_and_tests(self):
        folder = self.root / "lessons/s1/patronage/grade-07/lesson-01"
        for name in ("00_day_note.docx", "00_teacher_note.docx", "class/c.pptx", "lesson.md", "sources.md", "pack.md",
                     "test/test.json", "test-unit-1/results.xlsx"):
            put(folder / name)
        self.entries["2026-11-24"] = [{"dir": str(folder), "base_dir": str(folder), "exists": True, "state": "ready",
                                       "day_files": {"day_note": str(folder / "00_day_note.docx")}}]
        totals, out = self.run_sync("2026-11-24", "2026-11-24")
        self.assertEqual(totals, {"new": 3})
        self.assertEqual([p for p in self.copied() if "patronage" in p],
                         ["lessons/s1/patronage/grade-07/lesson-01/" + n for n in ("00_day_note.docx", "00_teacher_note.docx", "class/c.pptx")])
        self.assertNotIn("24/00_day_note", out)  # the day note is copied once, inside the folder
        self.entries["2026-11-24"][0]["state"] = "incomplete"
        self.assertEqual(self.run_sync("2026-11-24", "2026-11-24")[0], {})

    def test_evacuation_lists_of_the_semester(self):
        sem = D.L.semester_for(D.L.date("2026-11-23"))
        folder = DR.evacuation_folder(self.root, sem)
        put(folder / "list_5-A.pdf")
        put(self.root / "students" / f"students_{sem}.md")          # the lists with names: never copied
        totals, out = self.run_sync("2026-11-23", "2026-11-23")
        self.assertEqual(totals, {"new": 3})
        self.assertIn(str(folder.relative_to(self.root) / "list_5-A.pdf"), self.copied())
        self.assertFalse(any(p.endswith(f"students_{sem}.md") for p in self.copied()))
        self.assertIn(f"evacuation lists {sem}: new 1", out)
        self.assertEqual(self.run_sync("2026-11-23", "2026-11-23")[0], {"same": 3})

    def test_days_of_a_term_without_schedule_are_skipped(self):
        sem = D.L.semester_for(D.L.date("2026-12-18"))
        self.assertEqual(D.semesters_of("2026-12-18", "2027-01-12"), [sem])
        self.assertEqual(D.semesters_of("2027-01-11", "2027-01-12"), [])  # not filed under the past semester
        put(DR.evacuation_folder(self.root, sem) / "list_5-A.pdf")
        self.assertEqual(self.run_sync("2027-01-11", "2027-01-11")[0], {})

    def test_only_notes_and_board_files_of_the_tests(self):
        sem = D.L.semester_for(D.L.date("2026-11-23"))
        fm, artifacts = ST.storage()
        note, board = fm["test_note_file"], Path(artifacts["test_board"]["file"]).name
        one = self.root / "individual-tests" / sem / "grade-05/semester-2026-11-20_Lee_Ann"
        family = self.root / "family-tests" / sem / "grade-09"
        for path in (one / note, one / board, one / "test.json", one / "responses.json", one / fm["test_key_file"],
                     one / fm["test_results_file"], family / note, family / "grading.json"):
            put(path)
        totals, out = self.run_sync("2026-11-23", "2026-11-23")
        self.assertEqual(totals, {"new": 5})   # the pack (2) and three documents of the tests
        self.assertEqual(sorted(p for p in self.copied() if "-tests/" in p),
                         sorted(str(p.relative_to(self.root)) for p in (one / note, one / board, family / note)))
        self.assertIn(f"test notes and board files {sem}: new 3", out)
        self.assertEqual(self.run_sync("2026-11-23", "2026-11-23")[0], {"same": 5})
        # right after a note is written; a folder renamed in iCloud: the old copy is reported, not deleted
        one.rename(one.with_name("semester-2026-11-20_Lee_Anna"))
        lines = DR.copy_test_docs(sem, self.drive, self.root)
        self.assertIn("extra 2, new 2, same 1", lines[0])
        self.assertEqual(sum("extra:" in x for x in lines), 2)

    def test_dry_run_writes_nothing(self):
        totals, _ = self.run_sync("2026-11-23", "2026-11-23", dry_run=True)
        self.assertEqual(totals, {"new": 2})
        self.assertFalse(self.drive.exists())

    def test_second_run_is_all_same(self):
        self.run_sync("2026-11-23", "2026-11-23")
        totals, out = self.run_sync("2026-11-23", "2026-11-23")
        self.assertEqual(totals, {"same": 2})
        self.assertNotIn("read-me", out)

    def test_no_drive_does_nothing(self):
        with mock.patch.object(DR, "find_drive", lambda fm: None), redirect_stdout(io.StringIO()) as out:
            self.assertEqual(D.run("2026-11-23", "2026-11-23", root=self.root), {})
        self.assertIn("not found", out.getvalue())


class Settings(unittest.TestCase):
    def test_config(self):
        fm, readme = DR.settings()
        for key in ("parent_candidates", "folder", "readme", "skip"):
            self.assertIn(key, fm)
        self.assertTrue(readme.strip())

    def test_find_drive_uses_first_existing_parent(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(D.Path, "home", lambda: Path(tmp)):
            Path(tmp, "b/Teaching").mkdir(parents=True)
            fm = {"parent_candidates": ["a/Teaching", "b/Teaching"], "folder": "copies"}
            self.assertEqual(DR.find_drive(fm), Path(tmp, "b/Teaching/copies"))
            self.assertIsNone(DR.find_drive({"parent_candidates": ["a/Teaching"], "folder": "copies"}))

    def test_examples_drive_stays_inside_the_repository(self):
        self.assertEqual(DR.find_drive(DR.settings()[0]), D.L.REPO / "examples/drive/ai-teaching-assistant-classroom")


class Readme(unittest.TestCase):
    TEXT = "# Title\n\n## Part\n\nOne line\nand more.\n\n- first & second\n- <third>\n"

    def test_markup(self):
        self.assertEqual(DR.docx_paragraphs(self.TEXT), [
            ("title", "Title"), ("heading", "Part"), ("para", "One line and more."),
            ("item", "first & second"), ("item", "<third>")])

    def test_docx_is_word_file_and_stable(self):
        data = DR.readme_docx(self.TEXT)
        self.assertEqual(data, DR.readme_docx(self.TEXT))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "r.docx")
            path.write_bytes(data)
            z = zipfile.ZipFile(path)
            self.assertIn("[Content_Types].xml", z.namelist())
            xml = z.read("word/document.xml").decode("utf-8")
        self.assertIn("first &amp; second", xml)
        self.assertIn("&lt;third&gt;", xml)

    def test_write_readme_txt_and_docx(self):
        with tempfile.TemporaryDirectory() as tmp:
            drive = Path(tmp, "copies")
            self.assertTrue(DR.write_readme(drive, {"readme": "R.txt"}, "plain"))
            self.assertEqual((drive / "R.txt").read_text(encoding="utf-8"), "plain")
            self.assertTrue(DR.write_readme(drive, {"readme": "R.docx"}, self.TEXT))
            self.assertFalse(DR.write_readme(drive, {"readme": "R.docx"}, self.TEXT))
            self.assertTrue(DR.write_readme(drive, {"readme": "R.docx"}, self.TEXT + "\nMore."))


if __name__ == "__main__":
    unittest.main()
