#!/usr/bin/env python3
"""Tests for pupils (Google Forms quizzes): brief for writing, check of the written test, answer key.

Usage:
  python3 scripts/quiz.py brief <class|grade> lesson <N> [--json]
  python3 scripts/quiz.py brief <class|grade> unit <N> [--json]
      what the test must be: sources (lesson.md of the lesson or of every lesson of the
      plan unit), counts from the profile (test_* fields), points, the AI salt plan
      (question numbers and techniques, random but reproducible), where to save it
  python3 scripts/quiz.py check <test.json>
      the written test against its brief and the rules; exit code 1 on errors
  python3 scripts/quiz.py key <test.json>
      the answer key for the teacher (.docx next to test.json, name from storage.md test_key_file)
Tests live with the lesson material (storage.md tests_dir): test/ of the lesson, or
test-unit-N/ in the folder of the last lesson of the unit.

test.json: {"grade", "kind": "lesson"|"unit", "number": N, "title", "sections": [{"title", "questions": [
  {"n", "lesson", "type": "choice"|"open", "level": "easy"|"medium"|"hard", "text",
   "options": [...], "answer": <option index> | "<expected short sentence>",
   "criteria": "<open: what must be in the answer>", "points", "salt": null|"<technique>"}]}]}
No language-specific literals: labels come from data/config/reports.md, techniques
from data/config/test-salt.md.
"""
import json
import random
import re
import subprocess
import sys
from pathlib import Path

import lessons as L
import pack_check as PC
import profiles as P

LEVELS = ("easy", "medium", "hard")
TRAP_MARK = re.compile(r"\[[^\]]{3,}\]")
# questions and options are shuffled in the form: a leading "1.", "2)", "No 3", "a)" in them means nothing to pupils
NUMBERED = re.compile(r"^\s*(?:\u2116\s*\d+|\d+\s*[.)]|\(\d+\))(?:\s|$)")
LETTERED = re.compile(r"^\s*\(?[^\W\d_]\)(?:\s|$)")


def labels():
    return {r[0]: r[1] for r in L.table_rows((L.DATA / "config/reports.md").read_text(encoding="utf-8")) if len(r) > 1}


def params(settings):
    """Test parameters of a class with numbers and flags parsed."""
    t = settings["test"]
    out = {k: int(v) for k, v in t.items() if isinstance(v, str) and v.isdigit()}
    out.update({k: v == "true" for k, v in t.items() if v in ("true", "false")})
    out["ai_salt"] = t.get("ai_salt") or []
    return out


def brief(who, kind, number, sem=None):
    """Everything the writer of a test needs to know."""
    sem = L.pick_semester(sem)
    pfm, topics = P.locate(who, sem)
    settings = P.resolve(who)
    p = params(settings)
    if kind == "lesson":
        lessons = [number] if number in topics else []
        unit = topics[number][0] if lessons else None
        total = p["questions_lesson"]
    else:
        lessons = sorted(k for k, v in topics.items() if v[0] and v[0][0] == number)
        unit = topics[lessons[0]][0] if lessons else None
        total = p["questions_per_lesson"] * len(lessons)
    if not lessons:
        sys.exit(f"No {kind} {number} in the plan of grade {pfm['grade']} ({sem})")
    layout = P.Layout(sem)
    fm, artifacts = P.storage()
    test_id = f"{kind}-{number:02d}" if kind == "lesson" else f"{kind}-{number}"
    # next to the lesson material: test/ of the lesson, or test-unit-N/ of the last lesson of the unit
    test_name = "test" if kind == "lesson" else f"test-unit-{number}"
    separate = layout.separate_dir(pfm, lessons[-1])  # a parallel kept apart: the test goes into its lesson folder
    folder = separate / test_name if separate else layout.root / fm["tests_dir"].format(
        semester=sem, grade=f"{int(pfm['grade']):02d}", lesson=f"{lessons[-1]:02d}", test=test_name)
    sources = []
    for k in lessons:
        base = layout.base(pfm, topics, k)
        sources.append({"lesson": k, "topic": L.real_topic(pfm, topics, k)[0] or topics[k][1], "lesson_md": base["base_files"]["lesson"],
                        "exists": Path(base["base_files"]["lesson"]).exists(),
                        "questions": p["questions_per_lesson"] if kind == "unit" else total})
    choice = round(total * p["choice_share"] / 100)
    rng = random.Random(f"{sem}/{pfm['grade']}/{test_id}")
    salted = sorted(rng.sample(range(1, total + 1), round(total * p["ai_salt_share"] / 100))) if p["ai_salt"] else []
    return {"id": test_id, "semester": sem, "grade": int(pfm["grade"]), "classes": pfm["classes"], "kind": kind, "number": number,
            "unit": list(unit) if unit else None, "sources": sources, "params": p,
            "counts": {"total": total, "choice": choice, "open": total - choice, "hard": round(total * p["hard_share"] / 100)},
            "points": {"choice": p["points_choice"], "open": p["points_open"]},
            "salt_plan": [{"n": n, "salt": rng.choice(p["ai_salt"])} for n in salted],
            "rules": settings["rules"].get("gforms_test", []) + settings["rules"].get("general", []),
            "dir": str(folder), "files": {"test": str(folder / "test.json"), "key": str(folder / fm.get("test_key_file", "key.docx"))}}


def questions(test):
    return [q for s in test.get("sections", []) for q in s.get("questions", [])]


def check(test, b, settings):
    """Problems of a written test; [] if it matches the brief and the rules."""
    errors = []
    qs = questions(test)
    c = b["counts"]
    if [q.get("n") for q in qs] != list(range(1, len(qs) + 1)):
        errors.append("questions must be numbered 1, 2, 3, ... across sections")
    if len(qs) != c["total"]:
        errors.append(f"{len(qs)} questions, the brief asks for {c['total']}")
    kinds = [q.get("type") for q in qs]
    if kinds.count("choice") != c["choice"] or kinds.count("open") != c["open"]:
        errors.append(f"{kinds.count('choice')} choice / {kinds.count('open')} open, the brief asks for {c['choice']} / {c['open']}")
    hard = sum(q.get("level") == "hard" for q in qs)
    if abs(hard - c["hard"]) > 1:
        errors.append(f"{hard} hard questions, the brief asks for about {c['hard']}")
    if b["kind"] == "unit":
        for src in b["sources"]:
            got = sum(q.get("lesson") == src["lesson"] for q in qs)
            if got != src["questions"]:
                errors.append(f"lesson {src['lesson']}: {got} questions, the brief asks for {src['questions']}")
    plan = {s["n"]: s["salt"] for s in b["salt_plan"]}
    for q in qs:
        n = q.get("n")
        where = f"question {n}"
        if q.get("type") not in ("choice", "open"):
            errors.append(f"{where}: type must be choice or open")
        if q.get("level") not in LEVELS:
            errors.append(f"{where}: level must be easy, medium or hard")
        if not str(q.get("text", "")).strip():
            errors.append(f"{where}: no text")
        if NUMBERED.match(str(q.get("text", ""))):
            errors.append(f"{where}: the text starts with a number (questions are shuffled in the form, none is numbered)")
        if q.get("type") == "choice":
            opts = q.get("options") or []
            if len(opts) != b["params"]["choice_options"]:
                errors.append(f"{where}: {len(opts)} options, must be {b['params']['choice_options']}")
            if len({re.sub(r'\s+', ' ', str(o)).strip().lower() for o in opts}) != len(opts) or not all(str(o).strip() for o in opts):
                errors.append(f"{where}: options must be different and not empty")
            if any(NUMBERED.match(str(o)) or LETTERED.match(str(o)) for o in opts):
                errors.append(f"{where}: options start with a number or letter (they are shuffled in the form)")
            if not (isinstance(q.get("answer"), int) and 0 <= q["answer"] < len(opts)):
                errors.append(f"{where}: answer must be the index of the correct option")
            if q.get("points") != b["points"]["choice"]:
                errors.append(f"{where}: points must be {b['points']['choice']}")
        elif q.get("type") == "open":
            if not str(q.get("answer", "")).strip() or not str(q.get("criteria", "")).strip():
                errors.append(f"{where}: open questions need the expected answer and criteria")
            if q.get("points") != b["points"]["open"]:
                errors.append(f"{where}: points must be {b['points']['open']}")
        if q.get("salt") != plan.get(n):
            errors.append(f"{where}: salt must be {plan.get(n)} (got {q.get('salt')})")
        if q.get("salt") == "marked_trap" and not TRAP_MARK.search(str(q.get("text", ""))):
            errors.append(f"{where}: marked_trap needs a [bracketed] insert in the text")
    pupil_text = " ".join([test.get("title", "")] + [s.get("title", "") for s in test.get("sections", [])]
                          + [str(q.get("text", "")) for q in qs] + [str(o) for q in qs for o in q.get("options") or []])
    if PC.SECTION_SIGN in pupil_text:
        errors.append("textbook references (paragraph sign) in the test")
    found = PC.class_and_date_mentions(pupil_text)
    if found:
        errors.append("class names or dates in the test: " + ", ".join(found))
    classroom_fm = L.frontmatter(L.CLASSROOM.read_text(encoding="utf-8"))
    programs = PC.program_problems(pupil_text, classroom_fm, settings)
    if programs:
        errors.append("programs not in the classroom: " + ", ".join(programs))
    return errors


def key_document(test, b):
    """build_task_doc.js JSON of the answer key. Options are shuffled in the form, so the key names them by text."""
    t = labels()
    level = {lv: t.get(f"level_{lv}", lv) for lv in LEVELS}
    salt_names = {r[0]: r[1] for r in L.table_rows((L.DATA / "config/test-salt.md").read_text(encoding="utf-8")) if len(r) > 1}
    short = lambda text: text if len(text) <= 60 else text[:57] + "..."
    blocks = []
    summary = [["N", t.get("key_correct", "answer"), t.get("key_points", "points"), t.get("key_level", "level"), t.get("key_salt", "salt")]]
    for s in test["sections"]:
        if s.get("title"):
            blocks.append({"heading": s["title"]})
        for q in s["questions"]:
            if q["type"] == "choice":
                notes = [o + ("  \u2714" if i == q["answer"] else "") for i, o in enumerate(q["options"])]
                right = q["options"][q["answer"]]
            else:
                notes = [f"{t.get('key_expected', 'expected')}: {q['answer']}", f"{t.get('key_criteria', 'criteria')}: {q['criteria']}"]
                right = q["answer"]
            salt = salt_names.get(q.get("salt"), q.get("salt")) if q.get("salt") else ""
            if salt:
                notes.append(f"{t.get('key_salt', 'salt')}: {salt}")
            blocks.append({"text": f"{q['n']}. {q['text']}", "notes": notes})
            summary.append([str(q["n"]), short(str(right)), str(q["points"]), level[q["level"]], salt])
    total = sum(q["points"] for q in questions(test))
    blocks.append({"heading": t.get("key_summary", "summary"), "text": f"{t.get('key_total', 'total')}: {total}",
                   "table": summary, "widths": [600, 4438, 900, 1500, 2200]})
    kind = t.get(f"kind_{b['kind']}", b["kind"])
    return {"header_lines": [f"{b['grade']} {t.get('grade_word', '')}".strip(), kind], "title": f"{t.get('key_title', 'key')}: {test['title']}", "blocks": blocks}


def build_key(test, b, out):
    import os
    import tempfile
    script = Path(__file__).resolve().parent.parent / "skills/lesson-core/scripts/build_task_doc.js"
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
        json.dump(key_document(test, b), f, ensure_ascii=False)
    npm_root = subprocess.run(["npm", "root", "-g"], capture_output=True, text=True).stdout.strip()
    r = subprocess.run(["node", str(script), f.name, str(out)], capture_output=True, text=True,
                       env=dict(os.environ, NODE_PATH=npm_root))
    Path(f.name).unlink()
    if r.returncode != 0:
        sys.exit("build_task_doc.js failed: " + r.stderr.strip()[-300:])
    return out


def load(path):
    test = json.loads(Path(path).read_text(encoding="utf-8"))
    who = str(test["grade"])
    return test, brief(who, test["kind"], int(test["number"])), P.resolve(who)


def main():
    argv = sys.argv[1:]
    as_json = "--json" in argv
    args = [a for a in argv if a != "--json"]
    if len(args) == 4 and args[0] == "brief" and args[2] in ("lesson", "unit") and args[3].isdigit():
        b = brief(args[1], args[2], int(args[3]))
        if as_json:
            print(json.dumps(b, ensure_ascii=False, indent=1))
            return
        c = b["counts"]
        print(f"{b['id']} grade {b['grade']} ({', '.join(b['classes'])}): {c['total']} questions, {c['choice']} choice, "
              f"{c['open']} open, about {c['hard']} hard; points {b['points']['choice']}/{b['points']['open']}")
        for s in b["sources"]:
            print(f"  lesson {s['lesson']}: {s['questions']} q, {'ok' if s['exists'] else 'NO lesson.md'}  {s['topic'][:60]}")
        print("  salt: " + (", ".join(f"{s['n']}:{s['salt']}" for s in b["salt_plan"]) or "none"))
        print("  save to " + b["files"]["test"])
    elif len(args) == 2 and args[0] == "check":
        test, b, settings = load(args[1])
        errors = check(test, b, settings)
        for e in errors:
            print("ERROR", e)
        print(f"{len(errors)} error(s)")
        sys.exit(1 if errors else 0)
    elif len(args) == 2 and args[0] == "key":
        test, b, settings = load(args[1])
        errors = check(test, b, settings)
        if errors:
            sys.exit("Fix the test first (quiz.py check)")
        print("Wrote", build_key(test, b, Path(b["files"]["key"])))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
