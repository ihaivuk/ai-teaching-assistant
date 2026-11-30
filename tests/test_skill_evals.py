"""Format of the skill test prompts (the layout claude plugin eval reads).

skills/<skill>/evals/<case>/ - public cases: no facts of the teacher's real data, Mriia or iCloud;
a case tagged examples-data runs with ATA_DATA=examples/data. data/evals/<skill>/<case>/ - cases on
the teacher's real environment, in the private data repository (checked when it is there).
"""
import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SKILLS = REPO / "skills"
PRIVATE = REPO / "data" / "evals"  # the real data/, not ATA_DATA: tests read examples/data
CASE_NAME = re.compile(r"^[a-z][a-z0-9-]*$")
RESERVED = {"results", "mocks", "node_modules", "files", "true", "false", "null"}
SETTINGS_KEYS = {"tags", "max_turns", "timeout_seconds", "allowed_tools"}
GRADER_HEAD = "---\ntype: llm\nfocus: trace\nweight: 1\n---\n\n"


def cases():
    return sorted(p for p in [*SKILLS.glob("*/evals/*"), *PRIVATE.glob("*/*")] if p.is_dir())


def skill_of(case):
    """skills/<skill>/evals/<case> or data/evals/<skill>/<case>."""
    return case.parent.parent.name if case.parent.name == "evals" else case.parent.name


class SkillEvals(unittest.TestCase):
    def test_there_are_cases(self):
        # public ones only: a clone without data/ (CI) must find them too
        self.assertGreaterEqual(len([c for c in cases() if c.is_relative_to(SKILLS)]), 5)

    def test_case_layout(self):
        for case in cases():
            with self.subTest(case=str(case.relative_to(REPO))):
                self.assertRegex(case.name, CASE_NAME)
                self.assertNotIn(case.name, RESERVED)
                prompt = (case / "prompt.md").read_text(encoding="utf-8")
                m = re.match(r"^---\n(.*?)\n---\n\n(.+)", prompt, re.S)
                self.assertTrue(m, "prompt.md: settings block, blank line, prompt")
                keys = {line.split(":", 1)[0] for line in m[1].splitlines()}
                self.assertLessEqual(keys, SETTINGS_KEYS)
                self.assertTrue(m[2].strip())
                meta = (case / "case.yaml").read_text(encoding="utf-8")
                self.assertIn('schema_version: "1.1"\n', meta)
                self.assertIn(f"name: {case.name}\n", meta)
                self.assertRegex(meta, r"expected_outcome: \|\n  \S")
                graders = sorted((case / "graders").glob("*.md"))
                self.assertTrue(graders, "at least one grader")
                for g in graders:
                    self.assertRegex(g.name, r"^\d\d-[a-z0-9-]+\.md$")
                    text = g.read_text(encoding="utf-8")
                    self.assertTrue(text.startswith(GRADER_HEAD), g.name)
                    self.assertTrue(text[len(GRADER_HEAD):].strip(), g.name)

    def test_cases_belong_to_existing_skills(self):
        for case in cases():
            self.assertTrue((SKILLS / skill_of(case) / "SKILL.md").exists(), case)

    def test_example_cases_are_tagged_in_public_only(self):
        for case in cases():
            tagged = "examples-data" in (case / "prompt.md").read_text(encoding="utf-8").split("\n---\n")[0]
            if tagged:
                self.assertTrue(case.is_relative_to(SKILLS), case)


if __name__ == "__main__":
    unittest.main()
