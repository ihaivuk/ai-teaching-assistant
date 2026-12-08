#!/usr/bin/env python3
"""Annual grades of students by subject, one file per school year.

The file holds student names and grades, so it lives in the iCloud root folder only
(grades_dir/annual_grades_file of data/config/storage.md), never in the repository.
Tables of students: the first columns are 'columns' of the front matter by position
(student name, class of that school year), every other column is a subject named in the
table header. A cell is 'value (teacher)': the value is an annual grade (1-12 or the
'not_assessed' value) or, in grades 3-4, levels of the result groups one by one (keys of
'levels' of the front matter, a dash for a group without a level); the teacher who gave
it in brackets, short, and after a comma the subgroup ('group_prefix' of the front matter,
then the number or the subgroup name in quotes) when the class was split; '(teacher)' alone -
the subject was taught but has no annual grade; an empty cell - no such subject.
The table whose header is 'teachers_columns' of the front matter: short name | full name |
subjects (by position). The table whose header is 'absences_columns': student | class |
lessons missed | of them unexcused | ill | excused | remarks | by subject (text), for the
period 'absences_period'.

Usage:
  python3 scripts/annual_grades.py student <name> [--year YYYY-YY]   # surname, part of the name
  python3 scripts/annual_grades.py class <class> [--year YYYY-YY] [--now]   # class of that year;
      # --now: the class as it is called this school year (9-B now -> 8-B of 2025-26)
  python3 scripts/annual_grades.py years
  python3 scripts/annual_grades.py stats [<class>|<grade>|all] [--subject S] [--now]   # per class and
      # subject: bands 1-3/4-6/7-9/10-12, mean, success (4-12) and quality (7-12) shares; grades 3-4:
      # counts of the levels; totals per subject over the classes picked
  python3 scripts/annual_grades.py attention [<class>|<grade>|all] [--subject S] [--now]
      [--low N] [--spread N] [--missed N] [--unexcused N] [--remarks N]   # students to look at:
      # grades <= low, not assessed, the first (initial) level, taught without an annual grade,
      # a spread of grades >= spread, absences or remarks >= the limits (not with --subject)
  python3 scripts/annual_grades.py roster [<class>] [--semester S]   # the teacher's subgroups of the
      # semester (students.py lists, today's by default) with the record of the year asked;
      # class - as it is called now; not found: the same name in another class, or 'maybe' -
      # the same surname in the grade of that year

Output: JSON. Default year: the newest file. Set ATA_LIB to override the root folder.
"""
import json
import re
import sys

import class_supervisors as C
import lessons as L
import profiles as P
import students as S

DEFAULTS = {"grades_dir": "grades", "annual_grades_file": "annual-grades_{school_year}.md"}
DASHES = "-\u2013\u2014"
CELL_RE = re.compile(r"^(.*?)\s*\(([^()]*)\)\s*$")


def settings():
    fm = P.storage()[0]
    return {k: fm.get(k) or v for k, v in DEFAULTS.items()}


def find_years(root, cfg):
    """{school year: path} of the annual grade files."""
    folder = root / cfg["grades_dir"]
    pat = C.pattern_re(cfg["annual_grades_file"], "school_year")
    return {pat.match(p.name)[1]: p for p in sorted(folder.glob("*.md")) if folder.is_dir() and pat.match(p.name)}


def parse_levels(value):
    """{key: name} of the front matter field 'levels': '{A: one, B: two}' or a dict."""
    if isinstance(value, dict):
        return {str(k): str(v) for k, v in value.items()}
    out = {}
    for part in str(value or "").strip().strip("{}").split(","):
        if ":" in part:
            k, v = part.split(":", 1)
            out[k.strip()] = v.strip()
    return out


def is_levels(value, levels):
    marks = value.split()
    return bool(levels) and bool(marks) and all(m in levels or m in DASHES for m in marks) \
        and any(m in levels for m in marks)


def split_cell(cell, prefix=""):
    """(value, teacher, subgroup) of a cell 'value (teacher, <prefix>subgroup)'."""
    m = CELL_RE.match(cell)
    if not m:
        return cell.strip(), "", ""
    who = [w.strip() for w in m[2].split(",")]
    group = ", ".join(who[1:]).strip()
    if prefix and group.startswith(prefix.strip()):
        group = group[len(prefix.strip()):].strip()
    return m[1].strip(), who[0], group  # a name in quotes: the number is unclear


def is_table(header, cols):
    return bool(cols) and [C.norm_text(h) for h in header[:len(cols)]] == [C.norm_text(str(c)) for c in cols]


def as_int(s):
    return int(s) if str(s).strip().isdigit() else 0


def absences_of(r):
    """Absences row by position: name, class, missed, unexcused, ill, excused, remarks, by subject."""
    cells = list(r) + [""] * (8 - len(r))
    return {"missed": as_int(cells[2]), "unexcused": as_int(cells[3]), "ill": as_int(cells[4]),
            "excused": as_int(cells[5]), "remarks": as_int(cells[6]), "by_subject": cells[7]}


def load(path):
    """(front matter, students, teachers {short: full name}).

    A student: name, class, grade, letter, grades {subject: value}, teachers {subject: full
    name}, groups {subject: subgroup}, no_grade [subjects taught without an annual grade],
    levels, absences (or None when the file has no such table).
    """
    text = path.read_text(encoding="utf-8")
    fm = L.frontmatter(text)
    fixed = len(fm.get("columns") or [None, None])
    levels = parse_levels(fm.get("levels"))
    listed = lambda k: fm.get(k) if isinstance(fm.get(k), list) else []
    tcols, acols = listed("teachers_columns"), listed("absences_columns")
    prefix = str(fm.get("group_prefix") or "")
    found = C.header_tables(text)
    teachers = {r[0]: (r[1] if len(r) > 1 and r[1] else r[0])
                for header, rows in found if is_table(header, tcols) for r in rows if r and r[0]}
    absences = {(r[0], r[1]): absences_of(r)
                for header, rows in found if is_table(header, acols) for r in rows if len(r) >= 2 and r[0]}
    students = []
    for header, rows in found:
        if is_table(header, tcols) or is_table(header, acols):
            continue
        subjects = header[fixed:]
        for r in rows:
            if len(r) < 2 or not r[0]:
                continue
            m = re.match(r"^(\d{1,2})-(.+)$", r[1])
            grades, taught, groups = {}, {}, {}
            for s, cell in zip(subjects, r[fixed:]):
                value, short, group = split_cell(cell, prefix)
                if value:
                    grades[s] = value
                if short:
                    taught[s] = teachers.get(short, short)
                if group:
                    groups[s] = group
            students.append({"name": r[0], "class": r[1], "grade": int(m[1]) if m else None,
                             "letter": m[2] if m else None, "grades": grades, "teachers": taught,
                             "groups": groups, "no_grade": [s for s in taught if s not in grades],
                             "levels": any(is_levels(v, levels) for v in grades.values()),
                             "absences": absences.get((r[0], r[1])) if acols else None})
    return fm, students, teachers


def current_year():
    try:
        return C.school_year()
    except SystemExit:
        return None


def with_now(s, shift):
    """Class of the student this school year: shift years later; past 11 - graduated."""
    s = dict(s)
    if s["grade"] is None or shift is None:
        s["class_now"], s["graduated"] = None, False
    elif s["grade"] + shift > 11:
        s["class_now"], s["graduated"] = None, True
    else:
        s["class_now"], s["graduated"] = f"{s['grade'] + shift}-{s['letter']}", False
    return s


def open_year(year=None):
    """(root, school year, front matter, students, years since then, the common part of the output)."""
    root = P.find_root()
    if not root:
        sys.exit("Root folder not found: see root_candidates in data/config/storage.md")
    cfg = settings()
    years = find_years(root, cfg)
    if not years:
        sys.exit(f"No annual grades file in {root / cfg['grades_dir']} ({cfg['annual_grades_file']})")
    chosen = year or max(years)
    if chosen not in years:
        sys.exit(f"No annual grades for {chosen}; there are: {', '.join(sorted(years))}")
    fm, students, _ = load(years[chosen])
    cur = current_year()
    shift = int(cur[:4]) - int(chosen[:4]) if cur else None
    out = {"file": str(years[chosen].relative_to(root)), "school_year": chosen, "current_year": cur,
           "years_since": shift, "not_assessed": fm.get("not_assessed"),
           "levels": parse_levels(fm.get("levels")), "absences_period": fm.get("absences_period")}
    return root, chosen, fm, students, shift, out


def select(students, arg, shift=None, now=False):
    """(students of a class, a grade or all ('all' or empty), the class or grade of that year)."""
    if not arg or arg.strip().lower() == "all":
        return list(students), None
    grade, letter = C.parse_class(arg)
    if now:
        if shift is None:
            sys.exit("Today's school year is unknown: give the class of that year without --now")
        grade -= shift
    then = f"{grade}-{letter}" if letter else str(grade)
    return [s for s in students if s["grade"] == grade and (letter is None or s["letter"] == letter)], then


def run(cmd, arg, year=None, now=False):
    if cmd == "years":
        root = P.find_root()
        if not root:
            sys.exit("Root folder not found: see root_candidates in data/config/storage.md")
        cfg = settings()
        years = find_years(root, cfg)
        if not years:
            sys.exit(f"No annual grades file in {root / cfg['grades_dir']} ({cfg['annual_grades_file']})")
        return {"years": sorted(years), "files": [str(years[y].relative_to(root)) for y in sorted(years)]}
    _, _, _, students, shift, out = open_year(year)
    out["query"] = arg
    if cmd == "student":
        picked = [s for s in students if C.name_matches(arg, s["name"])]
    else:
        picked, then = select(students, arg, shift, now)
        if now:
            out["class_then"] = then
        out["whole_grade"] = C.parse_class(arg)[1] is None
    out["matches"] = [with_now(s, shift) for s in picked]
    out["found"] = bool(picked)
    return out


# ---------- statistics ----------
BANDS = (("initial", 1, 3), ("medium", 4, 6), ("sufficient", 7, 9), ("high", 10, 12))


def number(value):
    return int(value) if str(value).strip().isdigit() else None


def class_order(s):
    return (s["grade"] or 0, s["letter"] or "", C.norm_text(s["name"]))


def subjects_of(students, query=None):
    """Subjects in the order of the file; only those matching the query words when given."""
    seen = []
    for s in students:
        for subj in list(s["grades"]) + list(s["teachers"]):
            if subj not in seen:
                seen.append(subj)
    return [x for x in seen if not query or C.subject_matches(query, x)]


def grade_stats(values, not_assessed):
    """Counts, bands, mean, success (4-12) and quality (7-12) shares of a list of cell values."""
    nums = [number(v) for v in values if number(v) is not None]
    na = sum(1 for v in values if not_assessed and C.norm_text(v) == C.norm_text(not_assessed))
    total = len(nums) + na
    bands = {name: sum(1 for n in nums if lo <= n <= hi) for name, lo, hi in BANDS}
    share = lambda k: round(100 * k / total, 1) if total else None
    return {"graded": total, "numbers": len(nums), "not_assessed": na,
            "mean": round(sum(nums) / len(nums), 2) if nums else None, "bands": bands,
            "success_pct": share(len(nums) - bands["initial"]), "quality_pct": share(bands["sufficient"] + bands["high"]),
            "min": min(nums) if nums else None, "max": max(nums) if nums else None}


def level_stats(values, levels):
    """Counts of each level over all result groups, and students with at least one of each."""
    marks = [v.split() for v in values]
    return {"students": len(marks),
            "marks": {k: sum(m.count(k) for m in marks) for k in levels},
            "students_with": {k: sum(1 for m in marks if k in m) for k in levels}}


def stats(students, query=None, not_assessed=None, levels=None):
    """Rows per class and subject, then totals per subject over the classes picked."""
    rows, totals = [], []
    subjects = subjects_of(students, query)
    by_class = {}
    for s in sorted(students, key=class_order):
        by_class.setdefault(s["class"], []).append(s)
    for subj in subjects:
        every = []
        for cls, group in by_class.items():
            vals = [s["grades"][subj] for s in group if subj in s["grades"]]
            taught = sum(1 for s in group if subj in s["teachers"] or subj in s["grades"])
            if not taught:
                continue
            every.extend(vals)
            kind = "levels" if any(s["levels"] for s in group) else "grades"
            row = {"class": cls, "subject": subj, "kind": kind, "students": taught, "no_grade": taught - len(vals),
                   "teachers": sorted({s["teachers"][subj] for s in group if subj in s["teachers"]})}
            row.update(level_stats(vals, levels) if kind == "levels" else grade_stats(vals, not_assessed))
            rows.append(row)
        if len({r["class"] for r in rows if r["subject"] == subj}) > 1:
            kinds = {r["kind"] for r in rows if r["subject"] == subj}
            for kind in sorted(kinds):
                vals = [s["grades"][subj] for s in students if subj in s["grades"] and (s["levels"] == (kind == "levels"))]
                tot = {"class": None, "subject": subj, "kind": kind,
                       "classes": sorted({r["class"] for r in rows if r["subject"] == subj and r["kind"] == kind},
                                         key=lambda c: (int(c.split("-")[0]), c))}
                tot.update(level_stats(vals, levels) if kind == "levels" else grade_stats(vals, not_assessed))
                totals.append(tot)
    return rows, totals


# ---------- students who need attention ----------
THRESHOLDS = {"low": 3, "spread": 7, "missed": 80, "unexcused": 40, "remarks": 5}


def attention(students, limits, query=None, not_assessed=None, levels=None):
    """Students with a reason to look at them, each reason with what it is about."""
    initial = next(iter(levels), None) if levels else None
    out = []
    for s in sorted(students, key=class_order):
        subj_ok = lambda x: not query or C.subject_matches(query, x)
        reasons = []
        nums = {k: number(v) for k, v in s["grades"].items() if number(v) is not None}
        for k, v in s["grades"].items():
            if not subj_ok(k):
                continue
            if k in nums and nums[k] <= limits["low"]:
                reasons.append({"reason": "low", "subject": k, "value": v})
            elif not_assessed and C.norm_text(v) == C.norm_text(not_assessed):
                reasons.append({"reason": "not_assessed", "subject": k, "value": v})
            elif s["levels"] and initial and initial in v.split():
                reasons.append({"reason": "initial_level", "subject": k, "value": v})
        for k in s["no_grade"]:
            if subj_ok(k):
                reasons.append({"reason": "no_grade", "subject": k})
        if not query and len(nums) >= 2 and max(nums.values()) - min(nums.values()) >= limits["spread"]:
            hi = max(nums, key=nums.get)
            lo = min(nums, key=nums.get)
            reasons.append({"reason": "spread", "value": nums[hi] - nums[lo],
                            "high": {hi: nums[hi]}, "low": {lo: nums[lo]}})
        a = s.get("absences")
        if a and not query:
            for key in ("missed", "unexcused", "remarks"):
                if a[key] >= limits[key]:
                    reasons.append({"reason": key, "value": a[key]})
        if reasons:
            out.append({"name": s["name"], "class": s["class"], "grade": s["grade"], "letter": s["letter"],
                        "grades": s["grades"], "absences": a, "reasons": reasons})
    return out


# ---------- the teacher's subgroups now, with last year's grades ----------
def roster(students, lists, shift, cls=None):
    """Classes of the teacher's lists (one or all): each student with the record of the year asked."""
    by_name = {}
    for s in students:
        by_name.setdefault(C.norm_text(s["name"]), []).append(s)
    want = S.norm_class(cls) if cls else None
    out = []
    for name_cls, info in lists["classes"].items():
        if want and name_cls != want:
            continue
        grade, letter = C.parse_class(name_cls)
        then = f"{grade - shift}-{letter}" if shift is not None else None
        rows = []
        for n in info["students"]:
            hits = by_name.get(C.norm_text(n), [])
            same = [h for h in hits if h["class"] == then]
            row = {"name": n, "found": bool(same), "record": same[0] if same else None,
                   "other_class": [h["class"] for h in hits if h["class"] != then], "maybe": []}
            if not hits:
                surname = C.name_tokens(n)[:1]
                row["maybe"] = [{"name": s["name"], "class": s["class"]} for s in students
                                if surname and s["grade"] == grade - (shift or 0)
                                and C.name_tokens(s["name"])[:1] == surname]
            rows.append(row)
        out.append({"class": name_cls, "class_then": then, "group": info["group"], "students": rows,
                    "found": sum(1 for r in rows if r["found"]), "count": len(rows)})
    return out


def main(argv):
    year, argv = L.take_option(argv, "--year")
    sem, argv = L.take_option(argv, "--semester")
    subject, argv = L.take_option(argv, "--subject")
    limits = dict(THRESHOLDS)
    for key in THRESHOLDS:
        val, argv = L.take_option(argv, "--" + key)
        if val is not None:
            if not val.isdigit():
                sys.exit(f"--{key} needs a number")
            limits[key] = int(val)
    now = "--now" in argv
    argv = [a for a in argv if a != "--now"]
    commands = ("student", "class", "years", "stats", "attention", "roster")
    if not argv or argv[0] not in commands or (argv[0] in ("student", "class") and len(argv) < 2):
        sys.exit(__doc__)
    cmd, arg = argv[0], " ".join(argv[1:])
    if cmd in ("student", "class", "years"):
        out = run(cmd, arg, year, now)
    else:
        _, _, fm, students, shift, out = open_year(year)
        levels = parse_levels(fm.get("levels"))
        if cmd == "roster":
            lists = S.load(sem)
            out.update(semester=lists["semester"], classes=roster(students, lists, shift, arg or None))
            if arg and not out["classes"]:
                out["error"] = f"{arg}: no such class in the lists of {lists['semester']}"
        else:
            picked, then = select(students, arg, shift, now)
            out.update(query=arg or "all", class_then=then, subject=subject,
                       subjects=subjects_of(picked, subject), found=bool(picked))
            if cmd == "stats":
                out["rows"], out["totals"] = stats(picked, subject, fm.get("not_assessed"), levels)
            else:
                out["thresholds"] = limits
                out["students"] = attention(picked, limits, subject, fm.get("not_assessed"), levels)
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
