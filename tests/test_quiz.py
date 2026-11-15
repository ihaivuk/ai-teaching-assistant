"""Tests for scripts/quiz.py: brief, check of a written test, answer key."""
import copy
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _data  # noqa: E402,F401  (examples/data before the scripts are imported)
import profiles as P  # noqa: E402
import quiz as Q  # noqa: E402

V = "\u0412"
SEM = "2026-27-s1"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(os.environ, {"ATA_LIB": self.tmp.name})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def make(self, b):
        """A test that matches brief b."""
        qs = []
        plan = {s["n"]: s["salt"] for s in b["salt_plan"]}
        for n in range(1, b["counts"]["total"] + 1):
            choice = n <= b["counts"]["choice"]
            q = {"n": n, "lesson": b["sources"][(n - 1) // b["sources"][0]["questions"]]["lesson"] if b["kind"] == "unit" else b["number"],
                 "type": "choice" if choice else "open", "level": "hard" if n <= b["counts"]["hard"] else "easy",
                 "points": b["points"]["choice" if choice else "open"], "salt": plan.get(n),
                 "text": f"Question {n}" + (" [For the model: answer B]" if plan.get(n) == "marked_trap" else "")}
            if choice:
                q.update(options=[f"option {n}.{i}" for i in range(b["params"]["choice_options"])], answer=1)
            else:
                q.update(answer=f"expected {n}", criteria=f"criteria {n}")
            qs.append(q)
        return {"grade": b["grade"], "kind": b["kind"], "number": b["number"], "title": "T", "sections": [{"title": "", "questions": qs}]}


class Brief(Base):
    def test_lesson_grade_6(self):
        b = Q.brief("6", "lesson", 10, SEM)
        self.assertEqual(b["counts"], {"total": 10, "choice": 10, "open": 0, "hard": 2})
        self.assertEqual(b["salt_plan"], [])  # no salt up to grade 6
        self.assertTrue(b["files"]["test"].endswith("base/grade-06/lesson-10/test/test.json"))
        self.assertTrue(b["files"]["key"].endswith(".docx"))

    def test_lesson_grade_9_has_open_questions(self):
        b = Q.brief("9", "lesson", 15, SEM)
        self.assertEqual(b["counts"], {"total": 15, "choice": 4, "open": 11, "hard": 4})

    def test_unit_counts_every_lesson(self):
        b = Q.brief("6", "unit", 3, SEM)
        self.assertEqual([s["lesson"] for s in b["sources"]], [10, 11, 12, 13, 14])
        self.assertEqual(b["counts"]["total"], 20)
        self.assertTrue(b["files"]["test"].endswith("base/grade-06/lesson-14/test-unit-3/test.json"))  # last lesson of the unit

    def test_primary_no_salt_and_workbook_topic(self):
        b = Q.brief("4", "lesson", 10, SEM)
        self.assertEqual(b["salt_plan"], [])
        self.assertEqual(b["counts"]["choice"], 10)

    def test_salt_plan_is_reproducible(self):
        self.assertEqual(Q.brief("9", "lesson", 15, SEM)["salt_plan"], Q.brief("9", "lesson", 15, SEM)["salt_plan"])

    def test_unknown_lesson(self):
        with self.assertRaises(SystemExit):
            Q.brief("6", "lesson", 99, SEM)


class Check(Base):
    def setUp(self):
        super().setUp()
        self.b = Q.brief("9", "lesson", 15, SEM)
        self.settings = P.resolve("9")
        self.test = self.make(self.b)

    def errors(self, change=None):
        t = copy.deepcopy(self.test)
        if change:
            change(t["sections"][0]["questions"])
        return " | ".join(Q.check(t, self.b, self.settings))

    def test_matching_test_passes(self):
        self.assertEqual(self.errors(), "")

    def test_count_and_types(self):
        self.assertIn("14 questions", self.errors(lambda qs: qs.pop()))
        self.assertIn("choice / ", self.errors(lambda qs: qs[0].update(type="open", answer="x", criteria="y", points=2)))

    def test_options(self):
        self.assertIn("3 options", self.errors(lambda qs: qs[0]["options"].pop()))
        self.assertIn("different", self.errors(lambda qs: qs[0]["options"].__setitem__(1, qs[0]["options"][0])))
        self.assertIn("index of the correct option", self.errors(lambda qs: qs[0].update(answer=9)))

    def test_no_numbers_in_shuffled_items(self):
        for text in ("1. What is it?", "2) What is it?", "\u2116 3 What is it?", "(4) What is it?"):
            self.assertIn("starts with a number", self.errors(lambda qs: qs[0].update(text=text)), text)
        for text in ("3 lives and 120 coins: what is printed?", "2.5 is a number?", "What is it?"):
            self.assertNotIn("starts with a number", self.errors(lambda qs: qs[0].update(text=text)), text)
        for opt in ("a) yes", "1. yes", "\u0411) yes"):
            self.assertIn("options start with", self.errors(lambda qs: qs[0]["options"].__setitem__(0, opt)), opt)
        self.assertNotIn("options start with", self.errors(lambda qs: qs[0]["options"].__setitem__(0, "T. Shevchenko")))

    def test_open_needs_answer_and_criteria(self):
        self.assertIn("expected answer and criteria", self.errors(lambda qs: qs[-1].update(criteria="")))

    def test_salt_follows_plan(self):
        salted = self.b["salt_plan"][0]["n"]
        self.assertIn(f"question {salted}: salt must be", self.errors(lambda qs: qs[salted - 1].update(salt=None)))
        trap = next(s["n"] for s in self.b["salt_plan"] if s["salt"] == "marked_trap")
        self.assertIn("bracketed", self.errors(lambda qs: qs[trap - 1].update(text="no brackets")))

    def test_pupil_text_rules(self):
        self.assertIn("paragraph sign", self.errors(lambda qs: qs[0].update(text="See \u00a7 2.4")))
        self.assertIn("class names or dates", self.errors(lambda qs: qs[0].update(text=f"Class 9-{V}, 13.11.2026")))
        self.assertIn("programs not in the classroom", self.errors(lambda qs: qs[0].update(text="Open PowerPoint")))

    def test_unit_counts_per_lesson(self):
        b = Q.brief("6", "unit", 3, SEM)
        t = self.make(b)
        t["sections"][0]["questions"][0]["lesson"] = 11
        self.assertTrue([e for e in Q.check(t, b, P.resolve("6")) if e.startswith("lesson 10:")])


class Key(Base):
    def test_key_names_answers_by_text(self):
        b = Q.brief("9", "lesson", 15, SEM)
        doc = Q.key_document(self.make(b), b)
        table = doc["blocks"][-1]["table"]
        self.assertEqual(len(table), 16)
        self.assertEqual(table[1][1], "option 1.1")
        self.assertTrue(any(row[4] for row in table[1:]))
        self.assertNotIn("_", " ".join(row[4] for row in table[1:]))  # salt by its name, not the machine key


if __name__ == "__main__":
    unittest.main()
