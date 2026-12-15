#!/usr/bin/env python3
"""State of the lesson packs of a day; copies of ready packs; the pack.md record.

Usage:
  python3 scripts/prepare_day.py status 2026-11-09 [--json]
  python3 scripts/prepare_day.py copy 2026-11-09            # create the day folders that can be copied
  python3 scripts/prepare_day.py record 5-B 9 2026-11-09 [--not-rendered]
        # rendered: yes only if LibreOffice opens every .docx/.pptx of the day folder;
        # then a dated copy of lessons/ and logs/ (scripts/backup_lessons.py)

Without ATA_TRACK, 'status' ends with a line per track that has lessons on that day
('track <name>: <classes> lesson <N>'): a reminder only, the track is prepared separately
with ATA_TRACK=<name>.

States of a lesson on a day:
  no_material  base lesson.md does not exist yet
  build        material exists, nothing to copy from: artifacts must be built
  copy         the same lesson is ready on an earlier day: can be copied
  incomplete   day folder exists, some artifacts are missing
  stale        day folder was built from another lesson.md or other class settings
               ('stale_because': lesson, settings); accept as is with 'record'
  unrecorded   day folder exists but pack.md has no row for it
  ready        day folder is complete and up to date

pack.md keeps, for every day, hashes of what the folder was built from: lesson.md
(without fields that do not change the content: status, revision, data_commit,
updated) and the class settings (profiles.py output: rules, headers, classroom).
Rows written before the hashes existed are compared by lesson revision only.

Nothing is ever overwritten. The teacher note is not copied: it is specific to a day.
'tests': the Google Forms of the lesson (form.json in test folders of the base folder,
see scripts/gforms.py), with their kind; 'test_links': state of the document with their links in test/ of the
day folder (scripts/test_links.py: none, no_folder, missing, current, outdated); 'test_board': state of the board
file with their short links in class/ (test_links.py: also no_short). The teacher note only says
that the lesson has tests: the links are in that document. 'copy' leaves test/ out and writes it anew; the board
file has no date or class and is copied (then made if missing).
No language-specific literals. See docs/FORMAT.md and skills/lesson-core/SKILL.md.
"""
import datetime as dt
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import backup_lessons
import lessons as L
import pack_check as PC
import profiles as P
import test_links as TL

COLUMNS = ["date", "slots", "classes", "folder", "lesson_revision", "rendered", "lesson_hash", "settings_hash"]
VOLATILE = ("status", "revision", "data_commit", "updated")  # lesson.md fields outside the content


def read_rows(path):
    """Rows of pack.md as dictionaries."""
    if not Path(path).exists():
        return []
    return [dict(zip(COLUMNS, r)) for r in L.table_rows(Path(path).read_text(encoding="utf-8"))]


def head_commit():
    root = L.DATA  # data version: HEAD of the data repository
    return subprocess.run(["git", "-C", str(root), "log", "-1", "--format=%h"], capture_output=True, text=True).stdout.strip()


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def lesson_hash(path):
    """Hash of lesson.md content: volatile front matter fields and trailing spaces ignored."""
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    end = lines.index("---", 1) if lines[:1] == ["---"] and "---" in lines[1:] else 0
    head = [ln for ln in lines[1:end] if ln.split(":", 1)[0].strip() not in VOLATILE]
    body = [ln.rstrip() for ln in head + lines[end + 1 if end else 0:]]
    return digest("\n".join(body).strip())


def settings_hash(cls):
    """Hash of the effective preparation settings of a class."""
    return digest(json.dumps(P.resolve(cls), ensure_ascii=False, sort_keys=True))


def lesson_meta(entry):
    path = Path(entry["base_files"]["lesson"])
    return L.frontmatter(path.read_text(encoding="utf-8")) if path.exists() else {}


def expected_artifacts(entry, meta):
    """Artifact names this lesson should have in its day folder."""
    settings = P.resolve(entry["classes"][0])
    skip, extra = meta.get("skip_artifacts", []), meta.get("extra_artifacts", [])
    return [a for a in settings["artifacts"] if a not in skip] + extra


def stale_because(entry, meta, row):
    """What changed since the day folder was recorded: [] if nothing."""
    why = []
    if row.get("lesson_hash"):
        if row["lesson_hash"] != lesson_hash(entry["base_files"]["lesson"]):
            why.append("lesson")
    elif row.get("lesson_revision") != meta.get("revision"):
        why.append("lesson")
    if row.get("settings_hash") and row["settings_hash"] != settings_hash(entry["classes"][0]):
        why.append("settings")
    return why


def state_of(entry):
    """(state, lesson.md front matter, missing artifacts, stale reasons)."""
    meta = lesson_meta(entry)
    if not meta:
        return "no_material", meta, [], []
    missing = [a for a in expected_artifacts(entry, meta) if not Path(entry["files"][a]).exists()]
    if not entry["exists"]:
        return ("copy" if entry["copy_from"] else "build"), meta, missing, []
    row = next((r for r in read_rows(entry["base_files"]["pack"]) if r["date"] == entry["date"]), None)
    if missing:
        return "incomplete", meta, missing, []
    if row is None:
        return "unrecorded", meta, missing, []
    why = stale_because(entry, meta, row)
    return ("stale" if why else "ready"), meta, missing, why


def tests_of(base_dir):
    """Forms of the tests kept in the base folder of a lesson (test/, test-unit-N/, test-individual-<date>/, ...)."""
    out = []
    for form in sorted(Path(base_dir).glob("*/form.json")):
        try:
            info = json.loads(form.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        try:
            kind = json.loads((form.parent / "test.json").read_text(encoding="utf-8")).get("kind", "")
        except (OSError, ValueError):
            kind = ""
        out.append({"folder": form.parent.name, "kind": kind, "title": info.get("title", ""),
                    "responderUri": info.get("responderUri", ""), "editUri": info.get("editUri", "")})
    return out


def status(date):
    out = []
    for entry in P.day(date):
        state, meta, missing, why = state_of(entry)
        out.append({"state": state, "stale_because": why, "reviewed": meta.get("status"), "revision": meta.get("revision"), "missing": missing,
                    "day_note": Path(entry["day_files"]["day_note"]).exists(),
                    "day_note_wanted": L.day_note_wanted(entry["grade"]), "tests": tests_of(entry["base_dir"]),
                    "test_links": TL.state(entry) if TL.ARTIFACT in entry["files"] and not L.TRACK else "none",
                    "test_board": TL.board_state(entry), **entry})
    return out


def write_pack(entry, meta, rows):
    pack = Path(entry["base_files"]["pack"])
    old = L.frontmatter(pack.read_text(encoding="utf-8")) if pack.exists() else {}
    created = old.get("created", dt.date.today().isoformat())
    classes = meta.get("classes", [])
    lines = ["---", f"grade: {meta.get('grade')}", f"lesson: {meta.get('lesson')}", f'topic: "{meta.get("topic", "")}"',
             f"classes: [{', '.join(classes)}]", f"data_commit: {head_commit()}", f"lesson_revision: {meta.get('revision')}",
             f"created: {created}", "---", "", f"# Pack: grade {meta.get('grade')}, lesson {meta.get('lesson')}", "",
             "| " + " | ".join(COLUMNS) + " |", "| " + " | ".join("---" for _ in COLUMNS) + " |"]
    for row in sorted(rows, key=lambda r: r["date"]):
        lines.append("| " + " | ".join(row.get(c, "") for c in COLUMNS) + " |")
    pack.parent.mkdir(parents=True, exist_ok=True)
    pack.write_text("\n".join(lines) + "\n", encoding="utf-8")


def render_state(folder):
    """'yes' if LibreOffice turns every document of a day folder into a PDF, else 'no' (reason printed)."""
    docs = sorted(p for p in Path(folder).rglob("*") if p.suffix in (".docx", ".pptx") and not p.name.startswith("~"))
    problems = PC.render_problems(docs)
    if problems is None:
        print("rendered: no (LibreOffice not found)")
        return "no"
    if problems:
        print("rendered: no, cannot open: " + ", ".join(problems))
        return "no"
    return "yes"


def record(entry, rendered=None, origin=None, backup=True):
    """Write the pack.md row of a day; a copy takes the revision and hashes of its origin row.

    rendered None: check now that LibreOffice opens every document of the day folder.
    backup False: no backup copy now (a command that records several lessons makes one at the end).
    """
    meta = lesson_meta(entry)
    if not meta:
        sys.exit("No lesson.md for " + entry["base_dir"])
    if rendered is None:
        rendered = render_state(entry["dir"])
    rows = [r for r in read_rows(entry["base_files"]["pack"]) if r["date"] != entry["date"]]
    built = origin or {"lesson_revision": meta.get("revision", ""), "lesson_hash": lesson_hash(entry["base_files"]["lesson"]),
                       "settings_hash": settings_hash(entry["classes"][0])}
    rows.append({"date": entry["date"], "slots": P.storage()[0].get("slot_separator", "+").join(map(str, entry["slots"])), "classes": ", ".join(entry["classes"]),
                 "folder": Path(entry["dir"]).name, "rendered": rendered,
                 **{k: built.get(k, "") for k in ("lesson_revision", "lesson_hash", "settings_hash")}})
    write_pack(entry, meta, rows)
    if backup:
        backup_after_record()


def backup_after_record():
    """A dated copy of lessons/ and logs/ after a record (once per command); a failure never stops the record."""
    try:
        out = backup_lessons.backup()
        if out:
            print(f"backup: {out}")
    except (OSError, SystemExit) as e:
        print(f"backup: not made ({e})")


def track_lessons(date):
    """{track: [(classes, lesson)]} of the tracks with lessons on a date; {} when working on a track."""
    if L.TRACK:
        return {}
    out = {}
    try:
        for name in L.tracks():
            L.use_track(name)
            try:
                found = [(e["classes"], e["lesson"]) for e in P.day(date)]
            except (SystemExit, KeyError, ValueError):  # no schedule of that semester in the track, etc.
                found = []
            if found:
                out[name] = found
    finally:
        L.use_track(None)
    return out


def copy(date):
    done = []
    for item in status(date):
        if item["state"] != "copy":
            continue
        source, target = Path(item["copy_from"]), Path(item["dir"])
        # The teacher note is tied to its day and classes; the print file is made per day by print_day.py
        # (a copied one would print sheets that are already in the classroom).
        # The tests document names the classes and the date of its day: written anew below.
        skip = [Path(item["files"][a]).name for a in ("teacher_note", "print_lesson") if a in item["files"]]
        if TL.ARTIFACT in item["files"]:
            skip.append(Path(item["files"][TL.ARTIFACT]).parent.name)
        shutil.copytree(source, target, ignore=shutil.ignore_patterns(*skip, ".DS_Store"))
        if TL.ARTIFACT in item["files"] and not L.TRACK:
            TL.run([dict(item, exists=True)])   # the tests document and, if missing, the board file
        origin = next((r for r in read_rows(item["base_files"]["pack"]) if r["folder"] == source.name and r["date"] == source.parent.name), None)
        record(item, rendered=origin["rendered"] if origin else "no", origin=origin, backup=False)
        done.append(target.name)
    if done:
        backup_after_record()
    return done


def main():
    as_json = "--json" in sys.argv
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) == 2 and args[0] == "status":
        items = status(args[1])
        if as_json:
            print(json.dumps(items, ensure_ascii=False, indent=1))
            return
        for i in items:
            extra = f"  missing: {', '.join(i['missing'])}" if i["missing"] and i["state"] != "build" else ""
            if i["stale_because"]:
                extra += f"  changed: {', '.join(i['stale_because'])}"
            if i["reviewed"]:
                extra += f"  [{i['reviewed']}]"
            print(f"{Path(i['dir']).name:<20} {i['state']:<12} {', '.join(i['classes']):<14} lesson {i['lesson']}{extra}")
            for t in i["tests"]:
                print(f"  test {t['folder']}: students {t['responderUri']}  edit {t['editUri']}")
            if i["test_links"] != "none":
                print(f"  test links document: {i['test_links']}" + ("  (python3 scripts/test_links.py day " + args[1] + ")"
                                                                     if i["test_links"] in ("missing", "outdated") else ""))
            if i["test_board"] != "none":
                print(f"  board file with short links: {i['test_board']}" + ("  (python3 scripts/test_links.py day " + args[1] + ")"
                                                                           if i["test_board"] in ("missing", "outdated", "no_short") else ""))
        if items:
            if not any(i["day_note_wanted"] for i in items):
                print("day_note: not needed (profile day_note: false)")
            else:
                print("day_note:", "exists" if items[0]["day_note"] else "missing")
        else:
            print("No lessons.")
        for name, found in track_lessons(args[1]).items():
            lessons = "; ".join(f"{', '.join(c)} lesson {k}" for c, k in found)
            print(f"track {name}: {lessons}  (prepared separately: ATA_TRACK={name})")
    elif len(args) == 2 and args[0] == "copy":
        done = copy(args[1])
        print("Copied:", ", ".join(done) if done else "nothing")
    elif len(args) == 4 and args[0] == "record" and args[2].isdigit():
        info = P.paths(args[1], int(args[2]), L.semester_for(L.date(args[3])))
        entry = next((e for e in info["days"] if e["date"] == args[3]), None)
        if entry is None:
            sys.exit(f"No lesson {args[2]} of {args[1]} on {args[3]}")
        record(entry, rendered="no" if "--not-rendered" in sys.argv else None)
        print("Recorded", Path(entry["dir"]).name)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
