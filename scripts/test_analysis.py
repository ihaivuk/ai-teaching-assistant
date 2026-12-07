#!/usr/bin/env python3
"""Analysis of a graded test: timing, signs of AI use, similar answers between students, question statistics.

Used by scripts/test_grading.py (analyse, report). Everything here is a signal for the teacher, not proof.
Thresholds: data/config/grading.md. No language-specific literals.

Signals:
  session   the lesson of a class of the test the response was submitted in (schedule, exceptions);
            minutes = from the lesson start to the submission (the form gives no start time)
  fast      submitted in less than fast_share % of the median time of the session
  outside   submitted outside every lesson of the classes of the test
  trap      followed the bracketed hint for AI (marked_trap) in a choice or open question
  key       an open answer almost word for word as the expected answer of the key
  long      open answers much longer than the class median (long_ratio)
  ai        Claude's estimate for each open answer (apply: low|medium|high) + the signals above
  pair      two students with the same wrong choices, near-identical open answers, submitted close in time;
            the later submission is the likely copy; open answers close to the key or shared by more than
            common_share % of the students do not count; cross_class: students of different classes (answers
            passed from a class that wrote earlier)
  by_class  responses, average share of points, AI-high and flagged students, not yet confirmed ('new') per class
"""
import difflib
import re
import statistics
from collections import Counter
from datetime import datetime, timedelta
from itertools import combinations
from zoneinfo import ZoneInfo

import lessons as L
import quiz as Q

AI_LEVELS = ("low", "medium", "high")
TIME_RE = re.compile(r"(\d{1,2}):(\d{2})\D+(\d{1,2}):(\d{2})")


def config():
    fm = L.frontmatter((L.DATA / "config/grading.md").read_text(encoding="utf-8"))
    defaults = {"fast_share": 50, "grace_minutes": 10, "similar_ratio": 0.85, "similar_min_chars": 25, "common_share": 40,
                "pair_minutes": 3, "pair_flag": 3, "long_ratio": 2.5}
    out = {k: float(fm.get(k, v)) for k, v in defaults.items()}
    out["timezone"] = fm.get("timezone", "Europe/Kyiv")
    return out


def norm(text):
    return " ".join(re.sub(r"[\W_]+", " ", str(text).lower()).split())


def similar(a, b):
    return difflib.SequenceMatcher(None, norm(a), norm(b)).ratio()


def when(stamp, tz):
    if not stamp:
        return None
    return datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone(ZoneInfo(tz))


def lessons_on(day, classes):
    """Lessons of the given classes on a date: class, slot, start and end (hour, minute)."""
    try:
        sem = L.semester_for(day)
        fm, slots, off, plans = L.load_semester(sem)
    except (SystemExit, OSError, KeyError):
        return []
    out = []
    for cls in classes:
        for k, d, s in L.class_lessons(cls, fm, slots, off, L.first_lesson(cls, sem, plans)):
            m = TIME_RE.search(str(s.get("time", "")))
            if d == day and k and m:
                out.append({"class": cls, "slot": s["n"], "start": (int(m[1]), int(m[2])), "end": (int(m[3]), int(m[4]))})
    return out


def session_of(t, classes, cfg, cache):
    if t is None:
        return None
    day = t.date()
    if day not in cache:
        cache[day] = lessons_on(day, classes)
    for lesson in cache[day]:
        start = t.replace(hour=lesson["start"][0], minute=lesson["start"][1], second=0, microsecond=0)
        end = t.replace(hour=lesson["end"][0], minute=lesson["end"][1], second=0, microsecond=0) + timedelta(minutes=cfg["grace_minutes"])
        if start <= t <= end:
            return {"label": f"{lesson['class']} #{lesson['slot']} {day.isoformat()}", "class": lesson["class"],
                    "minutes": round((t - start).total_seconds() / 60, 1)}
    return None


def trap_followed(q, answer):
    """The answer repeats the bracketed hint for AI."""
    m = Q.TRAP_MARK.search(q.get("text", ""))
    a = norm(answer)
    if not m or not a:
        return False
    hint = norm(m.group(0))
    if q["type"] == "choice":
        return a != norm(q["options"][q["answer"]]) and a in hint
    return len(a) >= 10 and (a in hint or difflib.SequenceMatcher(None, a, hint).ratio() >= 0.6)


def analyse(test, b, data, cfg=None):
    cfg = cfg or config()
    qs = {q["n"]: q for q in Q.questions(test)}
    open_ns = [n for n, q in qs.items() if q["type"] == "open"]
    choice_ns = [n for n, q in qs.items() if q["type"] == "choice"]
    cache = {}
    people = []
    skip = set(data.get("excluded", []))  # questions the teacher decided not to count
    away = b["kind"] in Q.NO_LESSON   # family and individual tests are written outside the lessons of the schedule
    for s in data["students"]:
        t = when(s.get("submitted"), cfg["timezone"])
        answers = {a["n"]: a for a in s["answers"]}
        total = sum(a["score"] or 0 for a in s["answers"] if a["n"] not in skip)
        # a family test is written at home: no lesson of the schedule, the class is what the student wrote in the form
        # an individual test is written at another time: no lesson either
        session = None if away else session_of(t, b["classes"], cfg, cache)
        people.append({"response": s["response"], "name": s["name"], "time": t, "total": total, "answers": answers,
                       "confirmed": s.get("confirmed"), "session": session,
                       # family and individual tests: the class written in the form; lesson and unit tests: the
                       # class of the lesson of the submission, else the written one (forms since 07.12.2026 ask it)
                       "class": s.get("class") or None if away else (session["class"] if session else s.get("class") or None),
                       "repeated": s.get("repeated", False)})

    # open answer length against the median of the question
    medians = {}
    for n in open_ns:
        lengths = [len(p["answers"][n]["answer"]) for p in people if p["answers"][n]["answer"]]
        medians[n] = statistics.median(lengths) if lengths else 0
    by_session = {}
    for p in people:
        if p["session"]:
            by_session.setdefault(p["session"]["label"], []).append(p["session"]["minutes"])
    sessions = {k: {"count": len(v), "median": statistics.median(v)} for k, v in by_session.items()}

    students = []
    for p in people:
        flags, traps, key = [], [], []
        for n, q in qs.items():
            a = p["answers"][n]
            if q.get("salt") == "marked_trap" and trap_followed(q, a["answer"]):
                traps.append(n)
            if q["type"] == "open" and len(norm(a["answer"])) >= cfg["similar_min_chars"] and similar(a["answer"], q["answer"]) >= 0.9:
                key.append(n)
        ratios = [len(p["answers"][n]["answer"]) / medians[n] for n in open_ns if p["answers"][n]["answer"] and medians[n]]
        long_ratio = round(statistics.mean(ratios), 2) if ratios else None
        ses = p["session"]
        fast = bool(ses and sessions[ses["label"]]["count"] >= 3
                    and ses["minutes"] < sessions[ses["label"]]["median"] * cfg["fast_share"] / 100)
        marks = Counter(p["answers"][n].get("ai") for n in open_ns)
        if fast:
            flags.append("fast")
        if p["time"] and not ses and not away:
            flags.append("outside")
        if traps:
            flags.append("trap")
        if key:
            flags.append("key")
        if long_ratio and long_ratio >= cfg["long_ratio"]:
            flags.append("long")
        if p["repeated"]:
            flags.append("repeated")
        if traps or marks["high"] >= 2:
            ai = "high"
        elif marks["high"] == 1 or marks["medium"] >= 2 or key or ("long" in flags and fast):
            ai = "medium"
        else:
            ai = "low"
        students.append({"response": p["response"], "name": p["name"], "total": p["total"],
                         "class": p["class"], "confirmed": bool(p["confirmed"]),
                         "session": ses["label"] if ses else None, "minutes": ses["minutes"] if ses else None,
                         "submitted": p["time"].strftime("%Y-%m-%d %H:%M") if p["time"] else "",
                         "flags": flags, "ai": ai, "ai_answers": {k: marks[k] for k in AI_LEVELS if marks[k]},
                         "traps": traps, "key_matches": key, "long_ratio": long_ratio})

    # pairs of students with suspiciously similar work; an open answer close to the key or written by many
    # students is the learned wording, not copying
    def common(n, text):
        alike = sum(1 for p in people if not p["repeated"] and p["answers"][n]["answer"] and similar(p["answers"][n]["answer"], text) >= cfg["similar_ratio"])
        return similar(text, qs[n]["answer"]) >= cfg["similar_ratio"] or alike * 100 > cfg["common_share"] * len(people)

    pairs = []
    for x, y in combinations(people, 2):
        if x["repeated"] or y["repeated"]:
            continue
        shared_wrong = [n for n in choice_ns if x["answers"][n]["answer"] and x["answers"][n]["answer"] == y["answers"][n]["answer"]
                        and x["answers"][n]["score"] == 0]
        same_open = [n for n in open_ns
                     if min(len(norm(x["answers"][n]["answer"])), len(norm(y["answers"][n]["answer"]))) >= cfg["similar_min_chars"]
                     and similar(x["answers"][n]["answer"], y["answers"][n]["answer"]) >= cfg["similar_ratio"]
                     and not common(n, x["answers"][n]["answer"])]
        gap = round(abs((x["time"] - y["time"]).total_seconds()) / 60, 1) if x["time"] and y["time"] else None
        same_session = bool(x["session"] and y["session"] and x["session"]["label"] == y["session"]["label"])
        close = same_session and gap is not None and gap <= cfg["pair_minutes"]
        score = 2 * len(same_open) + len(shared_wrong) + (1 if close else 0)
        if score < cfg["pair_flag"]:
            continue
        later = None
        if x["time"] and y["time"] and x["time"] != y["time"]:
            later = (y if y["time"] > x["time"] else x)["name"]
        cls = [p["class"] for p in (x, y)]
        pairs.append({"a": x["name"], "b": y["name"], "class_a": cls[0], "class_b": cls[1], "score": score,
                      "shared_wrong": shared_wrong, "same_open": same_open, "gap_minutes": gap, "same_session": same_session,
                      "cross_class": bool(cls[0] and cls[1] and cls[0] != cls[1]), "likely_copied": later})
    pairs.sort(key=lambda p: -p["score"])
    flagged = {p["a"] for p in pairs} | {p["b"] for p in pairs}
    for s in students:
        if s["name"] in flagged:
            s["flags"].append("pair")

    # groups: connected students
    groups, seen = [], set()
    links = {}
    for p in pairs:
        links.setdefault(p["a"], set()).add(p["b"])
        links.setdefault(p["b"], set()).add(p["a"])
    for name in links:
        if name in seen:
            continue
        group, stack = set(), [name]
        while stack:
            n = stack.pop()
            if n not in group:
                group.add(n)
                stack.extend(links[n] - group)
        seen |= group
        if len(group) >= 3:
            groups.append(sorted(group))

    # questions
    graded = [p for p in people if all(a["score"] is not None for a in p["answers"].values()) and not p["repeated"]]
    ranked = sorted(graded, key=lambda p: p["total"])
    k = max(1, round(len(ranked) * 0.27)) if ranked else 0
    low, high = ranked[:k], ranked[-k:] if k else []

    def share(group, n):
        vals = [p["answers"][n]["score"] / qs[n]["points"] for p in group]
        return round(sum(vals) / len(vals), 2) if vals else None

    questions = []
    for n, q in sorted(qs.items()):
        item = {"n": n, "lesson": q["lesson"], "type": q["type"], "level": q["level"], "salt": q.get("salt"),
                "average": share(graded, n), "full": round(sum(1 for p in graded if p["answers"][n]["score"] == q["points"]) / len(graded), 2) if graded else None,
                "discrimination": round(share(high, n) - share(low, n), 2) if k and len(ranked) >= 4 else None}
        if q["type"] == "choice":
            counts = Counter(p["answers"][n]["answer"] for p in graded)
            item["options"] = [{"option": o, "correct": i == q["answer"], "chosen": counts.get(o, 0)} for i, o in enumerate(q["options"])]
        item["ai_high"] = sum(1 for p in people if p["answers"][n].get("ai") == "high")
        questions.append(item)

    def mean_by(key):
        out = {}
        for item in questions:
            if item["average"] is not None and item[key]:
                out.setdefault(str(item[key]), []).append(item["average"])
        return {k: round(sum(v) / len(v), 2) for k, v in out.items()}

    # classes of the parallel side by side (class from the lesson of the submission)
    by_class = {}
    for s in students:
        if "repeated" in s["flags"]:
            continue
        c = by_class.setdefault(s["class"] or "-", {"responses": 0, "share": [], "ai_high": 0, "flagged": 0, "new": 0})
        c["responses"] += 1
        c["share"].append(s["total"] / data["max"] if data.get("max") else 0)
        c["ai_high"] += s["ai"] == "high"
        c["flagged"] += bool(set(s["flags"]) - {"repeated"})
        c["new"] += not s["confirmed"]
    for c in by_class.values():
        c["average"] = round(sum(c.pop("share")) / c["responses"], 2) if c["responses"] else None

    return {"students": students, "pairs": pairs, "groups": groups, "questions": questions, "sessions": sessions,
            "by_class": by_class,
            "by_lesson": mean_by("lesson"), "by_level": mean_by("level"), "by_salt": mean_by("salt"),
            "config": cfg}
