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

Result rows of collect.js: [class, date, start, kind, plan lesson, Mriia topic, notes, homeworks]
  kind: ok, topic (Mriia topic differs from the plan), empty (no topic in Mriia),
        missing (expected, not in Mriia), extra (in Mriia, not expected)
  homeworks: [[deadline, received, completed, total, files], ...] of this lesson
No language-specific literals: exception words come from data/exceptions/<semester>.md,
xlsx column titles from data/config/reports.md.
"""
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


def exception_words():
    """Action words and file name of the exceptions file of the current semester."""
    sem = L.semester_for()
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
    """Suggested rows for data/exceptions/: moves only; a missing lesson may be a Mriia error."""
    fm, path = exception_words()
    word = fm.get("action_move", "move")
    times = {}
    fm_s, _ = L.load_schedule(L.schedule_path(L.semester_for()))
    for n, t in fm_s["_times"].items():
        times[t[:5]] = n
    lines = [f"| {m['date']} | {times.get(m['start'], '')} | {m['class']} | {word} | {m['to_date']} | "
             f"{times.get(m['to_start'], '') if m['to_start'] != m['start'] else ''} |  |" for m in report["moves"]]
    return lines, path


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
    lines, path = exception_rows(report)
    if lines:
        print(f"\nSuggested rows for {(path.relative_to(L.REPO) if path.is_relative_to(L.REPO) else path)} (only after the teacher's yes):")
        for line in lines:
            print("  " + line)


def main():
    argv = sys.argv[1:]
    xlsx, argv = L.take_option(argv, "--xlsx")
    as_json = "--json" in argv
    args = [a for a in argv if a != "--json"]
    if len(args) >= 3 and args[0] == "expect":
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
