"""Tests for scripts/pack_check.py checks, on small documents built in the test."""
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _data  # noqa: E402,F401  (examples/data before the scripts are imported)
import lessons as L  # noqa: E402
import pack_check as PC  # noqa: E402
import profiles as P  # noqa: E402
from lib import storage as ST  # noqa: E402
from lib import texts as TX  # noqa: E402
from lib import pdf as PDF  # noqa: E402

A, B, V, G = "\u0410", "\u0411", "\u0412", "\u0413"  # class letters


def esc(text):
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("'", "&apos;")


def para(text, num=None):
    numpr = f'<w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="{num}"/></w:numPr></w:pPr>' if num else ""
    return f"<w:p>{numpr}<w:r><w:t xml:space=\"preserve\">{esc(text)}</w:t></w:r></w:p>"


def table(rows):
    cells = lambda r: "".join(f"<w:tc>{para(c)}</w:tc>" for c in r)
    return "<w:tbl>" + "".join(f"<w:tr>{cells(r)}</w:tr>" for r in rows) + "</w:tbl>"


def docx(path, *blocks):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", "<w:document><w:body>" + "".join(blocks) + "</w:body></w:document>")
    return path


def pptx(path, titles):
    with zipfile.ZipFile(path, "w") as z:
        for i, t in enumerate(titles, 1):
            z.writestr(f"ppt/slides/slide{i}.xml",
                       f'<p:sld><p:sp><p:nvSpPr><p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr><a:t>{esc(t)}</a:t></p:sp></p:sld>')
    return path


class Tmp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()


class Cards(Tmp):
    def test_same_cards(self):
        cards = [("Q1", "A1"), ("Q2 it's", "A2")]
        screen = pptx(self.dir / "f.pptx", [x for qa in cards for x in qa])
        paper = docx(self.dir / "p.docx", para("header"), table([list(qa) for qa in cards]))
        self.assertEqual(PC.card_pairs_pptx(screen), cards)
        self.assertEqual(PC.card_pairs_docx(paper), cards)

    def test_different_cards(self):
        screen = pptx(self.dir / "f.pptx", ["Q1", "A1", "Q2", "A2"])
        paper = docx(self.dir / "p.docx", table([["Q1", "A1"], ["Q2", "other"]]))
        self.assertNotEqual(PC.card_pairs_pptx(screen), PC.card_pairs_docx(paper))


class Assessment(Tmp):
    OPEN = "Task 9. Authentication checks the identity, authorization grants rights."

    def files(self, student_q=(3, 3), key_closed=(2, 2), key_open=(1, 1), leak=False, student_table=False):
        student = [para("Topic")]
        for v, n in enumerate(student_q, 2):
            student += [para(f"Question {v}.{i}", num=str(v)) for i in range(n)]
        if leak:
            student.append(para("Authentication checks the identity, authorization grants rights."))
        if student_table:
            student.append(table([["N", "1", "2"], ["Ans", "a", "b"]]))
        key = [para("Answers")]
        for closed, opened in zip(key_closed, key_open):
            key += [para(self.OPEN, num="2") for _ in range(opened)]
            key.append(table([["N"] + [str(i + 1) for i in range(closed)], ["Ans"] + ["a"] * closed]))
        return docx(self.dir / "s.docx", *student), docx(self.dir / "k.docx", *key)

    def test_complete(self):
        self.assertEqual(PC.assessment_problems(*self.files()), [])

    def test_missing_answer(self):
        problems = PC.assessment_problems(*self.files(key_closed=(2, 1)))
        self.assertEqual(problems, ["variant 2: 3 questions, 2 answers"])

    def test_variant_count(self):
        problems = PC.assessment_problems(*self.files(student_q=(3, 3, 3)))
        self.assertIn("3 variant(s) in the student file, 2 answer table(s)", problems)

    def test_answer_leaked_to_student(self):
        # the same open answer is used in both variants of this example, so both leak
        self.assertIn("2 answer(s) also in the student file", PC.assessment_problems(*self.files(leak=True)))

    def test_answer_table_in_student_file(self):
        self.assertIn("the student file has an answer table", PC.assessment_problems(*self.files(student_table=True)))


class PracticeKey(Tmp):
    def note(self, *texts):
        return TX.text_of(docx(self.dir / "note.docx", *[para(t) for t in texts]))

    def test_mentioned(self):
        self.assertTrue(PC.key_mentioned(self.note("Answers: teacher/Key_file.docx"), "Key_file.docx"))

    def test_mentioned_across_runs(self):
        text = TX.text_of(docx(self.dir / "note.docx",
                               '<w:p><w:r><w:t>teacher/Key_</w:t></w:r><w:r><w:t>file.docx</w:t></w:r></w:p>'))
        self.assertTrue(PC.key_mentioned(text, "Key_file.docx"))

    def test_not_mentioned(self):
        self.assertFalse(PC.key_mentioned(self.note("Answers: stage 1 - 42"), "Key_file.docx"))

    def test_storage_has_key_in_teacher_folder(self):
        _, artifacts = ST.storage()
        self.assertTrue(artifacts["practice_key"]["file"].startswith("teacher/"))
        self.assertEqual(artifacts["practice_key"]["place"], "day")


class ClassesAndDates(unittest.TestCase):
    def test_found(self):
        text = f"5-{V} and 5{V}; due 13.11.2026 or 2026-11-13"
        self.assertEqual(TX.class_and_date_mentions(text), ["13.11.2026", "2026-11-13", f"5-{V}"])

    def test_not_found(self):
        for text in ("Ubuntu 24.04 and LibreOffice 24.2", "average 6.5, time 08:30", f"15-{V} is not a class",
                     "page 12.11", "1.10.2026 has a one-digit day"):
            self.assertEqual(TX.class_and_date_mentions(text), [], text)


class Programs(unittest.TestCase):
    def setUp(self):
        self.settings = P.resolve("5")
        self.fm = PC.lessons.frontmatter(PC.lessons.CLASSROOM.read_text(encoding="utf-8"))

    def test_classroom_programs_pass(self):
        allowed = [list(p.values())[1] for p in self.settings["classroom"]["programs"]]
        text = "Open " + " and ".join(allowed) + ", then Paint"
        self.assertEqual(TX.program_problems(text, self.fm, self.settings), [])

    def test_unknown_and_forbidden(self):
        found = TX.program_problems("Make slides in PowerPoint or Canva", self.fm, self.settings)
        self.assertEqual(found, ["Canva", "PowerPoint"])

    def test_forbidden_section_only(self):
        forbidden = TX.forbidden_names(self.settings, self.fm["forbidden_section"])
        self.assertTrue(forbidden)
        self.assertEqual(TX.forbidden_names(self.settings, None), [])
        other_sections = [k for k in self.settings["classroom"]["notes"] if k != self.fm["forbidden_section"]]
        for k in other_sections:
            self.assertNotEqual(TX.forbidden_names(self.settings, k), forbidden)

    def test_word_boundaries(self):
        self.assertEqual(TX.program_problems("a password, keywords and wordplay", self.fm, self.settings), [])

    def test_code_words_are_not_programs(self):
        code = "var y, m, d: word; s := 'paint'; edge := 0;"
        self.assertEqual(TX.program_problems(code, self.fm, self.settings), [])
        self.assertEqual(TX.program_problems("Open Word", self.fm, self.settings), ["Word"])


class Render(unittest.TestCase):
    def test_no_libreoffice(self):
        with mock.patch.object(PC.shutil, "which", return_value=None), mock.patch.object(PDF, "SOFFICE_MAC", "/nonexistent"):
            self.assertIsNone(PC.render_problems([Path("x.docx")]))

    def test_nothing_to_render(self):
        with mock.patch.object(PC.shutil, "which", return_value="/bin/true"):
            self.assertEqual(PC.render_problems([]), [])


class Notes(Tmp):
    def test_title(self):
        path = self.dir / "n.html"
        path.write_text("<!-- title: Short -->\n<p>x</p>", encoding="utf-8")
        self.assertEqual(PC.notes_info(path)["title"], "Short")
        path.write_text("<p>no title</p>", encoding="utf-8")
        self.assertIsNone(PC.notes_info(path)["title"])


LESSON = "---\ngrade: 5\nlesson: 9\ntopic: \"Topic\"\nstatus: draft\nrevision: 1\n---\n\n# Lesson 9\n"


class CheckDay(Tmp):
    """check() on a whole day folder: lesson 9 of 5-V on 05.11.2026 in a temporary root folder."""
    DAY = "2026-11-05"

    def setUp(self):
        super().setUp()
        Path(self.dir, "exceptions").mkdir()
        self.patches = [mock.patch.dict(os.environ, {"ATA_LIB": str(self.dir)}),
                        mock.patch.object(L, "EXCEPTIONS", Path(self.dir, "exceptions")),
                        mock.patch.object(PC, "pdf_pages", return_value=1)]   # no LibreOffice in tests
        for x in self.patches:
            x.start()
        self.addCleanup(lambda: [x.stop() for x in reversed(self.patches)])
        self.entry = next(e for e in P.paths("5-" + V, 9, "2026-27-s1")["days"] if e["date"] == self.DAY)
        lesson = Path(self.entry["base_files"]["lesson"])
        lesson.parent.mkdir(parents=True)
        lesson.write_text(LESSON, encoding="utf-8")

    def build(self):
        f = {a: Path(v) for a, v in self.entry["files"].items()}
        for path in f.values():
            path.parent.mkdir(parents=True, exist_ok=True)
        docx(f["teacher_note"], para("Plan of the lesson"))
        pptx(f["presentation"], ["Start", "Middle", "End"])
        pptx(f["flashcards"], ["Question", "Answer"])
        docx(f["print_cards"], table([["Question", "Answer"]]))
        docx(f["presenter_notes"], table([["Slide", "Text"], ["1", "a"], ["2", "b"], ["3", "c"]]))
        docx(f["lesson_plan"], para("Lesson plan"))
        f["study_notes"].write_text("<!-- title: Short title -->\n<p>Some text</p>", encoding="utf-8")
        docx(f["practice"], para("Do the task step by step"))
        f["homework"].write_text("Read the text and answer the questions.", encoding="utf-8")
        note = Path(self.entry["day_files"]["day_note"])
        note.parent.mkdir(parents=True, exist_ok=True)
        note.write_text("x", encoding="utf-8")
        return f

    def test_study_notes_markup_levels(self):
        path = self.build()["study_notes"]
        path.write_text("<!-- title: T -->\n<h2>Head</h2><table><tbody><tr><td>a</td></tr></tbody></table>", encoding="utf-8")
        r = PC.check("5-" + V, 9, self.DAY)
        self.assertNotIn("study_notes markup", r.failed)
        self.assertTrue(any(line.startswith("NOTE study_notes markup") and "h2" in line for line in r.lines))
        path.write_text("<!-- title: T -->\n<div>a</div><p style=\"x\">b</p>", encoding="utf-8")
        self.assertIn("study_notes markup", PC.check("5-" + V, 9, self.DAY).failed)

    def test_complete_day_passes(self):
        self.build()
        r = PC.check("5-" + V, 9, self.DAY)
        self.assertEqual(r.failed, [], r.lines)
        self.assertTrue(any(line.startswith("PASS presentation exists") for line in r.lines))

    def test_missing_artifact_fails(self):
        self.build()["homework"].unlink()
        self.assertIn("homework exists", PC.check("5-" + V, 9, self.DAY).failed)

    def test_date_in_a_footer_is_found(self):
        practice = self.build()["practice"]
        with zipfile.ZipFile(practice, "a") as z:
            z.writestr("word/footer1.xml", "<w:ftr><w:p><w:r><w:t>05.11.2026</w:t></w:r></w:p></w:ftr>")
        self.assertIn("practice has no class names or dates", PC.check("5-" + V, 9, self.DAY).failed)

    def test_page_count_unknown_is_skipped_not_failed(self):
        self.build()
        with mock.patch.object(PC, "pdf_pages", return_value=None):
            r = PC.check("5-" + V, 9, self.DAY)
        self.assertEqual(r.failed, [])
        self.assertTrue(any(line.startswith("SKIP practice page count") for line in r.lines))

    def test_no_day_folder_is_reported(self):
        with self.assertRaises(SystemExit) as e:
            PC.check("5-" + V, 9, self.DAY)
        self.assertIn("No day folder yet", str(e.exception))


class PageCount(unittest.TestCase):
    def test_slow_libreoffice_gives_no_count(self):
        with mock.patch.object(PC.shutil, "which", return_value="/bin/x"), \
                mock.patch.object(PC.subprocess, "run", side_effect=PC.subprocess.TimeoutExpired("soffice", 1)), \
                tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "a.docx")
            path.write_bytes(b"x")
            self.assertIsNone(PC.pdf_pages(path))

    def test_render_timeout_counts_as_not_rendered(self):
        with mock.patch.object(PC.shutil, "which", return_value="/bin/x"), \
                mock.patch.object(PC.subprocess, "run", side_effect=PC.subprocess.TimeoutExpired("soffice", 1)), \
                tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "a.docx")
            path.write_bytes(b"x")
            self.assertEqual(PC.render_problems([path]), ["a.docx"])


if __name__ == "__main__":
    unittest.main()


class Pages(unittest.TestCase):
    def test_one_page_by_default(self):
        self.assertTrue(PC.pages_ok(1, 1))
        self.assertFalse(PC.pages_ok(2, 1))
        self.assertEqual(PC.page_label("practice", 1), "practice one A4 page")

    def test_profile_allows_more_pages(self):
        self.assertTrue(PC.pages_ok(2, 3))
        self.assertTrue(PC.pages_ok(3, 3))
        self.assertFalse(PC.pages_ok(4, 3))
        self.assertEqual(PC.page_label("practice", 3), "practice at most 3 A4 pages")

