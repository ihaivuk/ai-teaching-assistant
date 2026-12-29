"""Tests for scripts/print_day.py: what is printed and how many copies."""
import shutil
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _data  # noqa: E402,F401  (examples/data before the scripts are imported)
import print_day as PR  # noqa: E402
from lib import pdf as PDF  # noqa: E402
from test_prepare_day import Pack  # noqa: E402
from lib import config as LC  # noqa: E402

A, B, V, G = "\u0410", "\u0411", "\u0412", "\u0413"


class Plan(Pack):
    """Grade 5, lesson 9: 04.11 5-B (first day), 05.11 5-V, 09.11 5-A."""

    def rows(self, day):
        return {r[1]: r for r in PR.plan(day)}

    def test_practice_once_per_parallel(self):
        self.build("2026-11-04")
        self.build("2026-11-09")
        first, later = self.rows("2026-11-04")["practice"], self.rows("2026-11-09")["practice"]
        self.assertEqual(first[4], 12)
        self.assertEqual((later[4], later[5]), (0, "printed on 2026-11-04"))

    def test_profile_turns_print_file_off(self):
        self.build("2026-11-04")
        real = PR.L.profile_fields
        with mock.patch.object(PR.L, "profile_fields", lambda g: {**real(g), "print_lesson": "false"} if int(g) == 5 else real(g)):
            self.assertEqual(PR.plan("2026-11-04"), [])
        self.assertIn("practice", self.rows("2026-11-04"))

    def test_practice_printed_again_when_changed(self):
        self.build("2026-11-04")
        self.build("2026-11-09")
        Path(self.entry("2026-11-09")["files"]["practice"]).write_bytes(b"new sheet")
        later = self.rows("2026-11-09")["practice"]
        self.assertEqual((later[4], later[5]), (12, "changed since 2026-11-04"))

    def test_practice_reprinted_once_then_reused(self):
        self.build("2026-11-04")
        self.build("2026-11-05")
        self.build("2026-11-09")
        for day in ("2026-11-05", "2026-11-09"):  # changed on 05.11, copied unchanged to 09.11
            Path(self.entry(day)["files"]["practice"]).write_bytes(b"new sheet")
        self.assertEqual(self.rows("2026-11-05")["practice"][4:], (12, "changed since 2026-11-04"))
        self.assertEqual(self.rows("2026-11-09")["practice"][4:], (0, "printed on 2026-11-05"))

    def test_assessment_per_student_only_when_expected(self):
        self.build("2026-11-05")
        self.assertNotIn("assessment", self.rows("2026-11-05"))
        self.edit_lesson("revision: 1", "revision: 1\nextra_artifacts: [assessment, assessment_key]")
        e = self.entry("2026-11-05")
        Path(e["files"]["assessment"]).write_text("x", encoding="utf-8")
        row = self.rows("2026-11-05")["assessment"]
        self.assertEqual((row[4], row[5]), (12, "5-" + V))

    def test_missing_file_reported(self):
        self.build("2026-11-04")
        Path(self.entry("2026-11-04")["files"]["practice"]).unlink()
        self.assertEqual(self.rows("2026-11-04")["practice"][5], "file not in the day folder")

    def test_missing_students_count(self):
        self.build("2026-11-05")
        self.edit_lesson("revision: 1", "revision: 1\nextra_artifacts: [assessment]")
        Path(self.entry("2026-11-05")["files"]["assessment"]).write_text("x", encoding="utf-8")
        classes, rules = LC.teacher_config()
        classes["5-" + V] = dict(classes["5-" + V], students=None)
        with mock.patch.object(LC, "teacher_config", return_value=(classes, rules)):
            row = self.rows("2026-11-05")["assessment"]
        self.assertEqual(row[4], 0)
        self.assertIn("no students count", row[5])

    def test_leftover_print_file_reported(self):
        self.build("2026-11-04")
        e = self.build("2026-11-09")  # same sheet as 04.11: nothing to print on 09.11
        out = Path(e["files"]["print_lesson"])
        self.assertEqual(PR.leftover("2026-11-09", PR.plan("2026-11-09")), [])
        out.write_bytes(b"%PDF")
        self.assertEqual(PR.leftover("2026-11-09", PR.plan("2026-11-09")), [out])
        Path(self.entry("2026-11-04")["files"]["print_lesson"]).write_bytes(b"%PDF")
        self.assertEqual(PR.leftover("2026-11-04", PR.plan("2026-11-04")), [])  # it is rebuilt there

    def test_nothing_to_build(self):
        self.assertEqual(PR.build("2026-11-09", [("f", "practice", "t", None, 0, "x")]), [])


@unittest.skipUnless(PDF.tool("soffice", PDF.SOFFICE_MAC) and PDF.tool("pdfunite"), "LibreOffice and pdfunite needed")
class Build(Pack):
    def test_copies_in_one_pdf(self):
        e = self.build("2026-11-04")
        docx = Path(e["files"]["practice"])
        import zipfile
        with zipfile.ZipFile(docx, "w") as z:
            z.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
            z.writestr("_rels/.rels", '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="r1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
            z.writestr("word/document.xml", '<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Task</w:t></w:r></w:p></w:body></w:document>')
        written = PR.build("2026-11-04", PR.plan("2026-11-04"))
        self.assertEqual(len(written), 1)
        out = written[0]
        self.assertEqual(out.parent, Path(e["dir"]))
        self.assertTrue(out.exists())
        import subprocess
        info = subprocess.run([PDF.tool("pdfinfo"), str(out)], capture_output=True, text=True).stdout
        self.assertIn("Pages:           12", info)


if __name__ == "__main__":
    unittest.main()
