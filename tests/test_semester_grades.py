"""Tests for scripts/semester_grades.py: thematic and semester grades in the table, the Mriia plan, the order of typing.

All students are fictional.
"""
import contextlib
import copy
import io
import json
import shutil
import subprocess
import unittest
from datetime import datetime
from pathlib import Path

import _data  # noqa: F401  (examples/data before the scripts are imported)
from test_journal_fill import CLS, FMT, M1, M2, M3, P1, P2, P3, P4, Base, book, grades
import journal_fill as J
import semester_grades as S

ROOT = Path(__file__).resolve().parent.parent
TODAY = "2026-12-20"
DATES = [datetime(2026, 9, 4), datetime(2026, 9, 11), datetime(2026, 9, 18), datetime(2026, 9, 18),
         datetime(2026, 11, 6), datetime(2026, 11, 6), datetime(2026, 12, 11), datetime(2026, 12, 11)]
CONFIG = J.semester_config()
SEM, ADJ = CONFIG["columns"][0], CONFIG["adjusted_columns"][0]
TCOL = J.thematic_config()["columns"][0]


def layout(semester=()):
    """Columns C, D, E lessons, F thematic, G, H the second theme, I, J the third, K semester grades."""
    def extra(ws):
        from openpyxl.styles import PatternFill
        for c in (6, 8, 10):
            ws.cell(2, c).fill = PatternFill("solid", fgColor=FMT["thematic_fill"])
        ws.cell(2, 11, FMT["semester_header"])
        for r, v in enumerate(semester, start=3):
            ws.cell(r, 11, v)
    return extra


class Sheet(Base):
    def src(self, rows, semester=(), **kw):
        book(self.xlsx, rows=rows, dates=DATES, extra=layout(semester), **kw)
        return J.read_source(self.xlsx, CLS, FMT)

    def calc(self, rows, semester=(), today=TODAY, wants=(), sets=(), **kw):
        return S.calc(self.src(rows, semester, **kw), today, wants, sets, FMT)


class Table(Sheet):
    def test_source_keeps_the_semester_column_apart(self):
        src = self.src([(P1, [10])], [9])
        self.assertEqual(src["semester_col"], "K")
        self.assertEqual(src["students"][0]["semester"], {"kind": "grade", "value": "9", "cell": "K3"})
        self.assertNotIn("K3", src["filled"])

    def test_rounding(self):
        self.assertEqual([S.half_up(v) for v in ([7, 7, 8], [7, 8, 8], [7, 8])], [7, 8, 8])
        self.assertEqual(S.down([9, 10]), 9)

    def test_missing_thematic_and_semester(self):
        # theme 1: 9, 10 -> 9.5 -> 10; theme 2: no grades -> mean of 10 and 7 rounded down -> 8; theme 3: 7; 25/3 -> 8
        cl = self.calc([(P1, [9, 10, None, None, None, None, 7, None])])
        self.assertEqual([(w["cell"], w["value"], w["why"]) for w in cl["write"]],
                         [("F3", 10, "mean"), ("H3", 8, "mean_of_others"), ("J3", 7, "mean"), ("K3", 8, "mean")])
        self.assertEqual(cl["change"], [])
        self.assertIn("'9\u0410'!K3", cl["write"][-1]["range"])

    def test_filled_cells_stay(self):
        cl = self.calc([(P1, [9, None, None, 5, 6, 6, 7, 7])], [11])
        self.assertEqual((cl["write"], cl["change"]), ([], []))
        self.assertEqual([(k["cell"], k["value"], k["rule"]) for k in cl["kept_by_hand"]], [("K3", "11", 6)])

    def test_no_thematic_at_all_is_for_the_teacher(self):
        cl = self.calc([(P1, [])])
        self.assertEqual(cl["write"], [])
        self.assertEqual([t["cell"] for t in cl["teacher"]], ["K3"])

    def test_family_form_gets_nothing(self):
        cl = self.calc([(P1, [9, None, None, 9, 9, 9, 9, 9]), (P4, [9])], family_rows=(1,))
        self.assertEqual({w["name"] for w in cl["write"]}, {P1})

    def test_text_in_a_thematic_cell_is_not_written_over(self):
        cl = self.calc([(P1, [9, None, None, "\u0437\u0430\u0443\u0432\u0430\u0436", 8, None, 8, None])])
        self.assertNotIn("F3", [w["cell"] for w in cl["write"] + cl["change"]])

    def test_semester_waits_for_later_thematic_columns(self):
        cl = self.calc([(P1, [9, None, None, None, 8])], today="2026-11-20")
        self.assertEqual(cl["later"], ["2026-12-11"])
        self.assertEqual([w["cell"] for w in cl["write"]], ["F3", "H3"])

    def test_want_changes_thematic_grades_only(self):
        cl = self.calc([(P1, [6, None, None, 6, 6, 6, 7, 7])], [6], wants=[(P1, 7)])
        self.assertEqual({w["kind"] for w in cl["change"]}, {"thematic", "semester"})
        self.assertEqual(S.half_up([t["value"] for t in cl["students"][0]["thematic"]]), 7)
        self.assertEqual([(w["old"], w["value"]) for w in cl["change"] if w["kind"] == "semester"], [("6", 7)])

    def test_adjust_moves_as_little_as_possible(self):
        self.assertEqual(S.adjust([6, 6, 7], 7), [6, 7, 7])
        self.assertEqual(S.adjust([6, 6, 7], 7, loose=[0]), [7, 6, 7])
        self.assertEqual(S.adjust([6, 9, 8], 7), [6, 8, 8])
        self.assertEqual(S.adjust([7, 7, 7], 7), [7, 7, 7])
        self.assertEqual(S.adjust([12, 12, 12], 11), [12, 11, 11])
        self.assertIsNone(S.adjust([1], 13))

    def test_set_current_grade_counts_everything_again(self):
        cl = self.calc([(P1, [9, None, None, None, 8, 8, 8, 8])], [8], sets=[("C3", 5)])
        self.assertEqual([(w["cell"], w["old"], w["value"]) for w in cl["change"]], [("C3", "9", 5), ("K3", "8", 7)])
        self.assertEqual([(w["cell"], w["value"]) for w in cl["write"]], [("F3", 5)])

    def test_set_semester_grade_keeps_thematic(self):
        cl = self.calc([(P1, [9, None, None, 10, 5, 5, 9, 9])], [8], sets=[("K3", 9)])
        self.assertEqual([(w["cell"], w["old"], w["value"]) for w in cl["change"]], [("K3", "8", 9)])

    def test_set_refuses_an_absence_and_a_wrong_cell(self):
        for cell in ("C3", "C9", "Z3"):
            with self.assertRaises(SystemExit):
                self.calc([(P1, ["\u043d"])], sets=[(cell, 7)])

    def test_unknown_or_ambiguous_name(self):
        for name in (P2, "\u0406\u0432\u0430\u043d\u0435\u043d\u043a\u043e"):
            with self.assertRaises(SystemExit):
                self.calc([(P1, [9]), ("\u0406\u0432\u0430\u043d\u0435\u043d\u043a\u043e \u041e\u043b\u0435\u0433", [9])], wants=[(name, 7)])

    def test_check_table(self):
        rows = [(P1, [9, None, None, None, 8, None, 7, None])]
        cl = self.calc(rows)
        done = [(P1, [9, None, None, 9, 8, 8, 7, 7])]
        self.assertEqual(S.check_table(cl, self.src(done, [8])), [])
        self.assertEqual([p["cell"] for p in S.check_table(cl, self.src(done, [9]))], ["K3"])
        self.assertEqual([p["cell"] for p in S.check_table(cl, self.src([(P1, [9, 11, None, 9, 8, 8, 7, 7])], [8]))], ["D3"])

    def test_no_semester_column(self):
        book(self.xlsx, rows=[(P1, [9, None, None, 9, 9, 9, 9, 9])], dates=DATES, extra=lambda ws: (layout()(ws), ws.cell(2, 11).__setattr__("value", None)))
        cl = S.calc(J.read_source(self.xlsx, CLS, FMT), TODAY, fmt=FMT)
        self.assertIn("no semester column", S.text_calc(cl))
        self.assertIsNone(cl["write"][0]["cell"])


class Mriia(Sheet):
    ROWS = [(P1, [9, None, None, 9, 8, 8, 7, 7]), (P2, [9, None, None, 9, 9, 9, 9, 9]), (P3, [9, None, None, 7, 7, 7, 7, 7])]
    EXTRA = "\u0417\u0430\u0439\u0432\u0438\u0439 \u0423\u0447\u0435\u043d\u044c \u041d\u0435\u043c\u0430\u0454\u0432\u0438\u0447"

    def page(self, added=(), cells=None, extra=False):
        people = [(1, M1), *([(9, self.EXTRA)] if extra else []), (2, M2), (3, M3)]
        g = grades([(i, n, list((cells or {}).get(i, []))) for i, n in people], dates=("2026-09-18", "2026-11-06", "2026-12-11", "2026-12-18"))
        for k, (short, lesson_col) in enumerate(added):
            base = g["cols"][lesson_col]
            g["cols"].append([base[0], base[1], 5000 + k, short, True])
        return g

    def plan(self, g, day="2026-12-11", semester=(8, 9, 7)):
        return S.plan(self.src(self.ROWS, semester), g, day, TODAY, FMT)

    def test_both_columns_to_add(self):
        pl = self.plan(self.page(), day=None)
        self.assertTrue(pl["ok"], pl["errors"])
        self.assertEqual((pl["date"], pl["proposed"]), ("2026-12-11", True))  # the last lesson of the table, not of Mriia
        self.assertEqual([(c["kind"], c["lesson"], c["include"]) for c in pl["columns_to_add"]], [("semester", 1002, []), ("adjusted", 1002, [])])
        self.assertTrue(all(len(c["option"]) == 2 for c in pl["columns_to_add"]))
        self.assertTrue(all(a["needs_column"] for a in pl["add"]))
        with self.assertRaises(SystemExit):
            S.steps(pl)

    def test_grades_into_the_column(self):
        g = self.page(added=((SEM, 2), (ADJ, 2)), cells={2: [[4, "9", ""]], 3: [[4, "6", ""]]})
        pl = self.plan(g)
        self.assertEqual((pl["columns_to_add"], pl["same"]), ([], 1))
        self.assertEqual([(a["student_id"], a["value"], a["score_group"]) for a in pl["add"]], [(1, "8", 5000)])
        self.assertEqual([(c["name"], c["table"], c["mriia"], c["cell"]) for c in pl["conflicts"]], [(M3, "7", "6", "K5")])

    def test_refuses(self):
        self.assertIn("no lesson on", self.plan(self.page(), day="2026-12-12")["errors"][0])
        self.assertIn("already on", self.plan(self.page(added=((SEM, 2),)), day="2026-12-18")["errors"][0])
        self.assertIn("several semester", self.plan(self.page(added=((SEM, 2), (SEM, 3))))["errors"][0])
        unknown = self.plan(self.page(added=(("??", 2),)))
        self.assertIn("unknown columns", unknown["errors"][0])
        self.assertEqual((unknown["ok"], unknown["add"], unknown["columns_to_add"]), (False, [], []))

    def test_adjusted_is_expected_empty(self):
        pl = self.plan(self.page(added=((SEM, 2), (ADJ, 2)), cells={1: [[5, "8", ""]]}))
        self.assertEqual([a["name"] for a in pl["adjusted_filled"]], [M1])

    def test_replace_and_verify(self):
        g = self.page(added=((SEM, 2), (ADJ, 2)), cells={3: [[4, "6", ""]]})
        pl = S.replace(self.plan(g), ["K5"])
        self.assertEqual(pl["conflicts"], [])
        self.assertEqual([(a["old"], a["value"]) for a in pl["add"] if a.get("old")], [("6", "7")])
        after = self.page(added=((SEM, 2), (ADJ, 2)), cells={1: [[4, "8", ""]], 2: [[4, "9", ""]], 3: [[4, "7", ""]]})
        self.assertEqual(J.verify(pl, after), [])
        self.assertEqual(len(J.verify(pl, g)), 3)
        with self.assertRaises(SystemExit):
            S.replace(self.plan(g), ["K3"])  # an empty place in Mriia is not a replacement

    def test_steps_break_at_a_student_who_gets_nothing(self):
        pl = S.replace(self.plan(self.page(added=((SEM, 2), (ADJ, 2)), cells={3: [[5, "6", ""]]}, extra=True)), [])
        item, = S.steps(pl)
        self.assertEqual([[s["student_id"] for s in run] for run in item["runs"]], [[1], [2, 3]])
        self.assertEqual((item["column"], item["group"], item["replace"]), (SEM, 5000, []))

    def test_merge(self):
        added = ((TCOL, 0), (TCOL, 1), (TCOL, 2), (SEM, 2), (ADJ, 2))
        g = self.page(added=added)
        src = self.src(self.ROWS, (8, 9, 7))
        th = J.plan(src, g, today=TODAY, fmt=FMT, thematic=J.thematic_config())
        pl = S.merge([th, S.plan(src, g, None, TODAY, FMT)])
        self.assertEqual(len(pl["add"]), 12)
        self.assertEqual([i["group"] for i in S.steps(pl)], [5000, 5001, 5002, 5003])
        other = copy.deepcopy(th)
        other["before"]["grades"]["students"][0]["cells"] = [[0, "5", ""]]
        with self.assertRaises(SystemExit):
            S.merge([th, other])
        with self.assertRaises(SystemExit):
            S.merge([th, th])

    def test_thematic_grade_of_a_student_absent_on_the_lesson(self):
        g = self.page(added=((TCOL, 0), (TCOL, 1), (TCOL, 2)), cells={1: [[0, None, "a"]]})
        src = self.src(self.ROWS, (8, 9, 7))
        plain = J.plan(src, g, today=TODAY, fmt=FMT, thematic=J.thematic_config())
        self.assertEqual([(c["reason"], c["date"]) for c in plain["conflicts"]], [("absent_in_mriia", "2026-09-18")])
        pl = J.plan(src, g, today=TODAY, fmt=FMT, thematic={**J.thematic_config(), "absent_too": True})
        self.assertEqual((len(pl["add"]), pl["conflicts"]), (9, []))
        self.assertEqual([a["date"] for a in pl["add"] if a.get("absent_on_lesson")], ["2026-09-18"])
        after = copy.deepcopy(g)
        col = {c[2]: i for i, c in enumerate(g["cols"])}
        for a in pl["add"]:
            next(p for p in after["students"] if p["id"] == a["student_id"])["cells"].append([col[a["score_group"]], a["value"], ""])
        self.assertEqual(J.verify(pl, after), [])

    def test_command_line(self):
        tmp = Path(self.tmp.name)
        (tmp / "src.json").write_text(json.dumps(self.src(self.ROWS)), encoding="utf-8")
        (tmp / "g.json").write_text(json.dumps(self.page()), encoding="utf-8")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(S.main(["calc", str(tmp / "src.json"), "--want", f"{P1}=9", "--set", "c4=8", "--today", TODAY, "--out", str(tmp / "c.json")]), 0)
            self.assertEqual(S.main(["check-table", str(tmp / "c.json"), str(tmp / "src.json")]), 3)
            self.assertEqual(S.main(["plan", str(tmp / "src.json"), str(tmp / "g.json"), "--today", TODAY]), 0)
        self.assertIn("-> 9", out.getvalue())
        self.assertIn("no semester grade in the table", out.getvalue())


class PageScripts(unittest.TestCase):
    FILES = ("skills/mriia-semester-grades/scripts/batch.js", "skills/mriia-thematic-fill/scripts/column.js")

    def test_read_only(self):
        for f in self.FILES:
            js = (ROOT / f).read_text(encoding="utf-8")
            for word in ("fetch(", "XMLHttpRequest", ".click(", "dispatchEvent", "POST"):
                self.assertNotIn(word, js, f)
            self.assertEqual(sum(line.startswith("const T = {") for line in js.splitlines()), 1)

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_syntax(self):
        for f in self.FILES:
            code = "(async () => {\n" + (ROOT / f).read_text(encoding="utf-8") + "\n})"
            r = subprocess.run(["node", "--check", "-"], input=code, text=True, capture_output=True)
            self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
