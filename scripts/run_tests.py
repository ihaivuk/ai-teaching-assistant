#!/usr/bin/env python3
"""All tests, every module of tests/ in a process of its own, several at a time.

Usage:
  python3 scripts/run_tests.py             # all modules
  python3 scripts/run_tests.py quiz lessons   # only tests/test_quiz.py and tests/test_lessons.py

The same tests as python3 -m unittest discover -s tests, in about a third of the time: the longest module sets
the pace. Prints the output of the modules that failed and the total; exit code 1 when a module fails, does not
start or has no tests.
"""
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS = ROOT / "tests"
WORKERS = min(8, os.cpu_count() or 1)


def run(path):
    """(module file, number of tests, skipped, output when it failed or None)."""
    r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", str(path.parent), "-p", path.name],
                       cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    count = re.search(r"^Ran (\d+) test", r.stderr, re.M)
    skipped = re.search(r"skipped=(\d+)", r.stderr)
    done = int(count[1]) if count else 0
    failed = r.returncode != 0 or not done
    return path.name, done, int(skipped[1]) if skipped else 0, (r.stdout + r.stderr or "no output") if failed else None


def main(argv, tests=TESTS):
    modules = sorted(tests.glob("test_*.py"))
    if argv:
        wanted = {f"test_{a.removeprefix('test_').removesuffix('.py')}.py" for a in argv}
        unknown = wanted - {p.name for p in modules}
        if unknown:
            sys.exit(f"No such test module: {', '.join(sorted(unknown))}")
        modules = [p for p in modules if p.name in wanted]
    if not modules:
        sys.exit(f"No tests in {tests}")
    start = time.time()
    with ThreadPoolExecutor(WORKERS) as pool:
        results = list(pool.map(run, modules))
    failed = [r for r in results if r[3] is not None]
    for name, _, _, output in failed:
        print(f"===== {name}\n{output}")
    skipped = sum(r[2] for r in results)
    print(f"Ran {sum(r[1] for r in results)} tests of {len(results)} modules in {time.time() - start:.1f}s"
          + (f", skipped {skipped}" if skipped else "")
          + (f": FAILED {', '.join(r[0] for r in failed)}" if failed else ": OK"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
