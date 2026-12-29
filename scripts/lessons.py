#!/usr/bin/env python3
"""Compute lessons from the schedule, the school calendar and the thematic plans.

Usage:
  python3 scripts/lessons.py on 2026-11-09     # lessons of a day with plan topics
  python3 scripts/lessons.py class <class>     # all lessons of a class in the semester
  add --json for machine-readable output (date, class, lesson, topic, textbook/workbook/presentation refs)
  add --semester 2026-27-s2 to 'class' for another semester than today's

A semester is a schedule file data/schedule/<id>.md with its plans in
data/thematic-plan/<id>/. 'on' takes the semester of the date; between semesters
(holidays) the next one. A date in a term of the calendar without a schedule file is an
error: the file has to be added first. Lesson numbers continue across the semesters of a year:
they start from the first number in the semester's plan (no plan yet - the last
number of the previous semester's plan + 1).

'topic' is always the thematic plan topic; 'lesson_topic' is what the lesson is really
about: for parallels with 'topic_from: workbook' it is the workbook topic whose
printed number equals the lesson's number.

Exceptions to the schedule (cancelled, moved, merged, online lessons) come from
data/exceptions/<schedule file name> and are applied to every lesson list. A cancelled
lesson keeps its place in the day's list with 'cancelled: true' and no plan lesson:
later plan topics shift to the following lessons. An online lesson (distance learning)
is held as usual and has 'online: true'; plan topics do not shift.

Tracks: a set of lessons kept apart from the main ones (e.g. pedagogical patronage) has
its own data/tracks/<track>/ with config/teacher.yaml (its classes), config/classroom.md
(where the students work; without it - the main classroom), schedule/, exceptions/,
thematic-plan/, profiles/ (band and grade layers; common.md and headers.md stay shared) and
tests/. With ATA_TRACK=<track> every script works on that track only; without it - on the
main lessons only.

The script has no language-specific literals: data files are parsed by column
position, and the markers it needs (parity marks, day-off types) come from the
data files' front matter. See docs/FORMAT.md.
"""
import os
import re
import sys
import datetime as dt
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
# Data folder: data/ next to the code (a separate private repository), or ATA_DATA
# (tests and evals point it at examples/data; a git worktree at the main checkout).
DATA = Path(os.environ["ATA_DATA"]).expanduser().resolve() if os.environ.get("ATA_DATA") else REPO / "data"
TRACKS = DATA / "tracks"          # data/tracks/<track>/: lessons kept apart from the main ones
COMMON_PROFILES = DATA / "profiles"   # common.md and headers.md: shared by the main lessons and every track
TRACK_NAME = re.compile(r"[a-z0-9][a-z0-9-]*")


def use_track(name=None):
    """Point the data folders at a track (data/tracks/<name>/) or, with None, at the main lessons."""
    global TRACK, TRACK_DIR, SCHEDULES, PLANS_ROOT, PROFILES, EXCEPTIONS, TEACHER, TESTS, CLASSROOM
    if name and not (TRACK_NAME.fullmatch(name) and (TRACKS / name).is_dir()):
        known = ", ".join(tracks()) or "none"
        sys.exit(f"Unknown track '{name}' (ATA_TRACK): no folder {TRACKS / name}. Tracks: {known}")
    TRACK = name or None
    TRACK_DIR = TRACKS / name if name else DATA
    SCHEDULES = TRACK_DIR / "schedule"
    PLANS_ROOT = TRACK_DIR / "thematic-plan"
    PROFILES = TRACK_DIR / "profiles"   # band-*.md and grade-NN.md layers
    EXCEPTIONS = TRACK_DIR / "exceptions"
    TEACHER = TRACK_DIR / "config/teacher.yaml"   # classes; the other teacher settings: MAIN_TEACHER
    TESTS = TRACK_DIR / "tests"
    own = TRACK_DIR / "config/classroom.md"   # where the students work: a track may have its own
    CLASSROOM = own if own.exists() else DATA / "config/classroom.md"


def tracks():
    """Names of the tracks in data/tracks/."""
    return sorted(p.name for p in TRACKS.iterdir() if p.is_dir() and TRACK_NAME.fullmatch(p.name)) if TRACKS.is_dir() else []


def teacher_files():
    """[(track, config/teacher.yaml)]: '' for the main lessons, then every track; existing files only."""
    files = [("", DATA / "config/teacher.yaml")] + [(n, TRACKS / n / "config/teacher.yaml") for n in tracks()]
    return [(name, path) for name, path in files if path.exists()]


def track_of_class(cls):
    """Track whose config/teacher.yaml lists a class ('' for the main lessons), or None."""
    return next((name for name, path in teacher_files() if cls in read_teacher(path)["classes"]), None)


def class_hint(cls):
    """Where to look for a class that is not in the current lessons: '' or a hint about its track."""
    where = track_of_class(cls)
    if where is None or where == (TRACK or ""):
        return ""
    return f" (class {cls} is in track '{where}': run with ATA_TRACK={where})" if where else \
        f" (class {cls} is in the main lessons: run without ATA_TRACK)"


MAIN_TEACHER = DATA / "config/teacher.yaml"
use_track(os.environ.get("ATA_TRACK", "").strip() or None)
ACTIONS = ("cancel", "move", "merge", "online")
WEEKDAY = ["Mon", "Tue", "Wed", "Thu", "Fri"]


QUOTES = "\"'"


def _unquote(value):
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in QUOTES:
        return value[1:-1]
    return value


def _scan(text, stop):
    """Positions of characters in 'stop' that are outside quotes.

    A quote opens only at the start of a value or list item (after '[', ',' or
    spaces), as in YAML, so an apostrophe inside a word does not open one.
    """
    found, quote = [], None
    for i, ch in enumerate(text):
        if quote:
            if ch == quote:
                quote = None
        elif ch in QUOTES and text[:i].rstrip()[-1:] in ("", "[", ","):
            quote = ch
        elif ch in stop:
            found.append(i)
    return found


def front_value(raw):
    """A front matter value: comment ('#' after a space, outside quotes) cut, quotes removed, [a, b] lists split."""
    raw = raw.strip()
    cut = [i for i in _scan(raw, "#") if i == 0 or raw[i - 1] in " \t"]
    if cut:
        raw = raw[:cut[0]].rstrip()
    if raw.startswith("[") and raw.endswith("]"):
        body = raw[1:-1]
        bounds = [-1] + _scan(body, ",") + [len(body)]
        items = [body[a + 1:b] for a, b in zip(bounds, bounds[1:])]
        return [_unquote(v) for v in items if v.strip()]
    return _unquote(raw)


def frontmatter(text):
    """Flat YAML front matter: scalars and [a, b] lists."""
    fm = {}
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    for line in (m[1].splitlines() if m else []):
        if ":" in line and not line.startswith(" "):
            key, val = line.split(":", 1)
            fm[key.strip()] = front_value(val)
    return fm


CLASS_ROW = re.compile(r"^\s+- \{(.*)\}\s*(?:#.*)?$")


def read_teacher(path=None):
    """config/teacher.yaml (the current lessons' one by default) in the small YAML subset it uses.

    {"fields": top-level scalars (teacher, subject, ...), "parallels": {grade-NN: [class rows]},
     "classes": {class: class row}, "sections": {name: {key: value}} (e.g. rules)}.
    A class row '- {class: 5-A, group: 1, ...}' gives its values as text, null or empty as None, and
    'line': its line number. Comments after '#' are allowed on every line. The one reader of the file:
    scripts never parse it with their own patterns.
    """
    out = {"fields": {}, "parallels": {}, "classes": {}, "sections": {}}
    section = parallel = None
    for no, line in enumerate(Path(path or TEACHER).read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m = CLASS_ROW.match(line)
        if m:
            row = {}
            for part in m[1].split(","):
                key, colon, value = part.partition(":")
                if colon and key.strip():
                    value = front_value(value)
                    row[key.strip()] = None if value in ("null", "") else value
            row["line"] = no
            if section == "parallels" and parallel:
                out["parallels"][parallel].append(row)
            if row.get("class") and row["class"] not in out["classes"]:
                out["classes"][row["class"]] = row
            continue
        if not line[0].isspace():
            key, _, value = line.partition(":")
            section, parallel = key.strip(), None
            value = front_value(value)
            if value != "":
                out["fields"][section] = value
            else:
                out["sections"].setdefault(section, {})
            continue
        m = re.match(r"^  (grade-\d{2}):\s*(?:#.*)?$", line)
        if m and section == "parallels":
            parallel = m[1]
            out["parallels"].setdefault(parallel, [])
            continue
        m = re.match(r"^\s+(\w+):\s*(.*)$", line)
        if m and section in out["sections"] and section != "parallels":
            out["sections"][section][m[1]] = front_value(m[2])
    return out


def table_rows(text):
    """Data rows of all markdown tables (header and separator rows skipped)."""
    rows, header_next = [], True
    for line in text.splitlines():
        if not line.startswith("|"):
            header_next = True
            continue
        if re.match(r"^\|\s*:?-", line):
            continue
        if header_next:
            header_next = False
            continue
        rows.append([c.strip() for c in line.strip().strip("|").split("|")])
    return rows


def md_tables(text):
    """Markdown tables of a text in order: [(header cells, data rows)]."""
    out, cur = [], None
    for line in text.splitlines():
        if not line.startswith("|"):
            cur = None
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cur is None:
            cur = (cells, [])
            out.append(cur)
        elif not re.match(r"^\|\s*:?-", line):
            cur[1].append(cells)
    return out


def date(s):
    return dt.date.fromisoformat(s)


def load_calendar(year):
    """Periods without lessons. Columns: type, name, start, end, status."""
    text = (DATA / f"calendar/{year}.md").read_text(encoding="utf-8")
    off = set(frontmatter(text).get("off_types", []))
    return [(date(r[2]), date(r[3])) for r in table_rows(text) if r[0] in off]


def day_off(year, day):
    """(type, name) of the calendar period without lessons that holds day, or None."""
    text = (DATA / f"calendar/{year}.md").read_text(encoding="utf-8")
    off = set(frontmatter(text).get("off_types", []))
    return next(((r[0], r[1]) for r in table_rows(text) if r[0] in off and date(r[2]) <= day <= date(r[3])), None)


def why_no_lessons(fm, day):
    """Reason a day of the term has no lessons; exits for a day outside every term and holiday."""
    period = day_off(fm["school_year"], day)
    if period:
        return f"No lessons: {period[1]}."
    if not date(fm["valid_from"]) <= day <= date(fm["valid_to"]):
        terms = ", ".join(f"{s} {a}..{b}" for s, a, b in semesters())
        sys.exit(f"{day} is outside every term and holiday of the calendar ({terms})")
    if day.weekday() > 4:
        return "No lessons: weekend."
    return f"No lessons in the schedule on {WEEKDAY[day.weekday()]}."


def load_schedule(path):
    """Grid (the first table): lesson no, time, then one column per weekday Mon..Fri.

    The second table, if any, lists changes of the school timetable during the term
    (fm['_changes'], see school_changes); the lesson lists of the scripts do not use it.
    """
    text = path.read_text(encoding="utf-8")
    fm = frontmatter(text)
    marks = {fm["mark_even"].rstrip("."): "even", fm["mark_odd"].rstrip("."): "odd"}
    slots = []
    found = md_tables(text)
    header, grid = found[0] if found else ([], [])
    fm["_times"] = {int(row[0]): row[1] for row in grid}
    fm["_days"] = header[2:7]
    fm["_changes"] = school_changes(found[1][1] if len(found) > 1 else [], fm["_days"], path)
    fm["_exceptions"] = load_exceptions(EXCEPTIONS / path.name)
    for row in grid:
        n, time, cells = int(row[0]), row[1], row[2:7]
        for wd, cell in enumerate(cells):
            for entry in filter(None, (e.strip() for e in cell.split(","))):
                m = re.match(r"^(\S+)(?:\s*\((\S+?)\.?\))?$", entry)
                slots.append({"wd": wd, "n": n, "time": time, "class": m[1],
                              "weeks": marks.get(m[2], "all") if m[2] else "all"})
    return fm, slots


def school_changes(rows, days, path):
    """Changes of the school timetable during the term (second table of the schedule file).

    Columns: from date, day, slot, class, new day, new slot, note. From the date on, the
    lesson of the class on that day and slot is on the new day (empty - the same day) and
    slot (empty - the same slot). Days are written as in the grid header. Lesson lists,
    day folders and plan numbering keep the grid; school_lessons applies the changes
    (comparing the timetable with Mriia).
    """
    out = []
    for r in rows:
        r = r + [""] * (7 - len(r))
        try:
            out.append({"from": date(r[0]), "wd": days.index(r[1]), "n": int(r[2]), "class": r[3],
                        "to_wd": days.index(r[4]) if r[4] else days.index(r[1]),
                        "to_n": int(r[5]) if r[5] else int(r[2]), "note": r[6]})
        except ValueError:
            sys.exit(f"{path}: cannot read timetable change '{' | '.join(r)}'; run scripts/validate.py")
    return out


def load_exceptions(path):
    """Exceptions to the schedule; [] if the file does not exist.

    Columns: date, slot, classes, action, new date, new slot, note. Empty slot - every
    lesson of the class that day; empty new slot - the same slot number. Action words
    and the all-classes marker come from the front matter (action_cancel, action_move,
    action_merge, action_online, all_marker). classes None means all classes.
    """
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8")
    fm = frontmatter(text)
    kinds = {fm.get(f"action_{a}"): a for a in ACTIONS}
    out = []
    for r in table_rows(text):
        r = r + [""] * (7 - len(r))
        try:
            out.append({"date": date(r[0]), "slot": int(r[1]) if r[1] else None,
                        "classes": None if r[2] == fm.get("all_marker") else [c.strip() for c in r[2].split(",") if c.strip()],
                        "action": kinds.get(r[3]), "to_date": date(r[4]) if r[4] else None,
                        "to_slot": int(r[5]) if r[5] else None, "note": r[6]})
        except ValueError:
            sys.exit(f"{path}: cannot read row '{' | '.join(r)}'; run scripts/validate.py")
    return out


def load_plan(path):
    """Unit lines '**<word> N. Title**' followed by tables; columns named by front matter 'columns'."""
    text = path.read_text(encoding="utf-8")
    fm = frontmatter(text)
    cols = fm.get("columns") or ["n", "topic"]
    topics, unit = {}, None
    for line in text.splitlines():
        m = re.match(r"^\*\*\S+ (\d+)\. (.+)\*\*$", line)
        if m:
            unit = (int(m[1]), m[2])
            continue
        if re.match(r"^\|\s*\d+\s*\|", line):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            row = dict(zip(cols, cells))
            refs = {k: [v.strip() for v in row.get(k, "").split(",") if v.strip()]
                    for k in ("textbook", "workbook", "presentation")}
            topics[int(cells[0])] = (unit, row.get("topic", cells[1] if len(cells) > 1 else ""), refs, row.get("notes", ""))
    return fm, topics


def profile_layers(grade):
    """Profile files that apply to a grade, least specific first."""
    grade = int(grade)
    layers = [COMMON_PROFILES / "common.md"]
    for p in sorted(PROFILES.glob("band-*.md")):
        if str(grade) in frontmatter(p.read_text(encoding="utf-8")).get("grades", []):
            layers.append(p)
    layers.append(PROFILES / f"grade-{grade:02d}.md")
    return [p for p in layers if p.exists()]


def profile_fields(grade):
    """Front matter fields of a grade's profile; more specific layers win."""
    fields = {}
    for p in profile_layers(grade):
        fields.update(frontmatter(p.read_text(encoding="utf-8")))
    return fields


def day_note_wanted(grade):
    """False when the profile of a parallel turns the day note off (day_note: false), e.g. a track."""
    return str(profile_fields(grade).get("day_note", "true")) != "false"


def practice_max_pages(grade):
    """Most A4 pages a practice sheet of a parallel may take (profile field practice_max_pages, default 1)."""
    value = str(profile_fields(grade).get("practice_max_pages", "1"))
    return int(value) if value.isdigit() and int(value) > 0 else 1


def textbook_index(grade):
    """data/curriculum/textbook-grade-NN.md of a grade, or the index of a textbook for several grades
    (textbook-grade-10-11.md) that covers it; None."""
    folder = DATA / "curriculum"
    own = folder / f"textbook-grade-{int(grade):02d}.md"
    if own.exists():
        return own
    for p in sorted(folder.glob("textbook-grade-*-*.md")):
        lo, hi = p.stem.split("-")[-2:]
        if lo.isdigit() and hi.isdigit() and int(lo) <= int(grade) <= int(hi):
            return p
    return None


def publish_artifacts(grade, semester):
    """Artifacts published to Mriia for a grade in a semester, or None if no profile sets them.
    The field 'publish_artifacts_<semester>' wins over 'publish_artifacts' (in any layer)."""
    fields = profile_fields(grade)
    return fields.get(f"publish_artifacts_{semester}", fields.get("publish_artifacts"))


def load_workbook(grade):
    """Workbook index of a grade: number printed in the workbook -> index row, title, PDF pages."""
    path = DATA / f"curriculum/workbook-grade-{int(grade):02d}.md"
    if not path.exists():
        return {}
    text = path.read_text(encoding="utf-8")
    offset = int(frontmatter(text).get("page_offset", 0))
    topics = {}
    for r in table_rows(text):
        printed = r[3] if len(r) > 3 else ""
        book_pages = re.sub(r"\d+", lambda m: str(int(m[0]) - offset), r[2])
        for n in filter(None, (x.strip() for x in printed.split(","))):
            topics[int(n)] = {"index": r[0], "title": r[1], "pages": r[2], "printed": book_pages}
    return topics


def semesters():
    """[(id, valid_from, valid_to)] of every schedule file, in date order."""
    out = []
    for p in SCHEDULES.glob("*.md"):
        fm = frontmatter(p.read_text(encoding="utf-8"))
        out.append((p.stem, date(fm["valid_from"]), date(fm["valid_to"])))
    return sorted(out, key=lambda x: x[1])


def calendar_terms():
    """[(semester id, name, start, end)] of every calendar file, in date order: term N of <year>.md is <year>-sN."""
    out = []
    for p in (DATA / "calendar").glob("*.md"):
        text = p.read_text(encoding="utf-8")
        kind = frontmatter(text).get("semester_type")
        terms = sorted((date(r[2]), date(r[3]), r[1]) for r in table_rows(text) if kind and r[0] == kind)
        out += [(f"{p.stem}-s{n}", name, start, end) for n, (start, end, name) in enumerate(terms, 1)]
    return sorted(out, key=lambda x: x[2])


def missing_schedule(day):
    """Why the lessons of a date are unknown: it is in a term of the calendar that has no schedule file. Otherwise None."""
    for sem, name, start, end in calendar_terms():
        if start <= day <= end and not any(a <= end and b >= start for _, a, b in semesters()):
            return f"{day} is in '{name}' of the calendar ({start}..{end}), but it has no schedule file: add {schedule_path(sem)}"
    return None


_warned = set()


def semester_for(day=None):
    """Semester of a date (today by default): the one it falls in, else the next one, else the last.

    A date in a term without a schedule file: an error for a given date, so that a day with lessons is not
    reported as free or filed under another semester; a warning when the date is only today's default."""
    given, day = day is not None, day or dt.date.today()
    terms = semesters()
    if not terms:
        sys.exit(f"No schedule files in {SCHEDULES}")
    problem = missing_schedule(day)
    if problem and given:
        sys.exit(problem)
    sem = next((sem for sem, _, end in terms if day <= end), terms[-1][0])
    if problem and problem not in _warned:
        _warned.add(problem)
        print(f"WARNING {problem}. Using {sem}", file=sys.stderr)
    return sem


def pick_semester(sem=None, day=None):
    """An explicitly given semester (checked), or the semester of a date / today."""
    if sem:
        if not schedule_path(sem).exists():
            sys.exit(f"Unknown semester {sem}: no {schedule_path(sem)}")
        return sem
    return semester_for(day)


def schedule_path(sem):
    return SCHEDULES / f"{sem}.md"


def previous_semester(sem):
    """The semester before sem in the same school year (ids '<year>-s<N>'), or None."""
    year = sem.rsplit("-s", 1)[0]
    earlier = sorted(p.stem for p in SCHEDULES.glob("*.md") if p.stem < sem and p.stem.rsplit("-s", 1)[0] == year)
    return earlier[-1] if earlier else None


def load_semester(sem):
    """(schedule front matter, slots, days off, plans) of a semester."""
    fm, slots = load_schedule(schedule_path(sem))
    return fm, slots, load_calendar(fm["school_year"]), load_plans(sem)


def first_lesson(cls, sem, plans=None):
    """Number of the first lesson of a class in a semester."""
    plans = load_plans(sem) if plans is None else plans
    if cls in plans and plans[cls][1]:
        return min(plans[cls][1])
    prev = previous_semester(sem)
    before = load_plans(prev).get(cls) if prev else None
    return max(before[1]) + 1 if before and before[1] else 1


def take_option(argv, name):
    """(value of '--name value' or None, argv without it)."""
    if name not in argv:
        return None, argv
    i = argv.index(name)
    if i + 1 >= len(argv):
        sys.exit(f"{name} needs a value")
    return argv[i + 1], argv[:i] + argv[i + 2:]


def load_plans(sem):
    """Thematic plans of a semester keyed by class, with the profile fields needed to read them."""
    plans = {}
    for p in (PLANS_ROOT / sem).glob("grade-*.md"):
        pfm, topics = load_plan(p)
        # data/[tracks/<track>/]thematic-plan/<semester>/grade-NN.md
        pfm["_path"] = str(p.relative_to(DATA.parent) if p.is_relative_to(DATA.parent) else p)
        pfm["_fields"] = profile_fields(pfm["grade"])
        pfm["_workbook"] = load_workbook(pfm["grade"]) if pfm["_fields"].get("topic_from") == "workbook" else {}
        for c in pfm["classes"]:
            plans[c] = (pfm, topics)
    return plans


def real_topic(pfm, topics, k):
    """(lesson topic, workbook refs) of lesson k, honouring the profile's topic_from."""
    if pfm.get("_fields", {}).get("topic_from") == "workbook":
        entry = pfm["_workbook"].get(k)
        return (entry["title"], [entry["index"]]) if entry else (None, [])
    _, topic, refs, _ = topics.get(k, (None, None, {}, ""))
    return topic, refs.get("workbook", [])


def school_days(fm, off):
    """Working days of the term with the study-week number.

    Weeks are counted from week_count_from (week 1); with parity_skips_holidays weeks
    without working days are not counted. week_count_from may be before the term
    (e.g. semester 2 continuing the parity of semester 1).
    """
    start, end = date(fm["valid_from"]), date(fm["valid_to"])
    origin = date(fm["week_count_from"])
    origin -= dt.timedelta(days=origin.weekday())
    skip = fm.get("parity_skips_holidays") == "true"
    week, last_monday, day = 0, None, min(origin, start)
    while day <= end:
        if day.weekday() < 5 and not any(s <= day <= e for s, e in off):
            monday = day - dt.timedelta(days=day.weekday())
            if monday != last_monday:
                week = week + 1 if skip else (monday - origin).days // 7 + 1
                last_monday = monday
            if day >= start:
                yield day, week
        day += dt.timedelta(days=1)


def scheduled(cls, fm, slots, off):
    """Yield (date, slot) for every lesson of a class by the schedule, before exceptions."""
    mine = sorted((s for s in slots if s["class"] == cls), key=lambda s: s["n"])
    for day, week in school_days(fm, off):
        parity = "even" if week % 2 == 0 else "odd"
        for s in mine:
            if s["wd"] == day.weekday() and s["weeks"] in ("all", parity):
                yield day, s


def matches(e, cls, day, n):
    """Does exception e apply to the lesson of class cls on day in slot n?"""
    return e["date"] == day and e["slot"] in (None, n) and (e["classes"] is None or cls in e["classes"])


def class_lessons(cls, fm, slots, off, first=1):
    """Yield (lesson number, date, slot) for every lesson of a class, exceptions applied.

    Moves are applied first; cancel and merge rows refer to the date and slot where the
    lesson really is. A cancelled lesson is yielded with number None. Slots of affected
    lessons are copies with extra keys: 'cancelled', 'covers' (plan lessons taught, 2 for
    a merge), 'moved_from' (original date), 'note', 'online' (held online; its row's note
    is added to 'note'). Numbering starts at 'first'.
    """
    exc = fm.get("_exceptions", [])
    times = fm.get("_times", {})
    held = []
    for day, s in scheduled(cls, fm, slots, off):
        e = next((e for e in exc if e["action"] == "move" and matches(e, cls, day, s["n"])), None)
        if e:
            n = e["to_slot"] or s["n"]
            s = dict(s, wd=e["to_date"].weekday(), n=n, time=times.get(n, s["time"]),
                     moved_from=day.isoformat(), note=e["note"])
            day = e["to_date"]
        held.append((day, s))
    held.sort(key=lambda x: (x[0], x[1]["n"]))
    k = first - 1
    for day, s in held:
        e = next((e for e in exc if e["action"] in ("cancel", "merge") and matches(e, cls, day, s["n"])), None)
        if e and e["action"] == "cancel":
            yield None, day, dict(s, cancelled=True, note=e["note"])
            continue
        if e:
            s = dict(s, covers=2, note=e["note"])
        o = next((e for e in exc if e["action"] == "online" and matches(e, cls, day, s["n"])), None)
        if o:
            s = dict(s, online=True, note="; ".join(filter(None, (s.get("note", ""), o["note"]))))
        k += 1
        yield k, day, s
        k += s.get("covers", 1) - 1


def school_lessons(cls, fm, slots, off):
    """Yield (date, slot) of every lesson of a class by the school timetable.

    The lessons of class_lessons (exceptions applied, cancelled ones with 'cancelled')
    with the timetable changes of the schedule file applied: a lesson on a changed day
    and slot from the change date on, not moved by an exception, goes to the new day of
    the same week and the new slot; its slot gets 'change' (the change row).
    """
    times = fm.get("_times", {})
    out = []
    for _, day, s in class_lessons(cls, fm, slots, off):
        c = None if s.get("moved_from") else next(
            (c for c in reversed(fm.get("_changes", [])) if c["class"] == cls and c["wd"] == day.weekday()
             and c["n"] == s["n"] and day >= c["from"]), None)
        if c:
            day = day + dt.timedelta(days=c["to_wd"] - c["wd"])
            s = dict(s, wd=c["to_wd"], n=c["to_n"], time=times.get(c["to_n"], s["time"]), change=c)
        out.append((day, s))
    yield from sorted(out, key=lambda x: (x[0], x[1]["n"]))


def lesson_record(cls, k, day, s, plan):
    pfm, topics = plan if plan else ({}, {})
    unit, topic, refs, notes = topics.get(k, (None, None, {}, ""))
    lesson_topic, workbook = real_topic(pfm, topics, k)
    extra = range(k + 1, k + s.get("covers", 1)) if k else []
    return {
        "date": day.isoformat(), "weekday": WEEKDAY[day.weekday()], "slot": s["n"], "time": s["time"],
        "class": cls, "grade": pfm.get("grade"), "plan_file": pfm.get("_path"), "lesson": k,
        "unit": unit[0] if unit else None, "unit_title": unit[1] if unit else None,
        "topic": topic, "lesson_topic": lesson_topic, "in_plan": topic is not None, "notes": notes,
        "textbook": refs.get("textbook", []), "workbook": workbook,
        "workbook_pages": pfm.get("_workbook", {}).get(k, {}).get("pages"),
        "workbook_printed_pages": pfm.get("_workbook", {}).get(k, {}).get("printed"),
        "presentation": refs.get("presentation", []),
        "textbook_md": pfm.get("textbook_md"), "presentations": pfm.get("presentations", []),
        "safety_briefing": pfm.get("safety_briefing"),
        "cancelled": s.get("cancelled", False), "online": s.get("online", False), "moved_from": s.get("moved_from"),
        "merged": [{"lesson": j, "topic": topics.get(j, (None, None))[1], "lesson_topic": real_topic(pfm, topics, j)[0]} for j in extra],
        "exception_note": s.get("note", ""),
    }


def main():
    import json
    sem, argv = take_option(sys.argv[1:], "--semester")
    args = [a for a in argv if a != "--json"]
    as_json = "--json" in argv
    if len(args) != 2 or args[0] not in ("on", "class"):
        sys.exit(__doc__)
    cmd, arg = args
    sem = pick_semester(sem, date(arg) if cmd == "on" else None)
    fm, slots, off, plans = load_semester(sem)
    known = sorted({s["class"] for s in slots})
    if cmd == "class" and arg not in known:
        sys.exit(f"Unknown class {arg}: not in {schedule_path(sem).name}. Classes: {', '.join(known)}{class_hint(arg)}")
    if cmd == "class":
        recs = [lesson_record(arg, k, day, s, plans.get(arg))
                for k, day, s in class_lessons(arg, fm, slots, off, first_lesson(arg, sem, plans))]
    else:
        target, recs = date(arg), []
        for cls in {s["class"] for s in slots}:
            for k, day, s in class_lessons(cls, fm, slots, off, first_lesson(cls, sem, plans)):
                if day == target:
                    recs.append(lesson_record(cls, k, day, s, plans.get(cls)))
        recs.sort(key=lambda r: r["slot"])
        reason = why_no_lessons(fm, target) if not recs else None
    if as_json:
        print(json.dumps(recs, ensure_ascii=False, indent=1))
        return
    if not recs:
        print(reason or "No lessons.")
    elif cmd == "class":
        print(f"# {sem}")
    for r in recs:
        topic = r["lesson_topic"] or "- outside this term's plan"
        number = "+".join(str(n) for n in [r["lesson"]] + [m["lesson"] for m in r["merged"]])
        if r["cancelled"]:
            number, topic = "--", "CANCELLED"
        if r["moved_from"]:
            topic += f"  (moved from {dt.date.fromisoformat(r['moved_from']):%d.%m})"
        if r["online"]:
            topic += "  (online)"
        if r["exception_note"]:
            topic += f"  [{r['exception_note']}]"
        d = dt.date.fromisoformat(r["date"])
        if cmd == "class":
            print(f"{d:%d.%m.%Y} {r['weekday']} #{r['slot']}  lesson {number:>2}  {topic}")
        else:
            print(f"{r['slot']}. {r['time']}  {r['class']:<5} lesson {number:>2}: {topic}")


if __name__ == "__main__":
    main()
