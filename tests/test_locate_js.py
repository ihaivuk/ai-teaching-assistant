"""Tests for skills/mriia-journal-fill/scripts/locate.js: the check before every click and key press in a Mriia journal.

The script runs in Node on a small made-up page (tests/js/run_page_script.js), which also throws on any click,
request or change. A wrong "ok" here could put a grade into the cell of another student, so every reason to stop
has a case of its own: exactly that problem and no other.
"""
import copy
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "skills/mriia-journal-fill/scripts/locate.js"
RUNNER = ROOT / "tests/js/run_page_script.js"
NODE = shutil.which("node")

S1, S2 = 501, 502            # students
L1, L2 = 7001, 7002          # lessons
G1, G2, GT = 81, 82, 83      # score columns: two lessons, and a thematic one of lesson 2


def score_cell(lesson, group, **kw):
    return {"ClassLessonID": lesson, "ClassLessonScoreGroupID": group, "Score": None, "ClassLessonPupilScoreID": None, "IsAbsent": False,
            "IsAvailable": True, "IsMarkEditable": True, "LessonDate": "2026-11-05T00:00:00", "ScoreTypeName": "type", **kw}


def grades_page():
    """Two students, three score columns; the cells are 40x20, the first one at (100, 100)."""
    cols = [(L1, G1), (L2, G2), (L2, GT)]
    model = {"Header": [{"LessonID": les, "ClassLessonScoreGroupID": g} for les, g in cols],
             "Rows": [{"PupilID": s, "PupilFullName": f"Student {s}", "Cells": [score_cell(*c) for c in cols]} for s in (S1, S2)]}
    cells = [{"tag": "td", "attrs": {"class": "table-td", "data-pupilid": s, "data-classlessonscoregroupid": g},
              "rect": [100 + 40 * j, 100 + 20 * i, 40, 20]} for i, s in enumerate((S1, S2)) for j, (_, g) in enumerate(cols)]
    return {"model": model, "innerWidth": 1000, "elements": cells}


def attendance_page(students=2):
    header = [{"LessonID": les, "Day": f"2026-11-{5 + 7 * j:02d}T00:00:00", "IsLessonEditable": True} for j, les in enumerate((L1, L2))]
    rows = [{"PupilID": S1 + i, "PupilFullName": f"Student {S1 + i}",
             "Cells": [{"ClassLessonID": les, "GlobalAbsenceTypeID": None, "IsAvailable": True} for les in (L1, L2)]} for i in range(students)]
    cells = [{"tag": "td", "attrs": {"onclick": f"dbClick(event, {i}, {j})"}, "rect": [100 + 40 * j, 100 + 20 * i, 40, 20]}
             for i in range(students) for j in range(2)]
    return {"model": {"Header": header, "Rows": rows}, "innerWidth": 1000, "elements": cells}


def score_window(student=S1, lesson=L1, group=G1, kind="ScoreRegular12", value="", focused=False, pencil=False, close=True, field=True):
    """An open score window: hidden fields, the score field in its circle, the cross."""
    circle = [{"tag": "input", "attrs": {"type": "text"}, "rect": [300, 300, 40, 40], "value": value, "focused": focused}] if field else []
    circle.append({"tag": "img", "attrs": {"class": "clear-icon", "alt": "cross"}, "rect": [345, 295, 10, 10]})   # clears the grade!
    content = {"attrs": {"class": "mrmodal-content", "data-file": kind}, "rect": [200, 200, 300, 300], "children":
               [{"tag": "input", "attrs": {"type": "hidden"}, "value": str(v)} for v in (student, lesson, group, 12)]
               + [{"attrs": {"class": "modal-points-item-select"}, "children": circle},
                  {"tag": "input", "attrs": {"type": "checkbox"}, "checked": pencil}]}
    cross = [{"tag": "button", "attrs": {"class": "mrmodal-close"}, "rect": [480, 200, 20, 20]}] if close else []
    return {"attrs": {"class": "mrmodal-block"}, "children": [content] + cross}


def run(page, /, **t):
    r = subprocess.run([NODE, str(RUNNER)], input=json.dumps({"script": str(SCRIPT), "T": t, "page": page}), capture_output=True, text=True)
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


class Case(unittest.TestCase):
    def assertProblem(self, out, *texts):
        """Not ok, for exactly these reasons."""
        self.assertFalse(out["ok"])
        self.assertEqual(len(out["problems"]), len(texts), out["problems"])
        for problem, text in zip(out["problems"], texts):
            self.assertIn(text, problem)


@unittest.skipUnless(NODE, "node is not installed")
class GradesCell(Case):
    T = {"mode": "cell", "page": "grades", "student": S2, "lesson": L2, "group": G2}

    def locate(self, page=None, /, **t):
        return run(page or grades_page(), **{**self.T, **t})

    def test_empty_cell(self):
        out = self.locate()
        self.assertEqual((out["ok"], out["problems"]), (True, []))
        self.assertEqual((out["x"], out["y"]), (160, 130))
        self.assertEqual((out["name"], out["date"], out["type"]), (f"Student {S2}", "2026-11-05", "type"))

    def test_coordinates_of_the_screenshot(self):
        out = self.locate(w=500)
        self.assertEqual((out["ok"], out["x"], out["y"], out["scale"]), (True, 80, 65, 0.5))

    def test_every_reason_to_stop(self):
        for change, problem in (({"Score": 9}, "already has a score"),
                                ({"Score": 0}, "already has a score"),
                                ({"ClassLessonPupilScoreID": 5}, "already has a score"),   # a mark without a number
                                ({"IsAbsent": True}, "is absent"),
                                ({"IsAvailable": False}, "not listed in the group"),
                                ({"IsMarkEditable": False}, "not editable"),
                                ({"ClassLessonID": L1}, "belongs to another lesson")):
            page = grades_page()
            page["model"]["Rows"][1]["Cells"][1].update(change)
            with self.subTest(change):
                self.assertProblem(self.locate(page), problem)

    def test_state_of_the_neighbours_does_not_matter(self):
        page = grades_page()
        page["model"]["Rows"][0]["Cells"][1].update(Score=9, IsAbsent=True)
        page["model"]["Rows"][1]["Cells"][0].update(Score=9)
        self.assertTrue(self.locate(page)["ok"])

    def test_unknown_student_or_column(self):
        self.assertProblem(self.locate(student=999), "no such student or score column")
        self.assertProblem(self.locate(group=999), "no such student or score column")
        self.assertProblem(self.locate(student=str(S2)), "no such student or score column")   # an id as text is not an id

    def test_cell_is_not_on_the_page_or_is_covered(self):
        page = grades_page()
        page["elements"] = [e for e in page["elements"] if e["rect"][:2] != [140, 120]]
        self.assertProblem(self.locate(page), "no table cell")
        page = grades_page()
        page["elements"].append({"attrs": {"class": "names"}, "rect": [130, 90, 60, 60]})   # the fixed column of names
        self.assertProblem(self.locate(page), "covered")

    def test_open_window(self):
        page = grades_page()
        page["elements"].append(score_window())
        self.assertProblem(self.locate(page), "already open")

    def test_all_reasons_together(self):
        page = grades_page()
        page["model"]["Rows"][1]["Cells"][1].update(Score=9, IsAvailable=False)
        self.assertProblem(self.locate(page), "already has a score", "not listed")

    def test_no_page_data(self):
        for model in (None, {}, {"Rows": None}):
            self.assertProblem(self.locate({**grades_page(), "model": model}), "no page data")
        page = grades_page()
        del page["model"]
        self.assertProblem(self.locate(page), "no page data")


@unittest.skipUnless(NODE, "node is not installed")
class AttendanceCell(Case):
    """A click here toggles the absence, so a filled cell must never be clicked."""

    T = {"mode": "cell", "page": "attendance", "student": S2, "lesson": L2}

    def locate(self, page=None, /, **t):
        return run(page or attendance_page(), **{**self.T, **t})

    def test_empty_cell(self):
        out = self.locate()
        self.assertEqual((out["ok"], out["problems"], out["x"], out["y"]), (True, [], 160, 130))
        self.assertEqual((out["name"], out["date"]), (f"Student {S2}", "2026-11-12"))

    def test_row_and_column_are_not_swapped(self):
        for student, lesson, x, y in ((S1, L2, 160, 110), (S2, L1, 120, 130)):
            out = self.locate(student=student, lesson=lesson)
            self.assertEqual((out["ok"], out["x"], out["y"], out["name"]), (True, x, y, f"Student {student}"))

    def test_existing_absence_is_never_clicked(self):
        page = attendance_page()
        page["model"]["Rows"][1]["Cells"][1]["GlobalAbsenceTypeID"] = 3
        self.assertProblem(self.locate(page), "would REMOVE it")

    def test_mark_shown_on_the_page_but_not_in_the_data(self):
        # set after the page was loaded: the data of the page are old
        page = attendance_page()
        page["elements"][3]["children"] = [{"tag": "span", "text": " H "}]
        self.assertProblem(self.locate(page), "shows a mark")

    def test_other_reasons_to_stop(self):
        page = attendance_page()
        page["model"]["Rows"][1]["Cells"][1]["IsAvailable"] = False
        self.assertProblem(self.locate(page), "not listed in the group")
        page = attendance_page()
        page["model"]["Rows"][1]["Cells"][1]["ClassLessonID"] = L1
        self.assertProblem(self.locate(page), "cell of another lesson")
        page = attendance_page()
        page["model"]["Header"][1]["IsLessonEditable"] = False
        self.assertProblem(self.locate(page), "lesson is not editable")
        page = attendance_page()
        page["elements"].append({"rect": [100, 100, 200, 200]})
        self.assertProblem(self.locate(page), "covered")

    def test_unknown_student_or_lesson(self):
        self.assertProblem(self.locate(student=999), "no such student or lesson")
        self.assertProblem(self.locate(lesson=999), "no such student or lesson")

    def test_row_1_is_not_row_11(self):
        page = attendance_page(students=12)
        out = self.locate(page)
        self.assertEqual((out["ok"], out["y"]), (True, 130))
        page["elements"] = [e for e in page["elements"] if e["attrs"]["onclick"] != "dbClick(event, 1, 1)"]
        self.assertProblem(self.locate(page), "no table cell")


@unittest.skipUnless(NODE, "node is not installed")
class ScoreWindow(Case):
    T = {"mode": "modal", "student": S1, "lesson": L1, "group": G1}

    def locate(self, window=None, /, **t):
        page = grades_page()
        if window:
            page["elements"].append(window)
        return run(page, **{**self.T, **t})

    def test_window_of_the_cell(self):
        out = self.locate(score_window())
        self.assertEqual((out["ok"], out["problems"], out["pencil"], out["focused"]), (True, [], False, False))
        self.assertEqual((out["field"]["x"], out["field"]["y"]), (320, 320))

    def test_cross_of_the_window_not_the_icon_that_clears_the_grade(self):
        out = self.locate(score_window())
        self.assertEqual((out["close"]["x"], out["close"]["y"]), (490, 210))
        self.assertProblem(self.locate(score_window(close=False)), "no close button")

    def test_window_of_another_cell(self):
        for other, value in (({"student": S2}, S1), ({"lesson": L2}, L1), ({"group": G2}, G1)):
            with self.subTest(other):
                self.assertProblem(self.locate(score_window(**other)), f"the window is not of {value}")

    def test_no_window(self):
        self.assertProblem(self.locate(), "no open score window")

    def test_kind_of_window(self):
        thematic = score_window(kind="ScoreCalculated12")
        self.assertProblem(self.locate(thematic), "unexpected window type ScoreCalculated12")
        self.assertTrue(self.locate(thematic, window=["ScoreCalculated12"])["ok"])
        self.assertProblem(self.locate(score_window(), window=["ScoreCalculated12"]), "unexpected window type ScoreRegular12")

    def test_value_in_the_field(self):
        self.assertProblem(self.locate(score_window(value="7")), "shows '7', expected ''")
        self.assertTrue(self.locate(score_window(value="10"), value="10")["ok"])
        self.assertProblem(self.locate(score_window(value="1"), value="10"), "shows '1', expected '10'")
        self.assertProblem(self.locate(score_window(), value="10"), "shows '', expected '10'")
        self.assertProblem(self.locate(score_window(field=False)), "no score field")

    def test_pencil_is_reported(self):
        self.assertTrue(self.locate(score_window(pencil=True))["pencil"])

    def test_offer_of_recommended_grades_is_only_closed(self):
        out = self.locate(score_window(kind="ScoreAutoConfirmation"), window=["ScoreCalculated12"])
        self.assertProblem(out, "never apply it")
        self.assertEqual((out["offer"], out["close"]["x"]), (True, 490))
        self.assertNotIn("field", out)

    def test_grade_entered_after_the_page_was_loaded(self):
        # the data of the page still say "empty": stopped before the click, and by the window after it
        page = grades_page()
        page["elements"][0]["children"] = [{"attrs": {"class": "text-center"}, "children": [{"tag": "label", "text": " 7 "}]}]
        self.assertProblem(run(page, mode="cell", page="grades", student=S1, lesson=L1, group=G1), "shows a mark")
        self.assertTrue(run(page, mode="cell", page="grades", student=S1, lesson=L2, group=G2)["ok"])   # the next cell
        self.assertProblem(self.locate(score_window(value="7")), "shows '7', expected ''")


@unittest.skipUnless(NODE, "node is not installed")
class Focus(Case):
    """Keys typed outside the score field go to the journal table, which saves or deletes grades at once."""

    T = {"mode": "focus", "student": S1, "lesson": L1, "group": G1}

    def test_focus_in_the_field(self):
        page = grades_page()
        page["elements"].append(score_window(focused=True))
        out = run(page, **self.T)
        self.assertEqual((out["ok"], out["focused"]), (True, True))

    def test_focus_anywhere_else(self):
        page = grades_page()
        page["elements"].append(score_window())
        self.assertProblem(run(page, **self.T), "do not type")          # nothing has it
        page["elements"][0]["focused"] = True
        self.assertProblem(run(page, **self.T), "it is on td.table-td")  # a cell of the table

    def test_window_checks_stay(self):
        page = grades_page()
        page["elements"].append(score_window(student=S2, focused=True))
        self.assertProblem(run(page, **self.T), f"not of {S1}")
        self.assertProblem(run(grades_page(), **self.T), "no open score window")


@unittest.skipUnless(NODE, "node is not installed")
class Script(Case):
    def test_unknown_mode_or_page(self):
        self.assertProblem(run(grades_page(), mode="click"), "unknown T.mode")
        self.assertProblem(run(grades_page(), mode="cell", page="planning"), "unknown T.mode")

    def test_the_test_page_forbids_actions(self):
        # the page of these tests does throw on an action, so a passed test means that nothing was done
        code = SCRIPT.read_text(encoding="utf-8")
        for action in ("td.click();", 'fetch("/x");', "document.querySelector('td').value = '5';"):
            broken = re.sub(r"(      td\.scrollIntoView)", lambda m: "      " + action + "\n" + m[1], code, count=1)
            r = subprocess.run([NODE, "-e", RUNNER.read_text(encoding="utf-8").replace('fs.readFileSync(script, "utf8")', json.dumps(broken))],
                               input=json.dumps({"script": "", "T": GradesCell.T, "page": copy.deepcopy(grades_page())}), capture_output=True, text=True)
            self.assertNotEqual(r.returncode, 0, action)
            self.assertIn("must only read the page", r.stderr, action)


if __name__ == "__main__":
    unittest.main()
