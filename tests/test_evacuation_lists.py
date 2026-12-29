"""Tests for scripts/students.py and scripts/evacuation_lists.py on a temporary root folder (fictional students)."""
import datetime as dt
import io
import os
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _data  # noqa: E402,F401  (examples/data before the scripts are imported)
import evacuation_lists as E  # noqa: E402
import students as S  # noqa: E402
from lib import pdf as PDF  # noqa: E402
from lib import drive as DR  # noqa: E402

SEM = "2026-27-s1"
A = chr(0x410)              # Cyrillic capital A
C5A, C5B = "5-" + A, "5-" + chr(0x411)
TODAY = dt.date(2026, 12, 8)


def lists_text(classes, count_override=None):
    """A lists file in the format of storage.md students_file: {class: (group, [names])}."""
    out = ["---", f"semester: {SEM}", "classes_columns: [Class, Subgroup, Count]", "columns: [No, Name]", "---", "",
           "# Lists", "", "## Classes", "", "| Class | Subgroup | Count |", "| --- | --- | --- |"]
    out += [f"| {c} | {g} | {(count_override or {}).get(c, len(n))} |" for c, (g, n) in classes.items()]
    for c, (g, names) in classes.items():
        out += ["", f"## {c}", "", f"Subgroup {g}.", "", "| No | Name |", "| --- | --- |"]
        out += [f"| {i} | {n} |" for i, n in enumerate(names, 1)]
    return "\n".join(out) + "\n"


class Root(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        (self.root / "students").mkdir()
        self.env = mock.patch.dict(os.environ, {"ATA_LIB": str(self.root)})
        self.env.start()
        self.addCleanup(self.env.stop)

    def write(self, classes, **kw):
        (self.root / "students" / f"students_{SEM}.md").write_text(lists_text(classes, **kw), encoding="utf-8")


class Students(Root):
    def test_norm_class(self):
        self.assertEqual(S.norm_class("5a"), C5A)                 # Latin letter, lower case
        self.assertEqual(S.norm_class("5 " + chr(0x430)), C5A)    # Cyrillic lower case
        self.assertEqual(S.norm_class(" 11-" + A), "11-" + A)

    def test_load(self):
        self.write({C5A: ("1", ["Petrenko Ivan", "Bondar Olha"]), C5B: ("2", ["Koval Oleh"])})
        data = S.load(SEM)
        self.assertEqual(data["errors"], [])
        self.assertEqual(data["classes"][C5A], {"group": "1", "count": 2, "students": ["Petrenko Ivan", "Bondar Olha"]})
        self.assertEqual(list(data["classes"]), [C5A, C5B])

    def test_group_not_as_in_teacher_yaml_warns(self):
        self.write({C5A: ("2", ["Petrenko Ivan"])})   # examples teacher.yaml: 5-A is group 1
        self.assertTrue(any("teacher.yaml" in w for w in S.load(SEM)["warnings"]))

    def test_errors(self):
        self.write({C5A: ("1", ["Petrenko Ivan", "Petrenko Ivan"])}, count_override={C5A: 3})
        errors = " | ".join(S.load(SEM)["errors"])
        self.assertIn("says 3 students", errors)
        self.assertIn("the same name twice", errors)

    def test_section_without_row(self):
        text = lists_text({C5A: ("1", ["Petrenko Ivan"])}) + "\n## 6-" + A + "\n\n| No | Name |\n| --- | --- |\n| 1 | X Y |\n"
        self.assertIn("no row in the table of classes", " ".join(S.parse(text)["errors"]))

    def test_no_file(self):
        with self.assertRaises(SystemExit):
            S.load(SEM)


class Page(Root):
    def setUp(self):
        super().setUp()
        self.cfg = E.config()
        self.info = {"group": "1", "count": 2, "students": ["Petrenko Ivan", "Bondar & Co"]}

    def test_fingerprint(self):
        fp = E.fingerprint(C5A, self.info, self.cfg, "T", "S")
        self.assertEqual(fp, E.fingerprint(C5A, dict(self.info), dict(self.cfg), "T", "S"))
        self.assertNotEqual(fp, E.fingerprint(C5A, {**self.info, "students": ["Petrenko Ivan"]}, self.cfg, "T", "S"))
        self.assertNotEqual(fp, E.fingerprint(C5A, {**self.info, "group": "2"}, self.cfg, "T", "S"))
        self.assertNotEqual(fp, E.fingerprint(C5A, self.info, {**self.cfg, "title": "x"}, "T", "S"))
        self.assertNotEqual(fp, E.fingerprint(C5A, self.info, self.cfg, "T2", "S"))
        self.assertEqual(fp, E.fingerprint(C5A, self.info, {**self.cfg, "updated": "2030-01-01"}, "T", "S"))

    def test_page_is_odf_with_names_rows_and_mark(self):
        doc = E.page(C5A, self.info, self.cfg, "Teacher Name", "Subject", TODAY, 7, "0123456789abcdef", 6.5)
        tree = ET.fromstring(doc.encode("utf-8"))
        ns = {"table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0"}
        tables = {t.get("{%s}name" % ns["table"]): t for t in tree.iter("{%s}table" % ns["table"])}
        rows = lambda name: len(tables[name].findall("table:table-row", ns))   # noqa: E731 (header rows apart)
        self.assertEqual((rows("list"), rows("sign")), (2 + 1 + 7, 1))   # the students, the note, the empty rows
        nums = [r.findall(".//{urn:oasis:names:tc:opendocument:xmlns:text:1.0}p")[0].text
                for r in tables["list"].findall("table:table-row", ns)]
        self.assertEqual(nums, ["1", "2", self.cfg["other_note"]] + [str(i) for i in range(3, 10)])   # numbered on
        self.assertEqual(doc.count("<table:table-header-rows>"), 1)           # one header row, no heading over the empty rows
        self.assertIn("Bondar &amp; Co", doc)
        self.assertIn("Teacher Name", doc)
        self.assertIn(E.MARK + "0123456789abcdef", doc)
        self.assertIn(C5A, doc)
        self.assertIn("08.12.2026", doc)

    def test_empty_rows_at_least_the_students(self):
        low, high = self.cfg["row_mm"]
        for n in (2, 8, 12, 18):
            info = {"group": "1", "count": n, "students": ["X Y"] * n}
            h, blank = E.layout(C5A, info, self.cfg, "S", TODAY)
            self.assertTrue(low <= h <= high, (n, h))
            self.assertGreaterEqual(blank, max(n, self.cfg["blank_rows_min"]), n)
        few = E.layout(C5A, self.info, self.cfg, "S", TODAY)
        many = E.layout(C5A, {"group": "1", "count": 18, "students": ["X Y"] * 18}, self.cfg, "S", TODAY)
        self.assertGreaterEqual(few[0], many[0])          # fewer students: taller rows


class States(Root):
    def test_missing_outdated_current_extra(self):
        self.write({C5A: ("1", ["Petrenko Ivan"]), C5B: ("2", ["Koval Oleh"])})
        sv = E.survey(SEM)
        folder = Path(sv["folder"])
        self.assertEqual([c["state"] for c in sv["classes"]], ["missing", "missing"])
        folder.mkdir(parents=True)
        fps = {c["class"]: c["fingerprint"] for c in sv["classes"]}
        for c in sv["classes"]:
            Path(c["path"]).write_bytes(b"%PDF")
        _, name, _, _ = E.places(SEM, self.root)
        (folder / name.format(**{"class": "9-" + A})).write_bytes(b"%PDF")
        made = {str(Path(c["path"])): fps[c["class"]] if c["class"] == C5A else "0" * 16 for c in sv["classes"]}
        with mock.patch.object(E, "made_from", lambda p: made.get(str(p))):
            sv = E.survey(SEM)
        self.assertEqual({c["class"]: c["state"] for c in sv["classes"]}, {C5A: "current", C5B: "outdated"})
        self.assertEqual([Path(p).name for p in sv["extra"]], [name.format(**{"class": "9-" + A})])


class AllClasses(Root):
    def test_states(self):
        folder = self.root / "lists"
        folder.mkdir()
        a, b, every = folder / "a.pdf", folder / "b.pdf", folder / "all.pdf"
        a.write_bytes(b"%PDF")
        self.assertEqual(E.all_state(every, [a, b]), "incomplete")      # a class file is missing
        b.write_bytes(b"%PDF")
        self.assertEqual(E.all_state(every, [a, b]), "missing")
        every.write_bytes(b"%PDF")
        os.utime(every, (a.stat().st_atime, a.stat().st_mtime + 10))
        with mock.patch.object(PDF, "info", lambda p: {"pages": 2, "keywords": ""}):
            self.assertEqual(E.all_state(every, [a, b]), "current")
            os.utime(b, (b.stat().st_atime, every.stat().st_mtime + 10))   # a class was rewritten after it
            self.assertEqual(E.all_state(every, [a, b]), "outdated")
        os.utime(every, (a.stat().st_atime, b.stat().st_mtime + 10))
        with mock.patch.object(PDF, "info", lambda p: {"pages": 3, "keywords": ""}):
            self.assertEqual(E.all_state(every, [a, b]), "outdated")       # another number of classes

    def test_not_an_extra_class(self):
        self.write({C5A: ("1", ["Petrenko Ivan"])})
        sv = E.survey(SEM)
        Path(sv["folder"]).mkdir(parents=True)
        Path(sv["all"]["path"]).write_bytes(b"%PDF")
        self.assertEqual(E.survey(SEM)["extra"], [])


class Drive(Root):
    def test_copies_to_the_same_path_one_way(self):
        self.write({C5A: ("1", ["Petrenko Ivan"])})
        sv = E.survey(SEM)
        pdf = Path(sv["classes"][0]["path"])
        pdf.parent.mkdir(parents=True)
        pdf.write_bytes(b"%PDF-1")
        drive = Path(tempfile.mkdtemp()) / "copies"
        _, items = E.drive_plan(sv, drive)
        self.assertEqual([i["state"] for i in items], ["new"])
        with redirect_stdout(io.StringIO()) as out:
            E.drive_report(drive, items, dry_run=True)
        self.assertFalse((drive / pdf.relative_to(self.root)).exists())    # a dry run copies nothing
        self.assertIn("new 1", out.getvalue())
        with redirect_stdout(io.StringIO()):
            E.drive_report(drive, items)
        copy = drive / pdf.relative_to(self.root)
        self.assertEqual(copy.read_bytes(), b"%PDF-1")
        self.assertEqual([i["state"] for i in E.drive_plan(sv, drive)[1]], ["same"])
        os.utime(copy, (copy.stat().st_atime, copy.stat().st_mtime + 60))   # changed on Drive: not overwritten
        self.assertEqual([i["state"] for i in E.drive_plan(sv, drive)[1]], ["conflict"])

    def test_no_drive(self):
        self.write({C5A: ("1", ["Petrenko Ivan"])})
        with mock.patch.object(DR, "find_drive", lambda fm: None):
            self.assertEqual(E.drive_plan(E.survey(SEM)), (None, []))
        with redirect_stdout(io.StringIO()) as out:
            E.drive_report(None, [])
        self.assertIn("not found", out.getvalue())


@unittest.skipUnless(PDF.tool("soffice", PDF.SOFFICE_MAC) and PDF.tool("pdfinfo"), "LibreOffice and pdfinfo are needed")
class Build(Root):
    def setUp(self):
        super().setUp()
        patch = mock.patch.object(DR, "find_drive", lambda fm: None)
        patch.start()
        self.addCleanup(patch.stop)

    def test_one_page_then_unchanged_then_updated(self):
        many = [f"Student{i:02d} Name{i:02d}" for i in range(1, 19)]   # 18: the largest subgroup
        self.write({C5A: ("1", many), C5B: ("2", ["Koval Oleh"])})
        done = E.build(E.survey(SEM), today=TODAY)
        self.assertEqual(sorted(d[0] for d in done), [C5A, C5B])
        self.assertGreaterEqual({d[0]: d[2] for d in done}[C5A], 18)      # room for the other half of the class
        sv = E.survey(SEM)
        self.assertEqual([c["state"] for c in sv["classes"]], ["current", "current"])
        for c in sv["classes"]:
            self.assertEqual(PDF.info(c["path"])["pages"], 1)
        self.assertEqual(E.build(sv, today=TODAY), [])                     # nothing changed: nothing written
        self.write({C5A: ("1", many), C5B: ("2", ["Koval Oleh", "Melnyk Iryna"])})
        sv = E.survey(SEM)
        self.assertEqual([c["state"] for c in sv["classes"]], ["current", "outdated"])
        self.assertEqual([d[0] for d in E.build(sv, today=TODAY)], [C5B])

    def test_main_makes_the_file_of_all_classes(self):
        self.write({C5A: ("1", ["Petrenko Ivan"]), C5B: ("2", ["Koval Oleh"])})
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(E.main(["build", "--semester", SEM]), 0)
        sv = E.survey(SEM)
        self.assertIn("all classes new: 2 pages", out.getvalue())
        self.assertEqual(PDF.info(sv["all"]["path"])["pages"], 2)
        self.assertEqual(sv["all"]["state"], "current")
        with redirect_stdout(io.StringIO()) as out:
            E.main(["build", "--semester", SEM])
        self.assertIn("all classes unchanged", out.getvalue())
        self.write({C5A: ("1", ["Petrenko Ivan", "Melnyk Iryna"]), C5B: ("2", ["Koval Oleh"])})
        with redirect_stdout(io.StringIO()) as out:
            E.main(["build", "--semester", SEM])
        self.assertIn("all classes updated", out.getvalue())


if __name__ == "__main__":
    unittest.main()
