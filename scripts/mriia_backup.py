#!/usr/bin/env python3
"""Copies of the Mriia subject journals (grades, attendance, planning) in iCloud.

Mriia exports a subject journal through its own interface (the export button on the
journal grades page): one .xlsx per journal named "<class>, <subject>, <group>.xlsx", one sheet per journal
tab, for the current school period; Chrome saves it to the Downloads folder. This script lists the journal
pages to export and moves every downloaded export into the backup folder.

Usage:
  python3 scripts/mriia_backup.py plan [class ...] [--date YYYY-MM-DD]
  python3 scripts/mriia_backup.py take <class> --since <unix time> [--date YYYY-MM-DD]
  python3 scripts/mriia_backup.py status [--date YYYY-MM-DD]
  python3 scripts/mriia_backup.py list
  python3 scripts/mriia_backup.py prune [--yes]

plan    JSON: backup folder, Downloads folder, start time (for take --since) and, for
        every class with Mriia IDs in teacher.yaml, the journal page and the target file.
take    the one .xlsx that appeared in Downloads since --since: checked (the file name
        is the export name of this class journal, all export sheets are there and have
        rows) and moved to the backup folder; one JSON line.
        Exit code 2: nothing new yet (or a download still in progress) - wait and repeat.
status  which classes have a copy for the date and the latest copy of each class.
list    backup dates of the semester with the number of files.
prune   semesters of finished school years only: keep the newest copy of each class
        in the semester, move the older copies (and date folders left without copies)
        to the macOS Trash. Without --yes only shows what would be moved. The current
        school year is never touched.

Settings: mriia_backup_dir, mriia_backup_file, downloads_candidates in
data/config/storage.md; export_file, export_sheets in data/config/mriia.md (the file
holds no class name inside: the class is known by the file name only). The exports hold student names, grades and attendance: they stay
in the iCloud root folder only and the output of this script never shows cell values.
backup.json in each date folder records what was taken (class, file, sheets, size).
After take a dated copy of the records outside iCloud is made (scripts/backup_lessons.py).
"""
import contextlib
import datetime as dt
import glob
import json
import re
import shutil
import sys
import time
import warnings
from pathlib import Path

import backup_lessons
import lessons as L
import profiles as P
import publish_prep

BASE_URL = "https://school.mriia.gov.ua"
INDEX = "backup.json"
MRIIA = L.DATA / "config/mriia.md"
TEACHER = L.MAIN_TEACHER
CLOCK_SLACK = 2          # seconds: file times are rounded
TRASH = Path.home() / ".Trash"


def export_settings():
    """(export file name pattern, expected sheet titles, subject) from the data files."""
    fm = L.frontmatter(MRIIA.read_text(encoding="utf-8"))
    return fm["export_file"], list(fm["export_sheets"]), L.read_teacher(TEACHER)["fields"].get("subject", "")


def export_name(pattern, subject, cls, ids):
    return pattern.format(**{"class": cls, "subject": subject, "group": ids.get("group") or ""})


def settings():
    """(root, storage front matter, downloads folder or None)."""
    fm, _ = P.storage()
    root = P.find_root(fm)
    if root is None:
        sys.exit("Root folder not found: see root_candidates in data/config/storage.md")
    downloads = None
    for pattern in fm.get("downloads_candidates", ["Downloads"]):
        hits = [Path(h) for h in sorted(glob.glob(str(Path.home() / pattern))) if Path(h).is_dir()]
        if hits:
            downloads = hits[0]
            break
    return root, fm, downloads


def folder(root, fm, sem, day):
    return root / fm["mriia_backup_dir"].format(semester=sem, date=day)


def file_name(fm, cls):
    return fm["mriia_backup_file"].format(**{"class": cls})


def classes(only=()):
    """[(class, ids)] with Mriia IDs, in teacher.yaml order; [classes without IDs]."""
    known, _ = publish_prep.teacher_config()
    unknown = [c for c in only if c not in known]
    if unknown:
        sys.exit(f"Unknown class: {', '.join(unknown)} (see data/config/teacher.yaml)")
    picked = [(c, ids) for c, ids in known.items() if not only or c in only]
    ready = [(c, ids) for c, ids in picked if ids.get("mriia_epy_id") and ids.get("mriia_class_id")]
    return ready, [c for c, ids in picked if (c, ids) not in ready]


def journal_url(ids):
    return f"{BASE_URL}/Diary?educationalPlanYearID={ids['mriia_epy_id']}&classId={ids['mriia_class_id']}"


def plan(only=(), day=None, now=None):
    root, fm, downloads = settings()
    day = day or dt.date.today().isoformat()
    sem = L.semester_for(L.date(day))
    target = folder(root, fm, sem, day)
    ready, skipped = classes(only)
    pattern, _, subject = export_settings()
    return {
        "date": day, "semester": sem, "folder": str(target),
        "downloads": str(downloads) if downloads else None,
        "since": int(now if now is not None else time.time()),
        "classes": [{"class": c, "group": ids.get("group"), "url": journal_url(ids),
                     "export": export_name(pattern, subject, c, ids),
                     "file": file_name(fm, c), "exists": (target / file_name(fm, c)).exists()}
                    for c, ids in ready],
        "skipped": skipped,
    }


def inspect(path):
    """[[sheet title, rows with data]] of a workbook; cell values are not returned."""
    from openpyxl import load_workbook
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # Mriia files have no default style
        wb = load_workbook(path, read_only=True, data_only=True)
    sheets = []
    try:
        for ws in wb.worksheets:
            rows = 0
            for i, row in enumerate(ws.iter_rows(values_only=True)):
                if any(v not in (None, "") for v in row):
                    rows = i + 1
            sheets.append([ws.title, rows])
    finally:
        wb.close()
    return sheets


def new_downloads(downloads, since):
    """(finished exports, downloads in progress) newer than since."""
    done, partial = [], []
    for p in sorted(downloads.iterdir()):
        if p.name.startswith(".") or not p.is_file() or p.stat().st_mtime < since - CLOCK_SLACK:
            continue
        suffix = p.suffix.lower()
        if suffix in (".xlsx", ".zip"):
            done.append(p)
        elif suffix in (".crdownload", ".download", ".part"):
            partial.append(p)
    return done, partial


def read_index(target):
    try:
        return json.loads((target / INDEX).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


class Wait(Exception):
    """Nothing to take yet."""


def take(cls, since, day=None, now=None):
    """Move the new export of a class from Downloads to the backup folder; the record."""
    root, fm, downloads = settings()
    if downloads is None:
        sys.exit("Downloads folder not found: see downloads_candidates in data/config/storage.md")
    ready, _ = classes((cls,))
    if not ready:
        sys.exit(f"{cls}: no Mriia IDs in data/config/teacher.yaml")
    ids = ready[0][1]
    pattern, expected, subject = export_settings()
    done, partial = new_downloads(downloads, since)
    if partial:
        raise Wait(f"download in progress: {', '.join(p.name for p in partial)}")
    if not done:
        raise Wait(f"no new .xlsx in {downloads} since {dt.datetime.fromtimestamp(since):%H:%M:%S}")
    if len(done) > 1:
        sys.exit(f"Several new files in {downloads}: {', '.join(p.name for p in done)}. "
                 "Take one export at a time; move the others away and run again.")
    src = done[0]
    if src.suffix.lower() == ".zip":
        sys.exit(f"{src.name} is a ZIP: several journals were selected in the export window. "
                 "Export one journal per class.")
    want = export_name(pattern, subject, cls, ids)
    if src.name != want:
        sys.exit(f"{src.name} is not the export of {cls} (expected {want}): another journal exported? "
                 f"Left in {downloads}")
    try:
        sheets = inspect(src)
    except Exception as e:  # noqa: BLE001 - any reader error means a broken file
        sys.exit(f"{src.name} does not open as .xlsx ({type(e).__name__}); left in {downloads}")
    titles = [t for t, _ in sheets]
    missing = [t for t in expected if t not in titles]
    if missing:
        sys.exit(f"{src.name}: no sheet {', '.join(missing)} (not every part ticked in the export window?); "
                 f"left in {downloads}")
    empty = [t for t, n in sheets if t in expected and n < 2]
    if empty:
        sys.exit(f"{src.name}: no data rows on {', '.join(empty)}; left in {downloads}")
    day = day or dt.date.today().isoformat()
    target = folder(root, fm, L.semester_for(L.date(day)), day)
    target.mkdir(parents=True, exist_ok=True)
    dest = target / file_name(fm, cls)
    replaced = dest.exists()
    size = src.stat().st_size
    shutil.move(str(src), str(dest))
    record = {"class": cls, "file": dest.name, "source": src.name, "sheets": sheets, "size": size,
              "time": dt.datetime.fromtimestamp(now or time.time()).isoformat(timespec="seconds")}
    index = read_index(target)
    index[cls] = record
    (target / INDEX).write_text(json.dumps(index, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return dict(record, path=str(dest), replaced=replaced)


def semester_root(root, fm, sem):
    """Folder that holds the date folders of a semester."""
    pattern = fm["mriia_backup_dir"]
    head = pattern.split("{date}")[0].rstrip("/")
    return root / head.format(semester=sem)


def is_date(name):
    try:
        dt.date.fromisoformat(name)
        return True
    except ValueError:
        return False


def dates(root, fm, sem):
    base = semester_root(root, fm, sem)
    return sorted(p for p in base.iterdir() if p.is_dir() and is_date(p.name)) if base.is_dir() else []


def status(day=None):
    root, fm, _ = settings()
    day = day or dt.date.today().isoformat()
    sem = L.semester_for(L.date(day))
    ready, skipped = classes()
    latest = {}
    for d in dates(root, fm, sem):
        for c, _ in ready:
            if (d / file_name(fm, c)).exists():
                latest[c] = d.name
    target = folder(root, fm, sem, day)
    return {"date": day, "semester": sem, "folder": str(target),
            "classes": [{"class": c, "today": (target / file_name(fm, c)).exists(), "latest": latest.get(c)}
                        for c, _ in ready],
            "skipped": skipped}


def school_year(sem):
    """'2026-27' of '2026-27-s1'."""
    return sem.rsplit("-s", 1)[0]


def backup_semesters(root, fm):
    base = root / fm["mriia_backup_dir"].split("{semester}")[0].rstrip("/")
    return sorted(p.name for p in base.iterdir() if p.is_dir() and not p.name.startswith(".")) if base.is_dir() else []


def prune_plan(day=None):
    """[{semester, keep: [[date, file]], remove: [[date, file]], empty: [date]}] of finished school years."""
    root, fm, _ = settings()
    current = school_year(L.semester_for(L.date(day) if day else None))
    out = []
    for sem in backup_semesters(root, fm):
        if school_year(sem) >= current:
            continue
        newest = {}
        folders = dates(root, fm, sem)
        for d in folders:
            for f in d.glob("*.xlsx"):
                newest[f.name] = d.name
        keep = sorted([d, f] for f, d in newest.items())
        remove = sorted([d.name, f.name] for d in folders for f in d.glob("*.xlsx") if newest[f.name] != d.name)
        kept_dates = {d for d, _ in keep}
        empty = [d.name for d in folders if d.name not in kept_dates]
        out.append({"semester": sem, "keep": keep, "remove": remove, "empty": empty})
    return out


def to_trash(path, label, trash=None):
    """Move a file or folder to the Trash under a unique name."""
    trash = trash or TRASH
    if not trash.is_dir():
        sys.exit(f"Trash folder {trash} not found: nothing moved")
    dest = trash / label
    n = 1
    while dest.exists():
        n += 1
        dest = trash / f"{label}_{n}"
    shutil.move(str(path), str(dest))
    return dest


def prune(day=None, trash=None):
    """Move what prune_plan lists to the Trash; the plan."""
    root, fm, _ = settings()
    plan_ = prune_plan(day)
    for s in plan_:
        sem = s["semester"]
        for d in s["empty"]:
            to_trash(folder(root, fm, sem, d), f"mriia-backup_{sem}_{d}", trash)
        for d, f in s["remove"]:
            if d in s["empty"]:
                continue
            target = folder(root, fm, sem, d)
            to_trash(target / f, f"mriia-backup_{sem}_{d}_{f}", trash)
            index = read_index(target)
            index = {c: r for c, r in index.items() if r.get("file") != f}
            (target / INDEX).write_text(json.dumps(index, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return plan_


def main():
    day, argv = L.take_option(sys.argv[1:], "--date")
    if day:
        try:
            L.date(day)
        except ValueError:
            sys.exit(f"--date must be YYYY-MM-DD (got '{day}')")
    since, argv = L.take_option(argv, "--since")
    if not argv:
        sys.exit(__doc__)
    cmd, args = argv[0], argv[1:]
    if cmd == "plan":
        print(json.dumps(plan(args, day), ensure_ascii=False, indent=1))
    elif cmd == "take":
        if len(args) != 1 or since is None:
            sys.exit("Usage: mriia_backup.py take <class> --since <unix time> [--date YYYY-MM-DD]")
        try:
            print(json.dumps(take(args[0], int(since), day), ensure_ascii=False))
        except Wait as w:
            print(f"WAIT {w}")
            sys.exit(2)
        with contextlib.redirect_stdout(sys.stderr):   # stdout is one JSON line
            backup_lessons.after_work(only=["records"])
    elif cmd == "status":
        s = status(day)
        print(f"{s['semester']}  {s['date']}  {s['folder']}")
        for c in s["classes"]:
            print(f"{c['class']:<5} {'yes' if c['today'] else '-  '}  latest {c['latest'] or 'none'}")
        if s["skipped"]:
            print(f"no Mriia IDs in teacher.yaml: {', '.join(s['skipped'])}")
    elif cmd == "list":
        root, fm, _ = settings()
        sem = L.semester_for()
        for d in dates(root, fm, sem):
            print(f"{d.name}  {len(list(d.glob('*.xlsx')))} files")
        print(f"semester {sem}: {semester_root(root, fm, sem)}")
    elif cmd == "prune":
        yes = "--yes" in args
        plan_ = prune(day) if yes else prune_plan(day)
        if not any(s["remove"] for s in plan_):
            print("Nothing to remove: only semesters of finished school years are pruned.")
            return
        for s in plan_:
            keep_dates = sorted({d for d, _ in s["keep"]})
            print(f"{s['semester']}: keep {len(s['keep'])} files ({', '.join(keep_dates)}), "
                  f"{'moved' if yes else 'to move'} to Trash {len(s['remove'])} files")
            if s["empty"]:
                print(f"  whole folders: {', '.join(s['empty'])}")
        if not yes:
            print("Nothing moved yet. Run again with --yes to move these files to the Trash.")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
