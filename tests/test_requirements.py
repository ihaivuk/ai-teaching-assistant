"""REQUIREMENTS.md stays in step with the software scripts/check_env.py checks."""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _data  # noqa: E402,F401  (examples/data before the scripts are imported)
import check_env as C  # noqa: E402

DOC = (ROOT / "REQUIREMENTS.md").read_text(encoding="utf-8")
SOURCE = (ROOT / "scripts/check_env.py").read_text(encoding="utf-8")


class Requirements(unittest.TestCase):
    def test_every_checked_tool_is_listed(self):
        tools = set(re.findall(r'\btool\("\w+", "(\w+)"', SOURCE)) | {name for name, _ in C.POPPLER}
        self.assertTrue({"git", "node", "soffice", "pdfunite"} <= tools, tools)
        self.assertEqual(sorted(t for t in tools if f"`{t}`" not in DOC), [])

    def test_every_package_is_listed(self):
        self.assertEqual([p for p in C.NODE_PACKAGES + ["openpyxl"] if f"`{p}`" not in DOC], [])

    def test_package_files(self):
        # Node packages come from package.json; requirements.txt holds the only Python package
        deps = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["dependencies"]
        self.assertEqual(C.NODE_PACKAGES, sorted(deps))
        self.assertTrue(all(re.match(r"^\^\d+\.\d+\.\d+$", v) for v in deps.values()), deps)
        lines = [l for l in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines() if l and not l.startswith("#")]
        self.assertEqual([re.split(r"[<>=]", l)[0] for l in lines], ["openpyxl"])
        for name in ("requirements.txt", "package.json"):
            self.assertIn(f"`{name}`", DOC)

    def test_check_env_points_here(self):
        self.assertIn("REQUIREMENTS.md", C.__doc__)


if __name__ == "__main__":
    unittest.main()
