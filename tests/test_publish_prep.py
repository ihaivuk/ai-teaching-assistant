"""Tests for scripts/publish_prep.py: what may be published to Mriia, and what blocks it."""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _data  # noqa: E402,F401  (examples/data before the scripts are imported)
import prepare_day as PD  # noqa: E402
import publish_prep as PP  # noqa: E402
from lib import config as LC  # noqa: E402
from test_prepare_day import Pack  # noqa: E402

A, B, V, G = "\u0410", "\u0411", "\u0412", "\u0413"  # class letters
NOTES = "<!-- title: Safe internet -->\n<h3>Rules</h3>\n<p><strong>Password</strong> is secret.</p>\n"
HOMEWORK = "Write three rules. Draw a poster."


class Config(unittest.TestCase):
    def test_classes_and_rules(self):
        classes, rules = LC.teacher_config()
        self.assertEqual(len(classes), 14)
        self.assertEqual(classes["5-" + V]["mriia_epy_id"], "10007")
        self.assertEqual(rules["mriia_publish_confirmation"], "per_lesson")
        self.assertTrue(rules["publish_requires_status"])


class PublishArtifacts(unittest.TestCase):
    """Example profiles: grades 3-4 publish no presentation in 2026-27-s1 only."""

    def test_profiles(self):
        full = ["study_notes", "homework", "homework_file", "presentation"]
        self.assertEqual(PP.L.publish_artifacts(4, "2026-27-s1"), full[:3])
        self.assertEqual(PP.L.publish_artifacts(3, "2026-27-s2"), full)
        self.assertEqual(PP.L.publish_artifacts(9, "2026-27-s1"), full)


class Entries(Pack):
    """Lesson 9 of grade 5 on 09.11 (5-V, slot 3)."""

    def setUp(self):
        super().setUp()
        self.reviewed = LC.teacher_config()[1]["publish_requires_status"]
        self.edit_lesson("status: draft", f"status: {self.reviewed}")
        e = self.build("2026-11-05")
        self.files = e["files"]
        self.write("study_notes", NOTES)
        self.write("homework", HOMEWORK)
        Path(self.files["homework_file"]).unlink(missing_ok=True)
        PD.record(e)

    def write(self, artifact, text):
        Path(self.files[artifact]).write_text(text, encoding="utf-8")

    def entry(self, *a):
        if a:
            return super().entry(*a)
        got = PP.entries("2026-11-05", "5-" + V)
        self.assertEqual(len(got), 1)
        return got[0]

    def test_ready_and_reviewed(self):
        e = self.entry()
        self.assertEqual(e["blockers"], [])
        self.assertEqual((e["class"], e["slot"], e["lesson"], e["mriia_epy_id"]), ("5-" + V, 3, 9, "10007"))
        self.assertEqual(e["study_notes"]["title"], "Safe internet")
        self.assertEqual(e["study_notes"]["text_chars"], len("Rules\nPassword is secret."))
        self.assertEqual((e["homework"]["sentences"], e["homework"]["text"]), (2, HOMEWORK))
        self.assertIsNone(e["homework_file"])
        self.assertEqual(e["next_lesson"], "2026-11-12")

    def test_not_reviewed(self):
        self.edit_lesson(f"status: {self.reviewed}", "status: draft")
        self.assertEqual(self.entry()["blockers"], ["not_reviewed"])

    def test_no_review_rule(self):
        with mock.patch.object(LC, "teacher_config", return_value=(LC.teacher_config()[0], {})):
            self.assertIn("no_review_rule", self.entry()["blockers"])

    def test_stale_pack(self):
        self.edit_lesson("Text of the lesson.", "New text.")
        self.assertEqual(self.entry()["blockers"], ["pack_stale"])

    def test_notes_problems(self):
        self.write("study_notes", '<h3>No title</h3><div style="color:red">x</div>')
        self.assertEqual(self.entry()["blockers"], ["notes_no_title", "notes_markup"])
        self.write("study_notes", f"<!-- title: {'x' * 101} -->\n<p>x</p>")
        self.assertEqual(self.entry()["blockers"], ["notes_title_too_long"])

    def test_homework_too_long(self):
        self.write("homework", "One. Two. Three. Four.")
        self.assertEqual(self.entry()["blockers"], ["homework_too_long"])

    def test_homework_file(self):
        self.write("homework_file", "x" * 2048)
        self.assertEqual(self.entry()["homework_file"]["kb"], 2)

    def fields(self, **changes):
        """Grade 5 profile fields with changes; None removes a field."""
        f = dict(PP.L.profile_fields(5), **changes)
        return mock.patch.object(PP.L, "profile_fields", return_value={k: v for k, v in f.items() if v is not None})

    def test_lesson_files(self):
        self.write("presentation", "x" * 3072)
        e = self.entry()
        self.assertEqual([(f["artifact"], Path(f["path"]).name, f["kb"]) for f in e["lesson_files"]],
                         [("presentation", Path(self.files["presentation"]).name, 3)])
        self.assertEqual(e["not_published"], ["flashcards", "print_cards", "practice"])
        Path(self.files["presentation"]).unlink()
        self.assertEqual(self.entry()["lesson_files"], [])

    def test_profile_adds_a_lesson_file(self):
        with self.fields(publish_artifacts=["study_notes", "homework", "practice", "presentation"]):
            e = self.entry()
        self.assertEqual([f["artifact"] for f in e["lesson_files"]], ["practice", "presentation"])
        self.assertEqual(e["not_published"], ["flashcards", "print_cards"])

    def test_semester_list_wins(self):
        with self.fields(**{"publish_artifacts_2026-27-s1": ["study_notes", "homework"], "publish_artifacts_2026-27-s2": ["presentation"]}):
            e = self.entry()
        self.assertEqual(e["lesson_files"], [])
        self.assertIn("presentation", e["not_published"])
        self.assertEqual((e["study_notes"]["title"], e["blockers"]), ("Safe internet", []))

    def test_profile_drops_notes(self):
        with self.fields(publish_artifacts=["homework"]):
            e = self.entry()
        self.assertIsNone(e["study_notes"])
        self.assertIn("study_notes", e["not_published"])
        self.assertEqual(e["homework"]["text"], HOMEWORK)

    def test_no_publish_rule(self):
        with self.fields(publish_artifacts=None):
            e = self.entry()
        self.assertEqual(e["blockers"], ["no_publish_rule"])
        self.assertEqual((e["study_notes"], e["homework"], e["lesson_files"]), (None, None, []))

    def test_lesson_file_only(self):
        Path(self.files["study_notes"]).unlink()
        Path(self.files["homework"]).unlink()
        self.assertEqual(self.entry()["blockers"], ["pack_incomplete"])

    def test_nothing_to_publish(self):
        for artifact in ("study_notes", "homework", "presentation"):
            Path(self.files[artifact]).unlink()
        self.assertEqual(self.entry()["blockers"], ["pack_incomplete", "nothing"])

    def test_no_journal_ids(self):
        classes, rules = LC.teacher_config()
        classes["5-" + V] = {"mriia_epy_id": None}
        with mock.patch.object(LC, "teacher_config", return_value=(classes, rules)):
            self.assertEqual(self.entry()["blockers"], ["no_mriia_ids"])

    def test_other_classes_of_the_day(self):
        everyone = PP.entries("2026-11-05")
        self.assertIn("5-" + V, [e["class"] for e in everyone])
        self.assertEqual([e["slot"] for e in everyone], sorted(e["slot"] for e in everyone))
        others = [e for e in everyone if e["grade"] != 5]
        self.assertTrue(all("pack_no_material" in e["blockers"] for e in others))


if __name__ == "__main__":
    unittest.main()
