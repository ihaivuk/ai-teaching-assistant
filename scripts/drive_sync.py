#!/usr/bin/env python3
"""Copies of ready lesson packs on Google Drive, for sharing and for the classroom computer.

Usage:
  python3 scripts/drive_sync.py <date> [<last date>] [--dry-run] [--any-state]

The packs stay in iCloud; this only makes copies, one way: iCloud -> Google Drive.
The copies go to the Google Drive for Desktop folder (data/config/drive-copy.md), the
app uploads them. Layout under the copies folder is the same as in iCloud:
lessons/<semester>/days/<date>/...
What is copied: the day note and the day folder of every lesson in state 'ready'
(scripts/prepare_day.py status); --any-state copies existing folders in other states too.
Of a folder in another state only the tests document and the board file (short link) are copied.
Base folders (lesson.md, tests, results with students' names) are never copied.
The evacuation lists of the semesters of the dates (storage.md evacuation_dir: PDFs for print, made by
scripts/evacuation_lists.py, which copies them itself right after writing) are copied too, to the same path:
they hold students' names, like the grade book table that lives on Drive.
The notes and board files (short link for the screen) of the family and individual tests of those semesters
(storage.md family_tests_dir, individual_tests_dir) are copied too, to the same path: only these files, never
test.json, the answer file, responses or results. scripts/test_links.py test and gforms.py create copy them at once.
A track (ATA_TRACK=<track>, lessons kept apart from the main ones) has one folder per lesson
with the day note inside: it is copied the same way, to the same path on Drive, without the
base material files and the test folders.

Every file gets a state:
  new        not on Drive yet: copied
  updated    newer in iCloud: copied over the Drive copy
  same       same size and modification time: skipped
  conflict   the Drive copy is newer or differs at the same time (changed on Drive):
             not overwritten, reported
  extra      on Drive, not in iCloud (renamed or deleted in iCloud): reported, kept
  cloud      iCloud keeps the file only in the cloud (a dataless file, or an old-style
             .<name>.icloud stub): reported, not read (reading would start a download that
             may hang offline); open the folder in Finder, Download Now, then run again
Nothing is ever deleted on Drive; sharing settings are not touched.
The copies folder gets a read-me file (name and text in data/config/drive-copy.md); a .docx
name makes a Word file from the text: '# ' title, '## ' heading, '- ' list item, blank line
between paragraphs.
No Google Drive folder (another Mac, Cowork): nothing is done, exit code 0.
--dry-run: states only, nothing is written.
No language-specific literals.
"""
import datetime as dt
import sys
from pathlib import Path

import lessons as L
import prepare_day as PD
from lib import drive as DR
from lib import storage as ST

TEST_DIRS = ("test", "test-unit-*", "test-individual-*")   # test folders next to the lesson material (scripts/quiz.py)


TEST_DOCS = ("test_links", "test_board")   # artifacts of a day folder: the tests document, the short link for the screen


def base_patterns():
    """Names left out of a track lesson folder: the base material files and the test folders."""
    _, artifacts = ST.storage()
    return [a["file"] for a in artifacts.values() if a["place"] == "base" and a["file"]] + list(TEST_DIRS)


def days(first, last):
    d, end = L.date(first), L.date(last)
    while d <= end:
        yield d.isoformat()
        d += dt.timedelta(days=1)


def plan_day(date, root, drive, patterns, any_state=False):
    """[(label, items or None, reason)] for a date: the day note and each lesson folder."""
    out = []
    try:
        entries = PD.status(date)
    except (SystemExit, KeyError, ValueError) as e:
        return [(date, None, f"skipped: {e}")]
    if not entries:
        return out
    note = Path(entries[0]["day_files"]["day_note"])
    if note.exists() and not any(note.parent == Path(e["dir"]) for e in entries):  # a track: the note is in the lesson folder
        out.append((f"{date}/{note.name}", DR.plan_file(note, drive / note.relative_to(root)), ""))
    for e in entries:
        folder = Path(e["dir"])
        label = f"{date}/{folder.name}"
        exclude = base_patterns() if e["dir"] == e.get("base_dir") else ()  # a track: base material in the folder
        if not e["exists"]:
            out.append((label, None, f"skipped: no folder ({e['state']})"))
        elif e["state"] != "ready" and not any_state:
            out.append((label, None, f"skipped: state {e['state']}"))
            docs = [Path(e["files"][a]) for a in TEST_DOCS if a in e.get("files", {})]   # needed whatever the state of the pack
            items = [i for d in docs if d.exists() and not exclude
                     for i in ([{"state": "cloud", "src": d, "dst": drive / d.relative_to(root)}] if ST.is_dataless(d)
                               else DR.plan_file(d, drive / d.relative_to(root)))]
            if items:
                out.append((f"{label} (test documents)", items, ""))
        else:
            out.append((label, DR.plan_folder(folder, drive / folder.relative_to(root), patterns, exclude), ""))
    return out


def report(label, items, drive, totals, dry_run):
    """Copy (unless a dry run) and print one group of files; add their states to totals."""
    if not dry_run:
        DR.apply(items)
    print(f"{label}: {DR.summary(items) or 'empty'}")
    for i in items:
        totals[i["state"]] = totals.get(i["state"], 0) + 1
        if i["state"] in DR.REPORT:
            print(f"  {i['state']}: {i['dst'].relative_to(drive)}")


def semesters_of(first, last):
    """Semesters of a period; dates of a term without a schedule file are left out (plan_day reports them)."""
    found = set()
    for d in days(first, last):
        try:
            found.add(L.semester_for(L.date(d)))
        except SystemExit:
            continue
    return sorted(found)


def run(first, last, dry_run=False, any_state=False, drive=None, root=None):
    fm, readme = DR.settings()
    drive = drive or DR.find_drive(fm)
    if drive is None:
        print("Google Drive folder not found (see parent_candidates in data/config/drive-copy.md): nothing copied")
        return {}
    root = root or ST.root_or_exit()
    patterns = fm.get("skip", [])
    totals = {}
    for date in days(first, last):
        for label, items, reason in plan_day(date, root, drive, patterns, any_state):
            if items is None:
                print(f"{label}: {reason}")
                continue
            report(label, items, drive, totals, dry_run)
    for sem in semesters_of(first, last):
        items = DR.plan_evacuation(sem, root, drive, patterns)
        if items is not None:
            report(f"evacuation lists {sem}", items, drive, totals, dry_run)
        items = None if L.TRACK else DR.plan_test_docs(sem, root, drive)
        if items:
            report(f"test notes and board files {sem}", items, drive, totals, dry_run)
    if not dry_run and DR.write_readme(drive, fm, readme):
        print(f"read-me: {fm['readme']}")
    print(("Dry run, nothing written. " if dry_run else "") + f"Drive: {drive}")
    print("Total: " + (", ".join(f"{k} {v}" for k, v in sorted(totals.items())) or "nothing"))
    return totals


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) not in (1, 2):
        sys.exit(__doc__)
    try:
        for a in args:
            L.date(a)
    except ValueError:
        sys.exit(__doc__)
    run(args[0], args[-1], dry_run="--dry-run" in sys.argv, any_state="--any-state" in sys.argv)


if __name__ == "__main__":
    main()
