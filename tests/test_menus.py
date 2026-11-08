"""Tests for the verified menu steps: data/config/menus.md, profiles.menus and validate.check_menus."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _data  # noqa: E402,F401  (examples/data before the scripts are imported)
import profiles as P  # noqa: E402
import validate as V  # noqa: E402

HEAD = '---\nstep_separator: " > "\n---\n\n| p | os | action | steps | verified |\n| --- | --- | --- | --- | --- |\n'


class Menus(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name, "menus.md")
        V.errors.clear()
        V.warnings.clear()

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rows):
        self.path.write_text(HEAD + rows, encoding="utf-8")

    def test_example_file_is_valid(self):
        V.check_menus()
        self.assertEqual(V.errors, [])

    def test_rows_for_systems_in_use(self):
        self.write("| LibreOffice Writer | ubuntu-24.04 | Insert table | Table > Insert | 2026-11-14 |\n"
                   "| KolourPaint | ubuntu-24.04 | Save | File > Save as |  |\n"
                   "| KolourPaint | macos | Save | File > Save |  |\n")
        with mock.patch.object(P, "MENUS", self.path):
            rows = P.menus()
            self.assertEqual([(r["program"], r["verified"]) for r in rows],
                             [("LibreOffice Writer", "2026-11-14"), ("KolourPaint", "")])
            self.assertEqual(len(P.menus("kolourpaint")), 1)

    def test_valid_rows(self):
        self.write("| LibreOffice Writer | ubuntu-24.04 | Insert table | Table > Insert | 2026-11-14 |\n")
        V.check_menus(self.path)
        self.assertEqual(V.errors, [])

    def test_errors(self):
        self.write("| Photoshop | ubuntu-24.04 | New | File > New | 2026-11-14 |\n"
                   "| LibreOffice Writer | ubuntu-24.04 | Insert | Table > Insert | 2999-01-01 |\n"
                   "| LibreOffice Writer | ubuntu-24.04 | insert | Table > Insert |  |\n"
                   "| LibreOffice Writer | ubuntu-24.04 |  |  |  |\n")
        V.check_menus(self.path)
        text = " ".join(V.errors)
        for part in ("not in config/classroom.md", "past YYYY-MM-DD", "second row", "action and steps are required"):
            self.assertIn(part, text)

    def test_unknown_system_warns(self):
        self.write("| LibreOffice Writer | macos | Insert | Table > Insert |  |\n")
        V.check_menus(self.path)
        self.assertTrue([w for w in V.warnings if "not in use" in w])


if __name__ == "__main__":
    unittest.main()
