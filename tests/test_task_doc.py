"""Tests for skills/lesson-core/scripts/build_task_doc.js: syntax colours, placeholders, output, check and show."""
import json
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path

BUILDER = Path(__file__).resolve().parent.parent / "skills" / "lesson-core" / "scripts" / "build_task_doc.js"
NODE = shutil.which("node")


def node_path():
    npm = shutil.which("npm")
    if not (NODE and npm):
        return None
    root = subprocess.run([npm, "root", "-g"], capture_output=True, text=True).stdout.strip()
    ok = subprocess.run([NODE, "-e", "require('docx')"], env={"NODE_PATH": root, "PATH": str(Path(NODE).parent)},
                        capture_output=True).returncode == 0
    return root if ok else None


NODE_PATH = node_path()
PH_OPEN, PH_CLOSE = "\u27E6", "\u27E7"


@unittest.skipUnless(NODE_PATH, "node with the docx package is not available")
class TaskDoc(unittest.TestCase):
    def build(self, data):
        with tempfile.TemporaryDirectory() as tmp:
            src, out = Path(tmp, "task.json"), Path(tmp, "task.docx")
            src.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            run = subprocess.run([NODE, str(BUILDER), str(src), str(out)], capture_output=True, text=True,
                                 env={"NODE_PATH": NODE_PATH, "PATH": str(Path(NODE).parent)})
            self.assertEqual(run.returncode, 0, run.stderr)
            with zipfile.ZipFile(out) as z:
                return z.read("word/document.xml").decode("utf-8")

    def test_pascal_colours_and_line_numbers(self):
        xml = self.build({"title": "T", "blocks": [{"code": ["begin", "  writeln('Hi'); { note }", "end."],
                                                    "lang": "pascal", "line_numbers": True}]})
        self.assertIn('w:color w:val="1F3FA6"', xml)   # keyword
        self.assertIn('w:color w:val="B3261E"', xml)   # string
        self.assertIn('w:color w:val="6B7280"', xml)   # comment
        self.assertIn('w:color w:val="9AA0A6"', xml)   # line number
        self.assertIn("Hi", xml)

    def test_placeholder_highlighted_without_brackets(self):
        xml = self.build({"title": "T", "blocks": [{"text": "Change " + PH_OPEN + "n" + PH_CLOSE + " now",
                                                    "code": ["x := random(" + PH_OPEN + "?" + PH_CLOSE + ");"],
                                                    "lang": "pascal"}]})
        self.assertNotIn(PH_OPEN, xml)
        self.assertNotIn(PH_CLOSE, xml)
        self.assertEqual(xml.count('w:highlight w:val="yellow"'), 2)

    def test_empty_placeholder_is_blank_underlined_slot(self):
        xml = self.build({"title": "T", "blocks": [{"code": ["n := random(" + PH_OPEN + PH_CLOSE + ") + 1;",
                                                             "  " + PH_OPEN + "      " + PH_CLOSE + " writeln('x');"],
                                                    "lang": "pascal"}]})
        self.assertEqual(xml.count('w:highlight w:val="yellow"'), 2)
        self.assertEqual(xml.count('w:u w:val="single"'), 2)
        self.assertIn(">" + "\u00A0" * 4 + "<", xml)
        self.assertIn(">" + "\u00A0" * 6 + "<", xml)

    def test_placeholders_and_inline_code_have_background(self):
        xml = self.build({"title": "T", "blocks": [{"text": "Use `case` here", "code": ["x := " + PH_OPEN + PH_CLOSE + ";"],
                                                    "lang": "pascal"}]})
        self.assertEqual(xml.count('w:fill="FFFF00"'), 1)    # placeholder slot
        self.assertEqual(xml.count('w:fill="E8ECF2"'), 1)    # inline code

    def test_color_block_has_band_and_tint(self):
        xml = self.build({"title": "T", "blocks": [{"heading": "Step 1", "color": "blue", "steps": ["a", "b"]},
                                                    {"memo": {"title": "Hints", "color": "yellow", "lines": ["x"]}}]})
        self.assertIn('w:fill="1E88E5"', xml)               # blue band
        self.assertEqual(xml.count('w:fill="E8F3FD"'), 2)   # blue tint on both steps
        self.assertIn('w:fill="B8860B"', xml)               # yellow band of the memo

    def test_unknown_color_fails(self):
        self.assertIn("unknown color", self.fails({"title": "T", "blocks": [{"heading": "H", "color": "teal", "text": "x"}]}))

    def test_mascot_adds_picture_beside_intro(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, out = Path(tmp, "task.json"), Path(tmp, "task.docx")
            src.write_text(json.dumps({"title": "T", "intro": "Hello", "mascot": True, "blocks": []}), encoding="utf-8")
            run = subprocess.run([NODE, str(BUILDER), str(src), str(out)], capture_output=True, text=True,
                                 env={"NODE_PATH": NODE_PATH, "PATH": str(Path(NODE).parent)})
            if run.returncode != 0 and "Cannot find module" in run.stderr:
                self.skipTest("slide libraries are not installed")
            self.assertEqual(run.returncode, 0, run.stderr)
            with zipfile.ZipFile(out) as z:
                self.assertTrue(any(n.startswith("word/media/") for n in z.namelist()))
                self.assertIn("Hello", z.read("word/document.xml").decode("utf-8"))

    def test_plain_code_without_lang_is_unchanged(self):
        xml = self.build({"title": "T", "blocks": [{"code": ["begin end."]}]})
        self.assertNotIn('w:color w:val="1F3FA6"', xml)
        self.assertIn("begin end.", xml)

    def test_output_check_and_show_in_order(self):
        xml = self.build({"title": "T", "compact": True, "blocks": [{"code": ["x"], "output": ["SCREEN"], "check": "CHECK",
                                                                     "show": {"title": "SHOW", "lines": ["what"]}}]})
        self.assertLess(xml.index("SCREEN"), xml.index("CHECK"))
        self.assertLess(xml.index("CHECK"), xml.index("SHOW"))
        self.assertIn('w:val="dashed"', xml)
        self.assertIn('w:lineRule="exact"', xml)    # low 6 pt gaps, not full empty lines

    def fails(self, data):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp, "task.json")
            src.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            run = subprocess.run([NODE, str(BUILDER), str(src), str(Path(tmp, "o.docx"))], capture_output=True, text=True,
                                 env={"NODE_PATH": NODE_PATH, "PATH": str(Path(NODE).parent)})
            self.assertNotEqual(run.returncode, 0)
            return run.stderr

    def test_unknown_lang_fails(self):
        self.assertIn("unknown lang", self.fails({"title": "T", "blocks": [{"code": ["x"], "lang": "cobol"}]}))

    def test_latin_code_rejects_cyrillic_in_code_and_output(self):
        err = self.fails({"title": "T", "latin_code": True, "blocks": [
            {"code": ["writeln('Ok');", "writeln('\u0422\u0430\u043a');"], "output": ["\u041d\u0456"]}]})
        self.assertIn("block 1 code line 2", err)
        self.assertIn("block 1 output line 1", err)
        self.assertNotIn("code line 1:", err)

    def test_latin_code_allows_placeholders_and_cyrillic_prose(self):
        self.build({"title": "\u0413\u0440\u0430", "latin_code": True, "blocks": [
            {"text": "\u0417\u043c\u0456\u043d\u0438", "code": ["n := random(" + PH_OPEN + "?" + PH_CLOSE + ");"]}]})


if __name__ == "__main__":
    unittest.main()
