#!/usr/bin/env python3
"""Build textbook indexes for the repository from converted textbooks.

Usage:
  python3 scripts/textbook_index.py <materials/textbooks-md dir> <data/curriculum dir>

Reads the front matter of every section file in <dir>/grade-NN/ (written by
scripts/pdf_to_md.py) and writes <out>/textbook-grade-NN.md with one row per section
(a textbook for several grades, folder grade-10-11: textbook-grade-10-11.md, grade "10-11"):
  section | title | printed pages | first PDF page | file.
Only the table of contents is stored in the repository, never the textbook text.
"""
import re
import sys
from pathlib import Path


def fm(text):
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    out = {}
    for line in (m[1].splitlines() if m else []):
        if ":" in line:
            k, v = line.split(":", 1)
            out[k.strip()] = v.strip().strip('"')
    return out


def build(grade_dir, out_dir):
    rows, book = [], ""
    for f in sorted(grade_dir.glob("[st]*.md")):
        d = fm(f.read_text(encoding="utf-8"))
        book = d.get("book", book)
        rows.append((d["section"], d["title"].replace("|", "/"), f"{d['page_start']}\u2013{d['page_end']}", d["pdf_start"], f.name))
    g = grade_dir.name.split("-", 1)[1]   # "05", or "10-11" for a textbook of several grades
    label = str(int(g)) if g.isdigit() else g
    lines = ["---", f"grade: {label}" if g.isdigit() else f'grade: "{label}"', f'textbook: "{book}"', f"textbook_md: textbooks-md/{grade_dir.name}",
             f"sections: {len(rows)}", "---", "", f"# \u041f\u043e\u043a\u0430\u0436\u0447\u0438\u043a \u043f\u0456\u0434\u0440\u0443\u0447\u043d\u0438\u043a\u0430 \u00b7 {label} \u043a\u043b\u0430\u0441", "",
             "| \u00a7 | \u041d\u0430\u0437\u0432\u0430 | \u0421\u0442\u043e\u0440\u0456\u043d\u043a\u0438 | PDF | \u0424\u0430\u0439\u043b |", "| --- | --- | --- | --- | --- |"]
    lines += [f"| {s} | {t} | {p} | {pdf} | {fn} |" for s, t, p, pdf, fn in rows]
    (out_dir / f"textbook-grade-{g}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return g, len(rows)


def main():
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    for d in sorted(p for p in src.iterdir() if p.is_dir() and p.name.startswith("grade-")):
        g, n = build(d, out)
        print(f"grade {g}: {n} sections")


if __name__ == "__main__":
    main()
