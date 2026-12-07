"""Tests for scripts/journal_blocks.py: the pupils check and the marks state blocks under a class sheet.

All pupils are fictional.
"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _data  # noqa: E402,F401  (examples/data before the scripts are imported)
sys.path.insert(0, str(Path(__file__).resolve().parent))
import journal_blocks as B  # noqa: E402
import journal_fill as J  # noqa: E402
from test_journal_fill import ABS, CLS, FMT, M1, M2, M3, P1, P2, P3, book, grades  # noqa: E402

TODAY = "2026-09-20"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.xlsx = Path(self.tmp.name) / "book.xlsx"

    def run_blocks(self, rows, pupils, family_rows=(), denied=()):
        book(self.xlsx, rows=rows, family_rows=family_rows)
        src = J.read_source(self.xlsx, CLS, FMT)
        return B.blocks(src, grades(pupils), "2026-09-20", TODAY, denied, FMT)

    def texts(self, res):
        return [r["text"] for r in res["rows"]]


class Texts(unittest.TestCase):
    def test_every_key_is_in_the_book(self):
        t = B.texts()
        for key in ("lists_head", "lists_counts", "lists_family", "lists_family_in", "lists_same", "lists_add", "lists_add_none",
                    "lists_remove", "lists_remove_none", "lists_item", "verdict_same", "verdict_subset", "verdict_missing",
                    "verdict_typo", "fill_head", "fill_blocked", "fill_done", "fill_all", "fill_all_other", "fill_wait", "fill_wait_item", "fill_missing", "fill_item",
                    "fill_date_item", "fill_date_pending", "fill_grades_off", "fill_marks", "fill_notes", "fill_family",
                    "reason_pending", "reason_thematic_pending", "reason_access_denied", "reason_absent_in_mriia", "marker_same"):
            self.assertIn(key, t)

    def test_style(self):
        self.assertEqual(B.style("b #117233"), {"bold": True, "italic": False, "color": "#117233"})
        self.assertEqual(B.style("i #5e6368"), {"bold": False, "italic": True, "color": "#5E6368"})
        self.assertEqual(B.style(""), {"bold": False, "italic": False, "color": None})
        self.assertEqual(B.style("b #ffffff bg#117233"), {"bold": True, "italic": False, "color": "#FFFFFF", "fill": "#117233"})
        self.assertEqual(B.style("bg#117233"), {"bold": False, "italic": False, "color": None, "fill": "#117233"})

    def test_sort_ukrainian(self):
        names = ["\u0404\u0432\u0430", "\u0415\u043c\u0430", "\u0406\u0440\u0430", "\u0418\u043d\u0430", "\u0413\u0430\u043d\u043d\u0430", "\u0490\u0430\u043b\u0430"]
        self.assertEqual(sorted(names, key=B.sort_key),
                         ["\u0413\u0430\u043d\u043d\u0430", "\u0490\u0430\u043b\u0430", "\u0415\u043c\u0430", "\u0404\u0432\u0430", "\u0418\u043d\u0430", "\u0406\u0440\u0430"])


class Blocks(Base):
    def test_same_lists_all_entered(self):
        res = self.run_blocks([(P1, [10, ABS, None])], [(1, M1, [[0, "10", ""], [1, None, "a"]])])
        t, verdict = self.texts(res), B.texts()
        self.assertTrue(res["can_publish"] and res["exact"])
        self.assertIn(verdict["lists_same"][0], t)
        self.assertIn(verdict["verdict_same"][0], t)
        self.assertIn(verdict["fill_all"][0], t)
        self.assertEqual(res["start_row"], 5)  # one pupil on row 3, row 4 empty
        marker = res["marker"]
        self.assertEqual(marker["text"], verdict["marker_same"][0].format(date="20.09"))
        self.assertTrue(marker["bold"] and marker["fill"] and marker["color"])
        blank = t.index("")
        self.assertTrue(t[blank + 1].startswith(verdict["fill_head"][0].split("{")[0]))

    def test_subset_may_publish_and_lists_pending(self):
        res = self.run_blocks([(P1, [10, None, None])], [(1, M1, []), (2, M2, [])])
        t, tx = self.texts(res), B.texts()
        self.assertTrue(res["can_publish"])
        self.assertFalse(res["exact"])
        self.assertIsNone(res["marker"])  # an extra pupil in Mriia: the lists are not the same
        self.assertIn(tx["verdict_subset"][0], t)
        self.assertIn(tx["lists_remove"][0].format(n=1), t)
        self.assertIn(tx["fill_item"][0].format(date="04.09", name=P1, value="10", reason=tx["reason_pending"][0]), t)

    def test_lists_as_data_match_the_block(self):
        res = self.run_blocks([(P1, [10, None, None]), (P2, [9, None, None]), (P3, [8, None, None])],
                              [(1, M1, []), (3, M3, [])], family_rows=(2,))
        lists = res["lists"]
        self.assertEqual((lists["expected"], lists["current"], lists["match"]), (2, 2, 1))
        self.assertEqual((lists["add"], lists["remove"]), ([P2], []))
        self.assertEqual((lists["family"], lists["family_in_mriia"]), ([P3], [P3]))
        self.assertEqual(sorted(p["pupil_id"] for p in lists["active"]), [1, 3])
        t, tx = self.texts(res), B.texts()
        self.assertIn(tx["lists_counts"][0].format(expected=2, current=2, match=1), t)

    def test_missing_pupil_waits_and_says_why(self):
        res = self.run_blocks([(P1, [10, ABS, None]), (P2, [9, ABS, None])], [(1, M1, [[0, "10", ""], [1, None, "a"]])])
        t, tx = self.texts(res), B.texts()
        self.assertTrue(res["can_publish"])
        self.assertIn(tx["verdict_missing"][0].format(n=1), t)
        self.assertIn(tx["fill_wait"][0].format(n=1), t)
        self.assertIn(tx["fill_wait_item"][0].format(i=1, name=P2, grades=1, absences=1, thematic=0, reason=tx["reason_wait_missing"][0]), t)
        self.assertIn(tx["fill_all_other"][0], t)
        self.assertNotIn(tx["fill_all"][0], t)

    def test_family_and_denied(self):
        res = self.run_blocks([(P1, [10, ABS, None]), (P3, [8, None, None])], [(1, M1, [[0, "10", ""]]), (3, M3, [])],
                              family_rows=(1,), denied=[[1, 1001]])
        t, tx = self.texts(res), B.texts()
        self.assertTrue(any(x.startswith(tx["lists_family"][0].split("(")[0]) and P3 in x for x in t))
        self.assertIn(tx["fill_item"][0].format(date="11.09", name=P1, value=ABS, reason=tx["reason_access_denied"][0]), t)
        self.assertIn(tx["fill_family"][0].format(n=1), t)

    def test_many_pending_by_date(self):
        rows = [(f"{P1}{chr(0x430 + i)}", [10, ABS, 9]) for i in range(8)]
        pupils = [(i + 1, f"{P1}{chr(0x430 + i)} X", []) for i in range(8)]
        res = self.run_blocks(rows, pupils)
        tx = B.texts()
        self.assertIn(tx["fill_date_pending"][0].format(date="04.09", n=8, grades=8, absences=0, reason=tx["reason_pending"][0]), self.texts(res))

    def test_absent_conflict_shows_the_table_mark(self):
        res = self.run_blocks([(P1, [10, None, None])], [(1, M1, [[0, None, "a"]])])
        tx = B.texts()
        why = tx["reason_absent_in_mriia"][0].format(mriia=FMT["absent"][0])
        self.assertIn(tx["fill_item"][0].format(date="04.09", name=P1, value="10", reason=why), self.texts(res))



class Marker(Base):
    def test_pupil_removed_from_the_group_is_not_a_difference(self):
        # M2 was taken out of the group in Mriia: "not listed" on every lesson (a blue row in Mriia)
        out = [[0, None, "x"], [1, None, "x"], [2, None, "x"]]
        res = self.run_blocks([(P1, [10, None, None])], [(1, M1, [[0, "10", ""]]), (2, M2, out)])
        t, tx = self.texts(res), B.texts()
        self.assertTrue(res["exact"])
        self.assertIn(tx["lists_same"][0], t)
        self.assertIsNotNone(res["marker"])
        self.assertEqual(res["lists"]["remove"], [])
        self.assertEqual(res["lists"]["current"], 1)

    def test_missing_pupil_no_marker(self):
        res = self.run_blocks([(P1, [10, None, None]), (P2, [9, None, None])], [(1, M1, [])])
        self.assertIsNone(res["marker"])

    def test_text_shows_the_marker_first(self):
        book(self.xlsx, rows=[(P1, [10, None, None])])
        src, gr = Path(self.tmp.name) / "src.json", Path(self.tmp.name) / "gr.json"
        import json
        src.write_text(json.dumps(J.read_source(self.xlsx, CLS, FMT), ensure_ascii=False), encoding="utf-8")
        gr.write_text(json.dumps(grades([(1, M1, [[0, "10", ""]])]), ensure_ascii=False), encoding="utf-8")
        import contextlib, io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            B.main([str(src), str(gr), "--date", "2026-09-20", "--today", TODAY, "--text"])
        self.assertTrue(buf.getvalue().startswith("[A1:B1] "))


if __name__ == "__main__":
    unittest.main()
