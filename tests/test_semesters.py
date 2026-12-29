"""Tests for semesters as a parameter: choosing a semester, numbering and parity across semesters.

A fake semester 2 is built in a temporary folder: a copy of the semester 1 schedule with
the dates of semester 2 (calendar: 2027-01-11..2027-05-31) and, if needed, a small plan.
"""
import contextlib
import datetime as dt
import io
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _data  # noqa: E402,F401  (examples/data before the scripts are imported)
import lessons as L  # noqa: E402
import profiles as P  # noqa: E402
import validate as V_  # noqa: E402

A, B, V, G = "\u0410", "\u0411", "\u0412", "\u0413"  # class letters
S1, S2 = "2026-27-s1", "2026-27-s2"
EX_SCHEDULES, EX_PLANS = L.SCHEDULES, L.PLANS_ROOT

PLAN_S2 = f"""---
subject: x
grade: 5
classes: [5-{A}, 5-{B}, 5-{V}]
school_year: 2026-27
semester: 2
lessons: 3
columns: [n, topic, notes]
---

**Unit {{u1}}. Text**

| n | topic | notes |
| --- | --- | --- |
| {{n}} | t16 |  |
| {{n1}} | t17 |  |

**Unit {{u2}}. Next**

| n | topic | notes |
| --- | --- | --- |
| {{n2}} | t18 |  |
"""


def plan_s2(first=16, unit=4):
    return PLAN_S2.format(n=first, n1=first + 1, n2=first + 2, u1=unit, u2=unit + 1)


class TwoSemesters(unittest.TestCase):
    """Data folders with the example semester 1 and a fake semester 2."""

    week_count_from = "2026-09-01"
    s2_plan = None

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        sched, plans, exc = root / "schedule", root / "thematic-plan", root / "exceptions"
        sched.mkdir()
        exc.mkdir()
        shutil.copy(EX_SCHEDULES / f"{S1}.md", sched)
        text = (EX_SCHEDULES / f"{S1}.md").read_text(encoding="utf-8")
        for key, value in (("semester", "2"), ("valid_from", "2027-01-11"), ("valid_to", "2027-05-31"),
                           ("week_count_from", self.week_count_from)):
            text = re.sub(rf"^{key}:.*$", f"{key}: {value}", text, count=1, flags=re.M)
        (sched / f"{S2}.md").write_text(text, encoding="utf-8")
        shutil.copytree(EX_PLANS / S1, plans / S1)
        (plans / S2).mkdir()
        if self.s2_plan:
            (plans / S2 / "grade-05.md").write_text(self.s2_plan, encoding="utf-8")
        self.patches = [mock.patch.object(L, "SCHEDULES", sched), mock.patch.object(L, "PLANS_ROOT", plans),
                        mock.patch.object(L, "EXCEPTIONS", exc), mock.patch.dict(os.environ, {"ATA_LIB": self.tmp.name})]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def lessons(self, cls, sem=S2):
        fm, slots, off, plans = L.load_semester(sem)
        return [(k, day.isoformat()) for k, day, s in L.class_lessons(cls, fm, slots, off, L.first_lesson(cls, sem, plans))]


class ChoosingSemester(TwoSemesters):
    def test_semesters_in_date_order(self):
        self.assertEqual([s for s, _, _ in L.semesters()], [S1, S2])

    def test_semester_of_a_date(self):
        for day, sem in (("2026-08-20", S1), ("2026-11-15", S1), ("2026-12-18", S1),
                         ("2026-12-25", S2), ("2027-01-11", S2), ("2027-07-01", S2)):
            self.assertEqual(L.semester_for(L.date(day)), sem, day)

    def test_explicit_semester(self):
        self.assertEqual(L.pick_semester(S1, L.date("2027-02-01")), S1)
        with self.assertRaises(SystemExit):
            L.pick_semester("2026-27-s3")

    def test_previous_semester(self):
        self.assertEqual(L.previous_semester(S2), S1)
        self.assertIsNone(L.previous_semester(S1))

    def test_take_option(self):
        self.assertEqual(L.take_option(["class", "5-A", "--semester", S2, "--json"], "--semester"),
                         (S2, ["class", "5-A", "--json"]))
        self.assertEqual(L.take_option(["on", "x"], "--semester"), (None, ["on", "x"]))


class MissingSchedule(unittest.TestCase):
    """The example data: the calendar has semester 2 (2027-01-11..2027-05-31), the schedule folder does not."""

    def test_given_date_in_the_term_stops(self):
        for day in ("2027-01-11", "2027-02-01", "2027-03-23", "2027-05-31"):
            with self.assertRaises(SystemExit) as e:
                L.semester_for(L.date(day))
            self.assertIn(f"{S2}.md", str(e.exception))

    def test_dates_outside_the_term_as_before(self):
        for day in ("2026-08-20", "2026-12-18", "2026-12-25", "2027-01-10", "2027-07-01"):
            self.assertEqual(L.semester_for(L.date(day)), S1, day)

    def test_day_commands_do_not_call_it_a_free_day(self):
        with self.assertRaises(SystemExit) as e:
            P.day("2027-01-14")
        self.assertIn(f"{S2}.md", str(e.exception))

    def test_today_by_default_warns_once_and_goes_on(self):
        class Today(dt.date):
            @classmethod
            def today(cls):
                return cls(2027, 2, 1)
        err = io.StringIO()
        with mock.patch.object(L.dt, "date", Today), mock.patch.object(L, "_warned", set()), contextlib.redirect_stderr(err):
            self.assertEqual([L.semester_for(), L.pick_semester()], [S1, S1])
        self.assertEqual(err.getvalue().count("WARNING"), 1)
        self.assertIn(f"{S2}.md", err.getvalue())

    def test_term_ids_follow_the_calendar(self):
        self.assertEqual([(sem, start.isoformat()) for sem, _, start, _ in L.calendar_terms()],
                         [(S1, "2026-09-01"), (S2, "2027-01-11")])


class ScheduleAdded(TwoSemesters):
    def test_nothing_is_missing(self):
        for day in ("2026-11-15", "2026-12-25", "2027-01-11", "2027-05-31"):
            self.assertIsNone(L.missing_schedule(L.date(day)), day)


class NumberingWithoutPlan(TwoSemesters):
    def test_continues_after_previous_plan(self):
        # grade 5 plan of semester 1 ends with lesson 15: semester 2 goes on from 16
        self.assertEqual(L.first_lesson("5-" + V, S2), 16)
        got = self.lessons("5-" + V)
        self.assertEqual(got[0], (16, "2027-01-14"))

    def test_semester_1_starts_at_1(self):
        self.assertEqual(L.first_lesson("5-" + V, S1), 1)

    def test_unknown_class_starts_at_1(self):
        self.assertEqual(L.first_lesson("8-" + A, S2), 1)


class NumberingFromPlan(TwoSemesters):
    s2_plan = plan_s2(first=16)

    def test_plan_gives_first_number_and_topics(self):
        fm, slots, off, plans = L.load_semester(S2)
        cls = "5-" + A
        k, day, s = next(L.class_lessons(cls, fm, slots, off, L.first_lesson(cls, S2, plans)))
        r = L.lesson_record(cls, k, day, s, plans[cls])
        self.assertEqual((r["lesson"], r["topic"], r["unit"], r["plan_file"].split("/")[-2]), (16, "t16", 4, S2))

    def test_day_folders_use_semester_2(self):
        entries = [e for e in P.day("2027-01-14") if e["grade"] == 5]
        self.assertEqual(len(entries), 1)
        self.assertIn(f"/lessons/{S2}/days/2027-01-14/slot3_grade-05", entries[0]["dir"])
        self.assertTrue(entries[0]["base_dir"].endswith(f"{S2}/base/grade-05/lesson-16"))

    def test_paths_default_and_explicit_semester(self):
        self.assertTrue(P.paths("5-" + V, 16, S2)["base_dir"].endswith(f"{S2}/base/grade-05/lesson-16"))
        self.assertTrue(P.paths("5-" + V, 9, S1)["days"])

    def test_profile_found_without_plan_in_current_semester(self):
        # grade 9 has no plan in semester 2 yet: settings still resolve from semester 1
        with mock.patch.object(L, "semester_for", return_value=S2):
            self.assertEqual(P.resolve("9-" + A)["grade"], 9)


class Parity(TwoSemesters):
    def test_parity_continues_from_september(self):
        # semester 1 ends in week 15 (holiday weeks skipped); 11.01.2027 starts week 16, even:
        # 9-G has its even-week Thursday lesson on 14.01
        self.assertIn("2027-01-14", [d for _, d in self.lessons("9-" + G)])


class ParityRestarts(TwoSemesters):
    week_count_from = "2027-01-11"

    def test_parity_restarts(self):
        self.assertNotIn("2027-01-14", [d for _, d in self.lessons("9-" + G)])
        self.assertIn("2027-01-21", [d for _, d in self.lessons("9-" + G)])

    def test_semester_1_unchanged(self):
        self.assertEqual(len(self.lessons("9-" + G, S1)), 22)


class PlanContinuity(unittest.TestCase):
    """validate.check_plan with the end of the previous semester's plan."""

    parallels = {"grade-05": {"classes": [{"class": f"5-{x}"} for x in (A, B, V)]}}

    def check(self, text, prev):
        V_.errors.clear()
        V_.warnings.clear()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "grade-05.md"
            path.write_text(text, encoding="utf-8")
            V_.check_plan(path, self.parallels, prev)
        return list(V_.errors)

    def test_plan_end_of_example_plan(self):
        self.assertEqual(V_.plan_end(EX_PLANS / S1 / "grade-05.md"), (15, 4))
        self.assertIsNone(V_.plan_end(EX_PLANS / S2 / "grade-05.md"))

    def test_continues(self):
        self.assertEqual(self.check(plan_s2(16, 4), (15, 4)), [])
        self.assertEqual(self.check(plan_s2(16, 5), (15, 4)), [])

    def test_restarted_numbering(self):
        self.assertTrue([e for e in self.check(plan_s2(1, 4), (15, 4)) if "expected 16" in e])

    def test_skipped_unit(self):
        self.assertTrue([e for e in self.check(plan_s2(16, 6), (15, 4)) if "expected 4 or 5" in e])

    def test_first_semester_starts_at_1(self):
        self.assertTrue([e for e in self.check(plan_s2(16, 4), None) if "expected 1" in e])
        self.assertEqual(self.check(plan_s2(1, 1), None), [])


if __name__ == "__main__":
    unittest.main()
