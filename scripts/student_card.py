#!/usr/bin/env python3
"""A card of one student with the annual grades of a school year: a .docx in the iCloud root folder.

Usage:
  python3 scripts/student_card.py <name> [--class <class>] [--year YYYY-YY] [--no-absences] [--dry-run]

The student: scripts/annual_grades.py (the annual grades file of the year, the newest by default), found by
name; several students match - add --class (the class of that year). The card: the title with the school
year, the student, the class of that year and now, a table subject | annual grade | teacher (levels of
grades 3-4 explained under it), then the absences and remarks of absences_period (not with --no-absences),
the date it was made. Texts, columns and sizes: data/config/student-card.md. File: storage.md
student_cards_dir / student_card_file; written again on every run. Made by LibreOffice from a flat ODF text
document. Output: JSON. Set ATA_LIB to override the root folder.
"""
import datetime as dt
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape

import annual_grades as A
import class_supervisors as C
import evacuation_lists as E
import lessons as L
import profiles as P

CONFIG = L.DATA / "config" / "student-card.md"
DEFAULTS = {"student_cards_dir": "grades/cards/{school_year}", "student_card_file": "card_{class}_{name}.docx"}
TITLE_PT, TEXT_PT, SMALL_PT = 15, 11, 9


def settings():
    fm = P.storage()[0]
    return {k: fm.get(k) or v for k, v in DEFAULTS.items()}


def config():
    if not CONFIG.exists():
        sys.exit(f"No {CONFIG}: create it from docs/FORMAT.md")
    return L.frontmatter(CONFIG.read_text(encoding="utf-8"))


def fill(template, **values):
    out = str(template)
    for k, v in values.items():
        out = out.replace("{" + k + "}", str(v))
    return out


def years_text(school_year):
    """'2025-26' -> '2025/2026'."""
    start = int(school_year[:4])
    return f"{start}/{start + 1}"


def file_name(cfg, student):
    name = "_".join(student["name"].replace("'", "").split())
    return fill(cfg["student_card_file"], **{"class": student["class"], "name": name})


def x(s):
    return escape(str(s), {'"': "&quot;"})


def para(style, text):
    return f'<text:p text:style-name="{style}">{x(text)}</text:p>'


def grade_text(value, info, card):
    if info.get("not_assessed") and C.norm_text(value) == C.norm_text(info["not_assessed"]):
        return card["not_assessed_text"]
    return value


def rows_of(student, info, card):
    """(subject, grade, teacher) rows: subjects with a grade, then those taught without one."""
    out = []
    subjects = list(student["grades"]) + [s for s in student["no_grade"] if s not in student["grades"]]
    for subj in subjects:
        teacher = student["teachers"].get(subj, "")
        group = student["groups"].get(subj, "")
        if group.isdigit():
            teacher = f"{teacher}, {fill(card['group_text'], group=group)}" if teacher else teacher
        value = student["grades"].get(subj)
        out.append((subj, grade_text(value, info, card) if value else card["no_grade_text"], teacher))
    return out


def texts(student, info, card, today, absences=True):
    years = years_text(info["school_year"])
    levels = ", ".join(f"{k} \u2014 {v}" for k, v in (info.get("levels") or {}).items())
    out = {"title": fill(card["title"], years=years),
           "student": (card["student_label"], student["name"]),
           "class": (fill(card["class_label"], years=years), student["class"]),
           "now": (card["class_now_label"], card["graduated_text"] if student.get("graduated")
                   else (student.get("class_now") or "")),
           "rows": rows_of(student, info, card),
           "levels_note": fill(card["levels_note"], levels=levels) if student["levels"] else None,
           "made": fill(card["made_line"], date=today.strftime("%d.%m.%Y"), years=years),
           "absences": None}
    a = student.get("absences")
    if absences and a:
        values = [a["missed"], a["unexcused"], a["ill"], a["excused"], a["remarks"]]
        out["absences"] = {"title": fill(card["absences_title"], period=info.get("absences_period") or ""),
                           "rows": list(zip(card["absences_labels"], values)),
                           "by_subject": (card["by_subject_label"], a["by_subject"]) if a["by_subject"] else None}
    return out


def document(t, card):
    widths = [float(w) for w in card["column_mm"]]
    top, side = (float(v) for v in card["page_margin_mm"])
    font = x(card["font"])

    def cell(style, text, p="PC"):
        return f'<table:table-cell table:style-name="{style}" office:value-type="string">{para(p, text)}</table:table-cell>'

    def label_line(pair, style="PL"):
        return (f'<text:p text:style-name="{style}">{x(pair[0])} '
                f'<text:span text:style-name="B">{x(pair[1])}</text:span></text:p>')

    grades = [f'<table:table table:name="grades" table:style-name="T">']
    grades += [f'<table:table-column table:style-name="C{i}"/>' for i in range(len(widths))]
    grades.append('<table:table-header-rows><table:table-row>')
    grades += [cell("CH", c, "PH") for c in card["columns"]]
    grades.append("</table:table-row></table:table-header-rows>")
    for subj, value, teacher in t["rows"]:
        grades.append("<table:table-row>" + cell("CB", subj) + cell("CB", value, "PV") + cell("CB", teacher)
                      + "</table:table-row>")
    grades.append("</table:table>")
    body = [para("PT", t["title"]), label_line(t["student"]), label_line(t["class"])]
    if t["now"][1]:
        body.append(label_line(t["now"]))
    body.append("".join(grades))
    if t["levels_note"]:
        body.append(para("PS", t["levels_note"]))
    if t["absences"]:
        ab = t["absences"]
        body.append(para("PH2", ab["title"]))
        body.append('<table:table table:name="absences" table:style-name="TA">'
                    '<table:table-column table:style-name="A0"/><table:table-column table:style-name="A1"/>'
                    + "".join("<table:table-row>" + cell("CB", label) + cell("CB", value, "PV") + "</table:table-row>"
                              for label, value in ab["rows"]) + "</table:table>")
        if ab["by_subject"]:
            body.append(label_line(ab["by_subject"], "PB"))
    body.append(para("PM", t["made"]))
    styles = "".join(
        f'<style:style style:name="C{i}" style:family="table-column"><style:table-column-properties '
        f'style:column-width="{w}mm"/></style:style>' for i, w in enumerate(widths))
    border = '0.5pt solid #000000'
    styles += (
        f'<style:style style:name="T" style:family="table"><style:table-properties style:width="{sum(widths)}mm" '
        f'table:align="left" fo:margin-top="3mm" fo:margin-bottom="2mm"/></style:style>'
        f'<style:style style:name="TA" style:family="table"><style:table-properties style:width="110mm" '
        f'table:align="left"/></style:style>'
        f'<style:style style:name="A0" style:family="table-column"><style:table-column-properties '
        f'style:column-width="80mm"/></style:style>'
        f'<style:style style:name="A1" style:family="table-column"><style:table-column-properties '
        f'style:column-width="30mm"/></style:style>'
        f'<style:style style:name="CH" style:family="table-cell"><style:table-cell-properties fo:border="{border}" '
        f'fo:padding="1.2mm" fo:background-color="#e8e8e8"/></style:style>'
        f'<style:style style:name="CB" style:family="table-cell"><style:table-cell-properties fo:border="{border}" '
        f'fo:padding="1.2mm"/></style:style>')
    pstyles = [("PT", TITLE_PT, True, "0mm", "4mm"), ("PL", TEXT_PT, False, "0mm", "1mm"),
               ("PH", TEXT_PT, True, "0mm", "0mm"), ("PC", TEXT_PT, False, "0mm", "0mm"),
               ("PV", TEXT_PT, True, "0mm", "0mm"), ("PS", SMALL_PT, False, "1.5mm", "2mm"),
               ("PB", TEXT_PT, False, "2mm", "0mm"),
               ("PH2", TEXT_PT + 1, True, "5mm", "2mm"), ("PM", SMALL_PT, False, "6mm", "0mm")]
    for name, pt, bold, before, after in pstyles:
        styles += (f'<style:style style:name="{name}" style:family="paragraph"><style:paragraph-properties '
                   f'fo:margin-top="{before}" fo:margin-bottom="{after}"/><style:text-properties fo:font-size="{pt}pt"'
                   f'{E.BOLD if bold else ""}{E.ITALIC if name == "PM" else ""}/></style:style>')
    styles += (f'<style:page-layout style:name="PM1"><style:page-layout-properties fo:page-width="210mm" '
               f'fo:page-height="297mm" fo:margin-top="{top}mm" fo:margin-bottom="{top}mm" fo:margin-left="{side}mm" '
               f'fo:margin-right="{side}mm"/></style:page-layout>')
    ns = ('xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
          'xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0" '
          'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" '
          'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
          'xmlns:fo="urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0" '
          'xmlns:svg="urn:oasis:names:tc:opendocument:xmlns:svg-compatible:1.0" '
          'xmlns:dc="http://purl.org/dc/elements/1.1/"')
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<office:document {ns} office:version="1.3" '
            f'office:mimetype="application/vnd.oasis.opendocument.text">'
            f'<office:meta><dc:title>{x(t["title"])}</dc:title></office:meta>'
            f'<office:font-face-decls><style:font-face style:name="F" svg:font-family="{font}" '
            f'style:font-family-generic="swiss"/></office:font-face-decls>'
            f'<office:styles><style:default-style style:family="paragraph"><style:text-properties style:font-name="F" '
            f'fo:language="uk" fo:country="UA"/></style:default-style></office:styles>'
            f'<office:automatic-styles>{styles}<style:style style:name="B" style:family="text"><style:text-properties '
            f'fo:font-weight="bold"/></style:style></office:automatic-styles>'
            f'<office:master-styles><style:master-page style:name="Standard" style:page-layout-name="PM1"/>'
            f'</office:master-styles><office:body><office:text>{"".join(body)}</office:text></office:body>'
            f'</office:document>')


def to_docx(fodt_text, dest):
    """Write the .docx made by LibreOffice from the flat ODF text to dest."""
    soffice = E.tool("soffice", E.SOFFICE_MAC)
    if not soffice:
        sys.exit("LibreOffice (soffice) is needed")
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "card.fodt"
        src.write_text(fodt_text, encoding="utf-8")
        subprocess.run([soffice, f"-env:UserInstallation=file://{tmp}/lo", "--headless", "--convert-to",
                        "docx:MS Word 2007 XML", "--outdir", tmp, str(src)], capture_output=True, timeout=300)
        made = src.with_suffix(".docx")
        if not made.exists():
            sys.exit("LibreOffice did not make the .docx")
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(made), dest)


def pick(name, cls=None, year=None):
    """(the year info, the student) or exit with the matches when there is not exactly one."""
    out = A.run("student", name, year)
    found = [m for m in out["matches"] if not cls or m["class"] == A.S.norm_class(cls)]
    if len(found) != 1:
        print(json.dumps({"written": False, "query": name, "class": cls, "school_year": out["school_year"],
                          "matches": [{"name": m["name"], "class": m["class"]} for m in found or out["matches"]],
                          "error": "no such student" if not found else "several students match: add --class"},
                         ensure_ascii=False, indent=1))
        sys.exit(1)
    return out, found[0]


def run(name, cls=None, year=None, absences=True, dry_run=False, today=None):
    info, student = pick(name, cls, year)
    cfg, card = settings(), config()
    root = P.find_root()
    folder = root / fill(cfg["student_cards_dir"], school_year=info["school_year"])
    dest = folder / file_name(cfg, student)
    t = texts(student, info, card, today or dt.date.today(), absences)
    out = {"name": student["name"], "class": student["class"], "school_year": info["school_year"],
           "file": str(dest.relative_to(root)), "existed": dest.exists(), "rows": len(t["rows"]),
           "absences": bool(t["absences"]), "written": False}
    if not dry_run:
        to_docx(document(t, card), dest)
        out["written"] = True
    return out


def main(argv):
    year, argv = L.take_option(argv, "--year")
    cls, argv = L.take_option(argv, "--class")
    absences = "--no-absences" not in argv
    dry_run = "--dry-run" in argv
    argv = [a for a in argv if a not in ("--no-absences", "--dry-run")]
    if not argv:
        sys.exit(__doc__)
    print(json.dumps(run(" ".join(argv), cls, year, absences, dry_run), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
