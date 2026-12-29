"""Behaviour of the page scripts of the Mriia skills on a made-up page (tests/js/run_page_script.js):
batch.js (a column of grades in one go), column.js (the new-column dialog), lesson_page.js (study notes, homework, files)
and fields.js (the lesson format window). locate.js has a module of its own: test_locate_js.py.

A wrong "ok" of these scripts puts a grade, a text or a file into the wrong place, so every reason to stop has a case.
"""
import calendar
import json
import subprocess
import unittest

import _page as P
from _page import G1, G2, GT, L1, L2, NODE, S1, S2, grades_page, score_window

BATCH = "skills/mriia-semester-grades/scripts/batch.js"
COLUMN = "skills/mriia-thematic-fill/scripts/column.js"
LESSON = "skills/mriia-lesson-publish/scripts/lesson_page.js"
FIELDS = "skills/mriia-online-lessons/scripts/fields.js"
ADD = "\u0414\u043e\u0434\u0430\u0442\u0438"   # the button "Add" of the homework window


class Case(unittest.TestCase):
    def assertProblems(self, problems, *texts):
        """Exactly these problems, in this order."""
        self.assertEqual(len(problems), len(texts), problems)
        for problem, text in zip(problems, texts):
            self.assertIn(text, problem)


class Files(unittest.TestCase):
    def test_settings_and_result(self):
        for script in (BATCH, COLUMN, LESSON, FIELDS):
            lines = P.source(script).splitlines()
            with self.subTest(script):
                self.assertEqual(sum(line.startswith("const T = {") for line in lines), 1)
                self.assertEqual(sum(line.startswith("JSON.stringify(") for line in lines), 1)

    def test_no_requests_and_clicks(self):
        for script in (BATCH, COLUMN, LESSON, FIELDS):
            for word in ("fetch(", "XMLHttpRequest", ".click(", "POST"):
                self.assertNotIn(word, P.source(script), script)
        for script in (BATCH, COLUMN, FIELDS):   # these only look at the page
            for word in ("dispatchEvent", ".focus()", "appendChild", ".value = "):
                self.assertNotIn(word, P.source(script), script)

    @unittest.skipUnless(NODE, "node is not installed")
    def test_syntax(self):
        for script in (BATCH, COLUMN, LESSON, FIELDS):
            code = "(async () => {\n" + P.source(script) + "\n})"
            r = subprocess.run([NODE, "--check", "-"], input=code, text=True, capture_output=True)
            self.assertEqual(r.returncode, 0, r.stderr)


# ---------- batch.js ----------

@unittest.skipUnless(NODE, "node is not installed")
class Batch(Case):
    T = {"group": GT, "lesson": L2, "window": ["ScoreCalculated12"], "w": 0}

    def page(self, *elements, shown=("", ""), **kw):
        page = {**grades_page(), **kw}
        for e in page["elements"]:
            if e["attrs"]["data-classlessonscoregroupid"] == GT:
                e["text"] = shown[(S1, S2).index(e["attrs"]["data-pupilid"])]
        page["model"]["Header"][2]["Name"] = "column"
        page["elements"] += elements
        return page

    def call(self, page, *call, **t):
        """The answer of __sg.<name>(...) and its problems when it stopped."""
        first, out = P.steps(BATCH, page, {"run": {**self.T, **t}}, {"call": list(call)})["results"]
        self.assertNotIn("error", first)
        return (out, []) if "error" not in out else (None, json.loads(out["error"])["problems"])

    def window(self, **kw):
        return score_window(**{"student": S1, "lesson": L2, "group": GT, "kind": "ScoreCalculated12", **kw})

    def test_rows(self):
        out = P.run(BATCH, self.page(shown=("9", "")), self.T)
        self.assertEqual(out, {"column": "column", "rows": [[1, S1, "Student", 200, 110, "9", ""], [2, S2, "Student", 200, 130, "", ""]]})

    def test_spaces_in_a_cell(self):
        self.assertEqual(P.run(BATCH, self.page(shown=("\n 9 ", "\n")), self.T)["rows"][0][5:], ["9", ""])

    def test_rows_with_problems(self):
        page = self.page({"attrs": {}, "rect": [180, 120, 40, 20]})   # something lies over the second cell
        page["model"]["Rows"][0]["Cells"][2]["IsAvailable"] = False
        rows = P.run(BATCH, page, self.T)["rows"]
        self.assertIn("not listed", rows[0][6])
        self.assertEqual(rows[1][6], "covered")

    def test_no_page_data(self):
        page = self.page()
        page["model"] = None
        self.assertIn("no page data", P.steps(BATCH, page, {"run": self.T})["results"][0]["error"])

    def test_cell(self):
        self.assertEqual(self.call(self.page(), "cell", S2), ({"x": 200, "y": 130}, []))
        self.assertEqual(self.call(self.page(shown=("", "7")), "cell", S2, "7"), ({"x": 200, "y": 130}, []))
        self.assertEqual(self.call(self.page(shown=("", "\n 7 ")), "cell", S2, "7")[1], [])
        self.assertEqual(self.call(self.page(), "cell", S2, w=500), ({"x": 100, "y": 65}, []))   # for the screenshot

    def test_cell_stops(self):
        self.assertProblems(self.call(self.page(shown=("", "7")), "cell", S2)[1], "the cell shows '7', expected ''")
        self.assertProblems(self.call(self.page(), "cell", S2, "7")[1], "the cell shows '', expected '7'")
        self.assertProblems(self.call(self.page(), "cell", 999)[1], "no such student")
        self.assertProblems(self.call(self.page(self.window()), "cell", S1)[1], "already open")
        self.assertProblems(self.call(self.page({"attrs": {}, "rect": [180, 120, 40, 20]}), "cell", S2)[1], "covered")
        self.assertProblems(self.call(self.page(), "cell", S1, group=GT, lesson=L1)[1], "another lesson")
        for change, problem in (({"IsAvailable": False}, "not listed"), ({"IsMarkEditable": False}, "not editable")):
            page = self.page()
            page["model"]["Rows"][1]["Cells"][2].update(change)
            self.assertProblems(self.call(page, "cell", S2)[1], problem)

    def test_wait_for_the_window(self):
        found = {"field": {"x": 320, "y": 320}, "close": {"x": 490, "y": 210}}
        self.assertEqual(self.call(self.page(self.window()), "wait", S1), (found, []))
        late = self.page(later={"after": 5, "elements": [self.window()]})
        self.assertEqual(self.call(late, "wait", S1), (found, []))
        self.assertProblems(self.call(self.page(), "wait", S1)[1], "no open score window")

    def test_wait_for_another_window(self):
        for change, problem in (({"student": S2}, f"not of {S1}"), ({"lesson": L1}, f"not of {L2}"), ({"group": G2}, f"not of {GT}"),
                                ({"kind": "ScoreRegular12"}, "window type"), ({"value": "7"}, "shows '7', expected ''"),
                                ({"field": False}, "no score field"), ({"close": False}, "no close button")):
            with self.subTest(change):
                self.assertProblems(self.call(self.page(self.window(**change)), "wait", S1)[1], problem)

    def test_wait_where_the_field_is_expected(self):
        page = self.page(self.window())
        self.assertEqual(self.call(page, "wait", S1, "", 330, 310)[1], [])
        self.assertProblems(self.call(page, "wait", S1, "", 340, 320)[1], "not where it was expected")
        self.assertProblems(self.call(page, "wait", S1, "", 320, 340)[1], "not where it was expected")

    def test_offer_of_recommended_grades(self):
        self.assertProblems(self.call(self.page(self.window(kind="ScoreAutoConfirmation")), "wait", S1)[1], "never apply")

    def test_focus(self):
        self.assertEqual(self.call(self.page(self.window(focused=True)), "focus", S1)[1], [])
        self.assertProblems(self.call(self.page(self.window()), "focus", S1)[1], "do not type")
        self.assertProblems(self.call(self.page(self.window(student=S2, focused=True)), "focus", S1)[1], f"not of {S1}")

    def test_typed(self):
        self.assertEqual(self.call(self.page(self.window(value="10")), "typed", S1, 10)[1], [])
        self.assertProblems(self.call(self.page(self.window(value="1")), "typed", S1, 10)[1], "shows '1', expected '10'")

    def test_clear(self):
        self.assertEqual(self.call(self.page(self.window(value="7")), "clear", S1, "7"), ({"x": 350, "y": 300}, []))
        page = self.page(self.window(value="7", field=True))
        page["elements"][-1]["children"][0]["children"][4]["children"][1]["rect"] = [0, 0, 0, 0]   # not clicked yet: no size
        self.assertProblems(self.call(page, "clear", S1, "7")[1], "no clear icon")

    def test_current_grades(self):
        window = score_window(student=S1, lesson=L1, group=G1)
        t = {"group": G1, "lesson": L1, "window": ["ScoreRegular12"]}
        self.assertEqual(self.call(self.page(window), "wait", S1, **t)[1], [])


# ---------- column.js ----------

def ms(day):
    return calendar.timegm((2026, 12, day, 0, 0, 0))


@unittest.skipUnless(NODE, "node is not installed")
class Column(Case):
    T = {"option": ["Thematic main", "Thematic"], "date": "2026-12-08", "lesson": L2, "include": ["I semester main", "I semester"], "w": 0}

    @staticmethod
    def radio(name, number, text, y, checked=False):
        return [{"tag": "input", "attrs": {"type": "radio", "name": name, "id": f"{name}{number}"}, "rect": [10, y, 20, 20], "checked": checked},
                {"tag": "label", "attrs": {"for": f"{name}{number}"}, "rect": [40, y, 100, 20], "text": text}]

    @staticmethod
    def dialog(*children, forward=True):
        buttons = [{"tag": "button", "attrs": {"class": "btn-close"}, "rect": [380, 0, 20, 20]},
                   {"tag": "button", "attrs": {"id": "btnForward"}, "rect": [300, 380, 80, 20] if forward else [0, 0, 0, 0], "text": "forward"}]
        return {"elements": [{"attrs": {"class": "modal-dialog"}, "rect": [0, 0, 400, 400],
                              "children": [{"attrs": {"class": "modal-body"}, "rect": [0, 0, 400, 400], "children": list(children)}] + buttons}]}

    def step1(self, *labels):
        return self.dialog(*[e for i, text in enumerate(labels) for e in self.radio("scoreType", i, text, 100 + 30 * i)])

    def step2(self, kind="Thematic", date="08.12.2026", lesson=L2, includes=(("I semester", True), ("II semester", False)), days=None, **kw):
        page = self.dialog({"tag": "span", "rect": [0, 0, 50, 10], "text": kind},
                           {"tag": "input", "attrs": {"id": "Date"}, "rect": [100, 50, 100, 20], "value": date},
                           {"tag": "input", "attrs": {"id": "ClassLessonID", "type": "hidden"}, "value": str(lesson)},
                           *[e for i, (text, on) in enumerate(includes) for e in self.radio("recommendation", i, text, 200 + 30 * i, on)], **kw)
        if days:
            cells = [{"tag": "td", "attrs": {"class": "day" + extra, "data-date": ms(day) * 1000}, "rect": [500 + 10 * day, 100, 10, 10]} for day, extra in days]
            page["elements"].append({"attrs": {"class": "datepicker-days"}, "rect": [500, 0, 300, 300], "children": [
                {"tag": "th", "attrs": {"class": "prev"}, "rect": [500, 0, 20, 20]}, {"tag": "th", "attrs": {"class": "datepicker-switch"}, "text": "month"},
                {"tag": "th", "attrs": {"class": "next"}, "rect": [780, 0, 20, 20]}, *cells]})
        return page

    def test_no_dialog(self):
        out = P.run(COLUMN, {"elements": []}, self.T)
        self.assertEqual((out["step"], out["ready"]), (0, False))
        self.assertProblems(out["problems"], "not open")

    def test_unknown_step(self):
        self.assertProblems(P.run(COLUMN, self.dialog(), self.T)["problems"], "unknown dialog step")

    def test_type(self):
        out = P.run(COLUMN, self.step1("Current", "Thematic", "Semester"), self.T)
        self.assertEqual((out["step"], out["ready"], out["problems"]), (1, False, []))   # step 1 never saves
        self.assertEqual(out["option"], {"x": 20, "y": 140, "checked": False, "label": "Thematic"})
        self.assertEqual((out["forward"]["x"], out["close"]["x"]), (340, 390))

    def test_first_type_of_the_list_wins(self):
        out = P.run(COLUMN, self.step1("Thematic", "Thematic main"), self.T)
        self.assertEqual(out["option"]["label"], "Thematic main")

    def test_type_missing_or_twice(self):
        self.assertProblems(P.run(COLUMN, self.step1("Current"), self.T)["problems"], "0 options")
        self.assertProblems(P.run(COLUMN, self.step1("Thematic", "Thematic"), self.T)["problems"], "2 options")

    def test_ready(self):
        out = P.run(COLUMN, self.step2(), self.T)
        self.assertEqual((out["step"], out["ready"], out["problems"]), (2, True, []))
        self.assertEqual(out["include"], {"x": 20, "y": 210, "checked": True, "label": "I semester"})
        self.assertEqual(out["includes"], ["I semester *", "II semester"])

    def test_latin_letters_of_mriia(self):
        out = P.run(COLUMN, self.step2(includes=(("l semester", True), ("ll semester", False))), self.T)
        self.assertTrue(out["ready"])
        out = P.run(COLUMN, self.step2(includes=(("ll semester", True),)), self.T)
        self.assertFalse(out["ready"])   # the second semester is not the first

    def test_every_reason_not_to_save(self):
        for change, problem in (({"kind": "Current"}, "does not show the type"),
                                ({"date": "09.12.2026"}, "date field '09.12.2026', expected '08.12.2026'"),
                                ({"lesson": L1}, "another lesson"),
                                ({"includes": (("I semester", False), ("II semester", True))}, "'I semester' is not selected"),
                                ({"includes": (("II semester", True),)}, "0 semester options"),
                                ({"forward": False}, "no save button")):
            with self.subTest(change):
                out = P.run(COLUMN, self.step2(**change), self.T)
                self.assertFalse(out["ready"])
                self.assertProblems(out["problems"], problem)

    def test_column_without_the_semester_question(self):
        t = {**self.T, "include": []}
        self.assertTrue(P.run(COLUMN, self.step2(includes=()), t)["ready"])
        self.assertProblems(P.run(COLUMN, self.step2(), t)["problems"], "the plan has no answer")

    def test_calendar(self):
        out = P.run(COLUMN, self.step2(date="", days=[(7, ""), (8, ""), (9, "")]), self.T)["calendar"]
        self.assertEqual((out["go"], out["day"]), ("day", {"x": 585, "y": 105, "enabled": True}))
        out = P.run(COLUMN, self.step2(date="", days=[(7, ""), (8, " disabled")]), self.T)["calendar"]
        self.assertFalse(out["day"]["enabled"])
        self.assertEqual(P.run(COLUMN, self.step2(date="", days=[(9, ""), (10, "")]), self.T)["calendar"]["go"], "prev")
        self.assertEqual(P.run(COLUMN, self.step2(date="", days=[(6, ""), (7, "")]), self.T)["calendar"]["go"], "next")
        # the day of the next month shown in grey is not the day of this month
        self.assertEqual(P.run(COLUMN, self.step2(date="", days=[(6, ""), (7, ""), (8, " new")]), self.T)["calendar"]["go"], "next")


# ---------- lesson_page.js ----------

def lesson(*window, note="", upload=True, writable=True):
    """The lesson page: the teacher's note in a shadow root; a homework window with these elements in a shadow root of its own."""
    root = [{"tag": "textarea", "attrs": {"id": "note"}, "value": note}]
    if upload:
        root.append({"attrs": {"id": "files"}, "children": [{"tag": "input", "attrs": {"id": "upload", "type": "file"}}, {"attrs": {"id": "after"}}]})
    if window:
        root.append({"attrs": {"id": "host"}, "shadow": [{"attrs": {"id": "window", "role": "dialog"}, "children": [
            {"attrs": {"id": "inner"}, "shadow": list(window)}]}]})
    return {"writable": writable, "elements": [{"attrs": {"id": "app"}, "shadow": root}]}


def text_area(name="description", value="", **attrs):
    return {"tag": "textarea", "attrs": {"id": name, **attrs}, "value": value}


@unittest.skipUnless(NODE, "node is not installed")
class StudyNotes(Case):
    HTML = '<h3>Topic</h3><p class="a">"Text" of the notes</p>'

    def paste(self, html=HTML, **editor):
        page = {"writable": True, "elements": [{"attrs": {"class": "note-editable", "id": "editor", **editor.pop("attrs", {})}, **editor}]}
        out = P.steps(LESSON, page, {"run": {"step": "notes", "html": html}})
        return out["results"][0], out

    def test_paste(self):
        result, out = self.paste()
        self.assertEqual(result, {"ok": True, "step": "notes", "problems": [], "chars": 24})
        self.assertEqual(out["log"], [["focus", "editor"], ["paste", "editor", "document"]])
        self.assertEqual(out["state"]["editor"]["text"], 'Topic"Text" of the notes')

    def test_empty_editor_has_a_line_break(self):
        self.assertTrue(self.paste(text="\n")[0]["ok"])

    def test_editor_with_text(self):
        result, out = self.paste(text="old notes")
        self.assertProblems(result["problems"], "already has text")
        self.assertEqual(out["log"], [])

    def test_no_editor_no_text(self):
        out = P.steps(LESSON, {"writable": True, "elements": []}, {"run": {"step": "notes", "html": self.HTML}})
        self.assertProblems(out["results"][0]["problems"], "not open")
        self.assertProblems(self.paste(html="")[0]["problems"], "T.html is empty")

    def test_nothing_was_pasted(self):
        self.assertProblems(self.paste(attrs={"deaf": ""})[0]["problems"], "still empty")


@unittest.skipUnless(NODE, "node is not installed")
class Homework(Case):
    TEXT = 'Do tasks 1, 2 "at home".'

    def fill(self, page, text=TEXT):
        out = P.steps(LESSON, page, {"run": {"step": "homework", "text": text}})
        return out["results"][0], out

    def test_description_goes_into_the_window(self):
        result, out = self.fill(lesson(text_area()))
        self.assertEqual(result, {"ok": True, "step": "homework", "problems": []})
        self.assertEqual((out["state"]["description"]["value"], out["state"]["note"]["value"]), (self.TEXT, ""))
        self.assertEqual(out["log"], [["focus", "description"], ["value", "description"], ["input", "description", "shadow"]])

    def test_note_of_the_teacher_stays(self):
        result, out = self.fill(lesson(text_area(value="old description"), note="my note"))
        self.assertTrue(result["ok"])
        self.assertEqual((out["state"]["description"]["value"], out["state"]["note"]["value"]), (self.TEXT, "my note"))

    def test_window_is_not_open(self):
        # the only textarea is the private note: on 15.11.2026 the homework text got into it
        result, out = self.fill(lesson())
        self.assertProblems(result["problems"], "0 in the window, 1 outside")
        self.assertEqual((out["log"], out["state"]["note"]["value"]), ([], ""))

    def test_two_textareas_in_the_window(self):
        result, out = self.fill(lesson(text_area(), text_area("second")))
        self.assertProblems(result["problems"], "2 in the window")
        self.assertEqual(out["log"], [])

    def test_page_changes_the_fields_itself(self):
        self.assertProblems(self.fill(lesson(text_area(deaf="")))[0]["problems"], "not the text of T")
        self.assertProblems(self.fill(lesson(text_area(mirror="note")))[0]["problems"], "private note was changed")

    def test_no_text(self):
        self.assertProblems(self.fill(lesson(text_area()), text="")[0]["problems"], "T.text is empty")


@unittest.skipUnless(NODE, "node is not installed")
class FileField(Case):
    NAME = "Homework 5.docx"
    FILE = {"name": NAME, "size": 2048}
    CATCH, PRESS = {"run": {"step": "catch"}}, {"press": "upload"}

    def back(self, place, name=NAME):
        return {"run": {"step": "return", "file": name, "place": place}}

    def test_lesson_file_returns_to_its_place(self):
        out = P.steps(LESSON, lesson(), self.CATCH, self.PRESS, {"files": [self.FILE]}, self.back("page"))
        self.assertEqual(out["results"][3], {"ok": True, "step": "return", "problems": [], "file": self.FILE})
        self.assertEqual(out["log"], [["change", "upload", "shadow"]])   # once, inside the shadow root, and no system dialog
        self.assertEqual((out["state"]["upload"]["parent"], out["state"]["upload"]["next"], out["state"]["upload"]["style"]), ("files", "after", "display:none"))

    def test_field_waits_for_the_file_in_sight(self):
        state = P.steps(LESSON, lesson(), self.CATCH, self.PRESS)["state"]["upload"]
        self.assertEqual(state["parent"], "BODY")
        self.assertIn("display:block", state["style"])

    def test_homework_file(self):
        window = [text_area(), {"attrs": {"id": "box"}, "children": [{"tag": "input", "attrs": {"id": "hw", "type": "file"}}]}]
        out = P.steps(LESSON, lesson(*window), self.CATCH, {"press": "hw"}, {"files": [self.FILE]}, self.back("window"))
        self.assertTrue(out["results"][3]["ok"])
        self.assertEqual((out["log"], out["state"]["hw"]["parent"]), ([["change", "hw", "shadow"]], "box"))

    def test_field_that_was_never_in_the_page(self):
        window = [{"attrs": {"id": "outer"}, "children": [{"attrs": {"id": "row"}, "children": [{"tag": "span", "text": f" {ADD} "}]}]}]
        page = lesson(*window)
        lost = P.source(LESSON).replace("window.__fiParent = this.parentNode;", "window.__fiParent = null;")
        out = P._node({"code": lost, "page": page, "actions": [self.CATCH, self.PRESS, {"files": [self.FILE]}, self.back("window")]})
        self.assertTrue(out["results"][3]["ok"])
        self.assertEqual(out["state"]["upload"]["parent"], "outer")
        out = P._node({"code": lost, "page": page, "actions": [self.CATCH, self.PRESS, {"files": [self.FILE]}, self.back("page")]})
        self.assertProblems(out["results"][3]["problems"], "place of the file field is not known")

    def test_wrong_file_is_not_reported(self):
        for files, problem in (([], "0 files"), ([self.FILE, self.FILE], "2 files"), ([{"name": "Other.docx", "size": 1}], "has the file 'Other.docx'")):
            with self.subTest(files):
                out = P.steps(LESSON, lesson(), self.CATCH, self.PRESS, {"files": files}, self.back("page"))
                self.assertProblems(out["results"][3]["problems"], problem)
                self.assertEqual(out["log"], [])
                self.assertEqual(out["state"]["upload"]["parent"], "BODY")   # still outside: Mriia knows nothing

    def test_name_in_another_unicode_form(self):
        name = "\u0456\u0457 \u0439.pdf"   # iCloud may give the letters taken apart
        decomposed = "\u0456\u0456\u0308 \u0438\u0306.pdf"
        out = P.steps(LESSON, lesson(), self.CATCH, self.PRESS, {"files": [{"name": decomposed, "size": 1}]}, self.back("page", name))
        self.assertTrue(out["results"][3]["ok"])

    def test_nothing_was_caught(self):
        out = P.steps(LESSON, lesson(), self.CATCH, self.back("page"))
        self.assertProblems(out["results"][1]["problems"], "no file field was caught")

    def test_change_is_reported_once(self):
        out = P.steps(LESSON, lesson(), self.CATCH, self.PRESS, {"files": [self.FILE]}, self.back("page"), self.back("page"))
        self.assertProblems(out["results"][4]["problems"], "no file field was caught")
        self.assertEqual(len(out["log"]), 1)

    def test_system_dialog_is_back_after_the_file(self):
        out = P.steps(LESSON, lesson(), self.CATCH, self.PRESS, {"files": [self.FILE]}, self.back("page"), self.PRESS)
        self.assertEqual(out["log"][-1], ["system dialog", "upload"])

    def test_caught_twice(self):
        out = P.steps(LESSON, lesson(), self.CATCH, self.CATCH, self.PRESS, {"files": [self.FILE]}, self.back("page"), self.PRESS)
        self.assertEqual(out["log"][-1], ["system dialog", "upload"])   # not the catcher itself

    def test_unknown_step(self):
        self.assertProblems(P.steps(LESSON, lesson(), {"run": {"step": "publish"}})["results"][0]["problems"], "unknown step")


# ---------- fields.js ----------

@unittest.skipUnless(NODE, "node is not installed")
class LessonFormat(Case):
    LINK = "https://example.com/meet"

    def check(self, expect, *values, window=True):
        fields = [{"tag": "input", "attrs": {"type": "text"}, "value": v} for v in values] + [{"tag": "input", "attrs": {"type": "checkbox"}, "value": "on"}]
        page = lesson(*fields, writable=False) if window else {"elements": fields}
        return P.run(FIELDS, page, {"expect": expect})

    def test_as_expected(self):
        for values in (["", self.LINK], [""], [self.LINK]):
            self.assertEqual(self.check(values, *values), {"ok": True, "problems": [], "fields": values})

    def test_not_as_expected(self):
        for values in (["", self.LINK + "x"], [self.LINK, ""], [self.LINK, self.LINK], [""]):
            out = self.check(["", self.LINK], *values)
            self.assertFalse(out["ok"])
            self.assertEqual(out["fields"], values)

    def test_fields_outside_the_window(self):
        out = self.check([""], "", window=False)
        self.assertEqual((out["ok"], out["fields"]), (False, []))
        self.assertProblems(out["problems"], "not open")


if __name__ == "__main__":
    unittest.main()
