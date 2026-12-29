"""Tests for scripts/profiles.py: profile layers, folder names, grouping of a day's lessons."""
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
import profiles as P  # noqa: E402
from lib import storage as ST  # noqa: E402

A, B, V, G = "\u0410", "\u0411", "\u0412", "\u0413"  # class letters
SEM = "2026-27-s1"  # reference data below belongs to this semester
EXC_HEAD = ('---\naction_cancel: "x-cancel"\naction_move: "x-move"\naction_merge: "x-merge"\nall_marker: "x-all"\n---\n\n'
            "| d | n | c | a | nd | nn | note |\n| --- | --- | --- | --- | --- | --- | --- |\n")


class WithExceptions(unittest.TestCase):
    """Runs a test with data/exceptions/ replaced by a temporary folder."""

    rows = ""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        Path(self.tmp.name, f"{SEM}.md").write_text(EXC_HEAD + self.rows, encoding="utf-8")
        self.patch = mock.patch.object(L, "EXCEPTIONS", Path(self.tmp.name))
        self.patch.start()
        self.env = mock.patch.dict(os.environ, {"ATA_LIB": self.tmp.name})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.patch.stop()
        self.tmp.cleanup()


class ShortTopic(unittest.TestCase):
    def test_first_sentence(self):
        self.assertEqual(P.short_topic("Short one. Second sentence.", 40), "Short one")

    def test_cut_at_word_not_on_short_word(self):
        self.assertEqual(P.short_topic("Alpha beta gamma of delta epsilon", 20), "Alpha beta gamma")

    def test_forbidden_characters(self):
        self.assertEqual(P.short_topic('A/B: "C"?', 40), "A B C")


class Settings(unittest.TestCase):
    def test_layers_and_fields(self):
        s = P.resolve("5-" + V)
        self.assertEqual(s["grade"], 5)
        self.assertEqual(s["layers"][0], "common")
        self.assertTrue(s["band"].startswith("band-"))
        self.assertIn("5-" + V, s["classes"])
        self.assertTrue(s["artifacts"])

    def test_grade_layer_is_most_specific(self):
        s = P.resolve("6")
        self.assertEqual(s["layers"][-1], "grade-06")

    def test_grade_number_and_class_agree(self):
        self.assertEqual(P.resolve("9")["layers"], P.resolve("9-" + A)["layers"])

    def test_every_artifact_has_headers(self):
        s = P.resolve("5-" + V)
        for artifact in s["artifacts"]:
            self.assertIn(artifact, s["headers"], artifact)

    def test_board_file_not_in_the_settings(self):
        # the board file of test_links.py has no header: adding it must not change the settings hash of prepared days
        s = P.resolve("5-" + V)
        self.assertIn("test_board", ST.storage()[1])
        self.assertNotIn("test_board", s["headers"])
        self.assertIn("test_links", s["headers"])

    def test_unknown_class(self):
        with self.assertRaises(SystemExit):
            P.resolve("8-" + A)

    def test_primary_takes_topic_from_workbook(self):
        self.assertEqual(P.resolve("4")["topic_from"], "workbook")


class Day(WithExceptions):
    def test_parallel_lessons_share_a_folder(self):
        entries = P.day("2026-11-12")
        names = [Path(e["dir"]).name for e in entries]
        self.assertEqual(names, ["slot1+2_grade-09", "slot3_grade-05", "slot4_grade-06", "slot5_grade-04"])
        grade9 = entries[0]
        self.assertEqual((grade9["classes"], grade9["lesson"]), (["9-" + A, "9-" + G], 15))
        self.assertTrue(grade9["dir"].startswith(self.tmp.name))
        self.assertIn("/2026-27-s1/days/2026-11-12/", grade9["dir"])

    def test_legacy_folder_name_is_found(self):
        legacy = Path(self.tmp.name, "lessons", "2026-27-s1", "days", "2026-11-12", "slot1-2_grade-09")
        legacy.mkdir(parents=True)
        grade9 = P.day("2026-11-12")[0]
        self.assertEqual((Path(grade9["dir"]).name, grade9["exists"]), ("slot1-2_grade-09", True))

    def test_new_name_wins_over_legacy(self):
        days = Path(self.tmp.name, "lessons", "2026-27-s1", "days", "2026-11-12")
        (days / "slot1-2_grade-09").mkdir(parents=True)
        (days / "slot1+2_grade-09").mkdir()
        self.assertEqual(Path(P.day("2026-11-12")[0]["dir"]).name, "slot1+2_grade-09")

    def test_paths_lists_every_day_of_the_lesson(self):
        p = P.paths("5-" + V, 9, SEM)
        self.assertTrue(p["base_dir"].endswith("base/grade-05/lesson-09"))
        self.assertEqual(sorted(e["date"] for e in p["days"]), ["2026-11-04", "2026-11-05", "2026-11-09"])

    def test_copy_source_is_an_earlier_existing_day(self):
        first = next(e for e in P.paths("5-" + V, 9, SEM)["days"] if e["date"] == "2026-11-04")
        Path(first["dir"]).mkdir(parents=True)
        later = next(e for e in P.paths("5-" + V, 9, SEM)["days"] if e["date"] == "2026-11-05")
        self.assertEqual(later["copy_from"], first["dir"])
        self.assertIsNone(first["copy_from"])


class Track(unittest.TestCase):
    """A track (data/tracks/<track>/, ATA_TRACK): lessons apart from the main ones, one folder per lesson."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(os.environ, {"ATA_LIB": self.tmp.name})
        self.env.start()
        L.use_track("patronage")

    def tearDown(self):
        L.use_track(None)
        self.env.stop()
        self.tmp.cleanup()

    def test_own_profile_layers_and_lessons(self):
        self.assertEqual(P.resolve("7-" + B)["layers"], ["common", "band-patronage", "grade-07"])
        self.assertEqual([e["date"] for e in P.paths("7-" + B, 1, SEM)["days"]], ["2026-09-08"])  # 2026-09-01 cancelled

    def test_profile_switches(self):
        s = P.resolve("7-" + B)
        self.assertFalse(s["day_note"])
        self.assertEqual(s["practice_max_pages"], 3)
        self.assertNotIn("flashcards", s["artifacts"])
        L.use_track(None)
        s = P.resolve("9")
        self.assertTrue(s["day_note"])
        self.assertEqual(s["practice_max_pages"], 1)
        L.use_track("patronage")

    def test_own_classroom(self):
        programs = [p["\u041f\u0440\u043e\u0433\u0440\u0430\u043c\u0430"] for p in P.resolve("7-" + B)["classroom"]["programs"]]
        self.assertTrue(any("Online Python" in p for p in programs), programs)
        L.use_track(None)
        self.assertFalse(any("Online Python" in p["\u041f\u0440\u043e\u0433\u0440\u0430\u043c\u0430"] for p in P.resolve("9")["classroom"]["programs"]))
        L.use_track("patronage")

    def test_base_day_and_day_note_share_one_folder(self):
        p = P.paths("7-" + B, 2, SEM)
        self.assertTrue(p["base_dir"].endswith("/2026-27-s1/patronage/grade-07/lesson-02"))
        day = p["days"][0]
        self.assertEqual(day["dir"], p["base_dir"])
        self.assertEqual(day["day_files"]["day_note"], p["base_dir"] + "/00_day_note.docx")
        self.assertTrue(day["files"]["presentation"].startswith(p["base_dir"] + "/class/"))
        Path(p["base_dir"]).mkdir(parents=True)
        self.assertIsNone(P.paths("7-" + B, 2, SEM)["days"][0]["copy_from"])

    def test_day_lists_only_the_track(self):
        self.assertEqual([(Path(e["dir"]).name, e["classes"]) for e in P.day("2026-11-10")], [("lesson-09", ["7-" + B])])

    def test_test_folder_is_inside_the_lesson_folder(self):
        import quiz
        self.assertTrue(quiz.brief("7-" + B, "lesson", 3, SEM)["dir"].endswith("/2026-27-s1/patronage/grade-07/lesson-03/test"))

    def test_main_classes_are_not_seen(self):
        with self.assertRaises(SystemExit) as e:
            P.locate("9-" + A)
        self.assertIn("run without ATA_TRACK", str(e.exception))


class MainWithoutTrack(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()   # a root folder: none on a CI runner
        self.env = mock.patch.dict(os.environ, {"ATA_LIB": self.tmp.name})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_track_classes_are_not_seen(self):
        self.assertNotIn("grade-07", " ".join(e["dir"] for e in P.day("2026-11-10")))
        with self.assertRaises(SystemExit) as e:
            P.locate("7-" + B)
        self.assertIn("ATA_TRACK=patronage", str(e.exception))

    def test_unknown_track(self):
        with self.assertRaises(SystemExit) as e:
            L.use_track("nope")
        self.assertIn("Tracks: patronage", str(e.exception))
        self.assertIsNone(L.TRACK)


class DayWithCancel(WithExceptions):
    rows = "| 2026-11-12 | 1 | 9-\u0410 | x-cancel |  |  |  |\n| 2026-11-12 | 3 | 5-\u0412 | x-cancel |  |  |  |\n"

    def test_cancelled_lessons_get_no_folder(self):
        entries = P.day("2026-11-12")
        names = [Path(e["dir"]).name for e in entries]
        self.assertEqual(names, ["slot2_grade-09", "slot4_grade-06", "slot5_grade-04"])
        self.assertEqual(entries[0]["classes"], ["9-" + G])


class DayWithMove(WithExceptions):
    rows = "| 2026-11-19 | 3 | 5-\u0412 | x-move | 2026-11-23 | 6 |  |\n"

    def test_moved_lesson_appears_on_the_new_day(self):
        self.assertNotIn("grade-05", " ".join(e["dir"] for e in P.day("2026-11-19")))
        moved = [e for e in P.day("2026-11-23") if e["grade"] == 5]
        self.assertEqual([(Path(e["dir"]).name, e["lesson"]) for e in moved], [("slot3+6_grade-05", 11)])


class RootCandidates(unittest.TestCase):
    def test_repo_prefix_resolves_inside_the_repository(self):
        self.assertEqual(ST.candidate_path("@repo/examples/files"), P.L.REPO / "examples/files")
        self.assertEqual(ST.candidate_path("mnt/*"), Path.home() / "mnt/*")

    def test_examples_root_stays_inside_the_repository(self):
        with mock.patch.dict(os.environ, {"ATA_LIB": ""}):
            root = ST.find_root()
        self.assertEqual(root, P.L.REPO / "examples/files")


if __name__ == "__main__":
    unittest.main()
