"""Tests for scripts/online_lessons.py: expected format of lessons and the plan of changes in Mriia."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _data  # noqa: E402,F401  (examples/data before the scripts are imported)
import lessons as L  # noqa: E402
import online_lessons as O  # noqa: E402

A, B, V, G = "\u0410", "\u0411", "\u0412", "\u0413"  # class letters
SEM = "2026-27-s1"
LINK = "https://meet.google.com/aaa-bbbb-ccc"
EXC_HEAD = ('---\nsemester: 1\naction_cancel: "x-cancel"\naction_move: "x-move"\naction_merge: "x-merge"\n'
            'action_online: "x-online"\nall_marker: "x-all"\n---\n\n'
            "| d | n | c | a | nd | nn | note |\n| --- | --- | --- | --- | --- | --- | --- |\n")


@contextlib.contextmanager
def exceptions(rows):
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp, f"{SEM}.md").write_text(EXC_HEAD + rows, encoding="utf-8")
        with mock.patch.object(L, "EXCEPTIONS", Path(tmp)), mock.patch.object(O, "online_link", lambda: LINK):
            yield


def lesson(online=False, single=None, general=False, edit=True, **kw):
    return dict(kw, id=1, online=online, single=single, general=general, offline=False, edit=edit)


class Actions(unittest.TestCase):
    def test_online_wanted(self):
        self.assertEqual(O.action_for(True, LINK, lesson()), "add_link")
        self.assertEqual(O.action_for(True, LINK, lesson(online=True, single=LINK + "/")), "ok")
        self.assertEqual(O.action_for(True, LINK, lesson(online=True, single="https://meet.google.com/x")), "replace_link")

    def test_class_wanted(self):
        self.assertEqual(O.action_for(False, LINK, lesson()), "ok")
        self.assertEqual(O.action_for(False, LINK, lesson(online=True, single=LINK)), "remove_link")

    def test_general_link_blocks(self):
        for want in (True, False):
            self.assertEqual(O.action_for(want, LINK, lesson(online=True, general=True)), "general")

    def test_not_editable_only_when_something_to_do(self):
        self.assertEqual(O.action_for(True, LINK, lesson(edit=False)), "not_editable")
        self.assertEqual(O.action_for(False, LINK, lesson(edit=False)), "ok")

    def test_lesson_at_another_time_waits_for_the_teacher(self):
        self.assertEqual(O.action_for(True, LINK, lesson(other_time=True)), "other_time")
        self.assertEqual(O.action_for(True, LINK, lesson(online=True, single=LINK, other_time=True)), "ok")  # nothing to change

    def test_missing_and_not_collected(self):
        self.assertEqual(O.action_for(True, LINK, {"missing": True}), "missing")
        self.assertEqual(O.action_for(True, LINK, None), "not_collected")


class Expect(unittest.TestCase):
    def test_all_classes_online_on_a_day(self):
        with exceptions("| 2026-12-03 |  | x-all | x-online |  |  | alert |\n"):
            exp = O.expect(L.date("2026-12-03"), L.date("2026-12-07"))
        by_day = {}
        for r in exp["lessons"]:
            by_day.setdefault(r["date"], set()).add(r["online"])
        self.assertEqual(by_day, {"2026-12-03": {True}, "2026-12-07": {False}})
        self.assertEqual(exp["link"], LINK)
        r = exp["lessons"][0]
        self.assertEqual((r["date"], r["slot"], r["start"]), ("2026-12-03", 1, "08:15"))
        self.assertIsInstance(r["epy"], int)
        self.assertEqual(len(exp["journals"]), 14)

    def test_one_class_and_cancelled_skipped(self):
        rows = (f"| 2026-12-03 |  | 5-{V} | x-online |  |  |  |\n"
                f"| 2026-12-03 |  | 6-{G} | x-cancel |  |  |  |\n")
        with exceptions(rows):
            exp = O.expect(L.date("2026-12-03"))
            only = O.expect(L.date("2026-12-03"), only=[f"5-{V}"])
        online = [r["class"] for r in exp["lessons"] if r["online"]]
        self.assertEqual(online, [f"5-{V}"])
        self.assertEqual(exp["skipped"], [{"date": "2026-12-03", "slot": 4, "class": f"6-{G}", "reason": "cancelled"}])
        self.assertEqual([r["class"] for r in only["lessons"]], [f"5-{V}"])


class Plan(unittest.TestCase):
    def test_plan_and_exit_code(self):
        with exceptions(f"| 2026-12-03 |  | 5-{V} | x-online |  |  |  |\n"):
            exp = O.expect(L.date("2026-12-03"), only=[f"5-{V}", f"6-{G}"])
        cls = {r["class"]: r for r in exp["lessons"]}
        state = {"lessons": [dict(lesson(), **{"class": f"5-{V}", "date": "2026-12-03", "slot": cls[f"5-{V}"]["slot"]}),
                             dict(lesson(online=True, single=LINK), **{"class": f"6-{G}", "date": "2026-12-03", "slot": 4})],
                 "others": [{"class": f"9-{B}", "date": "2026-12-03", "start": "09:30", "id": 7}],
                 "journals": [{"class": f"6-{G}", "epy": 1, "id": 2, "general": LINK}, {"class": f"6-{A}", "epy": 3, "id": 4, "general": None}],
                 "errors": []}
        p = O.plan(exp, state)
        self.assertEqual({r["class"]: r["action"] for r in p["lessons"]}, {f"5-{V}": "add_link", f"6-{G}": "remove_link"})
        self.assertEqual([j["class"] for j in p["journals_general"]], [f"6-{G}"])
        self.assertEqual(p["extra"][0]["id"], 7)
        state["lessons"][0].update(other_time=True, start="10:00")
        row = O.plan(exp, state)["lessons"][0]
        self.assertEqual((row["action"], row["then"]), ("other_time", "add_link"))
        self.assertIn("then add_link", O.text_plan(O.plan(exp, state)))
        state["lessons"][0].update(other_time=False)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "state.json")
            path.write_text(json.dumps(state), encoding="utf-8")
            with exceptions(f"| 2026-12-03 |  | 5-{V} | x-online |  |  |  |\n"), contextlib.redirect_stdout(io.StringIO()):
                code = O.main(["plan", "2026-12-03", "--class", f"5-{V}", "--class", f"6-{G}", "--mriia", str(path)])
            self.assertEqual(code, 1)
            done = {"lessons": [dict(lesson(online=True, single=LINK), **{"class": f"5-{V}", "date": "2026-12-03", "slot": cls[f"5-{V}"]["slot"]}),
                                dict(lesson(), **{"class": f"6-{G}", "date": "2026-12-03", "slot": 4})], "journals": [], "errors": []}
            path.write_text(json.dumps(done), encoding="utf-8")
            with exceptions(f"| 2026-12-03 |  | 5-{V} | x-online |  |  |  |\n"), contextlib.redirect_stdout(io.StringIO()):
                code = O.main(["plan", "2026-12-03", "--class", f"5-{V}", "--class", f"6-{G}", "--mriia", str(path)])
            self.assertEqual(code, 0)

    def test_example_link_is_set(self):
        self.assertRegex(O.online_link() or "", r"^https://\S+$")


if __name__ == "__main__":
    unittest.main()
