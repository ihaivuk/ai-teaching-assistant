#!/usr/bin/env python3
"""Validate data files before skills use them.

Usage:
  python3 scripts/validate.py          # exit code 1 if there are errors

ERROR   - data is broken; skills must not run on it.
WARNING - data is valid but something deserves a look.

No language-specific literals: vocabulary comes from the data files' front matter,
tables are read by column position. See docs/FORMAT.md.
"""
import re
import sys
import datetime as dt
from pathlib import Path

import lessons as L

DATA = L.DATA
ROOT = L.REPO
ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TIME = re.compile(r"^(\d{2}):(\d{2})\u2013(\d{2}):(\d{2})$")
DATE_KEYS = ("valid_from", "valid_to", "week_count_from", "updated")
SCHEDULE_NOTICE_DAYS = 30   # how long before a term its missing schedule file is reported

errors, warnings = [], []


def rel(path):
    """Path relative to the repository root when it is inside it."""
    try:
        return path.relative_to(ROOT)
    except ValueError:
        return path


def err(path, msg):
    errors.append(f"{rel(path)}: {msg}")


def warn(path, msg):
    warnings.append(f"{rel(path)}: {msg}")


def is_date(s):
    if not ISO.match(s or ""):
        return False
    try:
        dt.date.fromisoformat(s)
        return True
    except ValueError:
        return False


def tables(text):
    """List of tables; each table is (header cells, [(line no, cells), ...])."""
    out, cur = [], None
    for no, line in enumerate(text.splitlines(), 1):
        if not line.startswith("|"):
            cur = None
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cur is None:
            cur = (cells, [])
            out.append(cur)
        elif re.match(r"^\|\s*:?-", line):
            continue
        else:
            cur[1].append((no, cells))
    return out


def check_common(path, text, required):
    fm = L.frontmatter(text)
    if not fm:
        err(path, "missing YAML front matter")
        return fm
    for key in required:
        if key not in fm:
            err(path, f"front matter: missing '{key}'")
    for key in DATE_KEYS:
        if key in fm and fm[key] not in ("null", "") and not is_date(fm[key]):
            err(path, f"front matter: '{key}' is not a YYYY-MM-DD date: {fm[key]}")
    for header, rows in tables(text):
        for no, cells in rows:
            if len(cells) != len(header):
                err(path, f"line {no}: {len(cells)} cells, header has {len(header)}")
    return fm


# ---------- config ----------
def load_config():
    path = L.TEACHER   # data/config/teacher.yaml, or data/tracks/<track>/config/teacher.yaml
    for no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        m = re.match(r"^online_lesson_link:\s*(.*?)\s*(?:#.*)?$", line)
        if m and not re.fullmatch(r"https://\S+", m[1]):
            err(path, f"line {no}: online_lesson_link must be one https:// link (got '{m[1]}')")
    viber = L.read_teacher(path)["fields"].get("viber_link")
    if viber is not None and not re.fullmatch(r"https://\S+", viber) or viber and viber.count("{number}") != 1:
        err(path, f"viber_link must be one https:// link with '{{number}}' once (got '{viber}')")
    parallels = {par: {"classes": rows} for par, rows in L.read_teacher(path)["parallels"].items()}
    seen = {}
    for par, info in parallels.items():
        for c in info["classes"]:
            name = c.get("class")
            if not name:
                err(path, f"line {c['line']}: class row without 'class'")
                continue
            if name in seen:
                err(path, f"line {c['line']}: class {name} listed twice")
            seen[name] = par
            for key in ("group", "students"):
                if c.get(key) is not None and not str(c[key]).isdigit():
                    err(path, f"line {c['line']}: class {name}: {key} must be a number or null")
    return path, parallels, seen


# ---------- calendar ----------
def check_calendar(year):
    path = DATA / f"calendar/{year}.md"
    if not path.exists():
        err(path, "calendar file not found")
        return None, []
    text = path.read_text(encoding="utf-8")
    fm = check_common(path, text, ("school_year", "week_count_from", "off_types", "semester_type", "types", "statuses"))
    types, statuses = set(fm.get("types", [])), set(fm.get("statuses", []))
    semesters = []
    for header, rows in tables(text):
        for no, c in rows:
            if len(c) < 5:
                continue
            kind, name, start, end, status = c[:5]
            if types and kind not in types:
                err(path, f"line {no}: unknown type '{kind}'")
            if statuses and status not in statuses:
                err(path, f"line {no}: unknown status '{status}'")
            if not is_date(start) or not is_date(end):
                err(path, f"line {no}: start/end must be YYYY-MM-DD")
                continue
            if start > end:
                err(path, f"line {no}: start is after end")
            if kind == fm.get("semester_type"):
                semesters.append((L.date(start), L.date(end), name))
    semesters.sort()
    for a, b in zip(semesters, semesters[1:]):
        if b[0] <= a[1]:
            err(path, f"semesters overlap: {a[2]} / {b[2]}")
    return fm, semesters


def check_missing_schedules(today=None):
    """Warn about a term that has started or starts soon and has no schedule file: the scripts stop on its dates."""
    today = today or dt.date.today()
    for sem, name, start, end in L.calendar_terms():
        if start - dt.timedelta(days=SCHEDULE_NOTICE_DAYS) <= today <= end and L.missing_schedule(start):
            warn(L.schedule_path(sem), f"no schedule for '{name}' ({start}..{end}): the scripts give no lessons on its dates")


# ---------- schedule ----------
def check_schedule(path, config_classes, semesters):
    text = path.read_text(encoding="utf-8")
    fm = check_common(path, text, ("school_year", "semester", "valid_from", "valid_to", "week_count_from", "mark_even", "mark_odd"))
    marks = {fm.get("mark_even", "").rstrip("."), fm.get("mark_odd", "").rstrip(".")}
    classes, prev_end, prev_n = set(), None, 0
    found = tables(text)
    if len(found) > 2:
        err(path, f"expected the grid and at most one table of timetable changes, found {len(found)} tables")
    for header, rows in found[:1]:
        for no, c in rows:
            if len(c) < 7:
                continue
            if not c[0].isdigit() or int(c[0]) != prev_n + 1:
                err(path, f"line {no}: lesson numbers must be 1, 2, 3, ... (got '{c[0]}')")
            prev_n = int(c[0]) if c[0].isdigit() else prev_n
            m = TIME.match(c[1])
            if not m:
                err(path, f"line {no}: time must be HH:MM\u2013HH:MM (got '{c[1]}')")
            else:
                start, end = m[1] + m[2], m[3] + m[4]
                if start >= end:
                    err(path, f"line {no}: lesson ends before it starts")
                if prev_end and start < prev_end:
                    err(path, f"line {no}: overlaps the previous lesson")
                prev_end = end
            for cell in c[2:7]:
                for entry in filter(None, (e.strip() for e in cell.split(","))):
                    em = re.match(r"^(\S+)(?:\s*\((\S+?)\.?\))?$", entry)
                    if not em:
                        err(path, f"line {no}: cannot parse '{entry}'")
                        continue
                    if em[2] and em[2] not in marks:
                        err(path, f"line {no}: unknown parity mark in '{entry}'")
                    classes.add(em[1])
    if len(found) > 1:
        check_school_changes(path, fm, found[0], found[1])
    for c in sorted(classes - set(config_classes)):
        err(path, f"class {c} is not in config/teacher.yaml")
    for c in sorted(set(config_classes) - classes):
        warn(path, f"class {c} from config has no lessons in the schedule")
    if is_date(fm.get("valid_from", "")) and is_date(fm.get("valid_to", "")):
        vf, vt = L.date(fm["valid_from"]), L.date(fm["valid_to"])
        if not any(s <= vf and vt <= e for s, e, _ in semesters):
            err(path, "valid_from..valid_to is not inside one semester of the calendar")
    return fm


def check_school_changes(path, fm, grid, changes):
    """Second table of a schedule file: changes of the school timetable during the term.

    Columns: from date, day, slot, class, new day, new slot, note. The class must have a
    lesson in the grid on that day and slot; the new day and slot must be in the grid.
    """
    header, rows = changes
    if len(header) != 7:
        err(path, f"timetable changes: table must have 7 columns, has {len(header)}")
        return
    days, slots = grid[0][2:7], {c[0] for _, c in grid[1]}
    term = (fm.get("valid_from", ""), fm.get("valid_to", ""))
    for no, c in rows:
        if len(c) != 7:
            err(path, f"line {no}: timetable change must have 7 cells")
            continue
        day, wd, n, cls, to_wd, to_n, _ = c
        if not is_date(day) or not term[0] <= day <= term[1]:
            err(path, f"line {no}: '{day}' is not a date of the term {term[0]}..{term[1]}")
        if wd not in days or (to_wd and to_wd not in days):
            err(path, f"line {no}: day must be one of {', '.join(days)}")
            continue
        if n not in slots or (to_n and to_n not in slots):
            err(path, f"line {no}: lesson number must be one of the grid rows")
            continue
        if not to_wd and not to_n:
            err(path, f"line {no}: give a new day or a new lesson number")
        cell = next(c2[2 + days.index(wd)] for _, c2 in grid[1] if c2[0] == n)
        if cls not in [re.split(r"\s*\(", e.strip())[0] for e in cell.split(",") if e.strip()]:
            err(path, f"line {no}: {cls} has no lesson on {wd}, lesson {n} in the grid")


# ---------- exceptions ----------
def check_exceptions(path, sfm, config_classes):
    """Format of data/exceptions/<schedule file>: no lessons are computed here."""
    text = path.read_text(encoding="utf-8")
    fm = check_common(path, text, ("semester", "all_marker") + tuple(f"action_{a}" for a in L.ACTIONS))
    kinds = {fm.get(f"action_{a}"): a for a in L.ACTIONS}
    rows_n = len(sfm.get("_times", {})) or 7
    term = (sfm.get("valid_from", ""), sfm.get("valid_to", ""))
    seen = set()
    for header, rows in tables(text):
        if len(header) != 7:
            err(path, f"table must have 7 columns, has {len(header)}")
            continue
        for no, c in rows:
            if len(c) != 7:
                continue
            day, slot, who, action, to_day, to_slot, _ = c
            kind = kinds.get(action)
            if kind is None:
                err(path, f"line {no}: unknown action '{action}'")
            for label, d in (("date", day), ("new date", to_day)):
                if d and not is_date(d):
                    err(path, f"line {no}: {label} must be YYYY-MM-DD (got '{d}')")
                elif d and is_date(term[0]) and is_date(term[1]) and not term[0] <= d <= term[1]:
                    err(path, f"line {no}: {label} {d} is outside the term {term[0]}..{term[1]}")
            if not day:
                err(path, f"line {no}: date is required")
            for label, n in (("slot", slot), ("new slot", to_slot)):
                if n and not (n.isdigit() and 1 <= int(n) <= rows_n):
                    err(path, f"line {no}: {label} must be a lesson number 1..{rows_n} (got '{n}')")
            if who == fm.get("all_marker"):
                if kind not in ("cancel", "online"):
                    err(path, f"line {no}: '{who}' is allowed only with '{fm.get('action_cancel')}' or '{fm.get('action_online')}'")
            else:
                names = [x.strip() for x in who.split(",") if x.strip()]
                if not names:
                    err(path, f"line {no}: class is required")
                for name in names:
                    if name not in config_classes:
                        err(path, f"line {no}: class {name} is not in config/teacher.yaml")
                    # moves refer to the schedule, other rows to lessons after moves; 'online' is a format
                    # of the lesson and may go together with a merge
                    key = (day, slot, name, "move" if kind == "move" else "online" if kind == "online" else "lesson")
                    if key in seen:
                        err(path, f"line {no}: second row for {name} on {day} slot {slot or '*'}")
                    seen.add(key)
            if kind == "move" and not to_day:
                err(path, f"line {no}: new date is required for '{action}'")
            if kind != "move" and (to_day or to_slot):
                err(path, f"line {no}: new date and slot are only for '{fm.get('action_move')}'")


def check_exception_matches(path, sfm, slots, off, config_classes):
    """Every exception row must hit a real lesson; moved lessons must not collide."""
    exc = sfm["_exceptions"]
    before = {c: [(d, s["n"]) for d, s in L.scheduled(c, sfm, slots, off)] for c in config_classes}
    after = {c: [(d, s["n"], k) for k, d, s in L.class_lessons(c, sfm, slots, off)] for c in config_classes}
    for e in exc:
        where = f"{e['date']} slot {e['slot'] or '*'}"
        targets = config_classes if e["classes"] is None else e["classes"]
        hits_all = 0
        for c in targets:
            pool = before[c] if e["action"] == "move" else [(d, n) for d, n, _ in after[c]]
            hits = [x for x in pool if L.matches(e, c, x[0], x[1])]
            hits_all += len(hits)
            if not hits and e["classes"] is not None:
                err(path, f"{c}: no lesson on {where} for '{e['action']}' (check date, slot, week parity, earlier moves)")
            elif len(hits) > 1 and e["action"] not in ("cancel", "online"):
                err(path, f"{c}: {len(hits)} lessons on {e['date']}; give the slot number")
        if e["classes"] is None and not hits_all:
            err(path, f"no lessons on {where} for '{e['action']}'")
        if e["action"] == "move" and e["to_date"]:
            if e["to_date"].weekday() > 4 or any(s <= e["to_date"] <= t for s, t in off):
                warn(path, f"lesson moved to {e['to_date']}, a day without lessons in the calendar")
    busy = {}
    for c, items in after.items():
        for d, n, k in items:
            if k is not None:
                busy.setdefault((d, n), []).append(c)
    for (d, n), cs in sorted(busy.items()):
        if len(cs) > 1:
            warn(path, f"{d} slot {n}: {', '.join(sorted(cs))} at the same time")


# ---------- thematic plans ----------
def plan_end(path):
    """(last lesson number, its unit number) of a plan, or None."""
    if not path.exists():
        return None
    _, topics = L.load_plan(path)
    if not topics:
        return None
    last = max(topics)
    unit = topics[last][0]
    return last, unit[0] if unit else 0


def check_plan(path, parallels, prev=None):
    """prev - (last lesson, last unit) of the previous semester's plan: numbering continues it."""
    text = path.read_text(encoding="utf-8")
    fm = check_common(path, text, ("subject", "grade", "classes", "school_year", "semester", "lessons"))
    expected, unit, numbers = (prev[0] + 1 if prev else 1), None, []
    allowed_units = {prev[1], prev[1] + 1} if prev else {1}
    for no, line in enumerate(text.splitlines(), 1):
        m = re.match(r"^\*\*\S+ (\d+)\. (.+)\*\*$", line)
        if m:
            unit = int(m[1])
            if unit not in allowed_units:
                want = " or ".join(str(u) for u in sorted(allowed_units))
                err(path, f"line {no}: unit {unit}, expected {want}")
            allowed_units = {unit + 1}
            continue
        m = re.match(r"^\|\s*(\d+)\s*\|(.*)$", line)
        if m:
            n = int(m[1])
            if unit is None:
                err(path, f"line {no}: lesson {n} is not under a unit line")
            if n != expected:
                err(path, f"line {no}: lesson {n}, expected {expected}")
            expected = n + 1
            numbers.append(n)
            topic = m[2].split("|")[0].strip()
            if not topic:
                err(path, f"line {no}: empty topic for lesson {n}")
    declared = fm.get("lessons", "")
    if declared.isdigit() and int(declared) != len(numbers):
        err(path, f"front matter says lessons: {declared}, table has {len(numbers)}")
    par = parallels.get(path.stem)
    if par is None:
        err(path, f"no parallel '{path.stem}' in config/teacher.yaml")
    else:
        want = {c["class"] for c in par["classes"]}
        have = set(fm.get("classes", []))
        if want != have:
            err(path, f"classes {sorted(have)} differ from config {sorted(want)}")
    check_links(path, fm, text)
    return fm, len(numbers)


# ---------- curriculum indexes ----------
def index_first_column(path):
    """Values of the first column of all tables in an index file."""
    if not path.exists():
        return None
    return {cells[0] for _, rows in tables(path.read_text(encoding="utf-8")) for _, cells in rows}


def presentation_numbers(collections):
    """Lesson numbers available in the given presentation collections."""
    found = {}
    for f in (DATA / "curriculum").glob("presentations-grade-*.md"):
        current = None
        for line in f.read_text(encoding="utf-8").splitlines():
            m = re.match(r"^\*\*(.+)\*\*$", line.strip())
            if m:
                current = m[1]
                found.setdefault(current, set())
                continue
            m = re.match(r"^\|\s*(\d+)\s*\|", line)
            if m and current:
                found[current].add(m[1])
    nums, missing = set(), []
    for c in collections:
        if c in found:
            nums |= found[c]
        else:
            missing.append(c)
    return nums, missing


def check_links(path, fm, text):
    """Check textbook / workbook / presentation references of a thematic plan."""
    columns = fm.get("columns")
    if not columns:
        return
    grade = path.stem.split("-")[-1]
    refs = {}
    if "textbook" in columns:
        index = L.textbook_index(grade)   # textbook-grade-NN.md or one for several grades (10-11)
        refs["textbook"] = index_first_column(index) if index else None
        if refs["textbook"] is None:
            err(path, f"textbook column but no curriculum/textbook-grade-{grade}.md (nor one for several grades)")
    if "workbook" in columns:
        refs["workbook"] = index_first_column(DATA / f"curriculum/workbook-grade-{grade}.md")
        if refs["workbook"] is None:
            err(path, f"workbook column but no curriculum/workbook-grade-{grade}.md")
    if "presentation" in columns:
        nums, missing = presentation_numbers(fm.get("presentations", []))
        for c in missing:
            err(path, f"presentation collection not in indexes: {c}")
        refs["presentation"] = nums
    for header, rows in tables(text):
        if len(header) != len(columns):
            err(path, f"table has {len(header)} columns, front matter 'columns' lists {len(columns)}")
            continue
        for no, cells in rows:
            for kind, allowed in refs.items():
                if allowed is None:
                    continue
                for v in filter(None, (x.strip() for x in cells[columns.index(kind)].split(","))):
                    if v not in allowed:
                        err(path, f"line {no}: {kind} reference '{v}' not found in its index")


# ---------- lesson preparation settings ----------
def check_storage(path=None):
    """Check config/storage.md; return the artifact titles keyed by machine name."""
    path = path or DATA / "config/storage.md"
    if not path.exists():
        err(path, "file not found")
        return {}
    text = path.read_text(encoding="utf-8")
    fm = check_common(path, text, ("root_marker", "root_candidates", "base_dir", "day_dir", "materials_dir", "logs_dir", "lesson_plan_template"))
    allowed = {"base_dir": {"semester", "grade", "lesson"}, "day_dir": {"semester", "grade", "lesson", "date", "slots"},
               "track_dir": {"semester", "track", "grade", "lesson"}, "track_plan_dir": {"semester", "track"},
               "plan_dir": {"semester"}, "plan_file": {"grade", "semester"},
               "textbooks_md_dir": {"grade"}, "textbook_name": {"grade", "authors", "publisher", "year"},
               "tests_dir": {"semester", "grade", "lesson", "test"}, "family_tests_dir": {"semester", "grade"},
               "individual_tests_dir": {"semester", "grade", "test"},
               "mriia_backup_dir": {"semester", "date"}, "mriia_backup_file": {"class"},
               "journal_backup_dir": {"semester"}, "journal_backup_file": {"semester", "time"},
               "mriia_check_dir": {"semester"}, "mriia_check_file": {"date"},
               "staff_file": {"date"}, "class_supervisors_file": {"school_year"},
               "teaching_load_file": {"date"}, "students_file": {"semester"},
               "evacuation_dir": {"semester"}, "evacuation_file": {"class"},
               "evacuation_all_file": set(), "annual_grades_file": {"school_year"},
               "student_cards_dir": {"school_year"}, "student_card_file": {"class", "name"}}
    for key, names in allowed.items():
        for name in sorted(set(re.findall(r"\{(\w+)\}", fm.get(key, ""))) - names):
            err(path, f"{key}: unknown placeholder {{{name}}}")
    if "topic_max" in fm and not fm["topic_max"].isdigit():
        err(path, "topic_max must be a number")
    if "backup_keep" in fm:
        err(path, "backup_keep is replaced by backup_keep_all_days and backup_keep_days (days, not copies)")
    for key in ("backup_keep_all_days", "backup_keep_days", "backup_keep_minutes"):
        if key in fm and not (str(fm[key]).isdigit() and int(fm[key]) > 0):
            err(path, f"{key} must be a positive number of {key.rpartition('_')[2]} (got '{fm[key]}')")
    if str(fm.get("backup_keep_all_days", "7")).isdigit() and str(fm.get("backup_keep_days", "60")).isdigit() \
            and int(fm.get("backup_keep_days", 60)) < int(fm.get("backup_keep_all_days", 7)):
        err(path, "backup_keep_days must not be less than backup_keep_all_days")
    artifacts = {}
    for _, rows in tables(text):
        for no, c in rows:
            if len(c) < 4:
                continue
            if c[2] and c[3] not in ("base", "day", "date"):
                err(path, f"line {no}: place must be base, day or date (got '{c[3]}')")
            if c[0] in artifacts:
                err(path, f"line {no}: artifact {c[0]} listed twice")
            if c[1] in artifacts.values():
                err(path, f"line {no}: title '{c[1]}' used twice")
            artifacts[c[0]] = c[1]
            rule = c[4] if len(c) > 4 else ""
            if rule and rule not in (fm.get("print_per_computer"), fm.get("print_per_student")):
                err(path, f"line {no}: print must be empty, print_per_computer or print_per_student (got '{rule}')")
            for name in sorted(set(re.findall(r"\{(\w+)\}", c[2])) - {"topic"}):
                err(path, f"line {no}: unknown placeholder {{{name}}} in file name")
    if not artifacts:
        err(path, "no artifacts table")
    return artifacts


def check_profiles(parallels, artifacts):
    profiles = L.PROFILES   # band and grade layers of the main lessons or of the track being checked
    common = L.COMMON_PROFILES / "common.md"
    if not common.exists():
        err(common, "file not found")
        return {}
    general = check_common(common, common.read_text(encoding="utf-8"), ("general_section",)).get("general_section")
    grades = {int(par.split("-")[1]) for par in parallels}
    allowed = {"topic_from": ("workbook", "plan"), "print_lesson": ("true", "false"), "day_note": ("true", "false")}
    source_kinds = ("workbook", "presentation", "textbook", "internet")
    titles = set(artifacts.values()) | {general}
    owners, band_names = {}, set()
    files = ([] if L.TRACK else [common]) + sorted(profiles.glob("band-*.md")) + sorted(profiles.glob("grade-*.md"))
    for path in files:
        text = path.read_text(encoding="utf-8")
        is_band = path.stem.startswith("band-")
        fm = check_common(path, text, ("grades", "source_priority", "topic_from", "artifacts") if is_band else ())
        if is_band:
            band_names.add(path.stem)
            for g in fm.get("grades", []):
                if not g.isdigit() or int(g) not in grades:
                    err(path, f"grades: no parallel for '{g}' in config/teacher.yaml")
                elif g in owners:
                    err(path, f"grade {g} is also in {owners[g]}")
                else:
                    owners[g] = path.stem
        if path.stem.startswith("grade-") and int(path.stem.split("-")[1]) not in grades:
            err(path, "no such parallel in config/teacher.yaml")
        for key, values in allowed.items():
            if key in fm and fm[key] not in values:
                err(path, f"{key}: '{fm[key]}' is not one of {', '.join(values)}")
        if "practice_max_pages" in fm and not (str(fm["practice_max_pages"]).isdigit() and int(fm["practice_max_pages"]) > 0):
            err(path, f"practice_max_pages: '{fm['practice_max_pages']}' is not a positive whole number")
        for kind in fm.get("source_priority", []):
            if kind not in source_kinds:
                err(path, f"source_priority: '{kind}' is not one of {', '.join(source_kinds)}")
        for name in fm.get("textbook_refs", []):
            if name not in artifacts:
                err(path, f"textbook_refs: unknown artifact '{name}' (see config/storage.md)")
        for name in fm.get("artifacts", []):
            if name not in artifacts:
                err(path, f"artifacts: unknown artifact '{name}' (see config/storage.md)")
        terms = {sem for sem, _, _ in L.semesters()}
        for key in (k for k in fm if k == "publish_artifacts" or k.startswith("publish_artifacts_")):
            if not isinstance(fm[key], list):
                err(path, f"{key}: must be a [list] of artifacts")
                continue
            for name in fm[key]:
                if name not in artifacts:
                    err(path, f"{key}: unknown artifact '{name}' (see config/storage.md)")
            sem = key[len("publish_artifacts_"):] if key != "publish_artifacts" else None
            if sem and sem not in terms:
                warn(path, f"{key}: no schedule for semester '{sem}'")
        for no, line in enumerate(text.splitlines(), 1):
            m = re.match(r"^##\s+(.+?)\s*$", line)
            if m and m[1] not in titles:
                err(path, f"line {no}: section '{m[1]}' matches no artifact title in config/storage.md")
    for g in sorted(grades):
        if str(g) not in owners:
            err(profiles, f"grade {g} belongs to no band-*.md profile")
    for g in sorted(grades):
        if L.publish_artifacts(g, None) is None:
            err(profiles, f"grade {g}: no profile layer sets publish_artifacts")
    return band_names


def check_headers(artifacts, band_names, grades):
    path = L.COMMON_PROFILES / "headers.md"
    if not path.exists():
        err(path, "file not found")
        return
    text = path.read_text(encoding="utf-8")
    fm = check_common(path, text, ("values", "all_marker"))
    every, values = fm.get("all_marker"), set(fm.get("values", []))
    has_default = False
    for _, rows in tables(text):
        for no, c in rows:
            if len(c) < 3:
                continue
            if c[0] != every and c[0] not in band_names and c[0] not in {str(g) for g in grades}:
                err(path, f"line {no}: unknown parallel '{c[0]}'")
            if c[1] != every and c[1] not in artifacts:
                err(path, f"line {no}: unknown artifact '{c[1]}'")
            for v in c[2:]:
                if v not in values:
                    err(path, f"line {no}: value '{v}' is not one of {', '.join(sorted(values))}")
            has_default = has_default or (c[0] == every and c[1] == every)
    if not has_default:
        err(path, "no default row for all parallels and artifacts")


def check_drive_copy(path=None):
    """config/drive-copy.md (scripts/drive_sync.py): fields, a read-me file name and its text in a fenced block."""
    path = path or DATA / "config/drive-copy.md"
    if not path.exists():
        err(path, "file not found")
        return
    text = path.read_text(encoding="utf-8")
    fm = check_common(path, text, ("parent_candidates", "folder", "readme", "skip"))
    for key in ("parent_candidates", "skip"):
        if key in fm and not isinstance(fm[key], list):
            err(path, f"{key} must be a [list]")
    if fm.get("folder") and ("/" in fm["folder"] or fm["folder"].startswith(".")):
        err(path, "folder must be a plain folder name")
    if fm.get("readme") and not re.search(r"^```[a-z]*\n.*?\S.*?^```", text, re.S | re.M):
        err(path, "no read-me text: put it in a fenced block (```text ... ```)")


def check_storage_map(path=None, storage=None, drive=None):
    """config/storage-map.md: every folder of storage.md and drive-copy.md (and the Drive root) is described.

    A folder counts as described when its path (placeholders {x} written as <x>) appears in backticks
    in any table cell of the map; a leading ~/ and a trailing / are ignored."""
    path = path or DATA / "config/storage-map.md"
    storage = storage or DATA / "config/storage.md"
    drive = drive or DATA / "config/drive-copy.md"
    if not path.exists():
        err(path, "file not found")
        return
    text = path.read_text(encoding="utf-8")
    fm = check_common(path, text, ("verified",))
    if fm.get("verified") and not is_date(fm["verified"]):
        err(path, f"front matter: 'verified' is not a YYYY-MM-DD date: {fm['verified']}")

    def norm(p):
        p = re.sub(r"\{(\w+)\}", r"<\1>", p.strip())
        return p[2:].strip("/") if p.startswith("~/") else p.strip("/")

    described = {norm(m) for _, rows in tables(text) for _, cells in rows for c in cells
                 for m in re.findall(r"`([^`]+)`", c)}
    need = []
    sfm = L.frontmatter(storage.read_text(encoding="utf-8")) if storage.exists() else {}
    for key, value in sfm.items():
        if isinstance(value, str) and key.endswith("_dir"):
            need.append((storage, key, value))
        elif isinstance(value, str) and key.endswith("_template"):
            need.append((storage, key, value.rsplit("/", 1)[0] if "/" in value else ""))
    dfm = L.frontmatter(drive.read_text(encoding="utf-8")) if drive.exists() else {}
    for key, value in dfm.items():
        if isinstance(value, str) and (key == "folder" or key.endswith("_dir")):
            need.append((drive, key, value))
    for src, key, value in need:
        if value and norm(value) not in described:
            err(path, f"no row for '{key}' of {src.name}: {norm(value)}")


def check_classroom(path=None):
    path = path or DATA / "config/classroom.md"
    if not path.exists():
        err(path, "file not found")
        return
    text = path.read_text(encoding="utf-8")
    fm = check_common(path, text, ("os", "primary_os", "ui_language", "any_os"))
    active = set(fm.get("os", []))
    if fm.get("primary_os") not in active:
        err(path, "primary_os is not listed in os")
    for _, rows in tables(text):
        for no, c in rows:
            if len(c) < 3:
                continue
            names = {x.strip() for x in c[2].split(",")}
            if fm.get("any_os") not in names and not names & active:
                warn(path, f"line {no}: applies to no operating system in use: {c[2]}")


def check_menus(path=None):
    """config/menus.md: programs and systems from classroom.md, a verification date, no duplicate rows."""
    path = path or DATA / "config/menus.md"
    if not path.exists():
        return
    classroom = (DATA / "config/classroom.md").read_text(encoding="utf-8")
    cfm = L.frontmatter(classroom)
    programs = {r[1].lower() for r in L.table_rows(classroom) if len(r) > 1}
    systems = set(cfm.get("os", [])) | {cfm.get("any_os")}
    text = path.read_text(encoding="utf-8")
    check_common(path, text, ("step_separator",))
    seen = set()
    for header, rows in tables(text):
        if len(header) != 5:
            err(path, f"table must have 5 columns, has {len(header)}")
            continue
        for no, c in rows:
            if len(c) != 5:
                continue
            program, os_names, action, steps, verified = c
            if program.lower() not in programs:
                err(path, f"line {no}: program '{program}' is not in config/classroom.md")
            for name in (x.strip() for x in os_names.split(",")):
                if name not in systems:
                    warn(path, f"line {no}: operating system '{name}' is not in use (classroom.md os)")
            if not action or not steps:
                err(path, f"line {no}: action and steps are required")
            if verified and (not is_date(verified) or verified > dt.date.today().isoformat()):
                err(path, f"line {no}: verified must be a past YYYY-MM-DD date (got '{verified}')")
            key = (program.lower(), os_names, action.lower())
            if key in seen:
                err(path, f"line {no}: second row for the same program, system and action")
            seen.add(key)


def check_libreoffice_ui(path=None):
    """config/libreoffice-ui.md and its reference: language and version of the classroom, the menus.md separator."""
    path = path or DATA / "config/libreoffice-ui.md"
    if not path.exists():
        return
    text = path.read_text(encoding="utf-8")
    fm = check_common(path, text, ("program", "version", "ui_language", "reference_dir", "generated"))
    if not fm:
        return
    classroom = (DATA / "config/classroom.md").read_text(encoding="utf-8")
    cfm = L.frontmatter(classroom)
    if fm.get("ui_language") != cfm.get("ui_language"):
        err(path, f"ui_language '{fm.get('ui_language')}' differs from classroom.md '{cfm.get('ui_language')}'")
    versions = [r[3] for r in L.table_rows(classroom) if len(r) > 3 and r[1] == fm.get("program") and r[3]]
    if not versions:
        warn(path, f"program '{fm.get('program')}' has no version in classroom.md")
    elif not any(str(fm.get("version", "")).startswith(v) for v in versions):
        warn(path, f"reference is for version {fm.get('version')}, classroom.md has {', '.join(versions)}: "
                   "rebuild it with scripts/lo_ui.py dump")
    sep = L.frontmatter((DATA / "config/menus.md").read_text(encoding="utf-8")).get("step_separator")
    ref = ROOT / str(fm.get("reference_dir", ""))
    groups = [r[0] for r in L.table_rows(text) if len(r) > 1 and r[0] in LO_UI_GROUPS]
    for name in ["menus.md"] + [f"dialogs-{g}.md" for g in groups]:
        f = ref / name
        if not f.exists():
            err(path, f"reference file {f.relative_to(ROOT) if f.is_relative_to(ROOT) else f} not found: "
                      "rebuild it with scripts/lo_ui.py dump")
            continue
        rtext = f.read_text(encoding="utf-8")
        rfm = check_common(f, rtext, ("version", "ui_language", "step_separator"))
        if rfm and rfm.get("version") != fm.get("version"):
            err(f, f"version {rfm.get('version')} differs from config/libreoffice-ui.md {fm.get('version')}")
        if rfm and rfm.get("step_separator") != sep:
            err(f, "step_separator differs from config/menus.md: rebuild it with scripts/lo_ui.py dump")


LO_UI_GROUPS = ("writer", "calc", "impress-draw", "base", "chart", "shared")


def check_workbook_topics(parallels):
    """Parallels that follow the workbook need a workbook topic for every plan lesson (all semesters)."""
    for par in parallels:
        grade = int(par.split("-")[1])
        if L.profile_fields(grade).get("topic_from") != "workbook":
            continue
        for plan in sorted(L.PLANS_ROOT.glob(f"*/{par}.md")):
            check_workbook_plan(plan, grade)


def check_workbook_plan(plan, grade):
    workbook = L.load_workbook(grade)
    if not workbook:
        err(plan, f"topic_from: workbook but no curriculum/workbook-grade-{grade:02d}.md")
        return
    fm, topics = L.load_plan(plan)
    for k in sorted(set(topics) - set(workbook)):
        warn(plan, f"lesson {k}: no topic with this number in the workbook")


# ---------- code ----------
CODE_GLOBS = ("scripts/*.py", "scripts/lib/*.py", "scripts/pre-commit*", "scripts/apps_script/*", "skills/*/scripts/*", "tests/*.py")


def code_files():
    for pattern in CODE_GLOBS:
        yield from sorted(p for p in ROOT.glob(pattern) if p.is_file())


def check_code_ascii():
    """Code has no Cyrillic or other non-ASCII characters: they go in as \\uXXXX escapes."""
    for path in code_files():
        for no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            bad = sorted({c for c in line if ord(c) > 127})
            if bad:
                codes = ", ".join(f"\\u{ord(c):04x}" for c in bad)
                err(path, f"line {no}: non-ASCII characters in code ({codes}); write them as escapes")


TEST_NUMBERS = {"questions_lesson": (1, 60), "questions_per_lesson": (1, 20), "choice_share": (0, 100), "choice_options": (2, 6),
                "hard_share": (0, 100), "points_choice": (0, 12), "points_open": (0, 12), "ai_salt_share": (0, 100),
                "family_questions": (1, 100)}
DESCRIPTION_PLACEHOLDERS = {"fields", "kind", "title", "unit", "unit_title", "questions", "choice", "open", "max_points",
                            "scale_max", "sections", "options", "ai_notice"}   # form descriptions, config/test-kinds.md (gforms.py)
PARENTS_FORMAT_PLACEHOLDERS = {"grade", "sections", "options", "scale_max"}   # message to parents: the form of the test
PARENTS_START_PLACEHOLDERS = {"grade", "link", "deadline"}                     # message to parents: the test starts
TEST_FLAGS = ("distractors", "noise", "cognitive_noise")
TEST_CHOICES = {"option_style": ("short", "plain", "verbose")}


def check_family_test():
    """config/family-test.md: the message templates, numbers, the folder name
    (the form title, file name and description: config/test-kinds.md)."""
    import string
    path = DATA / "config/family-test.md"
    if not path.exists():
        warn(path, "missing: no family tests (quiz.py brief <grade> family)")
        return
    text = path.read_text(encoding="utf-8")
    fm = L.frontmatter(text)
    if "title" in fm:
        warn(path, "title is not used: the form title of a family test is form_title of 'family' in config/test-kinds.md")
    for key in ("description_section", "reference_phrases"):
        if key in fm:
            warn(path, f"{key} is not used here: it is in config/test-kinds.md")
    templates = []
    for key, allowed in (("parents_format_section", PARENTS_FORMAT_PLACEHOLDERS),
                         ("parents_start_section", PARENTS_START_PLACEHOLDERS)):
        heading = fm.get(key, "")
        if not heading:
            continue   # no message template: the skill family-parents-messages has nothing to fill
        m = re.search(rf"^##\s+{re.escape(heading)}\s*$(.*?)(?=^##\s|\Z)", text, re.M | re.S) if heading else None
        if not (m and m[1].strip()):
            err(path, f"no template: section '## {heading}' is missing or empty ({key})")
        templates.append((key, m[1] if m else "", allowed))
    for name, template, allowed in templates:
        try:
            used = {f for _, f, _, _ in string.Formatter().parse(template) if f is not None}
        except ValueError as e:
            err(path, f"{name}: broken braces ({e})")
            continue
        if used - allowed:
            err(path, f"{name}: unknown placeholders {sorted(used - allowed)}; allowed {sorted(allowed)}")
    for key, (lo, hi) in {"tolerance": (0, 100), "min_per_lesson": (1, 10), "points": (1, 12)}.items():
        value = str(fm.get(key, ""))
        if not (value.isdigit() and lo <= int(value) <= hi):
            err(path, f"{key} must be a number {lo}..{hi} (got '{value}')")
    if not L.frontmatter((DATA / "config/storage.md").read_text(encoding="utf-8")).get("family_tests_dir"):
        err(DATA / "config/storage.md", "no family_tests_dir: the folder of the family tests")
    drive = DATA / "config/drive-copy.md"
    dfm = L.frontmatter(drive.read_text(encoding="utf-8")) if drive.exists() else {}
    if dfm.get("forms_dir") and not dfm.get("family_forms_dir"):
        err(drive, "no family_forms_dir: the Drive folder of the family test forms")
    elif dfm.get("family_forms_dir") and dfm["family_forms_dir"] == dfm.get("forms_dir"):
        err(drive, "family_forms_dir must differ from forms_dir: family forms are kept apart")


TEST_KINDS = ("lesson", "unit", "family", "individual")   # scripts/quiz.py KINDS
HEX_COLOR = re.compile(r"#[0-9A-Fa-f]{6}")
FORM_ID = re.compile(r"[A-Za-z0-9_-]{20,}")


NAME_PLACEHOLDERS = {"grade", "kind", "title", "lesson", "unit", "unit_title", "date"}   # scripts/quiz.py NAME_FIELDS
FAMILY_NAME_PLACEHOLDERS = {"grade", "kind", "date"}                                  # scripts/quiz.py FAMILY_NAME_FIELDS


def check_name_templates(path, kind, form_title, file_name):
    """Form title and file name templates of a kind: not empty, known placeholders, formats a sample."""
    import string
    allowed = FAMILY_NAME_PLACEHOLDERS if kind == "family" else NAME_PLACEHOLDERS
    sample = {"grade": 5, "kind": "k", "title": "t", "lesson": 9, "unit": 2, "unit_title": "u", "date": dt.date(2026, 9, 1)}
    for name, template in (("form title", form_title), ("file name", file_name)):
        if not template:
            err(path, f"{kind}: no {name} template")
            continue
        try:
            used = {f for _, f, _, _ in string.Formatter().parse(template) if f is not None}
            if used - allowed:
                err(path, f"{kind}: {name}: unknown placeholders {sorted(used - allowed)}; allowed {sorted(allowed)}")
                continue
            template.format(**sample)
        except (ValueError, KeyError, IndexError, TypeError) as e:
            err(path, f"{kind}: {name}: broken template ({e})")
            continue
        if name == "file name" and "/" in template:
            err(path, f"{kind}: file name: no '/' (a folder separator)")


TEST_LINKS_FIELDS = {   # config/test-links.md: front matter templates and their placeholders (scripts/test_links.py)
    "title": set(), "header": {"grade", "classes", "lesson", "topic", "date", "slots"},
    "header_date": {"grade", "classes", "lesson", "topic", "date", "slots"},
    "lesson_line": {"grade", "classes", "lesson", "topic", "date", "slots"},
    "students_link": {"url"}, "edit_link": {"url"}, "key_line": {"key"}, "folder_line": {"folder"},
    "note_title": set(), "note_header": {"grade", "classes", "kind", "created"}, "note_line": {"grade", "classes", "kind", "created"},
    "note_student": {"name", "class"}}
TEST_LINKS_PLACEHOLDERS = {"grade", "kind", "form_title", "classes", "questions", "choice", "open", "max_points", "scale_max",
                           "lesson", "unit", "unit_title", "lessons", "results_file", "key", "folder", "name"}
TEST_LINKS_FIELDS["answers_title"] = TEST_LINKS_PLACEHOLDERS
TEST_LINKS_FIELDS["links_title"] = set()
TEST_LINKS_FIELDS.update({"short_link": {"short", "board"},
                          "board_title": {"form_title", "kind", "grade"}, "board_open": set(), "board_hint": set()})
TEST_LINKS_COLORS = ("blue", "green", "orange", "pink", "purple", "yellow", "grey")   # palette of build_task_doc.js


def check_test_links():
    """config/test-links.md: the texts of the test links document of a day folder and of the note of a family or
    individual test; the artifact in storage.md, the note file name."""
    import string
    path = DATA / "config/test-links.md"
    if not path.exists():
        warn(path, "missing: no test links document in the day folders (scripts/test_links.py)")
        return
    text = path.read_text(encoding="utf-8")
    fm = L.frontmatter(text)
    templates = [(key, str(fm.get(key, "")), allowed) for key, allowed in TEST_LINKS_FIELDS.items()]
    for key in (k for k in fm if k.startswith("color_")):
        if fm[key] and fm[key] not in TEST_LINKS_COLORS:
            err(path, f"{key}: one of {', '.join(TEST_LINKS_COLORS)} or empty (got '{fm[key]}')")
    for key in ("facts", "comment_lesson", "comment_unit", "comment_family", "comment_individual", "comment_individual_student", "results"):
        heading = fm.get(key, "")
        m = re.search(rf"^##\s+{re.escape(heading)}\s*$(.*?)(?=^##\s|\Z)", text, re.M | re.S) if heading else None
        if not (m and m[1].strip()):
            err(path, f"no text: section '## {heading}' is missing or empty ({key})")
        templates.append((key, m[1] if m else "", TEST_LINKS_PLACEHOLDERS))
    for key, template, allowed in templates:
        if key in TEST_LINKS_FIELDS and key != "title" and not template:
            err(path, f"{key}: empty")
        try:
            used = {f for _, f, _, _ in string.Formatter().parse(template) if f is not None}
        except ValueError as e:
            err(path, f"{key}: broken braces ({e})")
            continue
        if used - allowed:
            err(path, f"{key}: unknown placeholders {sorted(used - allowed)}; allowed {sorted(allowed)}")
    storage = (DATA / "config/storage.md").read_text(encoding="utf-8")
    board = [r for r in L.table_rows(storage) if r and r[0] == "test_board"]
    if board and not (len(board[0]) > 3 and board[0][3] == "day" and board[0][2].endswith(".pdf")):
        err(DATA / "config/storage.md", "artifact test_board: a .pdf in the day folder (place day)")
    if not any(r and r[0] == "test_links" and r[3] == "day" for r in L.table_rows(storage) if len(r) > 3):
        err(DATA / "config/storage.md", "no artifact test_links (place day): the test links document of a day folder")
    if not L.frontmatter(storage).get("test_note_file"):
        err(DATA / "config/storage.md", "no test_note_file: the note in the folder of a family or individual test")


def check_short_links():
    """config/short-links.md: the alias template of the short links; short-links.md: the registry of
    scripts/short_links.py, one short link per URL, links to Google Drive only."""
    import short_links as SL
    path = DATA / "config/short-links.md"
    registry = DATA / "short-links.md"
    if not path.exists():
        if registry.exists():
            err(path, "missing: the settings of the short links in short-links.md (docs/FORMAT.md)")
        return
    fm = L.frontmatter(path.read_text(encoding="utf-8"))
    alias, digits = str(fm.get("alias") or ""), str(fm.get("digits", ""))
    if not digits.isdigit() or not 1 <= int(digits) <= 6:
        err(path, f"digits: a number 1-6 (got '{digits}')")
    elif "{code}" not in alias:
        err(path, "alias: needs {code}, the random digits (students must not guess the next link)")
    else:
        try:
            samples = [alias.format(grade=g, code="0" * int(digits)) for g in (11, "")]
        except (KeyError, IndexError, ValueError) as e:
            err(path, f"alias: only {{grade}} and {{code}} ({e})")
            samples = []
        for sample in samples:
            if not re.fullmatch(r"[a-z0-9]{5,30}", sample):
                err(path, f"alias: lower case Latin letters and digits only, 5-30 characters (got '{sample}')")
    if not registry.exists():
        err(registry, "missing: the registry of short links (docs/FORMAT.md)")
        return
    shorts, urls = set(), set()
    keys = ("short", "url")   # the first columns (SL.rows reads the teacher's registry, not DATA here)
    for r in (dict(zip(keys, row)) for row in L.table_rows(registry.read_text(encoding="utf-8")) if len(row) >= 2):
        if not re.fullmatch(rf"https://{re.escape(SL.HOST)}/[a-z0-9]{{5,30}}", r["short"]):
            err(registry, f"not a short link: '{r['short']}'")
        try:
            SL.check_url(r["url"])
        except SL.ShortError as e:
            err(registry, str(e))
        if r["short"] in shorts or r["url"] in urls:
            err(registry, f"listed twice: {r['short']} {r['url']}")
        shorts.add(r["short"])
        urls.add(r["url"])


def check_test_kinds():
    """config/test-kinds.md: every kind of test once, a name, a distinct form colour, a form id or nothing as template,
    templates of the form title and file name with known placeholders; the form description of every kind and the
    reference phrases (none in the texts for students of any test)."""
    import string
    path = DATA / "config/test-kinds.md"
    if not path.exists():
        err(path, "missing: the kinds of tests (names, form colours, templates) for quiz.py and gforms.py")
        return
    text = path.read_text(encoding="utf-8")
    fm = L.frontmatter(text)
    if not isinstance(fm.get("reference_phrases", []), list):
        err(path, "reference_phrases must be a [list]")
    for kind in TEST_KINDS:
        heading = fm.get(f"description_{kind}", "")
        if not heading:
            warn(path, f"no description_{kind}: forms of this kind get no description")
            continue
        m = re.search(rf"^##\s+{re.escape(heading)}\s*$(.*?)(?=^##\s|\Z)", text, re.M | re.S)
        if not (m and m[1].strip()):
            err(path, f"no text: section '## {heading}' is missing or empty (description_{kind})")
            continue
        try:
            used = {f for _, f, _, _ in string.Formatter().parse(m[1]) if f is not None}
        except ValueError as e:
            err(path, f"description_{kind}: broken braces ({e})")
            continue
        if used - DESCRIPTION_PLACEHOLDERS:
            err(path, f"description_{kind}: unknown placeholders {sorted(used - DESCRIPTION_PLACEHOLDERS)}; "
                      f"allowed {sorted(DESCRIPTION_PLACEHOLDERS)}")
        if "ai_notice" in used:
            heading = fm.get("description_ai_notice", "")
            if not (heading and re.search(rf"^##\s+{re.escape(heading)}\s*$\s*^(?!##\s)\S", text, re.M)):
                err(path, f"description_{kind} uses {{ai_notice}}, but the section named in description_ai_notice is missing or empty")
    rows = L.table_rows(text)
    kinds = [r[0] for r in rows]
    if sorted(kinds) != sorted(TEST_KINDS):
        err(path, f"kinds must be {', '.join(TEST_KINDS)}, each once (got {', '.join(kinds)})")
    colors = []
    for r in rows:
        if len(r) < 8:
            err(path, f"{r[0]}: 8 columns (kind, name, colour, colour name, template, skill, form title, file name)")
            continue
        kind, name, color, color_name, template, skill, form_title, file_name = r[:8]
        check_name_templates(path, kind, form_title, file_name)
        if not name or not color_name:
            err(path, f"{kind}: no name or colour name")
        if not HEX_COLOR.fullmatch(color):
            err(path, f"{kind}: colour must be #RRGGBB (got '{color}')")
        colors.append(color.upper())
        if template and not FORM_ID.fullmatch(template):
            err(path, f"{kind}: template must be a form id or empty (got '{template}')")
        if not (L.REPO / "skills" / skill / "SKILL.md").exists():
            err(path, f"{kind}: no skill '{skill}'")
    if len(set(colors)) != len(colors):
        err(path, "every kind needs its own form colour")
    drive = DATA / "config/drive-copy.md"
    if drive.exists() and not L.frontmatter(drive.read_text(encoding="utf-8")).get("templates_forms_dir"):
        err(drive, "no templates_forms_dir: the Drive folder of the form templates (test-kinds.md)")


def check_test_params():
    """test_* fields of the profile layers: known names, numbers in range, true/false, listed values, salt kinds from config/test-salt.md."""
    salt_path = DATA / "config/test-salt.md"
    kinds = {r[0] for r in L.table_rows(salt_path.read_text(encoding="utf-8"))} if salt_path.exists() else set()
    for path in sorted(L.PROFILES.glob("*.md")):   # the main layers with common.md, or a track's layers
        for key, value in L.frontmatter(path.read_text(encoding="utf-8")).items():
            if not key.startswith("test_"):
                continue
            name = key[len("test_"):]
            if name in TEST_NUMBERS:
                lo, hi = TEST_NUMBERS[name]
                if not (str(value).isdigit() and lo <= int(value) <= hi):
                    err(path, f"{key} must be a number {lo}..{hi} (got '{value}')")
            elif name in TEST_FLAGS:
                if value not in ("true", "false"):
                    err(path, f"{key} must be true or false (got '{value}')")
            elif name in TEST_CHOICES:
                if value not in TEST_CHOICES[name]:
                    err(path, f"{key} must be one of {', '.join(TEST_CHOICES[name])} (got '{value}')")
            elif name == "ai_salt":
                for kind in value if isinstance(value, list) else [value]:
                    if kind not in kinds:
                        err(path, f"{key}: unknown kind '{kind}' (see config/test-salt.md)")
            else:
                err(path, f"unknown test parameter {key}")


JOURNAL_SOURCE_KEYS = ("source_title", "number_row", "date_row", "first_row", "number_col", "name_col", "first_value_col",
                       "end_marker", "family_fill", "absent", "grade_min", "grade_max", "match_ratio", "part_ratio")


def check_journal_source(path=None, mriia=None):
    """config/journal-source.md (scripts/journal_fill.py): rows, columns, marks, grade range, name similarity;
    journal_grade_columns in config/mriia.md."""
    path = path or DATA / "config/journal-source.md"
    if not path.exists():
        return
    fm = check_common(path, path.read_text(encoding="utf-8"), JOURNAL_SOURCE_KEYS)
    if not fm or any(k not in fm for k in JOURNAL_SOURCE_KEYS):
        return
    rows = [fm[k] for k in ("number_row", "date_row", "first_row")]
    if not all(str(r).isdigit() and int(r) > 0 for r in rows):
        err(path, "number_row, date_row and first_row must be positive numbers")
    elif int(fm["first_row"]) <= max(int(fm["number_row"]), int(fm["date_row"])):
        err(path, "first_row must be below number_row and date_row")
    for key in ("number_col", "name_col", "first_value_col"):
        if not re.fullmatch(r"[A-Z]{1,2}", str(fm[key])):
            err(path, f"{key} must be a column letter (got '{fm[key]}')")
    absent = fm["absent"] if isinstance(fm["absent"], list) else [fm["absent"]]
    if not absent or any(not a or a.isdigit() for a in absent):
        err(path, "absent must list non-numeric marks")
    types = fm.get("absence_types", [])
    types = types if isinstance(types, list) else [types]
    if any(not str(t).strip() or str(t).strip().isdigit() for t in types):
        err(path, "absence_types must list non-numeric Mriia absence short names")
    if str(fm.get("absent_mriia", "x")).strip().isdigit() or not str(fm.get("absent_mriia", "x")).strip():
        err(path, "absent_mriia must be the Mriia short name of the absence")
    lo, hi = str(fm["grade_min"]), str(fm["grade_max"])
    if not (lo.isdigit() and hi.isdigit() and 0 < int(lo) <= int(hi)):
        err(path, "grade_min..grade_max must be a range of positive numbers")
    for key in ("match_ratio", "part_ratio"):
        try:
            ok = 0.5 <= float(fm[key]) <= 1
        except ValueError:
            ok = False
        if not ok:
            err(path, f"{key} must be a number 0.5..1 (got '{fm[key]}')")
    for key in ("average_header", "semester_header"):
        if key in fm and (not str(fm[key]).strip() or str(fm[key]).strip().isdigit()):
            err(path, f"{key} must be the text in the date row of its column")
    for key in ("family_fill", "thematic_fill"):
        if key in fm and not re.fullmatch(r"[0-9A-Fa-f]{8}", str(fm[key])):
            err(path, f"{key} must be an ARGB colour like FFFFFF00 (got '{fm[key]}')")
    if not fm.get("thematic_fill") and not fm.get("thematic_note"):
        warn(path, "neither thematic_fill nor thematic_note: no column of the table counts as thematic")
    service = ("title_sheet", "summary_sheet", "family_sheet")
    for key in service:
        if re.match(r"^\s*\d+\s*-?\s*\S+\s*$", str(fm.get(key, ""))):
            err(path, f"{key} '{fm[key]}' looks like a class sheet name")
    for i, a in enumerate(service):
        for b in service[i + 1:]:
            if fm.get(a) and fm.get(a) == fm.get(b):
                err(path, f"{a} and {b} must be different sheets")
    off = fm.get("grades_off_parallels", [])
    for x in off if isinstance(off, list) else [off]:
        if not str(x).isdigit() or not 1 <= int(x) <= 11:
            err(path, f"grades_off_parallels: '{x}' is not a grade 1..11")
    book = path.parent / "journal-book.md"
    if book.exists() and L.frontmatter(book.read_text(encoding="utf-8")).get("source_id") != fm.get("source_id"):
        warn(path, "source_id differs from config/journal-book.md (the table and its formatting rules are of different files)")
    mriia = mriia or DATA / "config/mriia.md"
    mfm = L.frontmatter(mriia.read_text(encoding="utf-8")) if mriia.exists() else {}
    if not mfm.get("journal_grade_columns"):
        err(mriia, "front matter: missing 'journal_grade_columns' (needed by config/journal-source.md)")
    if "export_file" in mfm:  # skill mriia-grades-backup
        for name in sorted(set(re.findall(r"\{(\w+)\}", mfm["export_file"])) - {"class", "subject", "group"}):
            err(mriia, f"export_file: unknown placeholder {{{name}}}")
        if "{class}" not in mfm["export_file"]:
            err(mriia, "export_file: needs {class} (the class is known by the file name only)")
        sheets = mfm.get("export_sheets")
        if not isinstance(sheets, list) or not all(sheets):
            err(mriia, "front matter: 'export_sheets' must be a list of sheet names")
    if "journal_thematic_option" in mfm or "journal_thematic_include" in mfm:  # skill mriia-thematic-fill
        include = mfm.get("journal_thematic_include")
        option = mfm.get("journal_thematic_option")
        if not option or (isinstance(option, list) and not all(option)):
            err(mriia, "front matter: 'journal_thematic_option' must name the option(s) of the new-column dialog")
        if not isinstance(include, list) or len(include) != 2 or not all(include):
            err(mriia, "front matter: 'journal_thematic_include' must be a list of 2 names (semester 1, semester 2)")
        tcols = mfm.get("journal_thematic_columns", [])
        tcols = tcols if isinstance(tcols, list) else [tcols]
        both = set(tcols) & set(mfm.get("journal_grade_columns") or [])
        if both:
            err(mriia, f"front matter: {sorted(both)} both in 'journal_thematic_columns' and 'journal_grade_columns'")
        scols = mfm.get("journal_semester_columns", [])
        both = set(scols if isinstance(scols, list) else [scols]) & (set(tcols) | set(mfm.get("journal_grade_columns") or []))
        if both:
            err(mriia, f"front matter: {sorted(both)} in 'journal_semester_columns' are also grade or thematic columns")
    if any(k in mfm for k in ("journal_semester_option", "journal_semester_adjusted_option", "journal_semester_adjusted_columns")):  # skill mriia-semester-grades
        for key in ("journal_semester_option", "journal_semester_adjusted_option"):
            value = mfm.get(key)
            if not isinstance(value, list) or len(value) != 2 or not all(value):
                err(mriia, f"front matter: '{key}' must be a list of 2 names (semester 1, semester 2)")
        scols, adjusted = mfm.get("journal_semester_columns"), mfm.get("journal_semester_adjusted_columns")
        if not isinstance(adjusted, list) or not adjusted or not set(adjusted) < set(scols if isinstance(scols, list) else [scols]):
            err(mriia, "front matter: 'journal_semester_adjusted_columns' must be some, not all, of 'journal_semester_columns'")


def check_preparation(parallels):
    artifacts = check_storage()
    band_names = check_profiles(parallels, artifacts)
    check_headers(artifacts, band_names or set(), {int(p.split("-")[1]) for p in parallels})
    check_classroom()
    check_menus()
    check_libreoffice_ui()
    check_test_params()
    check_family_test()
    check_test_kinds()
    check_test_links()
    check_short_links()
    check_journal_source()
    check_drive_copy()
    check_storage_map()
    if not errors:
        check_workbook_topics(parallels)


def shown(path):
    """A data path for messages: from the folder above data/ when it is inside it."""
    return path.relative_to(DATA.parent) if path.is_relative_to(DATA.parent) else path


def check_tracks():
    """data/tracks/<track>/: Latin lower-case names, the track_dir folders in storage.md, classes in one place only."""
    if not L.TRACKS.is_dir():
        return
    for p in sorted(L.TRACKS.iterdir()):
        if p.is_dir() and not L.TRACK_NAME.fullmatch(p.name):
            err(p, "track name must be Latin lower-case letters, digits and '-'")
    names = L.tracks()
    if not names:
        return
    sfm = L.frontmatter((DATA / "config/storage.md").read_text(encoding="utf-8")) if (DATA / "config/storage.md").exists() else {}
    for key in ("track_dir", "track_plan_dir"):
        if key not in sfm:
            err(DATA / "config/storage.md", f"no {key} for the tracks in data/tracks/")
    dfm = L.frontmatter((DATA / "config/drive-copy.md").read_text(encoding="utf-8")) if (DATA / "config/drive-copy.md").exists() else {}
    if "track_forms_dir" not in dfm:
        err(DATA / "config/drive-copy.md", "no track_forms_dir for the tracks in data/tracks/")
    elif "{track}" not in dfm["track_forms_dir"]:
        err(DATA / "config/drive-copy.md", "track_forms_dir has no {track}")
    folders = set(sfm.get("base_dir", "").split("/") + sfm.get("day_dir", "").split("/"))
    seen = {}
    for name in [""] + names:
        path = L.MAIN_TEACHER if not name else L.TRACKS / name / "config/teacher.yaml"
        if name in folders:
            err(L.TRACKS / name, f"track name '{name}' is a folder of base_dir or day_dir in config/storage.md")
        if not path.exists():
            err(path, "file not found (the classes of the track)")
            continue
        for cls in re.findall(r"\{class:\s*([^,}\s]+)", path.read_text(encoding="utf-8")):
            if cls in seen:
                err(path, f"class {cls} is also in {seen[cls]}")
            seen.setdefault(cls, shown(path))


def main():
    check_code_ascii()
    check_tracks()
    if L.TRACK:  # ATA_TRACK set: the main lessons first all the same
        L.use_track(None)
    check_lessons(full=True)
    tracks = L.tracks()
    for track in tracks:
        L.use_track(track)
        check_lessons(full=False)
    if tracks:
        L.use_track(None)
    for line in errors:
        print("ERROR   ", line)
    for line in warnings:
        print("WARNING ", line)
    print(f"{len(errors)} error(s), {len(warnings)} warning(s)")
    sys.exit(1 if errors else 0)


def check_lessons(full=True):
    """Classes, profiles, schedules, exceptions and plans of the main lessons (full: and the shared
    settings) or of the current track (L.use_track)."""
    cfg_path, parallels, config_classes = load_config()
    if full:
        check_preparation(parallels)
    else:
        check_profiles(parallels, check_storage())
        check_test_params()
        if L.CLASSROOM != DATA / "config/classroom.md":
            check_classroom(L.CLASSROOM)
        if not errors:
            check_workbook_topics(parallels)
    schedules = sorted(L.SCHEDULES.glob("*.md"))
    for orphan in sorted(set(p.name for p in L.EXCEPTIONS.glob("*.md")) - set(p.name for p in schedules)):
        err(L.EXCEPTIONS / orphan, f"no schedule file with this name in {shown(L.SCHEDULES)}/")
    if not schedules:
        err(L.SCHEDULES, "no schedule files")
    for sched in schedules:
        fm = L.frontmatter(sched.read_text(encoding="utf-8"))
        cal_fm, semesters = check_calendar(fm.get("school_year", ""))
        check_schedule(sched, config_classes, semesters)
        plan_dir = L.PLANS_ROOT / sched.stem
        prev_sem = L.previous_semester(sched.stem)
        plan_counts = {}
        for par in sorted(set(parallels) - {p.stem for p in plan_dir.glob("grade-*.md")}):
            warn(plan_dir, f"no thematic plan for {par} in {sched.stem}")
        for plan in sorted(plan_dir.glob("grade-*.md")):
            prev = plan_end(L.PLANS_ROOT / prev_sem / plan.name) if prev_sem else None
            pfm, count = check_plan(plan, parallels, prev)
            for c in pfm.get("classes", []):
                plan_counts[c] = (plan, count)
        exc_path = L.EXCEPTIONS / sched.name
        if exc_path.exists():
            check_exceptions(exc_path, {**fm, "_times": {int(r[0]): r[1] for r in L.table_rows(sched.read_text(encoding="utf-8")) if r[0].isdigit()}}, config_classes)
        if errors:
            continue
        # cross-check: lessons available by schedule + calendar (+ exceptions) vs lessons in the plan
        sfm, slots = L.load_schedule(sched)
        off = L.load_calendar(sfm["school_year"])
        if exc_path.exists():
            check_exception_matches(exc_path, sfm, slots, off, sorted(config_classes))
        for cls, (plan, count) in sorted(plan_counts.items()):
            have = sum(s.get("covers", 1) for k, _, s in L.class_lessons(cls, sfm, slots, off) if k is not None)
            if have < count:
                warn(plan, f"{cls}: {have} lessons in the term, plan has {count} ({count - have} not covered)")
            elif have > count:
                warn(plan, f"{cls}: {have} lessons in the term, plan has only {count}")
    if full and not errors:
        check_missing_schedules()


if __name__ == "__main__":
    main()
