"""Tests for scripts/validate.py: the example data passes, broken data is caught."""
import contextlib
import io
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _data  # noqa: E402,F401  (examples/data before the scripts are imported)
import lessons as L  # noqa: E402
import validate as V  # noqa: E402

A, B, V_, G = "\u0410", "\u0411", "\u0412", "\u0413"  # class letters
SEM = "2026-27-s1"  # reference data below belongs to this semester
EXC_HEAD = ('---\nsemester: 1\naction_cancel: "x-cancel"\naction_move: "x-move"\naction_merge: "x-merge"\naction_online: "x-online"\nall_marker: "x-all"\n---\n\n'
            "| d | n | c | a | nd | nn | note |\n| --- | --- | --- | --- | --- | --- | --- |\n")


def run_main(exceptions_dir=None):
    """Run validate.main() in-process; returns (exit code, errors, warnings)."""
    V.errors.clear()
    V.warnings.clear()
    patches = [mock.patch.object(L, "EXCEPTIONS", exceptions_dir)] if exceptions_dir else []
    with contextlib.ExitStack() as stack:
        for p in patches:
            stack.enter_context(p)
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        with self_exit() as code:
            V.main()
    return code[0], list(V.errors), list(V.warnings)


@contextlib.contextmanager
def self_exit():
    code = [None]
    try:
        yield code
    except SystemExit as e:
        code[0] = e.code


class ExampleData(unittest.TestCase):
    def test_no_errors(self):
        code, errors, _ = run_main()
        self.assertEqual(errors, [])
        self.assertEqual(code, 0)

    def test_known_warnings_only(self):
        # 5-A has Mondays only (14 lessons) and the sample exception row cancels one Monday lesson of 11-A:
        # both have fewer lessons than their 15-lesson plans
        _, _, warnings = run_main()
        short = sorted(w.split(": ")[1] for w in warnings if "not covered" in w)
        self.assertEqual(short, ["11-" + A, "5-" + A])


class MissingSchedules(unittest.TestCase):
    """The example calendar has semester 2 from 2027-01-11; there is no schedule file for it."""

    def found(self, today):
        V.warnings.clear()
        V.check_missing_schedules(L.date(today))
        return list(V.warnings)

    def test_warns_before_and_during_the_term(self):
        for day in ("2026-12-12", "2027-01-11", "2027-05-31"):
            self.assertEqual([w.split(":")[0].rsplit("/", 1)[-1] for w in self.found(day)], ["2026-27-s2.md"], day)

    def test_silent_long_before_and_after(self):
        for day in ("2026-11-15", "2026-12-11", "2027-06-01"):
            self.assertEqual(self.found(day), [], day)


class ExceptionRows(unittest.TestCase):
    rows = ""

    def run_with(self, rows):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, f"{SEM}.md").write_text(EXC_HEAD + rows, encoding="utf-8")
            return run_main(Path(tmp))

    def assertError(self, rows, *parts):
        code, errors, _ = self.run_with(rows)
        self.assertEqual(code, 1, errors)
        self.assertTrue(any(all(p in e for p in parts) for e in errors), errors)

    def test_empty_file_is_fine(self):
        self.assertEqual(self.run_with("")[1], [])

    def test_valid_rows(self):
        code, errors, warnings = self.run_with(
            f"| 2026-11-19 |  | 5-{V_} | x-cancel |  |  | trip |\n"
            f"| 2026-11-16 | 3 | 5-{A} | x-move | 2026-11-17 | 7 |  |\n"
            f"| 2026-11-18 |  | x-all | x-cancel |  |  |  |\n")
        self.assertEqual((code, errors), (0, []))
        self.assertFalse([w for w in warnings if "exceptions" in w], warnings)

    def test_merge_closes_the_gap(self):
        _, errors, warnings = self.run_with(f"| 2026-12-09 |  | 6-{A} | x-cancel |  |  |  |\n"
                                            f"| 2026-12-10 |  | 6-{G} | x-cancel |  |  |  |\n"
                                            f"| 2026-12-16 |  | 6-{A} | x-merge |  |  |  |\n")
        self.assertEqual(errors, [])
        self.assertFalse([w for w in warnings if f"6-{A}:" in w], warnings)
        self.assertTrue([w for w in warnings if f"6-{G}:" in w], warnings)

    def test_cancel_widens_the_gap(self):
        _, _, warnings = self.run_with(f"| 2026-12-15 |  | 11-{B} | x-cancel |  |  |  |\n")
        self.assertTrue([w for w in warnings if f"11-{B}: 14 lessons" in w], warnings)

    def test_unknown_class(self):
        self.assertError(f"| 2026-11-16 |  | 7-{A} | x-cancel |  |  |  |\n", "line 12", "not in config")

    def test_unknown_action(self):
        self.assertError(f"| 2026-11-16 |  | 5-{V_} | cancelled |  |  |  |\n", "unknown action")

    def test_bad_date(self):
        self.assertError(f"| 16.11.2026 |  | 5-{V_} | x-cancel |  |  |  |\n", "YYYY-MM-DD")

    def test_date_outside_term(self):
        self.assertError(f"| 2027-01-12 |  | 5-{V_} | x-cancel |  |  |  |\n", "outside the term")

    def test_bad_slot(self):
        self.assertError(f"| 2026-11-16 | 9 | 5-{V_} | x-cancel |  |  |  |\n", "slot must be")

    def test_all_marker_only_for_cancel(self):
        self.assertError("| 2026-11-16 |  | x-all | x-merge |  |  |  |\n", "allowed only with")

    def test_online_rows(self):
        # all classes on a day; one class without a slot; online and merge together
        code, errors, _ = self.run_with(
            "| 2026-11-19 |  | x-all | x-online |  |  | air alert |\n"
            f"| 2026-12-03 |  | 9-{B} | x-online |  |  |  |\n"
            f"| 2026-12-10 |  | 5-{V_} | x-merge |  |  |  |\n"
            f"| 2026-12-10 |  | 5-{V_} | x-online |  |  |  |\n")
        self.assertEqual((code, errors), (0, []))

    def test_online_needs_a_lesson(self):
        self.assertError(f"| 2026-11-17 |  | 5-{V_} | x-online |  |  |  |\n", "no lesson")

    def test_online_twice(self):
        row = f"| 2026-11-16 |  | 5-{V_} | x-online |  |  |  |\n"
        self.assertError(row + row, "second row")

    def test_move_needs_new_date(self):
        self.assertError(f"| 2026-11-17 | 6 | 5-{A} | x-move |  |  |  |\n", "new date is required")

    def test_new_date_only_for_move(self):
        self.assertError(f"| 2026-11-16 |  | 5-{V_} | x-cancel | 2026-11-18 |  |  |\n", "only for")

    def test_duplicate_row(self):
        row = f"| 2026-11-16 |  | 5-{V_} | x-cancel |  |  |  |\n"
        self.assertError(row + row, "second row")

    def test_wrong_number_of_columns(self):
        self.assertError(f"| 2026-11-16 |  | 5-{V_} | x-cancel |\n", "cells")

    def test_no_lesson_that_day(self):
        self.assertError(f"| 2026-11-17 |  | 5-{V_} | x-cancel |  |  |  |\n", f"5-{V_}", "no lesson")

    def test_no_lesson_in_holidays(self):
        self.assertError(f"| 2026-10-27 |  | 4-{V_} | x-cancel |  |  |  |\n", "no lesson")

    def test_no_lesson_other_parity(self):
        # 12.11 is an even week: Thursday slot 2 belongs to 9-G, not 9-B
        self.assertError(f"| 2026-11-12 | 2 | 9-{B} | x-cancel |  |  |  |\n", f"9-{B}", "no lesson")

    def test_cancel_refers_to_the_moved_date(self):
        self.assertError(f"| 2026-11-16 | 3 | 5-{A} | x-move | 2026-11-17 | 7 |  |\n"
                         f"| 2026-11-16 | 3 | 5-{A} | x-cancel |  |  |  |\n", "no lesson")

    def test_merge_needs_slot_when_two_lessons(self):
        # after the move 5-V has two lessons on 19.11 (slots 3 and 5)
        move = f"| 2026-11-12 |  | 5-{V_} | x-move | 2026-11-19 | 5 |  |\n"
        self.assertError(move + f"| 2026-11-19 |  | 5-{V_} | x-merge |  |  |  |\n", "give the slot number")
        _, errors, _ = self.run_with(move + f"| 2026-11-19 | 5 | 5-{V_} | x-merge |  |  |  |\n")
        self.assertEqual(errors, [])

    def test_move_collision_warns(self):
        _, errors, warnings = self.run_with(f"| 2026-11-16 | 3 | 5-{A} | x-move | 2026-11-17 | 3 |  |\n")
        self.assertEqual(errors, [])
        self.assertTrue([w for w in warnings if "same time" in w and f"4-{A}" in w], warnings)

    def test_move_to_day_off_warns(self):
        _, errors, warnings = self.run_with(f"| 2026-11-16 | 3 | 5-{A} | x-move | 2026-11-21 |  |  |\n")
        self.assertEqual(errors, [])
        self.assertTrue([w for w in warnings if "day without lessons" in w], warnings)

    def test_orphan_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "2030-31-s1.md").write_text(EXC_HEAD, encoding="utf-8")
            _, errors, _ = run_main(Path(tmp))
        self.assertTrue([e for e in errors if "no schedule file" in e], errors)


class PublishArtifacts(unittest.TestCase):
    """publish_artifacts and publish_artifacts_<semester> in profiles."""

    def check(self, edit):
        V.errors.clear()
        V.warnings.clear()
        parallels = V.load_config()[1]
        with tempfile.TemporaryDirectory() as tmp:
            for f in L.PROFILES.glob("*.md"):
                Path(tmp, f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
            band = Path(tmp, "band-primary.md")
            band.write_text(edit(band.read_text(encoding="utf-8")), encoding="utf-8")
            with mock.patch.object(L, "PROFILES", Path(tmp)), contextlib.redirect_stdout(io.StringIO()):
                V.check_profiles(parallels, V.check_storage())
        return list(V.errors), list(V.warnings)

    def test_example_profiles(self):
        self.assertEqual(self.check(lambda t: t), ([], []))

    def test_unknown_artifact(self):
        errors, _ = self.check(lambda t: t.replace("homework_file]", "homework_fil]"))
        self.assertTrue([e for e in errors if "unknown artifact 'homework_fil'" in e], errors)

    def test_unknown_semester(self):
        _, warnings = self.check(lambda t: t.replace("publish_artifacts_2026-27-s1", "publish_artifacts_2030-31-s1"))
        self.assertTrue([w for w in warnings if "2030-31-s1" in w], warnings)


class Tracks(unittest.TestCase):
    """data/tracks/<track>/ is checked like the main lessons, with its own classes and profile layers."""

    def run_with(self, edit):
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copytree(L.TRACKS, Path(tmp, "tracks"))
            edit(Path(tmp, "tracks/patronage"))
            with mock.patch.object(L, "TRACKS", Path(tmp, "tracks")):
                return run_main()

    def test_example_track_is_checked(self):
        _, errors, warnings = run_main()
        self.assertEqual(errors, [])
        self.assertTrue([w for w in warnings if "tracks/patronage/thematic-plan" in w and "7-" + B in w], warnings)

    def test_class_in_two_places(self):
        def edit(track):
            p = track / "config/teacher.yaml"
            p.write_text(p.read_text(encoding="utf-8").replace("7-" + B, "9-" + A), encoding="utf-8")
        _, errors, _ = self.run_with(edit)
        self.assertTrue([e for e in errors if "class 9-" + A + " is also in" in e], errors)

    def test_unknown_textbook_refs_artifact(self):
        def edit(track):
            p = track / "profiles/grade-07.md"
            p.write_text(p.read_text(encoding="utf-8").replace("textbook_refs: [homework,", "textbook_refs: [homewrk,"), encoding="utf-8")
        _, errors, _ = self.run_with(edit)
        self.assertTrue([e for e in errors if "textbook_refs: unknown artifact 'homewrk'" in e], errors)

    def test_track_classroom_is_checked(self):
        def edit(track):
            p = track / "config/classroom.md"
            p.write_text(p.read_text(encoding="utf-8").replace("primary_os: ubuntu", "primary_os: macos"), encoding="utf-8")
        _, errors, _ = self.run_with(edit)
        self.assertTrue([e for e in errors if "tracks/patronage/config/classroom.md" in e and "primary_os" in e], errors)

    def test_track_profile_errors(self):
        def edit(track):
            p = track / "profiles/band-patronage.md"
            p.write_text(p.read_text(encoding="utf-8").replace("homework_file]", "homework_fil]"), encoding="utf-8")
        _, errors, _ = self.run_with(edit)
        self.assertTrue([e for e in errors if "band-patronage.md" in e and "homework_fil" in e], errors)

    def test_track_profile_switches(self):
        def edit(track):
            p = track / "profiles/band-patronage.md"
            text = p.read_text(encoding="utf-8").replace("day_note: false", "day_note: no").replace("practice_max_pages: 3", "practice_max_pages: 0")
            p.write_text(text, encoding="utf-8")
        _, errors, _ = self.run_with(edit)
        self.assertTrue([e for e in errors if "day_note: 'no'" in e], errors)
        self.assertTrue([e for e in errors if "practice_max_pages: '0'" in e], errors)


class DriveCopy(unittest.TestCase):
    GOOD = ('---\nparent_candidates: ["x/Teaching"]\nfolder: "copies"\nreadme: "README.txt"\nskip: [".DS_Store"]\n---\n\n'
            "# Copies\n\n```text\nThese are copies.\n```\n")

    def check(self, text):
        V.errors.clear()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "drive-copy.md")
            path.write_text(text, encoding="utf-8")
            V.check_drive_copy(path)
        return list(V.errors)

    def test_good(self):
        self.assertEqual(self.check(self.GOOD), [])

    def test_missing_field(self):
        self.assertTrue([e for e in self.check(self.GOOD.replace('folder: "copies"\n', "")) if "'folder'" in e])

    def test_no_readme_text(self):
        self.assertTrue([e for e in self.check(self.GOOD.split("```")[0]) if "read-me" in e])

    def test_folder_with_path(self):
        self.assertTrue([e for e in self.check(self.GOOD.replace('"copies"', '"a/b"')) if "plain folder" in e])


class StorageBackups(unittest.TestCase):
    EXAMPLE = L.DATA / "config/storage.md"

    def check(self, old, new):
        V.errors.clear()
        text = self.EXAMPLE.read_text(encoding="utf-8")
        self.assertIn(old, text)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "storage.md")
            path.write_text(text.replace(old, new), encoding="utf-8")
            V.check_storage(path)
        return [e for e in V.errors if "backup_keep" in e]

    def test_example_is_valid(self):
        self.assertEqual(self.check("backup_keep_days: 60", "backup_keep_days: 60"), [])

    def test_old_count_setting_refused(self):
        self.assertTrue(self.check("backup_keep_days: 60", "backup_keep_days: 60\nbackup_keep: 30"))

    def test_days_must_be_numbers(self):
        self.assertTrue(self.check("backup_keep_days: 60", "backup_keep_days: many"))
        self.assertTrue(self.check("backup_keep_all_days: 7", "backup_keep_all_days: 0"))
        self.assertTrue(self.check("backup_keep_minutes: 60", "backup_keep_minutes: 0"))

    def test_all_days_within_days(self):
        self.assertTrue(self.check("backup_keep_days: 60", "backup_keep_days: 3"))


class StorageListsCheck(unittest.TestCase):
    EXAMPLE = L.DATA / "config/storage.md"

    def check(self, line):
        V.errors.clear()
        text = self.EXAMPLE.read_text(encoding="utf-8")
        old = next(l for l in text.splitlines() if l.startswith("mriia_check_dir:"))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "storage.md")
            path.write_text(text.replace(old, line), encoding="utf-8")
            V.check_storage(path)
        return [e for e in V.errors if "mriia_check" in e]

    def test_semester_folder(self):
        self.assertEqual(self.check('mriia_check_dir: "mriia-check/{semester}"'), [])

    def test_unknown_placeholder_refused(self):
        self.assertTrue(self.check('mriia_check_dir: "mriia-check/{date}"'))

    def test_folder_is_on_the_map(self):
        V.errors.clear()
        V.check_storage_map(L.DATA / "config/storage-map.md", self.EXAMPLE)
        self.assertEqual([e for e in V.errors if "mriia_check" in e], [])


class JournalSource(unittest.TestCase):
    EXAMPLE = L.DATA / "config/journal-source.md"

    def check(self, title_sheet):
        V.errors.clear()
        text = self.EXAMPLE.read_text(encoding="utf-8")
        line = next(l for l in text.splitlines() if l.startswith("title_sheet:"))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "journal-source.md")
            path.write_text(text.replace(line, f"title_sheet: {title_sheet}"), encoding="utf-8")
            V.check_journal_source(path, L.DATA / "config/mriia.md")
        return [e for e in V.errors if "title_sheet" in e]

    def test_title_sheet_is_not_a_class(self):
        self.assertEqual(self.check("Cover"), [])

    def test_class_like_title_sheet_refused(self):
        self.assertTrue(self.check("6-" + B))
        self.assertTrue(self.check("11" + A))

    def check_summary(self, value):
        V.errors.clear()
        text = self.EXAMPLE.read_text(encoding="utf-8")
        line = next(l for l in text.splitlines() if l.startswith("summary_sheet:"))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "journal-source.md")
            path.write_text(text.replace(line, f"summary_sheet: {value}"), encoding="utf-8")
            V.check_journal_source(path, L.DATA / "config/mriia.md")
        return [e for e in V.errors if "summary_sheet" in e]

    def test_summary_sheet(self):
        self.assertEqual(self.check_summary("Summary"), [])
        self.assertTrue(self.check_summary("9-" + A))
        title = next(l for l in self.EXAMPLE.read_text(encoding="utf-8").splitlines() if l.startswith("title_sheet:"))
        self.assertTrue(self.check_summary(title.split(":", 1)[1].split("#")[0].strip()))

    def check_family(self, value):
        V.errors.clear()
        text = self.EXAMPLE.read_text(encoding="utf-8")
        line = next(l for l in text.splitlines() if l.startswith("family_sheet:"))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "journal-source.md")
            path.write_text(text.replace(line, f"family_sheet: {value}"), encoding="utf-8")
            V.check_journal_source(path, L.DATA / "config/mriia.md")
        return [e for e in V.errors if "family_sheet" in e]

    def test_family_sheet(self):
        self.assertEqual(self.check_family("Family"), [])
        self.assertTrue(self.check_family("5-" + A))
        summary = next(l for l in self.EXAMPLE.read_text(encoding="utf-8").splitlines() if l.startswith("summary_sheet:"))
        self.assertTrue(self.check_family(summary.split(":", 1)[1].split("#")[0].strip()))


class StorageMap(unittest.TestCase):
    STORAGE = ('---\nbase_dir: "lessons/{semester}/base"\nbackup_dir: Backups/app\n'
               "lesson_plan_template: materials/templates/plan.docx\ntopic_max: 40\n---\n")
    DRIVE = '---\nfolder: "copies"\nforms_dir: "forms/{semester}"\n---\n'
    MAP = ("---\nverified: 2026-11-28\n---\n\n| Path | What |\n| --- | --- |\n"
           "| `lessons/<semester>/base/` | lessons |\n| `~/Backups/app/` | backups |\n"
           "| `materials/templates/` | templates |\n| `copies/` | copies |\n| `forms/<semester>/` | forms |\n")

    def check(self, text):
        V.errors.clear()
        with tempfile.TemporaryDirectory() as tmp:
            paths = [Path(tmp, n) for n in ("map.md", "storage.md", "drive.md")]
            for p, t in zip(paths, (text, self.STORAGE, self.DRIVE)):
                p.write_text(t, encoding="utf-8")
            V.check_storage_map(*paths)
        return list(V.errors)

    def test_good(self):
        self.assertEqual(self.check(self.MAP), [])

    def test_folder_not_described(self):
        errors = self.check(self.MAP.replace("| `~/Backups/app/` | backups |\n", ""))
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("backup_dir", errors[0])

    def test_template_folder_not_described(self):
        self.assertTrue([e for e in self.check(self.MAP.replace("`materials/templates/`", "templates")) if "lesson_plan_template" in e])

    def test_copy_folder_not_described(self):
        self.assertTrue([e for e in self.check(self.MAP.replace("`copies/`", "copies")) if "'folder'" in e])

    def test_drive_folder_not_described(self):
        self.assertTrue([e for e in self.check(self.MAP.replace("`forms/<semester>/`", "forms")) if "forms_dir" in e])

    def test_bad_verified(self):
        self.assertTrue([e for e in self.check(self.MAP.replace("2026-11-28", "28.11.2026")) if "verified" in e])


if __name__ == "__main__":
    unittest.main()


class NameTemplates(unittest.TestCase):
    """config/test-kinds.md: the form title and file name templates of every kind."""
    def errors(self, kind, form_title, file_name):
        V.errors.clear()
        V.check_name_templates(Path("k.md"), kind, form_title, file_name)
        return list(V.errors)

    def test_valid(self):
        self.assertEqual(self.errors("individual", "{kind}, {grade}: {title}", "{grade}. L{lesson:02d}. {kind} {date:%d.%m.%Y}"), [])
        self.assertEqual(self.errors("family", "Test {grade}", "{grade}. {kind}"), [])

    def test_caught(self):
        self.assertEqual(len(self.errors("lesson", "", "{grade}")), 1)                   # no template
        self.assertEqual(len(self.errors("lesson", "{class}", "{grade}")), 1)            # unknown placeholder
        self.assertEqual(len(self.errors("family", "{title}", "{grade}")), 1)            # a family test has no title of its own
        self.assertEqual(len(self.errors("lesson", "{grade", "{grade}")), 1)             # broken braces
        self.assertEqual(len(self.errors("lesson", "{kind:02d}", "{grade}")), 1)         # bad format
        self.assertEqual(len(self.errors("lesson", "{grade}", "{grade}/{kind}")), 1)     # no folders in a file name
