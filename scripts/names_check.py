#!/usr/bin/env python3
"""Finds names of students in the private data repository (data/): they never belong in a repository.

Usage:
  python3 scripts/names_check.py             # every file tracked by git in data/
  python3 scripts/names_check.py --staged    # files staged for the next commit (pre-commit hook of data/)

The names come from iCloud: the lists of the teacher's subgroups of every semester (students_file of
data/config/storage.md) and the annual grades of every school year (annual_grades_file). Found in a text or in
the name of a file:
- surname and first name side by side in any order, also in other grammatical cases and in cells of a table;
- surname and initial ("Surname N."): the teacher's own students only.
A family-form student who is in none of these lists is not known here. The teacher's own name is allowed.
A line with the mark "names-check: ok" is skipped: a namesake, e.g. an author of a textbook.
The output shows places and initials, never the names. Exit code 1 when anything is found; without the lists
(another computer, iCloud not signed in) nothing can be compared: a warning and exit code 0.
"""
import re
import subprocess
import sys
from pathlib import Path

import annual_grades as G
import lessons as L
import students as S
from lib import storage as ST

REPO = L.REPO / "data"   # the real data/, never ATA_DATA
MARK = "names-check: ok"
UPPER = "\u0410-\u042f\u0406\u0407\u0404\u0490"
LOWER = "\u0430-\u044f\u0456\u0457\u0454\u0491"
APOSTROPHES = "'\u2019\u02bc`"
WORD = re.compile(rf"[{UPPER}][{LOWER}{APOSTROPHES}]+")
INITIAL = re.compile(rf"([{UPPER}][{LOWER}{APOSTROPHES}]+)[\s_]+([{UPPER}])\.")
ENDINGS = "\u0430\u0435\u0438\u0456\u0457\u043e\u0443\u044e\u044f\u0454\u0439\u044c"   # vowels, short i, soft sign
STEM_MIN, ENDING_MAX = 3, 3   # letters


def norm(word):
    return re.sub(f"[{APOSTROPHES}]", "", word.lower())


def stem(word):
    """A name without its ending: the part that stays the same in the other grammatical cases."""
    word = norm(word)
    for _ in range(2):
        if len(word) > STEM_MIN and word[-1] in ENDINGS:
            word = word[:-1]
    return word


def is_form(word, base):
    return word.startswith(base) and len(word) - len(base) <= ENDING_MAX


def known_names(root):
    """(names of all known students, names of the teacher's own students) from the iCloud lists."""
    own, others = set(), set()
    cfg = S.config()
    for path in (root / cfg["students_dir"]).glob(cfg["students_file"].format(semester="*")):
        for info in S.parse(path.read_text(encoding="utf-8"))["classes"].values():
            own.update(info["students"])
    for path in G.find_years(root, G.settings()).values():
        others.update(s["name"] for s in G.load(path)[1])
    return own | others, own


def index(names, skip=""):
    """{surname stem: {first name stems}}; skip - the teacher's own name.

    Each part of a double surname and of a double first name ("Anna-Maria", "AnnaMaria") counts."""
    out = {}
    for name in names:
        words = name.split()
        if len(words) < 2 or words[:2] == skip.split()[:2]:
            continue
        first = {stem(part) for part in WORD.findall(words[1])}
        for part in WORD.findall(words[0]) if first else []:
            out.setdefault(stem(part), set()).update(first)
    return out


def surnames(word, idx):
    """Stems of the known surnames a word may be a form of."""
    return [word[:n] for n in range(max(STEM_MIN, len(word) - ENDING_MAX), len(word) + 1) if word[:n] in idx]


def scan(text, where, full, own):
    """[(where, line number, initials)] of the student names in a text."""
    out = []
    for no, line in enumerate(text.splitlines(), 1):
        if MARK in line:
            continue
        words = [norm(w) for w in WORD.findall(line)]
        for a, b in zip(words, words[1:]):
            if any(is_form(first, f) for last, first in ((a, b), (b, a)) for s in surnames(last, full) for f in full[s]):
                out.append((where, no, f"{a[0].upper()}. {b[0].upper()}."))
        for m in INITIAL.finditer(line):
            if any(f[0] == m[2].lower() for s in surnames(norm(m[1]), own) for f in own[s]):
                out.append((where, no, f"{m[1][0]}. {m[2]}."))
    return out


def git(repo, *args):
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True)
    if r.returncode:
        sys.exit(f"git {args[0]}: {r.stderr.decode('utf-8', 'replace').strip()}")
    return r.stdout


def contents(repo, staged=False):
    """(path, text or None for a binary file) of the staged or of all tracked files."""
    listed = git(repo, "diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z") if staged else git(repo, "ls-files", "-z")
    for rel in filter(None, listed.decode("utf-8").split("\0")):
        if staged:
            raw = git(repo, "show", f":{rel}")
        elif (repo / rel).is_file():
            raw = (repo / rel).read_bytes()
        else:
            continue
        try:
            yield rel, None if b"\0" in raw else raw.decode("utf-8")
        except UnicodeDecodeError:
            yield rel, None


def check(repo, names, own, teacher="", staged=False):
    """(findings, binary files that cannot be read)."""
    full, mine = index(names, teacher), index(own, teacher)
    findings, binary = [], []
    for rel, text in contents(repo, staged):
        findings += [(rel, 0, who) for _, _, who in scan(rel, rel, full, mine)]
        if text is None:
            binary.append(rel)
        else:
            findings += scan(text, rel, full, mine)
    return findings, binary


def main(argv):
    if [a for a in argv if a != "--staged"]:
        sys.exit(__doc__)
    if not (REPO / ".git").exists():
        print(f"names check: no data repository in {REPO}")
        return 0
    root = ST.find_root()
    names, own = known_names(root) if root else (set(), set())
    if not names:
        print("WARNING names check: no lists of students in iCloud (python3 scripts/check_env.py): names are not checked")
        return 0
    findings, binary = check(REPO, names, own, str(L.read_teacher()["fields"].get("teacher", "")), "--staged" in argv)
    for where, no, who in findings:
        print(f"data/{where}:{no}: student name ({who})" if no else f"data/{where}: student name in the file name ({who})")
    for rel in binary:
        print(f"WARNING data/{rel}: not a text file, names are not checked")
    print(f"{len(findings)} student name(s), compared with {len(names)} known")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
