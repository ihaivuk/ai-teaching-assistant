#!/usr/bin/env python3
"""Dated zip copies of the lesson packs, the individual tests and the Mriia action log, outside iCloud.

Usage:
  python3 scripts/backup_lessons.py            # make a copy if something changed
  python3 scripts/backup_lessons.py --list     # list copies
  python3 scripts/backup_lessons.py --force    # make a copy even without changes

iCloud only syncs: a deleted or overwritten file is gone on every device. The copies
go to backup_dir from data/config/storage.md (a path from the home folder, outside
iCloud). Kept: every copy of the last backup_keep_all_days days, then the newest copy of
each day up to backup_keep_days days back, and always the newest copy; older ones are deleted.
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

import profiles as P

STAMP = "%Y-%m-%d_%H%M%S"
PREFIX = "lessons_"
PART = ".part"   # a copy being written: .lessons_<stamp>.zip.part
DATALESS = 0x40000000   # SF_DATALESS (macOS): the file's data is only in iCloud, reading it downloads it


def settings():
    fm, _ = P.storage()
    root = P.find_root(fm)
    if root is None:
        sys.exit("Root folder not found: see root_candidates in data/config/storage.md")
    folders = [fm["base_dir"].split("/")[0], fm.get("logs_dir", "logs")]
    if fm.get("individual_tests_dir"):
        folders.append(fm["individual_tests_dir"].split("/")[0])
    target = Path.home() / fm.get("backup_dir", "Backups/ai-teaching-assistant")
    keep = {"all_days": int(fm.get("backup_keep_all_days", 7)), "days": int(fm.get("backup_keep_days", 60))}
    return root, folders, target, keep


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


def copies(target):
    return sorted(target.glob(PREFIX + "*.zip")) if target.is_dir() else []


def copy_time(path):
    """Time of a copy from its name lessons_<stamp>.zip, or None."""
    try:
        return datetime.strptime(path.stem[len(PREFIX):], STAMP)
    except ValueError:
        return None


def last_fingerprint(target):
    """Fingerprint of the newest readable copy; None if there is none (a broken copy is skipped)."""
    for path in reversed(copies(target)):
        try:
            with zipfile.ZipFile(path) as z:
                return json.loads(z.read("backup.json")).get("fingerprint")
        except (zipfile.BadZipFile, KeyError, OSError, ValueError):
            print(f"WARNING {path.name} cannot be read: skipped")
    return None


def to_remove(paths, now, keep):
    """Copies to delete: every copy of the last keep['all_days'] days stays, then the newest copy of each
    day up to keep['days'] days back; the newest copy always stays. Names without a time are left alone."""
    dated = sorted((copy_time(p), p) for p in paths if copy_time(p))
    if not dated:
        return []
    newest_of_day = {}
    for t, p in dated:
        newest_of_day[t.date()] = p
    newest = dated[-1][1]
    out = []
    for t, p in dated:
        age = (now.date() - t.date()).days
        if p == newest or age < keep["all_days"] or (age < keep["days"] and newest_of_day[t.date()] == p):
            continue
        out.append(p)
    return out


def backup(force=False, now=None):
    """Path of the new copy, or None when nothing changed."""
    root, folders, target, keep = settings()
    all_items = list(files(root, folders))
    items = [(a, p) for a, p in all_items if not is_placeholder(p)]
    missing = len(all_items) - len(items)
    if missing:
        print(f"WARNING {missing} file(s) are only in iCloud, not on this Mac: not copied. "
              "In Finder: right click the lessons folder > Download Now, then run again.")
    fp = fingerprint(items)
    if not force and fp == last_fingerprint(target):
        return None
    now = now or datetime.now()
    target.mkdir(parents=True, exist_ok=True)
    for stale in target.glob("." + PREFIX + "*" + PART):   # left by a run that broke off
        stale.unlink()
    out = target / f"{PREFIX}{now.strftime(STAMP)}.zip"
    part = target / f".{out.name}{PART}"
    try:
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
            for arc, p in items:
                z.write(p, arc)
            z.writestr("backup.json", json.dumps({"fingerprint": fp, "files": len(items), "root": str(root)}, indent=1))
        os.replace(part, out)
    finally:
        if part.exists():
            part.unlink()
    for old in to_remove(copies(target), now, keep):
        old.unlink()
    return out


def main():
    if "--list" in sys.argv:
        _, _, target, _ = settings()
        for c in copies(target):
            print(f"{c.name}  {c.stat().st_size // 1024} KB")
        print(f"{len(copies(target))} copies in {target}")
        return
    out = backup(force="--force" in sys.argv)
    if out is None:
        print("No changes since the last copy.")
    else:
        count = len(zipfile.ZipFile(out).namelist()) - 1
        print(f"Wrote {out} ({count} files, {out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
