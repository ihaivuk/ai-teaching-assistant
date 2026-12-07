#!/usr/bin/env python3
"""Lists of the teacher's subgroups per class: the primary source of student names for the skills.

Usage:
  python3 scripts/students.py list [--semester S] [--json]            classes, subgroups and counts (no names)
  python3 scripts/students.py class <class> [--semester S] [--json]   the students of one class's subgroup

Not the whole class: only the subgroup the teacher teaches (its number is the Mriia group, teacher.yaml group);
family-form students are not in the lists. The lists hold names, so they live in the iCloud root folder only:
storage.md students_dir / students_file, one file per semester (today's semester by default).
Front matter of the file: classes_columns - the header of the table of classes (class, subgroup, count);
columns - the header of the table of students (number, name) in the section "## <class>" of every class.
Tables are read by column position. Set ATA_LIB to override the root folder.
"""
import json
import re
import sys
from pathlib import Path

import lessons as L
import profiles as P

DEFAULTS = {"students_dir": "students", "students_file": "students_{semester}.md"}
DASHES = "-" + chr(0x2013)
# Latin letters that look like the Cyrillic class letters: 5-A typed in Latin is the same class
LOOKALIKES = {"A": 0x410, "B": 0x412, "C": 0x421, "E": 0x415, "H": 0x41D, "K": 0x41A, "M": 0x41C,
              "O": 0x41E, "P": 0x420, "T": 0x422, "X": 0x425}


def norm_class(s):
    """'5a', '5 A', '5-A' (Latin or Cyrillic letter) -> '5-A' with the Cyrillic capital letter; else as given."""
    m = re.match(rf"^\s*(\d{{1,2}})\s*[{DASHES}]?\s*(\S)\s*$", str(s))
    if not m:
        return str(s).strip()
    letter = m[2].upper()
    return f"{int(m[1])}-{chr(LOOKALIKES[letter]) if letter in LOOKALIKES else letter}"


def config():
    fm = P.storage()[0]
    return {k: fm.get(k) or v for k, v in DEFAULTS.items()}


def root_folder():
    root = P.find_root()
    if not root:
        sys.exit("Root folder not found: python3 scripts/check_env.py, docs/SETUP.md")
    return root


def lists_path(sem, root=None):
    cfg = config()
    return (root or root_folder()) / cfg["students_dir"] / cfg["students_file"].format(semester=sem)


def cells(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def parse(text):
    """{"fm", "classes": {class: {"group", "count", "students": [names]}}, "errors": [...]} of a lists file."""
    fm = L.frontmatter(text)
    head_classes, head_students = fm.get("classes_columns") or [], fm.get("columns") or []
    errors = []
    if not head_classes or not head_students:
        errors.append("front matter: classes_columns and columns are required")
    table, sections, heading, kind, header = [], {}, None, None, False
    for line in text.splitlines():
        if line.startswith("## "):
            heading, kind, header = norm_class(line[3:].strip()), None, False
            continue
        if not line.startswith("|"):
            kind, header = None, False
            continue
        row = cells(line)
        if not header:
            header = True
            kind = "classes" if row == head_classes else "students" if row == head_students else None
            if kind == "students" and heading:
                if heading in sections:
                    errors.append(f"{heading}: two tables of students")
                sections[heading] = []
            continue
        if re.match(r"^\|\s*:?-", line):
            continue
        if kind == "classes" and len(row) >= 3:
            table.append(row)
        elif kind == "students" and heading and len(row) >= 2 and row[1]:
            sections[heading].append(row)
    classes = {}
    for row in table:
        cls = norm_class(row[0])
        count = int(row[2]) if row[2].isdigit() else None
        rows = sections.get(cls)
        if rows is None:
            errors.append(f"{cls}: no section with the table of students")
            rows = []
        names = [r[1] for r in rows]
        if [r[0] for r in rows] != [str(i) for i in range(1, len(rows) + 1)]:
            errors.append(f"{cls}: students are not numbered 1..{len(rows)}")
        if count != len(names):
            errors.append(f"{cls}: the table of classes says {row[2]} students, the section has {len(names)}")
        if len(set(names)) != len(names):
            errors.append(f"{cls}: the same name twice")
        classes[cls] = {"group": row[1], "count": len(names), "students": names}
    for cls in sections:
        if cls not in classes:
            errors.append(f"{cls}: a section of students, but no row in the table of classes")
    if not classes:
        errors.append("no table of classes (its header must be classes_columns)")
    return {"fm": fm, "classes": classes, "errors": errors}


def load(sem=None, root=None):
    """The lists of a semester (today's by default), with errors and warnings (subgroup not as in teacher.yaml)."""
    sem = L.pick_semester(sem)
    path = lists_path(sem, root)
    if not path.exists():
        sys.exit(f"No student lists for {sem}: {path} (storage.md students_dir, students_file)")
    out = parse(path.read_text(encoding="utf-8"))
    out.update(semester=sem, path=str(path), warnings=[])
    known = L.read_teacher()["classes"]
    for cls, info in out["classes"].items():
        row = known.get(cls)
        if not row:
            out["warnings"].append(f"{cls}: not a class of teacher.yaml")
        elif row.get("group") and str(row["group"]) != info["group"]:
            out["warnings"].append(f"{cls}: subgroup {info['group']} in the lists, group {row['group']} in teacher.yaml")
    return out


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    as_json = "--json" in argv
    argv = [a for a in argv if a != "--json"]
    sem, argv = L.take_option(argv, "--semester")
    if not argv or argv[0] not in ("list", "class") or (argv[0] == "class") != (len(argv) == 2):
        print(__doc__)
        return 1
    data = load(sem)
    if argv[0] == "class":
        cls = norm_class(argv[1])
        if cls not in data["classes"]:
            sys.exit(f"No class {cls} in {data['path']}")
        info = data["classes"][cls]
        if as_json:
            print(json.dumps({"class": cls, "semester": data["semester"], **info}, ensure_ascii=False, indent=1))
        else:
            print(f"{cls}, subgroup {info['group']} (not the whole class), {info['count']} students:")
            for i, name in enumerate(info["students"], 1):
                print(f"  {i}. {name}")
    elif as_json:
        print(json.dumps({k: data[k] for k in ("semester", "path", "errors", "warnings")} |
                         {"classes": {c: {"group": i["group"], "count": i["count"]} for c, i in data["classes"].items()}},
                         ensure_ascii=False, indent=1))
    else:
        print(f"{data['path']}")
        for cls, info in data["classes"].items():
            print(f"  {cls:5} subgroup {info['group']}  {info['count']:2} students")
    for e in data["errors"]:
        print(f"ERROR {e}", file=sys.stderr)
    for w in data["warnings"]:
        print(f"WARNING {w}", file=sys.stderr)
    return 2 if data["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
