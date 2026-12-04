#!/usr/bin/env python3
"""Class supervisors of the school: who leads a class, and which class a person leads.

The lists hold staff names, so they live in the iCloud root folder only (staff_dir), never
in the repository:
  staff_dir/class_supervisors_file - one file per school year: the first table is
      class | supervisor | flag column | room | class a year before (by position, titles in
      'columns' of the front matter); a later table - supervisors of the year before with
      no class after the move (name | room | note). Front matter: school_year, as_of,
      verified (false - moved from the year before, may be partly out of date), unknown
      (the cell value of a supervisor nobody knows yet). Footnotes: lines that start with
      a superscript digit, the same digit put after a cell value.
  staff_dir/staff_file - snapshots of the staff list (as_of in the front matter):
      no | surname | first name | patronymic | subjects | phone (optional). A phone cell is the
      number, maybe with a note in brackets (a probable match: check it). Tables whose first
      cell is not a number (phones of nobody in particular) are skipped. The newest one is used.

Usage:
  python3 scripts/class_supervisors.py class <class> [--year YYYY-YY]   # 9-B, 9b, 9 - all of grade 9
  python3 scripts/class_supervisors.py person <name> [--year YYYY-YY]   # surname, initials or full name
  python3 scripts/class_supervisors.py list [--year YYYY-YY]

Output: JSON. Default year: the school year of today's semester; when its file is missing,
the latest earlier one (fallback: true). Set ATA_LIB to override the root folder.
"""
import json
import re
import sys
from pathlib import Path

import lessons as L
import profiles as P

SUPERSCRIPTS = "\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079"
APOSTROPHES = "\u2019\u02bc`\u00b4"
LATIN_LOOKALIKES = {"A": "\u0410", "B": "\u0412", "C": "\u0421", "E": "\u0415"}
DEFAULTS = {"staff_dir": "staff", "class_supervisors_file": "class-supervisors_{school_year}.md",
            "staff_file": "staff_{date}.md"}


def settings():
    fm = P.storage()[0]
    return {k: fm.get(k) or v for k, v in DEFAULTS.items()}


def pattern_re(template, name):
    """Regex for a file name template with one placeholder {name}; group 1 - its value."""
    head, tail = template.split("{" + name + "}")
    return re.compile("^" + re.escape(head) + r"(.+)" + re.escape(tail) + "$")


def tables(text):
    """Every markdown table: list of data rows (header and separator skipped)."""
    out, rows, header_next = [], None, True
    for line in text.splitlines():
        if not line.startswith("|"):
            if rows is not None:
                out.append(rows)
            rows, header_next = None, True
            continue
        if re.match(r"^\|\s*:?-", line):
            continue
        if header_next:
            header_next, rows = False, []
            continue
        rows.append([c.strip() for c in line.strip().strip("|").split("|")])
    if rows is not None:
        out.append(rows)
    return out


def footnotes(text):
    """Superscript digit -> footnote text."""
    out = {}
    for line in text.splitlines():
        m = re.match(r"^([" + SUPERSCRIPTS + r"])\s+(.+)$", line.strip())
        if m:
            out[m[1]] = m[2].strip()
    return out


def split_marks(value):
    """(value without footnote marks, [marks])."""
    marks = [ch for ch in value if ch in SUPERSCRIPTS]
    return "".join(ch for ch in value if ch not in SUPERSCRIPTS).strip(), marks


def norm_text(s):
    for ch in APOSTROPHES:
        s = s.replace(ch, "'")
    return s.casefold()


def name_tokens(s):
    return [t for t in re.split(r"[\s.]+", norm_text(split_marks(s)[0])) if t]


def name_matches(query, name):
    """Every query word is the start of a different word of the name (initials work)."""
    left = name_tokens(name)
    for q in name_tokens(query):
        hit = next((i for i, t in enumerate(left) if t.startswith(q)), None)
        if hit is None:
            return False
        left.pop(hit)
    return bool(name_tokens(query))


def parse_class(s):
    """(grade, letter or None) of '9-B', '9b', '9 B', '9'."""
    m = re.match(r"^\s*(\d{1,2})\s*[-\u2013]?\s*(\S?)", s)
    if not m:
        sys.exit(f"Not a class: {s}")
    letter = m[2].upper() or None
    return int(m[1]), LATIN_LOOKALIKES.get(letter, letter)


def school_year(sem=None):
    return (sem or L.semester_for())[:7]


def find_files(root, cfg):
    """{school year: path} of the class supervisor lists and the newest staff snapshot (or None)."""
    folder = root / cfg["staff_dir"]
    years_re = pattern_re(cfg["class_supervisors_file"], "school_year")
    staff_re = pattern_re(cfg["staff_file"], "date")
    years, staff = {}, []
    for p in sorted(folder.glob("*.md")) if folder.is_dir() else []:
        if years_re.match(p.name):
            years[years_re.match(p.name)[1]] = p
        elif staff_re.match(p.name):
            staff.append((staff_re.match(p.name)[1], p))
    return years, (max(staff)[1] if staff else None)


def phone_cell(cell):
    """(phone, note) of a phone cell '+380... (note)'; None for what is missing."""
    m = re.match(r"^([^(]*?)\s*(?:\((.*)\))?$", cell.strip())
    return (m[1].strip() or None, (m[2] or "").strip() or None) if m else (cell.strip() or None, None)


def load_staff(path):
    if not path:
        return {}, []
    text = path.read_text(encoding="utf-8")
    people = []
    for rows in tables(text):
        for r in rows:
            if len(r) >= 5 and r[0].isdigit():
                phone, note = phone_cell(r[5]) if len(r) >= 6 else (None, None)
                people.append({"name": " ".join(r[1:4]), "subjects": r[4], "phone": phone, "phone_note": note})
    return L.frontmatter(text), people


def load_list(path):
    text = path.read_text(encoding="utf-8")
    fm = L.frontmatter(text)
    notes = footnotes(text)
    found = tables(text)
    unknown = norm_text(str(fm.get("unknown", "")))
    flag = (fm.get("columns") or [None, None, ""])[2] if isinstance(fm.get("columns"), list) else ""

    def entry(r):
        name, marks = split_marks(r[1])
        cls, cmarks = split_marks(r[0])
        m = re.match(r"^(\d{1,2})-(.+)$", cls)
        return {"class": cls, "grade": int(m[1]) if m else None,
                "letter": m[2] if m and len(m[2]) == 1 else None,
                "supervisor": name, "known": bool(name) and norm_text(name) != unknown,
                "flag": bool(r[2]) if len(r) > 2 else False, "room": r[3] if len(r) > 3 else "",
                "previous_class": r[4] if len(r) > 4 else "",
                "notes": [notes.get(k, k) for k in marks + cmarks]}

    classes = [entry(r) for r in (found[0] if found else []) if len(r) >= 2]
    unassigned = []
    for rows in found[1:]:
        for r in rows:
            name, marks = split_marks(r[0])
            unassigned.append({"supervisor": name, "room": r[1] if len(r) > 1 else "",
                               "previous": r[2] if len(r) > 2 else "",
                               "notes": [notes.get(k, k) for k in marks]})
    return fm, flag, classes, unassigned


def with_subjects(item, people):
    hits = [p for p in people if norm_text(p["name"]) == norm_text(item["supervisor"])]
    item["in_staff_list"] = bool(hits)
    item["subjects"] = hits[0]["subjects"] if hits else None
    item["phone"] = hits[0]["phone"] if hits else None
    item["phone_note"] = hits[0]["phone_note"] if hits else None
    return item


def run(cmd, arg, year=None):
    root = P.find_root()
    if not root:
        sys.exit("Root folder not found: see root_candidates in data/config/storage.md")
    cfg = settings()
    years, staff_path = find_files(root, cfg)
    wanted = year or school_year()
    if not years:
        sys.exit(f"No class supervisor list in {root / cfg['staff_dir']} ({cfg['class_supervisors_file']})")
    chosen = wanted if wanted in years else max([y for y in years if y < wanted] or years)
    fm, flag, classes, unassigned = load_list(years[chosen])
    sfm, people = load_staff(staff_path)
    out = {"file": str(years[chosen].relative_to(root)), "school_year": chosen, "requested_year": wanted,
           "fallback": chosen != wanted, "years": sorted(years), "verified": str(fm.get("verified", "")).lower() == "true",
           "as_of": fm.get("as_of"), "flag_column": flag,
           "staff_file": str(staff_path.relative_to(root)) if staff_path else None,
           "staff_as_of": sfm.get("as_of")}
    if cmd == "class":
        grade, letter = parse_class(arg)
        same = [c for c in classes if c["grade"] == grade]
        exact = [c for c in same if letter and c["letter"] == letter]
        out["query"] = arg
        out["matches"] = exact or ([c for c in same if c["letter"] is None] if letter else same)
        out["whole_grade"] = not exact
    elif cmd == "person":
        out["query"] = arg
        out["matches"] = [c for c in classes if c["known"] and name_matches(arg, c["supervisor"])]
        out["unassigned"] = [u for u in unassigned if name_matches(arg, u["supervisor"])]
        out["staff_matches"] = [p for p in people if name_matches(arg, p["name"])]
    else:
        out["matches"] = classes
        out["unassigned"] = unassigned
    for item in out["matches"] + out.get("unassigned", []):
        if item.get("known", True):
            with_subjects(item, people)
    out["found"] = bool(out["matches"] or out.get("unassigned"))
    return out


def main(argv):
    year, argv = L.take_option(argv, "--year")
    if not argv or argv[0] not in ("class", "person", "list") or (argv[0] != "list" and len(argv) < 2):
        sys.exit(__doc__)
    print(json.dumps(run(argv[0], " ".join(argv[1:]), year), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
