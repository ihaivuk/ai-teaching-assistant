#!/usr/bin/env python3
"""Tests for students (Google Forms quizzes): brief for writing, check of the written test, answer key.

Usage:
  python3 scripts/quiz.py brief <class|grade> lesson <N> [--json]
  python3 scripts/quiz.py brief <class|grade> unit <N> [--from K] [--through L] [--choice-share P] [--json]
      what the test must be: sources (lesson.md of the lesson or of every lesson of the
      plan unit), counts from the profile (test_* fields), points, the AI salt plan
      (question numbers and techniques, random but reproducible), where to save it;
      --through L: the unit only up to plan lesson L (a revision lesson after the unit test is left out);
      the test then lives in the folder of lesson L; put "through": L into its test.json (also individual unit tests);
      --from K: the unit only from plan lesson K (the last lessons of a long unit); a test of its own next to the
      test of the whole unit: id unit-N-from-K, folder test-unit-N-from-K/; put "from": K into its test.json;
      --choice-share P: P % choice questions in this one test instead of the profile's test_choice_share
      (also for lesson and individual tests); put "choice_share": P into its test.json so check and key agree
  python3 scripts/quiz.py brief <class|grade> individual lesson|unit <N> [--date YYYY-MM-DD] [--student "<name>"] [--json]
      a test for one student (or a few) who did not write the test with the class: the counts of the
      lesson or unit test, its own salt plan, new questions (class_test: the class test to differ from),
      a folder of its own apart from the lessons: individual-tests/<semester>/grade-NN/lesson-NN-<date>/, unit-N-<date>/;
      --student "<surname and name>" (with a class, not a grade): the one student it is made for; put "student" of the
      brief into its test.json; the folder then ends with the name (semester-<date>_<Surname_Name>/)
  python3 scripts/quiz.py brief <class|grade> individual semester [--questions N] [--date YYYY-MM-DD] [--student "<name>"] [--json]
      an individual test over the whole semester: every lesson, a section per plan unit (like the family test,
      with the profile's choice share and points), folder individual-tests/<semester>/grade-NN/
      semester-<date>/; class_test: the family test of the grade, to differ from
  python3 scripts/quiz.py brief <class|grade> family [--questions N] [--semester S] [--json]
      the end-of-semester test for students in family (home) education: every lesson of the semester,
      one form section per plan unit, choice questions only; the number of questions is a target
      (profile test_family_questions, or --questions) with a range around it (data/config/family-test.md);
      lessons without lesson.md are listed in "missing". Not for tracks (ATA_TRACK).
  python3 scripts/quiz.py check <test.json>
      the written test against its brief and the rules; exit code 1 on errors
  python3 scripts/quiz.py key <test.json>
      the answer key for the teacher (.docx next to test.json, name from storage.md test_key_file)
Tests live with the lesson material (storage.md tests_dir): test/ of the lesson, or
test-unit-N/ in the folder of the last lesson of the unit. Family tests live apart from the lessons:
storage.md family_tests_dir (family-tests/<semester>/grade-NN/); their forms: drive-copy.md family_forms_dir.
Individual tests live apart from the lessons too: storage.md individual_tests_dir (individual-tests/<semester>/grade-NN/<test>/,
<test>: the test id without "individual-"; a test for a named student: <test>_<Surname_Name>, while its id and its
path in the registry have a short code of the name instead: no names in the repositories); only those of a track (ATA_TRACK) stay in its lesson folder (test-individual-<date>/).

Kinds of tests (name, form colour, form template, form title and file name templates): data/config/test-kinds.md.
test.json: {"grade", "kind": "lesson"|"unit"|"individual", "number": N, ["from": K,] ["through": L,] ["choice_share": P,] "title", "sections": [{"title", "questions": [
  {"n", "lesson", "type": "choice"|"open", "level": "easy"|"medium"|"hard", "text",
   "options": [...], "answer": <option index> | "<expected short sentence>",
   "criteria": "<open: what must be in the answer>", "points", "salt": null|"<technique>"}]}]}
"title": the short topic of the lesson (a unit test: the title of the unit), no number, class or kind of test:
the form title and file name are made from the templates of the kind (form_names).
An individual test also has "semester", "base" ("lesson"|"unit"|"semester") and "date" (YYYY-MM-DD, the --date of
its brief); a semester one also "target", and every section "unit" and "topics" (as a family test). An individual
test made for one student names them: "student": {"name": "<surname and name>", "class": "<class>"}:
the form then has no class and name fields, the student is named in its title and description instead
(student_form_title, student_file_name, description_individual_student of data/config/test-kinds.md).
A family test also has "semester" and "target" (the target it was written for; "number" is null),
and every section has "unit" (plan unit number) and "topics" (short topic lines shown to students).
No language-specific literals: labels come from data/config/reports.md, techniques
from data/config/test-salt.md.
"""
import hashlib
import json
import random
import re
import subprocess
import sys
import unicodedata
from datetime import date
from pathlib import Path

import lessons as L
import profiles as P
from lib import storage as ST
from lib import texts as TX

LEVELS = ("easy", "medium", "hard")
LESSON, UNIT, FAMILY, INDIVIDUAL = "lesson", "unit", "family", "individual"
SEMESTER = "semester"   # base of an individual test over the whole semester
KINDS = (LESSON, UNIT, FAMILY, INDIVIDUAL)
NO_LESSON = (FAMILY, INDIVIDUAL)   # written outside the lessons of the schedule: no lesson timing
KINDS_CONFIG = L.DATA / "config/test-kinds.md"
DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
FAMILY_CONFIG = L.DATA / "config/family-test.md"
GRADING_CONFIG = L.DATA / "config/grading.md"
VERBOSE_MIN_WORDS = 6   # test_option_style verbose: every option a full statement, read with attention
TRAP_MARK = re.compile(r"\[[^\]]{3,}\]")
# questions and options are shuffled in the form: a leading "1.", "2)", "No 3", "a)" in them means nothing to students
NUMBERED = re.compile(r"^\s*(?:\u2116\s*\d+|\d+\s*[.)]|\(\d+\))(?:\s|$)")
LETTERED = re.compile(r"^\s*\(?[^\W\d_]\)(?:\s|$)")
# code in a question: indented with spaces only, INDENT per level, at most MAX_LEVELS levels (gforms.py keeps them visible)
INDENT, MAX_LEVELS = 4, 2
# what is left of a code line without its strings and comments has no letters of the students' language (non-ASCII)
CODE_STRINGS = re.compile(r"'[^']*'|\"[^\"]*\"|\u00ab[^\u00bb]*\u00bb|#.*$")


def labels():
    return {r[0]: r[1] for r in L.table_rows((L.DATA / "config/reports.md").read_text(encoding="utf-8")) if len(r) > 1}


KIND_KEYS = ("name", "color", "color_name", "template", "skill", "form_title", "file_name")
# placeholders of the form title and file name templates; a family test has no title, lesson or unit of its own
NAME_FIELDS = ("grade", "kind", "title", "lesson", "unit", "unit_title", "date")
STUDENT_FIELDS = ("name", "class")   # an individual test naming its student: placeholders of the student templates
FAMILY_NAME_FIELDS = ("grade", "kind", "date")


def kinds():
    """data/config/test-kinds.md: kind -> {name, color, color_name, template, skill, form_title, file_name}
    (table columns by position)."""
    if not KINDS_CONFIG.exists():
        return {}
    keys = KIND_KEYS
    return {r[0]: dict(zip(keys, r[1:])) for r in L.table_rows(KINDS_CONFIG.read_text(encoding="utf-8")) if len(r) > 5}


def kinds_config():
    """Front matter of data/config/test-kinds.md, with the form description of every kind ("descriptions") and the
    warning about traps for AI ("ai_notice")."""
    if not KINDS_CONFIG.exists():
        return {"descriptions": {}, "ai_notice": ""}
    text = KINDS_CONFIG.read_text(encoding="utf-8")
    fm = L.frontmatter(text)
    fm["descriptions"] = {k: section_text(text, fm.get(f"description_{k}", "")) for k in KINDS if fm.get(f"description_{k}")}
    fm["ai_notice"] = section_text(text, fm["description_ai_notice"]) if fm.get("description_ai_notice") else ""
    return fm


def kind_name(kind):
    return kinds().get(kind, {}).get("name") or kind


def name_fields(b, title=""):
    """Values of the placeholders of the form name templates for a brief; title: the title of test.json."""
    unit = b.get("unit") or [None, ""]
    lessons = [s["lesson"] for s in b.get("sources", [])]
    return {"grade": b["grade"], "kind": kind_name(b["kind"]), "title": title, "lesson": lessons[-1] if lessons else 0,
            "unit": unit[0] if unit[0] is not None else "", "unit_title": unit[1] or "",
            "date": date.fromisoformat(b.get("date") or date.today().isoformat())}


def form_names(b, title="", student=None):
    """(form title for the students, file name of the form on Google Drive): the form_title and file_name
    templates of the kind in data/config/test-kinds.md, the one place for the names of all forms;
    student ({"name", "class"} of an individual test): student_form_title and student_file_name of its front matter."""
    k = kinds().get(b["kind"], {})
    fields = name_fields(b, title)
    if student:
        fm = kinds_config()
        k = {key: fm.get(f"student_{key}") for key in ("form_title", "file_name")}
        fields.update({f: student.get(f, "") for f in STUDENT_FIELDS})
    out = []
    for key in ("form_title", "file_name"):
        if not k.get(key):
            sys.exit(f"No {'student_' if student else ''}{key} template for '{b['kind']}' in {KINDS_CONFIG}")
        text = " ".join(k[key].format(**fields).split())
        out.append(text.replace("/", "-") if key == "file_name" else text)
    return tuple(out)


def params(settings):
    """Test parameters of a class with numbers and flags parsed."""
    t = settings["test"]
    out = {k: int(v) for k, v in t.items() if isinstance(v, str) and v.isdigit()}
    out.update({k: v == "true" for k, v in t.items() if v in ("true", "false")})
    out["ai_salt"] = t.get("ai_salt") or []
    out["option_style"] = t.get("option_style") or "plain"
    return out


def section_text(text, heading):
    """Raw text under '## heading' up to the next '## ' heading, stripped."""
    body = re.sub(r"^---\n.*?\n---\n", "", text, flags=re.S)
    m = re.search(rf"^##\s+{re.escape(heading)}\s*$(.*?)(?=^##\s|\Z)", body, re.M | re.S)
    return m[1].strip() if m else ""


def family_config():
    """data/config/family-test.md: front matter (numbers of the family test; message templates by section)."""
    if not FAMILY_CONFIG.exists():
        sys.exit(f"No {FAMILY_CONFIG}: create it from docs/FORMAT.md")
    text = FAMILY_CONFIG.read_text(encoding="utf-8")
    fm = L.frontmatter(text)
    return fm


def scale_max():
    """Highest grade of a test (data/config/grading.md), the same number test_grading.py uses."""
    return int(L.frontmatter(GRADING_CONFIG.read_text(encoding="utf-8")).get("scale_max", 12))


def spread(target, n, least):
    """target questions over n lessons as evenly as possible, at least `least` each."""
    return [max(least, (i + 1) * target // n - i * target // n) for i in range(n)]


def student_slug(student):
    """The name of the student of an individual test as part of a folder name (Surname_Name), '' without a student."""
    name = str(student.get("name") or "") if isinstance(student, dict) else ""
    return "_".join(re.sub("['`/:\u2019\u02bc]", "", unicodedata.normalize("NFC", name)).split())


def student_tag(slug):
    """Short code of a student's name for test ids and the registry (data/ is a repository: no names there)."""
    return hashlib.sha256(unicodedata.normalize("NFC", slug).encode("utf-8")).hexdigest()[:4]


def registry_folder(b):
    """The folder of a test as the registry keeps it: <test>-<code> instead of <test>_<Surname_Name>."""
    folder, slug = Path(b["dir"]), student_slug(b.get("student"))
    return folder.with_name(f"{folder.name.removesuffix('_' + slug)}-{student_tag(slug)}") if slug else folder


def find_folder(path):
    """The folder of a test by its registry path: with the name of the student when the path has the code of one."""
    path = Path(path)
    m = re.fullmatch(r"(.+)-([0-9a-f]{4})", path.name)
    if m and not path.exists() and path.parent.is_dir():
        for d in sorted(path.parent.iterdir()):
            if d.name.startswith(m[1] + "_") and student_tag(d.name[len(m[1]) + 1:]) == m[2]:
                return d
    return path


def test_folder(sem, pfm, last_lesson, test_name, individual_id=None, student=None):
    """Folder of a test: in the folder of the lesson it belongs to (storage.md tests_dir); with individual_id (the id
    of an individual test) apart from the lessons (storage.md individual_tests_dir); the student it is made for ends its name."""
    layout = P.Layout(sem)
    fm, _ = ST.storage()
    grade = f"{int(pfm['grade']):02d}"
    separate = layout.separate_dir(pfm, last_lesson)  # a parallel kept apart: the test goes into its lesson folder
    if separate:
        folder = separate / test_name
    elif individual_id:
        if not fm.get("individual_tests_dir"):
            sys.exit("No individual_tests_dir in data/config/storage.md")
        folder = layout.root / fm["individual_tests_dir"].format(semester=sem, grade=grade, test=individual_id.removeprefix(f"{INDIVIDUAL}-"))
    else:
        folder = layout.root / fm["tests_dir"].format(semester=sem, grade=grade, lesson=f"{last_lesson:02d}", test=test_name)
    if student_slug(student):
        folder = folder.with_name(f"{folder.name}_{student_slug(student)}")
    return layout, fm, folder


def family_brief(who, target=None, sem=None):
    """The end-of-semester test of family education: every lesson, a section per unit, choice questions only."""
    if L.TRACK:
        sys.exit("Family tests are not for tracks (ATA_TRACK): run without it")
    sem = L.pick_semester(sem)
    pfm, topics = P.locate(who, sem)
    settings = P.resolve(who)
    p = params(settings)
    cfg = family_config()
    lessons = sorted(topics)
    if not lessons:
        sys.exit(f"No lessons in the plan of grade {pfm['grade']} ({sem})")
    target = int(target or p.get("family_questions") or 0)
    if target <= 0:
        sys.exit("No target number of questions: test_family_questions in the profile, or --questions N")
    least, tol = int(cfg.get("min_per_lesson", 1)), int(cfg.get("tolerance", 20))
    per = spread(target, len(lessons), least)
    floor_all = least * len(lessons)
    lo = max(floor_all, target - target * tol // 100)
    hi = max(floor_all, target + -(-target * tol // 100))
    layout = P.Layout(sem)
    fm, _ = ST.storage()
    if not fm.get("family_tests_dir"):
        sys.exit("No family_tests_dir in data/config/storage.md")
    # apart from the lesson folders: family_tests_dir of storage.md (family-tests/<semester>/grade-NN/)
    folder = layout.root / fm["family_tests_dir"].format(semester=sem, grade=f"{int(pfm['grade']):02d}")
    units, sources, missing = [], [], []
    for k, count in zip(lessons, per):
        unit = topics[k][0] or (0, "")
        if not units or units[-1]["unit"] != unit[0]:
            units.append({"unit": unit[0], "title": unit[1], "lessons": []})
        units[-1]["lessons"].append(k)
        base = layout.base(pfm, topics, k)
        exists = Path(base["base_files"]["lesson"]).exists()
        if not exists:
            missing.append(k)
        sources.append({"lesson": k, "unit": unit[0], "topic": L.real_topic(pfm, topics, k)[0] or topics[k][1],
                        "lesson_md": base["base_files"]["lesson"], "exists": exists, "questions": count})
    salt = {"share": p["ai_salt_share"], "techniques": p["ai_salt"]} if p["ai_salt"] else None
    return {"id": FAMILY, "semester": sem, "grade": int(pfm["grade"]), "classes": pfm["classes"], "kind": FAMILY, "number": None,
            "unit": None, "units": units, "sources": sources, "missing": missing, "params": p,
            "counts": {"target": target, "min": lo, "max": hi, "total": sum(per), "choice": sum(per), "open": 0,
                       "hard": round(target * p["hard_share"] / 100)},
            "points": {"choice": int(cfg.get("points", 1)), "open": None},
            "salt_plan": [], "salt": salt, "scale_max": scale_max(), "min_per_lesson": least,
            "title": form_names({"grade": int(pfm["grade"]), "kind": FAMILY})[0],
            "rules": settings["rules"].get("gforms_test", []) + settings["rules"].get("general", []),
            "dir": str(folder), "files": {"test": str(folder / "test.json"), "key": str(folder / fm.get("test_key_file", "key.docx"))}}


def brief(who, kind, number, sem=None, target=None, base=None, day=None, choice_share=None, through=None, start=None, student=None):
    """Everything the writer of a test needs to know; choice_share: % of choice questions of this one test
    instead of the profile's test_choice_share (lesson, unit and individual tests; test.json keeps it);
    through: a unit test (class or individual) only up to this plan lesson (test.json keeps it);
    start: a unit test only from this plan lesson ("from" in test.json);
    student: {"name", "class"} of the one student an individual test is made for (test.json keeps it)."""
    if kind == FAMILY:
        return family_brief(who, target, sem)
    if kind == INDIVIDUAL and base == SEMESTER:
        return semester_brief(who, target, sem, day, choice_share, student)
    if kind == INDIVIDUAL:
        return individual_brief(who, base, number, sem, day, choice_share, through, start, student)
    if kind not in (LESSON, UNIT):
        sys.exit(f"Unknown kind of test '{kind}': {', '.join(KINDS)} (data/config/test-kinds.md)")
    return class_brief(who, kind, number, sem, choice_share=choice_share, through=through, start=start)


def individual_brief(who, base, number, sem=None, day=None, choice_share=None, through=None, start=None, student=None):
    """A test for one student who missed the class test: the lesson or unit test with its own id, folder and salt."""
    if base not in (LESSON, UNIT):
        sys.exit("An individual test is for a lesson or a unit: individual lesson|unit <N>")
    day = day or date.today().isoformat()
    if not DAY.fullmatch(str(day)):
        sys.exit(f"--date needs YYYY-MM-DD (got {day})")
    b = class_brief(who, base, number, sem, suffix=f"{INDIVIDUAL}-{day}", choice_share=choice_share, through=through, start=start,
                    student=student)
    pfm, _ = P.locate(who, b["semester"])
    class_test = test_folder(b["semester"], pfm, b["sources"][-1]["lesson"], test_name_of(base, number, start))[2] / "test.json"
    b.update(kind=INDIVIDUAL, base=base, date=day, student=student, class_test=str(class_test) if class_test.exists() else None)
    return b


def semester_brief(who, target=None, sem=None, day=None, choice_share=None, student=None):
    """An individual test over the whole semester: the lessons, units and number of questions of the family
    test, the choice share and points of the profile, its own folder apart from the lessons."""
    day = day or date.today().isoformat()
    if not DAY.fullmatch(str(day)):
        sys.exit(f"--date needs YYYY-MM-DD (got {day})")
    b = family_brief(who, target, sem)
    family_test = Path(b["files"]["test"])
    pfm, _ = P.locate(who, b["semester"])
    p = dict(b["params"], choice_share=int(choice_share)) if choice_share is not None else b["params"]
    if not 0 <= p["choice_share"] <= 100:
        sys.exit(f"choice share must be 0..100 (got {p['choice_share']})")
    test_id = f"{INDIVIDUAL}-{SEMESTER}-{day}"
    layout, fm, folder = test_folder(b["semester"], pfm, b["sources"][-1]["lesson"], f"test-{SEMESTER}-{INDIVIDUAL}-{day}", test_id,
                                     student)
    if student_slug(student):
        test_id += "-" + student_tag(student_slug(student))
    c = b["counts"]
    choice = round(c["total"] * p["choice_share"] / 100)
    b.update(id=test_id, kind=INDIVIDUAL, base=SEMESTER, date=day, student=student, params=p, title=None,
             counts=dict(c, choice=choice, open=c["total"] - choice),
             points={"choice": p["points_choice"], "open": p["points_open"]},
             class_test=str(family_test) if family_test.exists() else None,
             dir=str(folder), files={"test": str(folder / "test.json"), "key": str(folder / fm.get("test_key_file", "key.docx"))})
    return b


def semesterly(b):
    """A test over the whole semester (family, individual semester): a section per unit, a range of questions."""
    return b["kind"] == FAMILY or b.get("base") == SEMESTER


def test_name_of(kind, number, start=None):
    """Folder of a class test: test/ of the lesson, test-unit-N/ of the last lesson of the unit
    (test-unit-N-from-K/: the unit only from lesson K)."""
    if kind == LESSON:
        return "test"
    return f"test-unit-{number}" + (f"-from-{int(start)}" if start is not None else "")


def class_brief(who, kind, number, sem=None, suffix="", choice_share=None, through=None, start=None, student=None):
    """Brief of a lesson or unit test; suffix: an individual test of the same lesson or unit (id and folder);
    choice_share: % of choice questions of this test instead of the profile's;
    through: a unit test only up to this plan lesson (the folder is then that lesson's);
    start: a unit test only from this plan lesson (its own id and folder, apart from the test of the whole unit)."""
    sem = L.pick_semester(sem)
    pfm, topics = P.locate(who, sem)
    settings = P.resolve(who)
    p = params(settings)
    if choice_share is not None:
        if not 0 <= int(choice_share) <= 100:
            sys.exit(f"choice share must be 0..100 (got {choice_share})")
        p = dict(p, choice_share=int(choice_share))
    if kind == "lesson":
        lessons = [number] if number in topics else []
        unit = topics[number][0] if lessons else None
        total = p["questions_lesson"]
    else:
        lessons = sorted(k for k, v in topics.items() if v[0] and v[0][0] == number)
        if through is not None and lessons:
            if int(through) not in lessons:
                sys.exit(f"--through {through}: not a lesson of unit {number} ({lessons[0]}..{lessons[-1]})")
            lessons = [k for k in lessons if k <= int(through)]
        if start is not None and lessons:
            if int(start) not in lessons:
                sys.exit(f"--from {start}: not a lesson of unit {number} ({lessons[0]}..{lessons[-1]})")
            lessons = [k for k in lessons if k >= int(start)]
        unit = topics[lessons[0]][0] if lessons else None
        total = p["questions_per_lesson"] * len(lessons)
    if not lessons:
        sys.exit(f"No {kind} {number} in the plan of grade {pfm['grade']} ({sem})")
    if through is not None and kind != UNIT:
        sys.exit("--through is for a unit test")
    if start is not None and kind != UNIT:
        sys.exit("--from is for a unit test")
    test_id = f"{kind}-{number:02d}" if kind == "lesson" else f"{kind}-{number}"
    if start is not None:
        test_id += f"-from-{int(start)}"
    # next to the lesson material: test/ of the lesson, or test-unit-N/ of the last lesson of the unit
    test_name = test_name_of(kind, number, start)
    if suffix:   # an individual test: individual-lesson-09-<date>, folder lesson-09-<date>/ (a track: test-individual-<date>/)
        test_id, test_name = f"{INDIVIDUAL}-{test_id}-{suffix.split('-', 1)[1]}", f"{test_name}-{suffix}"
    layout, fm, folder = test_folder(sem, pfm, lessons[-1], test_name, test_id if suffix else None, student if suffix else None)
    if suffix and student_slug(student):   # two students on one day: an id, a registry row and salt of their own
        test_id += "-" + student_tag(student_slug(student))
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
            "from": int(start) if start is not None else None, "through": int(through) if through is not None else None,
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
    family = b["kind"] == FAMILY
    if [q.get("n") for q in qs] != list(range(1, len(qs) + 1)):
        errors.append("questions must be numbered 1, 2, 3, ... across sections")
    errors += student_problems(test, b)
    if semesterly(b):
        errors += family_problems(test, b, qs)
    else:
        if len(qs) != c["total"]:
            errors.append(f"{len(qs)} questions, the brief asks for {c['total']}")
        kinds = [q.get("type") for q in qs]
        if kinds.count("choice") != c["choice"] or kinds.count("open") != c["open"]:
            errors.append(f"{kinds.count('choice')} choice / {kinds.count('open')} open, the brief asks for {c['choice']} / {c['open']}")
        hard = sum(q.get("level") == "hard" for q in qs)
        if abs(hard - c["hard"]) > 1:
            errors.append(f"{hard} hard questions, the brief asks for about {c['hard']}")
    if b.get("base", b["kind"]) == UNIT:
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
        for problem in (indent_problem(str(q.get("text", ""))), separation_problem(str(q.get("text", "")))):
            if problem:
                errors.append(f"{where}: {problem}")
        if q.get("type") == "choice":
            opts = q.get("options") or []
            if len(opts) != b["params"]["choice_options"]:
                errors.append(f"{where}: {len(opts)} options, must be {b['params']['choice_options']}")
            if len({re.sub(r'\s+', ' ', str(o)).strip().lower() for o in opts}) != len(opts) or not all(str(o).strip() for o in opts):
                errors.append(f"{where}: options must be different and not empty")
            if any(NUMBERED.match(str(o)) or LETTERED.match(str(o)) for o in opts):
                errors.append(f"{where}: options start with a number or letter (they are shuffled in the form)")
            if b["params"].get("option_style") == "verbose" and opts:
                words = [len(str(o).split()) for o in opts]
                if min(words) < VERBOSE_MIN_WORDS:
                    errors.append(f"{where}: verbose options (test_option_style) need at least {VERBOSE_MIN_WORDS} words each")
                elif min(words) * 2 < max(words):
                    errors.append(f"{where}: verbose options must be alike in length (the shortest at least half the longest)")
            if not (isinstance(q.get("answer"), int) and 0 <= q["answer"] < len(opts)):
                errors.append(f"{where}: answer must be the index of the correct option")
            if q.get("points") != b["points"]["choice"]:
                errors.append(f"{where}: points must be {b['points']['choice']}")
        elif q.get("type") == "open":
            if not str(q.get("answer", "")).strip() or not str(q.get("criteria", "")).strip():
                errors.append(f"{where}: open questions need the expected answer and criteria")
            if q.get("points") != b["points"]["open"]:
                errors.append(f"{where}: points must be {b['points']['open']}")
        if semesterly(b):
            allowed = (b["salt"] or {}).get("techniques", [])
            if q.get("salt") is not None and q.get("salt") not in allowed:
                errors.append(f"{where}: salt must be one of {allowed or 'none'} (got {q.get('salt')})")
        elif q.get("salt") != plan.get(n):
            errors.append(f"{where}: salt must be {plan.get(n)} (got {q.get('salt')})")
        if q.get("salt") == "marked_trap" and not TRAP_MARK.search(str(q.get("text", ""))):
            errors.append(f"{where}: marked_trap needs a [bracketed] insert in the text")
    if b.get("class_test"):
        errors += repeated_problems(qs, b["class_test"])
    student_text = " ".join([test.get("title", "")] + [s.get("title", "") for s in test.get("sections", [])]
                          + [str(t) for s in test.get("sections", []) for t in s.get("topics") or []]
                          + [str(q.get("text", "")) for q in qs] + [str(o) for q in qs for o in q.get("options") or []])
    if TX.SECTION_SIGN in student_text:
        errors.append("textbook references (paragraph sign) in the test")
    found = TX.class_and_date_mentions(student_text)
    if found:
        errors.append("class names or dates in the test: " + ", ".join(found))
    classroom_fm = L.frontmatter(L.CLASSROOM.read_text(encoding="utf-8"))
    programs = TX.program_problems(student_text, classroom_fm, settings)
    if programs:
        errors.append("programs not in the classroom: " + ", ".join(programs))
    # every kind: each question stands on its own and the order is shuffled (test-kinds.md reference_phrases)
    refs = [ph for ph in kinds_config().get("reference_phrases", []) if ph and ph.casefold() in student_text.casefold()]
    if refs:
        errors.append("references to materials in the test (every question stands on its own): " + ", ".join(refs))
    if family:
        named = program_names(student_text, classroom_fm, settings)
        if named:
            errors.append("program names in a family test (no programs or environments): " + ", ".join(named))

    return errors


def plain(text):
    return re.sub(r"\s+", " ", str(text)).strip().casefold()


def repeated_problems(qs, class_test):
    """An individual test asks new questions: none with the text of a question of the class test."""
    try:
        seen = {plain(q.get("text", "")) for q in questions(json.loads(Path(class_test).read_text(encoding="utf-8")))}
    except (OSError, ValueError):
        return []
    same = [str(q.get("n")) for q in qs if plain(q.get("text", "")) in seen]
    return [f"questions of the class test repeated (an individual test asks new ones): {', '.join(same)}"] if same else []


def indent_problem(text):
    """What is wrong with the indentation of the code lines of a question text (after its first line), or ''."""
    for line in text.split("\n")[1:]:
        lead = line[:len(line) - len(line.lstrip())]
        if not lead or not line.strip():
            continue
        if lead.strip(" "):
            return "indent code with spaces only (no tabs or other blanks)"
        if len(lead) % INDENT or len(lead) > INDENT * MAX_LEVELS:
            return f"indent code by {INDENT} spaces per level, at most {MAX_LEVELS} levels"
    return ""


def is_code(line):
    """A line of code: not empty, and no letters of the students' language outside its strings and comments."""
    rest = CODE_STRINGS.sub("", line)
    return bool(line.strip()) and not any(c.isalpha() and ord(c) > 127 for c in rest)


def separation_problem(text):
    """'' if every code fragment of a question text has an empty line between it and the text above and below.
    The first line is the title of the form item: text even when it looks like code."""
    lines = text.strip().split("\n")
    kinds = ["text"] + [("code" if is_code(x) else "text") if x.strip() else None for x in lines[1:]]
    if any(a and b and a != b for a, b in zip(kinds, kinds[1:])):
        return "separate code from the text with an empty line above and below"
    return ""


def student_problems(test, b):
    """The student an individual test names (optional): a name and one of the classes of the test."""
    st = test.get("student")
    if st is None:
        return []
    if b["kind"] != INDIVIDUAL:
        return ["only an individual test names its student"]
    if not isinstance(st, dict) or not str(st.get("name", "")).strip():
        return ['student must be {"name": ..., "class": ...}']
    if st.get("class") not in b["classes"]:
        return [f"student class must be one of {', '.join(b['classes'])} (got {st.get('class')})"]
    return []


def family_problems(test, b, qs):
    """Counts and structure of a test over the semester: range, every lesson covered, a section per unit;
    a family test: choice only; an individual semester test: the choice share of the brief."""
    errors = []
    c = b["counts"]
    if not c["min"] <= len(qs) <= c["max"]:
        errors.append(f"{len(qs)} questions, the brief asks for {c['min']}..{c['max']} (target {c['target']})")
    if b["kind"] == FAMILY and any(q.get("type") != "choice" for q in qs):
        errors.append("a family test has choice questions only")
    if b["kind"] != FAMILY:
        choice = sum(q.get("type") == "choice" for q in qs)
        want = round(len(qs) * b["params"]["choice_share"] / 100)
        if abs(choice - want) > 1:
            errors.append(f"{choice} choice questions, the brief asks for about {want} ({b['params']['choice_share']}%)")
    least = b["min_per_lesson"]
    for src in b["sources"]:
        got = sum(q.get("lesson") == src["lesson"] for q in qs)
        if got < least:
            errors.append(f"lesson {src['lesson']}: {got} questions, at least {least}")
    known = {src["lesson"] for src in b["sources"]}
    strays = sorted({str(q.get("lesson")) for q in qs if q.get("lesson") not in known})
    if strays:
        errors.append("questions of lessons not in the plan: " + ", ".join(strays))
    sections = test.get("sections", [])
    if [s.get("unit") for s in sections] != [u["unit"] for u in b["units"]]:
        errors.append("sections must follow the plan units in order: " + ", ".join(str(u["unit"]) for u in b["units"]))
    for s, u in zip(sections, b["units"]):
        if not str(s.get("title", "")).strip():
            errors.append(f"section of unit {u['unit']}: no title")
        if not [t for t in s.get("topics") or [] if str(t).strip()]:
            errors.append(f"section of unit {u['unit']}: no topics for students")
        wrong = sorted({q.get("n") for q in s.get("questions", []) if q.get("lesson") not in u["lessons"]})
        if wrong:
            errors.append(f"section of unit {u['unit']}: questions of other units: " + ", ".join(map(str, wrong)))
    hard = sum(q.get("level") == "hard" for q in qs)
    want = round(len(qs) * b["params"]["hard_share"] / 100)
    if abs(hard - want) > 2:
        errors.append(f"{hard} hard questions, the brief asks for about {want}")
    salted = sum(q.get("salt") is not None for q in qs)
    want = round(len(qs) * b["salt"]["share"] / 100) if b["salt"] else 0
    if abs(salted - want) > (1 if b["salt"] else 0):
        errors.append(f"{salted} questions with salt, the brief asks for about {want}")
    return errors


def program_names(text, classroom_fm, settings):
    """Any program named in a text: known programs and the programs of the classroom (case-sensitive, whole words)."""
    names = list(classroom_fm.get("known_programs", []))
    for prog in settings["classroom"]["programs"]:
        cells = list(prog.values())
        if len(cells) > 1:
            names.append(cells[1].split(",")[0].strip())
    return sorted({n for n in names if n and re.search(rf"(?<!\w){re.escape(n)}(?!\w)", text)})


PYTHON = re.compile(r"\b(print|input|def|elif|range|len|chr|ord|for|while|if)\b.*:\s*$|\b(print|input|def|elif|range)\(", re.M)
PASCAL = re.compile(r"(?i)\b(begin|end|writeln|readln|var|program)\b|:=")


def code_lang(lines):
    """Language of a code fragment for build_task_doc.js highlighting: pascal, python or None."""
    text = "\n".join(lines)
    return "pascal" if PASCAL.search(text) else "python" if PYTHON.search(text) else None


def segments(lines):
    """Lines of a question text after its first line: runs of ("text"|"code", [lines]), split at empty lines."""
    out = []
    for line in lines:
        if not line.strip():
            out.append(None)
            continue
        kind = "code" if is_code(line) else "text"
        if out and out[-1] and out[-1][0] == kind:
            out[-1][1].append(line)
        else:
            out.append((kind, [line]))
    return [s for s in out if s]


def answer_blocks(test):
    """build_task_doc.js blocks of the answers of a test for the teacher (the answer key file and the tests
    documents of test_links.py): the summary table first, then every question in a frame (its first line as the
    title; level, points and salt), its text and code apart, the options with the right one highlighted, or the
    expected answer and the criteria of an open question. Options are shuffled in the form: named by text."""
    t = labels()
    level = {lv: t.get(f"level_{lv}", lv) for lv in LEVELS}
    salt_names = {r[0]: r[1] for r in L.table_rows((L.DATA / "config/test-salt.md").read_text(encoding="utf-8")) if len(r) > 1}
    short = lambda text: text if len(text) <= 60 else text[:57] + "..."
    summary = [["N", t.get("key_correct", "answer"), t.get("key_points", "points"), t.get("key_level", "level"), t.get("key_salt", "salt")]]
    blocks = []
    for s in test["sections"]:
        if s.get("title") and len(test["sections"]) > 1:
            blocks.append({"heading": s["title"]})
        for q in s["questions"]:
            lines = str(q["text"]).strip("\n").split("\n")
            salt = salt_names.get(q.get("salt"), q.get("salt")) if q.get("salt") else ""
            meta = [f"{t.get('key_level', 'level')}: {level[q['level']]}", f"{t.get('key_points', 'points')}: {q['points']}"]
            if salt:
                meta.append(f"{t.get('key_salt', 'salt')}: {salt}")
            blocks.append({"memo": {"title": f"{q['n']}. {lines[0].strip()}", "lines": [" \u00b7 ".join(meta)]}})
            for kind, part in segments(lines[1:]):
                if kind == "code":
                    lang = code_lang(part)
                    blocks.append({"code": part, **({"lang": lang} if lang else {})})
                else:
                    blocks.append({"text": " ".join(x.strip() for x in part)})
            if q["type"] == "choice":
                notes = [f"\u27e6\u2714 {o}\u27e7" if i == q["answer"] else o for i, o in enumerate(q["options"])]
                right = q["options"][q["answer"]]
            else:
                notes = [f"{t.get('key_expected', 'expected')}: {q['answer']}", f"{t.get('key_criteria', 'criteria')}: {q['criteria']}"]
                right = q["answer"]
            blocks.append({"notes": notes})
            summary.append([str(q["n"]), short(str(right)), str(q["points"]), level[q["level"]], salt])
    total = sum(q["points"] for q in questions(test))
    return [{"heading": t.get("key_summary", "summary"), "text": f"{t.get('key_total', 'total')}: {total}",
             "table": summary, "widths": [600, 4438, 900, 1500, 2200]}] + blocks


def key_document(test, b):
    """build_task_doc.js JSON of the answer key file: the answers as in the tests documents (answer_blocks)."""
    t = labels()
    kind = kind_name(b["kind"])
    st = test.get("student") if student_slug(test.get("student")) else None   # made for one student: their class and name
    who = f"{st.get('class')} {t.get('grade_word', '')}, {st['name']}" if st else f"{b['grade']} {t.get('grade_word', '')}"
    return {"header_lines": [who.strip(), kind],
            "title": f"{t.get('key_title', 'key')}: {test['title']}", "blocks": answer_blocks(test)}


def build_key(test, b, out):
    return build_doc(key_document(test, b), out)


def build_doc(doc, out):
    """A .docx from build_task_doc.js JSON (skills/lesson-core/scripts)."""
    import os
    import tempfile
    script = Path(__file__).resolve().parent.parent / "skills/lesson-core/scripts/build_task_doc.js"
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False)
    npm_root = subprocess.run(["npm", "root", "-g"], capture_output=True, text=True).stdout.strip()
    r = subprocess.run(["node", str(script), f.name, str(out)], capture_output=True, text=True,
                       env=dict(os.environ, NODE_PATH=npm_root))
    Path(f.name).unlink()
    if r.returncode != 0:
        sys.exit("build_task_doc.js failed: " + r.stderr.strip()[-300:])
    return out


def load_loose(path):
    """(test, brief) like load; a family test of a grade with no plan or profile now (it was written earlier)
    gets a minimal brief from test.json: enough for its names, notes and answers."""
    try:
        return load(path)[:2]
    except SystemExit:
        test = json.loads(Path(path).read_text(encoding="utf-8"))
        if test.get("kind") != FAMILY:
            raise
        sem = test.get("semester") or L.pick_semester()
        return test, {"id": FAMILY, "semester": sem, "grade": int(test["grade"]), "classes": [], "kind": FAMILY, "number": None,
                      "unit": None, "units": [], "sources": [], "scale_max": scale_max(), "dir": str(Path(path).parent),
                      "params": {"choice_options": max((len(q.get("options") or []) for q in questions(test)), default=0)}}


def load(path):
    test = json.loads(Path(path).read_text(encoding="utf-8"))
    who = str(test["grade"])
    number = None if test.get("number") is None else int(test["number"])
    return (test, brief(who, test["kind"], number, test.get("semester"), test.get("target"), test.get("base"), test.get("date"),
                        test.get("choice_share"), test.get("through"), test.get("from"), test.get("student")), P.resolve(who))


def print_family(b):
    c = b["counts"]
    print(f"{b['id']} grade {b['grade']} ({', '.join(b['classes'])}), {b['semester']}: target {c['target']} questions "
          f"(allowed {c['min']}..{c['max']}), all choice with {b['params']['choice_options']} options, "
          f"about {c['hard']} hard; {len(b['units'])} sections")
    for u in b["units"]:
        print(f"  unit {u['unit']}: lessons {', '.join(map(str, u['lessons']))}  {u['title'][:60]}")
    for s in b["sources"]:
        print(f"    lesson {s['lesson']}: ~{s['questions']} q, {'ok' if s['exists'] else 'NO lesson.md'}  {s['topic'][:60]}")
    if b["missing"]:
        print("  missing lesson.md (lesson-content first): " + ", ".join(map(str, b["missing"])))
    salt = b["salt"]
    print("  salt: " + (f"{salt['share']}% of the questions, {', '.join(salt['techniques'])}" if salt else "none"))
    print("  save to " + b["files"]["test"])


def main():
    argv = sys.argv[1:]
    as_json = "--json" in argv
    args = [a for a in argv if a != "--json"]
    sem, args = L.take_option(args, "--semester")
    questions_n, args = L.take_option(args, "--questions")
    day, args = L.take_option(args, "--date")
    share, args = L.take_option(args, "--choice-share")
    name, args = L.take_option(args, "--student")
    if name is not None and (args[2:3] != [INDIVIDUAL] or not student_slug({"name": name}) or args[1].isdigit()):
        sys.exit('--student "<surname and name>" is for an individual test and needs the class of the student, not a grade')
    student = {"name": " ".join(name.split()), "class": args[1]} if name is not None else None
    through, args = L.take_option(args, "--through")
    if through is not None and not through.isdigit():
        sys.exit("--through needs a plan lesson number")
    start, args = L.take_option(args, "--from")
    if start is not None and not start.isdigit():
        sys.exit("--from needs a plan lesson number")
    if questions_n is not None and not questions_n.isdigit():
        sys.exit("--questions needs a number")
    if share is not None and not share.isdigit():
        sys.exit("--choice-share needs a number 0..100")
    if len(args) == 3 and args[0] == "brief" and args[2] == FAMILY:
        b = brief(args[1], FAMILY, None, sem, int(questions_n) if questions_n else None)
        if as_json:
            print(json.dumps(b, ensure_ascii=False, indent=1))
        else:
            print_family(b)
    elif len(args) == 4 and args[0] == "brief" and args[2] == INDIVIDUAL and args[3] == SEMESTER:
        b = brief(args[1], INDIVIDUAL, None, sem, int(questions_n) if questions_n else None, base=SEMESTER, day=day,
                  choice_share=int(share) if share is not None else None, student=student)
        if as_json:
            print(json.dumps(b, ensure_ascii=False, indent=1))
        else:
            print_family(b)
            print(f"  {b['counts']['choice']} choice / {b['counts']['open']} open (about); points "
                  f"{b['points']['choice']}/{b['points']['open']}")
            print("  class test (ask other questions): " + (b["class_test"] or "none"))
    elif (len(args) == 4 and args[0] == "brief" and args[2] in (LESSON, UNIT) and args[3].isdigit()) or \
            (len(args) == 5 and args[0] == "brief" and args[2] == INDIVIDUAL and args[3] in (LESSON, UNIT) and args[4].isdigit()):
        b = brief(args[1], args[2], int(args[-1]), sem, base=args[3] if args[2] == INDIVIDUAL else None, day=day,
                  choice_share=int(share) if share is not None else None, through=int(through) if through is not None else None,
                  start=int(start) if start is not None else None, student=student)
        if as_json:
            print(json.dumps(b, ensure_ascii=False, indent=1))
            return
        c = b["counts"]
        print(f"{b['id']} grade {b['grade']} ({', '.join(b['classes'])}): {c['total']} questions, {c['choice']} choice, "
              f"{c['open']} open, about {c['hard']} hard; points {b['points']['choice']}/{b['points']['open']}")
        for s in b["sources"]:
            print(f"  lesson {s['lesson']}: {s['questions']} q, {'ok' if s['exists'] else 'NO lesson.md'}  {s['topic'][:60]}")
        print("  salt: " + (", ".join(f"{s['n']}:{s['salt']}" for s in b["salt_plan"]) or "none"))
        if b["kind"] == INDIVIDUAL:
            print("  class test (ask other questions): " + (b["class_test"] or "none"))
        print("  save to " + b["files"]["test"])
    elif len(args) == 2 and args[0] == "check":
        test, b, settings = load(args[1])
        errors = check(test, b, settings)
        for e in errors:
            print("ERROR", e)
        print(f"{len(errors)} error(s)")
        sys.exit(1 if errors else 0)
    elif len(args) == 2 and args[0] == "key":
        try:
            test, b, settings = load(args[1])
        except SystemExit:   # a family test of a grade with no plan now: the key from test.json alone, unchecked
            (test, b), settings = load_loose(args[1]), None
        errors = check(test, b, settings) if settings is not None else []
        if errors and not (Path(args[1]).parent / "form.json").exists():
            sys.exit("Fix the test first (quiz.py check)")
        if errors:   # the form was made from this test already: the key must match it
            print(f"Warning: {len(errors)} check error(s) (quiz.py check), the key follows the form made earlier")
        out = b["files"]["key"] if "files" in b else Path(args[1]).parent / ST.storage()[0].get("test_key_file", "key.docx")
        print("Wrote", build_key(test, b, Path(out)))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
