#!/usr/bin/env python3
"""The two blocks under a class sheet of the grade book table: students check against Mriia and the state of marks in Mriia.

Usage:
  python3 scripts/journal_blocks.py <source.json> <grades.json> --date YYYY-MM-DD [--today YYYY-MM-DD]
                                    [--denied denied.json] [--out block.json] [--text]
      source.json - `journal_fill.py source`; grades.json - collect.js on the grades page of the class journal.
      --date      - the date the Mriia data was read (shown in both block headers).
      --denied    - [[student_id, lesson_id], ...]: absences Mriia refused to save (shown with their own reason).
  Prints (or writes) {"class", "sheet", "start_row", "can_publish", "exact", "rows": [{"text", "bold", "italic", "color"}],
  "marker", "lists"}: start_row is the 1-based sheet row of the first block row (one empty row after the last student); an
  empty row separates the two blocks. --text prints the rows as plain text instead.
  marker - the sign over the students' list (cells A1:B1, text in B1) when the Mriia group is the same as the table
  ({"text", "bold", "italic", "color", "fill"}), or null: then A1:B1 get back the format of row 1, without text.
  lists - the same comparison as data for the document to the Mriia administrator (skill mriia-student-lists-check):
  {"group", "expected", "current", "match", "add", "remove", "family", "family_in_mriia", "not_listed", "status_marks",
  "active": [{"student_id", "name"}]}; add and remove are sorted by the Ukrainian alphabet, active - to find a student in
  two groups at once.

  python3 scripts/journal_blocks.py summary <block.json>... [--today YYYY-MM-DD] [--doc NAME] [--out summary.json] [--text]
      The summary sheet of the table (journal-source.md: summary_sheet, the second sheet): one row per class from the
      results above (any number of classes): the group lists, marks already in Mriia, marks not entered and why.
      --doc - the file name of the document to the Mriia administrator, shown under the title.
  A block result also has "status": {"date", "blocked", "done": {"grades", "absences", "thematic"} or null, "waiting"
  (students), "waiting_marks", "missing" (marks not entered), "reasons": {reason key: marks}} - the data of its summary row.

Texts and formats: data/config/journal-book.md, section "Texts of the blocks" (key | text | format: b, i, #RRGGBB for the
text, bg#RRGGBB for the fill).
Marks of the matched students may be entered into Mriia (journal_fill.roster "ok"); marks of table students missing
in the Mriia group are listed by student, to be entered once the group is fixed.
Students' names stay in the output: keep it in the scratchpad, it goes only to the grade book table.
"""
import json
import re
import sys
from datetime import date
from pathlib import Path

import journal_fill as J
import lessons as L

BOOK = L.DATA / "config/journal-book.md"
# Ukrainian alphabet for sorting names (no Cyrillic literals in code)
ALPHABET = ("\u0430\u0431\u0432\u0433\u0491\u0434\u0435\u0454\u0436\u0437\u0438\u0456\u0457\u0439\u043a\u043b\u043c\u043d"
            "\u043e\u043f\u0440\u0441\u0442\u0443\u0444\u0445\u0446\u0447\u0448\u0449\u044c\u044e\u044f")
ORDER = {ch: i for i, ch in enumerate(ALPHABET)}
PENDING_ROWS = 20  # more marks not entered yet than this: shown by date


def sort_key(name):
    return [ORDER.get(ch, 100 + ord(ch)) for ch in name.lower() if ch not in J.APOSTROPHES + " -"]


def texts(path=None):
    """key -> (text, format) from the table of block texts."""
    out = {}
    for row in L.table_rows((path or BOOK).read_text(encoding="utf-8")):
        if len(row) >= 3 and re.fullmatch(r"[a-z_]+", row[0]):
            out[row[0]] = (row[1], row[2])
    return out


def style(fmt):
    color = re.search(r"(?<!bg)#([0-9A-Fa-f]{6})", fmt)
    fill = re.search(r"bg#([0-9A-Fa-f]{6})", fmt)
    out = {"bold": bool(re.search(r"(^|\s)b(\s|$)", fmt)), "italic": bool(re.search(r"(^|\s)i(\s|$)", fmt)),
           "color": "#" + color[1].upper() if color else None}
    if fill:
        out["fill"] = "#" + fill[1].upper()
    return out


def short_name(full):
    """Surname and first name of a Mriia full name."""
    return " ".join(full.split()[:2])


def ddmm(d):
    return f"{d[8:10]}.{d[5:7]}"


def ddmmyyyy(d):
    return f"{d[8:10]}.{d[5:7]}.{d[:4]}"


class Block:
    def __init__(self, t):
        self.t, self.rows = t, []

    def text(self, key, **kw):
        return self.t[key][0].format(**kw)

    def add(self, key, extra="", **kw):
        text, fmt = self.t[key]
        self.rows.append({"text": text.format(**kw) + extra, **style(fmt)})

    def blank(self):
        self.rows.append({"text": "", "bold": False, "italic": False, "color": None})


def table_values(source, today, kinds=("grade", "absent"), dates=None):
    """Marks of the table (family form aside) up to today: count by kind."""
    n = {k: 0 for k in kinds}
    for s in source["students"]:
        if s["family"]:
            continue
        for d, v in list(s["values"].items()) + list(s.get("thematic", {}).items()):
            if d <= today and v["kind"] in n and (dates is None or d in dates):
                n[v["kind"]] += 1
    return n


def lists_block(b, source, grades, rep, date_shown):
    """Add the students check rows to b; return the same comparison as data (the "lists" of blocks())."""
    family = [s["name"] for s in source["students"] if s["family"]]
    expected = len(source["students"]) - len(family)
    current = len(rep["pairs"]) + len(rep["only_in_mriia"])
    b.add("lists_head", group=grades.get("group", ""), date=ddmmyyyy(date_shown))
    b.add("lists_counts", expected=expected, current=current, match=expected - len(rep["only_in_table"]))
    if family:
        in_mriia = sorted((p["sheet"] for p in rep["pairs"] if p["family"]), key=sort_key)
        extra = " " + b.text("lists_family_in", names=", ".join(in_mriia)) if in_mriia else ""
        b.add("lists_family", extra=extra, n=len(family), names=", ".join(sorted(family, key=sort_key)))
    add = sorted((x["name"] for x in rep["only_in_table"]), key=sort_key)
    remove = sorted((short_name(x["name"]) for x in rep["only_in_mriia"]), key=sort_key)
    if not add and not remove:
        b.add("lists_same")
    else:
        b.add("lists_add", n=len(add)) if add else b.add("lists_add_none")
        for i, name in enumerate(add, 1):
            b.add("lists_item", i=i, name=name)
        b.add("lists_remove", n=len(remove)) if remove else b.add("lists_remove_none")
        for i, name in enumerate(remove, 1):
            b.add("lists_item", i=i, name=name)
    verdict = ("same" if rep["exact"] else "ambiguous" if not rep["ok"] else "typo" if rep["unconfirmed"]
               else "missing" if rep["only_in_table"] else "subset")
    if rep["exact"]:
        b.add("verdict_same")
    elif not rep["ok"]:
        pairs = [f"{a['name']} = {' / '.join(a['candidates'])}" for a in rep["ambiguous"]]
        b.add("verdict_ambiguous", names="; ".join(pairs))
    elif rep["unconfirmed"]:
        pairs = [f"{p['sheet']} = {short_name(p['mriia'])}" for p in rep["unconfirmed"]]
        b.add("verdict_typo", names="; ".join(pairs))
    elif rep["only_in_table"]:
        b.add("verdict_missing", n=len(rep["only_in_table"]))
    else:
        b.add("verdict_subset")
    if rep["ok"] and rep["unconfirmed"] and rep["only_in_table"]:
        b.add("verdict_missing", n=len(rep["only_in_table"]))
    active = [{"student_id": p["student_id"], "name": short_name(p["mriia"])} for p in rep["pairs"]]
    active += [{"student_id": p["student_id"], "name": short_name(p["name"])} for p in rep["only_in_mriia"]]
    return {"group": grades.get("group", ""), "verdict": verdict, "pairs": len(rep["unconfirmed"]) + len(rep["ambiguous"]),
            "expected": expected, "current": current,
            "match": expected - len(rep["only_in_table"]), "add": add, "remove": remove,
            "family": sorted(family, key=sort_key),
            "family_in_mriia": sorted((p["sheet"] for p in rep["pairs"] if p["family"]), key=sort_key),
            "not_listed": rep["inactive_in_mriia"], "status_marks": rep["status_marks"],
            "active": sorted(active, key=lambda p: sort_key(p["name"]))}


def reason(b, key, **kw):
    if kw.get("mriia") == "a":  # an absence read from the grades page: shown as the absence mark of the table
        kw["mriia"] = J.load_format()["absent"][0]
    full = "reason_" + key
    return b.text(full, **kw) if full in b.t else key


def grades_off(source, fmt=None):
    m = re.match(r"^(\d+)", source["class"])
    return bool(m) and int(m[1]) in (fmt or J.load_format()).get("grades_off_parallels", [])


def fill_block(b, source, grades, rep, date_shown, today, denied, fmt):
    b.add("fill_head", date=ddmmyyyy(date_shown))
    if not rep["ok"]:
        n = table_values(source, today)
        b.add("fill_blocked", grades=n["grade"], absences=n["absent"])
        return {"blocked": True, "done": None, "waiting": 0, "waiting_marks": 0,
                "missing": n["grade"] + n["absent"], "reasons": {}}
    pl = J.plan(source, grades, None, None, None, today, fmt)
    thematic_dates = {x["date"] for x in source["dates"] if x.get("thematic")}
    tpl = J.plan(source, grades, None, None, None, today, fmt, thematic=J.thematic_config()) if thematic_dates else None
    b.add("fill_done", grades=pl["same_kinds"]["grade"], absences=pl["same_kinds"]["absent"],
          thematic=tpl["same"] if tpl else 0)
    items = []  # (date, name, text, reason key, marks)
    pending = [a for a in pl["add"] if [a["student_id"], a["lesson"]] not in denied]
    for a in pl["add"]:
        if [a["student_id"], a["lesson"]] in denied:
            items.append((a["date"], a["sheet"], b.text("fill_item", date=ddmm(a["date"]), name=a["sheet"], value=a["value"], reason=reason(b, "access_denied")), "access_denied", 1))
    if len(pending) > PENDING_ROWS:  # a class not entered yet: one row per date
        for d in sorted({a["date"] for a in pending}):
            day = [a for a in pending if a["date"] == d]
            items.append((d, "", b.text("fill_date_pending", date=ddmm(d), n=len(day), grades=sum(a["kind"] == "grade" for a in day),
                                        absences=sum(a["kind"] == "absent" for a in day), reason=reason(b, "pending")), "pending", len(day)))
    else:
        for a in pending:
            items.append((a["date"], a["sheet"], b.text("fill_item", date=ddmm(a["date"]), name=a["sheet"], value=a["value"], reason=reason(b, "pending")), "pending", 1))
    for p in [pl] + ([tpl] if tpl else []):
        for c in p["conflicts"]:
            items.append((c["date"], c["sheet"], b.text("fill_item", date=ddmm(c["date"]), name=c["sheet"], value=c["table"],
                                                         reason=reason(b, c["reason"], mriia=c.get("mriia"))), c["reason"], 1))
        for s in p["skipped"]:
            if "sheet" in s:
                key = "thematic" if p is tpl else "values"
                v = next((x.get(key, {}).get(s["date"], {}).get("value") for x in source["students"] if x["name"] == s["sheet"]), "")
                items.append((s["date"], s["sheet"], b.text("fill_item", date=ddmm(s["date"]), name=s["sheet"], value=v, reason=reason(b, s["reason"])), s["reason"], 1))
                continue
            if s["reason"] == "no_new_grades":
                continue
            grades_only = s["reason"].startswith("grade_column") or p is tpl
            n = table_values(source, today, ("grade",) if grades_only else ("grade", "absent"), {s["date"]})
            if sum(n.values()):
                items.append((s["date"], "", b.text("fill_date_item", date=ddmm(s["date"]), n=sum(n.values()), reason=reason(b, s["reason"])), s["reason"], sum(n.values())))
    if tpl:
        for a in tpl["add"]:
            items.append((a["date"], a["sheet"], b.text("fill_item", date=ddmm(a["date"]), name=a["sheet"], value=a["value"], reason=reason(b, "thematic_pending")), "thematic_pending", 1))
    waiting, waiting_marks = [], 0  # rows for table students missing in the Mriia group
    them_missing = {m["sheet"]: m["marks"] for m in tpl["missing_students"]} if tpl else {}
    for m in sorted(pl["missing_students"], key=lambda m: sort_key(m["sheet"])):
        marks = m["marks"]
        n_grades = 0 if grades_off(source) else sum(x["kind"] == "grade" and not x["thematic"] for x in marks)
        n_abs = sum(x["kind"] == "absent" for x in marks)
        n_them = len(them_missing.get(m["sheet"], []))
        if n_grades + n_abs + n_them:
            why = reason(b, "wait_pair", mriia=short_name(m["mriia"] or "")) if m.get("reason") == "pair" else reason(b, "wait_missing")
            waiting.append(b.text("fill_wait_item", i=len(waiting) + 1, name=m["sheet"], grades=n_grades, absences=n_abs, thematic=n_them, reason=why))
            waiting_marks += n_grades + n_abs + n_them
    for x in pl["invalid"]:
        if x.get("date") and x["date"] <= today:
            items.append((x["date"], x.get("name", ""), b.text("fill_item", date=ddmm(x["date"]), name=x.get("name", ""), value=x.get("raw", ""), reason=reason(b, "value")), "value", 1))
    # a mark on a thematic date may come from both plans (e.g. "not listed"): show it once
    items = sorted(set(items), key=lambda x: (x[0], sort_key(x[1]), x[2]))
    if waiting:
        b.add("fill_wait", n=len(waiting))
        for text in waiting:
            b.rows.append({"text": text, **style("")})
    if items:
        b.add("fill_missing", n=len(items))
        for _, _, text, _, _ in items:
            b.rows.append({"text": text, **style("")})
    else:
        b.add("fill_all_other" if waiting else "fill_all")
    if pl["grades_off"]:
        m = re.match(r"^(\d+)", source["class"])
        b.add("fill_grades_off", parallel=m[1] if m else "", n=pl["grades_off"])
    if pl["skipped_marks"]:
        b.add("fill_marks", n=pl["skipped_marks"])
    notes = [n for n in pl["notes"] if n.get("date") and n["date"] <= today]
    if notes:
        b.add("fill_notes", n=len(notes))
    if pl["family_values"]:
        b.add("fill_family", n=pl["family_values"])
    reasons = {}
    for _, _, _, key, n in items:
        reasons[key] = reasons.get(key, 0) + n
    done = {"grades": pl["same_kinds"]["grade"], "absences": pl["same_kinds"]["absent"], "thematic": tpl["same"] if tpl else 0}
    return {"blocked": False, "done": done, "waiting": len(waiting), "waiting_marks": waiting_marks,
            "missing": sum(reasons.values()), "reasons": reasons}


def blocks(source, grades, date_shown, today, denied=(), fmt=None, book=None):
    fmt = fmt or J.load_format()
    rep, _ = J.roster(source, grades, today, fmt)
    b = Block(texts(book))
    lists = lists_block(b, source, grades, rep, date_shown)
    b.blank()
    status = fill_block(b, source, grades, rep, date_shown, today, [list(x) for x in denied], fmt)
    status["date"] = date_shown
    last = max((s["row"] for s in source["students"]), default=fmt["first_row"] - 1)
    marker = None
    if rep["exact"]:  # the same lists as the "lists_same" and "verdict_same" rows
        text, mfmt = b.t["marker_same"]
        marker = {"text": text.format(date=ddmm(date_shown)), **style(mfmt)}
    return {"class": source["class"], "sheet": source["sheet"], "start_row": last + 2, "can_publish": rep["ok"],
            "exact": rep["exact"], "rows": b.rows, "marker": marker, "lists": lists, "status": status}


def class_key(cls):
    m = re.match(r"^(\d+)-?(.*)$", cls)
    return (int(m[1]), sort_key(m[2])) if m else (100, sort_key(cls))


def cell(b, key, link=None, **kw):
    text, fmt = b.t[key]
    out = {"text": text.format(**kw), **style(fmt)}
    if link:
        out["link"] = link
    return out


def short_reason(b, key):
    """A reason without the per-mark details, for the summary sheet."""
    for k in ("sum_reason_" + key, "reason_" + key):
        if k in b.t and "{" not in b.t[k][0]:
            return b.t[k][0]
    return key


def summary(results, today, doc=None, book=None):
    """The summary sheet of the table: one row per class from the results of blocks() (the blk_<class>.json files).
    Returns {"rows": [[cell, ...], ...], "header_row", "first_class_row"}: a cell is {"text", "bold", "italic", "color"}
    (+ "fill"; + "link" - the sheet title, for a link to the class sheet); rows are 1-based from row 1, an empty row is []."""
    b = Block(texts(book))
    rows = [[cell(b, "sum_title")], [cell(b, "sum_note", date=ddmmyyyy(today))]]
    if doc:
        rows.append([cell(b, "sum_doc", doc=doc)])
    rows.append([])
    rows.append([cell(b, k) for k in ("sum_col_class", "sum_col_group", "sum_col_date", "sum_col_lists", "sum_col_done",
                                       "sum_col_left", "sum_col_next")])
    header = len(rows)
    for r in sorted(results, key=lambda r: class_key(r["class"])):
        lists, st = r["lists"], r["status"]
        lists_cell = cell(b, "sum_lists_" + lists["verdict"], add=len(lists["add"]), remove=len(lists["remove"]),
                          n=lists.get("pairs", 0))
        done = (cell(b, "sum_done_blocked") if st["blocked"] else
                cell(b, "sum_done", grades=st["done"]["grades"], absences=st["done"]["absences"], thematic=st["done"]["thematic"]))
        left = st["missing"] + st["waiting_marks"]
        notes = []
        if st["blocked"]:
            notes.append(b.text("sum_blocked"))
        if st["waiting"]:
            notes.append(b.text("sum_wait", n=st["waiting"], marks=st["waiting_marks"]))
        for key, n in sorted(st["reasons"].items(), key=lambda x: (-x[1], x[0])):
            notes.append(b.text("sum_reason_item", reason=short_reason(b, key), n=n))
        nxt = {"text": "; ".join(notes), **style("")} if notes else cell(b, "sum_next_none")
        rows.append([cell(b, "sum_class", link=r["sheet"], name=r["class"]), cell(b, "sum_group", group=lists["group"]),
                     cell(b, "sum_date", date=ddmm(st["date"])), lists_cell, done,
                     cell(b, "sum_left", n=left) if left else cell(b, "sum_left_none"), nxt])
    return {"rows": rows, "header_row": header, "first_class_row": header + 1}


def main_summary(argv):
    as_text = "--text" in argv
    argv = [a for a in argv if a != "--text"]
    out_path, argv = L.take_option(argv, "--out")
    today, argv = L.take_option(argv, "--today")
    doc, argv = L.take_option(argv, "--doc")
    today = J.iso_day(today, "--today") or date.today().isoformat()
    if not argv:
        print(__doc__)
        return 1
    res = summary([J.load_json(a) for a in argv], today, doc)
    if out_path:
        Path(out_path).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    if as_text or not out_path:
        print("\n".join(" | ".join(c["text"] for c in row) for row in res["rows"]) if as_text
              else json.dumps(res, ensure_ascii=False, indent=1))
    return 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["summary"]:
        return main_summary(argv[1:])
    as_text = "--text" in argv
    argv = [a for a in argv if a != "--text"]
    out_path, argv = L.take_option(argv, "--out")
    date_shown, argv = L.take_option(argv, "--date")
    today, argv = L.take_option(argv, "--today")
    denied_path, argv = L.take_option(argv, "--denied")
    date_shown = J.iso_day(date_shown, "--date")
    today = J.iso_day(today, "--today") or date.today().isoformat()
    if len(argv) != 2 or not date_shown:
        print(__doc__)
        return 1
    denied = J.load_json(denied_path) if denied_path else []
    res = blocks(J.load_json(argv[0]), J.load_json(argv[1]), date_shown, today, denied)
    lines = ([f"[A1:B1] {res['marker']['text']}"] if res["marker"] else []) + [r["text"] for r in res["rows"]]
    text = "\n".join(lines) if as_text else json.dumps(res, ensure_ascii=False, indent=1)
    if out_path:
        Path(out_path).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    if as_text or not out_path:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
