"""Tests for scripts/journal_fill.py: the table, students matching, the plan, the check after writing.

All students are fictional.
"""
import contextlib
import copy
import io
import json
import sys
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _data  # noqa: E402,F401  (examples/data before the scripts are imported)
import journal_fill as J  # noqa: E402
import validate as V  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
COLLECT = ROOT / "skills/mriia-journal-fill/scripts/collect.js"
FMT = J.load_format()
SHORT = "\u041f"
ABS = "\u043d"
CLS = "9-\u0410"

# fictional students: table name -> Mriia full name
P1, M1 = "\u0406\u0432\u0430\u043d\u0435\u043d\u043a\u043e \u041f\u0435\u0442\u0440\u043e", "\u0406\u0432\u0430\u043d\u0435\u043d\u043a\u043e \u041f\u0435\u0442\u0440\u043e \u041e\u043b\u0435\u0433\u043e\u0432\u0438\u0447"
P2, M2 = "\u041a\u043e\u0432\u0430\u043b\u044c \u041e\u043b\u0435\u043d\u0430", "\u041a\u043e\u0432\u0430\u043b\u044c \u041e\u043b\u0435\u043d\u0430 \u0406\u0433\u043e\u0440\u0456\u0432\u043d\u0430"
P3, M3 = "\u041c\u0435\u043b\u044c\u043d\u0438\u043a \u0414\u0430\u0440\u0438\u043d\u0430", "\u041c\u0435\u043b\u044c\u043d\u0438\u043a \u0414\u0430\u0440\u0438\u043d\u0430 \u0421\u0435\u0440\u0433\u0456\u0457\u0432\u043d\u0430"
P4 = "\u0421\u0438\u0434\u043e\u0440\u0435\u043d\u043a\u043e \u0422\u0430\u0440\u0430\u0441"  # family form


def book(path, title="9\u0410", rows=None, dates=None, family_rows=(), extra=None):
    from openpyxl import Workbook
    from openpyxl.styles import PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = title
    dates = dates or [datetime(2026, 9, 4), datetime(2026, 9, 11), datetime(2026, 9, 18)]
    for i, d in enumerate(dates):
        ws.cell(1, 3 + i, i + 1)
        ws.cell(2, 3 + i, d)
    for r, (name, values) in enumerate(rows or [], start=3):
        ws.cell(r, 1, r - 2)
        ws.cell(r, 2, name)
        if r - 3 in family_rows:
            ws.cell(r, 2).fill = PatternFill("solid", fgColor="FFFFFF00")
        for i, v in enumerate(values):
            if v is not None:
                ws.cell(r, 3 + i, v)
    if extra:
        extra(ws)
    wb.save(path)


def grades(students, dates=("2026-09-04", "2026-09-11", "2026-09-18"), cls=CLS, editable=True):
    cols = [[d, 1000 + i, 2000 + i, SHORT, editable] for i, d in enumerate(dates)]
    return {"page": "grades", "class": cls, "group": "G2", "epy": 7, "class_id": 8, "values": {}, "cols": cols,
            "students": [{"id": pid, "name": name, "status": [], "cells": cells} for pid, name, cells in students], "errors": []}


def attendance(g, absent=(), not_listed=()):
    cols = [[c[0], c[1], c[4]] for c in g["cols"]]
    students = []
    for p in g["students"]:
        cells = []
        for j, c in enumerate(cols):
            if (p["id"], j) in absent:
                cells.append([j, 3, "\u041d", 1])
            elif (p["id"], j) in not_listed:
                cells.append([j, None, "", 0])
        students.append({"id": p["id"], "name": p["name"], "status": [], "cells": cells})
    return {"page": "attendance", "class": g["class"], "epy": g["epy"], "class_id": g["class_id"], "cols": cols,
            "students": students, "errors": []}


KOV = "\u041a\u043e\u0432\u0430\u043b\u0435\u043d\u043a\u043e \u0406\u0432\u0430\u043d"  # fictional

class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.xlsx = Path(self.tmp.name) / "book.xlsx"

    def tearDown(self):
        self.tmp.cleanup()

    def source(self, rows, **kw):
        book(self.xlsx, rows=rows, **kw)
        return J.read_source(self.xlsx, CLS, FMT)


class Names(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(J.norm_text("\u0414\u2019\u044f\u0447\u0443\u043a-\u0406\u0432\u0430\u043d\u0435\u043d\u043a\u043e  \u0406\u0440\u0438\u043d\u0430 (\u0441\u0456\u043c.\u0444\u043e\u0440\u043c\u0430)"), "\u0434\u044f\u0447\u0443\u043a \u0456\u0432\u0430\u043d\u0435\u043d\u043a\u043e \u0456\u0440\u0438\u043d\u0430")
        self.assertEqual(J.norm_text("Ko\u0432\u0430\u043b\u044c"), "\u043a\u043e\u0432\u0430\u043b\u044c")  # Latin K and o
        self.assertEqual(J.norm_class("6\u0410"), "6-\u0410")
        self.assertEqual(J.norm_class("6-B"), "6-\u0412")
        self.assertEqual(J.norm_class("11-\u0411"), "11-\u0411")

    def test_compare(self):
        self.assertEqual(J.compare(P1, M1)[0], "exact")
        self.assertEqual(J.compare("\u041f\u0435\u0442\u0440\u043e \u0406\u0432\u0430\u043d\u0435\u043d\u043a\u043e", M1)[0], "swapped")
        self.assertEqual(J.compare("\u0412\u0438\u0448\u043d\u044f \u0413\u0430\u0439\u043e\u0432\u0430 \u0417\u043b\u0430\u0442\u0430", "\u0412\u0438\u0448\u043d\u044f-\u0413\u0430\u0439\u043e\u0432\u0430 \u0417\u043b\u0430\u0442\u0430 \u0406\u0432\u0430\u043d\u0456\u0432\u043d\u0430")[0], "exact")
        kind, score = J.compare("\u041b\u0438\u0442\u0432\u0438\u043d\u0435\u043a\u043e \u041e\u0441\u0442\u0430\u043f", "\u041b\u0438\u0442\u0432\u0438\u043d\u0435\u043d\u043a\u043e \u041e\u0441\u0442\u0430\u043f \u0410\u043d\u0434\u0440\u0456\u0439\u043e\u0432\u0438\u0447")
        self.assertEqual(kind, "typo")
        self.assertGreaterEqual(score, FMT["part_ratio"])
        kind, score = J.compare("\u0406\u0432\u0430\u043d\u0435\u043d\u043a\u043e \u041c\u0430\u0440\u0456\u044f", "\u0406\u0432\u0430\u043d\u0435\u043d\u043a\u043e \u041c\u0438\u0440\u043e\u0441\u043b\u0430\u0432\u0430 \u041f\u0435\u0442\u0440\u0456\u0432\u043d\u0430")
        self.assertLess(score, FMT["part_ratio"])  # same surname, other first name: not a typo


class Source(Base):
    def test_values_dates_family_marker(self):
        def extra(ws):
            ws.cell(7, 2, "")
            ws.cell(8, 2, FMT["end_marker"] + ": ...")
            ws.cell(9, 2, "\u041d\u0435 \u0443\u0447\u0435\u043d\u044c")
        src = self.source([(P1, [10, ABS, None]), (P2, ["9", "\u041d", 12.0]), (P4 + " (\u0441\u0456\u043c.\u0444\u043e\u0440\u043c\u0430)", [7, None, None]),
                           (P3, [8.5, "10\u043d", "H"])], family_rows=(2,), extra=extra)
        self.assertEqual([d["date"] for d in src["dates"]], ["2026-09-04", "2026-09-11", "2026-09-18"])
        self.assertEqual([s["name"] for s in src["students"]], [P1, P2, P4, P3])
        self.assertEqual([s["family"] for s in src["students"]], [False, False, True, False])
        self.assertEqual(src["students"][0]["values"]["2026-09-04"], {"kind": "grade", "value": "10", "cell": "C3"})
        self.assertEqual(src["students"][1]["values"]["2026-09-11"]["kind"], "absent")
        self.assertEqual(src["students"][1]["values"]["2026-09-18"]["value"], "12")
        self.assertEqual(sorted(i["raw"] for i in src["invalid"]), ["10\u043d", "8.5", "H"])

    def test_out_of_range_and_text_date(self):
        def extra(ws):
            ws.cell(2, 6, "09/25")  # a text date: never guessed
            ws.cell(3, 6, 9)
        src = self.source([(P1, [0, 13, 12])], extra=extra)
        self.assertEqual(sorted(i["raw"] for i in src["invalid"] if i["problem"] == "value"), ["0", "13"])
        self.assertEqual(src["errors"][0]["problem"], "date_not_a_date")
        self.assertIn({"cell": "F3", "name": P1, "date": None, "raw": "9", "problem": "no_date"}, src["invalid"])

    def test_date_value_not_text(self):
        """The table shows 09/04 (MM/DD); the value is 4 September, never 9 April."""
        src = self.source([(P1, [10])], dates=[datetime(2026, 9, 4)])
        self.assertEqual(src["dates"][0]["date"], "2026-09-04")

    def test_sheet_title(self):
        book(self.xlsx, title="9-A", rows=[(P1, [10])])  # Latin A
        self.assertEqual(J.read_source(self.xlsx, CLS, FMT)["sheet"], "9-A")
        with self.assertRaises(SystemExit):
            J.read_source(self.xlsx, "9-\u0411", FMT)


class SourceMarks(Base):
    def test_service_marks_and_notes(self):
        src = self.source([(P1, ["*", "\u0437\u0430\u0443\u0432", "x"]), (P2, ["10 *", "\u041d", None])])
        self.assertEqual(src["skipped_marks"], 1)
        self.assertEqual(sorted(n["raw"] for n in src["notes"]), ["x", "\u0437\u0430\u0443\u0432"])
        self.assertEqual([i["raw"] for i in src["invalid"]], ["10 *"])
        self.assertEqual(src["students"][0]["values"], {})

    def test_thematic_column_by_fill_or_note(self):
        from openpyxl.comments import Comment
        from openpyxl.styles import PatternFill

        def extra(ws):
            ws.cell(2, 4).fill = PatternFill("solid", fgColor=FMT["thematic_fill"])
            ws.cell(2, 5).comment = Comment(FMT["thematic_note"] + " (x)", "t")
        src = self.source([(P1, [10, 9, 8])], extra=extra)
        self.assertEqual([d["thematic"] for d in src["dates"]], [False, True, True])

    def test_average_column_is_skipped(self):
        # the average column right after the names (journal-book.md, section 8a): its header in the date row, values of a formula
        def extra(ws):
            ws.insert_cols(3)
            ws.cell(2, 3, FMT["average_header"])
            ws.cell(3, 3, 9.5)
            ws.cell(4, 3, "\u2014")
        src = self.source([(P1, [10, 9, None]), (P2, [None, ABS, None])], extra=extra)
        self.assertEqual(src["errors"], [])
        self.assertEqual(src["invalid"], [])
        self.assertEqual(src["notes"], [])
        self.assertEqual([d["col"] for d in src["dates"]], ["D", "E", "F"])
        self.assertEqual(src["students"][0]["values"]["2026-09-04"]["cell"], "D3")
        self.assertNotIn("C3", src["filled"])
        self.assertNotIn("C4", src["filled"])

    def test_semester_column_is_skipped(self):
        # semester grades after the last lesson (journal-book.md, section 8b): neither marks of a lesson nor a date error
        def extra(ws):
            ws.cell(2, 6, FMT["semester_header"])
            ws.cell(3, 6, 9)
        src = self.source([(P1, [10, 9, None])], extra=extra)
        self.assertEqual((src["errors"], src["invalid"], src["notes"]), ([], [], []))
        self.assertEqual([d["col"] for d in src["dates"]], ["C", "D", "E"])
        self.assertNotIn("F3", src["filled"])
        self.assertEqual(src["students"][0]["thematic"], {})

    def test_no_thematic_settings_mark_no_column(self):
        book(self.xlsx, rows=[(P1, [10, 9, 8])])
        for drop in (("thematic_fill",), ("thematic_note",), ("thematic_fill", "thematic_note")):
            fmt = {k: v for k, v in FMT.items() if k not in drop}
            src = J.read_source(self.xlsx, CLS, fmt)
            self.assertEqual([d["thematic"] for d in src["dates"]], [False, False, False], drop)


class Roster(Base):
    def test_one_to_one(self):
        src = self.source([(P1, []), (P2, []), (P4, [])], family_rows=(2,))
        g = grades([(1, M1, []), (2, M2, [])])
        rep, pairs = J.roster(src, g, "2026-09-20", FMT)
        self.assertTrue(rep["ok"])
        self.assertEqual(len(pairs), 2)
        self.assertEqual(rep["family_not_in_mriia"], [P4])

    def test_typo_pair_is_shown(self):
        src = self.source([("\u041b\u0438\u0442\u0432\u0438\u043d\u0435\u043a\u043e \u041e\u0441\u0442\u0430\u043f", []), (P2, [])])
        g = grades([(1, "\u041b\u0438\u0442\u0432\u0438\u043d\u0435\u043d\u043a\u043e \u041e\u0441\u0442\u0430\u043f \u0410\u043d\u0434\u0440\u0456\u0439\u043e\u0432\u0438\u0447", []), (2, M2, [])])
        rep, _ = J.roster(src, g, "2026-09-20", FMT)
        self.assertTrue(rep["ok"])
        self.assertEqual([p["kind"] for p in rep["pairs"]], ["exact", "typo"])

    def test_missing_student_waits(self):
        """A table student missing in the group does not block the others (decision of the teacher 24.11.2026)."""
        src = self.source([(P1, []), (P2, []), (P3, [])])
        g = grades([(1, M1, []), (2, M2, [])])
        rep, _ = J.roster(src, g, "2026-09-20", FMT)
        self.assertTrue(rep["ok"])
        self.assertFalse(rep["complete"])
        self.assertEqual([p["name"] for p in rep["only_in_table"]], [P3])

    def test_extra_mriia_student_is_allowed(self):
        """The table is a subset of the group: marks may be entered, the extra student gets none."""
        src = self.source([(P1, [10, None, None])])
        g = grades([(1, M1, []), (2, M2, [[0, "7", ""]])])
        rep, _ = J.roster(src, g, "2026-09-20", FMT)
        self.assertTrue(rep["ok"])
        self.assertFalse(rep["exact"])
        self.assertEqual(rep["only_in_mriia"], [{"student_id": 2, "name": M2}])
        pl = J.plan(src, g, None, None, None, "2026-09-20", FMT, [SHORT])
        self.assertEqual([(a["student_id"], a["value"]) for a in pl["add"]], [(1, "10")])
        self.assertEqual(pl["only_in_mriia"], [])

    def test_not_listed_student_is_inactive(self):
        src = self.source([(P1, [])])
        g = grades([(1, M1, []), (2, M2, [[0, None, "x"], [1, None, "x"], [2, None, "x"]])])
        rep, _ = J.roster(src, g, "2026-09-20", FMT)
        self.assertTrue(rep["ok"])
        self.assertEqual(rep["inactive_in_mriia"], 1)
        src = self.source([(P1, []), (P2, [])])
        rep, _ = J.roster(src, g, "2026-09-20", FMT)
        self.assertFalse(rep["complete"])
        self.assertTrue(rep["only_in_table"][0]["in_mriia_but_not_listed"])

    def test_typo_pair_next_to_extra_student_waits(self):
        src = self.source([("\u041a\u043e\u0432\u0430\u043b\u0435\u043d\u043a\u043e \u0406\u0432\u0430\u043d", [])])
        g = grades([(1, "\u041a\u043e\u0432\u0430\u043b\u0435\u043d\u043a\u043e \u0406\u0432\u0430\u043d\u043d\u0430 \u041f\u0435\u0442\u0440\u0456\u0432\u043d\u0430", []), (2, "\u041a\u043e\u0432\u0430\u043b\u0435\u043d\u043a\u043e \u0406\u043e\u043d \u041f\u0435\u0442\u0440\u043e\u0432\u0438\u0447", [])])
        rep, pairs = J.roster(src, g, "2026-09-20", FMT)
        self.assertTrue(rep["ok"])
        self.assertFalse(rep["complete"])
        self.assertTrue(rep["typo_with_extra"])
        self.assertEqual(len(rep["unconfirmed"]), 1)
        self.assertEqual(pairs, [])

    def test_ambiguous_stops(self):
        src = self.source([(KOV, [])])
        g = grades([(1, KOV + "\u043d \u041f", []), (2, "\u041a\u043e\u0432\u0430\u043b\u0435\u043d\u043a\u043e \u0406\u0432\u0430\u0430\u043d \u041f", [])])
        rep, _ = J.roster(src, g, "2026-09-20", FMT)
        self.assertFalse(rep["ok"])
        self.assertEqual(len(rep["ambiguous"]), 1)


class Plan(Base):
    def plan(self, rows, students, att=None, **kw):
        src = self.source(rows, family_rows=kw.pop("family_rows", ()))
        g = grades(students, **kw.pop("gkw", {}))
        a = att(g) if att else None
        return J.plan(src, g, a, kw.pop("start", None), kw.pop("end", None), kw.pop("today", "2026-09-20"), FMT, [SHORT])

    def test_adds_only_new(self):
        pl = self.plan([(P1, [10, ABS, None]), (P2, [9, None, 8])],
                       [(1, M1, [[0, "10", ""]]), (2, M2, [[2, "7", ""]])])
        self.assertTrue(pl["ok"])
        self.assertEqual([(a["student_id"], a["date"], a["kind"], a["value"]) for a in pl["add"]],
                         [(1, "2026-09-11", "absent", ABS), (2, "2026-09-04", "grade", "9")])
        self.assertEqual(pl["same"], 1)
        self.assertEqual([(c["student_id"], c["reason"]) for c in pl["conflicts"]], [(2, "other_score")])

    def test_conflicts_are_never_added(self):
        pl = self.plan([(P1, [10, ABS, 9])], [(1, M1, [[0, None, "x"], [1, "8", ""], [2, None, "a"]])],
                       att=lambda g: attendance(g, absent={(1, 2)}, not_listed={(1, 0)}))
        self.assertEqual(pl["add"], [])
        self.assertEqual(sorted(c["reason"] for c in pl["conflicts"]), ["absent_in_mriia", "not_listed", "score_in_mriia"])

    def test_comment_in_mriia_is_a_conflict(self):
        pl = self.plan([(P1, [10, None, None])], [(1, M1, [[0, None, "c"]])])
        self.assertEqual(pl["add"], [])
        self.assertEqual([c["reason"] for c in pl["conflicts"]], ["comment_in_mriia"])

    def test_thematic_grade_not_entered_absence_is(self):
        from openpyxl.styles import PatternFill
        book(self.xlsx, rows=[(P1, [10, 9, None]), (P2, [8, ABS, None])],
             extra=lambda ws: setattr(ws.cell(2, 4), "fill", PatternFill("solid", fgColor=FMT["thematic_fill"])))
        src = J.read_source(self.xlsx, CLS, FMT)
        pl = J.plan(src, grades([(1, M1, []), (2, M2, [])]), None, None, None, "2026-09-20", FMT, [SHORT])
        self.assertEqual([(a["student_id"], a["date"], a["kind"]) for a in pl["add"]],
                         [(1, "2026-09-04", "grade"), (2, "2026-09-04", "grade"), (2, "2026-09-11", "absent")])
        self.assertEqual([(x["student_id"], x["table"]) for x in pl["thematic"]], [(1, "9")])

    def test_grades_off_parallel_enters_absences_only(self):
        book(self.xlsx, title="4" + "\u0412", rows=[(P1, [10, ABS, None]), (P2, [9, None, ABS])])
        src = J.read_source(self.xlsx, "4-" + "\u0412", FMT)
        g = grades([(1, M1, []), (2, M2, [])], cls="4-" + "\u0412")
        pl = J.plan(src, g, None, None, None, "2026-09-20", {**FMT, "grades_off_parallels": [3, 4]}, [SHORT])
        self.assertEqual([(a["student_id"], a["kind"]) for a in pl["add"]], [(1, "absent"), (2, "absent")])
        self.assertEqual(pl["grades_off"], 2)
        self.assertEqual(J.load_format()["grades_off_parallels"], [3, 4])

    def test_other_grade_column_keeps_absences(self):
        src = self.source([(P1, [10, ABS, None])])
        g = grades([(1, M1, [])])
        for c in g["cols"]:
            c[3] = SHORT + " (x)"
        pl = J.plan(src, g, None, None, None, "2026-09-20", FMT, [SHORT])
        self.assertEqual([(a["date"], a["kind"]) for a in pl["add"]], [("2026-09-11", "absent")])
        self.assertIn({"date": "2026-09-04", "reason": "grade_column_missing"}, pl["skipped"])

    def test_only_in_mriia_is_kept(self):
        pl = self.plan([(P1, [None, None, None])], [(1, M1, [[0, "10", ""], [1, None, "a"]])],
                       att=lambda g: attendance(g, absent={(1, 1)}))
        self.assertEqual(len(pl["only_in_mriia"]), 2)
        self.assertEqual(pl["add"], [])

    def test_family_form_not_entered(self):
        pl = self.plan([(P1, [10, None, None]), (P4, [7, 8, None])], [(1, M1, []), (4, P4 + " \u0406\u0433\u043e\u0440\u043e\u0432\u0438\u0447", [])], family_rows=(1,))
        self.assertTrue(pl["ok"])
        self.assertEqual([a["student_id"] for a in pl["add"]], [1])
        self.assertEqual(pl["family_values"], 2)

    def test_period_and_future(self):
        pl = self.plan([(P1, [10, 9, 8])], [(1, M1, [])], today="2026-09-12")
        self.assertEqual([a["date"] for a in pl["add"]], ["2026-09-04", "2026-09-11"])
        pl = self.plan([(P1, [10, 9, 8])], [(1, M1, [])], start="2026-09-10", end="2026-12-31", today="2026-09-30")
        self.assertEqual([a["date"] for a in pl["add"]], ["2026-09-11", "2026-09-18"])

    def test_dates_not_in_mriia(self):
        pl = self.plan([(P1, [10, 9, 8])], [(1, M1, [])], gkw={"dates": ("2026-09-04", "2026-09-18", "2026-09-19")})
        self.assertEqual([a["date"] for a in pl["add"]], ["2026-09-04", "2026-09-18"])
        self.assertEqual(pl["skipped"], [{"date": "2026-09-11", "reason": "no_lesson_in_mriia"}])
        self.assertEqual(pl["mriia_dates_without_column"], ["2026-09-19"])

    def test_not_editable_lesson(self):
        pl = self.plan([(P1, [10, 9, 8])], [(1, M1, [])], gkw={"editable": False})
        self.assertEqual(pl["add"], [])
        self.assertEqual({s["reason"] for s in pl["skipped"]}, {"lesson_not_editable"})

    def test_missing_student_marks_wait(self):
        pl = self.plan([(P1, [10, None, None]), (P3, [7, ABS, None])], [(1, M1, [])])
        self.assertTrue(pl["ok"])
        self.assertEqual([(a["student_id"], a["value"]) for a in pl["add"]], [(1, "10")])
        self.assertEqual([(m["sheet"], [(x["kind"], x["value"]) for x in m["marks"]]) for m in pl["missing_students"]],
                         [(P3, [("grade", "7"), ("absent", ABS)])])

    def test_ambiguous_blocks_everything(self):
        src = self.source([(P1, [10, None, None]), (KOV, [9, None, None])])
        g = grades([(1, M1, []), (2, KOV + "\u043d \u041f", []), (3, "\u041a\u043e\u0432\u0430\u043b\u0435\u043d\u043a\u043e \u0406\u0432\u0430\u0430\u043d \u041f", [])])
        pl = J.plan(src, g, None, None, None, "2026-09-20", FMT, [SHORT])
        self.assertFalse(pl["ok"])
        self.assertEqual(pl["add"], [])

    def test_typo_pair_marks_wait_for_the_teacher(self):
        src = self.source([(P1, [10, None, None]), (KOV, [9, None, None])])
        g = grades([(1, M1, []), (2, "\u041a\u043e\u0432\u0430\u043b\u0435\u043d\u043a\u043e \u0406\u0432\u0430\u043d\u043d\u0430 \u041f\u0435\u0442\u0440\u0456\u0432\u043d\u0430", []), (3, M3, [])])
        pl = J.plan(src, g, None, None, None, "2026-09-20", FMT, [SHORT])
        self.assertTrue(pl["ok"])
        self.assertEqual([(a["student_id"], a["value"]) for a in pl["add"]], [(1, "10")])
        self.assertEqual([(m["sheet"], m["reason"]) for m in pl["missing_students"]], [(KOV, "pair")])

    def test_student_who_left_the_group_does_not_block(self):
        src = self.source([(P1, [None, ABS, None])])
        g = grades([(1, M1, [[1, None, "a"]])])
        a = attendance(g, absent={(1, 1)})
        a["students"].append({"id": 9, "name": M3, "status": [], "cells": [[0, 1, "X", 0], [1, None, "", 0]]})
        pl = J.plan(src, g, a, None, None, "2026-09-20", FMT, [SHORT])
        self.assertEqual((pl["ok"], pl["errors"]), (True, []))

    def test_pages_must_agree(self):
        pl = self.plan([(P1, [10, None, None])], [(1, M1, [[1, None, "a"]])], att=lambda g: attendance(g))
        self.assertFalse(pl["ok"])
        self.assertEqual(pl["add"], [])
        self.assertTrue(pl["errors"])

    def test_other_class_journal(self):
        pl = self.plan([(P1, [10, None, None])], [(1, M1, [])], gkw={"cls": "9-\u0411"})
        self.assertFalse(pl["ok"])
        self.assertEqual(pl["add"], [])


class Verify(Base):
    def setUp(self):
        super().setUp()
        src = self.source([(P1, [10, ABS, None]), (P2, [9, None, None])])
        self.g = grades([(1, M1, []), (2, M2, [[2, "7", ""]])])
        self.a = attendance(self.g)
        self.pl = json.loads(json.dumps(J.plan(src, self.g, self.a, None, None, "2026-09-20", FMT, [SHORT])))

    def after(self, extra=()):
        g = copy.deepcopy(self.g)
        for pid, j, score, flags in [(1, 0, "10", ""), (1, 1, None, "a"), (2, 0, "9", "")] + list(extra):
            for p in g["students"]:
                if p["id"] == pid:
                    p["cells"] = [c for c in p["cells"] if c[0] != j] + [[j, score, flags]]
        return g, attendance(g, absent={(p["id"], c[0]) for p in g["students"] for c in p["cells"] if "a" in c[2]})

    def test_exactly_planned(self):
        g, a = self.after()
        self.assertEqual(J.verify(self.pl, g, a), [])

    def test_extra_change_is_found(self):
        g, a = self.after(extra=[(2, 1, "11", "")])
        problems = J.verify(self.pl, g, a)
        self.assertEqual([(p["student_id"], p["found"]) for p in problems], [(2, ["11", False])])

    def test_missing_or_wrong_value_is_found(self):
        g, a = self.after(extra=[(2, 0, "8", "")])
        self.assertEqual(len(J.verify(self.pl, g, a)), 1)
        g, a = self.after(extra=[(2, 2, None, "")])  # an old score disappeared
        self.assertEqual(len(J.verify(self.pl, g, a)), 1)

    def test_stopped_lists_what_was_not_entered(self):
        g, a = self.after(extra=[(2, 0, None, "")])  # the grade of student 2 was not entered
        self.assertEqual(len(J.verify(self.pl, g, a)), 1)
        found = J.verify(self.pl, g, a, stopped=True)
        self.assertEqual([(p["student_id"], p.get("not_entered")) for p in found], [(2, True)])

    def test_stopped_still_finds_a_wrong_cell(self):
        g, a = self.after(extra=[(2, 0, "8", "")])  # entered, but not the planned value
        self.assertEqual([p.get("not_entered") for p in J.verify(self.pl, g, a, stopped=True)], [None])
        g, a = self.after(extra=[(2, 1, "9", "")])  # digits in a cell that was not planned
        self.assertEqual([p.get("not_entered") for p in J.verify(self.pl, g, a, stopped=True)], [None])

    def test_stopped_absence_not_entered(self):
        g, _ = self.after()
        a = attendance(g, absent=set())  # the absence did not reach the attendance page
        found = J.verify(self.pl, g, a, stopped=True)
        self.assertTrue(found)
        self.assertTrue(all(p.get("not_entered") for p in found if p.get("attendance")))


class SourceFormat(unittest.TestCase):
    def setUp(self):
        V.errors.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_example_files_are_valid(self):
        V.check_journal_source()
        self.assertEqual(V.errors, [])

    def test_errors(self):
        text = J.SOURCE.read_text(encoding="utf-8")
        for old, new in (("first_row: 3", "first_row: 2"), ("name_col: B", "name_col: 2"), ("grade_max: 12", "grade_max: x"),
                         ("match_ratio: 0.85", "match_ratio: 2"), ("family_fill: FFFFFF00", "family_fill: yellow"), ("thematic_fill: FFE0BFF2", "thematic_fill: lilac"), ("grades_off_parallels: [3, 4]", "grades_off_parallels: [3, x]")):
            with self.subTest(change=new):
                V.errors.clear()
                path = Path(self.tmp.name) / "journal-source.md"
                path.write_text(text.replace(old, new), encoding="utf-8")
                V.check_journal_source(path)
                self.assertEqual(len(V.errors), 1, V.errors)

    def test_book_of_another_table_warns(self):
        V.warnings.clear()
        d = Path(self.tmp.name)
        (d / "journal-source.md").write_text(J.SOURCE.read_text(encoding="utf-8"), encoding="utf-8")
        (d / "journal-book.md").write_text("---\nsource_id: other\n---\n", encoding="utf-8")
        V.check_journal_source(d / "journal-source.md")
        self.assertEqual((len(V.errors), len(V.warnings)), (0, 1))
        V.warnings.clear()

    def test_grade_columns_required(self):
        path = Path(self.tmp.name) / "mriia.md"
        path.write_text("---\nplan_rows: 1\n---\n", encoding="utf-8")
        V.check_journal_source(mriia=path)
        self.assertEqual(len(V.errors), 1)


class SemesterSettings(unittest.TestCase):
    def test_errors(self):
        self.addCleanup(V.errors.clear)
        text = J.MRIIA.read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "mriia.md"
            for key in (None, "journal_semester_option", "journal_semester_adjusted_option", "journal_semester_adjusted_columns"):
                with self.subTest(key=key):
                    V.errors.clear()
                    path.write_text("\n".join(line for line in text.split("\n") if not (key and line.startswith(key + ":"))), encoding="utf-8")
                    V.check_journal_source(mriia=path)
                    self.assertEqual(len(V.errors), 1 if key else 0, V.errors)


class VerifyOtherColumn(Base):
    def test_absence_without_current_grade_column(self):
        src = self.source([(P1, [None, ABS, None])])
        g = grades([(1, M1, [])])
        for c in g["cols"]:
            c[3] = SHORT + " (x)"
        pl = json.loads(json.dumps(J.plan(src, g, None, None, None, "2026-09-20", FMT, [SHORT])))
        after = copy.deepcopy(g)
        after["students"][0]["cells"] = [[1, None, "a"]]
        self.assertEqual(J.verify(pl, after), [])
        self.assertEqual(len(J.verify(pl, g)), 1)


class VerifyAddedColumns(Base):
    """An absence on a lesson that also has thematic, semester and adjusted columns: Mriia shows it in the current one only."""

    def setUp(self):
        super().setUp()
        config = J.thematic_config()
        self.g = grades([(1, M1, [])])
        for i, short in enumerate([config["columns"][0], *config["semester"][:2]]):
            self.g["cols"].insert(2 + i, ["2026-09-11", 1001, 3000 + i, short, True])
        src = self.source([(P1, [None, ABS, None])])
        self.pl = json.loads(json.dumps(J.plan(src, self.g, attendance(self.g), None, None, "2026-09-20", FMT, [SHORT])))

    def after(self, *cells):
        g = copy.deepcopy(self.g)
        g["students"][0]["cells"] = [[j, None, "a"] for j in cells]
        return g

    def test_absence_only_in_the_current_column(self):
        self.assertEqual([a["kind"] for a in self.pl["add"]], ["absent"])
        self.assertEqual(J.verify(self.pl, self.after(1)), [])

    def test_absence_that_was_not_entered_is_found(self):
        self.assertEqual([p["score_group"] for p in J.verify(self.pl, self.after())], [2001])

    def test_absence_in_an_added_column_is_a_difference(self):
        self.assertEqual([p["score_group"] for p in J.verify(self.pl, self.after(1, 2))], [3000])


class Collector(unittest.TestCase):
    def test_collector_is_read_only(self):
        js = COLLECT.read_text(encoding="utf-8")
        for word in ("fetch(", "XMLHttpRequest", "$.ajax", ".click(", "dispatchEvent", "change-class", "submit"):
            self.assertNotIn(word, js)
        self.assertIn("window.__jfill", js)


class Cli(Base):
    def test_plan_exit_code(self):
        book(self.xlsx, rows=[(P1, [10, None, None])])
        d = Path(self.tmp.name)
        quiet = contextlib.redirect_stdout(io.StringIO())
        quiet.__enter__()
        self.addCleanup(quiet.__exit__, None, None, None)
        J.main(["source", str(self.xlsx), CLS, "--out", str(d / "s.json")])
        (d / "g.json").write_text(json.dumps(grades([(1, M1, [])])), encoding="utf-8")
        (d / "g2.json").write_text(json.dumps(grades([(1, M1, []), (2, M2, [])])), encoding="utf-8")
        self.assertEqual(J.main(["plan", str(d / "s.json"), str(d / "g.json"), "--today", "2026-09-20", "--out", str(d / "p.json")]), 0)
        self.assertEqual(J.main(["plan", str(d / "s.json"), str(d / "g2.json"), "--today", "2026-09-20"]), 0)  # subset
        (d / "g3.json").write_text(json.dumps(grades([(2, M2, [])])), encoding="utf-8")
        self.assertEqual(J.main(["plan", str(d / "s.json"), str(d / "g3.json"), "--today", "2026-09-20"]), 0)  # student missing: his marks wait
        self.assertEqual(J.main(["verify", str(d / "p.json"), str(d / "g.json")]), 3)  # the grade is not in Mriia yet
        self.assertEqual(J.main(["verify", str(d / "p.json"), str(d / "g.json"), "--stopped"]), 0)  # stopped before it: not entered


class Dates(unittest.TestCase):
    """Dates are compared as text: only real YYYY-MM-DD dates are accepted."""

    def test_good_date_passes(self):
        self.assertEqual(J.iso_day("2026-11-05"), "2026-11-05")
        self.assertIsNone(J.iso_day(None))

    def test_unpadded_or_impossible_dates_stop(self):
        for bad in ("2026-11-5", "05.11.2026", "20261105", "2026-02-30", "2026-11-05x"):
            with self.assertRaises(SystemExit, msg=bad):
                J.iso_day(bad, "--to")

    def test_cli_refuses_a_bad_period(self):
        for args in (["--to", "2026-11-5"], ["--from", "2026-11-10", "--to", "2026-11-01"], ["--today", "4.12.2026"]):
            with self.assertRaises(SystemExit, msg=args):
                J.main(["plan", "s.json", "g.json"] + args)

    def test_plan_refuses_a_bad_period(self):
        with self.assertRaises(SystemExit):
            J.plan({}, {}, None, "2026-11-5", None, "2026-12-04")


def split_book(path, rows):
    """The layout of Mriia: 04.09, 11.09 (lesson) + 11.09 (thematic column right of it), 18.09."""
    from openpyxl.styles import PatternFill
    book(path, rows=rows, dates=[datetime(2026, 9, 4), datetime(2026, 9, 11), datetime(2026, 9, 11), datetime(2026, 9, 18)],
         extra=lambda ws: setattr(ws.cell(2, 5), "fill", PatternFill("solid", fgColor=FMT["thematic_fill"])))


class SplitThematicColumn(Base):
    """A thematic date with its own lesson column and a separate thematic column next to it."""

    def test_source_keeps_lesson_and_thematic_marks_apart(self):
        split_book(self.xlsx, [(P1, [10, 7, 9, None]), (P2, [None, ABS, None, 8]), (P3, [None, None, ABS, None])])
        src = J.read_source(self.xlsx, CLS, FMT)
        self.assertEqual(src["errors"], [])
        self.assertEqual([(d["date"], d["thematic"]) for d in src["dates"]],
                         [("2026-09-04", False), ("2026-09-11", False), ("2026-09-11", True), ("2026-09-18", False)])
        p1, p2, p3 = src["students"]
        self.assertEqual((p1["values"]["2026-09-11"]["value"], p1["thematic"]["2026-09-11"]["value"]), ("7", "9"))
        self.assertEqual((p2["values"]["2026-09-11"]["kind"], p2["thematic"]), ("absent", {}))
        # an absence in the thematic column is an absence of the lesson
        self.assertEqual((p3["values"]["2026-09-11"]["kind"], p3["values"]["2026-09-11"]["cell"]), ("absent", "E5"))

    def test_absence_in_thematic_column_with_grade_of_lesson_is_invalid(self):
        split_book(self.xlsx, [(P1, [None, 7, ABS, None])])
        src = J.read_source(self.xlsx, CLS, FMT)
        self.assertEqual([(i["cell"], i["problem"]) for i in src["invalid"]], [("E3", "absent_and_grade")])
        self.assertEqual(src["students"][0]["values"]["2026-09-11"]["value"], "7")

    def test_two_lesson_columns_of_one_date_are_an_error(self):
        book(self.xlsx, rows=[(P1, [10, 9, 8])], dates=[datetime(2026, 9, 4), datetime(2026, 9, 4), datetime(2026, 9, 11)])
        src = J.read_source(self.xlsx, CLS, FMT)
        self.assertEqual([(e["cell"], e["problem"]) for e in src["errors"]], [("D2", "date_twice")])

    def test_current_plan_enters_the_lesson_grade_and_reports_the_thematic_one(self):
        split_book(self.xlsx, [(P1, [10, 7, 9, None]), (P2, [None, ABS, None, None])])
        src = J.read_source(self.xlsx, CLS, FMT)
        pl = J.plan(src, grades([(1, M1, []), (2, M2, [])]), None, None, None, "2026-09-20", FMT, [SHORT])
        self.assertEqual([(a["student_id"], a["date"], a["kind"], a["value"], a["cell"]) for a in pl["add"]],
                         [(1, "2026-09-04", "grade", "10", "C3"), (1, "2026-09-11", "grade", "7", "D3"), (2, "2026-09-11", "absent", ABS, "D4")])
        self.assertEqual([(x["student_id"], x["table"], x["cell"]) for x in pl["thematic"]], [(1, "9", "E3")])

    def test_thematic_plan_takes_the_thematic_column_only(self):
        split_book(self.xlsx, [(P1, [10, 7, 9, None]), (P2, [None, ABS, None, None])])
        src = J.read_source(self.xlsx, CLS, FMT)
        pl = J.plan(src, grades([(1, M1, []), (2, M2, [])]), None, None, None, "2026-09-20", FMT, [SHORT], thematic=THEMATIC)
        self.assertEqual([(a["student_id"], a["date"], a["value"], a["cell"], a.get("needs_column")) for a in pl["add"]],
                         [(1, "2026-09-11", "9", "E3", True)])
        self.assertEqual([c["date"] for c in pl["columns_to_add"]], ["2026-09-11"])

    def test_missing_student_marks_tell_thematic_ones(self):
        split_book(self.xlsx, [(P1, [10, 7, 9, None]), (P2, [None, None, None, None])])
        src = J.read_source(self.xlsx, CLS, FMT)
        g = grades([(2, M2, [])])
        pl = J.plan(src, g, None, None, None, "2026-09-20", FMT, [SHORT])
        tpl = J.plan(src, g, None, None, None, "2026-09-20", FMT, [SHORT], thematic=THEMATIC)
        self.assertEqual([(m["date"], m["value"], m["thematic"]) for m in pl["missing_students"][0]["marks"]],
                         [("2026-09-04", "10", False), ("2026-09-11", "7", False), ("2026-09-11", "9", True)])
        self.assertEqual([(m["date"], m["value"]) for m in tpl["missing_students"][0]["marks"]], [("2026-09-11", "9")])


THEMATIC = {"option": ["Opt", "Opt2"], "columns": ["T"], "include": ["S1 | S1b", "S2"]}


class ThematicPlan(Base):
    """plan --thematic: thematic grades into the thematic column of the lesson, never into the current-grade one."""

    def src(self, rows, title="9\u0410", cls=CLS):
        from openpyxl.styles import PatternFill
        book(self.xlsx, title=title, rows=rows,
             extra=lambda ws: setattr(ws.cell(2, 4), "fill", PatternFill("solid", fgColor=FMT["thematic_fill"])))
        return J.read_source(self.xlsx, cls, FMT)

    def plan(self, src, g, att=None, cfg=THEMATIC):
        return J.plan(src, g, att, None, None, "2026-09-20", FMT, [SHORT], thematic=cfg)

    def test_column_missing_is_listed_and_grades_wait_for_it(self):
        src = self.src([(P1, [10, 9, None]), (P2, [8, ABS, None])])
        g = grades([(1, M1, [[1, "9", ""]]), (2, M2, [])])
        pl = self.plan(src, g)
        self.assertTrue(pl["ok"])
        self.assertEqual(pl["mode"], "thematic")
        self.assertEqual([(c["date"], c["lesson"], c["semester"], c["include"], c["option"]) for c in pl["columns_to_add"]],
                         [("2026-09-11", 1001, 1, ["S1", "S1b"], ["Opt", "Opt2"])])
        # only the thematic date; the score of the current-grade column is not compared; the absence is not touched
        self.assertEqual([(a["student_id"], a["date"], a["value"], a["score_group"], a.get("needs_column")) for a in pl["add"]],
                         [(1, "2026-09-11", "9", None, True)])
        self.assertEqual(pl["mriia_dates_without_column"], [])

    def test_no_column_without_grades(self):
        src = self.src([(P1, [10, None, None]), (P2, [8, ABS, None])])
        g = grades([(1, M1, [[1, None, "a"]]), (2, M2, [])])
        pl = self.plan(src, g)
        self.assertEqual((pl["add"], pl["columns_to_add"], pl["only_in_mriia"]), ([], [], []))
        self.assertIn({"date": "2026-09-11", "reason": "no_new_grades"}, pl["skipped"])

    def test_placeholders_on_every_thematic_date(self):
        src = self.src([(P1, [10, None, None]), (P2, [8, ABS, None])])
        g = grades([(1, M1, []), (2, M2, [])], dates=("2026-09-04", "2026-09-11", "2026-09-18"))
        pl = J.plan(src, g, None, None, None, "2026-09-08", FMT, [SHORT], thematic={**THEMATIC, "placeholders": True})
        self.assertEqual([(c["date"], c.get("placeholder")) for c in pl["columns_to_add"]], [("2026-09-11", True)])  # a later lesson too
        self.assertEqual(pl["add"], [])
        g["cols"].append(["2026-09-11", 1001, 3001, "T", True])
        pl = J.plan(src, g, None, None, None, "2026-09-08", FMT, [SHORT], thematic={**THEMATIC, "placeholders": True})
        self.assertEqual(pl["columns_to_add"], [])  # never a second column
        self.assertTrue(J.thematic_config()["placeholders"])

    def test_existing_column_gets_new_grades_only(self):
        src = self.src([(P1, [10, 9, None]), (P2, [8, 7, None])])
        g = grades([(1, M1, [[1, "11", ""]]), (2, M2, [[3, "7", ""]])])
        g["cols"].append(["2026-09-11", 1001, 3001, "T", True])
        pl = self.plan(src, g)
        self.assertEqual(pl["columns_to_add"], [])
        self.assertEqual([(a["student_id"], a["score_group"], a["value"]) for a in pl["add"]], [(1, 3001, "9")])
        self.assertEqual((pl["same"], pl["conflicts"]), (1, []))

    def test_absence_in_the_current_column_counts_for_the_thematic_one(self):
        src = self.src([(P1, [10, 9, None])])
        g = grades([(1, M1, [[1, None, "a"]])])
        g["cols"].append(["2026-09-11", 1001, 3001, "T", True])  # Mriia does not mark the absence in this column
        pl = self.plan(src, g)
        self.assertEqual(pl["add"], [])
        self.assertEqual([c["reason"] for c in pl["conflicts"]], ["absent_in_mriia"])

    def test_semester_columns_on_the_lesson_do_not_stop_the_date(self):
        src = self.src([(P1, [10, 9, None])])
        g = grades([(1, M1, [])])
        g["cols"] += [["2026-09-11", 1001, 3001, "T", True], ["2026-09-11", 1001, 3002, "S", True], ["2026-09-11", 1001, 3003, "SC", True]]
        pl = self.plan(src, g, cfg={**THEMATIC, "semester": ["S", "SC"]})
        self.assertEqual([(a["score_group"], a["value"]) for a in pl["add"]], [(3001, "9")])  # only into the thematic column
        self.assertEqual((pl["columns_to_add"], pl["skipped"]), ([], []))
        pl = self.plan(src, g, cfg={**THEMATIC, "semester": ["S"]})
        self.assertEqual([s["columns"] for s in pl["skipped"]], [["SC"]])
        self.assertTrue(J.thematic_config()["semester"])

    def test_unknown_column_on_the_lesson_stops_the_date(self):
        src = self.src([(P1, [10, 9, None])])
        g = grades([(1, M1, [])])
        g["cols"].append(["2026-09-11", 1001, 3001, "Q", True])
        for cfg in (THEMATIC, {**THEMATIC, "columns": []}):  # also before the short name is known
            pl = self.plan(src, g, cfg=cfg)
            self.assertEqual((pl["add"], pl["columns_to_add"]), ([], []))
            self.assertEqual([(s["date"], s["reason"], s["columns"]) for s in pl["skipped"]], [("2026-09-11", "unknown_column", ["Q"])])

    def test_absent_or_not_listed_is_a_conflict(self):
        src = self.src([(P1, [10, 9, None]), (P2, [8, 7, None])])
        g = grades([(1, M1, [[1, None, "a"]]), (2, M2, [[1, None, "x"]])])
        pl = self.plan(src, g, attendance(g, absent={(1, 1)}, not_listed={(2, 1)}))
        self.assertEqual(pl["add"], [])
        self.assertEqual(sorted(c["reason"] for c in pl["conflicts"]), ["absent_in_mriia", "not_listed"])

    def test_grades_off_parallel_has_no_thematic(self):
        src = self.src([(P1, [10, 9, None])], title="4\u0412", cls="4-\u0412")
        g = grades([(1, M1, [])], cls="4-\u0412")
        pl = J.plan(src, g, None, None, None, "2026-09-20", {**FMT, "grades_off_parallels": [4]}, [SHORT], thematic=THEMATIC)
        self.assertEqual(pl["add"], [])
        self.assertEqual(pl["grades_off"], 1)

    def test_verify_needs_a_plan_built_after_the_column(self):
        src = self.src([(P1, [10, 9, None])])
        g = grades([(1, M1, [])])
        pl = json.loads(json.dumps(self.plan(src, g)))
        self.assertEqual([p["found"] for p in J.verify(pl, g)], ["no column in the plan"])
        g2 = copy.deepcopy(g)
        g2["cols"].append(["2026-09-11", 1001, 3001, "T", True])
        pl2 = json.loads(json.dumps(self.plan(src, g2)))
        after = copy.deepcopy(g2)
        after["students"][0]["cells"] = [[3, "9", ""]]
        self.assertEqual(J.verify(pl2, after), [])
        self.assertEqual(len(J.verify(pl2, g2)), 1)

    def test_current_plan_still_reports_thematic(self):
        src = self.src([(P1, [10, 9, None])])
        g = grades([(1, M1, [])])
        g["cols"].append(["2026-09-11", 1001, 3001, "T", True])
        pl = J.plan(src, g, None, None, None, "2026-09-20", FMT, [SHORT])
        self.assertEqual([(a["date"], a["score_group"]) for a in pl["add"]], [("2026-09-04", 2000)])
        self.assertEqual([x["date"] for x in pl["thematic"]], ["2026-09-11"])

    def test_example_config(self):
        cfg = J.thematic_config()
        self.assertTrue(cfg["option"])
        self.assertEqual(len(cfg["include"]), 2)
        self.assertEqual(J.semester_number("2026-11-13"), 1)

    def test_cli_flag(self):
        src = self.src([(P1, [10, 9, None])])
        d = Path(self.tmp.name)
        (d / "s.json").write_text(json.dumps(src), encoding="utf-8")
        (d / "g.json").write_text(json.dumps(grades([(1, M1, [])])), encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(J.main(["plan", str(d / "s.json"), str(d / "g.json"), "--today", "2026-09-20", "--thematic"]), 0)
        self.assertIn("column to add: 2026-09-11", out.getvalue())


class Pull(Base):
    """The other way: marks that are only in Mriia -> empty cells of the table."""

    def pull(self, rows, students, att=None, fmt=FMT, **kw):
        src = self.source(rows, **kw)
        g = grades(students)
        pl = J.plan(src, g, att(g) if att else None, None, None, "2026-09-20", fmt, [SHORT])
        return src, pl, J.pull(src, pl, fmt)

    def test_only_empty_cells_of_matched_students(self):
        src, pl, pu = self.pull([(P1, [None, 9, None]), (P2, [8, None, "*"])],
                                [(1, M1, [[0, "10", ""], [1, "7", ""], [2, None, "a"]]), (2, M2, [[1, "11", ""], [2, "5", ""]])],
                                att=lambda g: attendance(g, absent={(1, 2)}))
        self.assertTrue(pu["ok"])
        self.assertEqual([(w["cell"], w["kind"], w["value"]) for w in pu["write"]],
                         [("C3", "grade", 10), ("D4", "grade", 11), ("E3", "absent", FMT["absent_mriia"])])
        self.assertEqual(pu["write"][0]["range"], "'9\u0410'!C3")
        # a service mark is a filled cell: never overwritten
        self.assertEqual([(s["cell"], s["reason"], s["table"]) for s in pu["skipped"]], [("E4", "cell_filled", "*")])
        self.assertEqual(pu["conflicts"], 1)  # D3: 9 in the table, 7 in Mriia - left to the teacher

    def test_any_absence_type_is_an_absence_a_word_is_not_a_mark(self):
        src, pl, pu = self.pull([(P1, [None, None, None])], [(1, M1, [[0, "?x", ""], [1, None, "a"]])],
                                att=lambda g: {**attendance(g), "students": [{**attendance(g)["students"][0], "cells": [[1, 9, "B", 1]]}]})
        self.assertEqual([(w["cell"], w["value"], w["mriia"]) for w in pu["write"]], [("D3", FMT["absent"][0], "B")])
        self.assertEqual([s["reason"] for s in pu["skipped"]], ["not_a_mark"])

    def test_mriia_student_not_in_table_and_family_are_not_pulled(self):
        src, pl, pu = self.pull([(P1, [None, None, None]), (P4, [None, None, None])],
                                [(1, M1, [[0, "10", ""]]), (2, M2, [[0, "9", ""]])], family_rows=(1,))
        self.assertEqual([w["cell"] for w in pu["write"]], ["C3"])
        self.assertEqual(pu["students_not_in_table"], [M2])

    def test_dates_without_column_are_reported(self):
        src = self.source([(P1, [None, None, None])])
        g = grades([(1, M1, [[3, "10", ""]])], dates=("2026-09-04", "2026-09-11", "2026-09-18", "2026-09-19"))
        pu = J.pull(src, J.plan(src, g, None, None, None, "2026-09-20", FMT, [SHORT]), FMT)
        self.assertEqual((pu["write"], pu["dates_without_column"]), ([], ["2026-09-19"]))
        self.assertEqual(pu["dates_not_compared"], [{"date": "2026-09-19", "reason": "no_column", "mriia_marks": 1}])

    def test_plan_not_ok_writes_nothing(self):
        src = self.source([(P1, [None, None, None])])
        pl = J.plan(src, grades([(1, M1, [[0, "10", ""]])], cls="9-\u0411"), None, None, None, "2026-09-20", FMT, [SHORT])
        pu = J.pull(src, pl, FMT)
        self.assertFalse(pu["ok"])
        self.assertEqual(pu["write"], [])

    def test_thematic_plan_fills_the_thematic_column(self):
        split_book(self.xlsx, [(P1, [None, 7, None, None]), (P2, [None, None, 8, None])])
        src = J.read_source(self.xlsx, CLS, FMT)
        # Mriia: 04.09 P, 11.09 P, 11.09 T (the thematic column of the same lesson), 18.09 P
        g = grades([(1, M1, [[1, "7", ""], [2, "9", ""]]), (2, M2, [[2, "8", ""]])])
        g["cols"].insert(2, ["2026-09-11", 1001, 2009, "T", True])
        pl = J.plan(src, g, None, None, None, "2026-09-20", FMT, [SHORT], thematic=THEMATIC)
        pu = J.pull(src, pl, FMT)
        self.assertEqual([(w["cell"], w["value"]) for w in pu["write"]], [("E3", 9)])

    def test_verify_and_expect(self):
        src, pl, pu = self.pull([(P1, [None, 9, None])], [(1, M1, [[0, "10", ""], [1, "9", ""]])])
        book(self.xlsx, rows=[(P1, [10, 9, None])])
        after = J.read_source(self.xlsx, CLS, FMT)
        self.assertEqual(J.pull_verify(pu, after), [])
        book(self.xlsx, rows=[(P1, [10, 8, ABS])])
        bad = J.read_source(self.xlsx, CLS, FMT)
        self.assertEqual([(p["cell"], p["expected"], p["found"]) for p in J.pull_verify(pu, bad)],
                         [("D3", "9", "8"), ("E3", None, ABS)])
        self.assertEqual(J.pull_diff(pu, pu), ([], []))
        self.assertEqual(J.pull_diff({"write": []}, pu), ([], [("C3", "10")]))

    def test_cli_exit_codes(self):
        src, pl, pu = self.pull([(P1, [None, None, None])], [(1, M1, [[0, "10", ""]])])
        d = Path(self.tmp.name)
        (d / "src.json").write_text(json.dumps(src, ensure_ascii=False), encoding="utf-8")
        (d / "plan.json").write_text(json.dumps(pl, ensure_ascii=False), encoding="utf-8")
        (d / "old.json").write_text(json.dumps({**pu, "write": []}, ensure_ascii=False), encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(J.main(["pull", str(d / "src.json"), str(d / "plan.json"), "--out", str(d / "pull.json")]), 0)
            self.assertEqual(J.main(["pull", str(d / "src.json"), str(d / "plan.json"), "--expect", str(d / "pull.json")]), 0)
            self.assertEqual(J.main(["pull", str(d / "src.json"), str(d / "plan.json"), "--expect", str(d / "old.json")]), 4)
            self.assertEqual(J.main(["pull-verify", str(d / "pull.json"), str(d / "src.json")]), 3)
        self.assertIn("new since the preview: C3 10", out.getvalue())


PP, HV = "\u041f\u041f", "\u0425\u0412"  # Mriia absence types: excused, ill


def typed(g, types):
    """The attendance page with absences of given types: {(student id, col): (type id, short name)}."""
    a = attendance(g)
    for p in a["students"]:
        p["cells"] = [[j, t, short, 1] for (pid, j), (t, short) in sorted(types.items()) if pid == p["id"]]
    return a


class AbsenceTypes(Base):
    """Absence types of Mriia in the table (decision of 2026-12-11): written as in Mriia, the table takes the Mriia type."""

    def plan(self, src, g, att):
        return J.plan(src, g, att, None, None, "2026-09-20", FMT, [SHORT])

    def test_marks_of_the_table(self):
        self.assertEqual(J.parse_value("\u043f\u043f", FMT), ("absent", PP))
        self.assertEqual(J.parse_value(HV, FMT), ("absent", HV))
        self.assertEqual(J.parse_value("\u041d", FMT), ("absent", ABS))
        self.assertEqual(J.absence_type(ABS, FMT), FMT["absent_mriia"])
        self.assertEqual(J.absence_type("B", FMT), None)

    def test_another_type_in_mriia_is_listed_not_a_conflict(self):
        src = self.source([(P1, [None, ABS, HV]), (P2, [None, ABS, None])])
        g = grades([(1, M1, [[1, None, "a"], [2, None, "a"]]), (2, M2, [[1, None, "a"]])])
        pl = self.plan(src, g, typed(g, {(1, 1): (2, PP), (1, 2): (1, HV), (2, 1): (3, FMT["absent_mriia"])}))
        self.assertEqual((pl["same"], pl["conflicts"], pl["add"]), (3, [], []))
        self.assertEqual([(a["cell"], a["table"], a["mriia"]) for a in pl["absence_type"]], [("D3", ABS, PP)])

    def test_a_typed_absence_is_not_added_to_mriia(self):
        src = self.source([(P1, [None, PP, ABS])])
        g = grades([(1, M1, [])])
        pl = self.plan(src, g, typed(g, {}))
        self.assertEqual([(a["date"], a["value"]) for a in pl["add"]], [("2026-09-18", ABS)])
        self.assertEqual([(s["date"], s["reason"], s["table"]) for s in pl["skipped"] if "name" in s], [("2026-09-11", "absence_type", PP)])

    def test_pull_writes_the_type_and_changes_the_type_of_an_absence(self):
        src = self.source([(P1, [None, ABS.upper(), 9]), (P2, [None, None, None])])  # an upper-case mark is the same absence
        g = grades([(1, M1, [[1, None, "a"], [2, "9", ""]]), (2, M2, [[0, None, "a"], [1, None, "a"]])])
        pl = self.plan(src, g, typed(g, {(1, 1): (2, PP), (2, 0): (1, HV), (2, 1): (3, FMT["absent_mriia"])}))
        pu = J.pull(src, pl, FMT)
        self.assertEqual([(w["cell"], w["kind"], w["value"]) for w in pu["write"]],
                         [("C4", "absent", HV), ("D3", "absent_type", PP), ("D4", "absent", FMT["absent_mriia"])])
        self.assertEqual(pu["write"][1]["table"], ABS.upper())
        book(self.xlsx, rows=[(P1, [None, PP, 9]), (P2, [HV, FMT["absent_mriia"], None])])
        self.assertEqual(J.pull_verify(pu, J.read_source(self.xlsx, CLS, FMT)), [])
        self.assertIn("(table " + ABS.upper() + ")", J.text_pull(pu))

    def test_pull_skips_a_cell_changed_since_the_plan(self):
        src = self.source([(P1, [None, ABS, None])])
        g = grades([(1, M1, [[1, None, "a"]])])
        pl = self.plan(src, g, typed(g, {(1, 1): (1, HV)}))
        src["filled"]["D3"] = "8"
        pu = J.pull(src, pl, FMT)
        self.assertEqual(pu["write"], [])
        self.assertEqual([(s["cell"], s["reason"]) for s in pu["skipped"]], [("D3", "cell_changed")])


class ThematicCalc(Base):
    """thematic-calc: empty thematic cells get the Mriia recommended grade; a grade set by hand stays."""
    DATES = [datetime(2026, 9, 4), datetime(2026, 9, 11), datetime(2026, 9, 11), datetime(2026, 9, 18),
             datetime(2026, 9, 25), datetime(2026, 10, 2), datetime(2026, 10, 2)]

    def calc_source(self):
        from openpyxl.styles import PatternFill

        def extra(ws):
            for c in (5, 9):  # E and I: thematic columns next to the lessons of 11.09 and 02.10
                ws.cell(2, c).fill = PatternFill("solid", fgColor=FMT["thematic_fill"])
        rows = [(P1, [10, 9, None, 8, None, None, None]),     # 9.5 -> 10; 8
                (P2, [ABS, None, 7, 9, 8, 8, None]),          # 7 by hand stays; 25/3 = 8.33 -> 8
                (P3, [None, 11, None, None, None, ABS, None]),  # 11; then no current grades (11.09 is before the column)
                (P4, [10, None, None, None, None, None, None])]  # family form
        return self.source(rows, dates=self.DATES, family_rows=(3,), extra=extra)

    def test_mean_after_the_previous_column_rounded_half_up(self):
        tc = J.thematic_calc(self.calc_source(), "2026-12-11")
        self.assertTrue(tc["ok"])
        self.assertEqual([(w["cell"], w["value"], w["grades"]) for w in tc["write"]],
                         [("E3", 10, [10, 9]), ("E5", 11, [11]), ("I3", 8, [8]), ("I4", 8, [9, 8, 8])])
        self.assertEqual([w["cell"] for w in tc["no_grades"]], ["I5"])
        self.assertEqual(tc["kept"], 1)
        self.assertEqual(tc["later"], [])

    def test_later_columns_wait(self):
        tc = J.thematic_calc(self.calc_source(), "2026-09-20")
        self.assertEqual([w["cell"] for w in tc["write"]], ["E3", "E5"])
        self.assertEqual(tc["later"], ["2026-10-02"])

    def test_pull_verify_checks_the_written_cells(self):
        src = self.calc_source()
        tc = J.thematic_calc(src, "2026-12-11")
        after = copy.deepcopy(src)
        for w in tc["write"]:
            after["filled"][w["cell"]] = str(w["value"])
        self.assertEqual(J.pull_verify(tc, after), [])
        after["filled"]["E4"] = "8"
        self.assertEqual([p["cell"] for p in J.pull_verify(tc, after)], ["E4"])

    def test_source_errors_stop(self):
        src = self.calc_source()
        src["errors"] = ["x"]
        self.assertFalse(J.thematic_calc(src, "2026-12-11")["ok"])


if __name__ == "__main__":
    unittest.main()
