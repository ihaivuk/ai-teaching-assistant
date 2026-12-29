#!/usr/bin/env python3
"""Runs of the skill test prompts (evals): which case was run, on which version of the skill, with what result.

Usage:
  python3 scripts/eval_runs.py status [<skill>] [--json]    # every case: its last run, and what has to be run again
  python3 scripts/eval_runs.py record <skill>/<case> pass [--where code|cowork|eval] [--place public|private] [--model M] [--note "..."] [--date D]
  python3 scripts/eval_runs.py record <skill>/<case> fail <grader> [<grader> ...] [the same options]

A case: skills/<skill>/evals/<case>/ (public) or data/evals/<skill>/<case>/ (the teacher's real environment). A run is
a row in data/evals/RUNS.md of the private data repository, for public cases too: a note may be about real classes.
The version of the skill is read from its SKILL.md at the time of the record; <grader> is the name of the file in graders/
without .md, or its number (02). --where: Claude Code (default), Cowork or 'claude plugin eval'.
--place: only when both places have a case with this name.

State of a case: never - no recorded run; stale - the skill has another version since the last run;
failed - the last run did not pass a grader; ok. Skills without a case are listed at the end.
Runs are only recorded here: the prompt itself is run in Claude, and its answer is compared with graders/ by the reader.
"""
import json
import re
import sys
import datetime as dt

import lessons as L
from lib import markdown as MD

SKILLS = L.REPO / "skills"
PRIVATE = L.REPO / "data" / "evals"   # the real data/, never ATA_DATA
RUNS = PRIVATE / "RUNS.md"
COLUMNS = ["date", "skill", "version", "case", "place", "where", "model", "result", "failed", "note"]
WHERE = ("code", "cowork", "eval")
HEAD = """---
columns: [{columns}]
updated: {today}
---

# Runs of the skill test prompts

Written by `scripts/eval_runs.py record`; one row per run, newest last. No student names.

| {header} |
|{rule}|
"""


def cases():
    """[{skill, case, place, dir}] of both places, by skill and case."""
    found = [{"skill": p.parent.parent.name, "case": p.name, "place": "public", "dir": p} for p in SKILLS.glob("*/evals/*") if p.is_dir()]
    found += [{"skill": p.parent.name, "case": p.name, "place": "private", "dir": p} for p in PRIVATE.glob("*/*") if p.is_dir()]
    return sorted(found, key=lambda c: (c["skill"], c["case"]))


def version(skill):
    m = re.search(r"^version:\s*[\"']?([\d.]+)", (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8"), re.M)
    return m[1] if m else ""


def graders(case):
    return sorted(p.stem for p in (case["dir"] / "graders").glob("*.md"))


def runs():
    if not RUNS.exists():
        return []
    return [dict(zip(COLUMNS, row)) for row in MD.table(RUNS.read_text(encoding="utf-8"))[1]]


def problems(rows):
    """What is wrong with the rows of RUNS.md. A removed case or skill is not a problem: history stays."""
    out = []
    for n, r in enumerate(rows, 1):
        try:
            dt.date.fromisoformat(r["date"])
        except ValueError:
            out.append(f"row {n}: date '{r['date']}'")
        if len(r) != len(COLUMNS):
            out.append(f"row {n}: {len(r)} cells, expected {len(COLUMNS)}")
            continue
        if not re.fullmatch(r"\d+\.\d+\.\d+", r["version"]):
            out.append(f"row {n}: version '{r['version']}'")
        if r["place"] not in ("public", "private") or r["where"] not in WHERE or r["result"] not in ("pass", "fail"):
            out.append(f"row {n}: place, where or result")
        if (r["result"] == "fail") != bool(r["failed"].strip("-")):
            out.append(f"row {n}: failed graders are named for a failed run only")
    return out


def status(skill=None):
    last = {(r["skill"], r["case"], r["place"]): r for r in runs()}
    rows = []
    for c in cases():
        if skill and c["skill"] != skill:
            continue
        run, now = last.get((c["skill"], c["case"], c["place"])), version(c["skill"])
        state = "never" if not run else "stale" if run["version"] != now else "failed" if run["result"] == "fail" else "ok"
        rows.append({"skill": c["skill"], "case": c["case"], "place": c["place"], "version": now, "state": state, "last": run})
    with_cases = {c["skill"] for c in cases()}
    without = sorted(p.parent.name for p in SKILLS.glob("*/SKILL.md") if p.parent.name not in with_cases)
    return {"cases": rows, "without_cases": without if not skill else [s for s in without if s == skill]}


def text(st):
    lines = []
    for r in st["cases"]:
        run = r["last"]
        seen = f"{run['date']} {run['version']} {run['result']}" + (f" ({run['failed']})" if run["result"] == "fail" else "") if run else "-"
        lines.append(f"{r['state']:<7} {r['skill']}/{r['case']}  [{r['place']}]  now {r['version']}, last run {seen}")
    count = {s: sum(r["state"] == s for r in st["cases"]) for s in ("ok", "failed", "stale", "never")}
    lines.append(", ".join(f"{s} {n}" for s, n in count.items()))
    if st["without_cases"]:
        lines.append("skills without a case: " + ", ".join(st["without_cases"]))
    return "\n".join(lines)


def cell(value):
    return re.sub(r"\s+", " ", str(value or "-")).replace("|", "/").strip() or "-"


def record(name, result, failed=(), where="code", model="", note="", date=None, place=None):
    """Append a run to RUNS.md; returns the row."""
    skill, _, case = name.partition("/")
    hits = [c for c in cases() if (c["skill"], c["case"]) == (skill, case) and place in (None, c["place"])]
    if not hits:
        raise SystemExit(f"error: no {place + ' ' if place else ''}case {name}; cases of the skill: " + (", ".join(c["case"] for c in cases() if c["skill"] == skill) or "none"))
    if len(hits) > 1:
        raise SystemExit(f"error: {name} is both a public and a private case: add --place public or --place private")
    if result not in ("pass", "fail"):
        raise SystemExit(f"error: the result is pass or fail, not '{result}'")
    if where not in WHERE:
        raise SystemExit(f"error: --where is one of {', '.join(WHERE)}")
    if (result == "fail") != bool(failed):
        raise SystemExit("error: name the graders that did not pass after 'fail', and none after 'pass'")
    known, names = graders(hits[0]), []
    for f in failed:
        match = [g for g in known if g == f or g.split("-")[0] == f]
        if len(match) != 1:
            raise SystemExit(f"error: no grader '{f}' in {name}: {', '.join(known)}")
        names.append(match[0])
    today = dt.date.today().isoformat()
    try:
        day = dt.date.fromisoformat(date).isoformat() if date else today
    except ValueError:
        raise SystemExit(f"error: --date {date} is not YYYY-MM-DD")
    if not PRIVATE.parent.is_dir():
        raise SystemExit("error: no data repository in data/: runs are kept there")
    row = dict(zip(COLUMNS, [day, skill, version(skill), case, hits[0]["place"], where, cell(model), result, cell(", ".join(names)), cell(note)]))
    if RUNS.exists():
        old = re.sub(r"^updated: .*$", f"updated: {today}", RUNS.read_text(encoding="utf-8"), count=1, flags=re.M)
    else:
        old = HEAD.format(columns=", ".join(COLUMNS), today=today, header=" | ".join(COLUMNS), rule="|".join([" --- "] * len(COLUMNS)))
        RUNS.parent.mkdir(exist_ok=True)
    RUNS.write_text(old.rstrip("\n") + "\n| " + " | ".join(row.values()) + " |\n", encoding="utf-8")
    return row


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    options = {}
    for key in ("--where", "--place", "--model", "--note", "--date"):
        if key in args:
            i = args.index(key)
            if i + 1 >= len(args):
                raise SystemExit(f"error: {key} needs a value")
            options[key[2:]] = args[i + 1]
            del args[i:i + 2]
    as_json = "--json" in args
    args = [a for a in args if a != "--json"]
    if args[:1] == ["status"] and len(args) <= 2 and not options:
        if len(args) == 2 and not (SKILLS / args[1] / "SKILL.md").exists():
            raise SystemExit(f"error: no skill {args[1]}")
        st = status(*args[1:])
        print(json.dumps(st, ensure_ascii=False, indent=1) if as_json else text(st))
        return 0
    if args[:1] == ["record"] and len(args) >= 3 and not as_json and not any(a.startswith("--") for a in args):
        row = record(args[1], args[2], args[3:], **options)
        print("recorded: " + " | ".join(row.values()))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
