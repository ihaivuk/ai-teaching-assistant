"""Tests for the school timetable changes (second table of a schedule file) and the Mriia timetable check.

lessons.school_changes / school_lessons, validate.check_school_changes, journal_check.timetable* (the week of today).
The example schedule has one change: from 2026-11-16, 9-A on Thursday lesson 1 -> lesson 6.
"""
import contextlib
import io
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
import validate as V  # noqa: E402

A, B, V_, G = "\u0410", "\u0411", "\u0412", "\u0413"  # class letters
THU, MON, SUN = "\u0427\u0442", "\u041f\u043d", "\u041d\u0434"  # day names as in the grid header
SEM = "2026-27-s1"


def semester(exceptions=()):
    """Example schedule and calendar with the given exception rows instead of the file."""
    fm, slots = L.load_schedule(L.schedule_path(SEM))
    fm["_exceptions"] = list(exceptions)
    return fm, slots, L.load_calendar(fm["school_year"])


class Changes(unittest.TestCase):
    def test_second_table_is_read(self):
        fm, slots, _ = semester()
        self.assertEqual(len(fm["_changes"]), 1)
        c = fm["_changes"][0]
        self.assertEqual((c["from"].isoformat(), c["wd"], c["n"], c["class"], c["to_wd"], c["to_n"]),
                         ("2026-11-16", 3, 1, "9-" + A, 3, 6))
        self.assertEqual(sorted(fm["_times"]), [1, 2, 3, 4, 5, 6, 7])  # grid only, the change rows are not slots

    def test_lesson_lists_keep_the_grid(self):
        fm, slots, off = semester()
        thursdays = [(d.isoformat(), s["n"]) for k, d, s in L.class_lessons("9-" + A, fm, slots, off) if d.weekday() == 3]
        self.assertIn(("2026-11-19", 1), thursdays)

    def test_school_lessons_apply_the_change(self):
        fm, slots, off = semester()
        got = {(d.isoformat(), s["n"]) for d, s in L.school_lessons("9-" + A, fm, slots, off) if d.weekday() == 3}
        self.assertIn(("2026-11-12", 1), got)          # before the change
        self.assertIn(("2026-11-19", 6), got)          # after it
        self.assertNotIn(("2026-11-19", 1), got)
        changed = [s for d, s in L.school_lessons("9-" + A, fm, slots, off) if d.isoformat() == "2026-11-19"][0]
        self.assertEqual((changed["time"][:5], changed["change"]["to_n"]), ("12:55", 6))

    def test_moved_lesson_is_not_changed_again(self):
        exc = {"date": L.date("2026-11-19"), "slot": 1, "classes": ["9-" + A], "action": "move",
               "to_date": L.date("2026-11-19"), "to_slot": 3, "note": ""}
        fm, slots, off = semester([exc])
        got = [(s["n"], s.get("change")) for d, s in L.school_lessons("9-" + A, fm, slots, off) if d.isoformat() == "2026-11-19"]
        self.assertEqual(got, [(3, None)])

    def test_new_day(self):
        fm, slots, off = semester()
        fm["_changes"] = [dict(fm["_changes"][0], to_wd=4, to_n=2)]
        got = {(d.isoformat(), s["n"]) for d, s in L.school_lessons("9-" + A, fm, slots, off)}
        self.assertIn(("2026-11-20", 2), got)  # Thursday 19.11 -> Friday 20.11 of the same week

    def test_bad_row_stops(self):
        with self.assertRaises(SystemExit):
            L.school_changes([["2026-11-16", SUN, "1", "9-" + A, "", "6", ""]], [MON, THU], Path("x.md"))


class Validate(unittest.TestCase):
    GRID = (["n", "t", MON, "Tue", "Wed", THU, "Fri"],
            [(10, ["1", "08:15\u201309:00", "", "", "", "9-" + A, ""]), (11, ["2", "09:10\u201309:55", "", "", "", "", ""])])

    def check(self, row, header=7):
        V.errors.clear()
        fm = {"valid_from": "2026-09-01", "valid_to": "2026-12-18"}
        V.check_school_changes(Path("s.md"), fm, self.GRID, (["h"] * header, [(20, row)]))
        return list(V.errors)

    def test_valid(self):
        self.assertEqual(self.check(["2026-11-16", THU, "1", "9-" + A, "", "2", ""]), [])

    def test_errors(self):
        self.assertTrue(self.check(["2026-11-16", THU, "1", "9-" + A, "", "2", ""], header=6))
        self.assertTrue(self.check(["2027-02-01", THU, "1", "9-" + A, "", "2", ""]))   # outside the term
        self.assertTrue(self.check(["2026-11-16", SUN, "1", "9-" + A, "", "2", ""]))   # unknown day
        self.assertTrue(self.check(["2026-11-16", THU, "9", "9-" + A, "", "2", ""]))   # no such lesson number
        self.assertTrue(self.check(["2026-11-16", THU, "1", "9-" + B, "", "2", ""]))   # class not in that cell
        self.assertTrue(self.check(["2026-11-16", THU, "1", "9-" + A, "", "", ""]))    # nothing changes

    def test_example_data_passes(self):
        V.errors.clear()
        V.warnings.clear()
        with contextlib.redirect_stdout(io.StringIO()):
            try:
                V.main()
            except SystemExit:
                pass
        self.assertEqual(V.errors, [])


class Timetable(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.patch = mock.patch.object(L, "EXCEPTIONS", Path(self.tmp.name))  # no exceptions
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def mriia(self, cls):
        """Mriia lessons equal to the school timetable of a class."""
        fm, slots = L.load_schedule(L.schedule_path(SEM))
        off = L.load_calendar(fm["school_year"])
        return [[d.isoformat(), s["time"][:5]] for d, s in L.school_lessons(cls, fm, slots, off)]

    def test_ids_week(self):
        out = J.timetable_ids(("9-" + A,), today=L.date("2026-12-01"))
        self.assertEqual((out["from"], out["to"]), ("2026-11-30", "2026-12-06"))  # Monday..Sunday of today
        self.assertEqual(out["classes"], [["9-" + A, 10010]])

    def test_same(self):
        r = J.timetable({"classes": {"9-" + A: self.mriia("9-" + A)}}, today=L.date("2026-12-01"))
        self.assertEqual((r["from"], r["to"], r["groups"], r["same"]), ("2026-11-30", "2026-12-06", [], ["9-" + A]))

    def test_change_not_made_in_mriia(self):
        # Mriia still has lesson 1 on Thursdays after the change: one 'time' lesson this week
        have = [[d, "08:15" if (d >= "2026-11-16" and L.date(d).weekday() == 3) else t] for d, t in self.mriia("9-" + A)]
        r = J.timetable({"classes": {"9-" + A: have}}, today=L.date("2026-11-27"))
        self.assertEqual(len(r["groups"]), 1)
        g = r["groups"][0]
        self.assertEqual((g["kind"], g["day"], g["mriia"], g["expected"]), ("time", THU, [1, "08:15"], [6, "12:55"]))
        self.assertEqual((g["dates"], g["past"], g["holiday"], g["change"]["from"]), (["2026-11-26"], 1, False, "2026-11-16"))

    def test_only_this_week(self):
        have = self.mriia("9-" + A)
        have.append(["2026-11-19", "08:15"])                              # old lesson kept next to the new one
        have.append(["2026-11-05", "08:15"])                              # another week: not checked
        drop = next(x for x in have if "2026-11-16" <= x[0] <= "2026-11-22" and L.date(x[0]).weekday() != 3)
        have.remove(drop)                                                 # a lesson missing this week
        r = J.timetable({"classes": {"9-" + A: have}}, today=L.date("2026-11-19"))
        kinds = {(g["kind"], tuple(g["dates"])): g for g in r["groups"]}
        self.assertEqual(set(kinds), {("extra", ("2026-11-19",)), ("missing", (drop[0],))})
        self.assertIsNotNone(kinds[("extra", ("2026-11-19",))]["change"])  # the old slot of the change

    def test_holidays(self):
        r = J.timetable({"classes": {"9-" + A: [["2026-12-24", "08:15"]]}}, today=L.date("2026-12-23"))
        self.assertEqual([(g["kind"], g["holiday"]) for g in r["groups"]], [("extra", True)])

    def test_cancelled_lesson_may_stay_in_mriia(self):
        exc = ('---\naction_cancel: "x-cancel"\naction_move: "x-move"\naction_merge: "x-merge"\nall_marker: "x-all"\n---\n\n'
               "| d | n | c | a | nd | nn | note |\n| --- | --- | --- | --- | --- | --- | --- |\n"
               f"| 2026-11-12 |  | 9-{A} | x-cancel |  |  |  |\n")
        Path(self.tmp.name, "2026-27-s1.md").write_text(exc, encoding="utf-8")
        day = L.date("2026-11-12")
        with_it = J.timetable({"classes": {"9-" + A: self.mriia("9-" + A)}}, today=day)
        without = J.timetable({"classes": {"9-" + A: [x for x in self.mriia("9-" + A) if x[0] != "2026-11-12"]}}, today=day)
        self.assertEqual((with_it["groups"], without["groups"]), ([], []))


class Parity(unittest.TestCase):
    """Example grid: Thursday lesson 2 - 9-G in even weeks, 9-B in odd weeks (09:10)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.patch = mock.patch.object(L, "EXCEPTIONS", Path(self.tmp.name))
        self.patch.start()
        fm, slots = L.load_schedule(L.schedule_path(SEM))
        off = L.load_calendar(fm["school_year"])
        self.lessons = [[d.isoformat(), s["time"][:5]] for d, s in L.school_lessons("9-" + B, fm, slots, off)]
        thursdays = [(d, w) for d, w in L.school_days(fm, off) if d.weekday() == 3 and d.isoformat() >= "2026-11-02"]
        self.odd = next(d for d, w in thursdays if w % 2)
        self.even = next(d for d, w in thursdays if not w % 2)

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def run_week(self, have, day):
        return J.timetable({"classes": {"9-" + B: have}}, today=day)

    def test_week_parity(self):
        r = self.run_week(self.lessons, self.even)
        self.assertEqual((r["week"]["parity"], r["groups"]), ("even", []))
        self.assertEqual(self.run_week(self.lessons, self.odd)["week"]["parity"], "odd")

    def test_lesson_in_a_week_of_the_other_parity(self):
        r = self.run_week(self.lessons + [[self.even.isoformat(), "09:10"]], self.even)
        g, = r["groups"]
        self.assertEqual((g["kind"], g["weeks"], g["hint"]), ("extra", "odd", "other_parity"))

    def test_missing_lesson_of_its_parity(self):
        r = self.run_week([x for x in self.lessons if x != [self.odd.isoformat(), "09:10"]], self.odd)
        g, = r["groups"]
        self.assertEqual((g["kind"], g["expected"], g["weeks"], g["hint"]), ("missing", [2, "09:10"], "odd", "add_parity"))

    def test_lesson_of_every_week(self):
        monday = self.odd - L.dt.timedelta(days=3)
        r = self.run_week([x for x in self.lessons if x[0] != monday.isoformat()], self.odd)
        g, = r["groups"]
        self.assertEqual((g["kind"], g["weeks"], g["hint"]), ("missing", "all", "add"))

    def test_lesson_not_in_the_grid(self):
        r = self.run_week(self.lessons + [[self.odd.isoformat(), "12:55"]], self.odd)
        g, = r["groups"]
        self.assertEqual((g["weeks"], g["hint"]), (None, "remove"))


class Collector(unittest.TestCase):
    def test_placeholder_line(self):
        js = (Path(__file__).resolve().parent.parent / "skills/mriia-student-lists-check/scripts/timetable.js").read_text(encoding="utf-8")
        self.assertIn('const IDS = {"from": "", "to": "", "classes": []};', js)
        self.assertIn("window.__timetable", js)
        self.assertNotIn("POST", js)


if __name__ == "__main__":
    unittest.main()
