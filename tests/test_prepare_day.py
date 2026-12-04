"""Tests for scripts/prepare_day.py: states of a day folder, hashes in pack.md, copies."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _data  # noqa: E402,F401  (examples/data before the scripts are imported)
import lessons as L  # noqa: E402
import prepare_day as PD  # noqa: E402
import profiles as P  # noqa: E402

A, B, V, G = "\u0410", "\u0411", "\u0412", "\u0413"  # class letters
SEM = "2026-27-s1"
LESSON = """---
grade: 5
lesson: 9
topic: "Topic"
status: draft
revision: 1
data_commit: abc1234
updated: 2026-11-01
---

# Lesson 9

## Content
Text of the lesson.
"""


class Pack(unittest.TestCase):
    """Lesson 9 of grade 5 (04.11 5-G, 05.11 5-V, 06.11 5-A) in a temporary root folder."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        Path(self.tmp.name, "exceptions").mkdir()
        self.patches = [mock.patch.dict(os.environ, {"ATA_LIB": self.tmp.name}),
                        mock.patch.object(L, "EXCEPTIONS", Path(self.tmp.name, "exceptions")),
                        mock.patch.object(PD.PC, "render_problems", return_value=[]),  # no LibreOffice in tests
                        mock.patch.object(PD.backup_lessons, "backup", return_value=None)]  # never write real backups
        for p in self.patches:
            p.start()
        self.lesson = Path(self.entry("2026-11-05")["base_files"]["lesson"])
        self.lesson.parent.mkdir(parents=True)
        self.lesson.write_text(LESSON, encoding="utf-8")

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def entry(self, day):
        return next(e for e in P.paths("5-" + V, 9, SEM)["days"] if e["date"] == day)

    def build(self, day):
        """Create the day folder with every expected artifact."""
        e = self.entry(day)
        Path(e["dir"]).mkdir(parents=True)
        for a in PD.expected_artifacts(e, PD.lesson_meta(e)):
            Path(e["files"][a]).parent.mkdir(parents=True, exist_ok=True)
            Path(e["files"][a]).write_text("x", encoding="utf-8")
        return self.entry(day)

    def state(self, day):
        state, _, missing, why = PD.state_of(self.entry(day))
        return state, why

    def edit_lesson(self, old, new):
        self.lesson.write_text(self.lesson.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")


class States(Pack):
    def test_build_then_record(self):
        self.assertEqual(self.state("2026-11-05"), ("build", []))
        e = self.build("2026-11-05")
        self.assertEqual(self.state("2026-11-05"), ("unrecorded", []))
        PD.record(e)
        self.assertEqual(self.state("2026-11-05"), ("ready", []))
        row = PD.read_rows(e["base_files"]["pack"])[0]
        self.assertRegex(row["lesson_hash"], r"^[0-9a-f]{12}$")
        self.assertRegex(row["settings_hash"], r"^[0-9a-f]{12}$")
        self.assertEqual((row["lesson_revision"], row["rendered"]), ("1", "yes"))

    def test_no_material(self):
        self.lesson.unlink()
        self.assertEqual(self.state("2026-11-05"), ("no_material", []))

    def test_incomplete(self):
        e = self.build("2026-11-05")
        Path(e["files"]["presentation"]).unlink()
        state, _, missing, _ = PD.state_of(self.entry("2026-11-05"))
        self.assertEqual((state, missing), ("incomplete", ["presentation"]))


class TrackReminder(unittest.TestCase):
    """The main day status names the tracks with lessons that day, without their packs."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()   # a root folder: none on a CI runner
        self.env = mock.patch.dict(os.environ, {"ATA_LIB": self.tmp.name})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_track_lessons_of_a_day(self):
        self.assertEqual(PD.track_lessons("2026-09-08"), {"patronage": [(["7-\u0411"], 1)]})
        self.assertEqual(PD.track_lessons("2026-09-01"), {})  # cancelled in the track
        self.assertIsNone(L.TRACK)
        self.assertNotIn("grade-07", " ".join(i["dir"] for i in PD.status("2026-09-08")))

    def test_nothing_inside_a_track(self):
        L.use_track("patronage")
        try:
            self.assertEqual(PD.track_lessons("2026-09-08"), {})
        finally:
            L.use_track(None)


class Tests(Pack):
    def grade5(self):
        return next(e for e in PD.status("2026-11-05") if e["grade"] == 5)

    def test_forms_of_the_lesson_listed(self):
        self.assertEqual(self.grade5()["tests"], [])
        folder = self.lesson.parent / "test-unit-2"
        folder.mkdir()
        (folder / "form.json").write_text('{"title": "T", "responderUri": "https://r", "editUri": "https://e"}', encoding="utf-8")
        (self.lesson.parent / "test").mkdir()  # a test without a form yet
        self.assertEqual(self.grade5()["tests"],
                         [{"folder": "test-unit-2", "title": "T", "responderUri": "https://r", "editUri": "https://e"}])


class LessonHash(Pack):
    def setUp(self):
        super().setUp()
        PD.record(self.build("2026-11-05"))

    def test_review_and_bookkeeping_fields_do_not_matter(self):
        self.edit_lesson("status: draft", "status: reviewed")
        self.edit_lesson("revision: 1", "revision: 7")
        self.edit_lesson("updated: 2026-11-01", "updated: 2026-11-15")
        self.edit_lesson("Text of the lesson.", "Text of the lesson.   ")
        self.assertEqual(self.state("2026-11-05"), ("ready", []))

    def test_content_change_is_stale(self):
        self.edit_lesson("Text of the lesson.", "New text.")
        self.assertEqual(self.state("2026-11-05"), ("stale", ["lesson"]))

    def test_front_matter_content_field_is_stale(self):
        self.edit_lesson('topic: "Topic"', 'topic: "Other"')
        self.assertEqual(self.state("2026-11-05"), ("stale", ["lesson"]))

    def test_record_accepts_the_change(self):
        self.edit_lesson("Text of the lesson.", "New text.")
        PD.record(self.entry("2026-11-05"))
        self.assertEqual(self.state("2026-11-05"), ("ready", []))


class SettingsHash(Pack):
    def setUp(self):
        super().setUp()
        PD.record(self.build("2026-11-05"))
        real = P.resolve
        self.changed = mock.patch.object(P, "resolve", side_effect=lambda who, *a: {**real(who, *a), "rules": {"x": []}})

    def test_settings_change_is_stale(self):
        with self.changed:
            self.assertEqual(self.state("2026-11-05"), ("stale", ["settings"]))

    def test_both_reasons(self):
        self.edit_lesson("Text of the lesson.", "New text.")
        with self.changed:
            self.assertEqual(self.state("2026-11-05"), ("stale", ["lesson", "settings"]))

    def test_settings_of_another_grade_do_not_matter(self):
        self.assertEqual(PD.settings_hash("5-" + A), PD.settings_hash("5-" + V))
        self.assertNotEqual(PD.settings_hash("5-" + V), PD.settings_hash("6-" + A))


class Rendered(Pack):
    def test_yes_when_every_document_opens(self):
        e = self.build("2026-11-05")
        PD.record(e)
        self.assertEqual(PD.read_rows(e["base_files"]["pack"])[0]["rendered"], "yes")

    def test_no_when_a_document_fails(self):
        e = self.build("2026-11-05")
        with mock.patch.object(PD.PC, "render_problems", return_value=["broken.docx"]), mock.patch("sys.stdout"):
            PD.record(e)
        self.assertEqual(PD.read_rows(e["base_files"]["pack"])[0]["rendered"], "no")

    def test_no_without_libreoffice(self):
        e = self.build("2026-11-05")
        with mock.patch.object(PD.PC, "render_problems", return_value=None), mock.patch("sys.stdout"):
            PD.record(e)
        self.assertEqual(PD.read_rows(e["base_files"]["pack"])[0]["rendered"], "no")

    def test_only_documents_are_rendered(self):
        e = self.build("2026-11-05")
        with mock.patch.object(PD.PC, "render_problems", return_value=[]) as rp:
            PD.record(e)
        self.assertTrue(rp.call_args[0][0])
        self.assertTrue(all(p.suffix in (".docx", ".pptx") for p in rp.call_args[0][0]))


class BackupAfterRecord(Pack):
    def test_record_makes_a_copy(self):
        with mock.patch.object(PD.backup_lessons, "backup", return_value=Path("/x/lessons_1.zip")) as b, mock.patch("sys.stdout"):
            PD.record(self.build("2026-11-05"))
        b.assert_called_once()

    def test_backup_failure_does_not_stop_record(self):
        e = self.build("2026-11-05")
        with mock.patch.object(PD.backup_lessons, "backup", side_effect=OSError("disk full")), mock.patch("sys.stdout"):
            PD.record(e)
        self.assertEqual(len(PD.read_rows(e["base_files"]["pack"])), 1)


class LegacyRows(Pack):
    """pack.md rows written before the hashes: compared by revision, settings unknown."""

    def write_legacy(self, revision):
        e = self.build("2026-11-05")
        Path(e["base_files"]["pack"]).write_text(
            "---\ngrade: 5\n---\n\n| date | slots | classes | folder | lesson_revision | rendered |\n"
            f"| --- | --- | --- | --- | --- | --- |\n| 2026-11-05 | 3 | 5-{V} | slot3_grade-05 | {revision} | yes |\n",
            encoding="utf-8")

    def test_same_revision_is_ready(self):
        self.write_legacy("1")
        self.edit_lesson("Text of the lesson.", "New text.")
        self.assertEqual(self.state("2026-11-05"), ("ready", []))

    def test_other_revision_is_stale(self):
        self.write_legacy("0")
        self.assertEqual(self.state("2026-11-05"), ("stale", ["lesson"]))

    def test_rewrite_keeps_legacy_row(self):
        self.write_legacy("1")
        PD.record(self.build("2026-11-04"))
        rows = {r["date"]: r for r in PD.read_rows(self.entry("2026-11-04")["base_files"]["pack"])}
        self.assertEqual((rows["2026-11-05"]["lesson_revision"], rows["2026-11-05"].get("lesson_hash", "")), ("1", ""))
        self.assertTrue(rows["2026-11-04"]["lesson_hash"])


class Copies(Pack):
    def setUp(self):
        super().setUp()
        PD.record(self.build("2026-11-04"))

    def test_copy_takes_hashes_of_its_origin(self):
        self.assertEqual(self.state("2026-11-05"), ("copy", []))
        with mock.patch("sys.stdout"):
            done = PD.copy("2026-11-05")
        self.assertEqual(done, ["slot3_grade-05"])
        state, _, missing, _ = PD.state_of(self.entry("2026-11-05"))
        self.assertEqual((state, missing), ("incomplete", ["teacher_note"]))  # the note is made for each day
        self.write_note("2026-11-05")
        self.assertEqual(self.state("2026-11-05"), ("ready", []))
        rows = {r["date"]: r for r in PD.read_rows(self.entry("2026-11-05")["base_files"]["pack"])}
        for key in ("lesson_revision", "lesson_hash", "settings_hash"):
            self.assertEqual(rows["2026-11-05"][key], rows["2026-11-04"][key], key)

    def test_copy_makes_one_backup_at_the_end(self):
        with mock.patch.object(PD.backup_lessons, "backup", return_value=None) as b, \
                mock.patch.object(PD, "record", wraps=PD.record) as rec, mock.patch("sys.stdout"):
            PD.copy("2026-11-05")
        self.assertTrue(rec.call_args_list)
        self.assertTrue(all(c.kwargs.get("backup") is False for c in rec.call_args_list))
        b.assert_called_once()

    def test_nothing_to_copy_no_backup(self):
        with mock.patch.object(PD.backup_lessons, "backup", return_value=None) as b, mock.patch("sys.stdout"):
            PD.copy("2026-11-04")
        b.assert_not_called()

    def test_copy_of_an_outdated_origin_is_stale(self):
        self.edit_lesson("Text of the lesson.", "New text.")
        PD.copy("2026-11-05")
        self.write_note("2026-11-05")
        self.assertEqual(self.state("2026-11-05"), ("stale", ["lesson"]))

    def write_note(self, day):
        Path(self.entry(day)["files"]["teacher_note"]).write_text("x", encoding="utf-8")

    def test_teacher_note_is_not_copied(self):
        PD.copy("2026-11-05")
        self.assertFalse(Path(self.entry("2026-11-05")["files"]["teacher_note"]).exists())

    def test_print_file_is_not_copied(self):
        Path(self.entry("2026-11-04")["files"]["print_lesson"]).write_bytes(b"%PDF")
        PD.copy("2026-11-05")
        self.assertTrue(Path(self.entry("2026-11-05")["files"]["practice"]).exists())
        self.assertFalse(Path(self.entry("2026-11-05")["files"]["print_lesson"]).exists())


class HashFunction(unittest.TestCase):
    def hash_of(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "lesson.md")
            path.write_text(text, encoding="utf-8")
            return PD.lesson_hash(path)

    def test_no_front_matter(self):
        self.assertEqual(self.hash_of("# Title\nText\n"), self.hash_of("# Title\nText  \n\n"))

    def test_volatile_fields_only(self):
        self.assertEqual(self.hash_of("---\nstatus: a\n---\nX\n"), self.hash_of("---\nstatus: b\nupdated: c\n---\nX\n"))
        self.assertNotEqual(self.hash_of("---\nlesson_type: a\n---\nX\n"), self.hash_of("---\nlesson_type: b\n---\nX\n"))


if __name__ == "__main__":
    unittest.main()
