"""Tests for scripts/names_check.py: made-up students, a temporary iCloud folder and a temporary data repository."""
import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _data  # noqa: E402,F401  (examples/data before the scripts are imported)
import names_check as N  # noqa: E402
from lib import storage as ST  # noqa: E402

# made-up students: surname, first name
SUR, FIRST = "\u0412\u0438\u0433\u0430\u0434\u0435\u043d\u043a\u043e", "\u041f\u0435\u0442\u0440\u043e"
SUR2, FIRST2 = "\u0412\u0438\u0448\u043d\u044f-\u0413\u0430\u0439\u043e\u0432\u0430", "\u0417\u043b\u0430\u0442\u0430"
SUR3, FIRST3 = "\u0421\u0443\u0445\u043e\u0431\u0440\u0443\u0441", "\u0410\u043d\u043d\u0430-\u041c\u0430\u0440\u0456\u044f"   # known from the annual grades only
TEACHER = "\u0412\u0447\u0438\u0442\u0435\u043b\u044c\u0441\u044c\u043a\u0438\u0439 \u041e\u043b\u0435\u0433"
OWN = {f"{SUR} {FIRST}", f"{SUR2} {FIRST2}"}
ALL = OWN | {f"{SUR3} {FIRST3}"}
HEAD_CLASSES, HEAD_STUDENTS = "| class | group | count |", "| n | name |"


class Scan(unittest.TestCase):
    def found(self, text):
        return [(no, who) for _, no, who in N.scan(text, "f", N.index(ALL), N.index(OWN))]

    def test_name_in_any_order_and_table(self):
        for text in (f"{SUR} {FIRST}", f"{FIRST} {SUR}", f"| 1 | {SUR} | {FIRST} |", f"test_{SUR}_{FIRST}.md", f"{SUR3} {FIRST3}", f"{FIRST3} {SUR3}",
                     f"{FIRST3.replace('-', '')} {SUR3}", f"{SUR3} \u0410\u043d\u043d\u0430", f"{FIRST2} {SUR2}", f"{SUR2} {FIRST2}"):
            self.assertEqual(len(self.found(text)), 1, text)

    def test_other_grammatical_cases(self):
        self.assertTrue(self.found("\u043e\u0446\u0456\u043d\u043a\u0438 \u0412\u0438\u0433\u0430\u0434\u0435\u043d\u043a\u0430 \u041f\u0435\u0442\u0440\u0430"))
        self.assertTrue(self.found("\u0434\u043b\u044f \u0421\u0443\u0445\u043e\u0431\u0440\u0443\u0441 \u0410\u043d\u043d\u0438"))

    def test_initial_of_own_students_only(self):
        self.assertTrue(self.found(f"{SUR} {FIRST[0]}."))
        self.assertEqual(self.found(f"{SUR} {FIRST2[0]}."), [])   # another person
        self.assertEqual(self.found(f"{SUR3} {FIRST3[0]}."), [])  # not a student of the teacher

    def test_parts_of_a_name_alone_pass(self):
        for text in (SUR, FIRST, f"{SUR} {FIRST2}", f"{FIRST} {FIRST2}", "5-\u0410, 6-\u0411", "Text about nobody", ""):
            self.assertEqual(self.found(text), [], text)

    def test_place_and_initials_without_the_name(self):
        found = N.scan(f"title\n\n{SUR} {FIRST}\n", "notes/a.md", N.index(ALL), {})
        self.assertEqual(found, [("notes/a.md", 3, f"{SUR[0]}. {FIRST[0]}.")])

    def test_marked_line_is_skipped(self):
        self.assertEqual(self.found(f"{SUR} {FIRST} <!-- names-check: ok -->"), [])

    def test_teacher_is_allowed(self):
        self.assertEqual(N.index({TEACHER}, TEACHER), {})
        self.assertEqual(len(N.index({TEACHER, *OWN}, TEACHER)), 3)


class Repository(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo, self.root = Path(tmp.name, "data"), Path(tmp.name, "icloud")
        # the tests also run inside a git hook, which sets GIT_* variables of the real repository
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        for p in (mock.patch.dict(os.environ, env, clear=True), mock.patch.object(N, "REPO", self.repo),
                  mock.patch.object(ST, "find_root", lambda *a: self.root)):
            p.start()
            self.addCleanup(p.stop)
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        self.write(self.root / "students/students_2026-27-s1.md",
                   "---\nclasses_columns: [class, group, count]\ncolumns: [n, name]\n---\n\n"
                   f"{HEAD_CLASSES}\n| --- | --- | --- |\n| 5-\u0410 | 1 | 1 |\n\n## 5-\u0410\n\n{HEAD_STUDENTS}\n| --- | --- |\n| 1 | {SUR} {FIRST} |\n")
        self.write(self.root / "grades/annual-grades_2025-26.md",
                   f"---\ncolumns: [name, class]\n---\n\n| name | class | subject |\n| --- | --- | --- |\n| {SUR3} {FIRST3} | 9-\u0410 | 10 (T) |\n")

    def write(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def add(self, rel, text):
        self.write(self.repo / rel, text)
        subprocess.run(["git", "-C", str(self.repo), "add", rel], check=True)

    def run_main(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = N.main(list(args))
        return code, out.getvalue()

    def test_names_of_both_lists(self):
        names, own = N.known_names(self.root)
        self.assertEqual((names, own), ({f"{SUR} {FIRST}", f"{SUR3} {FIRST3}"}, {f"{SUR} {FIRST}"}))

    def test_clean_repository(self):
        self.add("notes/plan.md", "text\n")
        self.assertEqual(self.run_main("--staged")[0], 0)
        self.assertEqual(self.run_main()[0], 0)

    def test_staged_name_stops_and_is_not_shown(self):
        self.add("notes/plan.md", f"text\n{SUR3} {FIRST3}\n")
        code, out = self.run_main("--staged")
        self.assertEqual(code, 1)
        self.assertIn("data/notes/plan.md:2:", out)
        self.assertNotIn(SUR3, out)

    def test_the_staged_text_counts_not_the_working_copy(self):
        self.add("notes/plan.md", f"{SUR} {FIRST}\n")
        self.write(self.repo / "notes/plan.md", "clean now, but not staged\n")
        self.assertEqual(self.run_main("--staged")[0], 1)
        self.assertEqual(self.run_main()[0], 0)

    def test_name_in_a_file_name(self):
        self.add(f"tests/{SUR}_{FIRST}.md", "text\n")
        code, out = self.run_main("--staged")
        self.assertEqual(code, 1)
        self.assertIn("in the file name", out)

    def test_binary_file_is_reported(self):
        (self.repo / "a.xlsx").write_bytes(b"PK\0\1")
        subprocess.run(["git", "-C", str(self.repo), "add", "a.xlsx"], check=True)
        code, out = self.run_main("--staged")
        self.assertEqual(code, 0)
        self.assertIn("a.xlsx: not a text file", out)

    def test_as_the_hook_runs_it(self):
        # git gives the hook of data/ a relative index path; the hook goes one folder up
        self.add("notes/plan.md", f"{SUR} {FIRST}\n")
        with mock.patch.dict(os.environ, {"GIT_INDEX_FILE": ".git/index"}):
            self.assertEqual(self.run_main("--staged")[0], 1)

    def test_without_lists_a_warning_only(self):
        self.add("notes/plan.md", f"{SUR} {FIRST}\n")
        for root in (None, self.root / "empty"):
            with mock.patch.object(ST, "find_root", lambda *a: root):
                code, out = self.run_main("--staged")
            self.assertEqual(code, 0)
            self.assertIn("names are not checked", out)

    def test_hook_runs_the_check(self):
        hook = (Path(N.__file__).parent / "pre-commit-data").read_text(encoding="utf-8")
        self.assertIn("python3 scripts/names_check.py --staged", hook)


if __name__ == "__main__":
    unittest.main()
