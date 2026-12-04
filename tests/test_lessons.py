"""Tests for scripts/lessons.py: dates from the schedule and calendar, parity, holidays, exceptions.

Reference dates come from the example schedule and plans (examples/data). Tests that
check the schedule itself ignore the exceptions file (it has a sample row).
"""
import datetime as dt
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _data  # noqa: E402,F401  (examples/data before the scripts are imported)
import lessons as L  # noqa: E402

A, B, V, G = "\u0410", "\u0411", "\u0412", "\u0413"  # class letters
SEM = "2026-27-s1"  # reference data below belongs to this semester


def d(s):
    return dt.date.fromisoformat(s)


def schedule(exceptions=()):
    """Example schedule and calendar with the given exception rows instead of the file."""
    fm, slots = L.load_schedule(L.schedule_path(SEM))
    fm["_exceptions"] = list(exceptions)
    return fm, slots, L.load_calendar(fm["school_year"])


def lessons_of(cls, exceptions=()):
    """[(lesson number, date, slot dict)] of a class."""
    return list(L.class_lessons(cls, *schedule(exceptions)))


def dates(cls, exceptions=()):
    return [day.isoformat() for k, day, s in lessons_of(cls, exceptions) if k is not None]


def exc(action, day, cls, slot=None, to_date=None, to_slot=None, note=""):
    return {"date": d(day), "slot": slot, "classes": None if cls is None else [cls], "action": action,
            "to_date": d(to_date) if to_date else None, "to_slot": to_slot, "note": note}


class Parsers(unittest.TestCase):
    def test_frontmatter_scalars_lists_comments(self):
        fm = L.frontmatter('---\na: 1   # comment\nb: "x y"\nc: [p, "q", r]\n---\nbody\n')
        self.assertEqual(fm, {"a": "1", "b": "x y", "c": ["p", "q", "r"]})

    def test_frontmatter_missing(self):
        self.assertEqual(L.frontmatter("# title\n"), {})

    def test_table_rows_skip_header_and_separator(self):
        text = "| h1 | h2 |\n| --- | --- |\n| a | b |\n| c |  |\n\ntext\n| H |\n| --- |\n| z |\n"
        self.assertEqual(L.table_rows(text), [["a", "b"], ["c", ""], ["z"]])


class Schedule(unittest.TestCase):
    def test_weekly_class(self):
        got = dates("6-" + A)
        self.assertEqual(len(got), 15)
        self.assertEqual(got[0], "2026-09-02")
        self.assertEqual(got[-1], "2026-12-16")
        self.assertTrue(all(d(x).weekday() == 2 for x in got))

    def test_term_starts_on_tuesday(self):
        # 01.09.2026 is a Tuesday: a Tuesday class starts on it, a Monday one would start on 07.09
        got = dates("4-" + A)
        self.assertEqual(got[0], "2026-09-01")
        self.assertEqual(len(got), 15)

    def test_numbering_is_consecutive(self):
        for cls in ("3-" + B, "5-" + V, "9-" + A, "11-" + B):
            numbers = [k for k, _, _ in lessons_of(cls)]
            self.assertEqual(numbers, list(range(1, len(numbers) + 1)), cls)

    def test_no_lessons_in_holidays(self):
        off = [(s, e) for s, e in schedule()[2]]
        autumn = (d("2026-10-26"), d("2026-11-01"))
        self.assertIn(autumn, off)
        for cls in {s["class"] for s in schedule()[1]}:
            for day in dates(cls):
                self.assertFalse(autumn[0] <= d(day) <= autumn[1], (cls, day))

    def test_no_lessons_outside_term(self):
        fm = schedule()[0]
        for cls in {s["class"] for s in schedule()[1]}:
            for day in dates(cls):
                self.assertTrue(fm["valid_from"] <= day <= fm["valid_to"], (cls, day))

    def test_reference_lessons_of_a_day(self):
        fm, slots, off = schedule()
        found = {}
        for cls in {s["class"] for s in slots}:
            for k, day, s in L.class_lessons(cls, fm, slots, off):
                if day == d("2026-11-12"):
                    found[cls] = (s["n"], k)
        self.assertEqual(found, {"9-" + A: (1, 15), "9-" + G: (2, 15), "5-" + V: (3, 10), "6-" + G: (4, 10),
                                 "4-" + V: (5, 10)})

    def test_slot_time(self):
        k, day, s = lessons_of("5-" + V)[8]
        self.assertEqual((k, day.isoformat(), s["n"], s["time"]), (9, "2026-11-05", 3, "10:05\u201310:50"))


class Parity(unittest.TestCase):
    """Week 1 (from 01.09) is odd; holiday weeks are not counted (parity_skips_holidays)."""

    def test_even_weeks_thursday(self):
        # 9-G has a Thursday lesson in even weeks only: weeks 2, 4, 6, 8, then 10 (the holiday week is skipped)
        thursdays = [x for x in dates("9-" + G) if d(x).weekday() == 3]
        self.assertEqual(thursdays[:6], ["2026-09-10", "2026-09-24", "2026-10-08", "2026-10-22", "2026-11-12", "2026-11-26"])

    def test_shared_slot_alternates(self):
        # Thursday slot 2: 9-G in even weeks, 9-B in odd weeks
        thu = {}
        for cls in ("9-" + G, "9-" + B):
            for k, day, s in lessons_of(cls):
                if day.weekday() == 3 and s["n"] == 2:
                    thu[day.isoformat()] = cls
        self.assertEqual(thu["2026-09-03"], "9-" + B)
        self.assertEqual(thu["2026-09-10"], "9-" + G)
        self.assertEqual(thu["2026-10-22"], "9-" + G)  # week 8
        self.assertEqual(thu["2026-11-05"], "9-" + B)  # week 9 right after the holidays
        self.assertEqual(thu["2026-12-17"], "9-" + B)
        thursdays = sorted(x for x in thu if d(x) >= d("2026-09-03"))
        self.assertEqual(len(thursdays), len(set(thursdays)))
        self.assertEqual(len(thu), 15)

    def test_counting_holiday_weeks_flips_parity(self):
        fm, slots, off = schedule()
        fm["parity_skips_holidays"] = "false"
        thursdays = [day.isoformat() for k, day, s in L.class_lessons("9-" + G, fm, slots, off) if day.weekday() == 3]
        self.assertIn("2026-11-05", thursdays)
        self.assertNotIn("2026-11-12", thursdays)


class Plans(unittest.TestCase):
    def test_record_takes_plan_topic(self):
        plans = L.load_plans(SEM)
        cls = "5-" + V
        pfm, topics = plans[cls]
        k, day, s = lessons_of(cls)[8]
        r = L.lesson_record(cls, k, day, s, plans[cls])
        self.assertEqual(r["lesson"], 9)
        self.assertEqual(r["topic"], topics[9][1])
        self.assertEqual(r["lesson_topic"], r["topic"])
        self.assertTrue(r["in_plan"])
        self.assertEqual(r["grade"], "5")

    def test_workbook_topic_for_primary(self):
        # grade 4 profile: topic_from workbook, the topic with printed number = lesson number
        plans = L.load_plans(SEM)
        cls = "4-" + A
        pfm, topics = plans[cls]
        self.assertEqual(pfm["_fields"].get("topic_from"), "workbook")
        k, day, s = lessons_of(cls)[9]
        r = L.lesson_record(cls, k, day, s, plans[cls])
        entry = pfm["_workbook"][10]
        self.assertEqual((r["lesson"], r["lesson_topic"], r["workbook"]), (10, entry["title"], [entry["index"]]))
        self.assertEqual(r["topic"], topics[10][1])

    def test_lesson_outside_plan(self):
        plans = L.load_plans(SEM)
        cls = "5-" + V
        k, day, s = lessons_of(cls)[-1]
        r = L.lesson_record(cls, 99, day, s, plans[cls])
        self.assertFalse(r["in_plan"])
        self.assertIsNone(r["topic"])

    def test_every_class_has_a_plan(self):
        plans = L.load_plans(SEM)
        for cls in {s["class"] for s in schedule()[1]}:
            self.assertIn(cls, plans)


class Exceptions(unittest.TestCase):
    cls = "4-" + V  # Thursdays, slot 5

    def test_no_exceptions_no_change(self):
        self.assertEqual(len(dates(self.cls)), 15)

    def test_cancel_shifts_topics(self):
        got = lessons_of(self.cls, [exc("cancel", "2026-11-12", self.cls, note="trip")])
        by_day = {day.isoformat(): (k, s) for k, day, s in got}
        k, s = by_day["2026-11-12"]
        self.assertIsNone(k)
        self.assertTrue(s["cancelled"])
        self.assertEqual(s["note"], "trip")
        self.assertEqual(by_day["2026-11-05"][0], 9)
        self.assertEqual(by_day["2026-11-19"][0], 10)
        self.assertEqual(by_day["2026-12-17"][0], 14)

    def test_cancel_by_slot_only_hits_that_slot(self):
        got = lessons_of(self.cls, [exc("cancel", "2026-11-12", self.cls, slot=4)])
        self.assertEqual(len([k for k, _, _ in got if k is None]), 0)

    def test_cancel_other_class_no_effect(self):
        self.assertEqual(len(dates(self.cls, [exc("cancel", "2026-11-12", "4-" + A)])), 15)

    def test_cancel_all_classes(self):
        rows = [exc("cancel", "2026-11-11", None)]
        fm, slots, off = schedule(rows)
        for cls in {s["class"] for s in slots}:
            for k, day, s in L.class_lessons(cls, fm, slots, off):
                if day == d("2026-11-11"):
                    self.assertIsNone(k, cls)

    def test_move_changes_date_slot_and_time(self):
        cls = "6-" + G  # Thursdays, slot 4
        got = lessons_of(cls, [exc("move", "2026-11-19", cls, slot=4, to_date="2026-11-23", to_slot=6)])
        moved = [(k, day, s) for k, day, s in got if s.get("moved_from")]
        self.assertEqual(len(moved), 1)
        k, day, s = moved[0]
        self.assertEqual((day.isoformat(), s["n"], s["time"], s["moved_from"], s["wd"]),
                         ("2026-11-23", 6, "12:55\u201313:40", "2026-11-19", 0))
        self.assertNotIn("2026-11-19", dates(cls, [exc("move", "2026-11-19", cls, slot=4, to_date="2026-11-23", to_slot=6)]))
        self.assertEqual(len(got), 15)

    def test_move_keeps_slot_when_empty(self):
        got = lessons_of(self.cls, [exc("move", "2026-11-12", self.cls, to_date="2026-11-16")])
        k, day, s = next(x for x in got if x[2].get("moved_from"))
        self.assertEqual((day.isoformat(), s["n"], k), ("2026-11-16", 5, 10))

    def test_move_across_lessons_reorders_topics(self):
        # lesson of 12.11 moved after the lesson of 19.11: it gets the later plan number
        got = lessons_of(self.cls, [exc("move", "2026-11-12", self.cls, to_date="2026-11-20")])
        by_day = {day.isoformat(): k for k, day, s in got}
        self.assertEqual((by_day["2026-11-19"], by_day["2026-11-20"]), (10, 11))

    def test_cancel_applies_after_move(self):
        rows = [exc("move", "2026-11-12", self.cls, to_date="2026-11-16"), exc("cancel", "2026-11-16", self.cls)]
        got = lessons_of(self.cls, rows)
        self.assertEqual([day.isoformat() for k, day, s in got if k is None], ["2026-11-16"])

    def test_merge_covers_two_lessons(self):
        got = lessons_of(self.cls, [exc("merge", "2026-12-03", self.cls)])
        by_day = {day.isoformat(): (k, s) for k, day, s in got}
        self.assertEqual(by_day["2026-12-03"][0], 13)
        self.assertEqual(by_day["2026-12-03"][1]["covers"], 2)
        self.assertEqual(by_day["2026-12-10"][0], 15)

    def test_merge_record_lists_next_topic(self):
        plans = L.load_plans(SEM)
        pfm, topics = plans[self.cls]
        k, day, s = next(x for x in lessons_of(self.cls, [exc("merge", "2026-12-10", self.cls)]) if x[1] == d("2026-12-10"))
        r = L.lesson_record(self.cls, k, day, s, plans[self.cls])
        self.assertEqual(r["lesson"], 14)
        self.assertEqual([m["lesson"] for m in r["merged"]], [15])
        self.assertEqual(r["merged"][0]["topic"], topics[15][1])

    def test_online_keeps_numbering(self):
        got = lessons_of(self.cls, [exc("online", "2026-11-12", self.cls, note="alert")])
        by_day = {day.isoformat(): (k, s) for k, day, s in got}
        self.assertEqual(dates(self.cls), [day.isoformat() for k, day, s in got if k is not None])
        k, s = by_day["2026-11-12"]
        self.assertTrue(s["online"])
        self.assertEqual(s["note"], "alert")
        self.assertFalse(by_day["2026-11-19"][1].get("online", False))

    def test_online_all_classes_and_record(self):
        plans = L.load_plans(SEM)
        fm, slots, off = schedule([exc("online", "2026-11-19", None)])
        seen = 0
        for cls in {s["class"] for s in slots}:
            for k, day, s in L.class_lessons(cls, fm, slots, off):
                r = L.lesson_record(cls, k, day, s, plans.get(cls))
                self.assertEqual(r["online"], day == d("2026-11-19"), (cls, day))
                seen += day == d("2026-11-19")
        self.assertGreater(seen, 1)

    def test_online_with_merge(self):
        rows = [exc("merge", "2026-12-03", self.cls, note="m"), exc("online", "2026-12-03", self.cls, note="o")]
        k, day, s = next(x for x in lessons_of(self.cls, rows) if x[1] == d("2026-12-03"))
        self.assertEqual((k, s["covers"], s["online"], s["note"]), (13, 2, True, "m; o"))

    def test_cancelled_record(self):
        plans = L.load_plans(SEM)
        k, day, s = next(x for x in lessons_of(self.cls, [exc("cancel", "2026-11-12", self.cls)]) if x[0] is None)
        r = L.lesson_record(self.cls, k, day, s, plans[self.cls])
        self.assertTrue(r["cancelled"])
        self.assertIsNone(r["lesson"])
        self.assertIsNone(r["lesson_topic"])
        self.assertEqual(r["merged"], [])


class ExceptionsFile(unittest.TestCase):
    HEAD = ('---\naction_cancel: "x-cancel"\naction_move: "x-move"\naction_merge: "x-merge"\nall_marker: "x-all"\n---\n\n'
            "| d | n | c | a | nd | nn | note |\n| --- | --- | --- | --- | --- | --- | --- |\n")

    def load(self, rows):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.md"
            path.write_text(self.HEAD + rows, encoding="utf-8")
            return L.load_exceptions(path)

    def test_missing_file(self):
        self.assertEqual(L.load_exceptions(Path("/nonexistent/x.md")), [])

    def test_parse_rows(self):
        got = self.load("| 2026-11-16 |  | 5-A, 5-B | x-cancel |  |  | why |\n"
                        "| 2026-11-17 | 6 | 5-A | x-move | 2026-11-19 | 7 |  |\n"
                        "| 2026-11-20 |  | x-all | x-cancel |  |  |  |\n"
                        "| 2026-11-20 |  | 5-A | unknown |  |  |  |\n")
        self.assertEqual(got[0], {"date": d("2026-11-16"), "slot": None, "classes": ["5-A", "5-B"], "action": "cancel",
                                  "to_date": None, "to_slot": None, "note": "why"})
        self.assertEqual((got[1]["action"], got[1]["slot"], got[1]["to_date"], got[1]["to_slot"]), ("move", 6, d("2026-11-19"), 7))
        self.assertIsNone(got[2]["classes"])
        self.assertIsNone(got[3]["action"])

    def test_bad_row_exits_with_message(self):
        with self.assertRaises(SystemExit) as cm:
            self.load("| 16.11.2026 |  | 5-A | x-cancel |  |  |  |\n")
        self.assertIn("validate.py", str(cm.exception))

    def test_example_file_loads(self):
        fm, _ = L.load_schedule(L.schedule_path(SEM))
        self.assertIsInstance(fm["_exceptions"], list)
        self.assertTrue(all(e["action"] in L.ACTIONS for e in fm["_exceptions"]))



class FrontValue(unittest.TestCase):
    def test_comment_after_quoted_value(self):
        self.assertEqual(L.front_value('"C# basics"  # note'), "C# basics")

    def test_hash_inside_a_word_is_not_a_comment(self):
        self.assertEqual(L.front_value("https://x.org/a#b"), "https://x.org/a#b")

    def test_commas_inside_quoted_list_items(self):
        self.assertEqual(L.front_value('["x, y", z]  # c'), ["x, y", "z"])
        self.assertEqual(L.front_value("[a, 'b, c']"), ["a", "b, c"])

    def test_apostrophe_inside_a_word(self):
        word = "\u043a\u043e\u043c\u043f'\u044e\u0442\u0435\u0440"
        self.assertEqual(L.front_value(f"{word} # tail"), word)
        self.assertEqual(L.front_value(f'"{word}, x"   # c'), f"{word}, x")

    def test_empty(self):
        self.assertEqual(L.front_value("#only"), "")
        self.assertEqual(L.front_value("[]"), [])


class Cli(unittest.TestCase):
    SCRIPT = str(Path(L.__file__))

    def run_cli(self, *args):
        import subprocess
        r = subprocess.run([sys.executable, self.SCRIPT, *args], capture_output=True, text=True)
        return r.returncode, r.stdout.strip(), r.stderr.strip()

    def test_holiday_reason(self):
        code, out, _ = self.run_cli("on", "2026-10-30")
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("No lessons: "), out)

    def test_weekend_and_empty_weekday(self):
        self.assertEqual(self.run_cli("on", "2026-11-15")[1], "No lessons: weekend.")
        self.assertEqual(self.run_cli("on", "2026-11-20")[1], "No lessons in the schedule on Fri.")

    def test_json_stays_a_list(self):
        self.assertEqual(self.run_cli("on", "2026-10-30", "--json")[1], "[]")

    def test_outside_every_term(self):
        code, _, err = self.run_cli("on", "2026-08-20")
        self.assertEqual(code, 1)
        self.assertIn("outside every term", err)

    def test_unknown_class(self):
        code, _, err = self.run_cli("class", "8-" + A, "--semester", SEM)
        self.assertEqual(code, 1)
        self.assertIn("Unknown class", err)


class DataFolderTest(unittest.TestCase):
    """The data folder is data/ next to the code unless ATA_DATA points elsewhere."""

    def data_of(self, env_value):
        import os
        import subprocess
        env = {k: v for k, v in os.environ.items() if k != "ATA_DATA"}
        if env_value is not None:
            env["ATA_DATA"] = env_value
        code = "import lessons; print(lessons.DATA); print(lessons.REPO)"
        out = subprocess.run([sys.executable, "-c", code], cwd=str(L.REPO / "scripts"), env=env,
                             capture_output=True, text=True, check=True).stdout.split("\n")
        return Path(out[0]), Path(out[1])

    def test_default_is_data_next_to_code(self):
        data, repo = self.data_of(None)
        self.assertEqual(data, repo / "data")

    def test_env_overrides_and_repo_stays(self):
        with tempfile.TemporaryDirectory() as tmp:
            data, repo = self.data_of(tmp)
            self.assertEqual(data, Path(tmp).resolve())
            self.assertEqual(repo, L.REPO)


class ProfileSwitches(unittest.TestCase):
    """Profile fields day_note and practice_max_pages: defaults for the main lessons, the track turns them."""

    def test_main_lessons_defaults(self):
        self.assertTrue(L.day_note_wanted(5))
        self.assertEqual(L.practice_max_pages(5), 1)

    def test_track_profile(self):
        L.use_track("patronage")
        try:
            self.assertFalse(L.day_note_wanted(7))
            self.assertEqual(L.practice_max_pages(7), 3)
        finally:
            L.use_track(None)

    def test_bad_page_count_falls_back_to_one(self):
        with mock.patch.object(L, "profile_fields", lambda g: {"practice_max_pages": "many"}):
            self.assertEqual(L.practice_max_pages(7), 1)

class TeacherFile(unittest.TestCase):
    TEXT = (
        "# comment\n"
        "teacher: Name Surname   # made up\n"
        "subject: Informatics\n"
        "parallels:\n"
        "  grade-05:   # five\n"
        "    classes:\n"
        "      - {class: 5-A, group: 1, mriia_epy_id: 10, mriia_class_id: 20, students: 14}   # a comment after the row\n"
        "      - {class: 5-B, group: null, mriia_epy_id: null, mriia_class_id: , students: 12}\n"
        "  grade-06:\n"
        "    classes:\n"
        "      - {class: 6-A, group: 2}\n"
        "\n"
        "rules:\n"
        "  publish_requires_status: reviewed  # word\n"
        "  prepare_day_before: true\n"
    )

    def read(self, text=None):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "teacher.yaml")
            path.write_text(text or self.TEXT, encoding="utf-8")
            return L.read_teacher(path)

    def test_fields_parallels_classes_sections(self):
        t = self.read()
        self.assertEqual(t["fields"], {"teacher": "Name Surname", "subject": "Informatics"})
        self.assertEqual(sorted(t["parallels"]), ["grade-05", "grade-06"])
        self.assertEqual([r["class"] for r in t["parallels"]["grade-05"]], ["5-A", "5-B"])
        self.assertEqual(t["sections"]["rules"], {"publish_requires_status": "reviewed", "prepare_day_before": "true"})

    def test_comment_after_a_class_row_keeps_the_class(self):
        row = self.read()["classes"]["5-A"]
        self.assertEqual((row["group"], row["mriia_epy_id"], row["students"], row["line"]), ("1", "10", "14", 7))

    def test_null_and_empty_are_none(self):
        row = self.read()["classes"]["5-B"]
        self.assertEqual((row["group"], row["mriia_epy_id"], row["mriia_class_id"]), (None, None, None))

    def test_first_of_a_repeated_class_wins_and_both_rows_stay(self):
        t = self.read(self.TEXT.replace("{class: 6-A, group: 2}", "{class: 5-A, group: 2}"))
        self.assertEqual(t["classes"]["5-A"]["group"], "1")
        self.assertEqual(len(t["parallels"]["grade-06"]), 1)


if __name__ == "__main__":
    unittest.main()
