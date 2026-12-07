#!/usr/bin/env python3
"""Links to the Google Forms tests of a lesson in its day folder: a .docx for the teacher (artifact test_links,
test/ of the day folder of the lesson; file name in data/config/storage.md).

Usage:
  python3 scripts/test_links.py day <date> [--replace] [--dry-run]
  python3 scripts/test_links.py lesson <class|grade> <lesson> [--semester S] [--replace] [--dry-run]
      every day folder of the lesson (after a form is made: gforms.py create)

A lesson has tests when its base folder holds a lesson test (test/) or a unit test (test-unit-N/, kept in the
folder of the last lesson of the unit) with a form (form.json, scripts/gforms.py). Individual and family tests
are not listed. The document: per test the form title, the comment of its kind, the link for pupils, the edit
link for the teacher, the answer key file and the test folder in iCloud; then how to see the results; at the end
the answers of every test, each on a new page: the summary table of its answer key (quiz.py key), then every
question in a frame with its code and options, the right option highlighted. Colours and labels: test-links.md.
Texts: data/config/test-links.md. The teacher note only says that the lesson has tests (skills/lesson-notes).

States: none (no tests with a form), no_folder (the day folder is not made yet: the pack comes first),
missing, current (every link of the tests is in the document), outdated (a form was replaced or added).
A missing document is written; an existing one (outdated, or after a change of the texts) only with --replace.
Main lessons only: in a track the day folder is the lesson folder itself, whose test/ is the test.
No language-specific literals.
"""
import datetime as dt
import json
import re
import sys
from pathlib import Path

import lessons as L
import pack_check as PC
import profiles as P
import quiz as Q

CONFIG = L.DATA / "config/test-links.md"
KINDS = (Q.LESSON, Q.UNIT)   # tests of the lesson for the whole class; individual and family ones are not listed
ARTIFACT = "test_links"
FORM_LINK = re.compile(r"https?://(?:docs\.google\.com/forms|forms\.gle)/\S+")


def config():
    """data/config/test-links.md: front matter and the sections it names."""
    if not CONFIG.exists():
        sys.exit(f"No {CONFIG}: create it from docs/FORMAT.md")
    text = CONFIG.read_text(encoding="utf-8")
    fm = L.frontmatter(text)
    fm["sections"] = {key: Q.section_text(text, fm.get(key, "")) for key in ("facts", "comment_lesson", "comment_unit", "results")}
    return fm


def lesson_tests(entry):
    """Lesson and unit tests with a form in the base folder of a day entry (profiles.py day / paths)."""
    out = []
    for form in sorted(Path(entry["base_dir"]).glob("*/form.json")):
        test_path = form.parent / "test.json"
        try:
            test = json.loads(test_path.read_text(encoding="utf-8"))
            info = json.loads(form.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if test.get("kind") in KINDS:
            out.append({"kind": test["kind"], "folder": str(form.parent), "test_path": str(test_path), "test": test, "form": info})
    return out


def target(entry):
    if ARTIFACT not in entry["files"]:
        sys.exit(f"No artifact {ARTIFACT} in data/config/storage.md")
    return Path(entry["files"][ARTIFACT])


def links(tests):
    return [t["form"].get(k, "") for t in tests for k in ("responderUri", "editUri")]


def state(entry, tests=None):
    tests = lesson_tests(entry) if tests is None else tests
    if not tests:
        return "none"
    if not entry["exists"]:
        return "no_folder"
    path = target(entry)
    if not path.exists():
        return "missing"
    text = re.sub(r"\s+", "", PC.text_of(path))
    return "current" if all(u and u in text for u in links(tests)) else "outdated"


def fields(t, root, loaded=None):
    """Placeholder values of one test for the texts of test-links.md; loaded: (test, brief) of Q.load."""
    test, b = loaded or Q.load(t["test_path"])[:2]
    qs = Q.questions(test)
    unit = b.get("unit") or [None, ""]
    fm, _ = P.storage()
    rel = lambda p: Path(p).relative_to(root).as_posix() if root and Path(p).is_relative_to(root) else str(p)
    return {"kind": Q.kind_name(t["kind"]), "form_title": t["form"].get("title", ""), "classes": ", ".join(b["classes"]),
            "questions": len(qs), "choice": sum(q["type"] == "choice" for q in qs), "open": sum(q["type"] == "open" for q in qs),
            "max_points": sum(q["points"] for q in qs), "scale_max": Q.scale_max(), "lesson": b["sources"][-1]["lesson"],
            "unit": unit[0] if unit[0] is not None else "", "unit_title": unit[1] or "",
            "lessons": ", ".join(str(s["lesson"]) for s in b["sources"]), "results_file": fm.get("test_results_file", ""),
            "key": rel(Path(t["folder"]) / fm.get("test_key_file", "")), "folder": rel(t["folder"])}


def paragraphs(text):
    return [" ".join(p.split()) for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]


FULL_WIDTH = 9638   # text width of the page in build_task_doc.js (DXA)
PYTHON = re.compile(r"\b(print|input|def|elif|range|len|chr|ord|for|while|if)\b.*:\s*$|\b(print|input|def|elif|range)\(", re.M)
PASCAL = re.compile(r"(?i)\b(begin|end|writeln|readln|var|program)\b|:=")


def facts_table(text, f):
    """The facts section: a markdown table of a row of names and a row of value templates."""
    rows = [[c.strip() for c in ln.strip().strip("|").split("|")] for ln in text.splitlines()
            if ln.strip().startswith("|") and not re.match(r"^\|\s*:?-", ln.strip())]
    if len(rows) < 2:
        return None
    n = len(rows[0])
    first = min(2400, FULL_WIDTH // n * 2) if n > 1 else FULL_WIDTH
    widths = [first] + [(FULL_WIDTH - first) // (n - 1)] * (n - 1) if n > 1 else [first]
    return {"table": [rows[0]] + [[c.format(**f) for c in r] for r in rows[1:]], "widths": widths}


def code_lang(lines):
    text = "\n".join(lines)
    return "pascal" if PASCAL.search(text) else "python" if PYTHON.search(text) else None


def segments(lines):
    """Lines of a question text after its first line: runs of ("text"|"code", [lines]), split at empty lines."""
    out = []
    for line in lines:
        if not line.strip():
            out.append(None)
            continue
        kind = "code" if Q.is_code(line) else "text"
        if out and out[-1] and out[-1][0] == kind:
            out[-1][1].append(line)
        else:
            out.append((kind, [line]))
    return [s for s in out if s]


def answer_blocks(test, b):
    """The answers of a test for the teacher: the summary table first, then each question in a frame (its first
    line as the title; level, points and salt), its text and code, the options with the right one highlighted,
    or the expected answer and the criteria of an open question."""
    t = Q.labels()
    level = {lv: t.get(f"level_{lv}", lv) for lv in Q.LEVELS}
    salt_names = {r[0]: r[1] for r in L.table_rows((L.DATA / "config/test-salt.md").read_text(encoding="utf-8")) if len(r) > 1}
    summary = Q.key_document(test, b)["blocks"][-1]   # heading, total, table and widths of the answer key
    blocks = [summary]
    for s in test["sections"]:
        if s.get("title") and len(test["sections"]) > 1:
            blocks.append({"heading": s["title"]})
        for q in s["questions"]:
            lines = q["text"].strip("\n").split("\n")
            meta = [f"{t.get('key_level', 'level')}: {level[q['level']]}", f"{t.get('key_points', 'points')}: {q['points']}"]
            if q.get("salt"):
                meta.append(f"{t.get('key_salt', 'salt')}: {salt_names.get(q['salt'], q['salt'])}")
            blocks.append({"memo": {"title": f"{q['n']}. {lines[0].strip()}", "lines": [" \u00b7 ".join(meta)]}})
            for kind, part in segments(lines[1:]):
                blocks.append({"code": part, "lang": code_lang(part)} if kind == "code" else {"text": " ".join(x.strip() for x in part)})
            if q["type"] == "choice":
                notes = [f"\u27e6\u2714 {o}\u27e7" if i == q["answer"] else o for i, o in enumerate(q["options"])]
            else:
                notes = [f"{t.get('key_expected', 'expected')}: {q['answer']}", f"{t.get('key_criteria', 'criteria')}: {q['criteria']}"]
            blocks.append({"notes": notes})
    for blk in blocks:   # build_task_doc.js refuses an unknown or empty language
        if "code" in blk and not blk.get("lang"):
            blk.pop("lang", None)
    return blocks


def document(entry, tests, cfg=None, root=None):
    """build_task_doc.js JSON of the links document of a day entry: per test a band in the colour of its kind,
    the facts table, the comment and a frame with the links and files; how to see the results; the answers."""
    cfg = cfg or config()
    day = {"grade": entry["grade"], "classes": ", ".join(entry["classes"]), "lesson": entry["lesson"], "topic": entry["topic"],
           "date": dt.date.fromisoformat(entry["date"]).strftime("%d.%m.%Y"), "slots": ", ".join(map(str, entry["slots"]))}
    blocks, answers = [], []
    results = {}
    for t in tests:
        test, b, _ = Q.load(t["test_path"])
        f = fields(t, root, (test, b))
        color = cfg.get("color_" + t["kind"]) or None
        results = dict(f, form_title=" / ".join(x["form"].get("title", "") for x in tests))
        blocks.append({"heading": f["form_title"], "color": color})
        facts = facts_table(cfg["sections"]["facts"], f)
        if facts:
            blocks.append(facts)
        blocks += [{"text": p} for p in paragraphs(cfg["sections"]["comment_" + t["kind"]].format(**f))]
        blocks.append({"memo": {"title": cfg.get("links_title", ""), "lines": [
            cfg["pupils_link"].format(url=t["form"].get("responderUri", "")), cfg["edit_link"].format(url=t["form"].get("editUri", "")),
            cfg["key_line"].format(key=f["key"]), cfg["folder_line"].format(folder=f["folder"])]}})
        # the answers of the test, each test on a new page at the end
        answers.append({"page_break": True, "heading": cfg.get("answers_title", "").format(**f), "color": color})
        answers += answer_blocks(test, b)
    steps = [re.sub(r"^-\s+", "", ln.strip()).format(**results) for ln in cfg["sections"]["results"].splitlines() if ln.strip().startswith("- ")]
    blocks.append({"heading": cfg.get("results", ""), "color": cfg.get("color_results") or None, "steps": steps})
    blocks += answers
    for blk in blocks:
        if "color" in blk and not blk["color"]:
            blk.pop("color")
    return {"header_lines": [cfg.get("header", "").format(**day), cfg.get("header_date", "").format(**day)],
            "title": cfg.get("title", ""), "intro": cfg.get("lesson_line", "").format(**day), "blocks": blocks}


def write(entry, replace=False, dry=False):
    """Make the document of a day entry when it is missing (an existing one only with replace). Returns (state, action)."""
    if L.TRACK:
        sys.exit("Tracks (ATA_TRACK) keep their tests in the lesson folder: no test links document")
    tests = lesson_tests(entry)
    st = state(entry, tests)
    if st in ("none", "no_folder") or (st != "missing" and not replace):
        return st, "kept" if st == "outdated" else "-"
    if dry:
        return st, "would write"
    path = target(entry)
    path.parent.mkdir(parents=True, exist_ok=True)
    Q.build_doc(document(entry, tests, root=P.find_root()), path)
    return st, "written"


def run(entries, replace=False, dry=False):
    out = []
    for e in entries:
        st, action = write(e, replace, dry)
        if st != "none":
            out.append({"date": e["date"], "folder": Path(e["dir"]).name, "classes": e["classes"], "lesson": e["lesson"],
                        "state": st, "action": action, "file": str(target(e))})
    return out


def main():
    args = [a for a in sys.argv[1:] if a not in ("--replace", "--dry-run")]
    replace, dry = "--replace" in sys.argv, "--dry-run" in sys.argv
    sem = None
    if "--semester" in args:
        i = args.index("--semester")
        if i + 1 == len(args):
            sys.exit(__doc__)
        sem, args = args[i + 1], args[:i] + args[i + 2:]
    if len(args) == 2 and args[0] == "day":
        entries = P.day(args[1])
    elif len(args) == 3 and args[0] == "lesson" and args[2].isdigit():
        entries = P.paths(args[1], int(args[2]), sem)["days"]
    else:
        sys.exit(__doc__)
    rows = run(entries, replace, dry)
    for r in rows:
        hint = "  (a form changed: --replace)" if r["action"] == "kept" else "  (make the pack first)" if r["state"] == "no_folder" else ""
        print(f"{r['date']} {r['folder']:<18} {', '.join(r['classes']):<14} lesson {r['lesson']}: {r['state']:<9} {r['action']}{hint}")
    if not rows:
        print("No lesson or unit tests with a form for these lessons")


if __name__ == "__main__":
    main()
