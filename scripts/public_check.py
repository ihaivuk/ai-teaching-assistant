#!/usr/bin/env python3
"""Finds the teacher's private data in what goes to the public code repository.

Usage:
  python3 scripts/public_check.py              # files tracked by git in the code repository
  python3 scripts/public_check.py --staged     # files staged for the next commit (pre-commit hook)
  python3 scripts/public_check.py --push REMOTE   # the commits a push would publish (pre-push hook: refs on stdin)
  python3 scripts/public_check.py --stdin      # any text stream, e.g. git log -p --all | ...
  python3 scripts/public_check.py FILE...      # given files

The code repository is public; the teacher's data/ is a separate private repository and
is never checked here. Two kinds of findings:
- general patterns: e-mail addresses, Google file IDs, Google Forms, Sheets and Meet links
  (made-up ones in examples/ and tests are allowed: see ALLOWED; so is the commit author's
  e-mail from git config user.email, which is public in the commits anyway);
- exact values from the teacher's data/ when it is there: the teacher's name, Mriia IDs,
  the grades table ID, form IDs and links, the Meet link, the AI salt texts, the bell times;
- the teacher's real teaching load in the made-up examples/data (not with --stdin or FILE
  arguments; the working tree is compared): example files that must be made up but are copies
  of data/, the real classes with their groups and student counts, a real day of the timetable
  (the classes' grades in the same lesson numbers), even on another weekday;
- facts about the real classes in the texts of skills/, docs/ and README files: a real class
  ("9-A") or a real parallel ("9 klas...") next to a date, such as "a lesson of the 9th class
  appeared on 04.12" (not with --stdin; eval cases tagged examples-data use made-up data and
  are skipped).
--push looks at every commit the remote does not have yet, not only at the last one: its changes (general
patterns and exact values) and its examples/data (copies of the real teaching load). Branches backup/*
(old history with the real classes) are refused whatever they hold.
A line with the mark "public-check: fake" is skipped: made-up values in the tests of this script.
Exit code 1 when anything is found.
"""
import io
import re
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

import lessons as L   # read_teacher only: the paths here are given, never L.DATA

REPO = Path(__file__).resolve().parent.parent
PRIVATE = REPO / "data"  # the real data/, never ATA_DATA: tests point that at examples/data
EXAMPLES = REPO / "examples" / "data"
# example files that describe the teacher, the classes and the timetable: made up, never a copy of data/
OWN_FILES = ("config/teacher.yaml", "config/classroom.md", "config/journal-book.md", "config/journal-source.md",
             "config/test-salt.md", "schedule", "exceptions", "tests")
SAME_CLASSES = 3  # this many classes with the real group and student count make a finding
WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat")
NEVER_PUSHED = "refs/heads/backup/"
TEXT_DIRS = ("skills/", "docs/")  # and README*.md anywhere: texts checked for facts about the real classes
UPPER = "\u0410-\u042f\u0406\u0407\u0404\u0490"
# "9-A" (a class with its letter) or "9 klas..." / "3 i 4 klas..." (a parallel), Cyrillic letters
CLASS_REF = re.compile(rf"(?<![\w-])(\d{{1,2}})(?:-([{UPPER}])(?!\w)|(?:\s+[\u0456\u0439]\s+(\d{{1,2}}))?\s+\u043a\u043b\u0430\u0441)")
DATE_REF = re.compile(r"(?<![\d.])(?:\d{2}\.\d{2}(?:\.\d{4})?|\d{4}-\d{2}-\d{2})(?!\d)")
NEAR = 70  # characters between the class and the date

EMAIL = re.compile(r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9][A-Za-z0-9._%+-]*@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
FAKE_MARK = "public-check: fake"  # a line with this mark holds made-up values on purpose (tests of this script)
GOOGLE_ID = re.compile(r"(?<![A-Za-z0-9_-])1[A-Za-z0-9_-]{32,43}(?![A-Za-z0-9_-])")
LINKS = (
    ("Google Forms link", re.compile(r"docs\.google\.com/forms/d/(?:e/)?[A-Za-z0-9_-]{8,}|forms\.gle/[A-Za-z0-9]+")),
    ("Google Sheets link", re.compile(r"docs\.google\.com/spreadsheets/d/[A-Za-z0-9_-]{8,}")),
    ("Google Meet link", re.compile(r"meet\.google\.com/[a-z]{3}-[a-z]{4}-[a-z]{3}")),
)
ALLOWED = (
    re.compile(r"noreply@anthropic\.com|@users\.noreply\.github\.com|@example\.(?:com|org)"),
    re.compile(r"docs\.google\.com/forms/d/(?:e/)?(?:EXAMPLE|X)\b"),
    re.compile(r"meet\.google\.com/(?:abc-defg-hij|aaa-bbbb-ccc)"),
)
SKIP_SUFFIXES = (".png", ".jpg", ".jpeg", ".gif", ".ico", ".pdf", ".zip", ".plugin", ".xlsx", ".docx", ".pptx")


def author_email():
    r = subprocess.run(["git", "-C", str(REPO), "config", "user.email"], capture_output=True, text=True)
    return r.stdout.strip()


def allowed(text, author=""):
    return (author and text == author) or any(a.search(text) for a in ALLOWED)


def mixed(token):
    """A Google ID has upper and lower case letters and digits; hashes and words do not."""
    return any(c.isupper() for c in token) and any(c.islower() for c in token) and any(c.isdigit() for c in token)


def front(text, key):
    m = re.search(rf"^{key}:\s*(.+?)\s*(?:#.*)?$", text, re.M)
    return m[1].strip().strip("\"'") if m else ""


def table_cells(text):
    for line in text.splitlines():
        if line.startswith("|") and not re.match(r"^\|\s*-", line):
            yield [c.strip() for c in line.strip().strip("|").split("|")]


def private_values(data=PRIVATE):
    """[(label, exact text)] taken from the teacher's data folder; [] without it."""
    found = []

    def add(label, value):
        value = value.strip()
        if value and (label, value) not in found:
            found.append((label, value))

    teacher = data / "config" / "teacher.yaml"
    if teacher.exists():
        t = teacher.read_text(encoding="utf-8")
        name = front(t, "teacher")
        add("teacher's name", name)
        if name.split():
            add("teacher's surname", name.split()[0])
        add("Meet link", front(t, "online_lesson_link"))
    for teacher_file in [teacher] + sorted((data / "tracks").glob("*/config/teacher.yaml")):  # main and tracks
        if not teacher_file.exists():
            continue
        t = teacher_file.read_text(encoding="utf-8")
        for v in re.findall(r"mriia_epy_id:\s*(\d+)", t):
            add("Mriia journal ID", v)
        for v in re.findall(r"mriia_class_id:\s*(\d+)", t):
            for form in (f"classId={v}", f"class_id: {v}", f"classId: {v}"):
                add("Mriia class ID", form)
    for f in ("journal-source.md", "journal-book.md"):
        p = data / "config" / f
        if p.exists():
            add("grades table ID", front(p.read_text(encoding="utf-8"), "source_id"))
    for p in sorted((data / "tests").glob("*.md")):
        text = p.read_text(encoding="utf-8")
        for token in re.findall(r"[A-Za-z0-9_-]{25,}", text):
            add("test form ID", token)
        for url in re.findall(r"https?://[^\s|)`]+", text):
            add("test form link", url)
    salt = data / "config" / "test-salt.md"
    if salt.exists():
        for cells in table_cells(salt.read_text(encoding="utf-8")):
            for cell in cells[2:]:
                if len(cell) >= 25:
                    add("AI salt text", cell)
    for p in sorted((data / "schedule").glob("*.md")):
        for start, end in re.findall(r"(\d\d:\d\d)\s*[\u2013-]\s*(\d\d:\d\d)", p.read_text(encoding="utf-8")):
            for sep in ("\u2013", "-", "\\u2013"):
                add("real bell time", f"{start}{sep}{end}")
    return found


def scan(text, where, values, author=""):
    """[(where, line number, what, excerpt)] in one text."""
    out = []
    numbers = [v for label, v in values if v.isdigit()]
    others = [(label, v) for label, v in values if not v.isdigit()]
    for no, line in enumerate(text.splitlines(), 1):
        if FAKE_MARK in line:
            continue
        hits = []
        for m in EMAIL.finditer(line):
            if not allowed(m[0], author):
                hits.append(("e-mail address", m[0]))
        for m in GOOGLE_ID.finditer(line):
            if mixed(m[0]) and not allowed(line):
                hits.append(("Google file ID", m[0]))
        for label, rx in LINKS:
            for m in rx.finditer(line):
                if not allowed(m[0]):
                    hits.append((label, m[0]))
        for label, v in others:
            if v in line:
                hits.append((label, v))
        for v in numbers:
            if re.search(rf"(?<![\w.]){v}(?![\w.])", line):
                hits.append(("Mriia journal ID", v))
        for what, value in hits:
            out.append((where, no, what, value[:60]))
    return out


def class_rows(path):
    """{class: (group, students)} from a teacher.yaml; {} without the file."""
    if not path.is_file():
        return {}
    return {c: (row.get("group") or "", row.get("students") or "") for c, row in L.read_teacher(path)["classes"].items()}


def real_classes(data=PRIVATE):
    """(classes, parallels) of the teacher's data/, the tracks included; empty sets without it."""
    classes = set()
    for path in [data / "config" / "teacher.yaml"] + sorted((data / "tracks").glob("*/config/teacher.yaml")):
        if path.is_file():
            classes |= set(L.read_teacher(path)["classes"])
    return classes, {re.match(r"\d+", c)[0] for c in classes if re.match(r"\d+", c)}


def class_dates(text, where, classes, parallels):
    """[(where, line, what, excerpt)]: a real class or parallel next to a date in a text."""
    out = []
    for no, line in enumerate(text.splitlines(), 1):
        if FAKE_MARK in line:
            continue
        for m in CLASS_REF.finditer(line):
            grade, letter = m[1], m[2]
            if (f"{grade}-{letter}" not in classes) if letter else not ({grade, m[3]} & parallels):
                continue
            d = next((d for d in DATE_REF.finditer(line) if abs(d.start() - m.start()) <= NEAR), None)
            if d:
                a, b = min(m.start(), d.start()), max(m.end(), d.end())
                out.append((where, no, "real class next to a date", line[a:b][:60]))
                break
    return out


def is_text(rel):
    """A text of skills/, docs/ or a README, outside the made-up (examples-data) eval cases."""
    rel = Path(rel)
    name = rel.as_posix()
    if not (name.startswith(TEXT_DIRS) or rel.name.startswith("README")) or rel.suffix not in (".md", ".yaml"):
        return False
    parts = rel.parts
    if "evals" in parts:
        i = parts.index("evals")
        prompt = REPO.joinpath(*parts[:i + 2]) / "prompt.md"
        if prompt.is_file() and "examples-data" in prompt.read_text(encoding="utf-8").split("\n---\n")[0]:
            return False
    return True


def day_patterns(path):
    """{weekday: ((lesson number, grade), ...)} of a timetable: who comes when, without the class letters."""
    days = {}
    if path.is_file():
        for cells in table_cells(path.read_text(encoding="utf-8")):
            if not cells[0].isdigit():
                continue
            for i, cell in enumerate(cells[2:]):
                for grade in re.findall(r"(\d+)-", cell):
                    days.setdefault(WEEKDAYS[i] if i < len(WEEKDAYS) else str(i), []).append((int(cells[0]), int(grade)))
    return {day: tuple(sorted(lessons)) for day, lessons in days.items()}


def example_copies(data=PRIVATE, examples=EXAMPLES):
    """[(where, line, what, excerpt)]: the made-up examples repeat the teacher's real teaching load."""
    out = []
    if not (data / "config" / "teacher.yaml").is_file():
        return out
    for rel in OWN_FILES:
        base = examples / rel
        for p in sorted(base.glob("*.md")) if base.is_dir() else [base]:
            real = data / p.relative_to(examples)
            if p.is_file() and real.is_file() and p.read_bytes() == real.read_bytes():
                out.append((str(p.relative_to(REPO) if p.is_relative_to(REPO) else p), 1, "copy of data/", real.name))
    where = examples / "config" / "teacher.yaml"
    real, made_up = class_rows(data / "config" / "teacher.yaml"), class_rows(where)
    same = sorted(c for c in made_up if real.get(c) == made_up[c])
    if made_up and (len(same) >= SAME_CLASSES or set(made_up) == set(real)):
        what = "real classes, groups and student counts" if same else "the real set of classes"
        out.append((str(where.relative_to(REPO) if where.is_relative_to(REPO) else where), 1, what, ", ".join(same or sorted(real))))
    for p in sorted((examples / "schedule").glob("*.md")):
        real_days = {pattern: day for day, pattern in day_patterns(data / "schedule" / p.name).items() if len(pattern) > 1}
        for day, pattern in day_patterns(p).items():
            if pattern in real_days:
                out.append((str(p.relative_to(REPO) if p.is_relative_to(REPO) else p), 1, "real day of the timetable",
                            f"{day} = real {real_days[pattern]}"))
    return out


def tracked(staged=False):
    cmd = ["git", "-C", str(REPO), "diff", "--cached", "--name-only", "--diff-filter=ACMR"] if staged else \
          ["git", "-C", str(REPO), "ls-files"]
    names = subprocess.run(cmd, capture_output=True, text=True, check=True).stdout.splitlines()
    return [REPO / n for n in names if not n.startswith("data/")]


def read(path, staged=False):
    if staged:
        rel = path.relative_to(REPO).as_posix()
        r = subprocess.run(["git", "-C", str(REPO), "show", f":{rel}"], capture_output=True)
        data = r.stdout
    else:
        data = path.read_bytes()
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def stream_scan(text, values, author=""):
    """git log -p: findings are reported with the commit and the file they are in."""
    out, commit, path, start = [], "", "", 0
    lines = text.splitlines()
    for i, line in enumerate(lines + ["commit END"]):
        if line.startswith("commit ") or line.startswith("+++ ") or i == len(lines):
            chunk = "\n".join(lines[start:i])
            where = " ".join(x for x in (commit[:10], path) if x) or "stdin"
            for _, no, what, value in scan(chunk, where, values, author):
                out.append((where, start + no, what, value))
            start = i
            if line.startswith("commit "):
                commit, path = line.split()[1], ""
            elif line.startswith("+++ "):
                path = line[4:].removeprefix("b/")
    return out


def git(*args):
    """Output of git in the code repository; a git error stops the check (and the push)."""
    r = subprocess.run(["git", "-C", str(REPO), *args], capture_output=True)
    if r.returncode:
        sys.exit(f"git {args[0]}: {r.stderr.decode('utf-8', 'replace').strip()}")
    return r.stdout


def commit_examples(commit, data=PRIVATE):
    """example_copies of the examples/data of a commit."""
    if not git("ls-tree", commit, "examples/data"):
        return []
    with tempfile.TemporaryDirectory() as tmp:
        with tarfile.open(fileobj=io.BytesIO(git("archive", commit, "examples/data"))) as tar:
            for member in tar.getmembers():
                if member.isfile():
                    target = Path(tmp, member.name)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(tar.extractfile(member).read())
        return [(f"{commit[:10]} {where.replace(tmp + '/', '')}", no, what, value)
                for where, no, what, value in example_copies(data, Path(tmp, "examples/data"))]


def push_findings(refs, remote, values, author="", data=PRIVATE):
    """Findings in what a push would publish; refs: lines "<local ref> <commit> <remote ref> <remote commit>"."""
    out, seen = [], set()
    for line in refs:
        if not line.strip():
            continue
        local, commit, target, _ = line.split()
        if set(commit) == {"0"}:   # a branch deleted on the remote: nothing is published
            continue
        if any(ref.startswith(NEVER_PUSHED) for ref in (local, target)):
            out.append((local, 0, "branch that is never pushed", target))
            continue
        new = [commit, "--not", f"--remotes={remote}"]
        out += stream_scan(git("log", "-p", "-m", *new).decode("utf-8", "replace"), values, author)
        for c in git("rev-list", *new, "--", *(f"examples/data/{f}" for f in OWN_FILES)).decode().split():
            if c not in seen:
                seen.add(c)
                out += commit_examples(c, data)
    return out


def main(argv):
    values, author = private_values(), author_email()
    classes, parallels = real_classes()
    if argv[:1] == ["--push"] and len(argv) >= 2:
        findings = push_findings(sys.stdin.read().splitlines(), argv[1], values, author)
    elif "--stdin" in argv:
        findings = stream_scan(sys.stdin.read(), values, author)
    else:
        staged = "--staged" in argv
        files = [Path(a).resolve() for a in argv if not a.startswith("--")] or tracked(staged)
        findings = []
        for f in files:
            if f.suffix.lower() in SKIP_SUFFIXES or (not staged and not f.is_file()):
                continue
            text = read(f, staged)
            if text is not None:
                rel = f.relative_to(REPO) if f.is_relative_to(REPO) else f
                findings += scan(text, str(rel), values, author)
                if classes and is_text(rel):
                    findings += class_dates(text, str(rel), classes, parallels)
        if not [a for a in argv if not a.startswith("--")]:
            findings += example_copies()
    for where, no, what, value in findings:
        print(f"{where}:{no}: {what}: {value}")
    source = "with the teacher's data/" if values else "without data/ (general patterns only)"
    print(f"{len(findings)} finding(s), checked {source}")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
