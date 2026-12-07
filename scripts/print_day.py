#!/usr/bin/env python3
"""Everything to print for the lessons of a day: one PDF per lesson (day folder), copies included.

Usage:
  python3 scripts/print_day.py 2026-11-20 [--dry-run]

What is printed comes from the column of the artifacts table in data/config/storage.md:
  print_per_computer  one copy per classroom computer (classroom.md computers), only on the
                      first day of the lesson in its parallel: the sheets stay in the classroom;
                      printed again on a later day only if the file differs from every earlier day's
  print_per_student   one copy per student of the classes of the day folder (teacher.yaml students)
The PDF (artifact print_lesson, in the day folder of the lesson) repeats every document as
many times as copies are needed, so it is printed once, one-sided. A lesson with nothing to
print gets no PDF, nor does a parallel whose profile has 'print_lesson: false' (e.g. an individual
lesson at the student's home). Needs LibreOffice and pdfunite (poppler).
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import lessons as L
import prepare_day as PD
import profiles as P
import publish_prep

SOFFICE_MAC = "/Applications/LibreOffice.app/Contents/MacOS/soffice"


def tool(name, mac=None):
    return shutil.which(name) or next((p for p in (mac, f"/opt/homebrew/bin/{name}") if p and Path(p).exists()), None)


def lesson_days(entry, groups):
    """Dates of this plan lesson in its parallel, earliest first."""
    return sorted({d for (d, g, k) in groups if g == str(entry["grade"]) and k == entry["lesson"]})


def day_file(entry, name, day):
    """The artifact file of the same plan lesson in its folder of that day, or None."""
    for e in P.day(day):
        if str(e["grade"]) == str(entry["grade"]) and e["lesson"] == entry["lesson"] and name in e["files"]:
            return Path(e["files"][name])
    return None


def same_file(a, b):
    return a is not None and b is not None and a.exists() and b.exists() and a.read_bytes() == b.read_bytes()


def prints(grade):
    """False when the profile of a parallel turns the print file off (print_lesson: false)."""
    return L.profile_fields(grade).get("print_lesson") != "false"


def plan(date):
    """[(day folder name, artifact, title, path or None, copies, note)] for a date."""
    fm, artifacts = P.storage()
    computers = int(L.frontmatter(L.CLASSROOM.read_text(encoding="utf-8")).get("computers", 0) or 0)
    students = {c: v.get("students") for c, v in publish_prep.teacher_config()[0].items()}
    layout = P.Layout(L.semester_for(L.date(date)))
    out = []
    for entry in P.day(date):
        if not prints(entry["grade"]):
            continue
        folder = Path(entry["dir"]).name
        meta = PD.lesson_meta(entry)
        expected = PD.expected_artifacts(entry, meta) if meta else []
        for name, a in artifacts.items():
            rule = a["print"]
            if not rule or name not in entry["files"] or name not in expected:
                continue
            path = Path(entry["files"][name])
            if rule == fm.get("print_per_computer"):
                # The sheets stay in the classroom: a version is printed on the first day it appears.
                earlier = [d for d in lesson_days(entry, layout.groups) if d < date]
                sheets = [d for d in earlier if (f := day_file(entry, name, d)) is not None and f.exists()]
                printed = next((d for d in sheets if same_file(path, day_file(entry, name, d))), None)
                if not earlier:
                    copies, note = computers, ""
                elif printed:
                    copies, note = 0, f"printed on {printed}"
                else:  # this version of the sheet is new: print it again
                    copies, note = computers, f"changed since {sheets[-1]}" if sheets else ""
            elif rule == fm.get("print_per_student"):
                missing = [c for c in entry["classes"] if not (students.get(c) or "").isdigit()]
                copies = sum(int(students[c]) for c in entry["classes"] if c not in missing)
                note = f"no students count for {', '.join(missing)} in teacher.yaml" if missing else ", ".join(entry["classes"])
            else:
                continue
            if not path.exists():
                out.append((folder, name, a["title"], None, 0, "file not in the day folder"))
            elif copies:
                out.append((folder, name, a["title"], path, copies, note))
            elif note:
                out.append((folder, name, a["title"], path, 0, note))
    return out


def build(date, items):
    """Write one PDF per day folder that has something to print; return their paths."""
    folders = {Path(e["dir"]).name: e for e in P.day(date)}
    written = []
    for folder in dict.fromkeys(i[0] for i in items if i[3] and i[4]):
        out = Path(folders[folder]["files"]["print_lesson"])
        written.append(build_one(out, [i for i in items if i[0] == folder and i[3] and i[4]]))
    return written


def leftover(date, items):
    """Print files of the day's folders that have nothing to print now (left from an earlier run)."""
    busy = {i[0] for i in items if i[3] and i[4]}
    return [Path(e["files"]["print_lesson"]) for e in P.day(date)
            if Path(e["dir"]).name not in busy and "print_lesson" in e["files"] and Path(e["files"]["print_lesson"]).exists()]


def build_one(out, todo):
    """One PDF with every document of todo repeated by its copies."""
    soffice, pdfunite = tool("soffice", SOFFICE_MAC), tool("pdfunite")
    if not soffice or not pdfunite:
        sys.exit("LibreOffice (soffice) and pdfunite (brew install poppler) are needed")
    with tempfile.TemporaryDirectory() as tmp:
        pdfs = []
        for n, (folder, name, title, path, copies, note) in enumerate(todo):
            src = Path(tmp) / f"d{n}{path.suffix}"
            shutil.copy(path, src)
            subprocess.run([soffice, f"-env:UserInstallation=file://{tmp}/lo", "--headless", "--convert-to", "pdf",
                            "--outdir", tmp, str(src)], capture_output=True, timeout=300)
            pdf = Path(tmp) / f"d{n}.pdf"
            if not pdf.exists():
                sys.exit(f"LibreOffice could not convert {path}")
            pdfs += [str(pdf)] * copies
        joined = Path(tmp) / "day.pdf"
        if len(pdfs) == 1:
            shutil.copy(pdfs[0], joined)
        else:
            r = subprocess.run([pdfunite, *pdfs, str(joined)], capture_output=True, text=True)
            if r.returncode != 0:
                sys.exit("pdfunite failed: " + r.stderr.strip())
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(joined, out)
    return out


def main():
    args = [a for a in sys.argv[1:] if a != "--dry-run"]
    if len(args) != 1:
        sys.exit(__doc__)
    date = args[0]
    items = plan(date)
    for out in leftover(date, items):
        print(f"WARNING: {out} is left from an earlier run, nothing to print there now: delete it (not deleted)")
    if not items:
        print("Nothing to print.")
        return
    for folder, name, title, path, copies, note in items:
        print(f"{folder:<20} {name:<14} x{copies:<3} {note}")
    if "--dry-run" in sys.argv:
        return
    written = build(date, items)
    for out in written:
        print(f"Wrote {out}")
    if not written:
        print("Nothing to print.")


if __name__ == "__main__":
    main()
