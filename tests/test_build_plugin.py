"""Tests for scripts/build_plugin.py: the skills pass the plugin checks, broken ones are caught."""
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _data  # noqa: E402,F401  (examples/data before the scripts are imported)
import build_plugin as B  # noqa: E402


class RealSkills(unittest.TestCase):
    def test_no_problems(self):
        manifest, skills, problems = B.check()
        self.assertEqual(problems, [])
        self.assertEqual(manifest["name"], "ai-teaching-assistant")
        self.assertIn("mriia-lesson-publish", [s for s, _ in skills])

    def test_archive_holds_manifest_and_skills_only(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(B, "DIST", Path(tmp)):
            out = B.build(B.check()[0])
            names = zipfile.ZipFile(out).namelist()
        self.assertIn(".claude-plugin/plugin.json", names)
        self.assertTrue(all(n == ".claude-plugin/plugin.json" or n.startswith("skills/") for n in names))
        self.assertFalse([n for n in names if ".DS_Store" in n])
        self.assertFalse([n for n in names if "/evals/" in n])


class BrokenSkills(unittest.TestCase):
    def check_with(self, name, text):
        with tempfile.TemporaryDirectory() as tmp:
            skills = Path(tmp) / "skills"
            shutil.copytree(B.SKILLS / "mriia-core", skills / "mriia-core")
            (skills / name).mkdir()
            (skills / name / "SKILL.md").write_text(text, encoding="utf-8")
            with mock.patch.object(B, "SKILLS", skills), mock.patch.object(B, "ROOT", Path(tmp)):
                return B.check()[2]

    def test_name_differs_from_folder(self):
        problems = self.check_with("x-skill", "---\nname: y-skill\ndescription: d\nversion: 1.0.0\n---\n")
        self.assertTrue([p for p in problems if "must equal the folder name" in p], problems)

    def test_no_version(self):
        problems = self.check_with("x-skill", "---\nname: x-skill\ndescription: d\n---\n")
        self.assertTrue([p for p in problems if "version" in p], problems)

    def test_long_description(self):
        problems = self.check_with("x-skill", f"---\nname: x-skill\ndescription: {'d' * 1025}\nversion: 1.0.0\n---\n")
        self.assertTrue([p for p in problems if "description longer" in p], problems)

    def test_tag_in_description(self):
        problems = self.check_with("x-skill", "---\nname: x-skill\ndescription: table journal_<semester>\nversion: 1.0.0\n---\n")
        self.assertTrue([p for p in problems if "XML tags" in p], problems)

    def test_no_front_matter(self):
        problems = self.check_with("x-skill", "# Skill\n")
        self.assertTrue([p for p in problems if "front matter" in p], problems)


class Unbumped(unittest.TestCase):
    """Warnings when skills changed after the last build without a version bump."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.skills = root / "skills"
        for name in ("mriia-core", "lesson-core"):
            shutil.copytree(B.SKILLS / name, self.skills / name, ignore=shutil.ignore_patterns("evals"))
        manifest = root / ".claude-plugin/plugin.json"
        manifest.parent.mkdir()
        manifest.write_text('{"name": "x-plugin", "version": "1.0.0"}', encoding="utf-8")
        self.patches = [mock.patch.object(B, "SKILLS", self.skills), mock.patch.object(B, "ROOT", root),
                        mock.patch.object(B, "MANIFEST", manifest), mock.patch.object(B, "DIST", root / "dist")]
        for p in self.patches:
            p.start()
        self.manifest = B.check()[0]
        self.old = B.build(self.manifest)

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def warnings(self):
        manifest, skills, _ = B.check()
        return B.unbumped(manifest, skills, self.old)

    def bump(self, path, old, new):
        path.write_text(path.read_text(encoding="utf-8").replace(old, new, 1), encoding="utf-8")

    def test_no_change_no_warning(self):
        self.assertEqual(self.warnings(), [])

    def test_change_without_bump(self):
        with open(self.skills / "lesson-core/SKILL.md", "a", encoding="utf-8") as f:
            f.write("\nnew line\n")
        w = self.warnings()
        self.assertEqual(len(w), 2, w)
        self.assertIn("skills/lesson-core: changed", w[0])
        self.assertIn("plugin version still 1.0.0", w[1])

    def test_bumped_skill_and_plugin(self):
        path = self.skills / "lesson-core/SKILL.md"
        version = B.front_matter(path)["version"]
        with open(path, "a", encoding="utf-8") as f:
            f.write("\nnew line\n")
        self.bump(path, f"version: {version}", "version: 99.0.0")
        self.bump(B.MANIFEST, "1.0.0", "1.0.1")
        self.assertEqual(self.warnings(), [])

    def test_no_archive_no_warning(self):
        self.old.unlink()
        self.assertEqual(self.warnings(), [])


class FrontMatter(unittest.TestCase):
    def parse(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "SKILL.md"
            path.write_text(text, encoding="utf-8")
            return B.front_matter(path)

    def test_quotes_removed(self):
        fm = self.parse("---\nname: \"x-skill\"\nversion: '0.1.0'\ndescription: 'it''s d'\n---\n")
        self.assertEqual(fm, {"name": "x-skill", "version": "0.1.0", "description": "it's d"})

    def test_plain_values_kept(self):
        fm = self.parse("---\nname: x-skill\nversion: 0.1.0\ndescription: don't 'quote' me\n---\n")
        self.assertEqual(fm["version"], "0.1.0")
        self.assertEqual(fm["description"], "don't 'quote' me")


if __name__ == "__main__":
    unittest.main()
