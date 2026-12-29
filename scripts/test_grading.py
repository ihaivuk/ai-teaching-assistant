#!/usr/bin/env python3
"""Grading of a Google Forms test from its responses: points, proposed grades, report for the teacher.

Usage:
  python3 scripts/test_grading.py prepare <test.json>   # responses.json -> grading.json: choice questions scored,
                                                         # open ones waiting; scores already given are kept
  python3 scripts/test_grading.py open <test.json>      # open answers still without points, grouped by question (JSON)
  python3 scripts/test_grading.py apply <test.json> <scores.json>
        # points for open answers: [{"response": "<responseId>", "n": 2, "score": 1, "reason": "...",
        #                            "ai": "low|medium|high", "ai_reason": "..."}]   (ai fields optional)
  python3 scripts/test_grading.py analyse <test.json>   # timing, AI signs, similar pairs, question statistics (JSON);
                                                         # see scripts/test_analysis.py
  python3 scripts/test_grading.py report <test.json> [--summary <file>]
        # .xlsx next to test.json (storage.md test_results_file): grades, open answers, questions, pairs,
        # and the teacher's short summary (text file, one line per row) when given
  python3 scripts/test_grading.py confirm <test.json> [--class 11-A] [--summary <file>]
        # the teacher confirmed the grades shown: every student (or only of this class: the class of the lesson of the
        # submission, else the one written in the form) gets a confirmation date; registry state -> graded once every
        # student of the test is confirmed; the report is written again, with the summary when given (as in report)
  python3 scripts/test_grading.py exclude <test.json> [<n> ...]
        # the teacher decided not to count these questions (a faulty question): they leave the total and the maximum,
        # the list replaces the previous one (none = count all again); kept by prepare; grades need a new confirmation
  python3 scripts/test_grading.py adjust <test.json> <adjust.json>
        # the teacher's correction of a student's grade on top of the points: [{"response": "<responseId>", "delta": -1,
        #   "reason": "..."}]; delta 0 removes it; the grade stays within the scale; kept by prepare; confirm again

Run again for every class of the parallel: responses -> prepare keeps the points, AI marks and confirmations of
unchanged responses, so only new responses need scoring and confirming.

Order: gforms.py responses -> prepare -> open / apply (Claude proposes, criteria from test.json) -> report
-> the teacher checks -> confirm. Names of students stay in the test folder (iCloud), never in the repository.
Grade: proportional, data/config/grading.md (scale_max, scale_min); no grade while open answers wait.
Every form made since 07.12.2026 asks the class (form.json "fields"; older lesson forms: the name only): it is kept
per student. Family and individual tests show it instead of the lesson of the submission (written outside the lessons,
so no lesson timing is analysed); lesson and unit tests show the lesson, and the analysis takes its class, else the
written one.
An individual test that names its student (test.json "student") has no fields in its form: every response is that
student's, with the class of test.json.
No language-specific literals: labels from data/config/reports.md.
"""
import json
import sys
from datetime import date
from pathlib import Path

import gforms as G
import lessons as L
import quiz as Q
import students as S
import test_analysis as TA
from lib import storage as ST

GRADING_FILE = G.GRADING_FILE
GRADING_CONFIG = L.DATA / "config/grading.md"


def scale():
    fm = L.frontmatter(GRADING_CONFIG.read_text(encoding="utf-8"))
    return {"max": int(fm.get("scale_max", 12)), "min": int(fm.get("scale_min", 1))}


def grade_of(total, maximum, s):
    """Proportional grade, half up, never below the minimum."""
    if maximum <= 0:
        return s["min"]
    return max(s["min"], min(s["max"], int(total * s["max"] / maximum + 0.5)))


def text_answer(answer):
    values = [a.get("value", "") for a in answer.get("textAnswers", {}).get("answers", [])]
    return "; ".join(v for v in values if v).strip()


def read(folder, name):
    path = Path(folder) / name
    if not path.exists():
        sys.exit(f"No {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def prepare(test_path):
    test, b, _ = Q.load(test_path)
    folder = Path(test_path).parent
    form, raw = read(folder, G.FORM_FILE), read(folder, G.RESPONSES_FILE)
    to_n = {qid: n for qid, n in form.get("questions", {}).items()}
    if not to_n:
        sys.exit("form.json has no question map: create the form again with gforms.py create --replace")
    qs = {q["n"]: q for q in Q.questions(test)}
    old, old_confirmed, old_adjust, excluded = {}, {}, {}, []
    if (folder / GRADING_FILE).exists():
        previous = json.loads((folder / GRADING_FILE).read_text(encoding="utf-8"))
        excluded = [n for n in previous.get("excluded", []) if n in qs]
        for s in previous.get("students", []):
            old[s["response"]] = {a["n"]: a for a in s["answers"]}
            old_confirmed[s["response"]] = s.get("confirmed")
            if s.get("adjust"):
                old_adjust[s["response"]] = s["adjust"]
    t = Q.labels()
    fields = form.get("fields", {})   # ids of the name (and class) fields; older forms: every other answer is the name
    student = test.get("student")   # an individual test that names its student: the form has no fields
    if student:
        fields = {"class": None, "name": None}
    students = []
    for r in sorted(raw.get("responses", []), key=lambda r: r.get("lastSubmittedTime", "")):
        by_n, name, cls = {}, "", ""
        for qid, ans in r.get("answers", {}).items():
            if qid in to_n:
                by_n[to_n[qid]] = text_answer(ans)
            elif qid == fields.get("class"):
                cls = " ".join(text_answer(ans).split())
            elif not fields or qid == fields.get("name"):
                name = text_answer(ans)
        answers = []
        for n, q in sorted(qs.items()):
            given = by_n.get(n, "")
            a = {"n": n, "type": q["type"], "points": q["points"], "answer": given, "score": None, "reason": ""}
            if q["type"] == "choice":
                a["score"] = q["points"] if given == q["options"][q["answer"]] else 0
            elif not given:
                a.update(score=0, reason=t.get("res_empty", "empty"))
            else:
                kept = old.get(r["responseId"], {}).get(n)
                if kept and kept.get("answer") == given and kept.get("score") is not None:
                    a.update({k: kept[k] for k in ("score", "reason", "ai", "ai_reason") if k in kept})
            answers.append(a)
        before = old.get(r["responseId"], {})
        unchanged = bool(before) and all(before.get(a["n"], {}).get("answer") == a["answer"] for a in answers)
        if student:
            name, cls = student.get("name", ""), student.get("class", "")
        students.append({"response": r["responseId"], "name": " ".join(name.split()), "submitted": r.get("lastSubmittedTime", ""),
                         "confirmed": old_confirmed.get(r["responseId"]) if unchanged else None, "answers": answers})
        if "class" in fields:
            students[-1]["class"] = cls
        if r["responseId"] in old_adjust:
            students[-1]["adjust"] = old_adjust[r["responseId"]]
    seen = {}
    for s in students:  # sorted by time: an earlier response of the same name is marked as repeated
        key = s["name"].casefold()
        if key in seen:
            seen[key]["repeated"] = True
        seen[key] = s
    out = {"formId": form["formId"], "max": max_points(qs, excluded), "excluded": excluded, "scale": scale(),
           "prepared": date.today().isoformat(), "students": students}
    write(folder, out)
    return out


def max_points(qs, excluded):
    return sum(q["points"] for n, q in qs.items() if n not in excluded)


def total_of(data, student):
    """Points of a student without the questions the teacher decided not to count."""
    skip = set(data.get("excluded", []))
    return sum(a["score"] or 0 for a in student["answers"] if a["n"] not in skip)


def exclude(test_path, numbers):
    test, _, _ = Q.load(test_path)
    qs = {q["n"]: q for q in Q.questions(test)}
    unknown = [n for n in numbers if n not in qs]
    if unknown:
        sys.exit("No such question(s): " + ", ".join(map(str, unknown)))
    data = load_grading(test_path)
    chosen = sorted(set(numbers))
    if chosen != sorted(data.get("excluded", [])):
        for s in data["students"]:  # grades change: confirm again
            s["confirmed"] = None
    data.update(excluded=chosen, max=max_points(qs, chosen))
    write(Path(test_path).parent, data)
    return data


def adjust(test_path, adjust_path):
    """The teacher's +/- correction of grades on top of the points, with a reason."""
    data = load_grading(test_path)
    owner = {s["response"]: s for s in data["students"]}
    items = json.loads(Path(adjust_path).read_text(encoding="utf-8"))
    errors = []
    for item in items:
        if item.get("response") not in owner:
            errors.append(f"no response {item.get('response')}")
        elif not isinstance(item.get("delta"), int) or abs(item["delta"]) >= data["scale"]["max"]:
            errors.append(f"{item.get('response')}: delta must be a small integer")
        elif item["delta"] and not str(item.get("reason", "")).strip():
            errors.append(f"{item.get('response')}: a reason is required")
    if errors:
        sys.exit("Nothing adjusted: " + "; ".join(errors[:5]))
    for item in items:
        s = owner[item["response"]]
        if item["delta"]:
            s["adjust"] = {"delta": item["delta"], "reason": str(item["reason"]).strip()}
        else:
            s.pop("adjust", None)
        s["confirmed"] = None
    write(Path(test_path).parent, data)
    return len(items)


def write(folder, data):
    (Path(folder) / GRADING_FILE).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def load_grading(test_path):
    return read(Path(test_path).parent, GRADING_FILE)


def waiting(test_path):
    """Open answers without points, grouped by question, with what is needed to score them."""
    test, _, _ = Q.load(test_path)
    data = load_grading(test_path)
    qs = {q["n"]: q for q in Q.questions(test)}
    out = []
    for n, q in sorted(qs.items()):
        items = [{"response": s["response"], "answer": a["answer"]} for s in data["students"] for a in s["answers"]
                 if a["n"] == n and a["score"] is None]
        if items:
            out.append({"n": n, "points": q["points"], "text": q["text"], "expected": q["answer"], "criteria": q.get("criteria", ""),
                        "answers": items})
    return out


def apply(test_path, scores_path):
    data = load_grading(test_path)
    index = {(s["response"], a["n"]): a for s in data["students"] for a in s["answers"]}
    owner = {s["response"]: s for s in data["students"]}
    touched = set()
    errors, done = [], 0
    for item in json.loads(Path(scores_path).read_text(encoding="utf-8")):
        a = index.get((item.get("response"), item.get("n")))
        if a is None:
            errors.append(f"no answer {item.get('response')} / {item.get('n')}")
        elif a["type"] != "open":
            errors.append(f"question {a['n']} is scored automatically")
        elif not isinstance(item.get("score"), int) or not 0 <= item["score"] <= a["points"]:
            errors.append(f"{item.get('response')} / {a['n']}: score must be an integer 0..{a['points']}")
        elif item.get("ai") not in (None, *TA.AI_LEVELS):
            errors.append(f"{item.get('response')} / {a['n']}: ai must be one of {', '.join(TA.AI_LEVELS)}")
        else:
            a.update(score=item["score"], reason=str(item.get("reason", "")).strip())
            if item.get("ai"):
                a.update(ai=item["ai"], ai_reason=str(item.get("ai_reason", "")).strip())
            touched.add(item["response"])
            done += 1
    if errors:
        sys.exit("Nothing applied: " + "; ".join(errors[:5]))
    for rid in touched:  # changed points need a new confirmation
        owner[rid]["confirmed"] = None
    write(Path(test_path).parent, data)
    return done


def results(data):
    rows = []
    for s in data["students"]:
        total = total_of(data, s)
        pending = sum(1 for a in s["answers"] if a["score"] is None)
        delta = (s.get("adjust") or {}).get("delta", 0)
        grade = None
        if not pending:
            sc = data["scale"]
            grade = max(sc["min"], min(sc["max"], grade_of(total, data["max"], sc) + delta))
        rows.append({"name": s["name"], "submitted": s["submitted"], "total": total, "pending": pending, "repeated": s.get("repeated", False),
                     "delta": delta, "grade": grade, "student": s})
    return rows


def results_path(test_path):
    name = ST.storage()[0].get("test_results_file", "results.xlsx")
    return Path(test_path).parent / name


def pct(x):
    return "" if x is None else round(x * 100)


def write_xlsx(test, data, out, analysis=None, summary=None):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font
    t = Q.labels()
    lab = lambda k: t.get(k, k)  # noqa: E731
    qs = {q["n"]: q for q in Q.questions(test)}
    by_resp = {s["response"]: s for s in (analysis or {}).get("students", [])}
    wb = Workbook()
    sheets = []
    if summary:
        ws0 = wb.active
        ws0.title = lab("sheet_summary")[:31]
        for line in summary:
            ws0.append([line])
        ws0.column_dimensions["A"].width = 110
        for row in ws0.iter_rows():
            row[0].alignment = Alignment(wrap_text=True, vertical="top")
        ws = wb.create_sheet(lab("sheet_results")[:31])
    else:
        ws = wb.active
        ws.title = lab("sheet_results")[:31]
    sheets.append(ws)
    skip = set(data.get("excluded", []))
    # family and individual tests are written outside the lessons: the class the student wrote; lesson and unit tests:
    # the lesson of the submission (its class in the analysis; the written class when the time fits no lesson)
    by_field = test.get("kind") in Q.NO_LESSON
    head = [lab("res_student"), lab("res_submitted"), lab("class") if by_field else lab("res_session"), lab("res_minutes")] + \
           [f"{n} ({lab('res_excluded')})" if n in skip else str(n) for n in sorted(qs)] + \
           [f"{lab('res_total')} / {data['max']}", lab("res_adjust"), lab("res_grade"), lab("res_ai"), lab("res_flags"),
            lab("res_confirmed"), lab("res_adjust_reason")]
    ws.append(head)
    for r in results(data):
        by_n = {a["n"]: a["score"] for a in r["student"]["answers"]}
        an = by_resp.get(r["student"]["response"], {})
        place = r["student"].get("class", "") if by_field else an.get("session") or ""
        ws.append([r["name"], an.get("submitted") or r["submitted"][:16].replace("T", " "), place,
                   "" if an.get("minutes") is None else an["minutes"]]
                  + [("" if by_n[n] is None else by_n[n]) for n in sorted(qs)]
                  + [r["total"], f"{r['delta']:+d}" if r["delta"] else "", r["grade"] if r["grade"] is not None else lab("res_pending"),
                     lab("ai_" + an["ai"]) if an else "", ", ".join(lab("flag_" + f) for f in an.get("flags", [])),
                     r["student"].get("confirmed") or "", (r["student"].get("adjust") or {}).get("reason", "")])
    ws2 = wb.create_sheet(lab("sheet_open")[:31])
    sheets.append(ws2)
    ws2.append([lab("res_student"), "N", lab("res_question"), lab("res_answer"), lab("key_expected"), lab("key_criteria"),
                lab("res_score"), lab("res_reason"), lab("res_ai"), lab("res_ai_reason")])
    for s in data["students"]:
        for a in s["answers"]:
            if a["type"] == "open":
                q = qs[a["n"]]
                ws2.append([s["name"], a["n"], q["text"], a["answer"], q["answer"], q.get("criteria", ""),
                            "" if a["score"] is None else f"{a['score']} / {a['points']}", a["reason"],
                            lab("ai_" + a["ai"]) if a.get("ai") else "", a.get("ai_reason", "")])
    if analysis:
        ws3 = wb.create_sheet(lab("sheet_questions")[:31])
        sheets.append(ws3)
        ws3.append(["N", lab("q_lesson"), lab("q_type"), lab("key_level"), lab("key_salt"), lab("q_average"), lab("q_full"),
                    lab("q_discrimination"), lab("q_ai_high"), lab("q_options")])
        for q in analysis["questions"]:
            opts = "; ".join(f"{'+' if o['correct'] else ''}{o['option'][:40]}: {o['chosen']}" for o in q.get("options", []))
            ws3.append([q["n"], q["lesson"], q["type"], lab("level_" + q["level"]), q["salt"] or "", pct(q["average"]), pct(q["full"]),
                        "" if q["discrimination"] is None else q["discrimination"], q["ai_high"], opts])
        ws4 = wb.create_sheet(lab("sheet_pairs")[:31])
        sheets.append(ws4)
        ws4.append([lab("pair_a"), lab("pair_b"), lab("pair_score"), lab("pair_shared_wrong"), lab("pair_same_open"),
                    lab("pair_gap"), lab("pair_same_session"), lab("pair_copied")])
        for p in analysis["pairs"]:
            ws4.append([p["a"], p["b"], p["score"], ", ".join(map(str, p["shared_wrong"])), ", ".join(map(str, p["same_open"])),
                        "" if p["gap_minutes"] is None else p["gap_minutes"], "x" if p["same_session"] else "", p["likely_copied"] or ""])
    for sheet in sheets:
        for c in sheet[1]:
            c.font = Font(bold=True)
        for col in sheet.columns:
            width = max(len(str(c.value or "")) for c in col)
            sheet.column_dimensions[col[0].column_letter].width = max(5, min(50, width + 2))
    for row in ws2.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    wb.save(out)


def analyse(test_path):
    test, b, _ = Q.load(test_path)
    return TA.analyse(test, b, load_grading(test_path))


def report(test_path, summary_path=None):
    test, b, _ = Q.load(test_path)
    data = load_grading(test_path)
    out = results_path(test_path)
    summary = Path(summary_path).read_text(encoding="utf-8").splitlines() if summary_path else None
    write_xlsx(test, data, out, TA.analyse(test, b, data), summary)
    rows = results(data)
    grades = [r["grade"] for r in rows if r["grade"] is not None]
    return {"responses": len(rows), "graded": len(grades), "pending": sum(r["pending"] for r in rows),
            "repeated": sum(1 for r in rows if r["repeated"]), "average": round(sum(grades) / len(grades), 1) if grades else None,
            "grades": {g: grades.count(g) for g in sorted(set(grades))}, "max": data["max"], "file": str(out)}


def confirm(test_path, cls=None, summary_path=None):
    """Confirm the grades shown: of every student, or only of the class `cls` (the class of the analysis: the lesson
    of the submission, else the one written in the form). The registry goes to graded once every student is confirmed.
    The report is written again, with the teacher's summary when given (else it has no summary sheet)."""
    test, b, _ = Q.load(test_path)
    data = load_grading(test_path)
    chosen = None
    if cls:
        want = S.norm_class(cls)
        of = {p["response"]: S.norm_class(p["class"] or "") for p in TA.analyse(test, b, data)["students"]}
        chosen = {rid for rid, c in of.items() if c == want}
        if not chosen:
            found = sorted({c for c in of.values() if c})
            sys.exit(f"No responses of class {want} (classes in this test: {', '.join(found) or 'none'})")
    pending = sum(r["pending"] for r in results(data) if chosen is None or r["student"]["response"] in chosen)
    if pending:
        sys.exit(f"{pending} open answer(s) still without points: apply them first")
    today = date.today().isoformat()
    newly = 0
    for s in data["students"]:
        if not s.get("confirmed") and (chosen is None or s["response"] in chosen):
            s["confirmed"] = today
            newly += 1
    write(Path(test_path).parent, data)
    summary = Path(summary_path).read_text(encoding="utf-8").splitlines() if summary_path else None
    write_xlsx(test, data, results_path(test_path), TA.analyse(test, b, data), summary)
    if all(s.get("confirmed") for s in data["students"]):
        G.set_registry_state(b, "state_graded")
    return newly


def unconfirmed(test_path):
    return sum(1 for s in load_grading(test_path)["students"] if not s.get("confirmed"))


def options(rest, names):
    """['--class', '9-A', '--summary', 'f'] -> {'--class': '9-A', '--summary': 'f'}; None if malformed."""
    if len(rest) % 2:
        return None
    out = dict(zip(rest[::2], rest[1::2]))
    return out if len(out) == len(rest) // 2 and set(out) <= set(names) else None


def main():
    args = sys.argv[1:]
    if len(args) == 2 and args[0] == "prepare":
        data = prepare(args[1])
        pending = sum(1 for s in data["students"] for a in s["answers"] if a["score"] is None)
        print(f"{len(data['students'])} response(s); {pending} open answer(s) to score; max {data['max']}")
    elif len(args) == 2 and args[0] == "open":
        print(json.dumps(waiting(args[1]), ensure_ascii=False, indent=1))
    elif len(args) == 3 and args[0] == "apply":
        print(f"{apply(args[1], args[2])} score(s) applied")
    elif len(args) == 2 and args[0] == "analyse":
        a = analyse(args[1])
        a.pop("config", None)
        print(json.dumps(a, ensure_ascii=False, indent=1))
    elif len(args) in (2, 4) and args[0] == "report" and args[2:3] in ([], ["--summary"]):
        r = report(args[1], args[3] if len(args) == 4 else None)
        print(f"{r['responses']} response(s), {r['graded']} graded, {r['pending']} open answer(s) waiting, {r['repeated']} repeated; "
              f"average {r['average']}; grades {r['grades']}\n-> {r['file']}")
    elif len(args) in (2, 4, 6) and args[0] == "confirm" and options(args[2:], ("--class", "--summary")) is not None:
        opts = options(args[2:], ("--class", "--summary"))
        n = confirm(args[1], opts.get("--class"), opts.get("--summary"))
        left = unconfirmed(args[1])
        print(f"{n} student(s) confirmed; " + (f"{left} still to confirm, registry unchanged" if left else "registry updated"))
    elif len(args) == 3 and args[0] == "adjust":
        print(f"{adjust(args[1], args[2])} adjustment(s) applied; grades need confirming again")
    elif len(args) >= 2 and args[0] == "exclude" and all(x.isdigit() for x in args[2:]):
        data = exclude(args[1], [int(x) for x in args[2:]])
        print(f"not counted: {', '.join(map(str, data['excluded'])) or 'none'}; max {data['max']}; grades need confirming again")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
