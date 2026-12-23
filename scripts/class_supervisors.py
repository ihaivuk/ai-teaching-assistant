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
      number, maybe with a note in brackets (a probable match: check it). Rows whose first
      cell is not a number and whose second cell is a phone are phones of nobody in particular
      (loose phones): name in Viber | phone ('?' - an unknown digit) | maybe (people of the list
      above: 'Surname, Surname (First name)' or full names, comma separated; '-' - none) | why
      not certain. The newest one is used.
  staff_dir/teaching_load_file - snapshots of the school timetable by teacher (as_of - the date
      the timetable is valid from): who teaches which subject in which class. The table whose
      header is 'columns' of the front matter: class | subject (abbreviation as in the
      timetable) | teacher | lessons a week | joint group; the table whose header is
      'legend_columns': abbreviations (comma separated) | subject name. Other tables are
      skipped. The newest one is used.

Usage:
  python3 scripts/class_supervisors.py class <class> [--year YYYY-YY]   # 9-B, 9b, 9 - all of grade 9
  python3 scripts/class_supervisors.py person <name> [--year YYYY-YY]   # surname, initials or full name
  python3 scripts/class_supervisors.py phone <number> [--year YYYY-YY]  # +380..., 0..., with or without spaces
  python3 scripts/class_supervisors.py list [--year YYYY-YY]
  python3 scripts/class_supervisors.py teachers <class> [<subject>]      # who teaches in a class: an
      # abbreviation of the timetable or words of the subject name in any case form

Output: JSON. Default year: the school year of today's semester; when its file is missing,
the latest earlier one (fallback: true). Set ATA_LIB to override the root folder.
'person' and 'phone' also give 'loose_phones': phones of nobody in particular whose name in
Viber, maybe-people or number fit the query, with 'candidates' - full names of the maybe-people
in the staff list. Each person with a phone also gets 'viber': a link that opens a Viber chat with the number
(viber_link in config/teacher.yaml, '{number}' - the digits without '+'; the page is pages/viber/
of this repository on GitHub Pages), or None when the setting or the phone is missing.
"""
import functools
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
            "staff_file": "staff_{date}.md", "teaching_load_file": "teaching-load_{date}.md"}


def settings():
    fm = P.storage()[0]
    return {k: fm.get(k) or v for k, v in DEFAULTS.items()}


@functools.lru_cache(maxsize=None)
def viber_template():
    """viber_link of the main config/teacher.yaml, or None."""
    return L.read_teacher(L.MAIN_TEACHER)["fields"].get("viber_link") if L.MAIN_TEACHER.exists() else None


def viber_link(phone, template=None):
    """Link that opens a Viber chat with the phone: viber_link of teacher.yaml with {number} - its digits."""
    if template is None:
        template = viber_template()
    digits = re.sub(r"\D", "", phone or "")
    if not template or "{number}" not in template or not 10 <= len(digits) <= 15:
        return None
    return template.replace("{number}", digits)


def pattern_re(template, name):
    """Regex for a file name template with one placeholder {name}; group 1 - its value."""
    head, tail = template.split("{" + name + "}")
    return re.compile("^" + re.escape(head) + r"(.+)" + re.escape(tail) + "$")


def header_tables(text):
    """Every markdown table: (header cells, data rows); the separator row skipped."""
    out, header, rows = [], None, None
    for line in text.splitlines():
        if not line.startswith("|"):
            if rows is not None:
                out.append((header, rows))
            header, rows = None, None
            continue
        if re.match(r"^\|\s*:?-", line):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if rows is None:
            header, rows = cells, []
        else:
            rows.append(cells)
    if rows is not None:
        out.append((header, rows))
    return out


def tables(text):
    """Every markdown table: list of data rows (header and separator skipped)."""
    return [rows for _, rows in header_tables(text)]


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


def phone_key(phone):
    """Last 9 digits of a phone ('?' - an unknown digit kept), or None when it is not a phone."""
    digits = re.sub(r"[^\d?]", "", phone or "")
    return digits[-9:] if len(digits) >= 9 else None


def phones_match(a, b):
    """Same number by the last 9 digits; '?' in either is any digit."""
    ka, kb = phone_key(a), phone_key(b)
    return bool(ka and kb) and len(ka) == len(kb) and all(x == y or "?" in (x, y) for x, y in zip(ka, kb))


def maybe_names(cell):
    """Names of the maybe cell: 'A, B (First name)' -> ['A First name', 'B First name']; '-' -> []."""
    cell = cell.strip()
    m = re.match(r"^(.*?)\s*\((.+)\)$", cell)
    parts = [x.strip() for x in (m[1] if m else cell).split(",")]
    return [f"{x} {m[2].strip()}" if m else x for x in parts if re.search(r"\w", x)]


def load_loose_phones(path, people):
    """Phones of nobody in particular: rows with a phone in the second cell and no number in the first."""
    if not path:
        return []
    out = []
    for rows in tables(path.read_text(encoding="utf-8")):
        for r in rows:
            if len(r) >= 2 and not r[0].isdigit() and phone_key(r[1]):
                maybe = r[2] if len(r) > 2 else ""
                names = maybe_names(maybe)
                cands = [p["name"] for p in people if any(name_matches(n, p["name"]) for n in names)]
                out.append({"viber_name": r[0], "phone": r[1], "maybe": maybe, "candidates": cands,
                            "why": r[3] if len(r) > 3 else "", "viber": viber_link(r[1])})
    return out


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
    item["viber"] = viber_link(item["phone"])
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
        out["staff_matches"] = [dict(p, viber=viber_link(p["phone"])) for p in people if name_matches(arg, p["name"])]
        out["loose_phones"] = [x for x in load_loose_phones(staff_path, people)
                               if name_matches(arg, x["viber_name"])
                               or any(name_matches(arg, n) for n in x["candidates"])]
    elif cmd == "phone":
        if not phone_key(arg):
            sys.exit(f"Not a phone number: {arg}")
        out["query"] = arg
        staff = [dict(p, viber=viber_link(p["phone"])) for p in people if phones_match(arg, p["phone"])]
        names = {norm_text(p["name"]) for p in staff}
        out["staff_matches"] = staff
        out["matches"] = [c for c in classes if c["known"] and norm_text(c["supervisor"]) in names]
        out["unassigned"] = [u for u in unassigned if norm_text(u["supervisor"]) in names]
        out["loose_phones"] = [x for x in load_loose_phones(staff_path, people) if phones_match(arg, x["phone"])]
    else:
        out["matches"] = classes
        out["unassigned"] = unassigned
    for item in out["matches"] + out.get("unassigned", []):
        if item.get("known", True):
            with_subjects(item, people)
    out["found"] = bool(out["matches"] or out.get("unassigned"))
    return out


def find_load(root, cfg):
    """The newest teaching load snapshot (or None)."""
    folder = root / cfg["staff_dir"]
    load_re = pattern_re(cfg["teaching_load_file"], "date")
    found = [(load_re.match(p.name)[1], p) for p in sorted(folder.glob("*.md"))
             if load_re.match(p.name)] if folder.is_dir() else []
    return max(found)[1] if found else None


def load_teaching(path):
    """(front matter, rows of the class table, {abbreviation: subject name})."""
    text = path.read_text(encoding="utf-8")
    fm = L.frontmatter(text)
    notes = footnotes(text)

    def header_of(cells):
        return [norm_text(split_marks(str(c))[0]) for c in cells or []]

    cols, legend_cols = header_of(fm.get("columns")), header_of(fm.get("legend_columns"))
    rows, legend = [], {}
    for header, body in header_tables(text):
        if cols and header_of(header) == cols:
            for r in body:
                if len(r) < 3:
                    continue
                cls, cmarks = split_marks(r[0])
                name, marks = split_marks(r[2])
                m = re.match(r"^(\d{1,2})-(.+)$", cls)
                rows.append({"class": cls, "grade": int(m[1]) if m else None, "letter": m[2] if m else None,
                             "subject": split_marks(r[1])[0], "teacher": name,
                             "lessons": r[3] if len(r) > 3 else "", "group": r[4] if len(r) > 4 else "",
                             "notes": [notes.get(k, k) for k in cmarks + marks]})
        elif legend_cols and header_of(header) == legend_cols:
            for r in body:
                for abbr in r[0].split(","):
                    if abbr.strip():
                        legend[abbr.strip()] = r[1].strip() if len(r) > 1 else ""
    return fm, rows, legend


def words(s):
    return [t for t in re.split(r"[^\w']+", norm_text(s)) if t]


def stem_match(q, w):
    """Same word in another case form: a common start of all but the last letter (3 at least)."""
    same = 0
    for a, b in zip(q, w):
        if a != b:
            break
        same += 1
    return same >= max(3, min(len(q), len(w)) - 1)


def subject_matches(query, name):
    """Every word of the query (short ones aside) is a different word of the subject name."""
    qs = words(query)
    qs = [q for q in qs if len(q) >= 3] if len(qs) > 1 else qs
    left = words(name or "")
    for q in qs:
        hit = next((i for i, t in enumerate(left) if stem_match(q, t)), None)
        if hit is None:
            return False
        left.pop(hit)
    return bool(qs)


def run_teachers(cls_arg, subject=None):
    root = P.find_root()
    if not root:
        sys.exit("Root folder not found: see root_candidates in data/config/storage.md")
    cfg = settings()
    path = find_load(root, cfg)
    if not path:
        sys.exit(f"No teaching load file in {root / cfg['staff_dir']} ({cfg['teaching_load_file']})")
    fm, rows, legend = load_teaching(path)
    staff_path = find_files(root, cfg)[1]
    sfm, people = load_staff(staff_path)
    grade, letter = parse_class(cls_arg)
    same = [r for r in rows if r["grade"] == grade]
    picked = [r for r in same if r["letter"] == letter] if letter else same
    abbrs = list(legend) + sorted({r["subject"] for r in rows} - set(legend))
    matched = []
    if subject:
        # an abbreviation of the timetable as it is; otherwise words of the subject name
        matched = ([a for a in abbrs if norm_text(a) == norm_text(subject.strip())]
                   or [a for a in abbrs if subject_matches(subject, legend.get(a))])
    out = {"file": str(path.relative_to(root)), "as_of": fm.get("as_of"), "source": fm.get("source"),
           "staff_file": str(staff_path.relative_to(root)) if staff_path else None,
           "staff_as_of": sfm.get("as_of"), "query_class": cls_arg, "query_subject": subject,
           "class_found": bool(picked), "whole_grade": letter is None,
           "subjects_matched": [{"subject": a, "name": legend.get(a)} for a in matched]}
    if subject:
        picked = [r for r in picked if r["subject"] in matched]
        if not matched:
            out["subjects"] = [{"subject": a, "name": legend.get(a)} for a in abbrs]
    for r in picked:
        r["subject_name"] = legend.get(r["subject"])
        hits = [p for p in people if norm_text(p["name"]) == norm_text(r["teacher"])]
        r["in_staff_list"] = bool(hits)
        r["phone"] = hits[0]["phone"] if hits else None
        r["phone_note"] = hits[0]["phone_note"] if hits else None
        r["viber"] = viber_link(r["phone"])
    out["matches"] = picked
    out["found"] = bool(picked)
    return out


def main(argv):
    year, argv = L.take_option(argv, "--year")
    commands = ("class", "person", "phone", "list", "teachers")
    if not argv or argv[0] not in commands or (argv[0] != "list" and len(argv) < 2):
        sys.exit(__doc__)
    if argv[0] == "teachers":
        out = run_teachers(argv[1], " ".join(argv[2:]) or None)
    else:
        out = run(argv[0], " ".join(argv[1:]), year)
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
