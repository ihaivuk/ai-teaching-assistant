#!/usr/bin/env python3
"""Compare the Mriia journals with the schedule, plans and exceptions of the repository.

Usage:
  python3 scripts/journal_check.py expect 2026-11-01 2026-11-15 [<class> ...]
      one line of JSON for skills/mriia-journal-export/scripts/collect.js: for every class
      its Mriia journal id and the lessons we expect (date, start, plan lesson, plan topic)
  python3 scripts/journal_check.py report result.json [--json] [--xlsx out.xlsx]
      report from the result of collect.js: schedule differences with suggested exception
      rows, topics that differ from the plan, lessons without topic / study notes /
      homework, homework counters

  python3 scripts/journal_check.py timetable ids [<class> ...] [--today YYYY-MM-DD]
      one line of JSON for skills/mriia-timetable-check/scripts/timetable.js: the week
      of today (Monday..Sunday) and the Mriia journal id of every class
  python3 scripts/journal_check.py timetable report mriia.json [--today YYYY-MM-DD] [--json]
      the Mriia timetable of the week of today against the school timetable: the grid with the
      timetable changes of the schedule file (second table) and the exceptions; groups of
      lessons that differ: kind 'time' (same date, other lesson number), 'extra' (only in
      Mriia), 'missing' (not in Mriia), with day, lesson numbers and times, dates; the
      parity of the week and of the lesson in the grid and a hint how to fix it

Result rows of collect.js: [class, date, start, kind, plan lesson, Mriia topic, notes, homeworks]
  kind: ok, topic (Mriia topic differs from the plan), empty (no topic in Mriia),
        missing (expected, not in Mriia), extra (in Mriia, not expected)
  homeworks: [[deadline, received, completed, total, files], ...] of this lesson
No language-specific literals: exception words come from data/exceptions/<semester>.md,
xlsx column titles from data/config/reports.md.
"""
import datetime as dt
import json
import re
import sys
from pathlib import Path

import lessons as L
import publish_prep

REPORTS = L.DATA / "config/reports.md"
TOPIC_PREFIX = 40
MOVE_WINDOW_DAYS = 6


def norm(text, size=TOPIC_PREFIX):
    """Lower case letters and digits only, for comparing topics."""
    return re.sub("[^0-9a-z\u0400-\u04ff]+", "", (text or "").lower())[:size]  # same as collect.js


def expect(start, end, only=()):
    """Expected lessons per class in start..end (cancelled ones left out)."""
    problem = L.missing_schedule(L.date(start)) or L.missing_schedule(L.date(end))
    if problem:  # otherwise every lesson of that term would look extra in Mriia
        sys.exit(problem)
    classes, _ = publish_prep.teacher_config()
    out = {"from": start, "to": end, "classes": []}
    terms = [s for s, a, b in L.semesters() if not (L.date(end) < a or L.date(start) > b)]
    for cls, ids in sorted(classes.items()):
        if (only and cls not in only) or not ids.get("mriia_epy_id"):
            continue
        rows = []
        for sem in terms:
            fm, slots, off, plans = L.load_semester(sem)
            if cls not in {s["class"] for s in slots}:
                continue
            plan = plans.get(cls, ({}, {}))
            for k, day, s in L.class_lessons(cls, fm, slots, off, L.first_lesson(cls, sem, plans)):
                if k is None or not start <= day.isoformat() <= end:
                    continue
                topic = plan[1].get(k, (None, ""))[1] or ""
                rows.append([day.isoformat(), s["time"][:5], k, norm(topic)])
        out["classes"].append([cls, int(ids["mriia_epy_id"]), rows])
    return out


def timetable_week(today=None, sem=None):
    """(front matter, slots, days off, Monday, Sunday) of the week of today.

    The timetable check answers one question: are this week's lessons in their places in Mriia.
    """
    today = today or dt.date.today()
    start = today - dt.timedelta(days=today.weekday())
    end = start + dt.timedelta(days=6)
    sem = sem or L.semester_for(start)
    fm, slots = L.load_schedule(L.schedule_path(sem))
    off = L.load_calendar(fm["school_year"])
    return fm, slots, off, start, end


def timetable_ids(only=(), today=None, sem=None):
    """Week and Mriia journal ids for timetable.js."""
    fm, slots, _, start, end = timetable_week(today, sem)
    classes, _ = publish_prep.teacher_config()
    taught = {s["class"] for s in slots}
    ids = [[c, int(v["mriia_epy_id"])] for c, v in classes.items()
           if v.get("mriia_epy_id") and c in taught and (not only or c in only)]
    return {"from": start.isoformat(), "to": end.isoformat(), "classes": ids}


def timetable(mriia, today=None, sem=None):
    """Groups of lessons of the week of today where the Mriia timetable differs from the school one.

    mriia: {"classes": {class: [[date, start], ...]}, "errors": [...]} from timetable.js.
    A cancelled lesson (exceptions) may be in Mriia or not. Same date, one lesson only in
    Mriia and one only expected - kind 'time'. Groups: same class, kind, weekday, lesson
    numbers and times; 'change' - the timetable change row behind the expected lesson (or
    behind the Mriia lesson being out of date), 'past' - dates before today, 'holiday' -
    every date in a period without lessons.

    Parity: 'week' of the report - study-week number and 'even' / 'odd' (None in a week
    without lessons); 'weeks' of a group - when the lesson is in the grid: 'all', 'even',
    'odd' (None - no such lesson in the grid); 'hint' - how to fix it:
      'remove'       - no such lesson of the class in the grid;
      'other_parity' - the lesson is in the grid only in weeks of the other parity: in
                       Mriia it must stand every other week, not this one;
      'add', 'move'  - add the lesson / move it to the expected number, every week;
      'add_parity', 'move_parity' - the same, only in weeks of parity 'weeks'
                       (every other week);
      'holiday'      - a lesson in the holidays.
    """
    today = today or dt.date.today()
    fm, slots, off, start, end = timetable_week(today, sem)
    classes, _ = publish_prep.teacher_config()
    n_of = {t[:5]: n for n, t in fm["_times"].items()}
    days = fm["_days"]
    groups, checked = {}, []
    weeks_of = [w for d, w in L.school_days(fm, off) if start <= d <= end]
    week = {"n": weeks_of[0], "parity": "even" if weeks_of[0] % 2 == 0 else "odd"} if weeks_of else {"n": None, "parity": None}

    def slot(t):
        return [n_of.get(t), t] if t else None

    def grid_weeks(cls, day, t):
        """Parity of the grid lesson of a class on this weekday and lesson number."""
        return next((x["weeks"] for x in slots if x["class"] == cls and x["wd"] == day.weekday() and x["n"] == n_of.get(t)), None)

    def hint(kind, day, rule):
        if kind == "extra":
            if any(a <= day <= b for a, b in off):
                return "holiday"
            return "other_parity" if rule in ("even", "odd") and rule != week["parity"] else "remove"
        base = "add" if kind == "missing" else "move"
        return base + "_parity" if rule in ("even", "odd") else base

    def old_change(cls, day, t):
        return next((c for c in reversed(fm["_changes"]) if c["class"] == cls and c["wd"] == day.weekday()
                     and n_of.get(t) == c["n"] and day >= c["from"]), None)

    for cls, cfg in classes.items():
        if cls not in mriia.get("classes", {}):
            continue
        checked.append(cls)
        want, skip = {}, set()
        for day, s in L.school_lessons(cls, fm, slots, off):
            if start <= day <= end:
                (skip.add((day, s["time"][:5])) if s.get("cancelled") else want.__setitem__((day, s["time"][:5]), s))
        have = {(L.date(d), t[:5]) for d, t in mriia["classes"][cls] if start.isoformat() <= d <= end.isoformat()}
        missing = sorted(set(want) - have)
        extra = sorted(have - set(want) - skip)
        found = []
        for day in sorted({d for d, _ in missing} & {d for d, _ in extra}):
            m = [x for x in missing if x[0] == day]
            e = [x for x in extra if x[0] == day]
            for a, b in zip(e, m):
                found.append(("time", day, a[1], b[1], want[b].get("change") or old_change(cls, day, a[1]), want[b]["weeks"]))
                missing.remove(b)
                extra.remove(a)
        found += [("extra", d, t, None, old_change(cls, d, t), grid_weeks(cls, d, t)) for d, t in extra]
        found += [("missing", d, None, t, want[(d, t)].get("change"), want[(d, t)]["weeks"]) for d, t in missing]
        for kind, day, t_m, t_e, change, rule in sorted(found, key=lambda x: x[1]):
            wd = day.weekday()
            key = (cls, kind, wd, t_m, t_e)
            g = groups.setdefault(key, {
                "class": cls, "group": cfg.get("group"), "kind": kind,
                "day": days[wd] if wd < len(days) else L.WEEKDAY[wd] if wd < 5 else str(wd),
                "mriia": slot(t_m), "expected": slot(t_e), "weeks": rule, "hint": hint(kind, day, rule),
                "dates": [], "past": 0, "holiday": True,
                "change": {"from": change["from"].isoformat(), "day": days[change["wd"]], "n": change["n"],
                           "to_day": days[change["to_wd"]], "to_n": change["to_n"], "note": change["note"]} if change else None})
            g["dates"].append(day.isoformat())
            g["past"] += day < today
            g["holiday"] = g["holiday"] and any(a <= day <= b for a, b in off)
    order = {c: i for i, c in enumerate(classes)}
    out = sorted(groups.values(), key=lambda g: (order.get(g["class"], 99), g["dates"][0]))
    return {"from": start.isoformat(), "to": end.isoformat(), "today": today.isoformat(), "week": week, "checked": checked,
            "same": [c for c in checked if not any(g["class"] == c for g in out)],
            "groups": out, "errors": mriia.get("errors", [])}


def show_timetable(report):
    w = report["week"]
    print(f"Mriia timetable {report['from']}..{report['to']} (today {report['today']}; "
          f"study week {w['n'] or '-'}, {w['parity'] or 'no lessons'}): "
          f"{len(report['checked'])} classes checked, same as the school timetable: {', '.join(report['same']) or '-'}")
    for g in report["groups"]:
        m = f"lesson {g['mriia'][0]} ({g['mriia'][1]})" if g["mriia"] else "no lesson"
        e = f"lesson {g['expected'][0]} ({g['expected'][1]})" if g["expected"] else "no lesson"
        extra = [f"{g['past']} past"] if g["past"] else []
        extra += ["holidays"] if g["holiday"] else []
        extra += [f"timetable change from {g['change']['from']}"] if g["change"] else []
        extra += [f"grid: {g['weeks'] or 'not in grid'} weeks", f"fix: {g['hint']}"]
        print(f"  {g['class']} group {g['group']} {g['kind']}: {g['day']} Mriia {m}, expected {e}; "
              f"{len(g['dates'])} dates {', '.join(d[5:] for d in g['dates'])}" + (f" [{'; '.join(extra)}]" if extra else ""))
    for e in report["errors"]:
        print(f"  ERROR {e}")


def exception_words(sem):
    """Action words and file name of the exceptions file of a semester."""
    path = L.EXCEPTIONS / f"{sem}.md"
    fm = L.frontmatter(path.read_text(encoding="utf-8")) if path.exists() else {}
    return fm, path


def analyse(result):
    """Sections of the report from the collect.js result."""
    rows = result["rows"]
    by_class = {}
    for r in rows:
        by_class.setdefault(r[0], []).append(r)
    moves, missing, extra = [], [], []
    for cls, items in by_class.items():
        gone = [r for r in items if r[3] == "missing"]
        new = [r for r in items if r[3] == "extra"]
        for g in gone:
            near = next((n for n in new if abs((L.date(n[1]) - L.date(g[1])).days) <= MOVE_WINDOW_DAYS), None)
            if near:
                new.remove(near)
                moves.append({"class": cls, "date": g[1], "start": g[2], "lesson": g[4], "to_date": near[1], "to_start": near[2]})
            else:
                missing.append({"class": cls, "date": g[1], "start": g[2], "lesson": g[4]})
        extra += [{"class": cls, "date": n[1], "start": n[2], "topic": n[5]} for n in new]
    topics = [{"class": r[0], "date": r[1], "lesson": r[4], "mriia": r[5]} for r in rows if r[3] == "topic"]
    held = [r for r in rows if r[3] in ("ok", "topic", "empty")]
    gaps = [{"class": r[0], "date": r[1], "lesson": r[4], "no_topic": r[3] == "empty", "no_notes": r[6] == 0,
             "no_homework": not r[7]} for r in held if r[3] == "empty" or r[6] == 0 or not r[7]]
    homework = [{"class": r[0], "date": r[1], "lesson": r[4], "deadline": h[0], "received": h[1], "completed": h[2],
                 "total": h[3], "files": h[4]} for r in held for h in (r[7] or [])]
    return {"from": result.get("from"), "to": result.get("to"), "lessons": len(held), "moves": moves, "missing": missing,
            "extra": extra, "topics": topics, "gaps": gaps, "homework": homework, "errors": result.get("errors", [])}


def exception_rows(report):
    """[(file, rows)]: suggested rows for data/exceptions/, by the semester of the lesson's date.

    Moves only; a missing lesson may be a Mriia error."""
    by_sem = {}
    for m in report["moves"]:
        by_sem.setdefault(L.semester_for(L.date(m["date"])), []).append(m)
    out = []
    for sem, moves in sorted(by_sem.items()):
        fm, path = exception_words(sem)
        word = fm.get("action_move", "move")
        times = {t[:5]: n for n, t in L.load_schedule(L.schedule_path(sem))[0]["_times"].items()}
        out.append((path, [f"| {m['date']} | {times.get(m['start'], '')} | {m['class']} | {word} | {m['to_date']} | "
                           f"{times.get(m['to_start'], '') if m['to_start'] != m['start'] else ''} |  |" for m in moves]))
    return out


def labels():
    """xlsx column titles: key -> title from data/config/reports.md."""
    return {r[0]: r[1] for r in L.table_rows(REPORTS.read_text(encoding="utf-8")) if len(r) > 1} if REPORTS.exists() else {}


def write_xlsx(report, out):
    from openpyxl import Workbook
    from openpyxl.styles import Font
    t = labels()
    sheets = [
        ("schedule", ["kind", "class", "date", "start", "lesson", "to_date", "to_start", "topic"],
         [dict(m, kind=t.get("move", "move")) for m in report["moves"]] + [dict(m, kind=t.get("missing", "missing")) for m in report["missing"]]
         + [dict(m, kind=t.get("extra", "extra")) for m in report["extra"]]),
        ("topics", ["class", "date", "lesson", "mriia"], report["topics"]),
        ("gaps", ["class", "date", "lesson", "no_topic", "no_notes", "no_homework"], report["gaps"]),
        ("homework", ["class", "date", "lesson", "deadline", "received", "completed", "total", "files"], report["homework"]),
    ]
    wb = Workbook()
    wb.remove(wb.active)
    for name, keys, rows in sheets:
        ws = wb.create_sheet(t.get(f"sheet_{name}", name)[:31])
        ws.append([t.get(k, k) for k in keys])
        for c in ws[1]:
            c.font = Font(bold=True)
        for r in rows:
            ws.append([("x" if r.get(k) is True else "" if r.get(k) is False else r.get(k, "")) for k in keys])
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = max(10, min(60, max(len(str(c.value or "")) for c in col) + 2))
    wb.save(out)


def show(report):
    print(f"Mriia journals {report['from']}..{report['to']}: {report['lessons']} lessons found as expected")
    for title, items in (("MOVED?", report["moves"]), ("MISSING in Mriia", report["missing"]), ("EXTRA in Mriia", report["extra"]),
                         ("TOPIC differs", report["topics"]), ("GAPS", report["gaps"]), ("ERRORS", report["errors"])):
        if items:
            print(f"\n{title}: {len(items)}")
            for i in items:
                print("  " + (json.dumps(i, ensure_ascii=False) if isinstance(i, dict) else str(i)))
    print(f"\nHomework rows: {len(report['homework'])}")
    for path, lines in exception_rows(report):
        print(f"\nSuggested rows for {(path.relative_to(L.REPO) if path.is_relative_to(L.REPO) else path)} (only after the teacher's yes):")
        for line in lines:
            print("  " + line)


def main():
    argv = sys.argv[1:]
    xlsx, argv = L.take_option(argv, "--xlsx")
    as_json = "--json" in argv
    today, argv = L.take_option(argv, "--today")
    args = [a for a in argv if a != "--json"]
    if len(args) >= 2 and args[:2] == ["timetable", "ids"]:
        print(json.dumps(timetable_ids(args[2:], L.date(today) if today else None), ensure_ascii=False, separators=(",", ":")))
    elif len(args) == 3 and args[:2] == ["timetable", "report"]:
        report = timetable(json.loads(Path(args[2]).read_text(encoding="utf-8")), L.date(today) if today else None)
        print(json.dumps(report, ensure_ascii=False, indent=1)) if as_json else show_timetable(report)
    elif len(args) >= 3 and args[0] == "expect":
        print(json.dumps(expect(args[1], args[2], args[3:]), ensure_ascii=False, separators=(",", ":")))
    elif len(args) == 2 and args[0] == "report":
        report = analyse(json.loads(Path(args[1]).read_text(encoding="utf-8")))
        if xlsx:
            write_xlsx(report, xlsx)
            print(f"Wrote {xlsx}")
        if as_json:
            print(json.dumps(report, ensure_ascii=False, indent=1))
        else:
            show(report)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
