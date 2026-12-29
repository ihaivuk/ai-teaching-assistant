"""Tests for scripts/public_check.py: private values and general patterns are found, examples pass."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _data  # noqa: E402,F401  (examples/data before the scripts are imported)
import public_check as C  # noqa: E402

NAME = "\u041f\u0440\u0456\u0437\u0432\u0438\u0449\u0435 \u0406\u043c'\u044f"  # a made-up teacher
TEACHER = (f"teacher: {NAME}   # c\nonline_lesson_link: https://meet.google.com/qwe-rtyu-iop\n"  # public-check: fake
           "parallels:\n  - {class: 5-A, mriia_epy_id: 54321, mriia_class_id: 4321}\n")
SALT = "| a | b | c | d |\n| --- | --- | --- | --- |\n| k | n | a very particular trick text here | seen |\n"
SCHEDULE = "| n | t |\n| --- | --- |\n| 1 | 07:45\u201308:30 |\n"
TESTS = "| id | form | link |\n| --- | --- | --- |\n| 5/unit-1 | 1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789ab | https://docs.google.com/forms/d/e/1FAIpQLSabc/viewform |\n"  # public-check: fake


class PrivateValues(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        for rel, text in (("config/teacher.yaml", TEACHER), ("config/test-salt.md", SALT),
                          ("config/journal-source.md", "---\nsource_id: SHEET-123   # c\n---\n"),  # public-check: fake
                          ("schedule/2026-27-s1.md", SCHEDULE), ("tests/2026-27-s1.md", TESTS)):
            (d / rel).parent.mkdir(parents=True, exist_ok=True)
            (d / rel).write_text(text, encoding="utf-8")
        self.values = C.private_values(d)

    def tearDown(self):
        self.tmp.cleanup()

    def found(self, text):
        return {what for _, _, what, _ in C.scan(text, "f", self.values)}

    def test_values_from_data(self):
        labels = {label for label, _ in self.values}
        self.assertTrue({"teacher's name", "teacher's surname", "Meet link", "Mriia journal ID", "Mriia class ID",
                         "grades table ID", "test form ID", "test form link", "AI salt text", "real bell time"} <= labels)

    def test_private_values_found(self):
        self.assertEqual(self.found(f"author {NAME.split()[0]}"), {"teacher's surname"})
        self.assertEqual(self.found("const EPY = 54321;"), {"Mriia journal ID"})
        self.assertEqual(self.found("...&classId=4321"), {"Mriia class ID"})
        self.assertEqual(self.found("source_id: SHEET-123"), {"grades table ID"})  # public-check: fake
        self.assertIn("AI salt text", self.found("x a very particular trick text here x"))
        self.assertEqual(self.found('(9, "2026-11-05", 3, "07:45\\u201308:30")'), {"real bell time"})

    def test_numbers_match_whole_values_only(self):
        self.assertEqual(self.found("version 1543210 and 54321.5"), set())

    def test_no_data_no_values(self):
        self.assertEqual(C.private_values(Path(self.tmp.name) / "none"), [])


class GeneralPatterns(unittest.TestCase):
    def found(self, text, author=""):
        return [what for _, _, what, _ in C.scan(text, "f", [], author)]

    def test_email_and_allowed(self):
        self.assertEqual(self.found("write to someone@gmail.com"), ["e-mail address"])  # public-check: fake
        self.assertEqual(self.found("Co-Authored-By: Claude <noreply@anthropic.com>"), [])
        self.assertEqual(self.found("Author: T <t@mail.org>", author="t@mail.org"), [])  # public-check: fake

    def test_google_links_and_ids(self):
        self.assertEqual(self.found("https://meet.google.com/qwe-rtyu-iop"), ["Google Meet link"])  # public-check: fake
        self.assertEqual(self.found("https://meet.google.com/abc-defg-hij"), [])
        self.assertEqual(self.found("https://docs.google.com/forms/d/e/EXAMPLE/viewform"), [])
        self.assertIn("Google Sheets link", self.found("docs.google.com/spreadsheets/d/1AbCdEfGh/edit"))  # public-check: fake
        self.assertEqual(self.found("id 1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789ab"), ["Google file ID"])  # public-check: fake
        self.assertEqual(self.found("sha 1f3e5a7c9b1d3f5a7c9b1d3f5a7c9b1d3f5a7c9b"), [])

    def test_stream_names_commit_and_file(self):
        log = "commit 0123456789abcdef\nAuthor: x\n\ndiff --git a/s.md b/s.md\n+++ b/s.md\n+mail a@gmail.com\n"  # public-check: fake
        (where, _, what, _), = C.stream_scan(log, [])
        self.assertEqual((where, what), ("0123456789 s.md", "e-mail address"))

    def test_fake_mark_and_decorators(self):
        self.assertEqual(self.found("x@gmail.com  # public-check: fake"), [])
        self.assertEqual(self.found("+@contextlib.contextmanager"), [])

    def test_examples_are_clean(self):
        files = [p for p in (C.REPO / "examples").rglob("*") if p.is_file()]
        self.assertTrue(files)
        found = [f for p in files for f in C.scan(p.read_text(encoding="utf-8"), str(p), [])]
        self.assertEqual(found, [])


def rows(*classes):
    return "parallels:\n" + "".join(f"  - {{class: {c}, group: {g}, mriia_epy_id: 1, students: {s}}}\n" for c, g, s in classes)


def grid(*days):
    """A timetable: one column per weekday, given as {lesson number: cell}."""
    lines = ["| n | t | " + " | ".join(C.WEEKDAYS[:len(days)]) + " |", "| --- | --- |" + " --- |" * len(days)]
    for n in range(1, 8):
        lines.append(f"| {n} | x | " + " | ".join(d.get(n, "") for d in days) + " |")
    return "\n".join(lines) + "\n"


REAL = rows(("5-A", 1, 14), ("5-B", 2, 12), ("9-A", 2, 10), ("9-B", 1, 9))
MON = {1: "9-A", 3: "5-B", 4: "9-B (x), 9-A (y)"}


class ExampleCopies(unittest.TestCase):
    """The made-up examples must not repeat the teacher's real classes and timetable."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data, self.ex = Path(self.tmp.name, "data"), Path(self.tmp.name, "ex")
        self.write(self.data, REAL, grid(MON, {2: "5-A"}), "computers: 9\n")

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, root, teacher, schedule, classroom):
        for rel, text in (("config/teacher.yaml", teacher), ("schedule/s1.md", schedule), ("config/classroom.md", classroom)):
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")

    def found(self):
        return sorted(what for _, _, what, _ in C.example_copies(self.data, self.ex))

    def test_made_up_examples_pass(self):
        self.write(self.ex, rows(("5-A", 2, 15), ("5-V", 1, 11), ("9-G", 1, 12)), grid({}, {2: "9-G", 5: "5-A"}), "computers: 12\n")
        self.assertEqual(self.found(), [])

    def test_copy_of_a_data_file(self):
        self.write(self.ex, rows(("6-A", 1, 20)), grid({1: "6-A"}), "computers: 9\n")
        self.assertEqual(self.found(), ["copy of data/"])

    def test_real_classes_with_new_ids(self):
        self.write(self.ex, REAL.replace("mriia_epy_id: 1", "mriia_epy_id: 7"), grid({1: "6-A"}), "computers: 12\n")
        self.assertEqual(self.found(), ["real classes, groups and student counts"])

    def test_same_set_of_classes(self):
        self.write(self.ex, rows(("5-A", 3, 1), ("5-B", 3, 1), ("9-A", 3, 1), ("9-B", 3, 1)), grid({1: "6-A"}), "computers: 12\n")
        self.assertEqual(self.found(), ["the real set of classes"])

    def test_real_day_on_another_weekday(self):
        moved = {1: "9-G", 3: "5-V", 4: "9-V (x), 9-G (y)"}  # other letters, same grades in the same lessons
        self.write(self.ex, rows(("6-A", 1, 20)), grid({}, {}, moved), "computers: 12\n")
        (_, _, what, value), = C.example_copies(self.data, self.ex)
        self.assertEqual((what, value), ("real day of the timetable", "Wed = real Mon"))

    def test_no_data_no_findings(self):
        self.write(self.ex, REAL, grid(MON), "computers: 9\n")
        self.assertEqual(C.example_copies(Path(self.tmp.name, "none"), self.ex), [])


class ClassDates(unittest.TestCase):
    """Facts about the real classes in the texts: a real class or parallel next to a date."""
    V9 = "9-\u0412"  # a real class of the test
    KLAS = "\u043a\u043b\u0430\u0441"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        (d / "config").mkdir()
        (d / "config/teacher.yaml").write_text(
            "parallels:\n  grade-09:\n    classes:\n      - {class: %s, group: 1}\n" % self.V9, encoding="utf-8")
        self.classes, self.parallels = C.real_classes(d)

    def tearDown(self):
        self.tmp.cleanup()

    def found(self, line):
        return [what for _, _, what, _ in C.class_dates(line, "f", self.classes, self.parallels)]

    def test_real_classes_from_data(self):
        self.assertEqual((self.classes, self.parallels), ({self.V9}, {"9"}))

    def test_class_or_parallel_next_to_a_date(self):
        self.assertEqual(self.found(f"lesson {self.V9}, 22.11.2026"), ["real class next to a date"])
        self.assertEqual(self.found(f"9 {self.KLAS}\u0443 on 04.12"), ["real class next to a date"])
        self.assertEqual(self.found(f"3 \u0456 9 {self.KLAS}\u0430\u0445 since 2026-11-24"), ["real class next to a date"])

    def test_other_classes_and_far_dates_pass(self):
        self.assertEqual(self.found("lesson 9-\u0413, 22.11.2026"), [])       # not a real class
        self.assertEqual(self.found(f"5 {self.KLAS}, 22.11.2026"), [])           # not a real parallel
        self.assertEqual(self.found(f"{self.V9} " + "x" * 80 + " 22.11.2026"), [])  # too far apart
        self.assertEqual(self.found(f"{self.V9} without a date"), [])
        self.assertEqual(self.found(f"{self.V9}, 22.11.2026  # public-check: fake"), [])

    def test_texts_only_outside_example_evals(self):
        self.assertTrue(C.is_text("skills/mriia-core/SKILL.md"))
        self.assertTrue(C.is_text("docs/SETUP.md"))
        self.assertTrue(C.is_text("README.md"))
        self.assertFalse(C.is_text("scripts/lessons.py"))
        self.assertFalse(C.is_text("tests/test_lessons.py"))
        self.assertFalse(C.is_text("skills/mriia-day-brief/evals/brief-workbook-topic/case.yaml"))  # tagged examples-data


class Push(unittest.TestCase):
    """The pre-push hook in a temporary clone with a bare remote: real git, nothing leaves the temporary folder."""

    CLASSES = "teacher: Madeupname Zed\nparallels:\n  - {class: 5-A, group: 1, students: 11, mriia_epy_id: 54321, mriia_class_id: 4321}\n"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work, self.remote = Path(tmp.name, "work"), Path(tmp.name, "remote.git")
        # the tests also run inside a git hook, which sets GIT_* variables of the real repository
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        patch = mock.patch.dict(os.environ, env, clear=True)
        patch.start()
        self.addCleanup(patch.stop)
        subprocess.run(["git", "init", "-q", "--bare", str(self.remote)], check=True)
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.work)], check=True)
        for key, value in (("user.name", "T"), ("user.email", "t@example.org")):
            self.git("config", key, value)
        self.git("remote", "add", "origin", str(self.remote))
        (self.work / "scripts").mkdir()
        for name in ("public_check.py", "lessons.py", "pre-push"):
            shutil.copy(C.REPO / "scripts" / name, self.work / "scripts")
        shutil.copy(C.REPO / "scripts/pre-push", self.work / ".git/hooks/pre-push")
        self.write("data/config/teacher.yaml", self.CLASSES)
        self.write(".gitignore", "/data/\n__pycache__/\n")
        self.commit("start")

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.work), *args], capture_output=True, text=True, check=True).stdout

    def write(self, rel, text):
        (self.work / rel).parent.mkdir(parents=True, exist_ok=True)
        (self.work / rel).write_text(text, encoding="utf-8")

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)

    def push(self, *args):
        r = subprocess.run(["git", "-C", str(self.work), "push", "-q", "origin", *args], capture_output=True, text=True)
        heads = subprocess.run(["git", "-C", str(self.remote), "branch", "--format=%(refname:short)"], capture_output=True, text=True).stdout.split()
        return r.returncode == 0, heads, r.stdout + r.stderr

    def test_clean_history_goes_through(self):
        ok, heads, out = self.push("main")
        self.assertEqual((ok, heads), (True, ["main"]), out)

    def test_backup_branch_is_refused_also_with_all(self):
        self.git("branch", "backup/history")
        for args in (["backup/history"], ["backup/history:refs/heads/other"], ["--all"]):
            ok, heads, out = self.push(*args)
            self.assertEqual((ok, heads), (False, []), out)
            self.assertIn("never pushed", out)

    def test_private_value_removed_by_a_later_commit_is_found(self):
        self.write("notes.md", "journal 54321\n")
        self.commit("value")
        self.write("notes.md", "journal\n")
        self.commit("value removed")
        ok, heads, out = self.push("main")
        self.assertEqual((ok, heads), (False, []))
        self.assertIn("Mriia journal ID", out)

    def test_real_classes_in_an_old_example_are_found(self):
        self.write("data/config/teacher.yaml", "teacher: Madeupname Zed\nparallels:\n  - {class: 5-A, group: 1, students: 11}\n")
        self.write("examples/data/config/teacher.yaml", "teacher: Madeupname Zed\nparallels:\n  - {class: 5-A, group: 1, students: 11}\n")
        self.commit("copy of the real classes")
        self.write("examples/data/config/teacher.yaml", "teacher: Madeupname Zed\nparallels:\n  - {class: 8-B, group: 2, students: 14}\n")
        self.commit("made up")
        ok, heads, out = self.push("main:refs/heads/renamed")
        self.assertEqual((ok, heads), (False, []))
        self.assertIn("examples/data/config/teacher.yaml", out)

    def test_published_commits_are_not_checked_again(self):
        self.push("main")
        self.write("data/config/teacher.yaml", self.CLASSES + "# start\n")
        self.write("more.md", "text\n")
        self.commit("more")
        with mock.patch.object(C, "REPO", self.work):
            log = C.git("log", "--format=%s", "main", "--not", "--remotes=origin").decode().split()
        self.assertEqual(log, ["more"])
        self.assertTrue(self.push("main")[0])

    def test_deleting_a_remote_branch_is_allowed(self):
        self.push("main:refs/heads/topic")
        self.assertEqual(self.push(":refs/heads/topic")[:2], (True, []))


if __name__ == "__main__":
    unittest.main()
