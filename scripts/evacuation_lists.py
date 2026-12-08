#!/usr/bin/env python3
"""Evacuation lists for air raid alerts: one A4 page per class to print, a PDF in the iCloud root folder.

Usage:
  python3 scripts/evacuation_lists.py status [--semester S] [--json]
  python3 scripts/evacuation_lists.py build [<class> ...] [--semester S] [--force] [--dry-run]

Students: the lists of the teacher's subgroups (scripts/students.py, storage.md students_dir / students_file).
Files: storage.md evacuation_dir / evacuation_file. Texts, columns, fonts and sizes: data/config/evacuation-lists.md.
A page: the title with the class, the subtitle (subject, subgroup - not the whole class), a short instruction in
small print, one table: the students of the subgroup, then empty rows for students of the other subgroup,
numbered on, after a note in small print that they are for the other subgroup (at least as many as the students, the subgroups being about halves of the class; one row height,
as many empty rows as fit), the teacher's full name, fields for the signature, date and time, the date it was made.

States: missing, current, outdated (students, subgroup, teacher or texts changed), extra (a PDF of a class that
is not in the lists: only reported, never removed). The file of all classes (storage.md evacuation_all_file): the
pages of every class in the order of the lists, to print them at once; made with pdfunite after the classes,
outdated when a class file is newer or the number of classes changed; incomplete while a class file is missing. build writes the missing and outdated files of the classes
asked (all by default; --force: also the current ones). Each page is made by LibreOffice from a flat ODF text
document and checked to be one page before it replaces the file. What a file was made from is kept as a
fingerprint in the PDF keywords (read with pdfinfo). Main lessons only. No language-specific literals.

Google Drive: build then copies the folder to the same path in the Google Drive copies folder (one way,
iCloud -> Drive, scripts/drive_sync.py rules: new and updated files are copied, a file changed on Drive is a
conflict and is not overwritten, nothing is removed on Drive). status shows the states of the Drive copies.
No Google Drive folder (another Mac, Cowork): nothing is copied; drive_sync.py copies them later.
"""
import datetime as dt
import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape

import drive_sync as D
import lessons as L
import profiles as P
import students as S

CONFIG = L.DATA / "config/evacuation-lists.md"
DEFAULTS = {"evacuation_dir": "students/evacuation/{semester}", "evacuation_file": "evacuation_{class}.pdf",
            "evacuation_all_file": "evacuation_all.pdf"}
REQUIRED = ("title", "subtitle", "instruction", "own_heading", "other_note", "columns", "column_mm",
            "teacher_label", "sign_labels", "made_line", "font", "page_margin_mm", "row_mm", "blank_rows_min")
LAYOUT = 3          # raise when the page layout in this script changes: every file becomes outdated
MARK = "ata-evacuation-"
PAGE_MM = (210, 297)
PT_MM = 25.4 / 72
SOFFICE_MAC = "/Applications/LibreOffice.app/Contents/MacOS/soffice"
# font sizes, pt
TITLE_PT, SUB_PT, NOTE_PT, HEAD_PT, NAME_PT, NUM_PT, FOOT_PT, MADE_PT = 15, 10, 8, 11, 11, 10, 11, 7.5
HEADER_ROW_MM, SIGN_ROW_MM, NOTE_ROW_MM = 5.5, 9, 4.5
TRY_TALLER = 1.05  # rows a bit taller than the estimate first; lower (then fewer empty ones) while the page overflows
STEP_MM = 0.2
BOLD, ITALIC, BG = ' fo:font-weight="bold"', ' fo:font-style="italic"', ' fo:background-color="{}"'


def tool(name, mac=None):
    return shutil.which(name) or next((p for p in (mac, f"/opt/homebrew/bin/{name}") if p and Path(p).exists()), None)


def config():
    if not CONFIG.exists():
        sys.exit(f"No {CONFIG}: create it from docs/FORMAT.md")
    fm = L.frontmatter(CONFIG.read_text(encoding="utf-8"))
    missing = [k for k in REQUIRED if k not in fm or fm[k] in ("", [])]
    if missing:
        sys.exit(f"{CONFIG}: no {', '.join(missing)}")
    for key in ("column_mm", "page_margin_mm", "row_mm"):
        fm[key] = [float(x) for x in fm[key]]
    fm["blank_rows_min"] = int(fm["blank_rows_min"])
    if len(fm["columns"]) != 4 or len(fm["column_mm"]) != 4:
        sys.exit(f"{CONFIG}: columns and column_mm must have 4 items (number, name, mark, note)")
    if len(fm["sign_labels"]) != 3:
        sys.exit(f"{CONFIG}: sign_labels must have 3 items (signature, date, time)")
    return fm


def places(sem, root):
    fm = P.storage()[0]
    cfg = {k: fm.get(k) or v for k, v in DEFAULTS.items()}
    folder = root / cfg["evacuation_dir"].format(semester=sem)
    pattern = re.compile("^" + re.escape(cfg["evacuation_file"]).replace(re.escape("{class}"), "(.+)") + "$")
    return folder, cfg["evacuation_file"], pattern, cfg["evacuation_all_file"]


def fingerprint(cls, info, cfg, teacher, subject):
    """What the page is made from (not the day it was made): a change of any of it makes the file outdated."""
    src = {"layout": LAYOUT, "class": cls, "group": info["group"], "students": info["students"],
           "teacher": teacher, "subject": subject, "config": {k: cfg[k] for k in REQUIRED}}
    return hashlib.sha256(json.dumps(src, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def pdf_info(path):
    """{"pages": n, "keywords": text} of a PDF (pdfinfo)."""
    pdfinfo = tool("pdfinfo")
    if not pdfinfo:
        sys.exit("pdfinfo is needed (brew install poppler)")
    r = subprocess.run([pdfinfo, str(path)], capture_output=True, text=True)
    out = {"pages": 0, "keywords": ""}
    for line in r.stdout.splitlines():
        key, _, value = line.partition(":")
        if key == "Pages":
            out["pages"] = int(value.strip() or 0)
        elif key == "Keywords":
            out["keywords"] = value.strip()
    return out


def made_from(path):
    m = re.search(re.escape(MARK) + r"([0-9a-f]{16})", pdf_info(path)["keywords"])
    return m[1] if m else None


def all_state(path, class_paths):
    """State of the file of all classes: incomplete (a class file is missing), missing, outdated, current."""
    path, files = Path(path), [Path(p) for p in class_paths]
    if not files or not all(f.exists() for f in files):
        return "incomplete"
    if not path.exists():
        return "missing"
    if path.stat().st_mtime < max(f.stat().st_mtime for f in files) or pdf_info(path)["pages"] != len(files):
        return "outdated"
    return "current"


def build_all(sv):
    """Join the class files into the file of all classes (pdfunite); its path."""
    pdfunite = tool("pdfunite")
    if not pdfunite:
        sys.exit("pdfunite is needed (brew install poppler)")
    out = Path(sv["all"]["path"])
    with tempfile.TemporaryDirectory() as tmp:
        joined = Path(tmp) / "all.pdf"
        r = subprocess.run([pdfunite, *[c["path"] for c in sv["classes"]], str(joined)], capture_output=True, text=True)
        if r.returncode != 0 or pdf_info(joined)["pages"] != len(sv["classes"]):
            sys.exit("pdfunite failed: " + r.stderr.strip())
        shutil.copy(joined, out)
    return out


def survey(sem=None, root=None):
    """The lists, the teacher and every class with its file, state and fingerprint."""
    root = root or S.root_folder()
    data = S.load(sem, root)
    cfg = config()
    fields = L.read_teacher()["fields"]
    teacher, subject = fields.get("teacher", ""), fields.get("subject", "")
    folder, name, pattern, all_name = places(data["semester"], root)
    items = []
    for cls, info in data["classes"].items():
        path = folder / name.format(**{"class": cls})
        fp = fingerprint(cls, info, cfg, teacher, subject)
        state = "missing" if not path.exists() else "current" if made_from(path) == fp else "outdated"
        items.append({"class": cls, "group": info["group"], "count": info["count"], "path": str(path),
                      "state": state, "fingerprint": fp})
    extra = []
    for p in sorted(folder.glob("*.pdf")) if folder.is_dir() else []:
        m = pattern.match(p.name)
        if m and p.name != all_name and S.norm_class(m[1]) not in data["classes"]:
            extra.append(str(p))
    every = {"path": str(folder / all_name)}
    every["state"] = all_state(every["path"], [c["path"] for c in items])
    return {"semester": data["semester"], "lists": data["path"], "root": str(root), "folder": str(folder), "classes": items,
            "all": every, "extra": extra, "errors": data["errors"], "warnings": data["warnings"],
            "data": data, "cfg": cfg, "teacher": teacher, "subject": subject}


def drive_plan(sv, drive=None):
    """(Drive copies folder or None, states of the files of the lists folder against their Drive copies)."""
    fm, _ = D.settings()
    drive = drive or D.find_drive(fm)
    if drive is None:
        return None, []
    return drive, D.plan_evacuation(sv["semester"], sv["root"], drive, fm.get("skip", [])) or []


def drive_report(drive, items, dry_run=False):
    """Print the Drive states; copy the new and updated files unless a dry run."""
    if drive is None:
        print("Google Drive folder not found (data/config/drive-copy.md): not copied; drive_sync.py copies them later")
        return
    if not dry_run:
        D.apply(items)
        fm, readme = D.settings()
        D.write_readme(drive, fm, readme)
    print(f"Google Drive: {D.summary(items) or 'nothing to copy'}{' (dry run)' if dry_run else ''}  {drive}")
    for i in items:
        if i["state"] in D.REPORT:
            print(f"  {i['state']}: {i['dst'].relative_to(drive)}")


# ---------- the page ----------
def fill(template, **values):
    return template.format(**values)


def lines_of(text, pt, width_mm):
    """A rough count of lines a text takes (average letter width - half the font size)."""
    return max(1, math.ceil(len(text) * pt * 0.5 * PT_MM / width_mm))


def line_mm(pt):
    return pt * PT_MM * 1.2


def clamp_row(cfg, h):
    low, high = cfg["row_mm"]
    return min(high, max(low, h))


def texts(cls, info, cfg, subject, today):
    values = {"class": cls, "group": info["group"], "count": info["count"], "subject": subject,
              "date": today.strftime("%d.%m.%Y")}
    return {k: fill(cfg[k], **values) for k in ("title", "subtitle", "instruction", "own_heading", "other_note",
                                                 "made_line")}


def layout(cls, info, cfg, subject, today):
    """(row height mm, empty rows): one row height for both tables; the subgroups are about halves of the class,
    so there are at least as many empty rows as students (more if they fit). Estimated heights of the rest."""
    width = PAGE_MM[0] - 2 * cfg["page_margin_mm"][1]
    t = texts(cls, info, cfg, subject, today)
    used = (lines_of(t["title"], TITLE_PT, width) * line_mm(TITLE_PT) + 1.5
            + lines_of(t["subtitle"], SUB_PT, width) * line_mm(SUB_PT) + 2
            + lines_of(t["instruction"], NOTE_PT, width) * line_mm(NOTE_PT) + 3
            + line_mm(HEAD_PT) + 2 + 1 + HEADER_ROW_MM + NOTE_ROW_MM
            + line_mm(FOOT_PT) + 3 + SIGN_ROW_MM + line_mm(MADE_PT) + 2)
    free = PAGE_MM[1] - 2 * cfg["page_margin_mm"][0] - used
    n = info["count"]
    h = clamp_row(cfg, free / (n + max(n, cfg["blank_rows_min"])))
    return h, max(n, cfg["blank_rows_min"], int((free - n * h) // h))


def x(s):
    return escape(str(s), {'"': "&quot;"})


def para(style, text):
    return f'<text:p text:style-name="{style}">{x(text)}</text:p>'


def table(name, cfg, rows):
    """A table of the four columns: a header row, then rows of (number, name, row style); the name may be empty.
    A row with the number None is a note across the table (its text in the name), in small print."""
    out = [f'<table:table table:name="{name}" table:style-name="T">']
    out += [f'<table:table-column table:style-name="C{i}"/>' for i in range(4)]
    out.append('<table:table-header-rows><table:table-row table:style-name="RH">')
    out += [f'<table:table-cell table:style-name="CH" office:value-type="string">{para("PH", c)}</table:table-cell>'
            for c in cfg["columns"]]
    out.append("</table:table-row></table:table-header-rows>")
    for num, name_, row_style in rows:
        out.append(f'<table:table-row table:style-name="{row_style}">')
        if num is None:
            out.append(f'<table:table-cell table:style-name="CB" table:number-columns-spanned="4" office:value-type="string">'
                       f'{para("PO", name_)}</table:table-cell>')
            out += ["<table:covered-table-cell/>"] * 3
            out.append("</table:table-row>")
            continue
        out.append(f'<table:table-cell table:style-name="CB" office:value-type="string">{para("PN", num)}</table:table-cell>')
        out.append(f'<table:table-cell table:style-name="CB" office:value-type="string">{para("PC", name_)}</table:table-cell>')
        out += ['<table:table-cell table:style-name="CB" office:value-type="string"><text:p text:style-name="PC"/></table:table-cell>'] * 2
        out.append("</table:table-row>")
    out.append("</table:table>")
    return "".join(out)


def page(cls, info, cfg, teacher, subject, today, blank, fp, row_h):
    """The flat ODF text document of one class."""
    t = texts(cls, info, cfg, subject, today)
    top, side = cfg["page_margin_mm"]
    width = PAGE_MM[0] - 2 * side
    sign = cfg["sign_labels"]
    font = x(cfg["font"])
    cols = "".join(f'<style:style style:name="C{i}" style:family="table-column"><style:table-column-properties '
                   f'style:column-width="{w}mm"/></style:style>' for i, w in enumerate(cfg["column_mm"]))
    sign_w = [16, 52, 13, 42, 11, width - 16 - 52 - 13 - 42 - 11]
    sign_cols = "".join(f'<style:style style:name="SC{i}" style:family="table-column"><style:table-column-properties '
                        f'style:column-width="{w}mm"/></style:style>' for i, w in enumerate(sign_w))

    def pstyle(name, pt, bold=False, align="start", color="#000000", before=0, after=0, italic=False):
        return (f'<style:style style:name="{name}" style:family="paragraph"><style:paragraph-properties '
                f'fo:text-align="{align}" fo:margin-top="{before}mm" fo:margin-bottom="{after}mm"/>'
                f'<style:text-properties style:font-name="F" fo:font-size="{pt}pt" fo:color="{color}"'
                f'{BOLD if bold else ""}{ITALIC if italic else ""}/></style:style>')

    def row(name, mm):
        return (f'<style:style style:name="{name}" style:family="table-row"><style:table-row-properties '
                f'style:row-height="{mm:.2f}mm" style:use-optimal-row-height="false"/></style:style>')

    def cell(name, borders, bg=None, valign="middle"):
        b = " ".join(f'fo:border-{side_}="{"0.5pt solid #000000" if side_ in borders else "none"}"'
                     for side_ in ("top", "bottom", "left", "right"))
        return (f'<style:style style:name="{name}" style:family="table-cell"><style:table-cell-properties {b} '
                f'fo:padding-left="1.2mm" fo:padding-right="1.2mm" fo:padding-top="0mm" fo:padding-bottom="0.3mm" '
                f'style:vertical-align="{valign}"{BG.format(bg) if bg else ""}/>'
                f'</style:style>')

    styles = "".join([
        f'<style:page-layout style:name="PM"><style:page-layout-properties fo:page-width="{PAGE_MM[0]}mm" '
        f'fo:page-height="{PAGE_MM[1]}mm" style:print-orientation="portrait" fo:margin-top="{top}mm" '
        f'fo:margin-bottom="{top}mm" fo:margin-left="{side}mm" fo:margin-right="{side}mm"/></style:page-layout>',
        pstyle("PT", TITLE_PT, bold=True, align="center", after=1.5),
        pstyle("PS", SUB_PT, align="center", color="#333333", after=2),
        pstyle("PI", NOTE_PT, color="#444444", italic=True, after=3),
        pstyle("PO", NOTE_PT, color="#555555", italic=True),
        pstyle("PH2", HEAD_PT, bold=True, before=2, after=1),
        pstyle("PH", NUM_PT, bold=True, align="center"),
        pstyle("PN", NUM_PT, align="center"),
        pstyle("PC", NAME_PT),
        pstyle("PF", FOOT_PT, before=3),
        pstyle("PL", FOOT_PT),
        pstyle("PM", MADE_PT, color="#666666", before=2),
        f'<style:style style:name="T" style:family="table"><style:table-properties style:width="{width}mm" '
        f'table:align="left"/></style:style>',
        cols, sign_cols,
        row("RH", HEADER_ROW_MM), row("RO", row_h), row("RB", row_h), row("RN", NOTE_ROW_MM), row("RS", SIGN_ROW_MM),
        cell("CH", ("top", "bottom", "left", "right"), bg="#E6E6E6"),
        cell("CB", ("top", "bottom", "left", "right")),
        cell("SL", (), valign="bottom"),
        cell("SB", ("bottom",), valign="bottom"),
        '<style:style style:name="TS" style:family="table"><style:table-properties '
        f'style:width="{width}mm" table:align="left"/></style:style>',
    ])
    sign_row = "".join(
        f'<table:table-cell table:style-name="SL" office:value-type="string">{para("PL", label + ":")}</table:table-cell>'
        f'<table:table-cell table:style-name="SB" office:value-type="string"><text:p text:style-name="PL"/></table:table-cell>'
        for label in sign)
    body = "".join([
        para("PT", t["title"]), para("PS", t["subtitle"]), para("PI", t["instruction"]),
        para("PH2", t["own_heading"]),
        # one table: the subgroup, then empty rows for the other subgroup, numbered on
        table("list", cfg, [(i, n, "RO") for i, n in enumerate(info["students"], 1)]
              + [(None, t["other_note"], "RN")]
              + [(i, "", "RB") for i in range(info["count"] + 1, info["count"] + blank + 1)]),
        f'<text:p text:style-name="PF">{x(cfg["teacher_label"])} <text:span text:style-name="B">{x(teacher)}</text:span></text:p>',
        '<table:table table:name="sign" table:style-name="TS">',
        "".join(f'<table:table-column table:style-name="SC{i}"/>' for i in range(6)),
        f'<table:table-row table:style-name="RS">{sign_row}</table:table-row></table:table>',
        para("PM", t["made_line"]),
    ])
    ns = ('xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
          'xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0" '
          'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" '
          'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
          'xmlns:fo="urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0" '
          'xmlns:svg="urn:oasis:names:tc:opendocument:xmlns:svg-compatible:1.0" '
          'xmlns:meta="urn:oasis:names:tc:opendocument:xmlns:meta:1.0" '
          'xmlns:dc="http://purl.org/dc/elements/1.1/"')
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<office:document {ns} office:version="1.3" '
            f'office:mimetype="application/vnd.oasis.opendocument.text">'
            f'<office:meta><dc:title>{x(t["title"])}</dc:title><meta:keyword>{MARK}{fp}</meta:keyword></office:meta>'
            f'<office:font-face-decls><style:font-face style:name="F" svg:font-family="{font}" '
            f'style:font-family-generic="swiss"/></office:font-face-decls>'
            f'<office:styles><style:default-style style:family="paragraph"><style:text-properties style:font-name="F" '
            f'fo:language="uk" fo:country="UA"/></style:default-style></office:styles>'
            f'<office:automatic-styles>{styles}<style:style style:name="B" style:family="text"><style:text-properties '
            f'fo:font-weight="bold"/></style:style></office:automatic-styles>'
            f'<office:master-styles><style:master-page style:name="Standard" style:page-layout-name="PM"/>'
            f'</office:master-styles><office:body><office:text>{body}</office:text></office:body></office:document>')


def convert(sources, tmp):
    """PDFs of the flat ODF documents (one LibreOffice run for all)."""
    soffice = tool("soffice", SOFFICE_MAC)
    if not soffice:
        sys.exit("LibreOffice (soffice) is needed")
    subprocess.run([soffice, f"-env:UserInstallation=file://{tmp}/lo", "--headless", "--convert-to", "pdf",
                    "--outdir", str(tmp), *map(str, sources)], capture_output=True, timeout=600)
    return {src: src.with_suffix(".pdf") for src in sources}


def build(sv, classes=None, force=False, today=None):
    """Write the missing and outdated files (every one with force) of the classes; return [(class, action)]."""
    today = today or dt.date.today()
    data, cfg = sv["data"], sv["cfg"]
    todo = [c for c in sv["classes"] if (not classes or c["class"] in classes) and (force or c["state"] != "current")]
    done = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        size = {}
        for c in todo:
            h, blank = layout(c["class"], data["classes"][c["class"]], cfg, sv["subject"], today)
            size[c["class"]] = [clamp_row(cfg, h * TRY_TALLER), blank]
        left = list(todo)
        while left:
            sources = {}
            for n, c in enumerate(left):
                src = tmp / f"c{n}.fodt"
                h, blank = size[c["class"]]
                src.write_text(page(c["class"], data["classes"][c["class"]], cfg, sv["teacher"], sv["subject"], today,
                                    blank, c["fingerprint"], h), encoding="utf-8")
                sources[src] = c
            pdfs = convert(list(sources), tmp)
            again = []
            for src, c in sources.items():
                pdf = pdfs[src]
                if not pdf.exists():
                    sys.exit(f"LibreOffice could not make the page of {c['class']}")
                pages = pdf_info(pdf)["pages"]
                h, blank = size[c["class"]]
                if pages == 1:
                    out = Path(c["path"])
                    out.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy(pdf, out)
                    done.append((c["class"], c["state"], blank, round(h, 1)))
                elif h > cfg["row_mm"][0]:
                    size[c["class"]][0] = max(cfg["row_mm"][0], h - STEP_MM)   # lower rows first: keep the empty rows
                    again.append(c)
                elif blank > cfg["blank_rows_min"]:
                    size[c["class"]][1] = blank - 1
                    again.append(c)
                else:
                    sys.exit(f"{c['class']}: {pages} pages even with {cfg['blank_rows_min']} empty rows of "
                             f"{cfg['row_mm'][0]} mm: lower row_mm or blank_rows_min in {CONFIG}")
                pdf.unlink()
            left = again
    return done


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    flags = {f for f in ("--json", "--force", "--dry-run") if f in argv}
    argv = [a for a in argv if a not in flags]
    sem, argv = L.take_option(argv, "--semester")
    if L.TRACK:
        sys.exit("Evacuation lists are made for the main lessons only (unset ATA_TRACK)")
    if not argv or argv[0] not in ("status", "build") or (argv[0] == "status" and len(argv) > 1):
        print(__doc__)
        return 1
    sv = survey(sem)
    for e in sv["errors"]:
        print(f"ERROR {e}", file=sys.stderr)
    for w in sv["warnings"]:
        print(f"WARNING {w}", file=sys.stderr)
    if sv["errors"]:
        print(f"Fix the student lists first: {sv['lists']}", file=sys.stderr)
        return 2
    if argv[0] == "status":
        if "--json" in flags:
            print(json.dumps({k: sv[k] for k in ("semester", "lists", "folder", "classes", "extra", "warnings")},
                             ensure_ascii=False, indent=1))
        else:
            print(f"{sv['folder']}")
            for c in sv["classes"]:
                print(f"  {c['class']:5} subgroup {c['group']}  {c['count']:2} students  {c['state']}")
            print(f"  all classes  {sv['all']['state']}  {Path(sv['all']['path']).name}")
            for p in sv["extra"]:
                print(f"  extra (not in the lists, not removed): {Path(p).name}")
            drive_report(*drive_plan(sv), dry_run=True)
        return 0
    wanted = [S.norm_class(a) for a in argv[1:]]
    unknown = [c for c in wanted if c not in sv["data"]["classes"]]
    if unknown:
        sys.exit(f"Not in the student lists: {', '.join(unknown)}")
    todo = [c for c in sv["classes"] if (not wanted or c["class"] in wanted)]
    if "--dry-run" in flags:
        for c in todo:
            act = "write" if "--force" in flags or c["state"] != "current" else "keep"
            print(f"  {c['class']:5} {c['state']:8} -> {act}  {Path(c['path']).name}")
        act = "keep" if sv["all"]["state"] == "current" and "--force" not in flags and \
            not any(c["state"] != "current" for c in todo) else "write"
        print(f"  all classes {sv['all']['state']} -> {act}  {Path(sv['all']['path']).name}")
        drive_report(*drive_plan(sv), dry_run=True)
        return 0
    done = build(sv, wanted, "--force" in flags)
    written = {d[0]: d for d in done}
    print(f"{sv['folder']}")
    for c in todo:
        if c["class"] in written:
            _, state, blank, h = written[c["class"]]
            print(f"  {c['class']:5} {'new' if state == 'missing' else 'updated'}: {c['count']} students, "
                  f"{blank} empty rows, rows {h} mm  {Path(c['path']).name}")
        else:
            print(f"  {c['class']:5} unchanged  {Path(c['path']).name}")
    state = all_state(sv["all"]["path"], [c["path"] for c in sv["classes"]])
    if state == "incomplete":
        print("  all classes: not made, a class file is missing (build without classes)")
    elif state != "current" or written or "--force" in flags:
        build_all(sv)
        print(f"  all classes {'new' if state == 'missing' else 'updated'}: {len(sv['classes'])} pages  "
              f"{Path(sv['all']['path']).name}")
    else:
        print(f"  all classes unchanged  {Path(sv['all']['path']).name}")
    for p in sv["extra"]:
        print(f"  extra (not in the lists, not removed): {Path(p).name}")
    drive_report(*drive_plan(sv))
    return 0


if __name__ == "__main__":
    sys.exit(main())
