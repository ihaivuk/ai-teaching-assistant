"""Tests for scripts/prepare_day.py: states of a day folder, hashes in pack.md, copies."""
import html
import json
import os
import sys
import zipfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _data  # noqa: E402,F401  (examples/data before the scripts are imported)
import lessons as L  # noqa: E402
import prepare_day as PD  # noqa: E402
import profiles as P  # noqa: E402
import test_links as TL  # noqa: E402

A, B, V, G = "\u0410", "\u0411", "\u0412", "\u0413"  # class letters
SEM = "2026-27-s1"
LESSON = """---
grade: 5
lesson: 9
topic: "Topic"
status: draft
revision: 1
data_commit: abc1234
updated: 2026-11-01
---

# Lesson 9

## Content
Text of the lesson.
"""


class Pack(unittest.TestCase):
    """Lesson 9 of grade 5 (04.11 5-G, 05.11 5-V, 06.11 5-A) in a temporary root folder."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        Path(self.tmp.name, "exceptions").mkdir()
        self.patches = [mock.patch.dict(os.environ, {"ATA_LIB": self.tmp.name}),
                        mock.patch.object(L, "EXCEPTIONS", Path(self.tmp.name, "exceptions")),
                        mock.patch.object(PD.PC, "render_problems", return_value=[]),  # no LibreOffice in tests
                        mock.patch.object(PD.backup_lessons, "backup", return_value=None)]  # never write real backups
        for p in self.patches:
            p.start()
        self.lesson = Path(self.entry("2026-11-05")["base_files"]["lesson"])
        self.lesson.parent.mkdir(parents=True)
        self.lesson.write_text(LESSON, encoding="utf-8")

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def entry(self, day):
        return next(e for e in P.paths("5-" + V, 9, SEM)["days"] if e["date"] == day)

    def build(self, day):
        """Create the day folder with every expected artifact."""
        e = self.entry(day)
        Path(e["dir"]).mkdir(parents=True)
        for a in PD.expected_artifacts(e, PD.lesson_meta(e)):
            Path(e["files"][a]).parent.mkdir(parents=True, exist_ok=True)
            Path(e["files"][a]).write_text("x", encoding="utf-8")
        return self.entry(day)

    def state(self, day):
        state, _, missing, why = PD.state_of(self.entry(day))
        return state, why

    def edit_lesson(self, old, new):
        self.lesson.write_text(self.lesson.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")


class States(Pack):
    def test_build_then_record(self):
        self.assertEqual(self.state("2026-11-05"), ("build", []))
        e = self.build("2026-11-05")
        self.assertEqual(self.state("2026-11-05"), ("unrecorded", []))
        PD.record(e)
        self.assertEqual(self.state("2026-11-05"), ("ready", []))
        row = PD.read_rows(e["base_files"]["pack"])[0]
        self.assertRegex(row["lesson_hash"], r"^[0-9a-f]{12}$")
        self.assertRegex(row["settings_hash"], r"^[0-9a-f]{12}$")
        self.assertEqual((row["lesson_revision"], row["rendered"]), ("1", "yes"))

    def test_no_material(self):
        self.lesson.unlink()
        self.assertEqual(self.state("2026-11-05"), ("no_material", []))

    def test_incomplete(self):
        e = self.build("2026-11-05")
        Path(e["files"]["presentation"]).unlink()
        state, _, missing, _ = PD.state_of(self.entry("2026-11-05"))
        self.assertEqual((state, missing), ("incomplete", ["presentation"]))


class TrackReminder(unittest.TestCase):
    """The main day status names the tracks with lessons that day, without their packs."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()   # a root folder: none on a CI runner
        self.env = mock.patch.dict(os.environ, {"ATA_LIB": self.tmp.name})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_track_lessons_of_a_day(self):
        self.assertEqual(PD.track_lessons("2026-09-08"), {"patronage": [(["7-\u0411"], 1)]})
        self.assertEqual(PD.track_lessons("2026-09-01"), {})  # cancelled in the track
        self.assertIsNone(L.TRACK)
        self.assertNotIn("grade-07", " ".join(i["dir"] for i in PD.status("2026-09-08")))

    def test_nothing_inside_a_track(self):
        L.use_track("patronage")
        try:
            self.assertEqual(PD.track_lessons("2026-09-08"), {})
        finally:
            L.use_track(None)


class Tests(Pack):
    def grade5(self):
        return next(e for e in PD.status("2026-11-05") if e["grade"] == 5)

    def test_forms_of_the_lesson_listed(self):
        self.assertEqual(self.grade5()["tests"], [])
        folder = self.lesson.parent / "test-unit-2"
        folder.mkdir()
        (folder / "form.json").write_text('{"title": "T", "responderUri": "https://r", "editUri": "https://e"}', encoding="utf-8")
        (self.lesson.parent / "test").mkdir()  # a test without a form yet
        self.assertEqual(self.grade5()["tests"],
                         [{"folder": "test-unit-2", "kind": "", "title": "T", "responderUri": "https://r", "editUri": "https://e"}])


def fake_docx(doc, out):
    """build_task_doc.js stand-in: a .docx with the text of the document, enough for pack_check.text_of."""
    def block(b):
        memo = b.get("memo") or {}
        return ([b.get("heading", ""), b.get("text", "")] + b.get("notes", []) + b.get("steps", []) + [memo.get("title", "")]
                + memo.get("lines", []) + b.get("code", []) + [c for row in b.get("table", []) for c in row])
    texts = doc["header_lines"] + [doc["title"], doc["intro"]] + [x for b in doc["blocks"] for x in block(b)]
    body = "".join(f"<w:p><w:r><w:t>{html.escape(x)}</w:t></w:r></w:p>" for x in texts if x)
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("word/document.xml", f"<w:document><w:body>{body}</w:body></w:document>")
    return out


def fake_board(pages, cfg, out):
    """LibreOffice stand-in: the board file holds its fingerprint (read back by fake_made_from) and the links."""
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(TL.board_fingerprint(pages, cfg) + "\n" + "\n".join(p["link"] for p in pages), encoding="utf-8")


def fake_made_from(path):
    return Path(path).read_text(encoding="utf-8").splitlines()[0]


class TestLinks(Pack):
    """The document with the links of the lesson tests in test/ of the day folder; short links and the board file."""

    def setUp(self):
        super().setUp()
        self.shorts = {}   # TinyURL stand-in: short link -> form link
        registry = Path(self.tmp.name, "short-links.md")
        registry.write_text(TL.SL.REGISTRY.read_text(encoding="utf-8"), encoding="utf-8")   # the empty one of examples/data
        self.mocks = [mock.patch.object(TL.Q, "build_doc", side_effect=fake_docx),
                      mock.patch.object(TL.SL, "request", side_effect=self.fake_request),
                      mock.patch.object(TL.SL, "target", side_effect=lambda short: self.shorts.get(short, "")),
                      mock.patch.object(TL.SL, "REGISTRY", registry),
                      mock.patch.object(TL, "build_board", side_effect=fake_board),
                      mock.patch.object(TL, "board_made_from", side_effect=fake_made_from)]
        self.built = self.mocks[0].start()
        for m in self.mocks[1:]:
            m.start()

    def tearDown(self):
        for m in reversed(self.mocks):
            m.stop()
        super().tearDown()

    def fake_request(self, url, alias):
        short = f"https://tinyurl.com/{alias}"
        if short in self.shorts:
            return None   # taken
        self.shorts[short] = url
        return short

    def add_test(self, folder="test", kind="lesson", uri="https://docs.google.com/forms/d/e/P1/viewform"):
        d = self.lesson.parent / folder
        d.mkdir(exist_ok=True)
        qs = [{"n": 1, "lesson": 9, "type": "choice", "level": "easy", "text": "Q1", "options": ["a", "b"], "answer": 0, "points": 1, "salt": None},
              {"n": 2, "lesson": 9, "type": "open", "level": "hard", "text": "Q2", "answer": "a", "criteria": "c", "points": 2, "salt": None}]
        number = TL.Q.brief("5", "lesson", 9, SEM)["unit"][0] if kind == "unit" else 9   # a unit test: the unit of lesson 9
        test = {"grade": 5, "kind": kind, "number": number, "title": "T", "sections": [{"title": "", "questions": qs}]}
        if kind == "individual":
            test.update(base="lesson", date="2026-11-04", semester=SEM)
        (d / "test.json").write_text(json.dumps(test), encoding="utf-8")
        (d / "form.json").write_text(json.dumps({"formId": "F", "title": f"Form {folder}", "responderUri": uri,
                                                 "editUri": "https://docs.google.com/forms/d/F/edit"}), encoding="utf-8")
        return d

    def test_states_and_write(self):
        e = self.entry("2026-11-05")
        self.assertEqual(TL.state(e), "none")
        self.add_test("test-individual-2026-11-04", kind="individual")   # one student's test: not listed
        self.assertEqual(TL.state(e), "none")
        self.add_test()
        self.assertEqual(TL.state(e), "no_folder")   # the pack comes first
        self.assertEqual(TL.write(e), ("no_folder", "-"))
        e = self.build("2026-11-05")
        self.assertEqual(TL.write(e, dry=True), ("missing", "would write"))
        self.assertEqual(TL.write(e), ("missing", "written"))
        path = Path(e["files"]["test_links"])
        self.assertEqual((path.parent.name, path.parent.parent), ("test", Path(e["dir"])))
        self.assertEqual(TL.state(e), "current")
        self.assertEqual(TL.write(e), ("current", "-"))
        self.assertEqual(TL.write(e, replace=True), ("current", "written"))   # e.g. after a change of test-links.md
        self.add_test(uri="https://docs.google.com/forms/d/e/P2/viewform")   # the form was replaced
        self.assertEqual(TL.write(e), ("outdated", "kept"))   # never overwritten without --replace
        self.assertEqual(TL.write(e, replace=True), ("outdated", "written"))
        self.assertEqual(TL.state(e), "current")
        self.assertEqual(next(i for i in PD.status("2026-11-05") if i["grade"] == 5)["test_links"], "current")

    def test_document(self):
        self.add_test()
        self.add_test("test-unit-2", kind="unit", uri="https://docs.google.com/forms/d/e/U/viewform")
        e = self.build("2026-11-05")
        doc = TL.day_document(e, TL.lesson_tests(e))
        self.assertIn("05.11.2026", doc["header_lines"][1])
        headings = [b["heading"] for b in doc["blocks"] if b.get("heading")]
        self.assertEqual(headings[:2], ["Form test", "Form test-unit-2"])
        links = [n for b in doc["blocks"] for n in (b.get("memo") or {}).get("lines", [])]   # the frame with links and files
        self.assertTrue(any("https://docs.google.com/forms/d/e/P1/viewform" in n for n in links))
        self.assertTrue(any("https://docs.google.com/forms/d/F/edit" in n for n in links))
        text = " ".join(b.get("text", "") for b in doc["blocks"])
        self.assertIn("2", text)   # counts of questions filled in
        strings = doc["header_lines"] + [doc["intro"]] + [x for b in doc["blocks"] for x in [b.get("text", "")] + b.get("notes", [])
                                                          + b.get("steps", []) + (b.get("memo") or {}).get("lines", [])
                                                          + [c for row in b.get("table", []) for c in row]]
        self.assertFalse([s for s in strings if "{" in s])   # every placeholder filled
        steps = next(b["steps"] for b in doc["blocks"] if b.get("steps"))
        self.assertTrue(steps and any("Form test / Form test-unit-2" in s for s in steps))
        # the answers of each test at the end, on a new page: the blocks of its answer key
        breaks = [b["heading"] for b in doc["blocks"] if b.get("page_break")]
        self.assertEqual(len(breaks), 2)
        self.assertTrue(all("Form test" in h for h in breaks))
        frames = [b["memo"]["title"] for b in doc["blocks"] if b.get("memo")]
        self.assertIn("1. Q1", frames)   # every question in a frame
        self.assertIn("2. Q2", frames)
        options = [n for b in doc["blocks"] for n in b.get("notes", [])]
        self.assertIn("\u27e6\u2714 a\u27e7", options)   # the right option highlighted
        self.assertIn("b", options)
        self.assertTrue(any(b.get("table") and b["table"][0][0] == "N" for b in doc["blocks"]))   # the summary of the key
        self.assertEqual(doc["blocks"][0].get("color"), "blue")   # the band in the colour of the kind
        self.assertTrue(doc["blocks"][1].get("table"))   # the facts table under it

    def test_note_of_family_and_individual_tests(self):
        lesson = self.add_test()
        self.assertEqual(TL.note_state(lesson / "test.json"), "none")   # a lesson test: the day folders instead
        d = self.add_test("test-individual-2026-11-04", kind="individual")
        info = json.loads((d / "form.json").read_text(encoding="utf-8"))
        (d / "form.json").write_text(json.dumps(dict(info, created="2026-11-04")), encoding="utf-8")
        self.assertEqual(TL.note_state(d / "test.json"), "missing")
        self.assertEqual(TL.write_note(d / "test.json", dry=True), ("missing", "would write"))
        self.assertEqual(TL.write_note(d / "test.json"), ("missing", "written"))
        self.assertEqual(TL.note_path(d / "test.json").parent, d)   # in the test folder, not in a day folder
        self.assertEqual(TL.note_state(d / "test.json"), "current")
        self.assertEqual(TL.write_note(d / "test.json"), ("current", "-"))
        doc = TL.note_document(TL.test_item(d / "test.json"))
        self.assertIn("04.11.2026", doc["intro"])   # the day the form was made
        self.assertEqual(doc["blocks"][0].get("color"), "grey")
        self.assertFalse([x for x in doc["header_lines"] + [doc["intro"]] if "{" in x])
        self.assertEqual(TL.after_create(d / "test.json"), [f"{TL.note_path(d / 'test.json')}: written"])

    def test_note_names_the_one_student(self):
        d = self.add_test("test-individual-2026-11-04", kind="individual")
        cls = TL.Q.brief("5", "lesson", 9, SEM)["classes"][0]
        test = json.loads((d / "test.json").read_text(encoding="utf-8"))
        (d / "test.json").write_text(json.dumps(dict(test, student={"name": "Ann Lee", "class": cls})), encoding="utf-8")
        doc = TL.note_document(TL.test_item(d / "test.json"))
        self.assertIn("Ann Lee", doc["header_lines"][0])   # who it is for: the first line
        self.assertIn(cls, doc["header_lines"][0])
        facts = next(b["table"] for b in doc["blocks"] if b.get("table"))
        self.assertEqual(facts[1][0], cls)   # the class of the student, not every class of the grade
        self.assertTrue(any("Ann Lee" in b.get("text", "") for b in doc["blocks"]))

    def test_note_of_a_family_test_of_a_grade_without_a_plan(self):
        d = Path(self.tmp.name) / "family-tests" / SEM / "grade-08"
        d.mkdir(parents=True)
        qs = [{"n": 1, "lesson": 1, "type": "choice", "level": "easy", "text": "Q1", "options": ["a", "b", "c"], "answer": 2,
               "points": 1, "salt": None}]
        (d / "test.json").write_text(json.dumps({"grade": 8, "kind": "family", "number": None, "semester": SEM, "title": "F",
                                                 "sections": [{"title": "U1", "topics": ["t"], "questions": qs}]}), encoding="utf-8")
        (d / "form.json").write_text(json.dumps({"formId": "F8", "title": "F", "responderUri": "https://docs.google.com/forms/d/e/X8/viewform",
                                                 "editUri": "https://docs.google.com/forms/d/F8/edit"}), encoding="utf-8")
        test, b = TL.Q.load_loose(d / "test.json")   # no plan of grade 8: a brief from test.json alone
        self.assertEqual((b["grade"], b["classes"], b["params"]["choice_options"]), (8, [], 3))
        self.assertEqual(TL.write_note(d / "test.json"), ("missing", "written"))
        self.assertEqual(TL.note_state(d / "test.json"), "current")

    def test_after_create_writes_the_day_documents(self):
        d = self.add_test()
        self.build("2026-11-05")
        lines = TL.after_create(d / "test.json")
        self.assertTrue(any(x.startswith("2026-11-05") and "written" in x for x in lines))

    def test_short_links_and_board_file(self):
        d = self.add_test()
        self.add_test("test-individual-2026-11-04", kind="individual")   # one student's test: no short link, not on the board
        e = self.entry("2026-11-05")
        self.assertEqual(TL.board_state(e), "no_folder")
        e = self.build("2026-11-05")
        self.assertEqual(TL.board_state(e), "no_short")
        rows = TL.run([e], dry=True)
        self.assertEqual((rows[0]["board_state"], rows[0]["board_action"]), ("no_short", "-"))
        self.assertEqual(rows[0]["problems"], ["test: would make a short link"])
        self.assertEqual(self.shorts, {})   # nothing made on a dry run
        rows = TL.run([e])
        self.assertEqual(rows[0]["problems"], [])
        short = TL.SL.find("https://docs.google.com/forms/d/e/P1/viewform")   # in the registry of short_links.py
        self.assertNotIn("shortUri", json.loads((d / "form.json").read_text(encoding="utf-8")))   # the test is not touched
        self.assertRegex(short, r"^https://tinyurl\.com/inf5\d{3}$")
        self.assertEqual(self.shorts[short], "https://docs.google.com/forms/d/e/P1/viewform")
        self.assertEqual((rows[0]["board_state"], rows[0]["board_action"]), ("missing", "written"))
        board = Path(e["files"]["test_board"])
        self.assertEqual((board.parent.name, board.parent.parent), ("class", Path(e["dir"])))
        self.assertIn(short.replace("https://", ""), board.read_text(encoding="utf-8"))
        self.assertEqual(TL.board_state(e), "current")
        self.assertEqual(next(i for i in PD.status("2026-11-05") if i["grade"] == 5)["test_board"], "current")
        # the tests document: the short link first in the frame of links, as students type it
        doc = self.built.call_args[0][0]
        lines = next(b["memo"]["lines"] for b in doc["blocks"] if b.get("memo"))
        self.assertIn(short.replace("https://", ""), lines[0])
        self.assertNotIn("https://tinyurl", lines[0])
        # the board page: the form title, the link, the hint; no date or class
        pages = TL.board_pages(TL.lesson_tests(e), TL.config())
        self.assertEqual([(p["title"], p["link"]) for p in pages], [("Form test", short.replace("https://", ""))])
        self.assertTrue(pages[0]["open"] and pages[0]["hint"])
        # the form replaced: a new short link, the board outdated and kept until --replace
        self.add_test(uri="https://docs.google.com/forms/d/e/P2/viewform")
        rows = TL.run([e])
        new = TL.SL.find("https://docs.google.com/forms/d/e/P2/viewform")
        self.assertNotEqual(new, short)
        self.assertEqual((rows[0]["board_state"], rows[0]["board_action"]), ("outdated", "kept"))
        rows = TL.run([e], replace=True)
        self.assertEqual((rows[0]["board_state"], rows[0]["board_action"]), ("outdated", "written"))
        self.assertEqual(TL.board_state(e), "current")
        # TinyURL not reachable: the document is still written, the board waits
        with mock.patch.object(TL.SL, "request", side_effect=TL.SL.ShortError("not reachable")):
            self.add_test("test-unit-2", kind="unit", uri="https://docs.google.com/forms/d/e/U/viewform")
            rows = TL.run([e])
        self.assertEqual(rows[0]["board_state"], "no_short")
        self.assertTrue(rows[0]["problems"] and "not reachable" in rows[0]["problems"][0])

    def test_board_copied_with_the_day(self):
        self.add_test()
        e = self.build("2026-11-04")
        PD.record(e)
        TL.run([e])
        with mock.patch("sys.stdout"):
            PD.copy("2026-11-05")
        self.assertEqual(TL.board_state(self.entry("2026-11-05")), "current")   # no date on it: the copy is right

    def test_question_text_and_code_apart(self):
        explain = "\u041f\u043e\u044f\u0441\u043d\u0456\u0442\u044c."   # text in the students' language
        lines = ["What does it print?", "", "x = 5", "print(x)", "", explain]
        self.assertEqual(TL.Q.segments(lines[1:]), [("code", ["x = 5", "print(x)"]), ("text", [explain])])
        self.assertEqual((TL.Q.code_lang(["for ch in s:", "    n += 1"]), TL.Q.code_lang(["begin", "end."]), TL.Q.code_lang(["x = 5"])),
                         ("python", "pascal", None))

    def test_copy_writes_the_document_anew(self):
        self.add_test()
        e = self.build("2026-11-04")
        PD.record(e)
        TL.write(e)
        with mock.patch("sys.stdout"):
            self.assertEqual(PD.copy("2026-11-05"), [Path(self.entry("2026-11-05")["dir"]).name])
        doc = self.built.call_args[0][0]
        self.assertIn("05.11.2026", doc["header_lines"][1])   # written for its own day, not copied from 04.11
        self.assertEqual(TL.state(self.entry("2026-11-05")), "current")

    def test_pack_check_teacher_note(self):
        self.add_test()
        e = self.build("2026-11-05")
        TL.run([e])
        note = Path(e["files"]["teacher_note"])
        for text, failed in (("Test: https://docs.google.com/forms/d/e/P1/viewform", ["teacher_note has no test links (they are in the test links document)",
                                                                                         "teacher_note mentions the tests and their document"]),
                             (f"Tests: test/{Path(e['files']['test_links']).name}", [])):
            fake_docx({"header_lines": [], "title": text, "intro": "", "blocks": []}, note)
            r = PD.PC.Results()
            PD.PC.check_tests(r, e, e["files"], {k for k, v in e["files"].items() if Path(v).exists()})
            self.assertEqual(r.failed, failed)


class LessonHash(Pack):
    def setUp(self):
        super().setUp()
        PD.record(self.build("2026-11-05"))

    def test_review_and_bookkeeping_fields_do_not_matter(self):
        self.edit_lesson("status: draft", "status: reviewed")
        self.edit_lesson("revision: 1", "revision: 7")
        self.edit_lesson("updated: 2026-11-01", "updated: 2026-11-15")
        self.edit_lesson("Text of the lesson.", "Text of the lesson.   ")
        self.assertEqual(self.state("2026-11-05"), ("ready", []))

    def test_content_change_is_stale(self):
        self.edit_lesson("Text of the lesson.", "New text.")
        self.assertEqual(self.state("2026-11-05"), ("stale", ["lesson"]))

    def test_front_matter_content_field_is_stale(self):
        self.edit_lesson('topic: "Topic"', 'topic: "Other"')
        self.assertEqual(self.state("2026-11-05"), ("stale", ["lesson"]))

    def test_record_accepts_the_change(self):
        self.edit_lesson("Text of the lesson.", "New text.")
        PD.record(self.entry("2026-11-05"))
        self.assertEqual(self.state("2026-11-05"), ("ready", []))


class SettingsHash(Pack):
    def setUp(self):
        super().setUp()
        PD.record(self.build("2026-11-05"))
        real = P.resolve
        self.changed = mock.patch.object(P, "resolve", side_effect=lambda who, *a: {**real(who, *a), "rules": {"x": []}})

    def test_settings_change_is_stale(self):
        with self.changed:
            self.assertEqual(self.state("2026-11-05"), ("stale", ["settings"]))

    def test_both_reasons(self):
        self.edit_lesson("Text of the lesson.", "New text.")
        with self.changed:
            self.assertEqual(self.state("2026-11-05"), ("stale", ["lesson", "settings"]))

    def test_settings_of_another_grade_do_not_matter(self):
        self.assertEqual(PD.settings_hash("5-" + A), PD.settings_hash("5-" + V))
        self.assertNotEqual(PD.settings_hash("5-" + V), PD.settings_hash("6-" + A))


class Rendered(Pack):
    def test_yes_when_every_document_opens(self):
        e = self.build("2026-11-05")
        PD.record(e)
        self.assertEqual(PD.read_rows(e["base_files"]["pack"])[0]["rendered"], "yes")

    def test_no_when_a_document_fails(self):
        e = self.build("2026-11-05")
        with mock.patch.object(PD.PC, "render_problems", return_value=["broken.docx"]), mock.patch("sys.stdout"):
            PD.record(e)
        self.assertEqual(PD.read_rows(e["base_files"]["pack"])[0]["rendered"], "no")

    def test_no_without_libreoffice(self):
        e = self.build("2026-11-05")
        with mock.patch.object(PD.PC, "render_problems", return_value=None), mock.patch("sys.stdout"):
            PD.record(e)
        self.assertEqual(PD.read_rows(e["base_files"]["pack"])[0]["rendered"], "no")

    def test_only_documents_are_rendered(self):
        e = self.build("2026-11-05")
        with mock.patch.object(PD.PC, "render_problems", return_value=[]) as rp:
            PD.record(e)
        self.assertTrue(rp.call_args[0][0])
        self.assertTrue(all(p.suffix in (".docx", ".pptx") for p in rp.call_args[0][0]))


class BackupAfterRecord(Pack):
    def test_record_makes_a_copy(self):
        with mock.patch.object(PD.backup_lessons, "backup", return_value=[Path("/x/lessons_1.zip")]) as b, mock.patch("sys.stdout"):
            PD.record(self.build("2026-11-05"))
        b.assert_called_once()

    def test_backup_failure_does_not_stop_record(self):
        e = self.build("2026-11-05")
        with mock.patch.object(PD.backup_lessons, "backup", side_effect=OSError("disk full")), mock.patch("sys.stdout"):
            PD.record(e)
        self.assertEqual(len(PD.read_rows(e["base_files"]["pack"])), 1)


class LegacyRows(Pack):
    """pack.md rows written before the hashes: compared by revision, settings unknown."""

    def write_legacy(self, revision):
        e = self.build("2026-11-05")
        Path(e["base_files"]["pack"]).write_text(
            "---\ngrade: 5\n---\n\n| date | slots | classes | folder | lesson_revision | rendered |\n"
            f"| --- | --- | --- | --- | --- | --- |\n| 2026-11-05 | 3 | 5-{V} | slot3_grade-05 | {revision} | yes |\n",
            encoding="utf-8")

    def test_same_revision_is_ready(self):
        self.write_legacy("1")
        self.edit_lesson("Text of the lesson.", "New text.")
        self.assertEqual(self.state("2026-11-05"), ("ready", []))

    def test_other_revision_is_stale(self):
        self.write_legacy("0")
        self.assertEqual(self.state("2026-11-05"), ("stale", ["lesson"]))

    def test_rewrite_keeps_legacy_row(self):
        self.write_legacy("1")
        PD.record(self.build("2026-11-04"))
        rows = {r["date"]: r for r in PD.read_rows(self.entry("2026-11-04")["base_files"]["pack"])}
        self.assertEqual((rows["2026-11-05"]["lesson_revision"], rows["2026-11-05"].get("lesson_hash", "")), ("1", ""))
        self.assertTrue(rows["2026-11-04"]["lesson_hash"])


class Copies(Pack):
    def setUp(self):
        super().setUp()
        PD.record(self.build("2026-11-04"))

    def test_copy_takes_hashes_of_its_origin(self):
        self.assertEqual(self.state("2026-11-05"), ("copy", []))
        with mock.patch("sys.stdout"):
            done = PD.copy("2026-11-05")
        self.assertEqual(done, ["slot3_grade-05"])
        state, _, missing, _ = PD.state_of(self.entry("2026-11-05"))
        self.assertEqual((state, missing), ("incomplete", ["teacher_note"]))  # the note is made for each day
        self.write_note("2026-11-05")
        self.assertEqual(self.state("2026-11-05"), ("ready", []))
        rows = {r["date"]: r for r in PD.read_rows(self.entry("2026-11-05")["base_files"]["pack"])}
        for key in ("lesson_revision", "lesson_hash", "settings_hash"):
            self.assertEqual(rows["2026-11-05"][key], rows["2026-11-04"][key], key)

    def test_copy_makes_one_backup_at_the_end(self):
        with mock.patch.object(PD.backup_lessons, "backup", return_value=None) as b, \
                mock.patch.object(PD, "record", wraps=PD.record) as rec, mock.patch("sys.stdout"):
            PD.copy("2026-11-05")
        self.assertTrue(rec.call_args_list)
        self.assertTrue(all(c.kwargs.get("backup") is False for c in rec.call_args_list))
        b.assert_called_once()

    def test_nothing_to_copy_no_backup(self):
        with mock.patch.object(PD.backup_lessons, "backup", return_value=None) as b, mock.patch("sys.stdout"):
            PD.copy("2026-11-04")
        b.assert_not_called()

    def test_copy_of_an_outdated_origin_is_stale(self):
        self.edit_lesson("Text of the lesson.", "New text.")
        PD.copy("2026-11-05")
        self.write_note("2026-11-05")
        self.assertEqual(self.state("2026-11-05"), ("stale", ["lesson"]))

    def write_note(self, day):
        Path(self.entry(day)["files"]["teacher_note"]).write_text("x", encoding="utf-8")

    def test_teacher_note_is_not_copied(self):
        PD.copy("2026-11-05")
        self.assertFalse(Path(self.entry("2026-11-05")["files"]["teacher_note"]).exists())

    def test_print_file_is_not_copied(self):
        Path(self.entry("2026-11-04")["files"]["print_lesson"]).write_bytes(b"%PDF")
        PD.copy("2026-11-05")
        self.assertTrue(Path(self.entry("2026-11-05")["files"]["practice"]).exists())
        self.assertFalse(Path(self.entry("2026-11-05")["files"]["print_lesson"]).exists())


class HashFunction(unittest.TestCase):
    def hash_of(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "lesson.md")
            path.write_text(text, encoding="utf-8")
            return PD.lesson_hash(path)

    def test_no_front_matter(self):
        self.assertEqual(self.hash_of("# Title\nText\n"), self.hash_of("# Title\nText  \n\n"))

    def test_volatile_fields_only(self):
        self.assertEqual(self.hash_of("---\nstatus: a\n---\nX\n"), self.hash_of("---\nstatus: b\nupdated: c\n---\nX\n"))
        self.assertNotEqual(self.hash_of("---\nlesson_type: a\n---\nX\n"), self.hash_of("---\nlesson_type: b\n---\nX\n"))


if __name__ == "__main__":
    unittest.main()
