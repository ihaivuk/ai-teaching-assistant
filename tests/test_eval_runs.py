"""Tests for scripts/eval_runs.py: the log of skill eval runs and the state of every case."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import _data  # noqa: F401  (examples/data before the scripts are imported)

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import eval_runs as E  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for skill, version in (("alpha", "1.2.0"), ("beta", "0.1.0"), ("gamma", "0.3.0")):
            self.skill(skill, version)
        self.case(self.root / "skills/alpha/evals/one")
        self.case(self.root / "data/evals/alpha/two")
        self.case(self.root / "data/evals/beta/three")
        for name, value in (("SKILLS", self.root / "skills"), ("PRIVATE", self.root / "data/evals"), ("RUNS", self.root / "data/evals/RUNS.md")):
            p = mock.patch.object(E, name, value)
            p.start()
            self.addCleanup(p.stop)

    def skill(self, name, version):
        d = self.root / "skills" / name
        d.mkdir(parents=True, exist_ok=True)
        (d / "SKILL.md").write_text(f"---\nname: {name}\nversion: {version}\n---\n", encoding="utf-8")

    def case(self, d):
        (d / "graders").mkdir(parents=True)
        for g in ("01-script", "02-answer"):
            (d / "graders" / f"{g}.md").write_text("x", encoding="utf-8")

    def states(self, skill=None):
        return {f"{r['skill']}/{r['case']}": r["state"] for r in E.status(skill)["cases"]}

    def run_main(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = E.main(list(args))
        return code, out.getvalue()


class Status(Base):
    def test_never_run(self):
        self.assertEqual(self.states(), {"alpha/one": "never", "alpha/two": "never", "beta/three": "never"})
        self.assertEqual(E.status()["without_cases"], ["gamma"])
        self.assertFalse(E.RUNS.exists())

    def test_ok_failed_and_stale(self):
        E.record("alpha/one", "pass")
        E.record("alpha/two", "fail", ["02"])
        self.assertEqual(self.states("alpha"), {"alpha/one": "ok", "alpha/two": "failed"})
        self.skill("alpha", "1.2.1")
        self.assertEqual(self.states("alpha"), {"alpha/one": "stale", "alpha/two": "stale"})
        E.record("alpha/two", "pass")   # the last run counts
        self.assertEqual(self.states("alpha"), {"alpha/one": "stale", "alpha/two": "ok"})

    def test_text_and_json(self):
        E.record("alpha/two", "fail", ["02-answer"], date="2026-12-01")
        code, out = self.run_main("status")
        self.assertEqual(code, 0)
        self.assertIn("failed  alpha/two  [private]  now 1.2.0, last run 2026-12-01 1.2.0 fail (02-answer)", out)
        self.assertIn("ok 0, failed 1, stale 0, never 2", out)
        self.assertIn("skills without a case: gamma", out)
        self.assertEqual(json.loads(self.run_main("status", "beta", "--json")[1])["cases"][0]["state"], "never")
        with self.assertRaisesRegex(SystemExit, "no skill delta"):
            E.main(["status", "delta"])


class Record(Base):
    def test_row(self):
        code, out = self.run_main("record", "alpha/one", "fail", "02", "01-script", "--where", "cowork", "--model", "opus", "--note", "a | b\nc", "--date", "2026-12-01")
        self.assertEqual((code, out.startswith("recorded: ")), (0, True))
        self.assertEqual(E.runs(), [{"date": "2026-12-01", "skill": "alpha", "version": "1.2.0", "case": "one", "place": "public", "where": "cowork",
                                     "model": "opus", "result": "fail", "failed": "02-answer, 01-script", "note": "a / b c"}])

    def test_rows_are_only_added(self):
        E.record("alpha/one", "pass", date="2026-12-01")
        before = E.RUNS.read_text(encoding="utf-8")
        E.record("beta/three", "pass", note="second")
        after = E.RUNS.read_text(encoding="utf-8")
        self.assertTrue(after.startswith(before))
        self.assertEqual([r["skill"] for r in E.runs()], ["alpha", "beta"])
        self.assertEqual(E.problems(E.runs()), [])
        self.assertEqual(E.L.frontmatter(after)["columns"], E.COLUMNS)

    def test_same_name_in_both_places(self):
        self.case(self.root / "data/evals/alpha/one")
        with self.assertRaisesRegex(SystemExit, "add --place"):
            E.record("alpha/one", "pass")
        self.assertEqual(self.run_main("record", "alpha/one", "pass", "--place", "private")[0], 0)
        self.assertEqual([(r["case"], r["place"], r["state"]) for r in E.status("alpha")["cases"]],
                         [("one", "public", "never"), ("one", "private", "ok"), ("two", "private", "never")])
        with self.assertRaisesRegex(SystemExit, "no public case alpha/two"):
            E.record("alpha/two", "pass", place="public")

    def test_refused(self):
        for args, error in ((("alpha/none", "pass"), "no case alpha/none; cases of the skill: one, two"),
                            (("alpha", "pass"), "no case alpha"),
                            (("alpha/one", "maybe"), "pass or fail"),
                            (("alpha/one", "fail"), "name the graders"),
                            (("alpha/one", "pass", ["01"]), "none after 'pass'"),
                            (("alpha/one", "fail", ["09"]), "no grader '09'"),
                            (("alpha/one", "pass", [], "phone"), "--where"),
                            (("alpha/one", "pass", [], "code", "", "", "01.12.2026"), "not YYYY-MM-DD")):
            with self.subTest(args), self.assertRaisesRegex(SystemExit, error):
                E.record(*args)
        self.assertFalse(E.RUNS.exists())

    def test_usage(self):
        for args in ([], ["record"], ["record", "alpha/one"], ["status", "alpha", "beta"], ["record", "alpha/one", "pass", "--modle", "x"]):
            with self.subTest(args):
                self.assertEqual(self.run_main(*args)[0], 2)
        self.assertFalse(E.RUNS.exists())


class Problems(unittest.TestCase):
    ROW = dict(zip(E.COLUMNS, ["2026-12-01", "alpha", "1.0.0", "one", "public", "code", "-", "pass", "-", "-"]))

    def test_rows(self):
        self.assertEqual(E.problems([self.ROW, {**self.ROW, "result": "fail", "failed": "01-script"}]), [])
        for change in ({"date": "01.12.2026"}, {"version": "1.0"}, {"result": "ok"}, {"where": "phone"}, {"result": "fail"}, {"failed": "01-script"}):
            with self.subTest(change):
                self.assertEqual(len(E.problems([{**self.ROW, **change}])), 1)
        self.assertIn("9 cells", E.problems([{k: v for k, v in self.ROW.items() if k != "note"}])[0])


class RealLog(unittest.TestCase):
    def test_rows_of_the_data_repository(self):
        self.assertEqual(E.problems(E.runs()), [])


if __name__ == "__main__":
    unittest.main()
