#!/usr/bin/env python3
"""Distance learning in Mriia: which lessons of a date (or dates) are online by the data and
what to change in Mriia so that each lesson's format matches it.

Usage:
  python3 scripts/online_lessons.py expect <date> [<end>] [--class <class>] [--json]
  python3 scripts/online_lessons.py plan <date> [<end>] [--class <class>] --mriia <state.json> [--json]

'expect' - the held lessons of the dates by the schedule (cancelled ones are skipped) with
'online' from the exceptions file (action_online rows), the class journal id (mriia_epy_id)
and the lesson start time; 'link' - online_lesson_link from data/config/teacher.yaml;
'journals' - every class journal, to check for a link for all lessons. Its JSON is the
input of skills/mriia-online-lessons/scripts/collect.js.

'plan' - compares the same lessons with what collect.js read from Mriia (state.json) and
gives one action per lesson:
  ok            the format in Mriia already matches the data
  add_link      online by the data, in class in Mriia: add the link for this lesson
  replace_link  online, but the lesson has another link for this lesson: replace it
  remove_link   in class by the data, Mriia has a link for this lesson: delete it
  general       the journal has a link for all lessons (every lesson is online):
                remove that link from the journal first (teacher's decision 28.11.2026)
  not_editable  something to change, but Mriia does not allow editing the lesson
  other_time    something to change, but Mriia has no lesson at this start time, only one lesson of the
                journal at another time ('then' - what would be done): the teacher confirms it is the same lesson
  missing       no lesson in Mriia on this date and time
  not_collected the lesson is not in state.json: run collect.js again
'journals_general' - journals with a link for all lessons; 'extra' - Mriia lessons on these dates
that are not in the data (the schedules differ): not changed, the teacher decides.
Exit code: 0 - nothing to change, 1 - there are actions, 2 - bad input.

No language-specific literals: words come from the data files.
"""
import datetime as dt
import json
import re
import sys

import lessons as L
import publish_prep

ACTIONS = ("ok", "add_link", "replace_link", "remove_link", "general", "not_editable", "other_time", "missing", "not_collected")


def online_link():
    """online_lesson_link from teacher.yaml, or None."""
    for line in publish_prep.CONFIG.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^online_lesson_link:\s*(\S*)", line)
        if m:
            return m[1] or None
    return None


def same_link(a, b):
    norm = lambda x: (x or "").strip().rstrip("/").lower()
    return bool(norm(a)) and norm(a) == norm(b)


def expect(start, end=None, only=None):
    end = end or start
    if end < start:
        sys.exit(f"End date {end} is before {start}")
    sem = L.pick_semester(None, start)
    if L.pick_semester(None, end) != sem:
        sys.exit(f"{start}..{end} spans two semesters: run once per semester")
    fm, slots, off, plans = L.load_semester(sem)
    ids, _ = publish_prep.teacher_config()
    classes = sorted({s["class"] for s in slots})
    if only:
        unknown = [c for c in only if c not in classes]
        if unknown:
            sys.exit(f"Unknown class {', '.join(unknown)}: not in the schedule. Classes: {', '.join(classes)}")
        classes = [c for c in classes if c in only]
    lessons, skipped = [], []
    for cls in classes:
        epy = (ids.get(cls) or {}).get("mriia_epy_id")
        for k, day, s in L.class_lessons(cls, fm, slots, off, L.first_lesson(cls, sem, plans)):
            if not start <= day <= end:
                continue
            base = {"date": day.isoformat(), "slot": s["n"], "class": cls}
            if k is None:
                skipped.append(dict(base, reason="cancelled"))
            elif not epy:
                skipped.append(dict(base, reason="no_mriia_ids"))
            else:
                lessons.append(dict(base, time=s["time"], start=s["time"][:5], epy=int(epy), lesson=k,
                                    online=s.get("online", False), note=s.get("note", "")))
    lessons.sort(key=lambda r: (r["date"], r["slot"], r["class"]))
    journals = [{"class": c, "epy": int(ids[c]["mriia_epy_id"])} for c in sorted(ids) if (ids[c] or {}).get("mriia_epy_id")]
    return {"link": online_link(), "from": start.isoformat(), "to": end.isoformat(), "semester": sem,
            "lessons": lessons, "skipped": skipped, "journals": journals}


def action_for(want_online, link, m):
    """Action for one lesson: want_online by the data, m - its Mriia state from collect.js."""
    if m is None:
        return "not_collected"
    if m.get("missing"):
        return "missing"
    if m.get("general"):
        return "general"
    single = m.get("single")
    if want_online:
        act = "ok" if same_link(single, link) and m.get("online") else "replace_link" if single else "add_link"
    else:
        act = "remove_link" if single else "ok"
    if act != "ok" and m.get("edit") is False:
        return "not_editable"
    if act != "ok" and m.get("other_time"):
        return "other_time"
    return act


def plan(exp, state):
    link = exp["link"]
    got = {(x.get("class"), x.get("date"), x.get("slot")): x for x in state.get("lessons", [])}
    out = []
    for r in exp["lessons"]:
        m = got.get((r["class"], r["date"], r["slot"]))
        act = action_for(r["online"], link, m)
        row = dict(r, expected="online" if r["online"] else "class", action=act,
                   mriia={k: v for k, v in (m or {}).items() if k not in ("class", "date", "slot")})
        if act == "other_time":
            row["then"] = action_for(r["online"], link, dict(m, other_time=False))
        out.append(row)
    general = [j for j in state.get("journals", []) if j.get("general")]
    counts = {a: sum(1 for r in out if r["action"] == a) for a in ACTIONS}
    return {"link": link, "from": exp["from"], "to": exp["to"], "lessons": out, "skipped": exp["skipped"],
            "journals_general": general, "extra": state.get("others", []), "counts": {a: n for a, n in counts.items() if n},
            "errors": state.get("errors", [])}


def text_expect(exp):
    lines = [f"link: {exp['link'] or 'NOT SET (online_lesson_link in data/config/teacher.yaml)'}"]
    for r in exp["lessons"]:
        fmt = "online" if r["online"] else "class"
        lines.append(f"{r['date']} #{r['slot']} {r['time']}  {r['class']:<5} lesson {r['lesson']:>2}  {fmt}"
                     + (f"  [{r['note']}]" if r["note"] else ""))
    for r in exp["skipped"]:
        lines.append(f"{r['date']} #{r['slot']}  {r['class']:<5} skipped: {r['reason']}")
    if not exp["lessons"] and not exp["skipped"]:
        lines.append("No lessons on these dates.")
    return "\n".join(lines)


def text_plan(p):
    lines = [f"link: {p['link']}"]
    for r in p["lessons"]:
        m = r["mriia"]
        now = "missing" if m.get("missing") else "online" if m.get("online") else "class" if m else "?"
        lines.append(f"{r['date']} #{r['slot']}  {r['class']:<5} want {r['expected']:<6} mriia {now:<7} -> {r['action']}"
                     + (f"  (lesson {m['id']})" if m.get("id") else "")
                     + (f"  starts {m.get('start')} in Mriia, {r['start']} by the data; then {r['then']}" if r.get("then") else ""))
    for j in p["journals_general"]:
        lines.append(f"journal {j['class']} (epy {j['epy']}): link for all lessons {j['general']}")
    for x in p["extra"]:
        lines.append(f"{x['date']} {x['start']}  {x['class']:<5} extra: in Mriia, not in the data (lesson {x['id']})")
    for e in p["errors"]:
        lines.append(f"collect error: {e}")
    lines.append("counts: " + ", ".join(f"{a} {n}" for a, n in p["counts"].items()))
    return "\n".join(lines)


def main(argv):
    as_json = "--json" in argv
    argv = [a for a in argv if a != "--json"]
    state_path, argv = L.take_option(argv, "--mriia")
    only = []
    while "--class" in argv:
        cls, argv = L.take_option(argv, "--class")
        only.append(cls)
    if not argv or argv[0] not in ("expect", "plan") or not 2 <= len(argv) <= 3:
        sys.exit(__doc__)
    try:
        start = L.date(argv[1])
        end = L.date(argv[2]) if len(argv) == 3 else None
    except ValueError:
        sys.exit("Dates must be YYYY-MM-DD")
    exp = expect(start, end, only)
    if not exp["link"]:
        print("No online_lesson_link in data/config/teacher.yaml", file=sys.stderr)
        return 2
    if argv[0] == "expect":
        print(json.dumps(exp, ensure_ascii=False, indent=1) if as_json else text_expect(exp))
        return 0
    if not state_path:
        sys.exit("plan needs --mriia <state.json> from collect.js")
    try:
        with open(state_path, encoding="utf-8") as f:
            state = json.load(f)
    except (OSError, ValueError) as e:
        print(f"Cannot read {state_path}: {e}", file=sys.stderr)
        return 2
    p = plan(exp, state)
    print(json.dumps(p, ensure_ascii=False, indent=1) if as_json else text_plan(p))
    if p["errors"]:
        return 2
    return 0 if set(p["counts"]) <= {"ok"} and not p["journals_general"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
