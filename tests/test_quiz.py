"""Tests for scripts/quiz.py: brief, check of a written test, answer key."""
import copy
import json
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
from lib import storage as ST  # noqa: E402

V = "\u0412"
SEM = "2026-27-s1"


def make_family(b, counts=None):
    """A family test that matches brief b: a section per unit, choice questions only; counts: lesson -> questions."""
    counts = counts or {src["lesson"]: src["questions"] for src in b["sources"]}
    total = sum(counts.values())
    hard = round(total * b["params"]["hard_share"] / 100)
    salted = round(total * b["salt"]["share"] / 100) if b["salt"] else 0
    sections, n = [], 0
    for u in b["units"]:
        qs = []
        for lesson in u["lessons"]:
            for _ in range(counts.get(lesson, 0)):
                n += 1
                salt = b["salt"]["techniques"][0] if n <= salted else None
                qs.append({"n": n, "lesson": lesson, "type": "choice", "level": "hard" if n <= hard else "easy",
                           "points": b["points"]["choice"], "salt": salt,
                           "text": f"Question {n}" + (" [For the model: the second]" if salt == "marked_trap" else ""),
                           "options": [f"option {n}.{i} is a full statement with its reason" for i in range(b["params"]["choice_options"])], "answer": 1})
        sections.append({"unit": u["unit"], "title": f"Unit {u['unit']}", "topics": [f"topic {k}" for k in u["lessons"]], "questions": qs})
    return {"grade": b["grade"], "kind": b["kind"], "number": None, "semester": b["semester"], "target": b["counts"]["target"],
            "title": b["title"], "sections": sections}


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
                q.update(options=[f"option {n}.{i} is a full statement with its reason" for i in range(b["params"]["choice_options"])], answer=1)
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

    def test_choice_share_of_one_test(self):
        b = Q.brief("9", "lesson", 15, SEM, choice_share=70)
        self.assertEqual(b["counts"], {"total": 15, "choice": 10, "open": 5, "hard": 4})
        self.assertEqual(b["salt_plan"], Q.brief("9", "lesson", 15, SEM)["salt_plan"])  # only the share changes
        with self.assertRaises(SystemExit):
            Q.brief("9", "lesson", 15, SEM, choice_share=120)

    def test_load_takes_choice_share_from_test_json(self):
        b = Q.brief("9", "lesson", 15, SEM, choice_share=70)
        test = dict(self.make(b), semester=SEM, choice_share=70)
        path = Path(self.tmp.name) / "test.json"
        path.write_text(json.dumps(test), encoding="utf-8")
        _, loaded, settings = Q.load(path)
        self.assertEqual(loaded["counts"]["choice"], 10)
        self.assertEqual(Q.check(test, loaded, settings), [])

    def test_unit_counts_every_lesson(self):
        b = Q.brief("6", "unit", 3, SEM)
        self.assertEqual([s["lesson"] for s in b["sources"]], [10, 11, 12, 13, 14])
        self.assertEqual(b["counts"]["total"], 20)
        self.assertTrue(b["files"]["test"].endswith("base/grade-06/lesson-14/test-unit-3/test.json"))  # last lesson of the unit

    def test_unit_through_a_lesson(self):
        b = Q.brief("6", "unit", 3, SEM, through=12)
        self.assertEqual([s["lesson"] for s in b["sources"]], [10, 11, 12])
        self.assertEqual(b["counts"]["total"], 12)
        self.assertEqual(b["through"], 12)
        self.assertTrue(b["files"]["test"].endswith("base/grade-06/lesson-12/test-unit-3/test.json"))
        test = dict(self.make(b), semester=SEM, through=12)
        path = Path(self.tmp.name) / "test.json"
        path.write_text(json.dumps(test), encoding="utf-8")
        _, loaded, settings = Q.load(path)
        self.assertEqual([s["lesson"] for s in loaded["sources"]], [10, 11, 12])
        self.assertEqual(Q.check(test, loaded, settings), [])
        ind = Q.brief("6", "individual", 3, SEM, base="unit", day="2026-12-01", through=12)
        self.assertEqual(ind["counts"]["total"], 12)
        self.assertEqual(ind["sources"][-1]["lesson"], 12)
        with self.assertRaises(SystemExit):
            Q.brief("6", "unit", 3, SEM, through=9)   # not a lesson of the unit
        with self.assertRaises(SystemExit):
            Q.brief("6", "lesson", 10, SEM, through=10)

    def test_unit_from_a_lesson(self):
        b = Q.brief("6", "unit", 3, SEM, through=13, start=11)
        self.assertEqual([s["lesson"] for s in b["sources"]], [11, 12, 13])
        self.assertEqual((b["id"], b["from"], b["through"], b["counts"]["total"]), ("unit-3-from-11", 11, 13, 12))
        self.assertTrue(b["files"]["test"].endswith("base/grade-06/lesson-13/test-unit-3-from-11/test.json"))
        self.assertEqual(Q.brief("6", "unit", 3, SEM)["id"], "unit-3")   # the test of the whole unit stays apart
        test = dict(self.make(b), semester=SEM, through=13, **{"from": 11})
        path = Path(self.tmp.name) / "test.json"
        path.write_text(json.dumps(test), encoding="utf-8")
        _, loaded, settings = Q.load(path)
        self.assertEqual((loaded["id"], loaded["files"]), (b["id"], b["files"]))
        self.assertEqual(Q.check(test, loaded, settings), [])
        ind = Q.brief("6", "individual", 3, SEM, base="unit", day="2026-12-01", start=11)
        self.assertTrue(ind["files"]["test"].endswith("individual-tests/2026-27-s1/grade-06/unit-3-from-11-2026-12-01/test.json"))
        with self.assertRaises(SystemExit):
            Q.brief("6", "unit", 3, SEM, start=9)   # not a lesson of the unit
        with self.assertRaises(SystemExit):
            Q.brief("6", "unit", 3, SEM, through=11, start=13)
        with self.assertRaises(SystemExit):
            Q.brief("6", "lesson", 10, SEM, start=10)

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

    def test_verbose_options(self):
        # grade 9 profile: test_option_style verbose
        self.assertEqual(self.b["params"]["option_style"], "verbose")
        self.assertIn("at least 6 words", self.errors(lambda qs: qs[0]["options"].__setitem__(0, "11")))
        long = "option is a full statement with its reason and many more details that make it far too long to match the other options"
        self.assertIn("alike in length", self.errors(lambda qs: qs[0]["options"].__setitem__(0, long)))

    def test_short_options_pass_outside_verbose(self):
        b = Q.brief("5", "lesson", 9, SEM)
        t = self.make(b)
        t["sections"][0]["questions"][0]["options"] = ["11", "10", "7", "9"]
        self.assertEqual(b["params"]["option_style"], "plain")
        self.assertNotIn("words", " | ".join(Q.check(t, b, P.resolve("5"))))

    def test_code_indentation(self):
        ok = "What is printed?\nif t > 25:\n    print('hot')\nelse:\n    if t < 0:\n        print('frost')"
        self.assertNotIn("indent", self.errors(lambda qs: qs[0].update(text=ok)))
        for text in ("What?\nif x:\n\tprint(x)", "What?\nif x:\n  print(x)", "What?\nif x:\n            print(x)"):
            self.assertIn("indent code", self.errors(lambda qs: qs[0].update(text=text)), repr(text))
        self.assertNotIn("indent", self.errors(lambda qs: qs[0].update(text="  Leading spaces on the first line are trimmed")))

    def test_code_separated_by_empty_lines(self):
        what = "\u0429\u043e \u0432\u0438\u0432\u0435\u0434\u0435?"          # student text (not ASCII letters)
        then = "\u041f\u043e\u0442\u0456\u043c r = show(4)."                 # text with a bit of code in it
        ok = f"{what}\n\ndef show(x):\n    print('\u0442\u0435\u043a\u0441\u0442')  # \u043a\u043e\u043c\u0435\u043d\u0442\u0430\u0440\n\n{then}"
        self.assertNotIn("empty line", self.errors(lambda qs: qs[0].update(text=ok)))
        self.assertNotIn("empty line", self.errors(lambda qs: qs[0].update(text=f"{what}\n\nx = 7 < 4")))
        for text in (f"{what}\nx = 7 < 4", f"{what}\n\nx = 7 < 4\n{then}", f"{what}\n\ns = 'k'\n\u0456 \u0442\u0430\u043a \u0434\u0430\u043b\u0456"):
            self.assertIn("empty line above and below", self.errors(lambda qs: qs[0].update(text=text)), repr(text))
        self.assertTrue(Q.is_code("lb['text'] = '\u0421\u043f\u0435\u043a\u043e\u0442\u043d\u043e'"))
        self.assertFalse(Q.is_code("\u0456 \u043f\u043e\u044f\u0441\u043d\u044e\u0454: \u00ab\u0422\u0435\u043f\u0435\u0440 'Kyiv'\u00bb"))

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

    def test_student_text_rules(self):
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
        table = next(x["table"] for x in doc["blocks"] if x.get("table"))   # the summary first, then a frame per question
        self.assertEqual(len(table), 16)
        self.assertEqual(table[1][1], "option 1.1 is a full statement with its reason")
        self.assertTrue(any(row[4] for row in table[1:]))
        self.assertNotIn("_", " ".join(row[4] for row in table[1:]))  # salt by its name, not the machine key


class FamilyBrief(Base):
    def test_grade_5_target_from_profile_spread_over_lessons(self):
        b = Q.brief("5", "family", None, SEM)
        c = b["counts"]
        self.assertEqual((c["target"], c["min"], c["max"]), (30, 24, 36))
        self.assertEqual([s["lesson"] for s in b["sources"]], list(range(1, 16)))
        self.assertEqual(sum(s["questions"] for s in b["sources"]), 30)
        self.assertTrue(all(s["questions"] >= 1 for s in b["sources"]))
        self.assertEqual([u["unit"] for u in b["units"]], [1, 2, 3, 4])
        self.assertEqual(sum(len(u["lessons"]) for u in b["units"]), 15)
        self.assertTrue(b["files"]["test"].endswith(f"family-tests/{SEM}/grade-05/test.json"))   # apart from the lessons
        self.assertNotIn("/lessons/", b["files"]["test"])
        self.assertEqual(b["missing"], list(range(1, 16)))   # no lesson.md in the empty root
        self.assertEqual((b["params"]["choice_options"], b["params"]["noise"]), (4, True))
        self.assertEqual(b["title"], Q.kinds()["family"]["form_title"].replace("{grade}", "5"))   # test-kinds.md
        self.assertEqual(b["scale_max"], 11)

    def test_primary_profile_short_and_three_options(self):
        b = Q.brief("3", "family", None, SEM)
        self.assertEqual(b["counts"]["target"], 20)
        self.assertEqual((b["params"]["choice_options"], b["params"]["noise"]), (3, False))
        self.assertIsNone(b["salt"])

    def test_questions_override_and_one_per_lesson(self):
        b = Q.brief("5", "family", None, SEM, target=12)
        self.assertEqual(b["counts"]["target"], 12)
        self.assertEqual((b["counts"]["min"], b["counts"]["max"]), (15, 15))   # 15 lessons, at least one each
        self.assertEqual([s["questions"] for s in b["sources"]], [1] * 15)

    def test_salt_from_profile(self):
        b = Q.brief("9", "family", None, SEM)
        self.assertEqual(b["salt"]["share"], 50)
        self.assertIn("marked_trap", b["salt"]["techniques"])
        self.assertEqual(b["salt_plan"], [])

    def test_not_for_tracks(self):
        with mock.patch.object(Q.L, "TRACK", "patronage"), self.assertRaises(SystemExit) as cm:
            Q.brief("5", "family", None, SEM)
        self.assertIn("not for tracks", str(cm.exception.code))


class FamilyCheck(Base):
    def setUp(self):
        super().setUp()
        self.b = Q.brief("9", "family", None, SEM)
        self.settings = P.resolve("9")
        self.test = make_family(self.b)

    def errors(self, change=None, test=None):
        t = copy.deepcopy(test or self.test)
        if change:
            change(t)
        return " | ".join(Q.check(t, self.b, self.settings))

    @staticmethod
    def first(t):
        return t["sections"][0]["questions"][0]

    def test_matching_test_passes(self):
        self.assertEqual(self.errors(), "")

    def test_out_of_range(self):
        counts = {src["lesson"]: 1 for src in self.b["sources"]}   # 22 questions, target 45
        self.assertIn("the brief asks for 36..54", self.errors(test=make_family(self.b, counts)))

    def test_every_lesson_needs_a_question(self):
        counts = {src["lesson"]: src["questions"] for src in self.b["sources"]}
        counts[2] += counts.pop(1)
        self.assertIn("lesson 1: 0 questions", self.errors(test=make_family(self.b, counts)))

    def test_choice_only_with_profile_options(self):
        self.assertIn("choice questions only", self.errors(
            lambda t: self.first(t).update(type="open", answer="x", criteria="y", points=2, options=None)))
        self.assertIn("3 options, must be 4", self.errors(lambda t: self.first(t)["options"].pop()))

    def test_sections_follow_units_with_topics(self):
        self.assertIn("follow the plan units", self.errors(lambda t: t["sections"].reverse()))
        self.assertIn("no topics for students", self.errors(lambda t: t["sections"][0].update(topics=[])))
        moved = lambda t: t["sections"][1]["questions"].append(t["sections"][0]["questions"].pop())  # noqa: E731
        self.assertIn("questions of other units", self.errors(moved))

    def test_no_program_names_and_no_references(self):
        self.assertIn("program names in a family test", self.errors(lambda t: self.first(t).update(text="Open Scratch and look")))
        phrase = Q.kinds_config()["reference_phrases"][0]   # config/test-kinds.md: for tests of every kind
        self.assertIn("references to materials", self.errors(lambda t: self.first(t).update(text=f"Question {phrase} 2")))
        self.assertIn("references to materials", self.errors(lambda t: t["sections"][0]["topics"].append(phrase)))

    def test_salt_count_and_kinds(self):
        self.assertIn("questions with salt", self.errors(
            lambda t: [q.update(salt=None) for s in t["sections"] for q in s["questions"]]))
        self.assertIn("salt must be one of", self.errors(lambda t: self.first(t).update(salt="unknown_trick")))

    def test_key_of_a_family_test(self):
        doc = Q.key_document(self.test, self.b)
        table = next(x["table"] for x in doc["blocks"] if x.get("table"))
        self.assertEqual(len(table), sum(len(s["questions"]) for s in self.test["sections"]) + 1)
        self.assertEqual(len([x for x in doc["blocks"] if x.get("memo")]), len(Q.questions(self.test)))
        self.assertEqual(Q.kind_name(Q.FAMILY), doc["header_lines"][1])


class Kinds(Base):
    def test_every_kind_once_with_a_colour(self):
        kinds = Q.kinds()
        self.assertEqual(sorted(kinds), sorted(Q.KINDS))
        self.assertEqual(len({k["color"] for k in kinds.values()}), len(Q.KINDS))
        self.assertTrue(all(k["color"].startswith("#") and k["name"] for k in kinds.values()))

    def test_unknown_kind(self):
        with self.assertRaises(SystemExit):
            Q.brief("6", "exam", 10, SEM)

    def names(self, kinds, b, title="T"):
        with mock.patch.object(Q, "kinds", return_value=kinds):
            return Q.form_names(b, title)

    def test_form_names_from_the_templates_of_the_kind(self):
        tpl = {"form_title": "{kind}, {grade}: {title}", "file_name": "{grade}. L{lesson:02d}. {kind}. {unit}. {unit_title}"}
        kinds = {k: dict(tpl, name=k.upper()) for k in Q.KINDS}
        lesson = Q.brief("6", "lesson", 10, SEM)
        self.assertEqual(self.names(kinds, lesson), ("LESSON, 6: T", f"6. L10. LESSON. {lesson['unit'][0]}. {lesson['unit'][1]}"))
        unit = Q.brief("6", "unit", 3, SEM)   # the folder of a unit test: the last lesson of the unit
        self.assertEqual(self.names(kinds, unit)[1], f"6. L{unit['sources'][-1]['lesson']:02d}. UNIT. 3. {unit['unit'][1]}")
        kinds["individual"]["file_name"] = "{grade}. {kind} {date:%d.%m.%Y}/{title}"
        ind = Q.brief("9", "individual", 15, SEM, base="lesson", day="2026-12-07")
        self.assertEqual(self.names(kinds, ind, "A   b "), ("INDIVIDUAL, 9: A b", "9. INDIVIDUAL 07.12.2026-A b"))   # spaces, no '/'

    def test_form_names_need_both_templates(self):
        with self.assertRaises(SystemExit):
            self.names({"lesson": {"name": "L", "form_title": "{title}", "file_name": ""}}, Q.brief("6", "lesson", 10, SEM))


class Individual(Base):
    def test_lesson_counts_folder_and_own_salt(self):
        cls = Q.brief("9", "lesson", 15, SEM)
        b = Q.brief("9", "individual", 15, SEM, base="lesson", day="2026-12-07")
        self.assertEqual((b["kind"], b["base"], b["date"], b["number"]), ("individual", "lesson", "2026-12-07", 15))
        self.assertEqual(b["id"], "individual-lesson-15-2026-12-07")
        self.assertEqual(b["counts"], cls["counts"])
        self.assertTrue(b["files"]["test"].endswith("individual-tests/2026-27-s1/grade-09/lesson-15-2026-12-07/test.json"))
        self.assertEqual(len(b["salt_plan"]), len(cls["salt_plan"]))
        self.assertIsNone(b["class_test"])   # no class test written here

    def test_unit_folder_apart_from_the_lessons(self):
        b = Q.brief("6", "individual", 3, SEM, base="unit", day="2026-12-07")
        self.assertTrue(b["files"]["test"].endswith("individual-tests/2026-27-s1/grade-06/unit-3-2026-12-07/test.json"))
        self.assertEqual(b["counts"]["total"], 20)

    def test_folder_needs_the_setting(self):
        fm, artifacts = ST.storage()
        with mock.patch.object(ST, "storage", lambda: ({k: v for k, v in fm.items() if k != "individual_tests_dir"}, artifacts)):
            with self.assertRaises(SystemExit):
                Q.brief("9", "individual", 15, SEM, base="lesson", day="2026-12-07")
            Q.brief("9", "lesson", 15, SEM)   # a class test does not need it

    def test_needs_a_base_and_a_date(self):
        with self.assertRaises(SystemExit):
            Q.brief("9", "individual", 15, SEM, base="family")
        with self.assertRaises(SystemExit):
            Q.brief("9", "individual", 15, SEM, base="lesson", day="07.12.2026")

    def test_new_questions_and_load(self):
        cls = Q.brief("9", "lesson", 15, SEM)
        Path(cls["dir"]).mkdir(parents=True)
        Path(cls["files"]["test"]).write_text(json.dumps(self.make(cls)), encoding="utf-8")
        b = Q.brief("9", "individual", 15, SEM, base="lesson", day="2026-12-07")
        self.assertEqual(b["class_test"], cls["files"]["test"])
        test = self.make(b)
        test.update(base="lesson", date="2026-12-07", semester=SEM)
        errors = " | ".join(Q.check(test, b, P.resolve("9")))
        self.assertIn("questions of the class test repeated", errors)   # make() writes the same texts
        for q in test["sections"][0]["questions"]:
            q["text"] = q["text"].replace("Question", "Task")
        self.assertEqual(Q.check(test, b, P.resolve("9")), [])
        Path(b["dir"]).mkdir(parents=True)
        Path(b["files"]["test"]).write_text(json.dumps(test), encoding="utf-8")
        _, loaded, _ = Q.load(b["files"]["test"])
        self.assertEqual(loaded["id"], b["id"])


def make_semester(b, student=None):
    """An individual test over the semester that matches brief b (a family-like test), naming a student if given."""
    t = make_family(b)
    t.update(base="semester", date=b["date"], title="T")
    if student:
        t["student"] = student
    return t


class IndividualSemester(Base):
    def test_brief_lessons_units_folder_and_family_test(self):
        fam = Q.brief("5", "family", None, SEM)
        b = Q.brief("5", "individual", None, SEM, base="semester", day="2026-12-14")
        self.assertEqual((b["kind"], b["base"], b["date"], b["id"]), ("individual", "semester", "2026-12-14",
                                                                       "individual-semester-2026-12-14"))
        self.assertEqual([s["lesson"] for s in b["sources"]], [s["lesson"] for s in fam["sources"]])
        self.assertEqual(b["units"], fam["units"])
        self.assertEqual((b["counts"]["min"], b["counts"]["max"]), (fam["counts"]["min"], fam["counts"]["max"]))
        self.assertTrue(b["files"]["test"].endswith("individual-tests/2026-27-s1/grade-05/semester-2026-12-14/test.json"))
        self.assertIsNone(b["class_test"])   # no family test written here
        Path(fam["dir"]).mkdir(parents=True)
        Path(fam["files"]["test"]).write_text(json.dumps(make_family(fam)), encoding="utf-8")
        b = Q.brief("5", "individual", None, SEM, base="semester", day="2026-12-14")
        self.assertEqual(b["class_test"], fam["files"]["test"])   # new questions: not those of the family test

    def test_check_student_and_choice_share(self):
        b = Q.brief("5", "individual", None, SEM, base="semester", day="2026-12-14")
        settings = P.resolve("5")
        student = {"name": "Ann Lee", "class": b["classes"][0]}
        test = make_semester(b, student)
        self.assertEqual(Q.check(test, b, settings), [])
        bad = make_semester(b, {"name": "Ann Lee", "class": "0-X"})
        self.assertIn("student class must be one of", " | ".join(Q.check(bad, b, settings)))
        half = Q.brief("5", "individual", None, SEM, base="semester", day="2026-12-14", choice_share=50)
        self.assertIn("choice questions, the brief asks for about", " | ".join(Q.check(make_semester(half), half, settings)))
        Path(b["dir"]).mkdir(parents=True)
        Path(b["files"]["test"]).write_text(json.dumps(test), encoding="utf-8")
        _, loaded, _ = Q.load(b["files"]["test"])
        self.assertEqual((loaded["id"][:-5], loaded["base"]), (b["id"], "semester"))   # and the code of the student

    def test_folder_shows_the_student_registry_does_not(self):
        cls = Q.brief("5", "lesson", 9, SEM)["classes"][0]
        who = {"name": "O'Neil  Ann", "class": cls}
        b = Q.brief("5", "individual", None, SEM, base="semester", day="2026-12-14", student=who)
        self.assertEqual(Path(b["dir"]).name, "semester-2026-12-14_ONeil_Ann")   # seen at once in the Finder
        kept = Q.registry_folder(b)
        self.assertRegex(kept.name, r"^semester-2026-12-14-[0-9a-f]{4}$")
        self.assertEqual(b["id"], "individual-" + kept.name)
        self.assertEqual(Q.find_folder(kept), kept)   # no folder yet
        Path(b["dir"]).mkdir(parents=True)
        self.assertEqual(Q.find_folder(kept), Path(b["dir"]))
        # another student on the same day: an id, a folder and a registry row of their own
        other = Q.brief("5", "individual", None, SEM, base="semester", day="2026-12-14", student={"name": "Bob Lee", "class": cls})
        self.assertNotEqual(other["id"], b["id"])
        self.assertEqual(Q.find_folder(Q.registry_folder(other)), Q.registry_folder(other))
        # no student: as before
        plain = Q.brief("5", "individual", None, SEM, base="semester", day="2026-12-14")
        self.assertEqual(Q.registry_folder(plain), Path(plain["dir"]))
        # a lesson test; test.json alone gives the same folder; the key names the student first
        b = Q.brief("9", "individual", 15, SEM, base="lesson", day="2026-12-07", student=who)
        self.assertEqual(Path(b["dir"]).name, "lesson-15-2026-12-07_ONeil_Ann")
        test = dict(self.make(b), base="lesson", date="2026-12-07", semester=SEM, student=who)
        Path(b["dir"]).mkdir(parents=True)
        Path(b["files"]["test"]).write_text(json.dumps(test), encoding="utf-8")
        _, loaded, _ = Q.load(b["files"]["test"])
        self.assertEqual((loaded["id"], loaded["dir"], loaded["salt_plan"]), (b["id"], b["dir"], b["salt_plan"]))
        self.assertIn(who["name"], Q.key_document(test, loaded)["header_lines"][0])

    def test_student_option_needs_a_class(self):
        for args in (["brief", "9", "individual", "lesson", "15"], ["brief", "9-X", "lesson", "15"]):
            with mock.patch.object(sys, "argv", ["quiz.py", *args, "--semester", SEM, "--student", "Ann Lee"]):
                with self.assertRaises(SystemExit) as e:
                    Q.main()
                self.assertIn("--student", str(e.exception))

    def test_only_an_individual_test_names_a_student(self):
        b = Q.brief("9", "lesson", 15, SEM)
        test = self.make(b)
        test["student"] = {"name": "Ann Lee", "class": b["classes"][0]}
        self.assertIn("only an individual test names its student", " | ".join(Q.check(test, b, P.resolve("9"))))

    def test_student_names_of_the_form(self):
        b = Q.brief("5", "individual", None, SEM, base="semester", day="2026-12-14")
        title, file_name = Q.form_names(b, "T", {"name": "Ann Lee", "class": b["classes"][0]})
        for text in (title, file_name):
            self.assertIn("Ann Lee", text)
            self.assertIn(b["classes"][0], text)
        self.assertNotIn("Ann Lee", Q.form_names(b, "T")[0])


if __name__ == "__main__":
    unittest.main()
