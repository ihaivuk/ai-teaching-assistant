"""Test parameters in the profiles: layering, validation, salt catalog."""
import shutil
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


class Layers(unittest.TestCase):
    def test_more_specific_layer_wins(self):
        primary, junior, senior = (P.resolve(g)["test"] for g in ("4", "5", "9"))
        self.assertEqual((primary["questions_lesson"], primary["choice_share"], primary["ai_salt"]), ("10", "100", []))
        self.assertEqual((junior["questions_lesson"], junior["choice_share"], junior["cognitive_noise"], junior["ai_salt"]),
                         ("10", "100", "false", []))
        self.assertEqual(senior["ai_salt"], ["marked_trap", "detail_dependency", "false_premise"])

    def test_every_grade_has_every_parameter(self):
        names = set(V.TEST_NUMBERS) | set(V.TEST_FLAGS) | set(V.TEST_CHOICES) | {"ai_salt"}
        for g in ("3", "4", "5", "6", "9", "11"):
            self.assertEqual(set(P.resolve(g)["test"]), names, g)


class Validation(unittest.TestCase):
    def setUp(self):
        V.errors.clear()
        self.tmp = Path(tempfile.mkdtemp())
        shutil.copytree(V.DATA / "profiles", self.tmp / "profiles")
        shutil.copytree(V.DATA / "config", self.tmp / "config")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def check(self, old, new):
        p = self.tmp / "profiles/common.md"
        p.write_text(p.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")
        with mock.patch.object(V, "DATA", self.tmp), mock.patch.object(V.L, "PROFILES", self.tmp / "profiles"):
            V.check_test_params()
        return " ".join(V.errors)

    def test_example_profiles_are_valid(self):
        self.assertEqual(self.check("", ""), "")

    def test_number_out_of_range(self):
        self.assertIn("test_choice_share must be a number 0..100", self.check("test_choice_share: 30", "test_choice_share: 130"))

    def test_flag(self):
        self.assertIn("test_noise must be true or false", self.check("test_noise: true", "test_noise: yes"))

    def test_option_style_values(self):
        self.assertIn("test_option_style must be one of short, plain, verbose",
                      self.check("test_option_style: plain", "test_option_style: long"))

    def test_option_style_by_band(self):
        self.assertEqual([P.resolve(g)["test"]["option_style"] for g in ("3", "5", "9", "11")], ["short", "plain", "verbose", "verbose"])

    def test_unknown_salt_and_parameter(self):
        text = self.check("false_premise]", "false_premise, magic]")
        self.assertIn("unknown kind 'magic'", text)
        self.assertIn("unknown test parameter test_colour", self.check("general_section", "test_colour: red\ngeneral_section"))


    def family(self, old, new):
        p = self.tmp / "config/family-test.md"
        p.write_text(p.read_text(encoding="utf-8").replace(old, new, 1), encoding="utf-8")
        with mock.patch.object(V, "DATA", self.tmp):
            V.check_family_test()
        return " ".join(V.errors)

    def test_family_config(self):
        self.assertEqual(self.family("", ""), "")
        # the form title moved to config/test-kinds.md: a title left here is only a warning
        V.warnings.clear()
        self.assertEqual(self.family("---\n", "---\ntitle: \"T {grade}\"\n"), "")
        self.assertIn("title is not used", " ".join(V.warnings))

    def links(self, name, old, new):
        p = self.tmp / "config" / name
        p.write_text(p.read_text(encoding="utf-8").replace(old, new, 1), encoding="utf-8")
        with mock.patch.object(V, "DATA", self.tmp):
            V.check_test_links()
        return " ".join(V.errors)

    def test_test_links_config(self):
        self.assertEqual(self.links("test-links.md", "", ""), "")
        self.assertEqual(self.links("test-links.md", "color_individual: grey", "color_individual: purple"), "")   # grey in the palette too
        self.assertIn("unknown placeholders ['student']", self.links("test-links.md", "{lessons})", "{student})"))
        V.errors.clear()
        self.assertIn("color_unit: one of", self.links("test-links.md", "color_unit: orange", "color_unit: red"))
        V.errors.clear()
        self.assertIn("(results)", self.links("test-links.md", "results: \"", "results: \"X"))
        V.errors.clear()
        self.assertIn("edit_link: unknown placeholders", self.links("test-links.md", "edit_link: \"", "edit_link: \"{link} "))
        V.errors.clear()
        self.assertIn("no artifact test_links", self.links("storage.md", "| test_links |", "| old_test_links |"))
        V.errors.clear()
        self.assertIn("no test_note_file", self.links("storage.md", "test_note_file:", "old_note_file:"))
        V.errors.clear()
        self.assertIn("(comment_individual)", self.links("test-links.md", "comment_individual: \"", "comment_individual: \"X"))
        V.errors.clear()
        self.assertIn("note_line: unknown placeholders", self.links("test-links.md", "note_line: \"", "note_line: \"{date} "))

    def kinds(self, old, new):
        p = self.tmp / "config/test-kinds.md"
        p.write_text(p.read_text(encoding="utf-8").replace(old, new, 1), encoding="utf-8")
        with mock.patch.object(V, "DATA", self.tmp):
            V.check_test_kinds()
        return " ".join(V.errors)

    def test_form_descriptions_of_every_kind(self):
        self.assertEqual(self.kinds("", ""), "")
        self.assertIn("description_family: unknown placeholders ['students']", self.kinds("{sections} \u2014", "{students} \u2014"))
        V.errors.clear()
        self.assertIn("(description_unit)", self.kinds("description_unit: \"", "description_unit: \"X"))
        V.errors.clear()
        self.assertIn("description_lesson uses {ai_notice}", self.kinds("description_ai_notice: \"", "description_ai_notice: \"X"))
        V.errors.clear()
        self.assertIn("reference_phrases must be a [list]", self.kinds("reference_phrases: [", "reference_phrases: x ["))

    def test_family_description_moved(self):
        V.warnings.clear()
        self.assertEqual(self.family("---\n", "---\ndescription_section: \"X\"\n"), "")
        self.assertIn("description_section is not used here", " ".join(V.warnings))

    def test_family_parents_messages(self):
        self.assertIn("unknown placeholders ['class']", self.family("{deadline}", "{class}"))
        V.errors.clear()
        self.assertIn("(parents_start_section)", self.family("parents_start_section: \"", "parents_start_section: \"X"))
        V.errors.clear()
        self.assertIn("unknown placeholders ['link']", self.family("{scale_max} \u0431\u0430\u043b\u0456\u0432", "{link}"))

    def test_family_parents_messages_optional(self):
        self.assertEqual(self.family("parents_start_section:", "old_parents_start_section:"), "")

    def test_family_numbers_and_folder(self):
        self.assertIn("tolerance must be a number", self.family("tolerance: 20", "tolerance: lots"))
        V.errors.clear()
        self.assertIn("no family_tests_dir", self.family_storage("config/storage.md", "family_tests_dir:", "old_family_tests_dir:"))
        V.errors.clear()
        self.assertIn("no family_forms_dir", self.family_storage("config/drive-copy.md", "family_forms_dir:", "old_family_forms_dir:"))

    def family_storage(self, name, old, new):
        p = self.tmp / name
        p.write_text(p.read_text(encoding="utf-8").replace(old, new, 1), encoding="utf-8")
        with mock.patch.object(V, "DATA", self.tmp):
            V.check_family_test()
        return " ".join(V.errors)

    def test_family_question_target_in_range(self):
        self.assertIn("test_family_questions must be a number 1..100", self.check("test_family_questions: 50", "test_family_questions: 500"))


if __name__ == "__main__":
    unittest.main()
