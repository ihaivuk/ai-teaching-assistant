"""Tests for scripts/journal_check.py: expected lessons, analysis of the Mriia result, xlsx."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _data  # noqa: E402,F401  (examples/data before the scripts are imported)
import journal_check as J  # noqa: E402
import lessons as L  # noqa: E402
import test_semesters as TS  # noqa: E402

A, B, V, G = "\u0410", "\u0411", "\u0412", "\u0413"  # class letters
COLLECT = Path(__file__).resolve().parent.parent / "skills/mriia-journal-export/scripts/collect.js"


class Norm(unittest.TestCase):
    def test_letters_and_digits_only(self):
        self.assertEqual(J.norm("Practical work No 3: Styles!"), "practicalworkno3styles")
        apostrophes = "\u043a\u043e\u043c\u043f'\u044e\u0442\u0435\u0440 \u043a\u043e\u043c\u043f\u2019\u044e\u0442\u0435\u0440 \u043a\u043e\u043c\u043f\u02bc\u044e\u0442\u0435\u0440"
        self.assertEqual(J.norm(apostrophes), "\u043a\u043e\u043c\u043f\u044e\u0442\u0435\u0440" * 3)

    def test_same_rule_as_collect_js(self):
        js = COLLECT.read_text(encoding="utf-8")
        self.assertIn("[^0-9a-z\\u0400-\\u04ff]+", js)
        self.assertIn(f".slice(0, {J.TOPIC_PREFIX})", js)


class Expect(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.patch = mock.patch.object(L, "EXCEPTIONS", Path(self.tmp.name))  # no exceptions
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def test_period_and_classes(self):
        out = J.expect("2026-11-01", "2026-11-15", ("6-" + G, "9-" + G))
        self.assertEqual([c[0] for c in out["classes"]], ["6-" + G, "9-" + G])
        cls, epy, rows = out["classes"][0]
        self.assertEqual(epy, 10009)
        self.assertEqual([r[:3] for r in rows], [["2026-11-05", "11:05", 9], ["2026-11-12", "11:05", 10]])
        self.assertTrue(all(len(r[3]) <= J.TOPIC_PREFIX for r in rows))
        self.assertEqual([r[0] for r in out["classes"][1][2]], ["2026-11-03", "2026-11-10", "2026-11-12"])

    def test_term_without_schedule_stops(self):
        for start, end in (("2027-01-11", "2027-01-15"), ("2026-12-14", "2027-01-15")):
            with self.assertRaises(SystemExit) as e:
                J.expect(start, end)
            self.assertIn("2026-27-s2.md", str(e.exception))

    def test_all_classes(self):
        out = J.expect("2026-11-11", "2026-11-11")
        self.assertEqual(len(out["classes"]), 14)
        held = sorted(c for c, _, rows in out["classes"] if rows)
        self.assertEqual(held, sorted(["3-" + A, "5-" + B, "6-" + A]))

    def test_cancelled_lesson_not_expected(self):
        exc = ('---\naction_cancel: "x-cancel"\naction_move: "x-move"\naction_merge: "x-merge"\nall_marker: "x-all"\n---\n\n'
               "| d | n | c | a | nd | nn | note |\n| --- | --- | --- | --- | --- | --- | --- |\n"
               f"| 2026-11-12 |  | 6-{G} | x-cancel |  |  |  |\n")
        Path(self.tmp.name, "2026-27-s1.md").write_text(exc, encoding="utf-8")
        rows = J.expect("2026-11-01", "2026-11-15", ("6-" + G,))["classes"][0][2]
        self.assertEqual([r[0] for r in rows], ["2026-11-05"])


def row(cls, d, kind, k=1, notes=1, hw=None, t="12:30", topic=""):
    return [cls, d, t, kind, k, topic, notes, hw if hw is not None else [["2026-11-20", 10, 2, 10, 0]]]


class Analyse(unittest.TestCase):
    def report(self, rows):
        return J.analyse({"from": "2026-11-01", "to": "2026-11-15", "rows": rows, "errors": []})

    def test_move_pairs_missing_with_extra_in_a_week(self):
        r = self.report([row("9-" + G, "2026-11-13", "missing", 15, 0, []), row("9-" + G, "2026-11-10", "extra", None, t="09:30")])
        self.assertEqual(len(r["moves"]), 1)
        self.assertEqual((r["moves"][0]["date"], r["moves"][0]["to_date"]), ("2026-11-13", "2026-11-10"))
        self.assertEqual((r["missing"], r["extra"]), ([], []))

    def test_far_apart_is_not_a_move(self):
        r = self.report([row("9-" + G, "2026-11-13", "missing", 15, 0, []), row("9-" + G, "2026-11-06", "extra", None)])
        self.assertEqual((len(r["moves"]), len(r["missing"]), len(r["extra"])), (0, 1, 1))

    def test_topics_gaps_homework(self):
        r = self.report([row("6-" + A, "2026-11-13", "ok"), row("6-" + G, "2026-11-13", "topic", topic="Other"),
                         row("5-" + V, "2026-11-13", "empty", notes=0, hw=[])])
        self.assertEqual(r["lessons"], 3)
        self.assertEqual([t["class"] for t in r["topics"]], ["6-" + G])
        self.assertEqual(r["gaps"], [{"class": "5-" + V, "date": "2026-11-13", "lesson": 1, "no_topic": True, "no_notes": True, "no_homework": True}])
        self.assertEqual(len(r["homework"]), 2)

    def test_exception_rows_for_moves(self):
        r = self.report([row("9-" + G, "2026-11-12", "missing", 15, 0, [], t="09:10"), row("9-" + G, "2026-11-09", "extra", None, t="08:15")])
        (path, lines), = J.exception_rows(r)
        self.assertEqual((path.name, len(lines)), ("2026-27-s1.md", 1))
        cells = [c.strip() for c in lines[0].strip("|").split("|")]
        self.assertEqual((cells[0], cells[1], cells[2], cells[4], cells[5]), ("2026-11-12", "2", "9-" + G, "2026-11-09", "1"))

    def test_xlsx(self):
        from openpyxl import load_workbook
        r = self.report([row("6-" + A, "2026-11-13", "ok"), row("9-" + G, "2026-11-13", "missing", 15, 0, [])])
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp, "r.xlsx")
            J.write_xlsx(r, out)
            wb = load_workbook(out)
            labels = J.labels()
            self.assertEqual(wb.sheetnames, [labels["sheet_schedule"], labels["sheet_topics"], labels["sheet_gaps"], labels["sheet_homework"]])
            first = wb[labels["sheet_schedule"]]
            self.assertEqual(first.cell(2, 1).value, labels["missing"])
            self.assertEqual(first.cell(1, 2).value, labels["class"])


class ExceptionRowsOfTwoSemesters(TS.TwoSemesters):
    """Rows go to the file of the lesson's semester, with its action word and its bell times, whatever today is."""

    def setUp(self):
        super().setUp()
        s2 = L.schedule_path(TS.S2)
        text = s2.read_text(encoding="utf-8")
        self.assertIn("| 09:10", text)
        s2.write_text(text.replace("| 09:10", "| 09:20"), encoding="utf-8")
        for sem in (TS.S1, TS.S2):
            (L.EXCEPTIONS / f"{sem}.md").write_text(f'---\naction_move: "move-{sem}"\n---\n', encoding="utf-8")

    def rows(self, *moves):
        r = J.analyse({"from": "2026-12-01", "to": "2027-01-31", "errors": [], "rows": [
            x for d, t, to_d, to_t in moves for x in (row("9-" + G, d, "missing", 15, 0, [], t=t), row("9-" + G, to_d, "extra", None, t=to_t))]})
        return [(path.name, [[c.strip() for c in line.strip("|").split("|")] for line in lines]) for path, lines in J.exception_rows(r)]

    def test_each_move_in_its_semester(self):
        cls = "9-" + G
        self.assertEqual(self.rows(("2026-12-10", "09:10", "2026-12-08", "08:15"), ("2027-01-14", "09:20", "2027-01-12", "08:15")), [
            (f"{TS.S1}.md", [["2026-12-10", "2", cls, f"move-{TS.S1}", "2026-12-08", "1", ""]]),
            (f"{TS.S2}.md", [["2027-01-14", "2", cls, f"move-{TS.S2}", "2027-01-12", "1", ""]])])

    def test_no_moves_no_rows(self):
        self.assertEqual(self.rows(), [])


if __name__ == "__main__":
    unittest.main()
