#!/usr/bin/env python3
"""What can be published to Mriia for the lessons of a day: one entry per class.

Usage:
  python3 scripts/publish_prep.py 2026-11-13 [<class>] [--json]

For every class lesson of the date (cancelled lessons excluded): Mriia journal ids from
data/config/teacher.yaml, the day folder and its state, and what the class profile allows to
publish (profile field publish_artifacts, or publish_artifacts_<semester> for that semester):
the study notes (title, size, markup), the homework description and file, 'lesson_files'
(any other allowed artifact found in the day folder: a file for the lesson materials),
'not_published' (pupil artifacts in the day folder the profile does not allow), the date of
the next lesson of the class (the expected homework deadline) and 'blockers'. A lesson with
blockers must not be published; the skill mriia-lesson-publish shows them to the teacher.

Blockers:
  not_reviewed       lesson.md status is not rules.publish_requires_status (teacher.yaml)
  no_review_rule     teacher.yaml has no rules.publish_requires_status
  no_publish_rule    no profile layer sets publish_artifacts
  pack_<state>       day folder state from prepare_day.py is not 'ready'
  no_mriia_ids       the class has no mriia_epy_id in teacher.yaml
  notes_*            study notes: no_title, title_too_long, markup, too_long
  homework_too_long  more than the allowed sentences
  nothing            nothing the profile allows is in the day folder

No language-specific literals: the review status word comes from teacher.yaml.
"""
import json
import re
import sys
from pathlib import Path

import lessons as L
import pack_check as PC
import prepare_day as PD
import profiles as P

CONFIG = L.MAIN_TEACHER   # rules; the classes: L.TEACHER (of the track with ATA_TRACK)
TITLE_LIMIT = 100
OWN_PLACES = ("study_notes", "homework", "homework_file")   # published in their own Mriia fields, not as lesson files


def teacher_config():
    """(class -> {group, mriia_epy_id, mriia_class_id}, rules) from teacher.yaml: the classes of the
    current lessons (main or the ATA_TRACK track), the rules of the main file."""
    classes, rules, in_rules = {}, {}, False
    for line in L.TEACHER.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\s+- \{(.*)\}\s*$", line)
        if m:
            rec = {k.strip(): v.strip() for k, v in (kv.split(":", 1) for kv in m[1].split(","))}
            classes[rec.pop("class")] = {k: (None if v == "null" else v) for k, v in rec.items()}
    for line in CONFIG.read_text(encoding="utf-8").splitlines():
        if re.match(r"^\s+- \{(.*)\}\s*$", line):
            continue
        if re.match(r"^\S", line):
            in_rules = line.startswith("rules:")
            continue
        m = re.match(r"^\s+(\w+):\s*(.*?)\s*(?:#.*)?$", line)
        if in_rules and m:
            rules[m[1]] = m[2]
    return classes, rules


def next_lesson(cls, day):
    """Date of the next held lesson of a class after day (this semester or the next one), or None."""
    terms = [s for s, _, _ in L.semesters()]
    start = terms.index(L.semester_for(day))
    for sem in terms[start:start + 2]:
        fm, slots, off, plans = L.load_semester(sem)
        for k, d, s in L.class_lessons(cls, fm, slots, off, L.first_lesson(cls, sem, plans)):
            if k is not None and d > day:
                return d.isoformat()
    return None


def entries(date, only=None):
    classes, rules = teacher_config()
    required = rules.get("publish_requires_status")
    day = L.date(date)
    semester = L.semester_for(day)
    titles = {k: v["title"] for k, v in P.storage()[1].items()}
    out = []
    for item in PD.status(date):
        files = item["files"]
        allowed = L.publish_artifacts(item["grade"], semester)
        allow = set(allowed or [])
        present = [a for a in PC.STUDENT_ARTIFACTS if files.get(a) and Path(files[a]).exists()]
        notes = PC.notes_info(files["study_notes"]) if "study_notes" in allow and "study_notes" in present else None
        hw_path = Path(files["homework"])
        hw_text = hw_path.read_text(encoding="utf-8").strip() if "homework" in allow and "homework" in present else None
        hw_file = Path(files["homework_file"]) if "homework_file" in allow and "homework_file" in present else None
        lesson_files = [{"artifact": a, "title": titles.get(a, a), "path": files[a], "kb": round(Path(files[a]).stat().st_size / 1024)}
                        for a in (allowed or []) if a not in OWN_PLACES and a in present]
        not_published = [a for a in present if a not in allow]
        common = []
        if allowed is None:
            common.append("no_publish_rule")
        if not required:
            common.append("no_review_rule")
        elif item["reviewed"] != required:
            common.append("not_reviewed")
        if item["state"] != "ready":
            common.append("pack_" + item["state"])
        if notes:
            common += [b for b, bad in (("notes_no_title", not notes["title"]),
                                        ("notes_title_too_long", len(notes["title"] or "") > TITLE_LIMIT),
                                        ("notes_markup", notes["bad_markup"]),
                                        ("notes_too_long", notes["text_chars"] > PC.TEXT_LIMIT)) if bad]
        sentences = len(PC.homework_sentences(hw_text)) if hw_text else 0
        if sentences > PC.MAX_HOMEWORK_SENTENCES:
            common.append("homework_too_long")
        if allowed is not None and not notes and not hw_text and not lesson_files:
            common.append("nothing")
        for cls, slot in zip(item["classes"], item["slots"]):
            if only and cls != only:
                continue
            ids = classes.get(cls, {})
            out.append({
                "date": date, "class": cls, "slot": slot, "grade": item["grade"], "lesson": item["lesson"], "topic": item["topic"],
                "mriia_epy_id": ids.get("mriia_epy_id"), "mriia_class_id": ids.get("mriia_class_id"), "group": ids.get("group"),
                "folder": item["dir"], "state": item["state"], "stale_because": item["stale_because"], "reviewed": item["reviewed"],
                "study_notes": dict(notes, path=files["study_notes"]) if notes else None,
                "homework": {"text": hw_text, "sentences": sentences, "chars": len(hw_text), "path": str(hw_path)} if hw_text else None,
                "homework_file": {"path": str(hw_file), "kb": round(hw_file.stat().st_size / 1024)} if hw_file else None,
                "lesson_files": lesson_files, "not_published": not_published,
                "next_lesson": next_lesson(cls, day),
                "blockers": common + ([] if ids.get("mriia_epy_id") else ["no_mriia_ids"]),
            })
    return sorted(out, key=lambda e: e["slot"])


def main():
    as_json = "--json" in sys.argv
    args = [a for a in sys.argv[1:] if a != "--json"]
    if len(args) not in (1, 2):
        sys.exit(__doc__)
    items = entries(*args)
    if as_json:
        print(json.dumps(items, ensure_ascii=False, indent=1))
        return
    if not items:
        print("No lessons.")
    for e in items:
        print(f"{e['slot']}. {e['class']:<5} lesson {e['lesson']}  epy {e['mriia_epy_id']}  next lesson {e['next_lesson']}  [{e['reviewed']}]")
        print(f"   {Path(e['folder']).name}: {e['state']}" + (f" ({', '.join(e['stale_because'])})" if e["stale_because"] else ""))
        n, h, f = e["study_notes"], e["homework"], e["homework_file"]
        print(f"   notes: {n['title']!r}, {n['text_chars']} / {PC.TEXT_LIMIT} chars" if n else "   notes: -")
        print(f"   homework: {h['sentences']} sentence(s), {h['chars']} chars" if h else "   homework: -")
        print(f"   homework file: {Path(f['path']).name} ({f['kb']} KB)" if f else "   homework file: -")
        for s in e["lesson_files"]:
            print(f"   lesson file: {Path(s['path']).name} ({s['kb']} KB)")
        if e["not_published"]:
            print(f"   not published (profile): {', '.join(e['not_published'])}")
        print(f"   BLOCKED: {', '.join(e['blockers'])}" if e["blockers"] else "   ok to publish after the teacher's yes")


if __name__ == "__main__":
    main()
