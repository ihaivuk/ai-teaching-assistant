#!/usr/bin/env python3
"""Close a semester for a class: thematic and semester grades in the journal table and in Mriia (skill mriia-semester-grades).

Usage:
  python3 scripts/semester_grades.py calc <source.json> [--want "Surname Name=7"]... [--set CELL=VALUE]...
                                     [--today YYYY-MM-DD] [--out calc.json] [--json]
      grades the class sheet lacks. Thematic: the mean of the current grades of the theme, a half up (journal_fill.py
      thematic-calc); no current grades in the theme - the mean of the student's other thematic grades, rounded DOWN.
      Semester: the mean of the thematic grades, a half up. No thematic grade at all - nothing, the teacher sets it.
      Filled cells stay. Only a decision of the teacher changes them:
        --want  the semester grade must come out as N: the thematic grades are moved as little as possible to give it
        --set   this very value in this cell (a current, thematic or semester grade)
      The semester grade of a student whose thematic grades change is counted again.
      write - empty cells, change - filled ones (with the old value). Exit code 2 if something blocks the class.
  python3 scripts/semester_grades.py check-table <calc.json> <source-after.json>
      after writing the table: before + write + change, nothing else; exit code 3 on any difference.
  python3 scripts/semester_grades.py plan <source.json> <grades.json> [--date YYYY-MM-DD] [--today D] [--out plan.json] [--json]
      semester grades -> Mriia: the columns to add (semester grade, then the empty adjusted one) and the grades.
      --date: the lesson of the column, agreed with the teacher; without it the last lesson of the table is proposed.
      Exit code 2: nothing may be written.
  python3 scripts/semester_grades.py replace <plan.json> CELL [CELL ...] [--out plan.json]
      conflicts "other_score" of any plan (journal_fill.py plan, with or without --thematic, or plan above) which the teacher
      decided to replace in Mriia, by the cell of the table: they move to the grades to enter, with the old score.
  python3 scripts/semester_grades.py merge <plan.json> <plan.json>... --out all.json
      plans of one class built from the same grades page -> one plan for one check after writing (journal_fill.py verify).
  python3 scripts/semester_grades.py steps <plan.json> [--json]
      order of typing: per column, runs of students in neighbouring rows of the page (arrow down saves a grade and opens the
      next row), the cross closes the last one; replacements apart. A column that is not created yet is an error.

source.json: journal_fill.py source; grades.json: skills/mriia-journal-fill/scripts/collect.js. They hold names and
grades: keep all files in the scratchpad. No language-specific literals: words come from data/config.
"""
import copy
import json
import re
import sys
from datetime import date
from fractions import Fraction
from pathlib import Path

import journal_fill as J
import lessons as L


def half_up(values):
    mean = Fraction(sum(values), len(values))
    return (2 * mean.numerator + mean.denominator) // (2 * mean.denominator)


def down(values):
    return sum(values) // len(values)


def adjust(values, target, loose=(), low=1, high=12):
    """The thematic grades moved by the fewest points so that their mean rounds to target. Each step moves the lowest grade
    up or the highest one down, so the grades get closer to each other; among equal ones first a grade without current
    grades behind it (loose: their indices), then the latest."""
    out = list(values)
    while half_up(out) != target:
        up = half_up(out) < target
        free = [i for i, v in enumerate(out) if (v < high if up else v > low)]
        if not free:
            return None
        i = min(free, key=lambda k: (out[k] if up else -out[k], k not in loose, -k))
        out[i] += 1 if up else -1
    return out


# ---------- the table ----------

def split_option(text, name):
    left, sep, value = str(text).rpartition("=")
    if not sep or not left.strip() or not value.strip().isdigit():
        raise SystemExit(f"error: {name} must look like X=7 (got '{text}')")
    return left.strip(), int(value)


def find_student(source, name):
    want = J.name_tokens(name)
    hit = [s for s in source["students"] if want and J.name_tokens(s["name"])[:len(want)] == want]
    if len(hit) != 1:
        raise SystemExit(f"error: {len(hit)} students for '{name}' on the sheet {source['sheet']}")
    if hit[0]["family"]:
        raise SystemExit(f"error: '{name}' is family form: no grades")
    return hit[0]


def put(source, cell, value, fmt):
    """A decision of the teacher for one cell, applied to a copy of the source. Returns the kind of the cell."""
    m = re.fullmatch(r"([A-Z]+)(\d+)", cell)
    if not fmt["grade_min"] <= value <= fmt["grade_max"]:
        raise SystemExit(f"error: {cell}={value}: a grade is {fmt['grade_min']}..{fmt['grade_max']}")
    student = next((s for s in source["students"] if m and s["row"] == int(m[2])), None)
    if student is None or student["family"]:
        raise SystemExit(f"error: {cell} is not a grade cell of a student")
    mark = {"kind": "grade", "value": str(value), "cell": cell}
    if m[1] == source.get("semester_col"):
        student["semester"] = mark
        return student, None, "semester"
    day = next((d for d in source["dates"] if d["col"] == m[1]), None)
    if day is None:
        raise SystemExit(f"error: {cell}: the column has no lesson date")
    had = source["filled"].get(cell)
    if had is not None and not (had.isdigit() and fmt["grade_min"] <= int(had) <= fmt["grade_max"]):
        raise SystemExit(f"error: {cell} holds '{had}', not a grade: the teacher changes it by hand")
    student["thematic" if day["thematic"] else "values"][day["date"]] = mark
    source["filled"][cell] = str(value)
    return student, day["date"], "thematic" if day["thematic"] else "current"


def semester_cells(source):
    return {s["semester"]["cell"]: s["semester"]["value"] for s in source["students"] if s.get("semester")}


def calc(source, today, wants=(), sets=(), fmt=None):
    """wants: [(student name, semester grade)], sets: [(cell, grade)] - decisions of the teacher."""
    fmt = fmt or J.load_format()
    if "filled" not in source or "semester_col" not in source:
        raise SystemExit("error: the source has no semester_col: build it again with this version of journal_fill.py")
    out = {"class": source["class"], "sheet": source["sheet"], "mode": "semester_calc", "today": today, "errors": list(source["errors"]),
           "write": [], "change": [], "teacher": [], "kept_by_hand": [], "later": [], "students": [],
           "semester_col": source["semester_col"], "invalid": source["invalid"],
           "before": {"filled": source["filled"], "semester": semester_cells(source)}}
    m = re.match(r"^(\d+)", source["class"])
    if m and int(m[1]) in fmt.get("grades_off_parallels", []):
        out["errors"].append("no grades in this parallel (grades_off_parallels)")
    src = copy.deepcopy(source)
    chosen, touched = {}, set()  # cell -> where, students whose semester grade is counted again
    fixed = set()                # semester cells set by the teacher
    for cell, value in sets:
        student, day, kind = put(src, cell, value, fmt)
        chosen[cell] = {"date": day, "name": student["name"], "cell": cell, "kind": kind, "value": value, "why": "teacher"}
        (fixed.add if kind == "semester" else touched.add)(student["row"])
    goal = {find_student(src, name)["row"]: n for name, n in wants}
    for row, n in goal.items():
        if not fmt["grade_min"] <= n <= fmt["grade_max"]:
            out["errors"].append(f"semester grade {n} is out of range")
    cols = sorted((d["date"], d["col"]) for d in src["dates"] if d["thematic"])
    out["later"] = [d for d, _ in cols if d > today]
    if not cols:
        out["errors"].append("no thematic columns on the sheet")
    tc = J.thematic_calc(src, today)
    out["errors"] += [e for e in tc["errors"] if e not in out["errors"]]
    out["ok"] = not out["errors"]
    if not out["ok"]:
        return out
    counted = {w["cell"]: w for w in tc["write"]}
    for s in src["students"]:
        if s["family"]:
            continue
        row, marks, prev = s["row"], [], ""
        for d, col in cols:
            start, prev = prev, d
            cell = f"{col}{row}"
            own, w = s["thematic"].get(d), counted.get(cell)
            cur = [int(v["value"]) for day, v in sorted(s["values"].items()) if start < day <= d and v["kind"] == "grade"]
            if own:
                value, why = int(own["value"]), chosen.get(cell, {}).get("why", "table")
            elif w:
                value, why = w["value"], "mean"
            else:
                # a filled cell that is not a grade (a note, an absence) is never written over
                value, why = None, "later" if d > today else "not_a_grade" if cell in src["filled"] else "empty"
            marks.append({"date": d, "cell": cell, "value": value, "why": why, "grades": cur})
        have = [t["value"] for t in marks if t["value"] is not None]
        gaps = [t for t in marks if t["why"] == "empty"]
        if have:
            for t in gaps:
                t.update(value=down(have), why="mean_of_others")
        line = {"row": row, "name": s["name"], "thematic": marks, "semester": None}
        out["students"].append(line)
        if row in goal and not out["later"]:
            free = [t for t in marks if t["why"] != "not_a_grade"]
            new = adjust([t["value"] if t["value"] is not None else goal[row] for t in free], goal[row],
                         [i for i, t in enumerate(free) if not t["grades"]], fmt["grade_min"], fmt["grade_max"]) if free else None
            if new is None:
                raise SystemExit(f"error: {s['name']}: no thematic grades give {goal[row]}")
            for t, v in zip(free, new):
                if t["value"] != v:
                    t.update(was=t["value"], value=v, why="want")
            touched.add(row)
        for t in marks:
            if t["value"] is not None and source["filled"].get(t["cell"]) != str(t["value"]):
                chosen[t["cell"]] = {"date": t["date"], "name": s["name"], "cell": t["cell"], "kind": "thematic",
                                     "value": t["value"], "why": t["why"], "grades": t["grades"]}
        have = [t["value"] for t in marks if t["value"] is not None]
        own = s.get("semester")
        cell = f"{src['semester_col']}{row}" if src["semester_col"] else None
        if out["later"]:
            if own:
                line["semester"] = own["value"]
            continue  # the semester is not over: thematic grades are still to come
        rule = half_up(have) if have else None
        if row in fixed or (own and (row not in touched or own["kind"] != "grade")):
            line["semester"] = int(own["value"]) if own["kind"] == "grade" else own["value"]
            if str(rule) != str(own["value"]):
                out["kept_by_hand"].append({"name": s["name"], "cell": cell, "value": own["value"], "rule": rule})
        elif rule is None:
            out["teacher"].append({"name": s["name"], "cell": cell})
        else:
            line["semester"] = rule
            if not own or own["value"] != str(rule):
                chosen[cell or f"semester{row}"] = {"date": None, "name": s["name"], "cell": cell, "kind": "semester", "value": rule,
                                                    "why": "mean", "grades": have}
    old = {**source["filled"], **out["before"]["semester"]}
    for w in chosen.values():
        was = old.get(w["cell"])
        if was == str(w["value"]):
            continue
        item = {**w, "range": f"'{source['sheet']}'!{w['cell']}" if w["cell"] else None}
        out["write" if was is None else "change"].append(item if was is None else {**item, "old": was})
    order = {"current": 0, "thematic": 1, "semester": 2}
    for key in ("write", "change"):
        out[key].sort(key=lambda w: (order[w["kind"]], w["date"] or "", int(re.sub(r"\D", "", w["cell"] or "0"))))
    return out


def check_table(cl, after):
    """Differences between the class sheet after writing and (before + write + change)."""
    if after.get("sheet") != cl["sheet"]:
        return [{"cell": None, "expected": cl["sheet"], "found": after.get("sheet")}]
    want = {**cl["before"]["filled"], **cl["before"]["semester"]}
    for w in cl["write"] + cl["change"]:
        want[w["cell"]] = str(w["value"])
    have = {**after["filled"], **semester_cells(after)}
    return [{"cell": c, "expected": want.get(c), "found": have.get(c)}
            for c in sorted(set(want) | set(have)) if want.get(c) != have.get(c)]


def text_calc(cl):
    lines = [f"{cl['sheet']}: thematic and semester grades, {cl['today']}, ok={cl['ok']}"]
    lines += [f"ERROR {e}" for e in cl["errors"]]
    sign = {"mean": "", "table": "", "mean_of_others": "~", "want": "!", "teacher": "!", "empty": "", "later": "", "not_a_grade": "?"}
    if cl["students"]:
        lines.append("thematic [current grades of the theme] -> semester; ~ no current grades, mean of the others rounded down; "
                     "! decision of the teacher; + new in the table; * changed")
    mark = {w["cell"]: sym for sym, key in (("+", "write"), ("*", "change")) for w in cl[key] if w["cell"]}
    for s in cl["students"]:
        parts = [f"{'-' if t['value'] is None else t['value']}{sign[t['why']]}{mark.get(t['cell'], '')}"
                 f" [{','.join(map(str, t['grades']))}]" for t in s["thematic"]]
        sem = f"{cl['semester_col']}{s['row']}"
        lines.append(f"  {s['row']} {s['name']}: " + "; ".join(parts) + f" -> {s['semester'] if s['semester'] is not None else '-'}{mark.get(sem, '')}")
    count = lambda key: ", ".join(f"{k} {sum(w['kind'] == k for w in cl[key])}" for k in ("current", "thematic", "semester"))
    lines.append(f"write to empty cells: {len(cl['write'])} ({count('write')}); change filled cells: {len(cl['change'])} ({count('change')})")
    lines += [f"  change {w['cell']} {w['name']}{' ' + w['date'] if w['date'] else ''}: {w['old']} -> {w['value']}" for w in cl["change"]]
    if cl["ok"] and not cl["semester_col"]:
        lines.append("no semester column on the sheet: add it first (journal-book.md, section 8b), then source and calc again")
    lines += [f"semester grade set by hand, kept: {k['name']} {k['value']} (by the rule {k['rule']})" for k in cl["kept_by_hand"]]
    lines += [f"no thematic grades - the teacher sets the semester grade: {t['name']}" for t in cl["teacher"]]
    if cl["later"]:
        lines.append("thematic columns after today, semester grades not counted: " + ", ".join(cl["later"]))
    lines += [f"invalid value {i['cell']}: {i['raw']}" for i in cl["invalid"]]
    return "\n".join(lines)


# ---------- Mriia ----------

def alternatives(values, n):
    """The labels of semester n: "a | b" -> [a, b]."""
    return [x.strip() for x in (values[n - 1:n] or [""])[0].split("|") if x.strip()]


def plan(source, grades, day=None, today=None, fmt=None, config=None):
    fmt = fmt or J.load_format()
    config = config or J.semester_config()
    today = J.iso_day(today, "--today") or date.today().isoformat()
    day = J.iso_day(day, "--date")
    J.check_page(grades, "grades")
    rep, pairs = J.roster(source, grades, today, fmt)
    out = {"class": source["class"], "today": today, "mode": "semester", "ok": rep["ok"], "roster": rep, "errors": [], "date": day,
           "proposed": False, "columns_to_add": [], "add": [], "same": 0, "conflicts": [], "only_in_mriia": [], "skipped": [],
           "no_grade": [], "adjusted_filled": [], "missing_students": [], "before": {"grades": grades, "attendance": None}}
    m = re.match(r"^(\d+)", source["class"])
    if m and int(m[1]) in fmt.get("grades_off_parallels", []):
        out["errors"].append("no grades in this parallel (grades_off_parallels)")
    if source["class"] not in str(grades.get("class", "")).split(","):
        out["errors"].append(f"Mriia journal is of class {grades.get('class')}, not {source['class']}")
    if not source.get("semester_col"):
        out["errors"].append("no semester column on the sheet")
    if not config["columns"] or not config["option"] or not config["adjusted_option"] or not config["adjusted_columns"]:
        out["errors"].append("journal_semester_* settings are missing in config/mriia.md")
    n = J.semester_number(day or max([d["date"] for d in source["dates"]], default=today))
    cols = [(j, *c) for j, c in enumerate(grades["cols"]) if J.semester_number(c[0]) == n]
    mine = [c for c in cols if c[4] in config["columns"]]
    adjusted = [c for c in cols if c[4] in config["adjusted_columns"]]
    if len(mine) > 1 or len(adjusted) > 1:
        out["errors"].append(f"several semester columns: {[(c[1], c[4]) for c in mine + adjusted]}")
    days = sorted({c[1] for c in cols})
    group = None
    if mine:
        j, at, lesson, group, _, editable = mine[0]
        if day and day != at:
            out["errors"].append(f"the semester column is already on {at}, not {day}")
        out["date"] = at
    elif not days:
        out["errors"].append("no lessons of this semester on the Mriia page")
    else:
        if not day:
            table = [d["date"] for d in source["dates"] if d["date"] in days]
            out["date"], out["proposed"] = max(table or days), True
        here = [c for c in cols if c[1] == out["date"]]
        j, lesson, editable = None, here[0][2] if here else None, bool(here) and here[0][5]
        known = {*config["columns"], *config["adjusted_columns"], *J.grade_columns(), *J.thematic_config()["columns"]}
        unknown = sorted({c[4] for c in cols} - known)
        if not here:
            out["errors"].append(f"no lesson on {out['date']} in Mriia; the last ones: {', '.join(days[-3:])}")
        elif len({c[2] for c in here}) > 1:
            out["errors"].append(f"several lessons on {out['date']} in Mriia")
        if unknown:  # may be the semester column under a name we do not know: never add a second one
            out["errors"].append(f"unknown columns in Mriia: {unknown} (journal_semester_columns in config/mriia.md?)")
        out["columns_to_add"].append({"kind": "semester", "date": out["date"], "lesson": lesson,
                                      "option": alternatives(config["option"], n), "include": []})
    if (mine or days) and not editable:
        out["errors"].append("the lesson of the semester column is not editable")
    if not adjusted and not out["errors"]:
        # after_reload: in some parallels Mriia adds this column itself together with the semester one
        out["columns_to_add"].append({"kind": "adjusted", "date": out["date"], "lesson": lesson, "after_reload": not mine,
                                      "option": alternatives(config["adjusted_option"], n), "include": []})
    if any(not c["option"] for c in out["columns_to_add"]):
        out["errors"].append(f"no option of the new-column dialog for semester {n} in config/mriia.md")
    cells = J.cell_map(grades)
    for p in grades["students"]:
        for c in adjusted:
            score, _ = cells.get((p["id"], c[0]), (None, ""))
            if score is not None:
                out["adjusted_filled"].append({"student_id": p["id"], "name": p["name"], "mriia": score})
    if not out["errors"]:
        for pair in pairs:
            s, p = pair["student"], pair["mriia_student"]
            if s["family"]:
                continue
            own = s.get("semester")
            score, flags = cells.get((p["id"], j), (None, "")) if j is not None else (None, "")
            where = {"student_id": p["id"], "name": p["name"], "sheet": s["name"], "date": out["date"], "lesson": lesson,
                     "score_group": group, "cell": own["cell"] if own else None}
            if not own or own["kind"] != "grade":
                (out["no_grade"] if score is None else out["only_in_mriia"]).append({**where, "mriia": score})
            elif score == own["value"]:
                out["same"] += 1
            elif score is not None:
                out["conflicts"].append({**where, "table": own["value"], "mriia": score, "reason": "other_score"})
            elif "x" in flags or "c" in flags or "r" in flags:
                reason = "not_listed" if "x" in flags else "comment_in_mriia" if "c" in flags else "mark_not_editable"
                out["skipped"].append({**where, "table": own["value"], "reason": reason})
            else:
                out["add"].append({**where, "kind": "grade", "value": own["value"], **({"needs_column": True} if group is None else {})})
        waiting = {x["name"] for x in rep["only_in_table"]} | {x["sheet"] for x in rep["unconfirmed"]}
        out["missing_students"] = [{"sheet": s["name"], "value": s["semester"]["value"]} for s in source["students"]
                                   if s["name"] in waiting and s.get("semester")]
    if out["errors"]:
        out["ok"] = False
    if not out["ok"]:
        out["add"], out["columns_to_add"] = [], []
    return out


def replace(pl, cells):
    """Conflicts the teacher decided to replace -> grades to enter with the old score (journal_fill.verify expects the new one)."""
    out = copy.deepcopy(pl)
    for cell in cells:
        hit = [c for c in out["conflicts"] if c["cell"] == cell and c["reason"] == "other_score"]
        if len(hit) != 1:
            raise SystemExit(f"error: {len(hit)} conflicts 'other_score' for the cell {cell} in the plan")
        c = hit[0]
        out["conflicts"].remove(c)
        out["add"].append({**{k: v for k, v in c.items() if k not in ("table", "mriia", "reason")},
                           "kind": "grade", "value": c["table"], "old": c["mriia"]})
    return out


def merge(plans):
    first = copy.deepcopy(plans[0])
    key = lambda pl: {k: v for k, v in pl["before"]["grades"].items() if k != "collected_at"}
    for pl in plans:
        if pl["class"] != first["class"] or key(pl) != key(first):
            raise SystemExit("error: the plans are not built from the same grades page: read the page once, then build all plans")
        if not pl["ok"]:
            raise SystemExit(f"error: a plan of mode {pl.get('mode')} is not ok")
    first["mode"] = "merged"
    for pl in plans[1:]:
        first["add"] += pl["add"]
        for k in ("columns_to_add", "conflicts"):
            first[k] = first.get(k, []) + pl.get(k, [])
        if pl["before"].get("attendance") is not None and first["before"].get("attendance") is None:
            first["before"]["attendance"] = pl["before"]["attendance"]
    seen = set()
    for a in first["add"]:
        k = (a["kind"], a["student_id"], a["lesson"], a.get("score_group"))
        if k in seen:
            raise SystemExit(f"error: two plans enter a mark for the same place: {k}")
        seen.add(k)
    return first


def steps(pl):
    """Runs of neighbouring rows per column, in the order of the page; replacements one by one."""
    rows = [p["id"] for p in pl["before"]["grades"]["students"]]
    marks = [a for a in pl["add"] if a["kind"] == "grade"]
    if any(a.get("score_group") is None for a in marks):
        raise SystemExit("error: the plan has grades for a column that is not created yet: add it, read the page and plan again")
    out = []
    order = {c[2]: i for i, c in enumerate(pl["before"]["grades"]["cols"])}
    for group in sorted({a["score_group"] for a in marks}, key=order.get):
        mine = {a["student_id"]: a for a in marks if a["score_group"] == group}
        new = [i for i, r in enumerate(rows) if r in mine and not mine[r].get("old")]
        runs = []
        for i in new:
            if runs and runs[-1][-1] == i - 1:
                runs[-1].append(i)
            else:
                runs.append([i])
        short = next(c[3] for c in pl["before"]["grades"]["cols"] if c[2] == group)
        first = next(iter(mine.values()))
        out.append({"group": group, "lesson": first["lesson"], "date": first["date"], "column": short,
                    "runs": [[{"row": i + 1, "student_id": rows[i], "value": mine[rows[i]]["value"]} for i in run] for run in runs],
                    "replace": [{"row": i + 1, "student_id": r, "old": mine[r]["old"], "value": mine[r]["value"]}
                                for i, r in enumerate(rows) if r in mine and mine[r].get("old")]})
    return out


def text_plan(pl):
    r = pl["roster"]
    lines = [f"class {pl['class']}: semester grades, date {pl['date']}{' (PROPOSED: agree it with the teacher)' if pl['proposed'] else ''}, ok={pl['ok']}"]
    lines += [f"ERROR {e}" for e in pl["errors"]]
    lines.append(f"students: {len(r['pairs'])} pairs, only in table {len(r['only_in_table'])}, only in Mriia {len(r['only_in_mriia'])}, "
                 f"ambiguous {len(r['ambiguous'])}")
    lines += [f"  {p['kind']} {p['score']}: {p['sheet']} = {p['mriia']}" for p in r["pairs"] if p["kind"] != "exact"]
    lines += [f"  only in Mriia, gets nothing: {p['name']}" for p in r["only_in_mriia"]]
    for c in pl["columns_to_add"]:
        lines.append(f"column to add: {c['kind']} on {c['date']} ({' / '.join(c['option'])})"
                     + (", if it is not there after the semester one" if c.get("after_reload") else ""))
    lines.append(f"grades to enter: {len(pl['add'])}, already the same: {pl['same']}")
    lines += [f"  {a['name']}: {a['value']}" for a in pl["add"]]
    lines += [f"CONFLICT {c['name']}: table {c['table']} ({c['cell']}), Mriia {c['mriia']}" for c in pl["conflicts"]]
    lines += [f"skipped {s['reason']}: {s['name']} {s['table']}" for s in pl["skipped"]]
    lines += [f"no semester grade in the table: {s['name']}" for s in pl["no_grade"]]
    lines += [f"only in Mriia: {s['name']} {s['mriia']}" for s in pl["only_in_mriia"]]
    lines += [f"waits for the group list: {s['sheet']} {s['value']}" for s in pl["missing_students"]]
    lines += [f"the adjusted column is not empty: {s['name']} {s['mriia']}" for s in pl["adjusted_filled"]]
    return "\n".join(lines)


def text_steps(items):
    lines = []
    for g in items:
        lines.append(f"{g['column']} {g['date']}: group {g['group']}, lesson {g['lesson']}")
        for run in g["runs"]:
            lines.append("  run: " + " ".join(f"{s['row']}:{s['student_id']}={s['value']}" for s in run))
        for s in g["replace"]:
            lines.append(f"  replace: {s['row']}:{s['student_id']} {s['old']}->{s['value']}")
    return "\n".join(lines) or "nothing to enter"


# ---------- command line ----------

def take_all(argv, name):
    values = []
    while name in argv:
        value, argv = L.take_option(argv, name)
        values.append(value)
    return values, argv


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    as_json = "--json" in argv
    argv = [a for a in argv if a != "--json"]
    wants, argv = take_all(argv, "--want")
    sets, argv = take_all(argv, "--set")
    out_path, argv = L.take_option(argv, "--out")
    day, argv = L.take_option(argv, "--date")
    today, argv = L.take_option(argv, "--today")
    today = J.iso_day(today, "--today") or date.today().isoformat()
    cmd, args = (argv[0], argv[1:]) if argv else (None, [])

    def show(data, text):
        if out_path:
            Path(out_path).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        shown = {k: v for k, v in data.items() if k != "before"} if isinstance(data, dict) else data
        print(json.dumps(shown, ensure_ascii=False, indent=1) if as_json else text)

    if cmd == "calc" and len(args) == 1:
        cl = calc(J.load_json(args[0]), today, [split_option(w, "--want") for w in wants],
                  [(c.upper(), v) for c, v in (split_option(s, "--set") for s in sets)])
        show(cl, text_calc(cl))
        return 0 if cl["ok"] else 2
    if cmd == "check-table" and len(args) == 2:
        problems = check_table(J.load_json(args[0]), J.load_json(args[1]))
        print("ok: table = before + planned cells" if not problems else f"{len(problems)} difference(s):")
        for p in problems:
            print(f"  {p['cell']}: expected {p['expected']}, found {p['found']}")
        return 0 if not problems else 3
    if cmd == "plan" and len(args) == 2:
        pl = plan(J.load_json(args[0]), J.load_json(args[1]), day, today)
        show(pl, text_plan(pl))
        return 0 if pl["ok"] else 2
    if cmd == "replace" and len(args) >= 2:
        pl = replace(J.load_json(args[0]), [c.upper() for c in args[1:]])
        out_path = out_path or args[0]
        show(pl, "\n".join(f"replace {a['name']} {a['date']}: {a['old']} -> {a['value']}" for a in pl["add"] if a.get("old")))
        return 0
    if cmd == "merge" and len(args) >= 2 and out_path:
        pl = merge([J.load_json(a) for a in args])
        show(pl, f"merged {len(args)} plans: {len(pl['add'])} marks, {sum(1 for a in pl['add'] if a.get('old'))} of them replace a score -> {out_path}")
        return 0
    if cmd == "steps" and len(args) == 1:
        items = steps(J.load_json(args[0]))
        show(items, text_steps(items))
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main())
