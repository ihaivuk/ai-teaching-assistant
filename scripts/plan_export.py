#!/usr/bin/env python3
"""Thematic plan for Mriia: the parallel's plan written into Mriia's Excel template for import.

Usage:
  python3 scripts/plan_export.py <class|grade> [--semester 2026-27-s2] [--json]
      fill a copy of the Mriia template (storage.md plan_template) with the plan topics in lesson order
      -> <root>/<plan_dir>/<plan_file> (a track, ATA_TRACK: <track_plan_dir>); print rows and, for every class of the parallel, what Mriia
      will not know (lessons in the term vs plan rows, merged and cancelled lessons)
  python3 scripts/plan_export.py <class|grade> --dry-run [--json]   # the same without writing the file

Mriia puts the rows into the unfilled lessons of the timetable one by one, in order, then shows the
autoplanning mode; nothing is visible to students until the teacher presses "publish". The import itself
is done by the teacher in the Mriia interface (plan constructor -> Import -> template), never by a script.
Topic: the plan topic (as compared with Mriia elsewhere) plus the safety suffix when the plan has
safety_briefing: every_lesson (data/config/mriia.md). Homework column stays empty.
The template is filled by editing its sheet XML, so its picture and styles stay as Mriia made them.
No language-specific literals: header, suffix and limits come from data/config/mriia.md.
"""
import json
import re
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

import lessons as L
import profiles as P
from lib import storage as ST

MRIIA = L.DATA / "config/mriia.md"
SHEET = "xl/worksheets/sheet1.xml"


def settings():
    fm = L.frontmatter(MRIIA.read_text(encoding="utf-8"))
    return {"header": fm.get("plan_header") or [], "rows": int(fm.get("plan_rows", 400)), "topic_max": int(fm.get("plan_topic_max", 600)),
            "homework_max": int(fm.get("plan_homework_max", 3000)), "suffix": fm.get("topic_safety_suffix", ""),
            "skip": fm.get("topic_safety_skip") or []}


def mriia_topic(topic, pfm, cfg):
    text = " ".join(str(topic).split())
    if pfm.get("safety_briefing") == "every_lesson" and cfg["suffix"] and not any(m in text for m in cfg["skip"] + [cfg["suffix"]]):
        text = f"{text} {cfg['suffix']}"
    return text


def plan_rows(who, sem):
    pfm, topics = P.locate(who, sem)
    cfg = settings()
    rows = []
    for k in sorted(topics):
        _, topic, _, _ = topics[k]
        if topic:
            rows.append({"n": k, "topic": mriia_topic(topic, pfm, cfg), "homework": ""})
    return pfm, rows


def class_notes(pfm, sem, planned):
    """Per class: what the timetable and the exceptions do with the plan rows."""
    fm, slots, off, plans = L.load_semester(sem)
    out = []
    for cls in pfm.get("classes", []):
        held, merged, cancelled, last = 0, [], [], 0
        for k, day, s in L.class_lessons(cls, fm, slots, off, L.first_lesson(cls, sem, plans)):
            if k is None:
                cancelled.append(day.isoformat())
                continue
            held += 1
            last = k + s.get("covers", 1) - 1
            if s.get("covers", 1) > 1:
                merged.append({"date": day.isoformat(), "lessons": list(range(k, k + s["covers"]))})
        uncovered = [r for r in planned if r > last]
        out.append({"class": cls, "lessons_in_term": held, "plan_rows": len(planned), "merged": merged, "cancelled": cancelled,
                    "first": L.first_lesson(cls, sem, plans), "uncovered": uncovered})
    return out


def check_template(path, cfg):
    """Problems of the template file: header of the first sheet, row count, empty topic cells."""
    from openpyxl import load_workbook
    wb = load_workbook(path, read_only=True)
    try:
        ws = wb.worksheets[0]
        header = [ws.cell(1, i + 1).value for i in range(len(cfg["header"]))]
    finally:
        wb.close()
    problems = []
    if header != cfg["header"]:
        problems.append(f"template header {header} is not {cfg['header']} (data/config/mriia.md): Mriia changed the template?")
    return problems


def cell_xml(ref, style, text):
    s = f' s="{style}"' if style else ""
    return f'<c r="{ref}"{s} t="inlineStr"><is><t xml:space="preserve">{escape(text)}</t></is></c>'


def fill(template, out, rows, cfg):
    with zipfile.ZipFile(template) as z:
        xml = z.read(SHEET).decode("utf-8")
        names = z.namelist()
        data = {n: z.read(n) for n in names}
    for i, r in enumerate(rows, start=2):
        for col, text in (("B", r["topic"]), ("C", r["homework"])):
            if not text:
                continue
            m = re.search(rf'<c r="{col}{i}"([^>]*?)/>', xml)   # an empty cell, any attribute order
            if not m:
                sys.exit(f"Template cell {col}{i} is not an empty cell: Mriia changed the template?")
            style = re.search(r'\bs="(\d+)"', m.group(1))
            xml = xml[:m.start()] + cell_xml(f"{col}{i}", style.group(1) if style else None, text) + xml[m.end():]
    data[SHEET] = xml.encode("utf-8")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(delete=False, suffix=".xlsx", dir=out.parent) as tmp:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            for n in names:
                z.writestr(n, data[n])
    shutil.move(tmp.name, out)


def export(who, sem=None, write=True):
    sem = L.pick_semester(sem)
    cfg = settings()
    pfm, rows = plan_rows(who, sem)
    problems = []
    for r in rows:
        if len(r["topic"]) > cfg["topic_max"]:
            problems.append(f"lesson {r['n']}: topic longer than {cfg['topic_max']} characters")
    if len(rows) > cfg["rows"]:
        problems.append(f"{len(rows)} rows, the template has {cfg['rows']}")
    fm, _ = ST.storage()
    root = ST.find_root(fm)
    notes = []   # what a dry run could not check; a real run stops on it
    folder = fm["track_plan_dir"].format(semester=sem, track=L.TRACK) if L.TRACK else fm["plan_dir"].format(semester=sem)
    name = fm["plan_file"].format(grade=f"{int(pfm['grade']):02d}", semester=sem)
    if root is None:
        if write:
            sys.exit("Materials folder not found (storage.md root_candidates)")
        notes.append("materials folder not found (storage.md root_candidates): the template is not checked")
        out = Path(folder) / name
    else:
        template = root / fm["plan_template"]
        out = root / folder / name
        if not template.exists():
            message = f"No Mriia template at {template}: download it in Mriia (data/config/mriia.md)"
            if write:
                sys.exit(message)
            notes.append(message + "; the template is not checked")
        else:
            problems += check_template(template, cfg)
    result = {"semester": sem, "grade": pfm["grade"], "rows": rows, "classes": class_notes(pfm, sem, [r["n"] for r in rows]),
              "problems": problems, "notes": notes, "file": str(out), "written": False}
    if write and not problems:
        fill(template, out, rows, cfg)
        result["written"] = True
    return result


def show(r):
    print(f"Grade {r['grade']}, {r['semester']}: {len(r['rows'])} rows")
    for row in r["rows"]:
        print(f"  {row['n']:>3}  {row['topic'][:100]}")
    for c in r["classes"]:
        extra = []
        if c["first"] != 1:
            extra.append(f"plan starts at lesson {c['first']}")
        if c["merged"]:
            extra.append("merged: " + ", ".join(f"{m['date']} {'+'.join(map(str, m['lessons']))}" for m in c["merged"]))
        if c["cancelled"]:
            extra.append("cancelled: " + ", ".join(c["cancelled"]))
        if c["uncovered"]:
            extra.append("not in the term: lessons " + ", ".join(map(str, c["uncovered"])))
        print(f"  {c['class']}: {c['lessons_in_term']} lessons in the term" + ("; " + "; ".join(extra) if extra else ""))
    for p in r["problems"]:
        print("ERROR", p)
    for n in r["notes"]:
        print("NOTE", n)
    print(("-> " if r["written"] else "not written: ") + r["file"])


def main():
    sem, argv = L.take_option(sys.argv[1:], "--semester")
    args = [a for a in argv if not a.startswith("--")]
    if len(args) != 1:
        sys.exit(__doc__)
    r = export(args[0], sem, write="--dry-run" not in argv)
    if "--json" in argv:
        print(json.dumps(r, ensure_ascii=False, indent=1))
    else:
        show(r)
    if r["problems"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
