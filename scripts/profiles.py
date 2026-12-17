#!/usr/bin/env python3
"""Resolve the lesson preparation settings of a class: profile, headers, classroom, paths.

Usage:
  python3 scripts/profiles.py 5-B [--json]          # settings of a class (or a grade number)
  python3 scripts/profiles.py paths 5-B 9 [--json]  # base folder of a lesson and its day folders
                                                    # (today's semester; --semester 2026-27-s2 for another);
                                                    # a track (ATA_TRACK) has one folder per lesson
                                                    # (track_dir in storage.md), day note inside it
  python3 scripts/profiles.py day 2026-11-09 [--json]  # day folders in schedule order
  python3 scripts/profiles.py root                  # root folder with materials/lessons/logs
  python3 scripts/profiles.py menus [<program>] [--json]  # verified menu steps for the operating systems in use

Set ATA_LIB to override the root folder.

No language-specific literals: vocabulary comes from the front matter of the data
files, tables are read by column position. See docs/FORMAT.md.
"""
import glob
import json
import os
import re
import sys
import unicodedata
from pathlib import Path

import lessons as L

DATA = L.DATA
STORAGE = DATA / "config/storage.md"
MENUS = DATA / "config/menus.md"
HEADERS = L.COMMON_PROFILES / "headers.md"
LAYER_FIELDS = ("source_priority", "topic_from", "artifacts")
TEST_PREFIX = "test_"   # test parameters: every front matter field with this prefix, more specific layer wins


def read(path):
    return path.read_text(encoding="utf-8")


def table(text):
    """Header cells and data rows of the first markdown table."""
    lines = [ln for ln in text.splitlines() if ln.startswith("|") and not re.match(r"^\|\s*:?-", ln)]
    cells = [[c.strip() for c in ln.strip().strip("|").split("|")] for ln in lines]
    return (cells[0], cells[1:]) if cells else ([], [])


def sections(text):
    """List items grouped under '## heading'."""
    out, current = {}, None
    body = re.sub(r"^---\n.*?\n---\n", "", text, flags=re.S)
    for line in body.splitlines():
        m = re.match(r"^##\s+(.+?)\s*$", line)
        if m:
            current = m[1]
            out.setdefault(current, [])
            continue
        m = re.match(r"^\s*[-*]\s+(.+)$", line)
        if m and current:
            out[current].append(m[1])
    return out


def storage():
    """Storage front matter and artifacts: name -> title, file, place, print rule ('' - not printed)."""
    text = read(STORAGE)
    _, rows = table(text)
    return L.frontmatter(text), {r[0]: {"title": r[1], "file": r[2], "place": r[3], "print": r[4] if len(r) > 4 else ""} for r in rows}


REPO_PREFIX = "@repo/"   # root candidate inside the code repository (examples), not under the home folder


def candidate_path(pattern):
    """A root candidate as a path: relative to the repository with REPO_PREFIX, else to the home folder."""
    if pattern.startswith(REPO_PREFIX):
        return L.REPO / pattern[len(REPO_PREFIX):]
    return Path.home() / pattern


def find_root(fm=None):
    """Root folder holding the materials, or None."""
    fm = fm or storage()[0]
    if os.environ.get("ATA_LIB"):
        return Path(os.environ["ATA_LIB"])
    for pattern in fm["root_candidates"]:
        for hit in sorted(glob.glob(str(candidate_path(pattern)))):
            if (Path(hit) / fm["root_marker"]).is_dir():
                return Path(hit)
    return None


def locate(who, sem=None):
    """(plan front matter, topics) for a class name or a grade number.

    Without an explicit semester: today's semester, then the other ones (latest first),
    so that settings of a class work before its next plan exists.
    """
    current = L.pick_semester(sem)
    others = [] if sem else [s for s, _, _ in reversed(L.semesters()) if s != current]
    for term in [current] + others:
        plans = L.load_plans(term)
        if who in plans:
            return plans[who]
        for pfm, topics in plans.values():
            if pfm["grade"] == who:
                return pfm, topics
    sys.exit(f"Unknown class or grade: {who}{L.class_hint(who)}")


NO_HEADERS = ("test_board",)   # made by scripts without a header (test_links.py): not in the settings or their hash


def resolve_headers(grade, band, artifacts):
    """Header fields per artifact: the most specific row wins (artifact first, then scope)."""
    text = read(HEADERS)
    every = L.frontmatter(text)["all_marker"]
    columns, rows = table(text)
    out = {}
    for artifact in (a for a in artifacts if a not in NO_HEADERS):
        best, best_score = None, -1
        for row in rows:
            scope, target = row[0], row[1]
            if target not in (every, artifact):
                continue
            level = {str(grade): 2, band: 1, every: 0}.get(scope, -1)
            if level < 0:
                continue
            score = (3 if target == artifact else 0) + level
            if score >= best_score:
                best, best_score = row, score
        if best:
            out[artifact] = dict(zip(columns[2:], best[2:]))
    return out


def resolve_classroom():
    """Classroom settings with only the rows that apply to the operating systems in use."""
    text = read(L.CLASSROOM)
    fm = L.frontmatter(text)
    columns, rows = table(text)
    active = set(fm.get("os", []))

    def applies(cell):
        names = {x.strip() for x in cell.split(",")}
        return fm.get("any_os") in names or names & active

    programs = [dict(zip(columns, r)) for r in rows if applies(r[2])]
    return {"os": fm.get("os", []), "primary_os": fm.get("primary_os"), "ui_language": fm.get("ui_language"),
            "computers": fm.get("computers"), "internet": fm.get("internet"),
            "programs": programs, "notes": sections(text)}


def menus(program=None):
    """Rows of config/menus.md for the operating systems in use (optionally of one program); 'verified' is the date or ''."""
    if not MENUS.exists():
        return []
    columns, rows = table(read(MENUS))
    fm = L.frontmatter(read(L.CLASSROOM))
    active = set(fm.get("os", []))
    out = []
    for r in rows:
        r = r + [""] * (5 - len(r))
        systems = {x.strip() for x in r[1].split(",")}
        if (fm.get("any_os") in systems or systems & active) and (program is None or r[0].lower() == program.lower()):
            out.append({"program": r[0], "os": r[1], "action": r[2], "steps": r[3], "verified": r[4]})
    return out


def resolve(who):
    """Effective settings of a class or a grade."""
    pfm, _ = locate(who)
    grade = int(pfm["grade"])
    layers = L.profile_layers(grade)
    band = next((p.stem for p in layers if p.stem.startswith("band-")), None)
    fields = L.profile_fields(grade)
    general = L.frontmatter(read(L.COMMON_PROFILES / "common.md")).get("general_section")
    _, artifacts = storage()
    by_title = {v["title"]: k for k, v in artifacts.items()}
    by_title[general] = "general"
    rules = {}
    for layer in layers:
        for title, items in sections(read(layer)).items():
            key = by_title.get(title, title)
            rules.setdefault(key, []).extend({"layer": layer.stem, "text": t} for t in items)
    return {"grade": grade, "classes": pfm["classes"], "band": band, "layers": [p.stem for p in layers],
            **{k: fields.get(k) for k in LAYER_FIELDS}, "day_note": L.day_note_wanted(grade),
            "practice_max_pages": L.practice_max_pages(grade), "rules": rules,
            "test": {k[len(TEST_PREFIX):]: v for k, v in sorted(fields.items()) if k.startswith(TEST_PREFIX)},
            "headers": resolve_headers(grade, band, artifacts), "classroom": resolve_classroom()}


def short_topic(topic, limit):
    """Topic for a folder name: first sentence, cut at a word, no characters forbidden in names."""
    text = re.sub(r'[\\/:*?"<>|]', " ", unicodedata.normalize("NFC", topic))
    text = " ".join(text.split()).strip(" .")
    head = text.split(". ")[0]
    if len(head) <= limit:
        return head
    words = head[:limit + 1].split(" ")[:-1] or [head[:limit]]
    while len(words) > 1 and len(words[-1]) <= 2:  # do not end on a preposition
        words.pop()
    return " ".join(words).rstrip(" ,.;:-\u2013\u2014")


def occurrences(sem):
    """Every lesson of a semester: (date, grade, lesson) -> slots and classes in schedule order."""
    fm, slots, off, plans = L.load_semester(sem)
    found = {}
    for cls in {s["class"] for s in slots}:
        if cls not in plans:
            continue
        grade = plans[cls][0]["grade"]
        for k, day, s in L.class_lessons(cls, fm, slots, off, L.first_lesson(cls, sem, plans)):
            if k is None:  # cancelled: nothing to prepare
                continue
            found.setdefault((day.isoformat(), grade, k), []).append((s["n"], cls))
    return {key: {"slots": [n for n, _ in sorted(v)], "classes": [c for _, c in sorted(v)]} for key, v in found.items()}


class Layout:
    """Resolves base and day folders from data/config/storage.md."""

    def __init__(self, sem):
        self.sem = sem
        self.fm, self.artifacts = storage()
        self.root = find_root(self.fm)
        if self.root is None:
            sys.exit("Root folder not found: see root_candidates in data/config/storage.md")
        self.groups = occurrences(sem)

    @staticmethod
    def values(pfm, lesson):
        return {"semester": Path(pfm["_path"]).parent.name, "grade": f"{int(pfm['grade']):02d}", "lesson": f"{lesson:02d}"}

    def files(self, folder, place, topic):
        name = short_topic(topic, int(self.fm.get("topic_max", 40))).replace(" ", "_") if topic else ""
        return {k: str(folder / v["file"].format(topic=name)) for k, v in self.artifacts.items() if v["place"] == place}

    def separate_dir(self, pfm, lesson):
        """The one folder of a lesson of a track (ATA_TRACK), apart from base/ and days/: base material,
        pack, tests and day note together. None for the main lessons."""
        if not L.TRACK:
            return None
        if "track_dir" not in self.fm:
            sys.exit("ATA_TRACK is set, but data/config/storage.md has no track_dir")
        return self.root / self.fm["track_dir"].format(**self.values(pfm, lesson), track=L.TRACK)

    def base(self, pfm, topics, lesson):
        topic, _ = L.real_topic(pfm, topics, lesson)
        folder = self.separate_dir(pfm, lesson) or self.root / self.fm["base_dir"].format(**self.values(pfm, lesson))
        return {"topic": topic, "base_dir": str(folder), "base_exists": folder.is_dir(), "base_files": self.files(folder, "base", topic)}

    def named_day_dir(self, pfm, lesson, date, slots, sep):
        return self.root / self.fm["day_dir"].format(**self.values(pfm, lesson), date=date, slots=sep.join(str(n) for n in slots))

    def day_dir(self, pfm, lesson, date, slots):
        """Day folder; an existing folder named with a legacy separator is used when the new one does not exist."""
        separate = self.separate_dir(pfm, lesson)
        if separate:
            return separate
        folder = self.named_day_dir(pfm, lesson, date, slots, self.fm.get("slot_separator", "+"))
        if not folder.is_dir():
            legacy = (self.named_day_dir(pfm, lesson, date, slots, s) for s in self.fm.get("legacy_slot_separators", []))
            folder = next((f for f in legacy if f.is_dir()), folder)
        return folder

    def day_entry(self, pfm, topics, date, lesson):
        group = self.groups[(date, pfm["grade"], lesson)]
        topic, _ = L.real_topic(pfm, topics, lesson)
        folder = self.day_dir(pfm, lesson, date, group["slots"])
        earlier = sorted((d for (d, g, k) in self.groups if g == pfm["grade"] and k == lesson and d < date), reverse=True)
        source = None
        for d in earlier:
            candidate = self.day_dir(pfm, lesson, d, self.groups[(d, pfm["grade"], lesson)]["slots"])
            if candidate.is_dir() and candidate != folder:
                source = str(candidate)
                break
        # The date folder (day note): days/<date>/ for the main lessons, the lesson folder itself for a track.
        date_dir = folder if L.TRACK else self.named_day_dir(pfm, lesson, date, group["slots"], self.fm.get("slot_separator", "+")).parent
        return {"date": date, "grade": int(pfm["grade"]), "lesson": lesson, "topic": topic, "slots": group["slots"],
                "classes": group["classes"], "dir": str(folder), "exists": folder.is_dir(), "copy_from": source,
                "files": self.files(folder, "day", topic), "day_files": self.files(date_dir, "date", topic), **self.base(pfm, topics, lesson)}


def paths(who, lesson, sem=None):
    """Base folder of a lesson and every day folder of its parallel in a semester (default: today's)."""
    sem = L.pick_semester(sem)
    layout = Layout(sem)
    pfm, topics = locate(who, sem)
    dates = sorted(d for (d, g, k) in layout.groups if g == pfm["grade"] and k == lesson)
    return {"root": str(layout.root), **layout.base(pfm, topics, lesson),
            "days": [layout.day_entry(pfm, topics, d, lesson) for d in dates]}


def day(date):
    """Day folders of a date in schedule order."""
    sem = L.semester_for(L.date(date))
    layout = Layout(sem)
    by_grade = {pfm["grade"]: (pfm, topics) for pfm, topics in L.load_plans(sem).values()}
    keys = [(g, k) for (d, g, k) in layout.groups if d == date]
    entries = [layout.day_entry(*by_grade[g], date, k) for g, k in keys]
    return sorted(entries, key=lambda e: e["slots"][0])


def show_day(entries):
    for e in entries:
        state = "exists" if e["exists"] else "new"
        print(f"{Path(e['dir']).name}  [{state}]  {', '.join(e['classes'])}  lesson {e['lesson']}: {e['topic']}")
        if e["copy_from"]:
            print(f"  copy from {Path(e['copy_from']).parent.name}/{Path(e['copy_from']).name}")


def show_settings(s):
    print(f"Grade {s['grade']}  classes: {', '.join(s['classes'])}  layers: {' > '.join(s['layers'])}")
    print(f"source_priority: {', '.join(s['source_priority'] or [])}  topic_from: {s['topic_from']}")
    print(f"artifacts: {', '.join(s['artifacts'] or [])}")
    for key, items in s["rules"].items():
        print(f"\n[{key}]")
        for item in items:
            print(f"  ({item['layer']}) {item['text']}")
    print("\nHeaders:")
    for artifact, fields in s["headers"].items():
        print(f"  {artifact}: " + ", ".join(f"{k}={v}" for k, v in fields.items()))
    c = s["classroom"]
    print(f"\nClassroom: {', '.join(c['os'])}; steps for {c['primary_os']}; UI {c['ui_language']}")
    for program in c["programs"]:
        print("  " + " | ".join(v for v in program.values() if v))


def main():
    sem, argv = L.take_option(sys.argv[1:], "--semester")
    as_json = "--json" in argv
    args = [a for a in argv if a != "--json"]
    if args[:1] == ["menus"] and len(args) <= 2:
        rows = menus(args[1] if len(args) == 2 else None)
        if as_json:
            print(json.dumps(rows, ensure_ascii=False, indent=1))
        elif not rows:
            print("No menu steps.")
        for r in rows:
            print(f"{r['program']} [{r['os']}] {r['action']}: {r['steps']}  ({r['verified'] or 'NOT VERIFIED'})")
    elif args == ["root"]:
        root = find_root()
        if root is None:
            sys.exit("Root folder not found: see root_candidates in data/config/storage.md")
        print(root)
    elif len(args) == 3 and args[0] == "paths" and args[2].isdigit():
        p = paths(args[1], int(args[2]), sem)
        if as_json:
            print(json.dumps(p, ensure_ascii=False, indent=1))
        else:
            print(p["base_dir"], "(exists)" if p["base_exists"] else "(new)")
            show_day(p["days"])
    elif len(args) == 2 and args[0] == "day":
        entries = day(args[1])
        if as_json:
            print(json.dumps(entries, ensure_ascii=False, indent=1))
        elif entries:
            print(Path(entries[0]["dir"]).parent)
            show_day(entries)
        else:
            print("No lessons.")
    elif len(args) == 1:
        s = resolve(args[0])
        if as_json:
            print(json.dumps(s, ensure_ascii=False, indent=1))
        else:
            show_settings(s)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
