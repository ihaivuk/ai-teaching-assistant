"""A made-up Mriia page for the tests of the page scripts of the skills; the browser is tests/js/run_page_script.js."""
import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNNER = ROOT / "tests/js/run_page_script.js"
NODE = shutil.which("node")

S1, S2 = 501, 502            # students
L1, L2 = 7001, 7002          # lessons
G1, G2, GT = 81, 82, 83      # score columns: two lessons, and a thematic one of lesson 2


def score_cell(lesson, group, **kw):
    return {"ClassLessonID": lesson, "ClassLessonScoreGroupID": group, "Score": None, "ClassLessonPupilScoreID": None, "IsAbsent": False,
            "IsAvailable": True, "IsMarkEditable": True, "LessonDate": "2026-11-05T00:00:00", "ScoreTypeName": "type", **kw}


def grades_page():
    """Two students, three score columns; the cells are 40x20, the first one at (100, 100)."""
    cols = [(L1, G1), (L2, G2), (L2, GT)]
    model = {"Header": [{"LessonID": les, "ClassLessonScoreGroupID": g} for les, g in cols],
             "Rows": [{"PupilID": s, "PupilFullName": f"Student {s}", "Cells": [score_cell(*c) for c in cols]} for s in (S1, S2)]}
    cells = [{"tag": "td", "attrs": {"class": "table-td", "data-pupilid": s, "data-classlessonscoregroupid": g},
              "rect": [100 + 40 * j, 100 + 20 * i, 40, 20]} for i, s in enumerate((S1, S2)) for j, (_, g) in enumerate(cols)]
    return {"model": model, "innerWidth": 1000, "elements": cells}


def score_window(student=S1, lesson=L1, group=G1, kind="ScoreRegular12", value="", focused=False, pencil=False, close=True, field=True):
    """An open score window: hidden fields, the score field in its circle, the cross."""
    circle = [{"tag": "input", "attrs": {"type": "text"}, "rect": [300, 300, 40, 40], "value": value, "focused": focused}] if field else []
    circle.append({"tag": "img", "attrs": {"class": "clear-icon", "alt": "cross"}, "rect": [345, 295, 10, 10]})   # clears the grade!
    content = {"attrs": {"class": "mrmodal-content", "data-file": kind}, "rect": [200, 200, 300, 300], "children":
               [{"tag": "input", "attrs": {"type": "hidden"}, "value": str(v)} for v in (student, lesson, group, 12)]
               + [{"attrs": {"class": "modal-points-item-select"}, "children": circle},
                  {"tag": "input", "attrs": {"type": "checkbox"}, "checked": pencil}]}
    cross = [{"tag": "button", "attrs": {"class": "mrmodal-close"}, "rect": [480, 200, 20, 20]}] if close else []
    return {"attrs": {"class": "mrmodal-block"}, "children": [content] + cross}


def _node(data):
    r = subprocess.run([NODE, str(RUNNER)], input=json.dumps(data), capture_output=True, text=True)
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


def source(script):
    return (ROOT / script).read_text(encoding="utf-8")


def run(script, page, settings, code=None):
    """What the script returns on the page with T = settings; the page is read only. code: a changed copy of the script."""
    return _node({"code": code or source(script), "T": settings, "page": page})


def steps(script, page, *actions):
    """Several steps on one page: {"results": [...], "log": [...], "state": {...}} (see run_page_script.js)."""
    return _node({"code": source(script), "page": page, "actions": actions})
