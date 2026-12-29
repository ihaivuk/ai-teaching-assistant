#!/usr/bin/env python3
"""Automatic checks of a day folder against the artifact requirements.

Usage: python3 scripts/pack_check.py 5-B 9 2026-11-09

Standard library only; page counts and the render check need LibreOffice and pdfinfo.
Exit code 1 if a check fails; a missing lesson.md or day folder is reported, not a traceback.
No language-specific literals: program names come from data/config/classroom.md (table,
forbidden_section, known_programs), class names from data/config/teacher.yaml.

Assessment layout (built by build_task_doc.js): in the student file every variant is one
numbered list; in the answer file every variant is its numbered open answers followed by
a table whose second row holds the closed answers (first cell is a label).
"""
import html
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from html.parser import HTMLParser
from pathlib import Path

import lessons
import profiles as P
import test_links as TL
from lib import pdf as PDF
from lib import texts as TX

# Study notes markup, the levels of skills/mriia-core/knowledge/notes-format.md:
# "we use" (plus thead/tbody, which HTML tools add to tables) and "allowed if needed" (a note, not a failure)
USE_TAGS = {"p", "h3", "ul", "ol", "li", "strong", "b", "em", "i", "br", "table", "thead", "tbody", "tr", "td", "th"}
RARE_TAGS = {"h1", "h2", "h4", "h5", "u", "s", "sub", "sup", "hr", "a", "font"}
TEXT_LIMIT = 15000
TITLE_LIMIT = 100                  # study notes title in Mriia
MAX_HOMEWORK_SENTENCES = 3
HOMEWORK_CHARS = 3000              # maxlength of the homework description in Mriia (checked 15.11.2026)
ATTACH_MAX_FILES, ATTACH_MAX_MB = 10, 25
ATTACH_TYPES = {".jpg", ".jpeg", ".png", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".pdf", ".key"}
STUDENT_ARTIFACTS = ("presentation", "flashcards", "print_cards", "practice", "study_notes", "homework", "homework_file", "assessment")

LO_TIMEOUT = 180                  # seconds for LibreOffice to turn one document into a PDF


class Results:
    """PASS / FAIL / SKIP lines of the checks of one day folder, in order."""

    def __init__(self):
        self.lines, self.failed = [], []

    def note(self, text):
        self.lines.append("NOTE " + text)

    def report(self, ok, name, detail=""):
        self.lines.append(("PASS " if ok else "FAIL ") + name + (f": {detail}" if detail else ""))
        if not ok:
            self.failed.append(name)

    def skip(self, text):
        self.lines.append("SKIP " + text)


def slides(path):
    names = zipfile.ZipFile(path).namelist()
    return len([n for n in names if re.match(r"ppt/slides/slide\d+\.xml$", n)])


def slide_titles(path):
    """Text of the title placeholder of every slide."""
    z = zipfile.ZipFile(path)
    names = sorted((n for n in z.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)), key=lambda n: int(re.findall(r"\d+", n)[0]))
    titles = []
    for name in names:
        shapes = re.findall(r"<p:sp>.*?</p:sp>", z.read(name).decode("utf-8"), flags=re.S)
        titles += ["".join(re.findall(r"<a:t>([^<]*)</a:t>", sp)) for sp in shapes if 'type="title"' in sp]
    return titles


def _wtext(xml):
    return html.unescape("".join(re.findall(r"<w:t(?: [^>]*)?>([^<]*)</w:t>", xml))).strip()


def docx_body(path):
    """Top-level paragraphs and tables in order: ("p", text, list id or None) and ("t", rows of cell texts)."""
    xml = zipfile.ZipFile(path).read("word/document.xml").decode("utf-8")
    out = []
    for block in re.findall(r"<w:tbl>.*?</w:tbl>|<w:p[ >].*?</w:p>|<w:p/>", xml, re.S):
        if block.startswith("<w:tbl>"):
            rows = re.findall(r"<w:tr[ >].*?</w:tr>", block, re.S)
            out.append(("t", [[_wtext(c) for c in re.findall(r"<w:tc>.*?</w:tc>", r, re.S)] for r in rows]))
        else:
            num = re.search(r'<w:numId w:val="(\d+)"', block)
            out.append(("p", _wtext(block), num[1] if num else None))
    return out


def card_pairs_pptx(path):
    """(question, answer) of flash cards: odd slides questions, even slides answers."""
    titles = [html.unescape(t).strip() for t in slide_titles(path)]
    return list(zip(titles[0::2], titles[1::2]))


def card_pairs_docx(path):
    """(question, answer) rows of the printable cards table."""
    tables = [b[1] for b in docx_body(path) if b[0] == "t"]
    return [tuple(r[:2]) for r in (tables[0] if tables else []) if len(r) >= 2]


def assessment_problems(student, key):
    """Problems with the assessment and its answer file; [] if every question has an answer."""
    problems = []
    variants = {}
    for kind, *rest in docx_body(student):
        if kind == "p" and rest[1]:
            variants.setdefault(rest[1], []).append(rest[0])
    counts = [len(v) for v in variants.values()]
    answers, open_answers, pending = [], [], 0
    for kind, *rest in docx_body(key):
        if kind == "p" and rest[1]:
            pending += 1
            if len(rest[0]) > 20:
                open_answers.append(rest[0])
        elif kind == "t":
            closed = len(rest[0][1]) - 1 if len(rest[0]) > 1 else 0
            answers.append(pending + closed)
            pending = 0
    if not counts:
        problems.append("no numbered questions in the student file")
    elif len(answers) != len(counts):
        problems.append(f"{len(counts)} variant(s) in the student file, {len(answers)} answer table(s)")
    else:
        problems += [f"variant {i}: {q} questions, {a} answers" for i, (q, a) in enumerate(zip(counts, answers), 1) if q != a]
    student_text = TX.text_of(student)
    leaked = [a for a in open_answers if a.split(". ", 1)[-1][:40] in student_text]
    if leaked:
        problems.append(f"{len(leaked)} answer(s) also in the student file")
    for kind, *rest in docx_body(student):
        if kind == "t" and len(rest[0]) > 1 and all(len(c) <= 2 for c in rest[0][1][1:]) and len(rest[0][1]) > 2:
            problems.append("the student file has an answer table")
    return problems


def check_tests(r, entry, files, have):
    """Tests of the lesson: their links only in the test links document (test/ of the day folder), which is
    current; the board file with their short links (class/) is current; the teacher note names that document and
    holds no form links."""
    if lessons.TRACK or TL.ARTIFACT not in files:
        return
    tests = TL.lesson_tests(entry)
    note = TX.text_of(files["teacher_note"]) if "teacher_note" in have else None
    if note is not None:
        found = TL.FORM_LINK.findall(note)
        r.report(not found, "teacher_note has no test links (they are in the test links document)", "; ".join(found[:2]))
    if not tests:
        return
    st = TL.state(entry, tests)
    name = Path(files[TL.ARTIFACT]).name
    r.report(st == "current", "test links document lists the lesson tests", f"{name}: {st} (scripts/test_links.py)")
    board = TL.board_state(entry, tests)
    if board != "none":
        r.report(board == "current", "board file shows the short links of the lesson tests",
                 f"{Path(files[TL.BOARD]).name}: {board} (scripts/test_links.py)")
    if note is not None:
        r.report(key_mentioned(note, name), "teacher_note mentions the tests and their document", name)


def key_mentioned(note_text, key_name):
    """True if the teacher note names the answer file (runs may split it, so spaces are ignored)."""
    return key_name in re.sub(r"\s+", "", note_text)


def render_problems(paths):
    """Documents that LibreOffice cannot turn into a PDF; None when LibreOffice is missing."""
    if not PDF.office():
        return None
    paths = [Path(p) for p in paths]
    if not paths:
        return []
    with tempfile.TemporaryDirectory() as tmp:
        copies = [Path(tmp) / f"f{i}{p.suffix}" for i, p in enumerate(paths)]
        for p, c in zip(paths, copies):
            shutil.copy(p, c)
        try:
            PDF.convert(copies, tmp, timeout=LO_TIMEOUT * len(paths))
        except subprocess.TimeoutExpired:
            pass   # what was not converted in time counts as not rendered
        return [p.name for i, p in enumerate(paths) if not (Path(tmp) / f"f{i}.pdf").is_file() or (Path(tmp) / f"f{i}.pdf").stat().st_size == 0]


def table_rows(path):
    xml = zipfile.ZipFile(path).read("word/document.xml").decode("utf-8")
    return xml.count("<w:tr>") + xml.count("<w:tr ")


def pdf_pages(path):
    """Page count of a document, or None when the tools are missing or cannot count it (too slow, no page count)."""
    if not PDF.office() or not PDF.tool("pdfinfo"):
        return None
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / ("input" + Path(path).suffix)
        shutil.copy(path, src)
        try:
            pdf = PDF.convert([src], tmp, timeout=LO_TIMEOUT)[src]
            return PDF.info(pdf)["pages"] or None if pdf.exists() else None
        except subprocess.TimeoutExpired:
            return None


def pages_ok(pages, most):
    """A task sheet: exactly one page, or 1..most pages when the profile allows more."""
    return pages == 1 if most == 1 else 1 <= pages <= most


def page_label(artifact, most):
    return f"{artifact} one A4 page" if most == 1 else f"{artifact} at most {most} A4 pages"


def homework_sentences(text):
    """Sentences of a homework description."""
    return [s for s in re.split(r"(?<=[.!?])\s+(?=[A-Z\u0410-\u042f\u0404\u0406\u0407\u0490\u00ab])", text.strip()) if s]


def notes_info(path):
    """Study notes file: title from the first-line comment, text size, markup not allowed in Mriia (bad_markup)
    and allowed only if needed (rare_markup)."""
    html = Path(path).read_text(encoding="utf-8")
    m = re.match(r"\s*<!--\s*title:\s*(.*?)\s*-->", html)
    parser = Notes()
    parser.feed(html)
    return {"title": m[1] if m else None, "text_chars": len("".join(parser.text).strip()),
            "html_chars": len(html), "bad_markup": sorted(parser.bad), "rare_markup": sorted(parser.rare)}


class Notes(HTMLParser):
    def __init__(self):
        super().__init__()
        self.bad, self.rare, self.text = set(), set(), []

    def handle_starttag(self, tag, attrs):
        if tag in RARE_TAGS:
            self.rare.add(tag)
        elif tag not in USE_TAGS:
            self.bad.add(tag)
        for name, _ in attrs:
            if name in ("style", "class"):
                self.bad.add(f"{tag}[{name}]")

    def handle_data(self, data):
        self.text.append(data)


def check_study_notes(r, path):
    info = notes_info(path)
    r.report(not info["bad_markup"], "study_notes markup", ", ".join(info["bad_markup"]))
    if info["rare_markup"]:
        r.note("study_notes markup outside the 'we use' level of notes-format.md (allowed, keep only if needed): "
               + ", ".join(info["rare_markup"]))
    r.report(info["text_chars"] <= TEXT_LIMIT, "study_notes length", f"{info['text_chars']} / {TEXT_LIMIT}")
    title = info["title"] or ""
    r.report(0 < len(title) <= TITLE_LIMIT, "study_notes title", f"{len(title)} / {TITLE_LIMIT}" if title else "no <!-- title: ... --> line")


def check(who, lesson, date):
    """Results of the checks of the day folder of lesson 'lesson' of 'who' on 'date'.
    SystemExit with the reason when there is nothing to check (no such lesson, no lesson.md, no day folder)."""
    r = Results()
    settings = P.resolve(who)
    entry = next((e for e in P.paths(who, lesson, lessons.semester_for(lessons.date(date)))["days"] if e["date"] == date), None)
    if entry is None:
        sys.exit(f"No lesson {lesson} of {who} on {date}")
    lesson_md = Path(entry["base_files"]["lesson"])
    if not lesson_md.exists():
        sys.exit(f"No lesson material yet: {lesson_md} does not exist. Run lesson-content first.")
    if not entry["exists"]:
        sys.exit(f"No day folder yet: {entry['dir']}. Build or copy the pack first (prepare_day.py status {date}).")
    files = entry["files"]
    meta = lessons.frontmatter(lesson_md.read_text(encoding="utf-8"))
    classroom_fm = lessons.frontmatter(lessons.CLASSROOM.read_text(encoding="utf-8"))
    skip, extra = meta.get("skip_artifacts", []), meta.get("extra_artifacts", [])
    for artifact in [a for a in settings["artifacts"] if a not in skip] + extra:
        r.report(Path(files[artifact]).exists(), f"{artifact} exists", Path(files[artifact]).name)
    if lessons.day_note_wanted(entry["grade"]):
        r.report(Path(entry["day_files"]["day_note"]).exists(), "day_note exists", Path(entry["day_files"]["day_note"]).name)
    else:
        r.skip("day_note: turned off by the profile (day_note: false)")
    have = {k for k, v in files.items() if Path(v).exists()}

    if "presentation" in have:
        titles = slide_titles(files["presentation"])
        repeated = sorted({t for t in titles if titles.count(t) > 1})
        r.report(not repeated, "presentation no repeated slides", "; ".join(repeated))
    if "flashcards" in have:
        n = slides(files["flashcards"])
        r.report(n % 2 == 0 and n > 0, "flashcards question/answer pairs", f"{n} slides")
    if {"flashcards", "print_cards"} <= have:
        screen, paper = card_pairs_pptx(files["flashcards"]), card_pairs_docx(files["print_cards"])
        differ = [i + 1 for i, (a, b) in enumerate(zip(screen, paper)) if a != b]
        r.report(len(screen) == len(paper) and not differ, "print_cards match flashcards",
               f"{len(screen)} flash cards, {len(paper)} paper cards" + (f"; different: {differ}" if differ else ""))
    if {"presenter_notes", "presentation"} <= have:
        rows, count = table_rows(files["presenter_notes"]) - 1, slides(files["presentation"])
        r.report(rows == count, "presenter_notes one row per slide", f"{rows} rows, {count} slides")
    if "lesson_plan" in have:
        r.report("{{" not in TX.text_of(files["lesson_plan"]), "lesson_plan no placeholders left")
    if "study_notes" in have:
        check_study_notes(r, files["study_notes"])
    if "homework" in have:
        text = TX.text_of(files["homework"]).strip()
        sentences = homework_sentences(text)
        r.report(len(sentences) <= MAX_HOMEWORK_SENTENCES, "homework description length", f"{len(sentences)} sentences")
        r.report(len(text) <= HOMEWORK_CHARS, "homework description characters", f"{len(text)} / {HOMEWORK_CHARS}")
    if "homework_file" in have:
        attachments = [Path(files["homework_file"])]
        size_mb = sum(p.stat().st_size for p in attachments) / 1024 / 1024
        r.report(len(attachments) <= ATTACH_MAX_FILES and size_mb <= ATTACH_MAX_MB, "homework attachments within Mriia limits",
               f"{len(attachments)} file(s), {size_mb:.1f} MB")
        bad_type = [p.name for p in attachments if p.suffix.lower() not in ATTACH_TYPES]
        r.report(not bad_type, "homework attachment type accepted by Mriia", ", ".join(bad_type))
    if {"assessment", "assessment_key"} <= have:
        problems = assessment_problems(files["assessment"], files["assessment_key"])
        r.report(not problems, "assessment has an answer for every question, answers only for the teacher", "; ".join(problems))
    if {"practice_key", "teacher_note"} <= have:
        name = Path(files["practice_key"]).name
        r.report(key_mentioned(TX.text_of(files["teacher_note"]), name), "teacher_note mentions the practice answer file", name)
    check_tests(r, entry, files, have)
    for artifact in ("practice", "homework_file"):
        if artifact in have:
            pages = pdf_pages(files[artifact])
            most = lessons.practice_max_pages(entry["grade"]) if artifact == "practice" else 1
            if pages is None:
                r.skip(f"{artifact} page count: LibreOffice or pdfinfo not found, or it could not count the pages")
            else:
                r.report(pages_ok(pages, most), page_label(artifact, most), f"{pages} page(s)")
    for artifact in ("practice", "homework", "homework_file"):
        if artifact in have:
            found = TX.program_problems(TX.text_of(files[artifact]), classroom_fm, settings)
            r.report(not found, f"{artifact} uses only classroom programs", ", ".join(found))
    refs_allowed = lessons.profile_fields(entry["grade"]).get("textbook_refs", [])  # profile: artifacts that may cite the textbook
    for artifact in STUDENT_ARTIFACTS:
        if artifact in have:
            text = TX.text_of(files[artifact])
            if artifact in refs_allowed:
                r.skip(f"{artifact} textbook reference: allowed by the profile (textbook_refs)")
            else:
                r.report(TX.SECTION_SIGN not in text, f"{artifact} has no textbook reference")
            found = TX.class_and_date_mentions(text)
            r.report(not found, f"{artifact} has no class names or dates", ", ".join(found))
    return r


def main():
    if len(sys.argv) != 4 or not sys.argv[2].isdigit():
        sys.exit(__doc__)
    r = check(sys.argv[1], int(sys.argv[2]), sys.argv[3])
    for line in r.lines:
        print(line)
    print(f"{len(r.failed)} failed")
    sys.exit(1 if r.failed else 0)


if __name__ == "__main__":
    main()
