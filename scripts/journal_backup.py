#!/usr/bin/env python3
"""Copies of the grade and attendance table journal_<semester> (Google Sheet) in iCloud.

Usage:
  python3 scripts/journal_backup.py take <export.xlsx> [--title journal_<semester>]
  python3 scripts/journal_backup.py list

take   the .xlsx export of the table, downloaded by a skill through the Google Drive connector, is copied to
       journal_backup_dir under a name with the time. Nothing is ever overwritten or deleted; a table that is the same
       as in the newest copy (cell values, notes, links, formats) is not copied again: two exports of one
       table differ in bytes, so the files themselves are not compared.
       --title: the title of the table on Google Drive, its end is the semester
       (source_title of data/config/journal-source.md by default).
       Says which classes have fewer marks than in the newest copy, or no sheet at all: a sign that something was
       deleted from the table.
list   the copies of every semester.

Settings: journal_backup_dir, journal_backup_file in data/config/storage.md. The table holds student names and grades:
the copies stay in the iCloud root folder, and the output shows only classes and numbers of students and marks.
After take a dated copy of the records outside iCloud is made (scripts/backup_lessons.py).
"""
import hashlib
import re
import shutil
import sys
import warnings
from datetime import datetime
from pathlib import Path

import backup_lessons
import journal_fill as J
import lessons as L
import profiles as P
import publish_prep

STAMP = "%Y-%m-%d_%H%M%S"
SEMESTER = re.compile(r"\d{4}-\d{2}-s\d$")


def settings():
    """(root folder, storage front matter)."""
    fm, _ = P.storage()
    root = P.find_root(fm)
    if root is None:
        sys.exit("Root folder not found: see root_candidates in data/config/storage.md")
    return root, fm


def semester_of(title):
    m = SEMESTER.search(title.strip())
    if not m:
        sys.exit(f"The title '{title}' does not end with a semester (journal_2026-27-s1): which table is it? Use --title")
    return m[0]


def copies(root, fm, sem="*"):
    """Copies of a semester (of every semester by default), oldest first."""
    name = fm["journal_backup_file"].format(semester=sem, time="*")
    return sorted(root.glob(f"{fm['journal_backup_dir'].format(semester=sem)}/{name}"))


def cell_state(c):
    """What makes a cell the same in two exports: value or formula, note, link, format."""
    color = c.font.color.rgb if c.font.color else None
    link = (c.hyperlink.target or c.hyperlink.location) if c.hyperlink else None
    return (c.coordinate, c.value, c.comment.text if c.comment else None, link, c.fill.fill_type, c.fill.fgColor.rgb,
            c.font.b, c.font.i, c.font.strike, c.font.sz, color, c.number_format)


def count_marks(ws, fmt):
    """(students, filled cells of their rows; formulas are not marks) of a class sheet, down to end_marker."""
    num, name, first = (J.col_index(fmt[k]) for k in ("number_col", "name_col", "first_value_col"))
    end = J.norm_text(fmt["end_marker"])
    students = marks = 0
    for r in range(fmt["first_row"], ws.max_row + 1):
        who = str(ws.cell(r, name).value or "").strip()
        if J.norm_text(who).startswith(end):
            break
        if not who or ws.cell(r, num).value is None:
            continue
        students += 1
        values = (ws.cell(r, c).value for c in range(first, ws.max_column + 1))
        marks += sum(1 for v in values if v not in (None, "") and not str(v).startswith("="))
    return students, marks


def inspect(path, classes, fmt):
    """(fingerprint of the contents, {class: (students, marks)})."""
    from openpyxl import load_workbook
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        wb = load_workbook(path)
    h, found = hashlib.sha256(), {}
    for ws in wb.worksheets:
        h.update(repr((ws.title, sorted(map(str, ws.merged_cells.ranges)))).encode("utf-8"))
        for row in ws.iter_rows():
            for c in row:
                h.update(repr(cell_state(c)).encode("utf-8"))
        cls = J.norm_class(ws.title)
        if cls in classes:
            found[cls] = count_marks(ws, fmt)
    return h.hexdigest(), found


def take(src, title=None, now=None):
    """Copy the export unless nothing changed: {path (None if unchanged), newest (the copy before), classes, fewer, missing}."""
    root, fm = settings()
    fmt = J.load_format()
    sem = semester_of(title or fmt["source_title"])
    known = list(publish_prep.teacher_config()[0])
    try:
        state, found = inspect(src, known, fmt)
    except Exception as e:  # noqa: BLE001 - any reader error means a broken file
        sys.exit(f"{src} does not open as .xlsx ({type(e).__name__}): not copied")
    if not found:
        sys.exit(f"{src}: no sheet of a class from data/config/teacher.yaml: not the journal table? Not copied")
    before = copies(root, fm, sem)
    newest, old_state, old = before[-1] if before else None, None, {}
    if newest:
        try:
            old_state, old = inspect(newest, known, fmt)
        except Exception as e:  # noqa: BLE001
            print(f"WARNING {newest.name} cannot be read ({type(e).__name__})")
    out = {"path": None, "newest": newest, "classes": found, "missing": [c for c in known if c not in found],
           "fewer": [(c, old[c][1], found[c][1]) for c in known if c in old and c in found and found[c][1] < old[c][1]]}
    if state == old_state:
        return out
    name = fm["journal_backup_file"].format(semester=sem, time=(now or datetime.now()).strftime(STAMP))
    dest = root / fm["journal_backup_dir"].format(semester=sem) / name
    if dest.exists():
        sys.exit(f"{dest.name} already exists: not overwritten, run again")
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dest)
    out["path"] = dest
    return out


def text_take(r):
    lines = []
    if r["path"]:
        students, marks = (sum(v[i] for v in r["classes"].values()) for i in (0, 1))
        lines.append(f"copied: {r['path']} ({r['path'].stat().st_size // 1024} KB, {len(r['classes'])} classes, "
                     f"{students} students, {marks} marks)")
    else:
        lines.append(f"no changes since {r['newest'].name}: not copied")
    if r["missing"]:
        lines.append(f"WARNING no sheet for {', '.join(r['missing'])}")
    if r["fewer"]:
        lines.append(f"WARNING fewer marks than in {r['newest'].name}: " + ", ".join(f"{c} {a} -> {b}" for c, a, b in r["fewer"]))
    return "\n".join(lines)


def main():
    title, argv = L.take_option(sys.argv[1:], "--title")
    if argv == ["list"]:
        root, fm = settings()
        found = copies(root, fm)
        for p in found:
            print(f"{p.name}  {p.stat().st_size // 1024} KB")
        print(f"{len(found)} copies in {root / fm['journal_backup_dir'].split('{')[0]}")
    elif len(argv) == 2 and argv[0] == "take":
        src = Path(argv[1])
        if not src.is_file():
            sys.exit(f"{src}: no such file")
        result = take(src, title)
        print(text_take(result))
        if result["path"]:
            backup_lessons.after_work(only=["records"])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
