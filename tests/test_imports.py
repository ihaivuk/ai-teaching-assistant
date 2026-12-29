"""The scripts import each other without cycles; scripts/lib/ stays at the bottom."""
import ast
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"


def modules():
    """{module name: path}: 'lessons', 'lib.pdf'."""
    out = {p.stem: p for p in SCRIPTS.glob("*.py")}
    out.update({f"lib.{p.stem}": p for p in (SCRIPTS / "lib").glob("*.py") if p.stem != "__init__"})
    return out


def imported(path, known):
    """Project modules a file imports, inside functions too: a cycle hidden in a function is still a cycle."""
    found = set()
    for n in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(n, ast.Import):
            found |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module:
            found |= {n.module} | {f"{n.module}.{a.name}" for a in n.names}
    return found & set(known)


def cycle(graph):
    """Modules of one import cycle in order, or []."""
    done = set()

    def walk(name, path):
        if name in path:
            return path[path.index(name):] + [name]
        if name in done:
            return []
        for other in sorted(graph[name]):
            hit = walk(other, path + [name])
            if hit:
                return hit
        done.add(name)
        return []

    return next((hit for hit in (walk(name, []) for name in sorted(graph)) if hit), [])


class Imports(unittest.TestCase):
    def setUp(self):
        known = modules()
        self.graph = {name: imported(path, known) for name, path in known.items()}

    def test_no_cycles(self):
        self.assertEqual(cycle(self.graph), [])

    def test_lib_imports_only_lessons_and_lib(self):
        for name, others in self.graph.items():
            if name.startswith("lib."):
                self.assertEqual([o for o in others if o != "lessons" and not o.startswith("lib.")], [], name)

    def test_a_cycle_is_found(self):
        self.assertEqual(cycle({"a": {"b"}, "b": {"c"}, "c": {"b"}, "d": set()}), ["b", "c", "b"])
        self.assertIn("lib.storage", self.graph["profiles"])   # 'from lib import storage' is seen


if __name__ == "__main__":
    unittest.main()
