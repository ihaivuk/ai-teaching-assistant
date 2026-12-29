"""The documents about the project itself stay true: CLAUDE.md, docs/COMMANDS.md, docs/DECISIONS.md, README.md."""
import re
import unittest
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLAUDE_MAX = 12000   # characters; CLAUDE.md is loaded into every conversation: rules and links only


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def scripts():
    return {p.name for p in (ROOT / "scripts").glob("*.py")}


def skills():
    return {p.parent.name for p in (ROOT / "skills").glob("*/SKILL.md")}


class Commands(unittest.TestCase):
    def test_every_script_is_listed(self):
        named = set(re.findall(r"\b[a-z_]+\.py\b", read("docs/COMMANDS.md")))
        self.assertEqual(scripts() - named, set())

    def test_every_command_exists(self):
        blocks = re.findall(r"```bash\n(.*?)```", read("docs/COMMANDS.md"), re.S)
        lines = [line for block in blocks for line in block.splitlines() if line.strip()]
        self.assertGreater(len(lines), 40)
        for line in lines:
            with self.subTest(line=line[:60]):
                self.assertIn(line.split()[0], scripts())
                self.assertIn("#", line)

    def test_skills_named_in_commands_exist(self):
        named = set(re.findall(r"\b(?:mriia|lesson|family|student|students|class|evacuation|textbook|annual|my)"
                               r"(?:-[a-z]+)+\b", " ".join(re.findall(r"\(\u0441\u043a\u0456\u043b[^)]*\)", read("docs/COMMANDS.md")))))
        self.assertGreater(len(named), 10)
        self.assertEqual(named - skills(), set())


class ClaudeMd(unittest.TestCase):
    def test_short(self):
        self.assertLessEqual(len(read("CLAUDE.md")), CLAUDE_MAX)

    def test_no_dated_decisions(self):
        self.assertEqual(re.findall(r"\d\d\.\d\d\.\d{4}", read("CLAUDE.md")), [])

    def test_paths_exist(self):
        paths = re.findall(r"`((?:docs|scripts|skills|tests|reference|examples)/[^`<>* ]+)`", read("CLAUDE.md"))
        self.assertGreater(len(paths), 10)
        for path in paths:
            with self.subTest(path=path):
                self.assertTrue((ROOT / path).exists())

    def test_skills_that_write_to_mriia_exist(self):
        named = set(re.findall(r"`(mriia-[a-z-]+)`", read("CLAUDE.md")))
        self.assertGreater(len(named), 4)
        self.assertEqual(named - skills(), set())

    def test_the_private_part_is_imported(self):
        self.assertIn("\n@data/CLAUDE.md\n", read("CLAUDE.md"))


class Decisions(unittest.TestCase):
    def test_newest_first(self):
        dates = re.findall(r"^\| (\d\d\.\d\d\.\d{4}) \|", read("docs/DECISIONS.md"), re.M)
        days = [datetime.strptime(d, "%d.%m.%Y") for d in dates]
        self.assertGreater(len(days), 20)
        self.assertEqual(days, sorted(days, reverse=True))


class Readme(unittest.TestCase):
    def test_the_diagram_has_every_skill(self):
        text = read("README.md")
        named = set(re.findall(r"\w+\[\"([a-z]+(?:-[a-z]+)+)", text))
        self.assertEqual(skills() - named, set())
        self.assertEqual(named - skills(), set())


class Links(unittest.TestCase):
    def test_links_between_documents(self):
        for doc in ["README.md", "REQUIREMENTS.md", *(f"docs/{p.name}" for p in (ROOT / "docs").glob("*.md"))]:
            for target in re.findall(r"\]\(([^)#:]+)(?:#[^)]*)?\)", read(doc)):
                with self.subTest(doc=doc, target=target):
                    self.assertTrue(((ROOT / doc).parent / target).exists())


if __name__ == "__main__":
    unittest.main()
