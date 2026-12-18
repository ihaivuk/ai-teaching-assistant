#!/usr/bin/env python3
"""Documents for the teacher with the links of the Google Forms tests, a comment, how to see the results and the
answers: in the day folder of a lesson (lesson and unit tests) or in the folder of the test (family and
individual tests).

Usage:
  python3 scripts/test_links.py day <date> [--replace] [--dry-run]
  python3 scripts/test_links.py lesson <class|grade> <lesson> [--semester S] [--replace] [--dry-run]
      every day folder of the lesson
  python3 scripts/test_links.py test <test.json> [--replace] [--dry-run]
      the note in the folder of a family or individual test (storage.md test_note_file)
gforms.py create writes them itself after a new form (create --replace: rewrites them).

Day folders: a lesson has tests when its base folder holds a lesson test (test/) or a unit test (test-unit-N/,
kept in the folder of the last lesson of the unit) with a form (form.json, scripts/gforms.py); the document is the
artifact test_links (test/ of the day folder). Family and individual tests are not written in a lesson of the
schedule: their note lies in the test folder; the note and the board file there (nothing else) are copied to the same
path on Google Drive at once (drive_sync.py; run `test` again after a board file was added).
A document: per test a band in the colour of its kind, the facts table, the comment of its kind, a frame with
the links for students and for the teacher, the answer key file and the test folder; how to see the results; at
the end the answers of every test, each on a new page (quiz.py answer_blocks, as in the answer key file).
Texts, labels and colours: data/config/test-links.md. The teacher note only says that the lesson has tests.

States: none (no tests with a form), no_folder (the day folder is not made yet: the pack comes first),
missing, current (every link of the tests is in the document), outdated (a form was replaced or added).
A missing document is written; an existing one (outdated, or after a change of the texts) only with --replace.
Short links and the board file: the students' link of every lesson and unit test gets a short link
(scripts/short_links.py, which knows nothing of tests: tinyurl.com/inf<grade><digits>, kept in its registry
data/short-links.md); a missing one is made when the day documents are written (not with --dry-run). The tests
document shows it in the frame of links (short_link of test-links.md), and
the artifact test_board (class/ of the day folder, a PDF for the screen in class) has a page per test with its
title, the short link in large print and a hint (board_* of test-links.md): no date or class, so a copy for another
day of the lesson stays right. Board states: none, no_folder, no_short (a test without a short link: TinyURL not
reachable), missing, current, outdated (a form or a text changed: the fingerprint in the PDF keywords differs);
like the document, an existing board file is rewritten only with --replace. Made by LibreOffice from a flat ODF
text document (as scripts/evacuation_lists.py), one page per test.

Main lessons only: in a track the day folder is the lesson folder itself, whose test/ is the test.
No language-specific literals.
"""
import datetime as dt
import hashlib
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

import lessons as L
import pack_check as PC
import profiles as P
import quiz as Q
import short_links as SL

CONFIG = L.DATA / "config/test-links.md"
KINDS = (Q.LESSON, Q.UNIT)          # tests of a lesson for the whole class: the document of the day folder
NOTE_KINDS = (Q.FAMILY, Q.INDIVIDUAL)   # written outside the lessons of the schedule: a note in the test folder
ARTIFACT = "test_links"
BOARD = "test_board"   # the board file: the short links in large print (class/ of the day folder)
BOARD_LAYOUT = 1       # raise when the page layout in this script changes: every board file becomes outdated
BOARD_MARK = "ata-test-board-"
BOARD_MM = (297, 167)  # 16:9, the shape of a screen
BOARD_MARGIN_MM = 15
TITLE_PT, OPEN_PT, HINT_PT, LINK_PT_MAX = 22, 28, 20, 80
TOP_MM = 14            # above the title: the text near the middle of the page
CHAR_EM = 0.62         # width of a character of the link in em (bold sans, with some to spare): the link on one line
FORM_FILE = "form.json"
FORM_LINK = re.compile(r"https?://(?:docs\.google\.com/forms|forms\.gle)/\S+")
FULL_WIDTH = 9638   # text width of the page in build_task_doc.js (DXA)
SECTIONS = ("facts", "results", "comment_individual_student") + tuple(f"comment_{k}" for k in Q.KINDS)


def config():
    """data/config/test-links.md: front matter and the sections it names."""
    if not CONFIG.exists():
        sys.exit(f"No {CONFIG}: create it from docs/FORMAT.md")
    text = CONFIG.read_text(encoding="utf-8")
    fm = L.frontmatter(text)
    fm["sections"] = {key: Q.section_text(text, fm.get(key, "")) if fm.get(key) else "" for key in SECTIONS}
    return fm


def test_item(test_path):
    """One test with its form for a document, or None (no form, or files that cannot be read)."""
    test_path = Path(test_path)
    try:
        test = json.loads(test_path.read_text(encoding="utf-8"))
        info = json.loads((test_path.parent / FORM_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return {"kind": test.get("kind"), "folder": str(test_path.parent), "test_path": str(test_path), "test": test, "form": info}


def lesson_tests(entry):
    """Lesson and unit tests with a form in the base folder of a day entry (profiles.py day / paths)."""
    items = [test_item(form.parent / "test.json") for form in sorted(Path(entry["base_dir"]).glob(f"*/{FORM_FILE}"))]
    return [t for t in items if t and t["kind"] in KINDS]


def target(entry):
    if ARTIFACT not in entry["files"]:
        sys.exit(f"No artifact {ARTIFACT} in data/config/storage.md")
    return Path(entry["files"][ARTIFACT])


def note_path(test_path):
    fm, _ = P.storage()
    if not fm.get("test_note_file"):
        sys.exit("No test_note_file in data/config/storage.md")
    return Path(test_path).parent / fm["test_note_file"]


def links(tests):
    return [t["form"].get(k, "") for t in tests for k in ("responderUri", "editUri")]


def doc_state(path, tests):
    if not path.exists():
        return "missing"
    text = re.sub(r"\s+", "", PC.text_of(path))
    return "current" if all(u and u in text for u in links(tests)) else "outdated"


def state(entry, tests=None):
    tests = lesson_tests(entry) if tests is None else tests
    if not tests:
        return "none"
    if not entry["exists"]:
        return "no_folder"
    return doc_state(target(entry), tests)


def note_state(test_path):
    """State of the note of a family or individual test: none (another kind, or no form yet) or as state()."""
    t = test_item(test_path)
    if not t or t["kind"] not in NOTE_KINDS:
        return "none"
    return doc_state(note_path(test_path), [t])


def student_of(test):
    """The one student an individual test is made for ({"name", "class"} of test.json), {} without one."""
    return test["student"] if Q.student_slug(test.get("student")) else {}


def fields(t, root, loaded=None):
    """Placeholder values of one test for the texts of test-links.md; loaded: (test, brief) of Q.load_loose."""
    test, b = loaded or Q.load_loose(t["test_path"])
    qs = Q.questions(test)
    unit = b.get("unit") or [None, ""]
    fm, _ = P.storage()
    rel = lambda p: Path(p).relative_to(root).as_posix() if root and Path(p).is_relative_to(root) else str(p)
    sources = b.get("sources") or []
    st = student_of(test)
    return {"grade": b["grade"], "kind": Q.kind_name(t["kind"]), "form_title": t["form"].get("title", ""),
            "classes": st.get("class") or ", ".join(b.get("classes") or []) or "\u2014", "name": st.get("name", ""),
            "questions": len(qs), "choice": sum(q["type"] == "choice" for q in qs), "open": sum(q["type"] == "open" for q in qs),
            "max_points": sum(q["points"] for q in qs), "scale_max": Q.scale_max(), "lesson": sources[-1]["lesson"] if sources else "",
            "unit": unit[0] if unit[0] is not None else "", "unit_title": unit[1] or "",
            "lessons": ", ".join(str(s["lesson"]) for s in sources), "results_file": fm.get("test_results_file", ""),
            "key": rel(Path(t["folder"]) / fm.get("test_key_file", "")), "folder": rel(t["folder"])}


def paragraphs(text):
    return [" ".join(p.split()) for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]


def facts_table(text, f):
    """The facts section: a markdown table of a row of names and a row of value templates."""
    rows = [[c.strip() for c in ln.strip().strip("|").split("|")] for ln in text.splitlines()
            if ln.strip().startswith("|") and not re.match(r"^\|\s*:?-", ln.strip())]
    if len(rows) < 2:
        return None
    n = len(rows[0])
    first = min(2400, FULL_WIDTH // n * 2) if n > 1 else FULL_WIDTH
    widths = [first] + [(FULL_WIDTH - first) // (n - 1)] * (n - 1) if n > 1 else [first]
    return {"table": [rows[0]] + [[c.format(**f) for c in r] for r in rows[1:]], "widths": widths}


def document(head, tests, cfg=None, root=None):
    """build_task_doc.js JSON: head {header_lines, title, intro}; per test a band in the colour of its kind, the facts
    table, the comment and a frame with the links and files; how to see the results; the answers of every test."""
    cfg = cfg or config()
    blocks, answers = [], []
    results = {}
    for t in tests:
        test, b = Q.load_loose(t["test_path"])
        f = fields(t, root, (test, b))
        color = cfg.get("color_" + t["kind"]) or None
        results = dict(f, form_title=" / ".join(x["form"].get("title", "") for x in tests))
        blocks.append({"heading": f["form_title"], "color": color})
        comment = "comment_" + t["kind"] + ("_student" if student_of(test) else "")
        facts = facts_table(cfg["sections"]["facts"], f)
        if facts:
            blocks.append(facts)
        blocks += [{"text": p} for p in paragraphs(cfg["sections"].get(comment, "").format(**f))]
        short = [cfg["short_link"].format(short=SL.display(short_of(t)), board=board_name())] \
            if t["kind"] in KINDS and short_of(t) and cfg.get("short_link") else []
        blocks.append({"memo": {"title": cfg.get("links_title", ""), "lines": short + [
            cfg["students_link"].format(url=t["form"].get("responderUri", "")), cfg["edit_link"].format(url=t["form"].get("editUri", "")),
            cfg["key_line"].format(key=f["key"]), cfg["folder_line"].format(folder=f["folder"])]}})
        # the answers of the test, each test on a new page at the end
        answers.append({"page_break": True, "heading": cfg.get("answers_title", "").format(**f), "color": color})
        answers += Q.answer_blocks(test)
    steps = [re.sub(r"^-\s+", "", ln.strip()).format(**results) for ln in cfg["sections"]["results"].splitlines() if ln.strip().startswith("- ")]
    blocks.append({"heading": cfg.get("results", ""), "color": cfg.get("color_results") or None, "steps": steps})
    blocks += answers
    for blk in blocks:
        if "color" in blk and not blk["color"]:
            blk.pop("color")
    return {**head, "blocks": blocks}


def day_document(entry, tests, cfg=None, root=None):
    """The document of a day folder: the classes and the date of that lesson in its head."""
    cfg = cfg or config()
    day = {"grade": entry["grade"], "classes": ", ".join(entry["classes"]), "lesson": entry["lesson"], "topic": entry["topic"],
           "date": dt.date.fromisoformat(entry["date"]).strftime("%d.%m.%Y"), "slots": ", ".join(map(str, entry["slots"]))}
    head = {"header_lines": [cfg.get("header", "").format(**day), cfg.get("header_date", "").format(**day)],
            "title": cfg.get("title", ""), "intro": cfg.get("lesson_line", "").format(**day)}
    return document(head, tests, cfg, root)


def note_document(t, cfg=None, root=None):
    """The note of a family or individual test: the classes of the test (or the one student
    it is made for) and the day its form was made in its head."""
    cfg = cfg or config()
    test, b = Q.load_loose(t["test_path"])
    created = t["form"].get("created", "")
    values = {"grade": b["grade"], "classes": ", ".join(b.get("classes") or []) or "\u2014", "kind": Q.kind_name(t["kind"]),
              "created": dt.date.fromisoformat(created).strftime("%d.%m.%Y") if created else ""}
    st = student_of(test)
    first = cfg.get("note_student", "").format(**{"class": st.get("class", ""), "name": st["name"]}) if st else \
        cfg.get("note_header", "").format(**values)
    head = {"header_lines": [first], "title": cfg.get("note_title", ""),
            "intro": cfg.get("note_line", "").format(**values)}
    return document(head, [t], cfg, root)


def short_of(t):
    """The short link of the students' link of a test (registry of short_links.py), or None."""
    return SL.find(t["form"].get("responderUri", ""))


def ensure_short(entry, dry=False):
    """Make the missing short links of the tests of a day entry (not with dry). Returns the problems."""
    problems = []
    for t in lesson_tests(entry):
        if short_of(t):
            continue
        if dry:
            problems.append(f"{Path(t['folder']).name}: would make a short link")
            continue
        try:
            SL.ensure(t["form"].get("responderUri", ""), grade=t["test"].get("grade"),
                     title=t["form"].get("file_name") or t["form"].get("title", ""))   # the name on Google Drive: with the lesson
        except SL.ShortError as e:
            problems.append(f"{Path(t['folder']).name}: short link not made ({e})")
    return problems


def write(entry, replace=False, dry=False):
    """Make the document of a day entry when it is missing (an existing one only with replace). Returns (state, action).
    run() makes the missing short links of its tests first."""
    if L.TRACK:
        sys.exit("Tracks (ATA_TRACK) keep their tests in the lesson folder: no test links document")
    tests = lesson_tests(entry)
    st = state(entry, tests)
    if st in ("none", "no_folder") or (st != "missing" and not replace):
        return st, "kept" if st == "outdated" else "-"
    if dry:
        return st, "would write"
    path = target(entry)
    path.parent.mkdir(parents=True, exist_ok=True)
    Q.build_doc(day_document(entry, tests, root=P.find_root()), path)
    return st, "written"


# ---------- the board file: short links in large print ----------
def board_name():
    fm, arts = P.storage()
    return arts[BOARD]["file"] if BOARD in arts else ""


def board_pages(tests, cfg):
    """A page per test: its title, the line before the link, the short link as typed, the hint."""
    pages = []
    for t in tests:
        f = {"form_title": t["form"].get("title", ""), "kind": Q.kind_name(t["kind"]), "grade": t["test"].get("grade", "")}
        pages.append({"title": cfg.get("board_title", "").format(**f), "open": cfg.get("board_open", ""),
                      "link": SL.display(short_of(t)), "hint": cfg.get("board_hint", "")})
    return pages


def board_fingerprint(pages, cfg):
    src = [BOARD_LAYOUT, pages, cfg.get("board_font", "")]
    return hashlib.sha256(json.dumps(src, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def board_made_from(path):
    import evacuation_lists as EV   # imports drive_sync, which imports prepare_day, which imports this module
    m = re.search(re.escape(BOARD_MARK) + r"([0-9a-f]{16})", EV.pdf_info(path)["keywords"])
    return m[1] if m else None


def board_state(entry, tests=None, cfg=None):
    if L.TRACK or BOARD not in entry["files"]:
        return "none"
    tests = lesson_tests(entry) if tests is None else tests
    if not tests:
        return "none"
    if not entry["exists"]:
        return "no_folder"
    if not all(short_of(t) for t in tests):
        return "no_short"
    path = Path(entry["files"][BOARD])
    if not path.exists():
        return "missing"
    cfg = cfg or config()
    return "current" if board_made_from(path) == board_fingerprint(board_pages(tests, cfg), cfg) else "outdated"


def board_odf(pages, fp, cfg):
    """The flat ODF text document of the board file: a page per test, centred, the link on one line."""
    import evacuation_lists as EV
    width = BOARD_MM[0] - 2 * BOARD_MARGIN_MM
    longest = max(len(p["link"]) for p in pages) or 1
    link_pt = min(LINK_PT_MAX, int(width / (longest * CHAR_EM * EV.PT_MM)))

    def pstyle(name, pt, bold=False, color="#000000", before=0, page_break=False):
        brk = ' fo:break-before="page"' if page_break else ""
        return (f'<style:style style:name="{name}" style:family="paragraph"><style:paragraph-properties '
                f'fo:text-align="center" fo:margin-top="{before}mm" fo:margin-bottom="0mm"{brk}/>'
                f'<style:text-properties style:font-name="F" fo:font-size="{pt}pt" fo:color="{color}"'
                f'{EV.BOLD if bold else ""}/></style:style>')

    styles = "".join([
        f'<style:page-layout style:name="PM"><style:page-layout-properties fo:page-width="{BOARD_MM[0]}mm" '
        f'fo:page-height="{BOARD_MM[1]}mm" style:print-orientation="landscape" fo:margin-top="{BOARD_MARGIN_MM}mm" '
        f'fo:margin-bottom="{BOARD_MARGIN_MM}mm" fo:margin-left="{BOARD_MARGIN_MM}mm" '
        f'fo:margin-right="{BOARD_MARGIN_MM}mm"/></style:page-layout>',
        pstyle("PT", TITLE_PT, color="#333333", before=TOP_MM), pstyle("PB", TITLE_PT, color="#333333", before=TOP_MM, page_break=True),
        pstyle("PO", OPEN_PT, before=18), pstyle("PL", link_pt, bold=True, before=6),
        pstyle("PH", HINT_PT, color="#444444", before=16)])
    body = "".join(EV.para("PT" if i == 0 else "PB", p["title"]) + EV.para("PO", p["open"]) + EV.para("PL", p["link"])
                   + EV.para("PH", p["hint"]) for i, p in enumerate(pages))
    ns = ('xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
          'xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0" '
          'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" '
          'xmlns:fo="urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0" '
          'xmlns:svg="urn:oasis:names:tc:opendocument:xmlns:svg-compatible:1.0" '
          'xmlns:meta="urn:oasis:names:tc:opendocument:xmlns:meta:1.0" '
          'xmlns:dc="http://purl.org/dc/elements/1.1/"')
    font = EV.x(cfg.get("board_font") or "Liberation Sans")
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<office:document {ns} office:version="1.3" '
            f'office:mimetype="application/vnd.oasis.opendocument.text">'
            f'<office:meta><dc:title>{EV.x(pages[0]["title"])}</dc:title><meta:keyword>{BOARD_MARK}{fp}</meta:keyword></office:meta>'
            f'<office:font-face-decls><style:font-face style:name="F" svg:font-family="{font}" '
            f'style:font-family-generic="swiss"/></office:font-face-decls>'
            f'<office:styles><style:default-style style:family="paragraph"><style:text-properties style:font-name="F" '
            f'fo:language="uk" fo:country="UA"/></style:default-style></office:styles>'
            f'<office:automatic-styles>{styles}</office:automatic-styles>'
            f'<office:master-styles><style:master-page style:name="Standard" style:page-layout-name="PM"/>'
            f'</office:master-styles><office:body><office:text>{body}</office:text></office:body></office:document>')


def build_board(pages, cfg, out):
    """The board PDF by LibreOffice; replaces out only when it has a page per test. Returns None or the problem."""
    import evacuation_lists as EV
    if not EV.tool("soffice", EV.SOFFICE_MAC):
        return "no LibreOffice (soffice)"
    fp = board_fingerprint(pages, cfg)
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "board.fodt"
        src.write_text(board_odf(pages, fp, cfg), encoding="utf-8")
        pdf = EV.convert([src], Path(tmp))[src]
        if not pdf.exists():
            return "LibreOffice made no PDF"
        pages_made = EV.pdf_info(pdf)["pages"]
        if pages_made != len(pages):
            return f"{pages_made} pages instead of {len(pages)}: shorten board_title or board_hint"
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(pdf, out)
    return None


def write_board(entry, replace=False, dry=False):
    """Make the board file of a day entry (missing; an existing one only with replace). Returns (state, action)."""
    tests = lesson_tests(entry)
    st = board_state(entry, tests)
    if st in ("none", "no_folder", "no_short") or (st != "missing" and not replace):
        return st, "kept" if st == "outdated" else "-"
    if dry:
        return st, "would write"
    cfg = config()
    problem = build_board(board_pages(tests, cfg), cfg, Path(entry["files"][BOARD]))
    return st, f"not written: {problem}" if problem else "written"


def write_note(test_path, replace=False, dry=False):
    """Make the note of a family or individual test (missing; an existing one only with replace). Returns (state, action)."""
    st = note_state(test_path)
    if st == "none" or (st != "missing" and not replace):
        return st, "kept" if st == "outdated" else "-"
    if dry:
        return st, "would write"
    Q.build_doc(note_document(test_item(test_path), root=P.find_root()), note_path(test_path))
    return st, "written"


def run(entries, replace=False, dry=False):
    """The tests document and the board file of every day entry (the missing short links first)."""
    out = []
    for e in entries:
        problems = ensure_short(e, dry) if e["exists"] and not L.TRACK else []
        st, action = write(e, replace, dry)
        bst, baction = write_board(e, replace, dry)
        if st != "none":
            out.append({"date": e["date"], "folder": Path(e["dir"]).name, "classes": e["classes"], "lesson": e["lesson"],
                        "state": st, "action": action, "file": str(target(e)), "board_state": bst, "board_action": baction,
                        "problems": problems})
    return out


def after_create(test_path, replace=False):
    """After gforms.py create: the documents of the new form. Lesson and unit tests: every day folder of their lesson;
    family and individual tests: the note in the test folder. Returns printable lines."""
    t = test_item(test_path)
    if not t or L.TRACK:
        return []
    if t["kind"] in NOTE_KINDS:
        st, action = write_note(test_path, replace=True)
        return [f"{note_path(test_path)}: {action}"]
    folder = Path(test_path).parent   # lessons/<semester>/base/grade-NN/lesson-NN/<test>/
    lesson, sem = int(folder.parent.name.rsplit("-", 1)[-1]), folder.parents[3].name
    rows = run(P.paths(str(t["test"]["grade"]), lesson, sem)["days"], replace=replace)
    return [f"{r['date']} {r['folder']}: {r['state']} {r['action']}; board {r['board_state']} {r['board_action']}"
            + "".join(f"; {p}" for p in r["problems"]) for r in rows]


def drive_lines(test_path):
    """Copy the notes and board files of the family and individual tests to Google Drive (drive_sync.py) after one
    was written; a lesson or unit test: nothing, its documents go with the day folder. Returns printable lines."""
    t = test_item(test_path)
    if not t or L.TRACK or t["kind"] not in NOTE_KINDS:
        return []
    import drive_sync as DS   # imports prepare_day, which imports this module
    return DS.copy_test_docs(Q.load_loose(test_path)[1]["semester"])


def main():
    args = [a for a in sys.argv[1:] if a not in ("--replace", "--dry-run")]
    replace, dry = "--replace" in sys.argv, "--dry-run" in sys.argv
    sem = None
    if "--semester" in args:
        i = args.index("--semester")
        if i + 1 == len(args):
            sys.exit(__doc__)
        sem, args = args[i + 1], args[:i] + args[i + 2:]
    if len(args) == 2 and args[0] == "test":
        st, action = write_note(args[1], replace, dry)
        print(f"{note_path(args[1])}: {st} {action}" if st != "none" else "Not a family or individual test with a form")
        for line in [] if dry or st == "none" else drive_lines(args[1]):
            print(line)
        return
    if len(args) == 2 and args[0] == "day":
        entries = P.day(args[1])
    elif len(args) == 3 and args[0] == "lesson" and args[2].isdigit():
        entries = P.paths(args[1], int(args[2]), sem)["days"]
    else:
        sys.exit(__doc__)
    rows = run(entries, replace, dry)
    for r in rows:
        hint = "  (a form changed: --replace)" if r["action"] == "kept" else "  (make the pack first)" if r["state"] == "no_folder" else ""
        print(f"{r['date']} {r['folder']:<18} {', '.join(r['classes']):<14} lesson {r['lesson']}: {r['state']:<9} {r['action']}{hint}")
        if r["board_state"] != "none":
            bhint = "  (a form or a text changed: --replace)" if r["board_action"] == "kept" else \
                "  (TinyURL not reachable: run again later)" if r["board_state"] == "no_short" else ""
            print(f"{'':<20}board file: {r['board_state']} {r['board_action']}{bhint}")
        for p in r["problems"]:
            print(f"{'':<20}{p}")
    if not rows:
        print("No lesson or unit tests with a form for these lessons")


if __name__ == "__main__":
    main()
