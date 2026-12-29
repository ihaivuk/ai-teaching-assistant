"""Tests for scripts/run_tests.py on temporary test modules."""
import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import run_tests as R  # noqa: E402

GOOD = "import unittest\nclass A(unittest.TestCase):\n    def test_a(self):\n        pass\n    def test_b(self):\n        pass\n"
SKIP = "import unittest\nclass A(unittest.TestCase):\n    @unittest.skip('no tool')\n    def test_a(self):\n        pass\n"
BAD = "import unittest\nclass A(unittest.TestCase):\n    def test_a(self):\n        self.assertEqual(1, 2)\n"


class RunTests(unittest.TestCase):
    def run_main(self, *args, **modules):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()) as out:
            for name, text in modules.items():
                Path(tmp, f"test_{name}.py").write_text(text, encoding="utf-8")
            code = R.main(list(args), Path(tmp))
        return code, out.getvalue()

    def test_all_pass(self):
        code, out = self.run_main(one=GOOD, two=SKIP)
        self.assertEqual(code, 0)
        self.assertIn("Ran 3 tests of 2 modules", out)
        self.assertIn("skipped 1: OK", out)

    def test_a_failure_fails_the_run_and_is_shown(self):
        code, out = self.run_main(one=GOOD, two=BAD)
        self.assertEqual(code, 1)
        self.assertIn("AssertionError: 1 != 2", out)
        self.assertIn("FAILED test_two.py", out)

    def test_a_module_that_does_not_start_or_has_no_tests_fails(self):
        for text in ("import no_such_module\n", "x = 1\n", "def broken(:\n"):
            self.assertEqual(self.run_main(one=GOOD, two=text)[0], 1, text)

    def test_only_the_named_modules(self):
        self.assertIn("Ran 2 tests of 1 modules", self.run_main("one", one=GOOD, two=BAD)[1])
        with self.assertRaises(SystemExit):
            self.run_main("three", one=GOOD)

    def test_no_modules_at_all_is_an_error(self):
        with self.assertRaises(SystemExit):
            self.run_main()

    def test_hook_uses_it(self):
        self.assertIn("python3 scripts/run_tests.py || exit 1", (R.ROOT / "scripts/pre-commit").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
