#!/usr/bin/env python3
"""Fill Mriia journals with grades and absences from a grade book table (skill mriia-journal-fill).

Usage:
  python3 scripts/journal_fill.py source <book.xlsx> <class> [--out source.json]
      the class sheet of the table -> students, dates, values, invalid cells (format: data/config/journal-source.md)
  python3 scripts/journal_fill.py roster <source.json> <grades.json> [--today YYYY-MM-DD] [--json]
      students of the table <-> active students of the Mriia group; exit code 2 if a match is ambiguous; table students missing in the group and typo pairs next to extra
      Mriia students do not block the others: their marks wait (plan: missing_students)
      (every table student, family form aside, is an active student of the group; extra Mriia students are allowed)
  python3 scripts/journal_fill.py plan <source.json> <grades.json> [<attendance.json>]
                                  [--from YYYY-MM-DD] [--to YYYY-MM-DD] [--today YYYY-MM-DD] [--out plan.json] [--json]
      what to add to Mriia: new grades and absences only; conflicts, skipped dates and invalid values are reported.
      Exit code 2 if the students cannot be matched safely or the Mriia pages disagree (nothing may be written then).
  python3 scripts/journal_fill.py plan ... --thematic
      thematic grades only (dates of thematic columns of the table, skill mriia-thematic-fill): into the thematic column
      of the lesson; lessons without it are listed in columns_to_add (with the semester to count it in), their grades
      have score_group null until the column is created and the plan is built again.
      --absent-too: also for students absent on the lesson of the column (else a conflict absent_in_mriia); the absence stays.
      For closing a semester, when every student needs a thematic grade (skill mriia-semester-grades).
  python3 scripts/journal_fill.py verify <plan.json> <grades-after.json> [<attendance-after.json>] [--stopped] [--json]
      after writing: Mriia = before + planned additions, nothing else; exit code 3 on any difference.
      --stopped: writing stopped before the end; a planned addition still missing is listed as not entered
      (not a difference), anything else that differs is.
  python3 scripts/journal_fill.py pull <source.json> <plan.json> [--expect pull.json] [--out pull.json] [--json]
      the other way, Mriia -> table: marks that are only in Mriia (plan: only_in_mriia) -> empty cells of the table,
      the student's row and the date's column (the thematic column for a plan built with --thematic). A filled cell is
      never changed; conflicts, Mriia lessons without a table column and Mriia students not in the table are only reported.
      Exit code 2 if the plan is not ok; with --expect, exit code 4 if the cells to write differ from that earlier pull.
  python3 scripts/journal_fill.py pull-verify <pull.json> <source-after.json> [--json]
      after writing the table: every planned cell has its value and no other cell of the class sheet changed; exit code 3 otherwise.
  python3 scripts/journal_fill.py thematic-calc <source.json> [--today YYYY-MM-DD] [--out calc.json] [--json]
      thematic grades the table lacks, by the Mriia rule: the mean of the current grades after the previous thematic
      column up to the lesson of this one, rounded half up -> empty cells of thematic columns dated up to today (family form
      aside); a grade set by hand stays; students without current grades in the period are only listed. The table gets
      values, not formulas; check after writing with pull-verify <calc.json> <source-after.json>. Exit code 2 on source errors.

grades.json / attendance.json: the result of skills/mriia-journal-fill/scripts/collect.js on the grades and
attendance pages of the class journal. Students' names stay in these files and in the conversation:
keep them in the scratchpad, never in the repository, iCloud or the action log.
No language-specific literals: words come from data/config/journal-source.md and data/config/mriia.md.
"""
import difflib
import json
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import lessons as L

SOURCE = L.DATA / "config/journal-source.md"
MRIIA = L.DATA / "config/mriia.md"

# Latin letters that look like Cyrillic ones (typed by mistake in names and sheet titles)
LATIN_LOOKALIKE = str.maketrans({
    "a": "\u0430", "c": "\u0441", "e": "\u0435", "i": "\u0456", "o": "\u043e", "p": "\u0440", "x": "\u0445", "y": "\u0443",
    "k": "\u043a", "m": "\u043c", "t": "\u0442", "b": "\u0432", "h": "\u043d",
})
APOSTROPHES = "'\u2019\u02bc`\u2018"
YO, YE = "\u0451", "\u0435"


def load_format(path=None):
    fm = L.frontmatter((path or SOURCE).read_text(encoding="utf-8"))
    for key in ("number_row", "date_row", "first_row", "grade_min", "grade_max"):
        fm[key] = int(fm[key])
    for key in ("match_ratio", "part_ratio"):
        fm[key] = float(fm[key])
    for key in ("absent", "absence_types", "skip_marks", "grades_off_parallels"):
        value = fm.get(key, [])
        fm[key] = value if isinstance(value, list) else [value]
    fm["grades_off_parallels"] = [int(x) for x in fm["grades_off_parallels"]]
    # the absence marks of `absent` are the Mriia absence absent_mriia (the only type a click sets);
    # absence_types: other Mriia absence types, written in the table as Mriia shows them, case ignored
    fm["absent_mriia"] = str(fm.get("absent_mriia") or fm["absent"][0].upper())
    fm["absence_types"] = [str(t).strip().upper() for t in fm["absence_types"] if str(t).strip()]
    return fm


def absence_type(value, fmt):
    """The Mriia absence type of a table absence mark or of a Mriia short name: absent_mriia, one of absence_types, or None."""
    text = str(value or "").strip()
    plain = fmt.get("absent_mriia") or fmt["absent"][0].upper()
    if text in fmt["absent"] or text.upper() == plain:
        return plain
    if text.upper() in fmt.get("absence_types", []):
        return text.upper()
    return None


def iso_day(value, name="date"):
    """A date given as text -> 'YYYY-MM-DD'; None stays None. Dates are compared as text, so '2026-11-5'
    would select a wrong period: anything that is not a real date stops the command."""
    if value is None:
        return None
    text = str(value).strip()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        raise SystemExit(f"error: {name} must be YYYY-MM-DD (got '{value}')")
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        raise SystemExit(f"error: {name} is not a real date (got '{value}')") from None


def period(start, end):
    """(--from, --to) checked: real dates, --from not after --to."""
    start, end = iso_day(start, "--from"), iso_day(end, "--to")
    if start and end and start > end:
        raise SystemExit(f"error: --from {start} is after --to {end}")
    return start, end


def as_list(value):
    return value if isinstance(value, list) else ([] if value in (None, "") else [value])


def grade_columns(path=None):
    return as_list(L.frontmatter((path or MRIIA).read_text(encoding="utf-8")).get("journal_grade_columns", []))


def thematic_config(path=None):
    """Thematic column settings of data/config/mriia.md: option of the new-column dialog, header short names, semesters."""
    fm = L.frontmatter((path or MRIIA).read_text(encoding="utf-8"))
    return {"option": as_list(fm.get("journal_thematic_option", [])), "columns": as_list(fm.get("journal_thematic_columns", [])),
            "include": as_list(fm.get("journal_thematic_include", [])),
            "semester": as_list(fm.get("journal_semester_columns", [])),  # semester grades: known, never filled here
            "placeholders": str(fm.get("journal_thematic_placeholders", "")).lower() == "true"}


def semester_config(path=None):
    """Semester column settings of data/config/mriia.md: options of the new-column dialog per semester (semester grade,
    adjusted semester grade) and the header short names of both kinds of columns."""
    fm = L.frontmatter((path or MRIIA).read_text(encoding="utf-8"))
    known = as_list(fm.get("journal_semester_columns", []))
    adjusted = as_list(fm.get("journal_semester_adjusted_columns", []))
    return {"option": as_list(fm.get("journal_semester_option", [])),
            "adjusted_option": as_list(fm.get("journal_semester_adjusted_option", [])),
            "columns": [c for c in known if c not in adjusted], "adjusted_columns": adjusted}


def semester_number(day):
    """1 or 2: the semester of a date by the schedule files (id like 2026-27-s1)."""
    sem = L.semester_for(L.date(day))
    m = re.search(r"s(\d+)$", sem)
    return int(m[1]) if m else 1


# ---------- names ----------

def norm_text(text):
    """Lower case, Cyrillic look-alikes, no apostrophes, no notes in brackets, hyphens as spaces."""
    t = re.sub(r"\([^)]*\)", " ", text or "").lower().translate(LATIN_LOOKALIKE).replace(YO, YE)
    t = "".join(ch for ch in t if ch not in APOSTROPHES)
    t = re.sub(r"[-\u2013\u2014]", " ", t)
    return " ".join(t.split())


def name_tokens(text):
    return norm_text(text).split()


def norm_class(title):
    """Sheet title -> class name: '6A' -> '6-A', Latin look-alikes -> Cyrillic, upper case."""
    t = (title or "").strip().lower().translate(LATIN_LOOKALIKE).upper().replace(" ", "")
    m = re.match(r"^(\d+)-?(\D+)$", t)
    return f"{m[1]}-{m[2]}" if m else t


def compare(sheet_name, mriia_name):
    """(kind, score): kind 'exact', 'swapped' or 'typo' (with the score), or (None, score)."""
    s, m = name_tokens(sheet_name), name_tokens(mriia_name)
    if not s or not m:
        return None, 0.0
    head = m[:len(s)]
    if s == head:
        return "exact", 1.0
    if len(s) == 2 and len(m) >= 2 and s == [m[1], m[0]]:
        return "swapped", 1.0
    whole = difflib.SequenceMatcher(None, "".join(s), "".join(head)).ratio()
    if len(s) != len(head) or len(s) < 2:
        return None, whole
    sur = difflib.SequenceMatcher(None, "".join(s[:-1]), "".join(head[:-1])).ratio()
    first = difflib.SequenceMatcher(None, s[-1], head[-1]).ratio()
    return "typo", min(whole, sur, first)


# ---------- the table ----------

def col_index(letters):
    n = 0
    for ch in letters.strip().upper():
        n = n * 26 + ord(ch) - 64
    return n


def cell_name(row, col):
    letters = ""
    while col:
        col, rem = divmod(col - 1, 26)
        letters = chr(65 + rem) + letters
    return f"{letters}{row}"


def as_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return None


def parse_value(raw, fmt):
    """('grade', '10') | ('absent', mark) | ('skip', mark) | ('note', text) | ('invalid', text) | None if empty.

    absent: fmt absent[0] for a mark of `absent`, the Mriia type (upper case) for a mark of absence_types.

    skip: a service mark of the table (skip_marks); note: a teacher's remark - text without digits;
    invalid: anything else (out of range, decimals, digits with letters, a Latin look-alike of an absence mark).
    """
    if raw is None:
        return None
    if isinstance(raw, bool):
        return ("invalid", str(raw))
    if isinstance(raw, (int, float)):
        if float(raw).is_integer() and fmt["grade_min"] <= int(raw) <= fmt["grade_max"]:
            return ("grade", str(int(raw)))
        return ("invalid", str(raw))
    text = str(raw).strip()
    if not text:
        return None
    if text in fmt["absent"]:
        return ("absent", fmt["absent"][0])
    if text.upper() in fmt.get("absence_types", []):
        return ("absent", text.upper())
    if text.isdigit() and fmt["grade_min"] <= int(text) <= fmt["grade_max"]:
        return ("grade", str(int(text)))
    if text in fmt["skip_marks"]:
        return ("skip", text)
    lookalike = text.lower().translate(LATIN_LOOKALIKE)
    if any(ch.isdigit() for ch in text) or lookalike in {a.lower() for a in fmt["absent"] + fmt.get("absence_types", [])}:
        return ("invalid", text)
    return ("note", text)


def raw_text(value):
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, datetime):
        return value.date().isoformat()
    return str(value).strip()


def read_source(path, cls, fmt=None):
    from openpyxl import load_workbook
    fmt = fmt or load_format()
    wb = load_workbook(path, data_only=True)
    sheets = [ws for ws in wb.worksheets if norm_class(ws.title) == cls]
    if len(sheets) != 1:
        raise SystemExit(f"error: {len(sheets)} sheets for class {cls} in {path} (titles: {', '.join(ws.title for ws in wb.worksheets)})")
    ws = sheets[0]
    num_c, name_c, first_c = col_index(fmt["number_col"]), col_index(fmt["name_col"]), col_index(fmt["first_value_col"])
    # filled: every non-empty cell of the value area (cell -> text), service marks included: the cells pull must not touch
    out = {"class": cls, "sheet": ws.title, "dates": [], "students": [], "invalid": [], "notes": [], "skipped_marks": 0, "errors": [],
           "filled": {}, "semester_col": None}
    # a date has one lesson column and may have one thematic column next to it (as "P" and "T.Z." in Mriia);
    # an older layout has the thematic column only: its grades are thematic, its absences are of the lesson
    cols, kinds = {}, {}
    # the average column (average_header in the date row) and the semester grades (semester_header): not marks of a lesson,
    # skipped whole; the semester column is kept apart (semester_col, student["semester"]) for scripts/semester_grades.py
    headers = {norm_text(str(fmt[k])): k for k in ("average_header", "semester_header") if fmt.get(k)}
    skip, sem_c = set(), None
    for c in range(first_c, ws.max_column + 1):
        raw = ws.cell(fmt["date_row"], c).value
        if raw is None:
            continue
        if isinstance(raw, str) and norm_text(raw) in headers:
            skip.add(c)
            if headers[norm_text(raw)] == "semester_header":
                if sem_c:
                    out["errors"].append({"cell": cell_name(fmt["date_row"], c), "problem": "semester_column_twice", "raw": raw})
                sem_c = c
                out["semester_col"] = cell_name(1, c)[:-1]
            continue
        d = as_date(raw)
        if d is None:
            out["errors"].append({"cell": cell_name(fmt["date_row"], c), "problem": "date_not_a_date", "raw": str(raw)})
            continue
        head = ws.cell(fmt["date_row"], c)
        fill = str(getattr(head.fill.fgColor, "rgb", "") or "") if head.fill is not None and head.fill.fill_type == "solid" else ""
        note = head.comment.text.strip() if head.comment is not None else ""
        # a thematic column by the fill colour or the note set in journal-source.md; a setting that is not there marks nothing
        by_fill = bool(fill and fmt.get("thematic_fill")) and fill.upper() == str(fmt["thematic_fill"]).upper()
        by_note = bool(fmt.get("thematic_note")) and note.startswith(fmt["thematic_note"])
        thematic = by_fill or by_note
        if (d.isoformat(), thematic) in kinds.values():
            out["errors"].append({"cell": cell_name(fmt["date_row"], c), "problem": "date_twice", "raw": d.isoformat()})
            continue
        cols[c] = d.isoformat()
        kinds[c] = (d.isoformat(), thematic)
        out["dates"].append({"col": cell_name(fmt["date_row"], c)[:-len(str(fmt["date_row"]))], "date": d.isoformat(), "thematic": thematic})
    marker = norm_text(fmt["end_marker"])
    for r in range(fmt["first_row"], ws.max_row + 1):
        num, name = ws.cell(r, num_c).value, ws.cell(r, name_c).value
        if any(norm_text(str(v)).startswith(marker) for v in (num, name) if v is not None):
            break
        if num is None and (name is None or not str(name).strip()):
            break
        if name is None or not str(name).strip():
            out["errors"].append({"cell": cell_name(r, name_c), "problem": "no_name"})
            continue
        fill = ws.cell(r, name_c).fill
        rgb = str(getattr(fill.fgColor, "rgb", "") or "") if fill is not None and fill.fill_type == "solid" else ""
        student = {"row": r, "name": " ".join(re.sub(r"\([^)]*\)", " ", str(name)).split()),
                   "family": rgb.upper() == str(fmt["family_fill"]).upper(), "values": {}, "thematic": {}}
        v = parse_value(ws.cell(r, sem_c).value, fmt) if sem_c else None
        if v:
            student["semester"] = {"kind": v[0], "value": v[1], "cell": cell_name(r, sem_c)}
        later = []  # absences of thematic columns: of the lesson, unless its own column has a mark
        for c in range(first_c, ws.max_column + 1):
            if c in skip:
                continue
            v = parse_value(ws.cell(r, c).value, fmt)
            if v is None:
                continue
            where = cell_name(r, c)
            out["filled"][where] = raw_text(ws.cell(r, c).value)
            if c not in cols:
                out["invalid"].append({"cell": where, "name": student["name"], "date": None, "raw": str(ws.cell(r, c).value), "problem": "no_date"})
            elif v[0] == "invalid":
                out["invalid"].append({"cell": where, "name": student["name"], "date": cols[c], "raw": v[1], "problem": "value"})
            elif v[0] == "note":
                out["notes"].append({"cell": where, "name": student["name"], "date": cols[c], "raw": v[1]})
            elif v[0] == "skip":
                out["skipped_marks"] += 1
            elif not kinds[c][1]:
                student["values"][cols[c]] = {"kind": v[0], "value": v[1], "cell": where}
            elif v[0] == "grade":
                student["thematic"][cols[c]] = {"kind": v[0], "value": v[1], "cell": where}
            else:
                later.append((cols[c], {"kind": v[0], "value": v[1], "cell": where}))
        for d, v in later:
            own = student["values"].get(d)
            if own is None:
                student["values"][d] = v
            elif own["kind"] != "absent":
                out["invalid"].append({"cell": v["cell"], "name": student["name"], "date": d, "raw": v["value"], "problem": "absent_and_grade"})
        out["students"].append(student)
    return out


# ---------- Mriia ----------

def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def check_page(data, page):
    if data.get("page") != page:
        raise SystemExit(f"error: expected the {page} page, got {data.get('page')}")
    if data.get("errors"):
        raise SystemExit(f"error: the collector reported problems: {data['errors'][:3]}")


def active_students(grades, today):
    """Students listed in the group on the last lesson up to today (the first lesson if all are later)."""
    cols = grades["cols"]
    past = [j for j, c in enumerate(cols) if c[0] <= today]
    j = past[-1] if past else 0
    out = []
    for p in grades["students"]:
        flags = {c[0]: c[2] for c in p["cells"]}
        if cols and "x" not in flags.get(j, ""):
            out.append(p)
    return out


def match(students, mriia_students, fmt):
    """Pairs of table students and Mriia students: one to one, typos only when unique both ways."""
    pairs, left_s, left_p = [], list(students), list(mriia_students)
    for kind in ("exact", "swapped"):
        for s in list(left_s):
            hits = [p for p in left_p if compare(s["name"], p["name"])[0] == kind]
            if len(hits) == 1:
                pairs.append({"student": s, "mriia_student": hits[0], "kind": kind, "score": 1.0})
                left_s.remove(s)
                left_p.remove(hits[0])
    ok = lambda k, sc: k == "typo" and sc >= fmt["part_ratio"]  # noqa: E731
    cand = {}
    for s in left_s:
        for p in left_p:
            k, sc = compare(s["name"], p["name"])
            whole = difflib.SequenceMatcher(None, "".join(name_tokens(s["name"])), "".join(name_tokens(p["name"])[:len(name_tokens(s["name"]))])).ratio()
            if ok(k, sc) and whole >= fmt["match_ratio"]:
                cand.setdefault(id(s), []).append((p, sc))
                cand.setdefault(id(p), []).append((s, sc))
    ambiguous = []
    for s in list(left_s):
        mine = cand.get(id(s), [])
        if len(mine) == 1 and len(cand.get(id(mine[0][0]), [])) == 1:
            p, sc = mine[0]
            pairs.append({"student": s, "mriia_student": p, "kind": "typo", "score": round(sc, 2)})
            left_s.remove(s)
            left_p.remove(p)
        elif len(mine) > 1 or (mine and len(cand.get(id(mine[0][0]), [])) > 1):
            ambiguous.append({"name": s["name"], "candidates": [p["name"] for p, _ in mine]})
    return pairs, left_s, left_p, ambiguous


def roster(source, grades, today, fmt=None):
    fmt = fmt or load_format()
    today = iso_day(today, "--today")
    active = active_students(grades, today)
    pairs, left_s, left_p, ambiguous = match(source["students"], active, fmt)
    inactive = [p for p in grades["students"] if p not in active]
    not_in_group = []
    for s in [s for s in left_s if not s["family"]]:
        hit = [p for p in inactive if compare(s["name"], p["name"])[0] in ("exact", "swapped")]
        not_in_group.append({"name": s["name"], "row": s["row"], "in_mriia_but_not_listed": bool(hit)})
    # with extra Mriia students a typo pair may be the wrong student: such a class waits for the teacher
    typo_with_extra = bool(left_p) and any(x["kind"] == "typo" for x in pairs)
    report = {
        "class": source["class"],
        # marks of the matched students may be entered (students only in Mriia get none); marks of table students
        # missing in the Mriia group wait until the group is fixed, and those of typo pairs next to extra Mriia
        # students wait until the teacher confirms the pair (decision of the teacher 24.11.2026);
        # an ambiguous match blocks the class
        "ok": not ambiguous,
        # the table is a subset of the Mriia group: nothing waits for the lists to be fixed
        "complete": not not_in_group and not ambiguous and not typo_with_extra,
        "typo_with_extra": typo_with_extra,
        "exact": not not_in_group and not left_p and not ambiguous,
        "pairs": [{"sheet": x["student"]["name"], "row": x["student"]["row"], "student_id": x["mriia_student"]["id"],
                   "mriia": x["mriia_student"]["name"], "kind": x["kind"], "score": x["score"], "family": x["student"]["family"]}
                  for x in pairs],
        "only_in_table": not_in_group,
        "only_in_mriia": [{"student_id": p["id"], "name": p["name"]} for p in left_p],
        "ambiguous": ambiguous,
        "family_not_in_mriia": [s["name"] for s in left_s if s["family"]],
        "inactive_in_mriia": len(inactive),
        "status_marks": [{"name": p["name"], "status": p["status"]} for p in grades["students"] if p.get("status")],
        # typo pairs next to extra Mriia students: shown in "pairs", but their marks wait for the teacher
        "unconfirmed": [{"sheet": x["student"]["name"], "mriia": x["mriia_student"]["name"]} for x in pairs
                        if typo_with_extra and x["kind"] == "typo"],
    }
    if typo_with_extra:
        pairs = [x for x in pairs if x["kind"] != "typo"]
    return report, pairs


# ---------- the plan ----------

def cell_map(grades):
    """(student id, column index) -> (score, flags)."""
    return {(p["id"], c[0]): (c[1], c[2]) for p in grades["students"] for c in p["cells"]}


def absences(attendance):
    """(student id, lesson id) -> absence short name, and (student id, lesson id) of cells where the student is not listed."""
    cols = attendance["cols"]
    absent, not_listed = {}, set()
    for p in attendance["students"]:
        for j, type_id, short, available in p["cells"]:
            if type_id:
                absent[(p["id"], cols[j][1])] = short or str(type_id)
            if not available:
                not_listed.add((p["id"], cols[j][1]))
    return absent, not_listed


class Journal:
    """The Mriia side of a plan: cells, absences and columns by date, from the grades page and, when given, the attendance page."""

    def __init__(self, grades, attendance=None):
        self.grades, self.attendance = grades, attendance
        self.cells = cell_map(grades)
        # an absence on a lesson shows in its current-grade cells, not in an added (thematic) column
        self.lesson_absent = {(pid, grades["cols"][j][1]) for (pid, j), (_, fl) in self.cells.items() if "a" in fl}
        self.absent, self.not_listed = absences(attendance) if attendance is not None else ({}, set())
        self.editable = {c[1]: c[2] for c in attendance["cols"]} if attendance is not None else {}
        self.by_date = {}   # date -> [(column index, lesson, score group, short name, editable)]
        for j, (d, lesson, group, short, editable) in enumerate(grades["cols"]):
            self.by_date.setdefault(d, []).append((j, lesson, group, short, editable))

    def errors(self, cls):
        """Reasons not to trust the pages: another journal or class, absences that differ between the pages."""
        errors, grades, attendance = [], self.grades, self.attendance
        if attendance is not None and (attendance["class_id"], attendance["epy"]) != (grades["class_id"], grades["epy"]):
            errors.append("grades and attendance pages are of different journals")
        if cls not in str(grades.get("class", "")).split(","):
            errors.append(f"Mriia journal is of class {grades.get('class')}, not {cls}")
        if attendance is not None:
            # a student who left the group is not on the grades page, but the attendance page keeps their old absences
            on_grades = {p["id"] for p in grades["students"]}
            if self.lesson_absent != {k for k in self.absent if k[0] in on_grades}:
                errors.append("absences differ between the grades and attendance pages "
                              f"({len(self.lesson_absent ^ set(self.absent))} cells)")
        return errors

    def cell(self, pid, column, thematic=False):
        """(score, flags, absence) of a student in a column of columns_*(); absence: the Mriia short name,
        "a" without the attendance page, None when present. Flags also have "x" when the attendance page does not list the student."""
        j, lesson, group, _, _ = column
        score, flags = self.cells.get((pid, j), (None, ""))
        if group is None:
            score = None  # not a grade column of this plan: its score is not compared
            if thematic:  # the column is still to be created: only "not listed" and "absent" of the lesson matter
                flags = "".join(f for f in flags if f in "xa")
        if self.attendance is not None:
            absence = self.absent.get((pid, lesson))
        else:
            absence = "a" if "a" in flags or (thematic and (pid, lesson) in self.lesson_absent) else None
        return score, flags + ("x" if (pid, lesson) in self.not_listed else ""), absence


def one_lesson(out, d, cols):
    """Whether the date has exactly one lesson that can be changed; if not, the reason goes to out["skipped"]."""
    lessons = {c[1] for c in cols}
    reason = ("no_lesson_in_mriia" if not lessons else "several_lessons" if len(lessons) > 1
              else "lesson_not_editable" if not cols[0][4] else None)
    if reason:
        out["skipped"].append({"date": d, "reason": reason})
    return reason is None


def columns_current(out, source, journal, shorts, lo, hi, grades_off):
    """Date -> column for current grades and absences. An absence needs only the lesson; a grade - exactly one current-grade
    column: without it the score group of the column is None and the date is in out["skipped"]."""
    usable = {}
    for d in sorted({x["date"] for x in source["dates"]}):
        cols = journal.by_date.get(d, [])
        if not lo <= d <= hi or not one_lesson(out, d, cols):
            continue
        mine = [c for c in cols if c[3] in shorts]
        if len(mine) == 1:
            usable[d] = mine[0]
            continue
        if not grades_off:
            out["skipped"].append({"date": d, "reason": "grade_column_" + ("missing" if not mine else "several")})
        j, lesson, _, short, editable = cols[0]
        usable[d] = (j, lesson, None, short, editable)
    return usable


def columns_thematic(out, source, journal, shorts, lo, hi, thematic):
    """Date -> thematic column. Where there is none yet: score group None and a row in out["columns_to_add"]."""
    usable = {}
    for d in sorted({x["date"] for x in source["dates"] if x.get("thematic")}):
        cols = journal.by_date.get(d, [])
        if not lo <= d <= hi or not one_lesson(out, d, cols):
            continue
        mine = [c for c in cols if c[3] in thematic["columns"]]
        unknown = sorted({c[3] for c in cols} - {*thematic["columns"], *shorts, *thematic.get("semester", [])})
        if unknown:  # a column we do not know may be the thematic one already: never add a second
            out["skipped"].append({"date": d, "reason": "unknown_column", "columns": unknown})
        elif len(mine) > 1:
            out["skipped"].append({"date": d, "reason": "grade_column_several"})
        elif mine:
            usable[d] = mine[0]
        else:
            n = semester_number(d)
            include = (thematic["include"][n - 1:n] or [""])[0]
            out["columns_to_add"].append({"date": d, "lesson": cols[0][1], "option": as_list(thematic.get("option", [])),
                                          "semester": n, "include": [x.strip() for x in include.split("|") if x.strip()]})
            usable[d] = (cols[0][0], cols[0][1], None, None, cols[0][4])
    return usable


def compare_grade(out, where, value, score, flags, absence, extra=None):
    """A grade of the table against a Mriia cell. absence: set when it stands in the way of the grade."""
    if score == value:
        out["same"] += 1
        out["same_kinds"]["grade"] += 1
    elif score is not None:
        out["conflicts"].append({**where, "table": value, "mriia": score, "reason": "other_score"})
    elif absence:
        out["conflicts"].append({**where, "table": value, "mriia": absence, "reason": "absent_in_mriia"})
    elif "r" in flags:
        out["skipped"].append({**where, "reason": "mark_not_editable"})
    else:
        out["add"].append({**where, "kind": "grade", "value": value, **(extra or {})})


def compare_absence(out, where, value, score, absence, journal, fmt):
    """An absence of the table against a Mriia cell."""
    if absence:
        out["same"] += 1
        out["same_kinds"]["absent"] += 1
        # the same absence, another type in Mriia (e.g. excused, set by the class teacher): the table takes the Mriia type
        mriia_type = absence_type(absence, fmt) if journal.attendance is not None else None
        if mriia_type and mriia_type != absence_type(value, fmt):
            out["absence_type"].append({**where, "table": value, "mriia": mriia_type})
    elif score is not None:
        out["conflicts"].append({**where, "table": value, "mriia": score, "reason": "score_in_mriia"})
    elif absence_type(value, fmt) != absence_type(fmt["absent"][0], fmt):
        out["skipped"].append({**where, "reason": "absence_type", "table": value})  # a click in Mriia sets only absent_mriia
    elif journal.attendance is not None and not journal.editable.get(where["lesson"], False):
        out["skipped"].append({**where, "reason": "attendance_not_editable"})
    else:
        out["add"].append({**where, "kind": "absent", "value": value})


def compare_student(out, student, mriia_student, usable, journal, fmt, grades_off, thematic):
    """All marks of one student against Mriia, in the columns of columns_current() or columns_thematic()."""
    pid = mriia_student["id"]
    for d, column in sorted(usable.items()):
        _, lesson, group, _, _ = column
        in_table = student.get("thematic", {}).get(d)
        mark = in_table if thematic else student["values"].get(d)
        other = None if thematic else in_table  # a thematic grade is only reported by the current plan
        score, flags, absence = journal.cell(pid, column, bool(thematic))
        where = {"student_id": pid, "name": mriia_student["name"], "sheet": student["name"], "date": d, "lesson": lesson,
                 "score_group": group, "col": column[0], "cell": mark["cell"] if mark else None}
        if student["family"]:
            out["family_values"] += bool(mark) + bool(other)
            continue
        if other and grades_off:
            out["grades_off"] += 1
        elif other:
            out["thematic"].append({**where, "cell": other["cell"], "table": other["value"], "mriia": score})
        if "x" in flags:
            if mark:
                out["conflicts"].append({**where, "table": mark["value"], "mriia": None, "reason": "not_listed"})
            continue
        if mark is None:
            if score is not None or (absence and not thematic):
                out["only_in_mriia"].append({**where, "mriia": score if score is not None else absence, "absent": score is None})
            continue
        grade = mark["kind"] == "grade"
        if grade and grades_off:
            out["grades_off"] += 1
            continue
        if thematic and not grade:
            continue  # absences on thematic dates belong to the current plan
        if grade and group is None and not thematic:
            continue  # the date is reported in skipped (grade_column_missing / several)
        if "c" in flags and score is None and not absence:
            out["conflicts"].append({**where, "table": mark["value"], "mriia": None, "reason": "comment_in_mriia"})
        elif not grade:
            compare_absence(out, where, mark["value"], score, absence, journal, fmt)
        elif thematic and thematic.get("absent_too"):  # the grade goes in although the student was absent on the lesson
            compare_grade(out, where, mark["value"], score, flags, None,
                          {**new_column(group), **({"absent_on_lesson": True} if absence else {})})
        else:
            compare_grade(out, where, mark["value"], score, flags, absence, new_column(group))


def new_column(group):
    return {"needs_column": True} if group is None else {}


def waiting_marks(source, rep, lo, hi, thematic):
    """Marks of table students who are missing in the Mriia group: entered once the group is fixed."""
    missing = {x["name"]: ("missing", None) for x in rep["only_in_table"]}
    missing.update({x["sheet"]: ("pair", x["mriia"]) for x in rep["unconfirmed"]})
    rows = []
    for s in source["students"]:
        if s["name"] not in missing or s["family"]:
            continue
        marks = [{"date": d, "kind": v["kind"], "value": v["value"], "cell": v["cell"], "thematic": key == "thematic"}
                 for key in ("values", "thematic") for d, v in sorted(s.get(key, {}).items())
                 if lo <= d <= hi and v["kind"] in ("grade", "absent") and (key == "thematic" or not thematic)]
        marks.sort(key=lambda m: (m["date"], m["thematic"]))
        rows.append({"sheet": s["name"], "row": s["row"], "reason": missing[s["name"]][0],
                     "mriia": missing[s["name"]][1], "marks": marks})
    return rows


def drop_unused_columns(out, placeholders):
    """A thematic column only where there are grades to put into it, or on every thematic date with placeholders."""
    wanted = {a["date"] for a in out["add"] if a.get("needs_column")}
    for c in out["columns_to_add"]:
        if c["date"] not in wanted:
            if placeholders:
                c["placeholder"] = True
            else:
                out["skipped"].append({"date": c["date"], "reason": "no_new_grades"})
    out["columns_to_add"] = [c for c in out["columns_to_add"] if c["date"] in wanted or c.get("placeholder")]


def plan(source, grades, attendance=None, start=None, end=None, today=None, fmt=None, shorts=None, thematic=None):
    """What to enter into Mriia for a class. Two modes: current grades and absences (thematic is None), or thematic grades:
    thematic is thematic_config(), and shorts are the current-grade columns that may stand next to the thematic one.
    The modes differ in the columns they use (columns_current, columns_thematic) and in compare_student."""
    fmt = fmt or load_format()
    shorts = shorts if shorts is not None else grade_columns()
    today = iso_day(today, "--today") or date.today().isoformat()
    start, end = period(start, end)
    check_page(grades, "grades")
    if attendance is not None:
        check_page(attendance, "attendance")
    rep, pairs = roster(source, grades, today, fmt)
    out = {"class": source["class"], "today": today, "from": start, "to": min(end or today, today), "ok": rep["ok"],
           "roster": rep, "add": [], "same": 0, "same_kinds": {"grade": 0, "absent": 0}, "absence_type": [], "conflicts": [], "only_in_mriia": [], "skipped": [],
           "invalid": source["invalid"] + source["errors"], "notes": source.get("notes", []),
           "skipped_marks": source.get("skipped_marks", 0), "thematic": [], "family_values": 0, "grades_off": 0, "mriia_dates_without_column": [],
           "mode": "thematic" if thematic else "current", "columns_to_add": [], "missing_students": [],
           "errors": [], "before": {"grades": grades, "attendance": attendance}}
    journal = Journal(grades, attendance)
    out["errors"] = journal.errors(source["class"])
    m = re.match(r"^(\d+)", source["class"])
    grades_off = bool(m) and int(m[1]) in fmt.get("grades_off_parallels", [])
    lo, hi = start or "0000-00-00", out["to"]
    if thematic:
        # placeholders: thematic columns also on later lessons of the table (no grades there yet)
        last = (end or "9999-12-31") if thematic.get("placeholders") else hi
        usable = columns_thematic(out, source, journal, shorts, lo, last, thematic)
    else:
        sheet_dates = {x["date"] for x in source["dates"]}
        out["mriia_dates_without_column"] = [d for d in sorted(journal.by_date) if lo <= d <= hi and d not in sheet_dates]
        usable = columns_current(out, source, journal, shorts, lo, hi, grades_off)
    for pair in pairs:
        compare_student(out, pair["student"], pair["mriia_student"], usable, journal, fmt, grades_off, thematic)
    out["missing_students"] = waiting_marks(source, rep, lo, hi, thematic)
    if thematic:
        drop_unused_columns(out, thematic.get("placeholders"))
    if out["errors"]:
        out["ok"] = False
    if not out["ok"]:
        out["add"] = []
        out["columns_to_add"] = []
    return out


# ---------- after writing ----------

def grade_state(grades):
    cols = grades["cols"]
    state = {}
    for p in grades["students"]:
        for j, score, flags in p["cells"]:
            state[(p["id"], cols[j][1], cols[j][2])] = (score, "a" in flags)
    return state


def no_absence_columns():
    """Header short names of the columns where Mriia does not show an absence: thematic, semester and adjusted."""
    config = thematic_config()
    return {*config["columns"], *config["semester"]}


def verify(pl, after_grades, after_attendance=None, stopped=False):
    """Differences between Mriia after writing and (before + planned additions).

    A new absence is expected in the current-grade columns of its lesson, not in no_absence_columns().
    stopped: writing stopped before the end. A cell of a planned addition that still shows its state from
    before is returned with not_entered: True; every other difference stays a problem."""
    check_page(after_grades, "grades")
    pending = [a for a in pl["add"] if a["kind"] == "grade" and a.get("score_group") is None]
    if pending:
        return [{"student_id": a["student_id"], "lesson": a["lesson"], "score_group": None, "expected": "a plan built after the column was created",
                 "found": "no column in the plan"} for a in pending]
    before = pl["before"]["grades"]
    was = grade_state(before)
    want = dict(was)
    without_absence = no_absence_columns()
    for a in pl["add"]:
        if a["kind"] == "grade":
            key = (a["student_id"], a["lesson"], a["score_group"])
            want[key] = (a["value"], want.get(key, (None, False))[1])
        else:
            for c in before["cols"]:
                if c[1] == a["lesson"] and c[3] not in without_absence:
                    key = (a["student_id"], c[1], c[2])
                    want[key] = (want.get(key, (None, False))[0], True)
    have = grade_state(after_grades)
    problems = []
    for key in sorted(set(want) | set(have)):
        w, h = want.get(key, (None, False)), have.get(key, (None, False))
        if w != h:
            item = {"student_id": key[0], "lesson": key[1], "score_group": key[2], "expected": list(w), "found": list(h)}
            if stopped and h == was.get(key, (None, False)):
                item["not_entered"] = True
            problems.append(item)
    if after_attendance is not None and pl["before"].get("attendance") is not None:
        check_page(after_attendance, "attendance")
        b_abs, _ = absences(pl["before"]["attendance"])
        a_abs, _ = absences(after_attendance)
        planned = {(a["student_id"], a["lesson"]) for a in pl["add"] if a["kind"] == "absent"}
        for key in sorted(set(b_abs) | set(a_abs) | planned):
            expected = key in b_abs or key in planned
            if expected != (key in a_abs) or (key in b_abs and b_abs[key] != a_abs.get(key)):
                item = {"student_id": key[0], "lesson": key[1], "attendance": True,
                        "expected": b_abs.get(key, "absent" if key in planned else None), "found": a_abs.get(key)}
                if stopped and key in planned and key not in b_abs and key not in a_abs:
                    item["not_entered"] = True
                problems.append(item)
    return problems


# ---------- the other way: Mriia -> table ----------

def pull(source, pl, fmt=None):
    """Cells of the table to fill with marks that are only in Mriia (plan: only_in_mriia).

    Only empty cells of matched students; the date's lesson column (the thematic column for a thematic plan).
    Nothing is written for a plan that is not ok."""
    fmt = fmt or load_format()
    thematic = pl.get("mode") == "thematic"
    out = {"class": source["class"], "sheet": source["sheet"], "mode": pl.get("mode", "current"), "ok": pl["ok"],
           "from": pl.get("from"), "to": pl.get("to"), "write": [], "skipped": [], "conflicts": len(pl.get("conflicts", [])),
           "dates_without_column": pl.get("mriia_dates_without_column", []),
           "students_not_in_table": [p["name"] for p in pl["roster"].get("only_in_mriia", [])],
           "errors": list(pl.get("errors", [])), "before": {"filled": source.get("filled")}}
    if "filled" not in source:
        out["errors"].append("the source has no filled cells: build it again with this version of the script")
    if out["errors"] or not pl["ok"]:
        out["ok"] = False
        return out
    rows = {p["student_id"]: p["row"] for p in pl["roster"]["pairs"]}
    cols = {}
    for d in source["dates"]:
        if d["thematic"] == thematic:
            cols[d["date"]] = d["col"]
    absent = {a.lower() for a in fmt["absent"]}
    for o in pl["only_in_mriia"]:  # absent: from the attendance page (any type); otherwise a score of the grades page
        where = {"date": o["date"], "name": o["name"], "student_id": o["student_id"], "mriia": o["mriia"]}
        row, col = rows.get(o["student_id"]), cols.get(o["date"])
        if row is None:
            out["skipped"].append({**where, "reason": "student_not_matched"})
            continue
        if col is None:
            out["skipped"].append({**where, "reason": "no_thematic_column" if thematic else "no_lesson_column"})
            continue
        cell = f"{col}{row}"
        value = str(o["mriia"]).strip()
        if value.isdigit() and fmt["grade_min"] <= int(value) <= fmt["grade_max"]:
            item = {"kind": "grade", "value": int(value)}
        elif not thematic and o.get("absent", value == "a" or value.lower() in absent):
            # an absence of Mriia is written as Mriia shows it ("N", ill, excused); an unknown type - as the absence mark
            item = {"kind": "absent", "value": absence_type(value, fmt) or fmt["absent"][0]}
        else:
            out["skipped"].append({**where, "cell": cell, "reason": "not_a_mark"})
            continue
        if cell in source["filled"]:
            out["skipped"].append({**where, "cell": cell, "reason": "cell_filled", "table": source["filled"][cell]})
            continue
        out["write"].append({**where, **item, "cell": cell, "range": f"'{source['sheet']}'!{cell}"})
    # an absence already in the table, of another type than in Mriia: the type is changed to the Mriia one (decision of 2026-12-11);
    # this is the only change of a filled cell - an absence stays an absence
    for a in [] if thematic else pl.get("absence_type", []):
        where = {"date": a["date"], "name": a["name"], "student_id": a["student_id"], "mriia": a["mriia"]}
        cell, now = a["cell"], source["filled"].get(a["cell"])
        if absence_type(now, fmt) is None or absence_type(now, fmt) != absence_type(a["table"], fmt):
            out["skipped"].append({**where, "cell": cell, "reason": "cell_changed", "table": now})
            continue
        out["write"].append({**where, "kind": "absent_type", "value": a["mriia"], "table": now, "cell": cell,
                             "range": f"'{source['sheet']}'!{cell}"})
    out["write"].sort(key=lambda w: (w["date"], int(re.sub(r"\D", "", w["cell"]))))
    # dates the plan could not compare: how many Mriia marks of matched students stay out of the table there
    grades = pl.get("before", {}).get("grades") or {"cols": [], "students": []}
    unmatched = {d: r for d, r in [(x, "no_column") for x in out["dates_without_column"]]
                 + [(s["date"], s["reason"]) for s in pl.get("skipped", []) if "name" not in s and s["reason"] in ("several_lessons", "grade_column_several")]}
    matched = set(rows)
    out["dates_not_compared"] = []
    for d, reason in sorted(unmatched.items()):
        js = {j for j, c in enumerate(grades["cols"]) if c[0] == d}
        marks = sum(1 for p in grades["students"] if p["id"] in matched
                    for j, score, flags in p["cells"] if j in js and (score is not None or "a" in flags))
        out["dates_not_compared"].append({"date": d, "reason": reason, "mriia_marks": marks})
    return out


def thematic_calc(source, today):
    """Thematic grades the table lacks, by the Mriia rule (knowledge base columns.md, "Recommended grades"): the mean
    of the student's current grades of the lessons after the previous thematic column up to the lesson of this one
    (inclusive), rounded to the nearest whole, a half up (9.5 -> 10, 9.33 -> 9). Only empty cells of thematic columns dated up to today, family form aside; a filled cell
    (a grade set by hand, e.g. of a thematic test) is never changed. Values, not formulas (journal-book.md, section 8).
    A student without current grades in the period has no grade by the rule: listed in no_grades for the teacher."""
    from fractions import Fraction
    out = {"class": source["class"], "sheet": source["sheet"], "mode": "thematic_calc", "today": today,
           "ok": not source.get("errors"), "errors": list(source.get("errors", [])), "write": [], "no_grades": [],
           "later": [], "kept": 0, "before": {"filled": source.get("filled")}}
    if "filled" not in source:
        out["errors"].append("the source has no filled cells: build it again with this version of the script")
        out["ok"] = False
    if not out["ok"]:
        return out
    cols = sorted((d["date"], d["col"]) for d in source["dates"] if d["thematic"])
    out["later"] = [d for d, _ in cols if d > today]
    for s in source["students"]:
        if s["family"]:
            continue
        prev = ""
        for d, col in cols:
            start, prev = prev, d
            cell = f"{col}{s['row']}"
            if d > today:
                continue
            if cell in source["filled"]:
                out["kept"] += 1
                continue
            got = [int(v["value"]) for day, v in sorted(s["values"].items()) if start < day <= d and v["kind"] == "grade"]
            where = {"date": d, "name": s["name"], "cell": cell}
            if not got:
                out["no_grades"].append(where)
                continue
            mean = Fraction(sum(got), len(got))
            out["write"].append({**where, "kind": "grade", "value": (2 * mean.numerator + mean.denominator) // (2 * mean.denominator),
                                 "grades": got, "range": f"'{source['sheet']}'!{cell}"})
    key = lambda w: (w["date"], int(re.sub(r"\D", "", w["cell"])))
    out["write"].sort(key=key)
    out["no_grades"].sort(key=key)
    return out


def text_thematic(tc):
    lines = [f"{tc['sheet']}: thematic grades by the Mriia rule, thematic columns up to {tc['today']}"]
    for e in tc["errors"]:
        lines.append(f"error: {e}")
    lines.append(f"to write ({len(tc['write'])}):")
    for w in tc["write"]:
        lines.append(f"  {w['date']} {w['cell']} {w['name']}: {w['value']} (mean of {', '.join(map(str, w['grades']))})")
    lines.append(f"filled already (set by hand or earlier), kept: {tc['kept']}")
    if tc["no_grades"]:
        lines.append(f"no current grades in the period - the teacher sets the grade ({len(tc['no_grades'])}):")
        for w in tc["no_grades"]:
            lines.append(f"  {w['date']} {w['cell']} {w['name']}")
    if tc["later"]:
        lines.append("thematic columns after today, not counted yet: " + ", ".join(tc["later"]))
    return "\n".join(lines)


def pull_diff(new, old):
    """Cells to write that differ between two pulls of the same class: (only in new, only in old)."""
    key = lambda w: (w["cell"], str(w["value"]))
    a, b = {key(w) for w in new["write"]}, {key(w) for w in old["write"]}
    return sorted(a - b), sorted(b - a)


def pull_verify(pl, after):
    """Differences between the class sheet after writing and (before + planned cells)."""
    if after.get("sheet") != pl["sheet"]:
        return [{"cell": None, "expected": pl["sheet"], "found": after.get("sheet")}]
    want = dict(pl["before"]["filled"])
    for w in pl["write"]:
        want[w["cell"]] = str(w["value"])
    have = after["filled"]
    return [{"cell": c, "expected": want.get(c), "found": have.get(c)}
            for c in sorted(set(want) | set(have)) if want.get(c) != have.get(c)]


def text_pull(pu):
    lines = [f"class {pu['class']} ({pu['sheet']}): Mriia -> table, {pu['mode']}, ok={pu['ok']}"]
    for e in pu["errors"]:
        lines.append(f"ERROR {e}")
    lines.append(f"write: {len(pu['write'])} (grades {sum(w['kind'] == 'grade' for w in pu['write'])}, "
                 f"absences {sum(w['kind'] == 'absent' for w in pu['write'])}, "
                 f"absence type changed {sum(w['kind'] == 'absent_type' for w in pu['write'])})")
    by_date = {}
    for w in pu["write"]:
        by_date.setdefault(w["date"], []).append(w)
    for d, items in sorted(by_date.items()):
        lines.append(f"  {d}: " + "; ".join(f"{w['name']} {w['value']}" + (f" (Mriia {w['mriia']})" if str(w["mriia"]) != str(w["value"]) else "")
                                            + (f" (table {w['table']})" if w["kind"] == "absent_type" else "")
                                            + f" [{w['cell']}]" for w in items))
    for s in pu["skipped"]:
        lines.append(f"skipped {s['reason']}: {s['date']} {s['name']} {s['mriia']}" + (f" ({s['cell']}: {s['table']})" if "table" in s else ""))
    if pu["conflicts"]:
        lines.append(f"conflicts (not changed, see the plan): {pu['conflicts']}")
    for x in pu.get("dates_not_compared", []):
        lines.append(f"not compared ({x['reason']}): {x['date']}, Mriia marks there: {x['mriia_marks']}")
    for n in pu["students_not_in_table"]:
        lines.append(f"Mriia student not in the table (marks not pulled): {n}")
    return "\n".join(lines)


# ---------- text output ----------

def text_plan(pl):
    lines = [f"class {pl['class']}: period {pl['from'] or 'start'}..{pl['to']}, ok={pl['ok']}" + (", THEMATIC grades" if pl.get("mode") == "thematic" else "")]
    r = pl["roster"]
    lines.append(f"students: {len(r['pairs'])} pairs ({sum(1 for p in r['pairs'] if p['kind'] != 'exact')} not exact), "
                 f"only in table {len(r['only_in_table'])}, only in Mriia {len(r['only_in_mriia'])}, ambiguous {len(r['ambiguous'])}")
    for p in r["pairs"]:
        if p["kind"] != "exact":
            lines.append(f"  {p['kind']} {p['score']}: {p['sheet']} = {p['mriia']}")
    for p in r["only_in_table"]:
        lines.append(f"  only in table: {p['name']}" + (" (in Mriia, not listed in the group)" if p["in_mriia_but_not_listed"] else ""))
    for p in r["only_in_mriia"]:
        lines.append(f"  only in Mriia: {p['name']}")
    for p in r["ambiguous"]:
        lines.append(f"  ambiguous: {p['name']} -> {', '.join(p['candidates'])}")
    if r.get("typo_with_extra"):
        lines.append("  typo pairs while Mriia has extra students: their marks wait until the teacher confirms the pairs")
    for e in pl["errors"]:
        lines.append(f"ERROR {e}")
    by_date = {}
    for a in pl["add"]:
        by_date.setdefault(a["date"], []).append(a)
    lines.append(f"add: {len(pl['add'])} (grades {sum(a['kind'] == 'grade' for a in pl['add'])}, absences {sum(a['kind'] == 'absent' for a in pl['add'])}); same {pl['same']}")
    for d, items in sorted(by_date.items()):
        lines.append(f"  {d}: " + "; ".join(f"{a['name']} {a['value']}" for a in items))
    for m in pl.get("missing_students", []):
        lines.append(("waits for the teacher to confirm the pair: " if m.get("reason") == "pair" else "waits for the Mriia group to be fixed: ")
                     + f"{m['sheet']} - grades {sum(x['kind'] == 'grade' for x in m['marks'])}, "
                     f"absences {sum(x['kind'] == 'absent' for x in m['marks'])}")
    for c in pl.get("columns_to_add", []):
        lines.append(f"column to add: {c['date']} lesson {c['lesson']}: {' / '.join(c['option'])}, counted in {' / '.join(c['include'])} (semester {c['semester']})"
                     + (" - placeholder, no grades yet" if c.get("placeholder") else ""))
    for a in pl.get("absence_type", []):
        lines.append(f"absence type differs: {a['date']} {a['name']} table {a['table']} Mriia {a['mriia']} ({a['cell']})")
    for c in pl["conflicts"]:
        lines.append(f"conflict {c['reason']}: {c['date']} {c['name']} table {c['table']} Mriia {c['mriia']} ({c['cell']})")
    for o in pl["only_in_mriia"]:
        lines.append(f"only in Mriia: {o['date']} {o['name']} {o['mriia']}")
    for s in pl["skipped"]:
        lines.append(f"skipped {s['reason']}: {s['date']}" + (f" {s['name']}" if "name" in s else "") + (f" {s['columns']}" if "columns" in s else ""))
    for i in pl["invalid"]:
        lines.append(f"invalid {i.get('problem')}: {i.get('cell')} {i.get('name', '')} {i.get('raw', '')}")
    for n in pl.get("notes", []):
        lines.append(f"note: {n['cell']} {n['date']} {n['name']}: {n['raw']}")
    if pl.get("skipped_marks"):
        lines.append(f"service marks not entered: {pl['skipped_marks']}")
    for x in pl.get("thematic", []):
        lines.append(f"thematic grade (not entered): {x['date']} {x['name']} {x['table']} ({x['cell']})")
    if pl.get("grades_off"):
        lines.append(f"grades not entered for this parallel (grades_off_parallels): {pl['grades_off']}")
    if pl["family_values"]:
        lines.append(f"family form: {pl['family_values']} values not entered")
    if pl["mriia_dates_without_column"]:
        lines.append("Mriia lessons without a table column: " + ", ".join(pl["mriia_dates_without_column"]))
    return "\n".join(lines)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    as_json, thematic, stopped = "--json" in argv, "--thematic" in argv, "--stopped" in argv
    absent_too = "--absent-too" in argv
    argv = [a for a in argv if a not in ("--json", "--thematic", "--stopped", "--absent-too")]
    out_path, argv = L.take_option(argv, "--out")
    start, argv = L.take_option(argv, "--from")
    end, argv = L.take_option(argv, "--to")
    today, argv = L.take_option(argv, "--today")
    expect, argv = L.take_option(argv, "--expect")
    start, end = period(start, end)
    today = iso_day(today, "--today") or date.today().isoformat()
    if not argv:
        print(__doc__)
        return 1
    cmd, args = argv[0], argv[1:]
    if cmd == "source" and len(args) == 2:
        data = read_source(args[0], args[1])
        text = json.dumps(data, ensure_ascii=False, indent=1)
        if out_path:
            Path(out_path).write_text(text, encoding="utf-8")
            print(f"{data['sheet']}: {len(data['students'])} students ({sum(s['family'] for s in data['students'])} family form), "
                  f"{len(data['dates'])} dates ({sum(d['thematic'] for d in data['dates'])} thematic), {len(data['invalid'])} invalid values, "
                  f"{len(data['notes'])} notes, {data['skipped_marks']} service marks, {len(data['errors'])} errors -> {out_path}")
        else:
            print(text)
        return 0
    if cmd == "roster" and len(args) == 2:
        rep, _ = roster(load_json(args[0]), load_json(args[1]), today)
        print(json.dumps(rep, ensure_ascii=False, indent=1) if as_json else text_plan({**plan_stub(rep), "roster": rep}))
        return 0 if rep["ok"] else 2
    if cmd == "plan" and len(args) in (2, 3):
        pl = plan(load_json(args[0]), load_json(args[1]), load_json(args[2]) if len(args) == 3 else None, start, end, today,
                  thematic={**thematic_config(), "absent_too": absent_too} if thematic else None)
        if out_path:
            Path(out_path).write_text(json.dumps(pl, ensure_ascii=False), encoding="utf-8")
        shown = {k: v for k, v in pl.items() if k != "before"}
        print(json.dumps(shown, ensure_ascii=False, indent=1) if as_json else text_plan(pl))
        return 0 if pl["ok"] else 2
    if cmd == "verify" and len(args) in (2, 3):
        found = verify(load_json(args[0]), load_json(args[1]), load_json(args[2]) if len(args) == 3 else None, stopped)
        problems = [p for p in found if not p.get("not_entered")]
        missing = [p for p in found if p.get("not_entered")]
        if as_json:
            print(json.dumps({"ok": not problems, "problems": problems, "not_entered": missing}, ensure_ascii=False, indent=1))
        else:
            done = "planned additions" if not stopped else "the planned additions entered so far"
            print(f"ok: Mriia = before + {done}" if not problems else f"{len(problems)} difference(s):")
            for p in problems:
                print(f"  student {p['student_id']} lesson {p['lesson']}{' attendance' if p.get('attendance') else ''}: expected {p['expected']}, found {p['found']}")
            if missing:
                print(f"not entered (writing stopped): {len(missing)}")
                for p in missing:
                    print(f"  student {p['student_id']} lesson {p['lesson']}{' attendance' if p.get('attendance') else ''}: planned {p['expected']}")
        return 0 if not problems else 3
    if cmd == "pull" and len(args) == 2:
        pu = pull(load_json(args[0]), load_json(args[1]))
        if out_path:
            Path(out_path).write_text(json.dumps(pu, ensure_ascii=False), encoding="utf-8")
        shown = {k: v for k, v in pu.items() if k != "before"}
        print(json.dumps(shown, ensure_ascii=False, indent=1) if as_json else text_pull(pu))
        if not pu["ok"]:
            return 2
        if expect:
            added, gone = pull_diff(pu, load_json(expect))
            for c, v in added:
                print(f"new since the preview: {c} {v}")
            for c, v in gone:
                print(f"gone since the preview: {c} {v}")
            if added or gone:
                return 4
            print("same as the preview")
        return 0
    if cmd == "thematic-calc" and len(args) == 1:
        tc = thematic_calc(load_json(args[0]), today)
        if out_path:
            Path(out_path).write_text(json.dumps(tc, ensure_ascii=False), encoding="utf-8")
        shown = {k: v for k, v in tc.items() if k != "before"}
        print(json.dumps(shown, ensure_ascii=False, indent=1) if as_json else text_thematic(tc))
        return 0 if tc["ok"] else 2
    if cmd == "pull-verify" and len(args) == 2:
        problems = pull_verify(load_json(args[0]), load_json(args[1]))
        if as_json:
            print(json.dumps({"ok": not problems, "problems": problems}, ensure_ascii=False, indent=1))
        else:
            print("ok: table = before + planned cells" if not problems else f"{len(problems)} difference(s):")
            for p in problems:
                print(f"  {p['cell']}: expected {p['expected']}, found {p['found']}")
        return 0 if not problems else 3
    print(__doc__)
    return 1


def plan_stub(rep):
    return {"class": rep["class"], "from": None, "to": "", "ok": rep["ok"], "errors": [], "add": [], "same": 0,
            "conflicts": [], "only_in_mriia": [], "skipped": [], "invalid": [], "family_values": 0, "mriia_dates_without_column": []}


if __name__ == "__main__":
    sys.exit(main())
