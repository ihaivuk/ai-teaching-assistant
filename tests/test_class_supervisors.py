"""Tests for scripts/class_supervisors.py on a temporary root folder with fictional names."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _data  # noqa: E402,F401  (examples/data before the scripts are imported)
import class_supervisors as C  # noqa: E402

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "class_supervisors.py"

STAFF = """---
as_of: 2026-12-01
---

| \u2116 | \u041f\u0440\u0456\u0437\u0432\u0438\u0449\u0435 | \u0406\u043c'\u044f | \u041f\u043e \u0431\u0430\u0442\u044c\u043a\u043e\u0432\u0456 | \u041f\u0440\u0435\u0434\u043c\u0435\u0442(\u0438) | \u0422\u0435\u043b\u0435\u0444\u043e\u043d |
|---|---|---|---|---|---|
| 1 | \u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e | \u0413\u0430\u043d\u043d\u0430 | \u0406\u0432\u0430\u043d\u0456\u0432\u043d\u0430 | \u0411\u0456\u043e\u043b\u043e\u0433\u0456\u044f | +380000000001 |
| 2 | \u041f\u0440\u0438\u043a\u043b\u0430\u0434\u043a\u043e | \u041e\u043b\u0435\u0433 | \u041c\u0438\u043a\u043e\u043b\u0430\u0439\u043e\u0432\u0438\u0447 | \u2014 | |
| 3 | \u0414\u0435\u043c'\u044f\u043d\u0435\u043d\u043a\u043e | \u0406\u0440\u0438\u043d\u0430 | \u041e\u043b\u0435\u0433\u0456\u0432\u043d\u0430 | \u0425\u0456\u043c\u0456\u044f | +380000000003 (\u0439\u043c\u043e\u0432\u0456\u0440\u043d\u043e) |
| 4 | \u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e | \u0413\u0430\u043b\u0438\u043d\u0430 | \u041f\u0435\u0442\u0440\u0456\u0432\u043d\u0430 | \u0424\u0456\u0437\u0438\u043a\u0430 | |

## \u0422\u0435\u043b\u0435\u0444\u043e\u043d\u0438

| Viber | Phone | Maybe | Why |
|---|---|---|---|
| \u0413\u0430\u043d\u043d\u0430 | +380000000009 | \u2014 | \u2014 |
| \u0413\u0430\u043b\u044f | +380000000007 | \u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e, \u0414\u0435\u043c'\u044f\u043d\u0435\u043d\u043a\u043e (\u0413\u0430\u043b\u0438\u043d\u0430) | \u0434\u0432\u0456 \u0413\u0430\u043b\u0438\u043d\u0438 |
| Unknown | +38000000005? | \u2014 | \u043e\u0441\u0442\u0430\u043d\u043d\u044f \u0446\u0438\u0444\u0440\u0430 \u043d\u0435\u0432\u0456\u0434\u043e\u043c\u0430 |
"""

OLD_STAFF = """---
as_of: 2025-09-01
---

| \u2116 | \u041f\u0440\u0456\u0437\u0432\u0438\u0449\u0435 | \u0406\u043c'\u044f | \u041f\u043e \u0431\u0430\u0442\u044c\u043a\u043e\u0432\u0456 | \u041f\u0440\u0435\u0434\u043c\u0435\u0442(\u0438) |
|---|---|---|---|---|
| 1 | \u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e | \u0413\u0430\u043d\u043d\u0430 | \u0406\u0432\u0430\u043d\u0456\u0432\u043d\u0430 | \u0413\u0435\u043e\u0433\u0440\u0430\u0444\u0456\u044f |
"""

LIST = """---
school_year: 2026-27
verified: false
unknown: \u043d\u0435 \u0432\u0456\u0434\u043e\u043c\u043e
columns: [\u041a\u043b\u0430\u0441, \u041a\u043b\u0430\u0441\u043d\u0438\u0439 \u043a\u0435\u0440\u0456\u0432\u043d\u0438\u043a, \u0406\u043d\u0442\u0435\u043b\u0435\u043a\u0442, \u2116 \u043a\u0430\u0431\u0456\u043d\u0435\u0442\u0443, \u041a\u043b\u0430\u0441 \u0443 2025/2026]
---

# \u041a\u043b\u0430\u0441\u043d\u0456 \u043a\u0435\u0440\u0456\u0432\u043d\u0438\u043a\u0438

| \u041a\u043b\u0430\u0441 | \u041a\u043b\u0430\u0441\u043d\u0438\u0439 \u043a\u0435\u0440\u0456\u0432\u043d\u0438\u043a | \u0406\u043d\u0442\u0435\u043b\u0435\u043a\u0442 | \u2116 \u043a\u0430\u0431\u0456\u043d\u0435\u0442\u0443 | \u041a\u043b\u0430\u0441 \u0443 2025/2026 |
| ---- | ---------------- | -------- | ---------- | ---------------- |
| 1-\u0448\u0456 | \u043d\u0435 \u0432\u0456\u0434\u043e\u043c\u043e \u00b3 |  |  | \u2014 |
| 5-\u0410 | \u043d\u0435 \u0432\u0456\u0434\u043e\u043c\u043e \u00b2 | \u0442\u0430\u043a |  | 4-\u0410 |
| 9-\u0412 | \u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e \u0413\u0430\u043d\u043d\u0430 \u0406\u0432\u0430\u043d\u0456\u0432\u043d\u0430 | \u0442\u0430\u043a | 23 | 8-\u0412 |
| 9-\u0411 | \u0414\u0435\u043c\u2019\u044f\u043d\u0435\u043d\u043a\u043e \u0406\u0440\u0438\u043d\u0430 \u041e\u043b\u0435\u0433\u0456\u0432\u043d\u0430 |  | 12 | 8-\u0411 |
| 10-\u0410 | \u0417\u043d\u0438\u043a\u043b\u0438\u0439 \u042f. \u041e. \u00b9 |  | 4 | 9-\u0410 |

\u00b9 \u041d\u0435\u043c\u0430\u0454 \u0432 \u0441\u043f\u0438\u0441\u043a\u0443 \u0441\u043f\u0456\u0432\u0440\u043e\u0431\u0456\u0442\u043d\u0438\u043a\u0456\u0432.

\u00b2 \u041d\u0435 \u0432\u0456\u0434\u043e\u043c\u043e, \u0445\u0442\u043e \u0432 5-\u043c\u0443.

\u00b3 1-\u0448\u0438\u0445 \u043a\u043b\u0430\u0441\u0456\u0432 \u043d\u0435\u043c\u0430\u0454 \u0432 \u0441\u043f\u0438\u0441\u043a\u0443.

## \u0411\u0435\u0437 \u043a\u043b\u0430\u0441\u0443

| \u041a\u043b\u0430\u0441\u043d\u0438\u0439 \u043a\u0435\u0440\u0456\u0432\u043d\u0438\u043a \u0443 2025/2026 | \u2116 \u043a\u0430\u0431\u0456\u043d\u0435\u0442\u0443 | \u041a\u043b\u0430\u0441 \u0443 2025/2026 |
| --- | --- | --- |
| \u041f\u0440\u0438\u043a\u043b\u0430\u0434\u043a\u043e \u041e\u043b\u0435\u0433 \u041c\u0438\u043a\u043e\u043b\u0430\u0439\u043e\u0432\u0438\u0447 | 14 | 11-\u0410 \u2014 \u0432\u0438\u043f\u0443\u0441\u043a 2026 |
"""


class ClassSupervisors(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "materials").mkdir()
        staff = self.root / "staff"
        staff.mkdir()
        (staff / "staff_2026-12-01.md").write_text(STAFF, encoding="utf-8")
        (staff / "staff_2025-09-01.md").write_text(OLD_STAFF, encoding="utf-8")
        (staff / "class-supervisors_2026-27.md").write_text(LIST, encoding="utf-8")
        self.env = mock.patch.dict(os.environ, {"ATA_LIB": str(self.root)})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def run_(self, cmd, arg="", year="2026-27"):
        return C.run(cmd, arg, year)

    def test_class_exact_any_spelling(self):
        for q in ("9-\u0412", "9\u0432", "9 \u0412", "9-B"):
            out = self.run_("class", q)
            self.assertEqual([m["class"] for m in out["matches"]], ["9-\u0412"], q)
        m = out["matches"][0]
        self.assertEqual(m["supervisor"], "\u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e \u0413\u0430\u043d\u043d\u0430 \u0406\u0432\u0430\u043d\u0456\u0432\u043d\u0430")
        self.assertTrue(m["known"] and m["flag"])
        self.assertEqual(m["room"], "23")
        self.assertEqual(m["previous_class"], "8-\u0412")
        self.assertEqual(m["subjects"], "\u0411\u0456\u043e\u043b\u043e\u0433\u0456\u044f")   # the newest staff snapshot
        self.assertEqual((m["phone"], m["phone_note"]), ("+380000000001", None))
        # viber_link of examples/data/config/teacher.yaml with the digits of the phone
        self.assertEqual(m["viber"], "https://example.github.io/ai-teaching-assistant/viber/#380000000001")
        self.assertFalse(out["verified"])
        self.assertEqual(out["staff_as_of"], "2026-12-01")

    def test_viber_link(self):
        tpl = "https://x.github.io/r/viber/#{number}"
        self.assertEqual(C.viber_link("+380 (00) 000-00-01", tpl), "https://x.github.io/r/viber/#380000000001")
        for phone in (None, "", "12345", "+3800000000012345"):   # no phone or not 10-15 digits
            self.assertIsNone(C.viber_link(phone, tpl), phone)
        for bad in ("", "https://x.github.io/r/viber/"):   # no setting or no {number} in it
            self.assertIsNone(C.viber_link("+380000000001", bad), bad)
        # people without a phone get no link; the staff matches of a person get one too
        out = self.run_("person", "\u041f\u0440\u0438\u043a\u043b\u0430\u0434\u043a\u043e")
        self.assertEqual([p["viber"] for p in out["staff_matches"]], [None])
        self.assertEqual([p["viber"] for p in self.run_("person", "\u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e \u0413\u0430\u043d")["staff_matches"]],
                         ["https://example.github.io/ai-teaching-assistant/viber/#380000000001"])

    def test_whole_grade(self):
        out = self.run_("class", "9")
        self.assertEqual(sorted(m["class"] for m in out["matches"]), ["9-\u0411", "9-\u0412"])
        self.assertTrue(out["whole_grade"])

    def test_unknown_supervisor_with_footnote(self):
        m = self.run_("class", "5-\u0410")["matches"][0]
        self.assertFalse(m["known"])
        self.assertEqual(m["supervisor"], "\u043d\u0435 \u0432\u0456\u0434\u043e\u043c\u043e")
        self.assertEqual(m["notes"], ["\u041d\u0435 \u0432\u0456\u0434\u043e\u043c\u043e, \u0445\u0442\u043e \u0432 5-\u043c\u0443."])

    def test_grade_row_answers_for_a_missing_letter(self):
        out = self.run_("class", "1-\u0411")
        self.assertEqual([m["class"] for m in out["matches"]], ["1-\u0448\u0456"])
        self.assertTrue(out["whole_grade"])

    def test_no_such_class(self):
        out = self.run_("class", "7-\u0410")
        self.assertFalse(out["found"])

    def test_person_by_surname_initials_full_name(self):
        for q in ("\u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e \u0413\u0430\u043d\u043d\u0430", "\u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e \u0413. \u0406.", "\u0413\u0430\u043d\u043d\u0430 \u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e", "\u0442\u0435\u0441\u0442\u0435\u043d\u043a\u043e \u0433\u0430\u043d\u043d\u0430 \u0456\u0432\u0430\u043d\u0456\u0432\u043d\u0430"):
            out = self.run_("person", q)
            self.assertEqual([m["class"] for m in out["matches"]], ["9-\u0412"], q)
        # the surname alone: both people of the staff list, one supervisor
        out = self.run_("person", "\u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e")
        self.assertEqual([m["class"] for m in out["matches"]], ["9-\u0412"])
        self.assertEqual(len(out["staff_matches"]), 2)
        # the table of phones of nobody in particular is not the staff list
        self.assertEqual(len(C.load_staff(self.root / "staff" / "staff_2026-12-01.md")[1]), 4)
        self.assertEqual([p["phone"] for p in out["staff_matches"]], ["+380000000001", None])

    def test_person_apostrophes(self):
        for q in ("\u0414\u0435\u043c'\u044f\u043d\u0435\u043d\u043a\u043e", "\u0414\u0435\u043c\u2019\u044f\u043d\u0435\u043d\u043a\u043e", "\u0414\u0435\u043c\u02bc\u044f\u043d\u0435\u043d\u043a\u043e \u0406.\u041e."):
            out = self.run_("person", q)
            self.assertEqual([m["class"] for m in out["matches"]], ["9-\u0411"], q)
            self.assertEqual(out["matches"][0]["subjects"], "\u0425\u0456\u043c\u0456\u044f")
            # a probable phone keeps its note
            self.assertEqual(out["matches"][0]["phone"], "+380000000003")
            self.assertEqual(out["matches"][0]["phone_note"], "\u0439\u043c\u043e\u0432\u0456\u0440\u043d\u043e")

    def test_person_not_in_staff_list(self):
        m = self.run_("person", "\u0417\u043d\u0438\u043a\u043b\u0438\u0439")["matches"][0]
        self.assertEqual(m["class"], "10-\u0410")
        self.assertFalse(m["in_staff_list"])
        self.assertEqual(m["notes"], ["\u041d\u0435\u043c\u0430\u0454 \u0432 \u0441\u043f\u0438\u0441\u043a\u0443 \u0441\u043f\u0456\u0432\u0440\u043e\u0431\u0456\u0442\u043d\u0438\u043a\u0456\u0432."])

    def test_person_without_class(self):
        out = self.run_("person", "\u041f\u0440\u0438\u043a\u043b\u0430\u0434\u043a\u043e")
        self.assertEqual(out["matches"], [])
        self.assertEqual(out["unassigned"][0]["previous"], "11-\u0410 \u2014 \u0432\u0438\u043f\u0443\u0441\u043a 2026")
        self.assertTrue(out["found"])

    def test_loose_phones_by_name(self):
        # the name in Viber fits
        out = self.run_("person", "\u0413\u0430\u043d\u043d\u0430")
        self.assertEqual([x["phone"] for x in out["loose_phones"]], ["+380000000009"])
        self.assertEqual(out["loose_phones"][0]["candidates"], [])
        # a maybe-person fits: 'Surname, Surname (First name)' -> people of the staff list only
        for q in ("\u0413\u0430\u043b\u0438\u043d\u0430", "\u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e \u0413\u0430\u043b\u0438\u043d\u0430", "\u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e"):
            out = self.run_("person", q)
            self.assertEqual([x["viber_name"] for x in out["loose_phones"]], ["\u0413\u0430\u043b\u044f"], q)
        x = out["loose_phones"][0]
        self.assertEqual(x["candidates"], ["\u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e \u0413\u0430\u043b\u0438\u043d\u0430 \u041f\u0435\u0442\u0440\u0456\u0432\u043d\u0430"])
        self.assertEqual(x["why"], "\u0434\u0432\u0456 \u0413\u0430\u043b\u0438\u043d\u0438")
        self.assertEqual(x["viber"], "https://example.github.io/ai-teaching-assistant/viber/#380000000007")
        self.assertEqual(self.run_("person", "\u041f\u0440\u0438\u043a\u043b\u0430\u0434\u043a\u043e")["loose_phones"], [])
        # the loose phones are not people of the staff list
        self.assertEqual(len(C.load_staff(self.root / "staff" / "staff_2026-12-01.md")[1]), 4)

    def test_phone(self):
        # any spelling of the number: by its last 9 digits
        for q in ("+380000000001", "0000000001", "000 000 00 01", "(000) 000-00-01"):
            out = self.run_("phone", q)
            self.assertEqual([p["name"] for p in out["staff_matches"]], ["\u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e \u0413\u0430\u043d\u043d\u0430 \u0406\u0432\u0430\u043d\u0456\u0432\u043d\u0430"], q)
            self.assertEqual([m["class"] for m in out["matches"]], ["9-\u0412"], q)
            self.assertEqual(out["loose_phones"], [], q)
        # a probable phone keeps its note
        m = self.run_("phone", "+380000000003")["staff_matches"][0]
        self.assertEqual(m["phone_note"], "\u0439\u043c\u043e\u0432\u0456\u0440\u043d\u043e")
        # a supervisor of the year before without a class
        self.assertEqual(self.run_("phone", "+380000000002")["unassigned"], [])
        # a loose phone; '?' - an unknown digit
        out = self.run_("phone", "+380000000009")
        self.assertEqual((out["staff_matches"], out["matches"]), ([], []))
        self.assertEqual([x["viber_name"] for x in out["loose_phones"]], ["\u0413\u0430\u043d\u043d\u0430"])
        self.assertEqual([x["viber_name"] for x in self.run_("phone", "0000000051")["loose_phones"]], ["Unknown"])
        self.assertEqual(self.run_("phone", "0000000061")["loose_phones"], [])
        self.assertFalse(self.run_("phone", "+380999999999")["found"])
        with self.assertRaises(SystemExit):
            self.run_("phone", "12345")

    def test_unknown_is_not_a_person(self):
        self.assertEqual(self.run_("person", "\u043d\u0435 \u0432\u0456\u0434\u043e\u043c\u043e")["matches"], [])

    def test_year_fallback(self):
        out = self.run_("class", "9-\u0412", year="2027-28")
        self.assertTrue(out["fallback"])
        self.assertEqual(out["school_year"], "2026-27")
        self.assertFalse(self.run_("class", "9-\u0412")["fallback"])

    def test_cli_json(self):
        res = subprocess.run([sys.executable, str(SCRIPT), "class", "9-\u0412", "--year", "2026-27"],
                             capture_output=True, text=True, env={**os.environ, "ATA_LIB": str(self.root)})
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(json.loads(res.stdout)["matches"][0]["room"], "23")

    def test_no_list(self):
        (self.root / "staff" / "class-supervisors_2026-27.md").unlink()
        with self.assertRaises(SystemExit):
            self.run_("class", "9-\u0412")


LOAD = """---
as_of: 2026-11-16
source: "\u0440\u043e\u0437\u043a\u043b\u0430\u0434 \u043f\u043e \u0432\u0447\u0438\u0442\u0435\u043b\u044f\u0445"
columns: [\u041a\u043b\u0430\u0441, \u041f\u0440\u0435\u0434\u043c\u0435\u0442, \u0412\u0447\u0438\u0442\u0435\u043b\u044c, \u0423\u0440\u043e\u043a\u0456\u0432 \u043d\u0430 \u0442\u0438\u0436\u0434\u0435\u043d\u044c, \u0417\u0431\u0456\u0440\u043d\u0430 \u0433\u0440\u0443\u043f\u0430]
legend_columns: [\u0421\u043a\u043e\u0440\u043e\u0447\u0435\u043d\u043d\u044f, \u041f\u0440\u0435\u0434\u043c\u0435\u0442]
---

# \u0425\u0442\u043e \u0449\u043e \u0432\u0438\u043a\u043b\u0430\u0434\u0430\u0454

| \u0421\u043a\u043e\u0440\u043e\u0447\u0435\u043d\u043d\u044f | \u041f\u0440\u0435\u0434\u043c\u0435\u0442 |
| --- | --- |
| \u0456\u043d1 | \u0456\u043d\u043e\u0437\u0435\u043c\u043d\u0430 \u043c\u043e\u0432\u0430 (\u0430\u043d\u0433\u043b\u0456\u0439\u0441\u044c\u043a\u0430 \u043c\u043e\u0432\u0430) |
| \u0424\u0456\u0437\u043a | \u0444\u0456\u0437\u0438\u0447\u043d\u0430 \u043a\u0443\u043b\u044c\u0442\u0443\u0440\u0430 (\u0444\u0456\u0437\u043a\u0443\u043b\u044c\u0442\u0443\u0440\u0430) |
| \u0424\u0456\u0437\u0438\u043a\u0430 | \u0444\u0456\u0437\u0438\u043a\u0430 |
| \u0423\u043a\u0440\u041c | \u0443\u043a\u0440\u0430\u0457\u043d\u0441\u044c\u043a\u0430 \u043c\u043e\u0432\u0430 |
| \u041a\u0414, \u0417\u0435\u043c\u043b\u044f | ? |

## \u0417\u0430 \u043a\u043b\u0430\u0441\u0430\u043c\u0438

| \u041a\u043b\u0430\u0441 | \u041f\u0440\u0435\u0434\u043c\u0435\u0442 | \u0412\u0447\u0438\u0442\u0435\u043b\u044c | \u0423\u0440\u043e\u043a\u0456\u0432 \u043d\u0430 \u0442\u0438\u0436\u0434\u0435\u043d\u044c | \u0417\u0431\u0456\u0440\u043d\u0430 \u0433\u0440\u0443\u043f\u0430 |
| --- | --- | --- | --- | --- |
| 9-\u0412 | \u0456\u043d1 | \u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e \u0413\u0430\u043d\u043d\u0430 \u0406\u0432\u0430\u043d\u0456\u0432\u043d\u0430 | 3 |  |
| 9-\u0412 | \u0424\u0456\u0437\u0438\u043a\u0430 | \u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e \u0413\u0430\u043b\u0438\u043d\u0430 \u041f\u0435\u0442\u0440\u0456\u0432\u043d\u0430 | 2 |  |
| 9-\u0412 | \u0424\u0456\u0437\u043a | \u0417\u043d\u0438\u043a\u043b\u0438\u0439 \u042f.\u041e. \u00b9 | 1 + 1 (A) |  |
| 9-\u0411 | \u0456\u043d1 | \u041f\u0440\u0438\u043a\u043b\u0430\u0434\u043a\u043e \u041e\u043b\u0435\u0433 \u041c\u0438\u043a\u043e\u043b\u0430\u0439\u043e\u0432\u0438\u0447 | 2 | 9-\u0411, 9-\u0412 |
| 9-\u0411 | \u0424\u0456\u0437\u0438\u043a\u0430 | \u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e \u0413\u0430\u043b\u0438\u043d\u0430 \u041f\u0435\u0442\u0440\u0456\u0432\u043d\u0430 | 2 |  |
| 9-\u0411 | \u041a\u0414 | \u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e \u0413\u0430\u043d\u043d\u0430 \u0406\u0432\u0430\u043d\u0456\u0432\u043d\u0430 | 1 (B) |  |
| 10-\u0410 | \u0423\u043a\u0440\u041c | \u0414\u0435\u043c\u2019\u044f\u043d\u0435\u043d\u043a\u043e \u0406\u0440\u0438\u043d\u0430 \u041e\u043b\u0435\u0433\u0456\u0432\u043d\u0430 | 4 |  |

## \u0417\u0430 \u0432\u0447\u0438\u0442\u0435\u043b\u044f\u043c\u0438

| \u0412\u0447\u0438\u0442\u0435\u043b\u044c \u0443 \u0440\u043e\u0437\u043a\u043b\u0430\u0434\u0456 | \u041f\u0406\u0411 | \u041f\u0440\u0435\u0434\u043c\u0435\u0442\u0438 \u0432 \u0440\u043e\u0437\u043a\u043b\u0430\u0434\u0456: \u043a\u043b\u0430\u0441\u0438 | \u041f\u0440\u0435\u0434\u043c\u0435\u0442\u0438 \u0437 \u043a\u0430\u0440\u0442\u043a\u0438 |
| --- | --- | --- | --- |
| \u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e \u0413.\u0406. | \u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e \u0413\u0430\u043d\u043d\u0430 \u0406\u0432\u0430\u043d\u0456\u0432\u043d\u0430 | \u0456\u043d1: 9-\u0412; \u041a\u0414: 9-\u0411 | \u0411\u0456\u043e\u043b\u043e\u0433\u0456\u044f |

\u00b9 \u041d\u0435\u043c\u0430\u0454 \u0432 \u0441\u043f\u0438\u0441\u043a\u0443 \u0441\u043f\u0456\u0432\u0440\u043e\u0431\u0456\u0442\u043d\u0438\u043a\u0456\u0432.
"""

OLD_LOAD = """---
as_of: 2026-09-01
columns: [\u041a\u043b\u0430\u0441, \u041f\u0440\u0435\u0434\u043c\u0435\u0442, \u0412\u0447\u0438\u0442\u0435\u043b\u044c, \u0423\u0440\u043e\u043a\u0456\u0432 \u043d\u0430 \u0442\u0438\u0436\u0434\u0435\u043d\u044c, \u0417\u0431\u0456\u0440\u043d\u0430 \u0433\u0440\u0443\u043f\u0430]
legend_columns: [\u0421\u043a\u043e\u0440\u043e\u0447\u0435\u043d\u043d\u044f, \u041f\u0440\u0435\u0434\u043c\u0435\u0442]
---

| \u0421\u043a\u043e\u0440\u043e\u0447\u0435\u043d\u043d\u044f | \u041f\u0440\u0435\u0434\u043c\u0435\u0442 |
| --- | --- |
| \u0456\u043d1 | \u0456\u043d\u043e\u0437\u0435\u043c\u043d\u0430 \u043c\u043e\u0432\u0430 (\u0430\u043d\u0433\u043b\u0456\u0439\u0441\u044c\u043a\u0430 \u043c\u043e\u0432\u0430) |

| \u041a\u043b\u0430\u0441 | \u041f\u0440\u0435\u0434\u043c\u0435\u0442 | \u0412\u0447\u0438\u0442\u0435\u043b\u044c | \u0423\u0440\u043e\u043a\u0456\u0432 \u043d\u0430 \u0442\u0438\u0436\u0434\u0435\u043d\u044c | \u0417\u0431\u0456\u0440\u043d\u0430 \u0433\u0440\u0443\u043f\u0430 |
| --- | --- | --- | --- | --- |
| 9-\u0412 | \u0456\u043d1 | \u041f\u0440\u0438\u043a\u043b\u0430\u0434\u043a\u043e \u041e\u043b\u0435\u0433 \u041c\u0438\u043a\u043e\u043b\u0430\u0439\u043e\u0432\u0438\u0447 | 3 |  |
"""


class TeachingLoad(unittest.TestCase):
    def setUp(self):
        ClassSupervisors.setUp(self)
        (self.root / "staff" / "teaching-load_2026-11-16.md").write_text(LOAD, encoding="utf-8")
        (self.root / "staff" / "teaching-load_2026-09-01.md").write_text(OLD_LOAD, encoding="utf-8")

    def tearDown(self):
        ClassSupervisors.tearDown(self)

    def pairs(self, out):
        return [(m["class"], m["subject"], m["teacher"]) for m in out["matches"]]

    def test_subject_in_any_case_form_or_abbreviation(self):
        for q in ("\u0430\u043d\u0433\u043b\u0456\u0439\u0441\u044c\u043a\u0443", "\u0430\u043d\u0433\u043b\u0456\u0439\u0441\u044c\u043a\u0430 \u043c\u043e\u0432\u0430", "\u0410\u043d\u0433\u043b\u0456\u0439\u0441\u044c\u043a\u0443 \u043c\u043e\u0432\u0443", "\u0456\u043d1", "\u0406\u041d1"):
            out = C.run_teachers("9-\u0412", q)
            self.assertEqual(self.pairs(out), [("9-\u0412", "\u0456\u043d1", "\u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e \u0413\u0430\u043d\u043d\u0430 \u0406\u0432\u0430\u043d\u0456\u0432\u043d\u0430")], q)
        m = out["matches"][0]
        self.assertEqual(out["as_of"], "2026-11-16")   # the newest snapshot
        self.assertEqual(m["lessons"], "3")
        self.assertEqual(m["subject_name"], "\u0456\u043d\u043e\u0437\u0435\u043c\u043d\u0430 \u043c\u043e\u0432\u0430 (\u0430\u043d\u0433\u043b\u0456\u0439\u0441\u044c\u043a\u0430 \u043c\u043e\u0432\u0430)")
        self.assertTrue(m["in_staff_list"])
        self.assertEqual(m["phone"], "+380000000001")
        self.assertEqual(out["staff_as_of"], "2026-12-01")

    def test_physics_is_not_physical_culture(self):
        self.assertEqual([m["subject"] for m in C.run_teachers("9-\u0412", "\u0444\u0456\u0437\u0438\u043a\u0443")["matches"]], ["\u0424\u0456\u0437\u0438\u043a\u0430"])
        for q in ("\u0444\u0456\u0437\u043a\u0443\u043b\u044c\u0442\u0443\u0440\u0443", "\u0444\u0456\u0437\u0438\u0447\u043d\u0443 \u043a\u0443\u043b\u044c\u0442\u0443\u0440\u0443", "\u0424\u0456\u0437\u043a"):
            self.assertEqual([m["subject"] for m in C.run_teachers("9-\u0412", q)["matches"]], ["\u0424\u0456\u0437\u043a"], q)

    def test_whole_class_and_whole_grade(self):
        out = C.run_teachers("9\u0432")
        self.assertEqual(len(out["matches"]), 3)   # the table by teacher is not read
        self.assertFalse(out["whole_grade"])
        out = C.run_teachers("9", "\u0444\u0456\u0437\u0438\u043a\u0443")
        self.assertEqual(self.pairs(out), [("9-\u0412", "\u0424\u0456\u0437\u0438\u043a\u0430", "\u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e \u0413\u0430\u043b\u0438\u043d\u0430 \u041f\u0435\u0442\u0440\u0456\u0432\u043d\u0430"),
                                           ("9-\u0411", "\u0424\u0456\u0437\u0438\u043a\u0430", "\u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e \u0413\u0430\u043b\u0438\u043d\u0430 \u041f\u0435\u0442\u0440\u0456\u0432\u043d\u0430")])
        self.assertTrue(out["whole_grade"])

    def test_teacher_not_in_staff_list(self):
        m = C.run_teachers("9-\u0412", "\u0444\u0456\u0437\u043a\u0443\u043b\u044c\u0442\u0443\u0440\u0443")["matches"][0]
        self.assertEqual(m["teacher"], "\u0417\u043d\u0438\u043a\u043b\u0438\u0439 \u042f.\u041e.")
        self.assertFalse(m["in_staff_list"])
        self.assertEqual(m["notes"], ["\u041d\u0435\u043c\u0430\u0454 \u0432 \u0441\u043f\u0438\u0441\u043a\u0443 \u0441\u043f\u0456\u0432\u0440\u043e\u0431\u0456\u0442\u043d\u0438\u043a\u0456\u0432."])
        self.assertEqual(m["lessons"], "1 + 1 (A)")

    def test_joint_group_and_apostrophes(self):
        m = C.run_teachers("9-\u0411", "\u0430\u043d\u0433\u043b\u0456\u0439\u0441\u044c\u043a\u0443")["matches"][0]
        self.assertEqual(m["group"], "9-\u0411, 9-\u0412")
        m = C.run_teachers("10-\u0410", "\u0443\u043a\u0440\u0430\u0457\u043d\u0441\u044c\u043a\u0443 \u043c\u043e\u0432\u0443")["matches"][0]
        self.assertTrue(m["in_staff_list"])

    def test_abbreviation_without_a_name(self):
        out = C.run_teachers("9-\u0411", "\u041a\u0414")
        self.assertEqual(self.pairs(out), [("9-\u0411", "\u041a\u0414", "\u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e \u0413\u0430\u043d\u043d\u0430 \u0406\u0432\u0430\u043d\u0456\u0432\u043d\u0430")])
        self.assertEqual(out["matches"][0]["subject_name"], "?")

    def test_subject_not_taught_in_the_class(self):
        out = C.run_teachers("9-\u0412", "\u0443\u043a\u0440\u0430\u0457\u043d\u0441\u044c\u043a\u0443 \u043c\u043e\u0432\u0443")
        self.assertTrue(out["class_found"])
        self.assertFalse(out["found"])
        self.assertEqual([s["subject"] for s in out["subjects_matched"]], ["\u0423\u043a\u0440\u041c"])

    def test_unknown_subject_lists_the_subjects(self):
        out = C.run_teachers("9-\u0412", "\u0430\u0441\u0442\u0440\u043e\u043d\u043e\u043c\u0456\u044e")
        self.assertEqual(out["subjects_matched"], [])
        self.assertIn("\u0456\u043d1", [s["subject"] for s in out["subjects"]])
        self.assertFalse(out["found"])

    def test_unknown_class(self):
        out = C.run_teachers("7-\u0410", "\u0430\u043d\u0433\u043b\u0456\u0439\u0441\u044c\u043a\u0443")
        self.assertFalse(out["class_found"] or out["found"])

    def test_cli_teachers(self):
        res = subprocess.run([sys.executable, str(SCRIPT), "teachers", "9-\u0412", "\u0430\u043d\u0433\u043b\u0456\u0439\u0441\u044c\u043a\u0443", "\u043c\u043e\u0432\u0443"],
                             capture_output=True, text=True, env={**os.environ, "ATA_LIB": str(self.root)})
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(json.loads(res.stdout)["matches"][0]["teacher"], "\u0422\u0435\u0441\u0442\u0435\u043d\u043a\u043e \u0413\u0430\u043d\u043d\u0430 \u0406\u0432\u0430\u043d\u0456\u0432\u043d\u0430")

    def test_no_load_file(self):
        for p in (self.root / "staff").glob("teaching-load_*.md"):
            p.unlink()
        with self.assertRaises(SystemExit):
            C.run_teachers("9-\u0412", "\u0430\u043d\u0433\u043b\u0456\u0439\u0441\u044c\u043a\u0443")


if __name__ == "__main__":
    unittest.main()
