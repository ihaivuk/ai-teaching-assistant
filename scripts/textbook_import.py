#!/usr/bin/env python3
"""Import a textbook the way every textbook of the project is kept: the PDF, its Markdown
sections and the index in the repository (skill textbook-import).

Usage:
  python3 scripts/textbook_import.py status
  python3 scripts/textbook_import.py check <book.pdf>
  python3 scripts/textbook_import.py plan <book.pdf> <grade> --authors "<A. Surname, B. Surname>" --publisher <name> --year <YYYY> [conversion options]
  python3 scripts/textbook_import.py run  <book.pdf> <grade> --authors ... --publisher ... --year ... [conversion options] [--replace]

One textbook per grade. Places and the name come from data/config/storage.md:
  textbooks_dir      the PDFs, each named textbook_name + .pdf
  textbooks_md_dir   Markdown sections of a grade (scripts/pdf_to_md.py): s<unit>-<nn>.md or
                     t<nn>.md with page markers, and index.md
  textbook_name      the book title with {grade}, {authors}, {publisher}, {year}; it is also the
                     'book' field of the Markdown files and 'textbook' of the index
and the index data/curriculum/textbook-grade-NN.md (scripts/textbook_index.py): only the table
of contents goes into the repository, never the text.
Conversion options (scripts/pdf_to_md.py): --fix-cp1251 (legacy-font text), --scan-headings
(sections from body headings), --pages-dir DIR (OCR page texts when there is no text layer).

status  every grade: PDF, Markdown folder, index, and what differs from the rule
check   pages, text layer, share of legacy-encoded letters (then use --fix-cp1251), the first
        pages' text (title, authors, publisher, year), with the fix applied when needed
plan    target names, what is already there for the grade, a trial conversion into a temporary
        folder: sections with pages, gaps and overlaps, leftover legacy letters
run     copy the PDF (the source is only read), convert the copy, write the index of the grade;
        a PDF already in textbooks_dir is converted in place (renamed first if its name differs).
<grade> is a grade (7) or, for one textbook of several grades, a range (10-11): the title has
"10-11", the folder and the index "10-11" (scripts look up such an index for each grade it covers).
        Anything already there for the grade: nothing is done, unless --replace, which moves the
        old PDF and Markdown folder to the Trash first and rewrites the index.
No language-specific literals.
"""
import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import lessons as L
import mriia_backup
import pdf_to_md as PM
import profiles as P
import textbook_index as TI

PDF_TO_MD = Path(__file__).resolve().parent / "pdf_to_md.py"
EMPTY_PAGE = 50          # characters: a page with fewer has no usable text layer
FIRST_PAGES = 8          # pages shown by 'check' for the title data


def settings():
    """(storage front matter, root folder)."""
    fm, _ = P.storage()
    for key in ("textbooks_dir", "textbooks_md_dir", "textbook_name"):
        if key not in fm:
            sys.exit(f"No {key} in data/config/storage.md")
    root = P.find_root(fm)
    if root is None:
        sys.exit("Root folder not found: see root_candidates in data/config/storage.md")
    return fm, root


def curriculum():
    return L.DATA / "curriculum"


GRADE = re.compile(r"(\d{1,2})(?:-(\d{1,2}))?")   # a grade (7) or the grades of one textbook (10-11)


def grade_spec(grade):
    """(first, last) grade of '7' or '10-11'; exits on anything else."""
    m = GRADE.fullmatch(str(grade).strip())
    if not m or (m[2] and int(m[2]) <= int(m[1])):
        sys.exit(f"Grade must be a number (7) or a range of grades of one textbook (10-11): {grade}")
    return int(m[1]), int(m[2] or m[1])


def grades(grade):
    lo, hi = grade_spec(grade)
    return set(range(lo, hi + 1))


def label(grade):
    """Folder and index label: '07', or '10-11'."""
    lo, hi = grade_spec(grade)
    return f"{lo:02d}" if lo == hi else f"{lo:02d}-{hi:02d}"


def title_grade(grade):
    """Grade in the book title: '7', or '10-11'."""
    lo, hi = grade_spec(grade)
    return str(lo) if lo == hi else f"{lo}-{hi}"


def index_path(grade):
    return curriculum() / f"textbook-grade-{label(grade)}.md"


def md_dir(fm, root, grade):
    return root / fm["textbooks_md_dir"].format(grade=label(grade))


def name_pattern(fm):
    """Regex of a book title made by textbook_name; group 'grade'."""
    parts = re.split(r"(\{\w+\})", fm["textbook_name"])
    out = ""
    for p in parts:
        if p == "{grade}":
            out += r"(?P<grade>\d{1,2}(?:-\d{1,2})?)"
        elif re.fullmatch(r"\{\w+\}", p):
            out += r".+?"
        else:
            out += re.escape(p)
    return re.compile(out)


def book_title(fm, grade, authors, publisher, year):
    return PM.nfc(fm["textbook_name"].format(grade=title_grade(grade), authors=authors.strip(), publisher=publisher.strip(), year=year))


def letters(text):
    """(Cyrillic letters, legacy Latin-1 letters) of a text; signs such as the multiplication sign are not letters."""
    cyr = sum(1 for c in text if 0x0400 <= ord(c) <= 0x04FF)
    legacy = sum(1 for c in text if 0xC0 <= ord(c) <= 0xFF and c.isalpha())
    return cyr, legacy


def pages_of(pdf, fix=False, pages_dir=None):
    return PM.load_pages(argparse.Namespace(pdf=str(pdf), pages_dir=pages_dir, fix_cp1251=fix))


# ---------- status ----------
def status():
    """[(grade label, pdf name or None, md sections or None, index sections or None, [problems])], extra PDFs.
    The label is '07' or, for a textbook of several grades, '10-11'."""
    fm, root = settings()
    pattern = name_pattern(fm)
    pdfs, odd = {}, []
    for p in sorted((root / fm["textbooks_dir"]).glob("*.pdf")):
        m = pattern.fullmatch(PM.nfc(p.stem))
        if m:
            pdfs.setdefault(label(m["grade"]), []).append(p)
        else:
            odd.append(p)
    md_parent = md_dir(fm, root, 1).parent
    prefix = Path(fm["textbooks_md_dir"]).name.split("{grade}")[0]
    mds = {d.name[len(prefix):]: d for d in md_parent.glob(prefix + "*") if d.is_dir() and GRADE.fullmatch(d.name[len(prefix):])}
    idxs = {p.stem[len("textbook-grade-"):]: p for p in curriculum().glob("textbook-grade-*.md") if GRADE.fullmatch(p.stem[len("textbook-grade-"):])}
    covered = {}
    for g in set(pdfs) | set(mds) | set(idxs):
        for n in grades(g):
            covered.setdefault(n, set()).add(g)
    rows = []
    for g in sorted(set(pdfs) | set(mds) | set(idxs), key=grade_spec):
        problems = [f"grade {n} also has the textbook {', '.join(sorted(o - {g}))}" for n in sorted(grades(g)) if len(covered[n]) > 1]
        books = pdfs.get(g, [])
        if len(books) > 1:
            problems.append("more than one PDF for the grade: " + ", ".join(b.name for b in books))
        book = PM.nfc(books[0].stem) if books else None
        if not books:
            problems.append("no PDF")
        md_n = idx_n = None
        if g in mds:
            sections = sorted(mds[g].glob("[st]*.md"))
            md_n = len(sections)
            md_book = TI.fm(sections[0].read_text(encoding="utf-8")).get("book") if sections else None
            if not sections:
                problems.append("Markdown folder has no sections")
            elif book and md_book != book:
                problems.append(f"Markdown 'book' is not the PDF name: {md_book}")
        else:
            problems.append("no Markdown")
        if g in idxs:
            ifm = L.frontmatter(idxs[g].read_text(encoding="utf-8"))
            idx_n = int(ifm.get("sections", 0) or 0)
            if book and PM.nfc(ifm.get("textbook", "")) != book:
                problems.append(f"index 'textbook' is not the PDF name: {ifm.get('textbook')}")
            if md_n is not None and idx_n != md_n:
                problems.append(f"index has {idx_n} sections, Markdown {md_n}: rebuild the index")
        else:
            problems.append("no index")
        rows.append((title_grade(g), books[0].name if books else None, md_n, idx_n, problems))
    return rows, odd


# ---------- check ----------
def check(pdf):
    raw = pages_of(pdf)
    cyr, legacy = letters("".join(raw))
    fixed = pages_of(pdf, fix=True) if legacy else raw
    after = letters("".join(fixed))[1]
    fix = legacy > 0 and after < legacy   # also a few legacy words inside normal text
    pages = fixed if fix else raw
    empty = [i + 1 for i, p in enumerate(pages) if len(p.strip()) < EMPTY_PAGE]
    lines = [ln.strip() for p in pages[:FIRST_PAGES] for ln in p.splitlines() if ln.strip()]
    return {"pages": len(pages), "cyrillic": cyr, "legacy": legacy, "fix_cp1251": fix, "legacy_after_fix": after if fix else None,
            "empty_pages": empty, "first_lines": lines}


# ---------- plan / run ----------
def convert(pdf, out, grade, options):
    cmd = [sys.executable, str(PDF_TO_MD), str(pdf), str(out), "--grade", label(grade)] + options
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit("pdf_to_md.py failed: " + (r.stderr or r.stdout).strip())
    return r.stdout.strip()


def sections_report(folder):
    """[(section, title, start, end, pdf start, legacy letters, chars)] and [problems]."""
    rows = []
    for f in sorted(Path(folder).glob("[st]*.md")):
        text = f.read_text(encoding="utf-8")
        d = TI.fm(text)
        body = text.split("\n---\n", 1)[-1]
        rows.append((d.get("section", ""), d.get("title", ""), int(d.get("page_start", 0)), int(d.get("page_end", 0)),
                     int(d.get("pdf_start", 0)), letters(body)[1], len(body.strip())))
    rows.sort(key=lambda r: (r[4], r[2]))
    problems = [] if rows else ["no sections found: try --scan-headings, or OCR (--pages-dir)"]
    for prev, cur in zip(rows, rows[1:]):
        if cur[2] > prev[3] + 1:
            problems.append(f"{prev[0]} -> {cur[0]}: pages {prev[3] + 1}-{cur[2] - 1} belong to no section")
        elif cur[2] <= prev[3] - 1:
            problems.append(f"{prev[0]} -> {cur[0]}: pages overlap ({cur[2]} <= {prev[3] - 1})")
    for r in rows:
        if r[2] > r[3]:
            problems.append(f"{r[0]}: pages {r[2]}-{r[3]} run backwards")
        if r[5]:
            problems.append(f"{r[0]}: {r[5]} legacy-encoded letters left: try --fix-cp1251")
        if r[6] < EMPTY_PAGE:
            problems.append(f"{r[0]}: almost no text")
    return rows, problems


def same(a, b):
    """Two paths of one file (names may differ in Unicode normal form on macOS)."""
    a, b = Path(a), Path(b)
    return a.exists() and b.exists() and a.samefile(b)


def in_place(pdf, fm, root, title):
    """True when the source is already the textbook's PDF in textbooks_dir under its name."""
    return same(pdf, root / fm["textbooks_dir"] / f"{title}.pdf")


def existing(fm, root, grade, title, source=None):
    """What is already there for a grade: [(kind, path)]; the source PDF itself (in place) does not count."""
    pattern = name_pattern(fm)
    found = []
    for p in sorted((root / fm["textbooks_dir"]).glob("*.pdf")):
        if source is not None and same(p, source):
            continue
        m = pattern.fullmatch(PM.nfc(p.stem))
        if (m and grades(m["grade"]) & grades(grade)) or PM.nfc(p.stem) == title:
            found.append(("pdf", p))
    folder = md_dir(fm, root, grade)
    if folder.is_dir() and any(folder.iterdir()):
        found.append(("markdown", folder))
    if index_path(grade).exists():
        found.append(("index", index_path(grade)))
    return found


def plan(pdf, grade, title, options):
    fm, root = settings()
    target = root / fm["textbooks_dir"] / f"{title}.pdf"
    with tempfile.TemporaryDirectory() as tmp:
        trial = Path(tmp) / f"{title}.pdf"
        shutil.copy(pdf, trial)
        log = convert(trial, Path(tmp) / "md", grade, options)
        rows, problems = sections_report(Path(tmp) / "md")
    return {"title": title, "pdf": target, "markdown": md_dir(fm, root, grade), "index": index_path(grade), "in_place": in_place(pdf, fm, root, title),
            "existing": existing(fm, root, grade, title, pdf), "convert": log, "sections": rows, "problems": problems}


def run(pdf, grade, title, options, replace=False, trash=None):
    fm, root = settings()
    there = existing(fm, root, grade, title, pdf)
    if there and not replace:
        sys.exit("Already there for grade %s (nothing done; --replace moves the old PDF and Markdown to the Trash):\n  %s"
                 % (title_grade(grade), "\n  ".join(f"{k}: {p}" for k, p in there)))
    for kind, path in there:
        if kind in ("pdf", "markdown"):
            moved = mriia_backup.to_trash(path, path.name, trash)   # a unique name in the Trash
            print(f"to Trash: {path} -> {moved}")
    target = root / fm["textbooks_dir"] / f"{title}.pdf"
    if in_place(pdf, fm, root, title):   # already in place under its name: only converted
        pass
    elif same(Path(pdf).parent, root / fm["textbooks_dir"]):   # in the folder under another name: renamed
        shutil.move(str(pdf), str(target))
        print(f"renamed: {Path(pdf).name} -> {target.name}")
    else:   # from elsewhere: copied, the source stays
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(pdf, target)
    folder = md_dir(fm, root, grade)
    log = convert(target, folder, grade, options)
    curriculum().mkdir(parents=True, exist_ok=True)
    _, n = TI.build(folder, curriculum())
    rows, problems = sections_report(folder)
    return {"pdf": target, "markdown": folder, "index": index_path(grade), "convert": log, "sections": rows, "problems": problems, "indexed": n}


# ---------- output ----------
def show_sections(rows, problems):
    for s, t, a, b, pdf, legacy, size in rows:
        print(f"  {s:<6} {a:>3}-{b:<3} pdf {pdf:<3} {t[:80]}")
    print(f"{len(rows)} sections")
    for p in problems:
        print("PROBLEM", p)


def options_of(a):
    out = []
    if a.fix_cp1251:
        out.append("--fix-cp1251")
    if a.scan_headings:
        out.append("--scan-headings")
    if a.pages_dir:
        out += ["--pages-dir", a.pages_dir]
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("status", "check", "plan", "run"))
    ap.add_argument("pdf", nargs="?")
    ap.add_argument("grade", nargs="?")   # 7, or 10-11 for one textbook of several grades
    ap.add_argument("--authors")
    ap.add_argument("--publisher")
    ap.add_argument("--year")
    ap.add_argument("--fix-cp1251", action="store_true")
    ap.add_argument("--scan-headings", action="store_true")
    ap.add_argument("--pages-dir")
    ap.add_argument("--replace", action="store_true")
    a = ap.parse_args()
    if a.command == "status":
        rows, odd = status()
        for g, pdf, md_n, idx_n, problems in rows:
            print(f"grade {g:>5}  pdf: {pdf or '-'}  markdown: {md_n if md_n is not None else '-'}  index: {idx_n if idx_n is not None else '-'}")
            for p in problems:
                print("  PROBLEM", p)
        for p in odd:
            print(f"PROBLEM name does not follow textbook_name (data/config/storage.md): {p.name}")
        return
    if not a.pdf or not Path(a.pdf).is_file():
        sys.exit("No PDF file: " + str(a.pdf))
    if a.command == "check":
        c = check(a.pdf)
        print(f"pages: {c['pages']}, Cyrillic letters: {c['cyrillic']}, legacy-encoded letters: {c['legacy']}")
        if c["fix_cp1251"]:
            print(f"legacy encoding: use --fix-cp1251 (letters left after the fix: {c['legacy_after_fix']})")
        if c["empty_pages"]:
            print(f"pages without a text layer ({len(c['empty_pages'])}): {c['empty_pages'][:20]}{' ...' if len(c['empty_pages']) > 20 else ''}")
        print(f"--- first {FIRST_PAGES} pages" + (" (with the fix)" if c["fix_cp1251"] else ""))
        print("\n".join(c["first_lines"]))
        return
    if a.grade is None or not (a.authors and a.publisher and a.year and re.fullmatch(r"\d{4}", a.year)):
        sys.exit("plan and run need <grade>, --authors, --publisher and --year (YYYY)")
    fm, _ = settings()
    title = book_title(fm, a.grade, a.authors, a.publisher, a.year)
    if a.command == "plan":
        p = plan(a.pdf, a.grade, title, options_of(a))
        print(f"title:    {p['title']}\nPDF:      {p['pdf']}\nMarkdown: {p['markdown']}\nindex:    {p['index']}")
        if p["in_place"]:
            print("PDF is already in place under this name: run converts it and writes the index")
        for kind, path in p["existing"]:
            print(f"ALREADY THERE {kind}: {path}")
        print(p["convert"])
        show_sections(p["sections"], p["problems"])
    else:
        r = run(a.pdf, a.grade, title, options_of(a), replace=a.replace)
        print(f"PDF:      {r['pdf']}\nMarkdown: {r['markdown']}\nindex:    {r['index']} ({r['indexed']} sections)")
        print(r["convert"])
        show_sections(r["sections"], r["problems"])
        print("Next: python3 scripts/validate.py")


if __name__ == "__main__":
    main()
