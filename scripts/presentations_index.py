#!/usr/bin/env python3
"""Build per-grade indexes of sample presentations.

Usage:
  python3 scripts/presentations_index.py <materials/presentations dir> <out dir>

Expected layout: <collection>/<NN - lesson title>/<file>.pptx, where <collection>
starts with the grade ("05 ...", "10(11) ..."). Folders starting with "_" are skipped.
Output: <out dir>/presentations-grade-<NN>.md, one table per collection:
  lesson no | lesson title (folder) | presentation files (paths relative to the root).
Grades like "10(11)" go to presentations-grade-10-11.md.
"""
import re
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path


def nfc(s):
    return unicodedata.normalize("NFC", s)


def grade_key(name):
    m = re.match(r"^(\d{2})(?:\((\d{2})\))?", name)
    return f"{m[1]}-{m[2]}" if m and m[2] else (m[1] if m else None)


def main():
    root, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    by_grade = defaultdict(list)
    for coll in sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith("_")):
        g = grade_key(nfc(coll.name))
        if not g:
            continue
        rows = []
        for lesson in sorted(p for p in coll.iterdir() if p.is_dir()):
            m = re.match(r"^(\d+)\s*-\s*(.+)$", nfc(lesson.name))
            files = sorted(nfc(str(f.relative_to(root))) for f in lesson.rglob("*.pptx"))
            if m and files:
                rows.append((int(m[1]), m[2].strip(), files))
        loose = sorted(nfc(str(f.relative_to(root))) for f in coll.glob("*.pptx"))
        by_grade[g].append((nfc(coll.name), rows, loose))
    for g, colls in sorted(by_grade.items()):
        n_files = sum(len(f) for _, rows, loose in colls for *_, f in rows) + sum(len(l) for *_, l in colls)
        lines = ["---", f'grade: "{g}"', f"collections: {len(colls)}", f"presentations: {n_files}",
                 'root: "materials/presentations"', "---", "", f"# \u041f\u0440\u0435\u0437\u0435\u043d\u0442\u0430\u0446\u0456\u0457 \u00b7 {g}", ""]
        for name, rows, loose in colls:
            lines += ["", f"**{name}**", "", "| \u2116 | \u0422\u0435\u043c\u0430 | pptx |", "| --- | --- | --- |"]
            for n, title, files in rows:
                cell = "<br>".join(f"`{f}`" for f in files)
                lines.append(f"| {n} | {title.replace('|', '/')} | {cell} |")
            for f in loose:
                lines.append(f"|  |  | `{f}` |")
        (out / f"presentations-grade-{g}.md").write_text("\n".join(lines).replace("\n\n\n", "\n\n") + "\n", encoding="utf-8")
        print(g, len(colls), "collections,", n_files, "files")


if __name__ == "__main__":
    main()
