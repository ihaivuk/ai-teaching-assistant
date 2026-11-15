#!/usr/bin/env python3
"""Dated zip copies of the lesson packs and the Mriia action log, outside iCloud.

Usage:
  python3 scripts/backup_lessons.py            # make a copy if something changed
  python3 scripts/backup_lessons.py --list     # list copies
  python3 scripts/backup_lessons.py --force    # make a copy even without changes

iCloud only syncs: a deleted or overwritten file is gone on every device. The copies
go to backup_dir from data/config/storage.md (a path from the home folder, outside
iCloud); backup_keep newest copies are kept. A copy is skipped when the files
(path, size, modification time) are the same as in the newest copy.
Files that iCloud keeps only in the cloud (".<name>.icloud" placeholders) cannot be
copied: they are counted and reported so that they can be downloaded first.
Restore: unzip the copy and take the files you need; nothing is restored automatically.
"""
import hashlib
import json
import sys
import zipfile
from datetime import datetime
from pathlib import Path

import profiles as P

STAMP = "%Y-%m-%d_%H%M%S"


def settings():
    fm, _ = P.storage()
    root = P.find_root(fm)
    if root is None:
        sys.exit("Root folder not found: see root_candidates in data/config/storage.md")
    folders = [fm["base_dir"].split("/")[0], fm.get("logs_dir", "logs")]
    target = Path.home() / fm.get("backup_dir", "Backups/ai-teaching-assistant")
    return root, folders, target, int(fm.get("backup_keep", 30))


def is_placeholder(p):
    return p.name.startswith(".") and p.name.endswith(".icloud")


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
    return sorted(target.glob("lessons_*.zip")) if target.is_dir() else []


def last_fingerprint(target):
    newest = copies(target)
    if not newest:
        return None
    with zipfile.ZipFile(newest[-1]) as z:
        try:
            return json.loads(z.read("backup.json")).get("fingerprint")
        except KeyError:
            return None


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
    target.mkdir(parents=True, exist_ok=True)
    out = target / f"lessons_{(now or datetime.now()).strftime(STAMP)}.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for arc, p in items:
            z.write(p, arc)
        z.writestr("backup.json", json.dumps({"fingerprint": fp, "files": len(items), "root": str(root)}, indent=1))
    for old in copies(target)[:-keep]:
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
