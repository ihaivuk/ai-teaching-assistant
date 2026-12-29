#!/usr/bin/env python3
"""Dated zip copies of the iCloud folders with the teacher's work, outside iCloud.

Usage:
  python3 scripts/backup_lessons.py            # make a copy of every set that changed
  python3 scripts/backup_lessons.py records    # only this set (records or lessons)
  python3 scripts/backup_lessons.py --list     # list copies
  python3 scripts/backup_lessons.py --force    # make a copy even without changes

Two sets, each in archives of its own, so that a change in the small one does not copy the big one:
  records_<stamp>.zip  a few MB: the Mriia action log, individual and family tests, student lists, grades,
                       staff lists, Mriia check documents, copies of the Mriia journals and of the journal table. Holds student names and grades:
                       stays on this Mac, readable by its owner only
  lessons_<stamp>.zip  lesson packs
Not copied: materials/ (big, the teacher has the originals) and files made again by a script (plan imports, reports).
Made automatically by prepare_day.py record and copy (both sets), mriia_backup.py take and journal_backup.py take (records).

iCloud only syncs: a deleted or overwritten file is gone on every device. The copies
go to backup_dir from data/config/storage.md (a path from the home folder, outside
iCloud). The made-up files of examples/ are never copied. Kept for each set: the copies of the last backup_keep_all_days
days, but only the newest one of every backup_keep_minutes minutes (many lessons recorded in a row make a copy each),
then the newest copy of each day up to backup_keep_days days back, and always the newest copy; older ones are deleted.
A copy is skipped when the files (path, size, modification time) are the same as in the
newest copy. A copy is written under a temporary name and renamed when complete, so a broken
run never leaves a half-written copy in the list.
Files that iCloud keeps only in the cloud (".<name>.icloud" placeholders) cannot be
copied: they are counted and reported so that they can be downloaded first.
Restore: unzip the copy and take the files you need; nothing is restored automatically.
"""
import hashlib
import json
import os
import sys
import zipfile
from datetime import datetime
from pathlib import Path

import lessons as L
import profiles as P

STAMP = "%Y-%m-%d_%H%M%S"
PART = ".part"   # a copy being written: .<set>_<stamp>.zip.part
# set -> fields of storage.md with its folders (the top folder of each path); the small set first
SETS = {"records": ("logs_dir", "individual_tests_dir", "family_tests_dir", "students_dir", "grades_dir", "staff_dir",
                    "mriia_check_dir", "mriia_backup_dir", "journal_backup_dir"),
        "lessons": ("base_dir",)}
DATALESS = 0x40000000   # SF_DATALESS (macOS): the file's data is only in iCloud, reading it downloads it


def settings():
    """(root folder, {set: [top folders]}, folder of the copies, what to keep)."""
    fm, _ = P.storage()
    root = P.find_root(fm)
    if root is None:
        sys.exit("Root folder not found: see root_candidates in data/config/storage.md")
    sets = {name: list(dict.fromkeys(fm[key].split("/")[0] for key in keys if fm.get(key))) for name, keys in SETS.items()}
    target = Path.home() / fm.get("backup_dir", "Backups/ai-teaching-assistant")
    keep = {"all_days": int(fm.get("backup_keep_all_days", 7)), "days": int(fm.get("backup_keep_days", 60)),
            "minutes": int(fm.get("backup_keep_minutes", 60))}
    return root, sets, target, keep


def is_placeholder(p):
    """Only in iCloud, not on this Mac: an old-style '.<name>.icloud' stub or a dataless file (macOS 14+)."""
    if p.name.startswith(".") and p.name.endswith(".icloud"):
        return True
    return is_dataless(p)


def is_dataless(p):
    try:
        return bool(getattr(os.stat(p, follow_symlinks=False), "st_flags", 0) & DATALESS)
    except OSError:
        return False


def files(root, folders):
    """(path in the archive, path on disk) of every file to copy (placeholders included)."""
    for name in folders:
        base = root / name
        for p in sorted(base.rglob("*")) if base.is_dir() else []:
            if p.is_file() and p.name != ".DS_Store" and not p.name.startswith("~$"):
                yield str(p.relative_to(root)), p


def fingerprint(items):
    h = hashlib.sha256()
    for arc, p in items:
        st = p.stat()
        h.update(f"{arc}\t{st.st_size}\t{int(st.st_mtime)}\n".encode("utf-8"))
    return h.hexdigest()[:16]


def copies(target, name="lessons"):
    """Copies of a set, oldest first."""
    return sorted(target.glob(f"{name}_*.zip")) if target.is_dir() else []


def copy_time(path):
    """Time of a copy from its name <set>_<stamp>.zip, or None."""
    try:
        return datetime.strptime(path.stem.partition("_")[2], STAMP)
    except ValueError:
        return None


def last_fingerprint(target, name="lessons"):
    """Fingerprint of the newest readable copy of a set; None if there is none (a broken copy is skipped)."""
    for path in reversed(copies(target, name)):
        try:
            with zipfile.ZipFile(path) as z:
                return json.loads(z.read("backup.json")).get("fingerprint")
        except (zipfile.BadZipFile, KeyError, OSError, ValueError):
            print(f"WARNING {path.name} cannot be read: skipped")
    return None


def to_remove(paths, now, keep):
    """Copies to delete: of the last keep['all_days'] days the newest copy of each keep['minutes'] minutes of the clock
    stays, then the newest copy of each day up to keep['days'] days back; the newest copy always stays. Names without
    a time are left alone."""
    dated = sorted((copy_time(p), p) for p in paths if copy_time(p))
    if not dated:
        return []
    newest_of_day, newest_of_span = {}, {}
    span = {p: (t.date(), (t.hour * 60 + t.minute) // keep["minutes"]) for t, p in dated}
    for t, p in dated:
        newest_of_day[t.date()] = newest_of_span[span[p]] = p
    newest = dated[-1][1]
    out = []
    for t, p in dated:
        age = (now.date() - t.date()).days
        if p == newest or (age < keep["all_days"] and newest_of_span[span[p]] == p) \
                or (age < keep["days"] and newest_of_day[t.date()] == p):
            continue
        out.append(p)
    return out


def backup(force=False, now=None, only=None):
    """Paths of the new copies: of the sets that changed (only: names of the sets to look at)."""
    root, sets, target, keep = settings()
    if root.resolve().is_relative_to(L.REPO.resolve()):   # examples/files
        return []
    now = now or datetime.now()
    made = [backup_set(name, root, folders, target, keep, now, force) for name, folders in sets.items() if not only or name in only]
    return [p for p in made if p]


def after_work(only=None):
    """Copies at the end of another script's work: says what was written, a failure never stops that script."""
    try:
        for path in backup(only=only) or []:
            print(f"backup: {path}")
    except (OSError, SystemExit) as e:
        print(f"backup: not made ({e})")


def backup_set(name, root, folders, target, keep, now, force=False):
    """Path of the new copy of a set, or None when nothing changed."""
    all_items = list(files(root, folders))
    items = [(a, p) for a, p in all_items if not is_placeholder(p)]
    missing = len(all_items) - len(items)
    if missing:
        print(f"WARNING {missing} file(s) are only in iCloud, not on this Mac: not copied. "
              f"In Finder: right click {', '.join(folders)} > Download Now, then run again.")
    if not items:   # an empty copy would take the place of the newest good one
        print(f"WARNING {name}: no files in {', '.join(folders)} of {root}: not copied")
        return None
    fp = fingerprint(items)
    if not force and fp == last_fingerprint(target, name):
        return None
    target.mkdir(parents=True, exist_ok=True)
    for stale in target.glob(f".{name}_*{PART}"):   # left by a run that broke off
        stale.unlink()
    out = target / f"{name}_{now.strftime(STAMP)}.zip"
    part = target / f".{out.name}{PART}"
    try:
        part.touch(mode=0o600)   # names and grades: for the owner of this Mac only
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
            for arc, p in items:
                z.write(p, arc)
            z.writestr("backup.json", json.dumps({"fingerprint": fp, "files": len(items), "root": str(root)}, indent=1))
        os.replace(part, out)
    finally:
        if part.exists():
            part.unlink()
    for old in to_remove(copies(target, name), now, keep):
        old.unlink()
    return out


def main():
    only = [a for a in sys.argv[1:] if a not in ("--list", "--force")]
    if [a for a in only if a not in SETS]:
        sys.exit(__doc__)
    if "--list" in sys.argv:
        _, sets, target, _ = settings()
        for name in only or sets:
            for c in copies(target, name):
                print(f"{c.name}  {c.stat().st_size // 1024} KB")
            print(f"{name}: {len(copies(target, name))} copies in {target}")
        return
    made = backup(force="--force" in sys.argv, only=only)
    for out in made:
        with zipfile.ZipFile(out) as z:
            count = len(z.namelist()) - 1
        print(f"Wrote {out} ({count} files, {out.stat().st_size // 1024} KB)")
    if not made:
        print("No changes since the last copy.")


if __name__ == "__main__":
    main()
