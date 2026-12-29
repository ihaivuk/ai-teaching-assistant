"""Tests for scripts/gforms.py with Google answers faked: no network, no real forms."""
import json
import os
import sys
import tempfile
import time
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _data  # noqa: E402,F401  (examples/data before the scripts are imported)
import gforms as G  # noqa: E402
import quiz as Q  # noqa: E402
from test_quiz import make_family, make_semester  # noqa: E402
from lib import storage as ST  # noqa: E402

SEM = "2026-27-s1"
NAMES = {"form_title": "{kind}, {grade}: {title}", "file_name": "{grade}. L{lesson:02d}. {kind}. {title}"}


def make_test(b):
    qs = []
    for n in range(1, b["counts"]["total"] + 1):
        choice = n <= b["counts"]["choice"]
        q = {"n": n, "lesson": b["number"], "type": "choice" if choice else "open", "level": "hard" if n <= b["counts"]["hard"] else "easy",
             "points": b["points"]["choice" if choice else "open"], "salt": None, "text": f"Question {n}"}
        if choice:
            q.update(options=[f"o{n}.{i}" for i in range(b["params"]["choice_options"])], answer=2)
        else:
            q.update(answer="a", criteria="c")
        qs.append(q)
    return {"grade": b["grade"], "kind": b["kind"], "number": b["number"], "title": "T", "sections": [{"title": "", "questions": qs}]}


class Requests(unittest.TestCase):
    def setUp(self):
        self.env = mock.patch.dict(os.environ, {"ATA_LIB": tempfile.mkdtemp()})
        self.env.start()

    def tearDown(self):
        self.env.stop()

    def test_quiz_with_name_field_points_answers(self):
        b = Q.brief("9", "lesson", 15, SEM)
        reqs = G.form_requests(make_test(b), b)
        self.assertEqual(reqs[0]["updateSettings"]["settings"]["quizSettings"]["isQuiz"], True)
        self.assertEqual(reqs[0]["updateSettings"]["settings"]["emailCollectionType"], "DO_NOT_COLLECT")
        self.assertEqual(reqs[0]["updateSettings"]["updateMask"], "quizSettings.isQuiz,emailCollectionType")
        self.assertEqual(reqs[1]["updateFormInfo"]["updateMask"], "description")   # every kind has a description
        items = [r["createItem"]["item"] for r in reqs[2:]]
        self.assertEqual(len(items), 18)                       # class and name fields, section break, 15 questions
        t = Q.labels()
        self.assertEqual([i["title"] for i in items[:2]], [t["form_class_question"], t["form_name_question"]])
        self.assertTrue(items[0]["questionItem"]["question"]["required"])
        self.assertNotIn("grading", items[1]["questionItem"]["question"])
        self.assertIn("pageBreakItem", items[2])                # the fields alone: shuffling is within a section
        self.assertEqual(items[2]["title"], make_test(b)["title"])   # the untitled section is named after the test
        choice = items[3]["questionItem"]["question"]
        self.assertTrue(choice["choiceQuestion"]["shuffle"])
        self.assertEqual(choice["grading"]["correctAnswers"]["answers"], [{"value": "o1.2"}])
        self.assertEqual(items[3]["title"], "Question 1")         # no numbers: the order may be shuffled
        open_q = items[-1]["questionItem"]["question"]
        self.assertEqual(open_q["textQuestion"], {"paragraph": True})
        self.assertEqual(items[1]["questionItem"]["question"]["textQuestion"], {"paragraph": False})
        self.assertEqual(open_q["grading"], {"pointValue": 2})
        self.assertEqual([r["createItem"]["location"]["index"] for r in reqs[2:]], list(range(18)))

    def test_sections_become_page_breaks(self):
        b = Q.brief("9", "lesson", 15, SEM)
        t = make_test(b)
        qs = t["sections"][0]["questions"]
        t["sections"] = [{"title": "A", "questions": qs[:7]}, {"title": "B", "questions": qs[7:]}]
        items = [r["createItem"]["item"] for r in G.form_requests(t, b) if "createItem" in r][1:]
        self.assertEqual([i["title"] for i in items if "pageBreakItem" in i], ["A", "B"])
        self.assertIn("pageBreakItem", items[1])   # after the class and name fields

    def test_code_lines_go_to_the_description(self):
        # the Forms API refuses a title with line breaks: the first line is the title, the rest the description
        b = Q.brief("9", "lesson", 15, SEM)
        t = make_test(b)
        qs = t["sections"][0]["questions"]
        qs[0]["text"] = "The function:\ndef area(a, b): return a * b\nWhat is area(2, 5)?"
        qs[1]["text"] = "The function:\ndef show(x): print(x)\nWhat is r = show(4)?"
        items = [r["createItem"]["item"] for r in G.form_requests(t, b) if "createItem" in r][1:]
        self.assertEqual(items[2]["title"], "The function:")
        self.assertEqual(items[2]["description"], "def area(a, b): return a * b\nWhat is area(2, 5)?")
        self.assertNotIn("description", items[4])               # a one-line text keeps the title alone
        self.assertFalse(any("\n" in i["title"] for i in items))
        form = {"items": [dict(i, questionItem={"question": {"questionId": f"q{k}"}}) for k, i in enumerate(items)
                          if "questionItem" in i]}
        ids = G.question_ids(t, form)
        self.assertEqual((ids["q2"], ids["q3"], ids["q4"]), (1, 2, 3))   # same first line, told apart by the rest

    def test_code_indentation_kept_with_figure_spaces(self):
        # Forms shows plain spaces too narrow and turns U+00A0 into plain spaces; figure spaces stay as they are
        b = Q.brief("9", "lesson", 15, SEM)
        t = make_test(b)
        t["sections"][0]["questions"][0]["text"] = "What is printed for t = 30?\nif t > 25:\n    print('hot')\nelse:\n    if t < 0:\n        print('frost')"
        items = [r["createItem"]["item"] for r in G.form_requests(t, b) if "createItem" in r][1:]
        fig = G.FIGURE_SPACE
        self.assertEqual(fig, "\u2007")
        self.assertEqual(items[2]["description"],
                         f"if t > 25:\n{fig * 4}print('hot')\nelse:\n{fig * 4}if t < 0:\n{fig * 8}print('frost')")
        self.assertEqual(G.keep_indent("a  b\n  c d"), f"a  b\n{fig * 2}c d")   # only leading spaces change
        form = {"items": [dict(i, questionItem={"question": {"questionId": f"q{k}"}}) for k, i in enumerate(items)
                          if "questionItem" in i]}
        self.assertEqual(G.question_ids(t, form)["q2"], 1)   # the answers still match the test question


class FamilyForm(unittest.TestCase):
    def setUp(self):
        self.env = mock.patch.dict(os.environ, {"ATA_LIB": tempfile.mkdtemp()})
        self.env.start()
        self.b = Q.brief("5", "family", None, SEM)
        self.test = make_family(self.b)
        self.t = Q.labels()

    def tearDown(self):
        self.env.stop()

    def test_title_from_config(self):
        k = Q.kinds()["family"]
        self.assertEqual(G.form_names(self.test, self.b),
                         (k["form_title"].replace("{grade}", "5"), k["file_name"].format(grade=5, kind=k["name"])))
        self.assertEqual(self.b["title"], G.form_title(self.test, self.b))   # the brief gives the same title to test.json

    def test_description_with_numbers(self):
        reqs = G.form_requests(self.test, self.b)
        info = reqs[1]["updateFormInfo"]
        self.assertEqual(info["updateMask"], "description")
        text = info["info"]["description"]
        self.assertNotIn("{", text)
        total = len(Q.questions(self.test))
        self.assertIn(f": {total}.", text)       # max points: one point per question
        self.assertIn(": 4", text)               # sections and options
        self.assertIn("11", text)                # scale_max of grading.md

    def test_class_and_name_then_a_section_per_unit_with_topics(self):
        items = [r["createItem"]["item"] for r in G.form_requests(self.test, self.b) if "createItem" in r]
        self.assertEqual([i["title"] for i in items[:2]], [self.t["form_class_question"], self.t["form_name_question"]])
        self.assertTrue(all(i["questionItem"]["question"]["required"] for i in items[:2]))
        self.assertIn("pageBreakItem", items[2])
        breaks = [i for i in items if "pageBreakItem" in i]
        self.assertEqual([i["title"] for i in breaks], [s["title"] for s in self.test["sections"]])
        first = breaks[0]["description"].split("\n")
        self.assertEqual(first[0], self.t["form_section_topics"])
        self.assertEqual(first[1:], ["\u2022 " + x for x in self.test["sections"][0]["topics"]])
        self.assertEqual(len(items), 2 + len(breaks) + len(Q.questions(self.test)))

    def test_every_kind_asks_the_class_and_has_a_description(self):
        b = Q.brief("9", "lesson", 15, SEM)
        test = make_test(b)
        self.assertEqual(G.field_titles(b), [self.t["form_class_question"], self.t["form_name_question"]])
        text = G.form_description(test, b)
        self.assertNotIn("{", text)
        self.assertIn(self.t["form_class_question"].lower(), text)   # {fields}: what to fill in first
        self.assertIn(test["title"], text)
        old = G.form_description(test, b, roles=("name",))   # an older form: the name only
        self.assertNotIn(self.t["form_class_question"].lower(), old)
        self.assertEqual(G.info_roles({}), ("name",))
        self.assertEqual(G.info_roles({"fields": {"class": "c", "name": "n"}}), ("class", "name"))

    def test_ai_notice_only_with_salt(self):
        notice = Q.kinds_config()["ai_notice"]
        self.assertTrue(notice)
        for args in (("9", "lesson", 15, SEM), ("9", "unit", 1, SEM)):
            b = Q.brief(*args)
            test = make_test(b)
            plain = G.form_description(test, b)
            self.assertNotIn(notice, plain)
            self.assertNotIn("\n\n\n", plain)
            test["sections"][0]["questions"][0]["salt"] = "false_premise"
            text = G.form_description(test, b)
            self.assertIn(f"\n\n{notice}\n\n", text)   # a paragraph of its own
            self.assertEqual(text.replace(notice + "\n\n", ""), plain)

    def test_field_ids_by_title(self):
        form = {"items": [{"title": self.t["form_class_question"], "questionItem": {"question": {"questionId": "c1"}}},
                          {"title": self.t["form_name_question"], "questionItem": {"question": {"questionId": "n1"}}},
                          {"title": "Unit 1", "pageBreakItem": {}},
                          {"title": "Question 1", "questionItem": {"question": {"questionId": "q1"}}}]}
        self.assertEqual(G.field_ids(self.b, form), {"class": "c1", "name": "n1"})

    def test_ensure_name_section_after_both_fields(self):
        titles = G.field_titles(self.b)
        items = [{"title": titles[0]}, {"title": titles[1]}, {"title": "Question 1"}]
        calls = []
        with mock.patch.object(G, "api", side_effect=lambda m, u, body=None: calls.append(body) or {"items": items}):
            self.assertTrue(G.ensure_name_section("F1", self.b))
        self.assertEqual(calls[-1]["requests"][0]["createItem"]["location"]["index"], 2)
        items.insert(2, {"title": "", "pageBreakItem": {}})
        with mock.patch.object(G, "api", return_value={"items": items}):
            self.assertFalse(G.ensure_name_section("F1", self.b))


class StudentForm(unittest.TestCase):
    """An individual test that names its student: no class and name fields, the student in the title and description."""

    def setUp(self):
        self.env = mock.patch.dict(os.environ, {"ATA_LIB": tempfile.mkdtemp()})
        self.env.start()
        self.b = Q.brief("5", "individual", None, SEM, base="semester", day="2026-12-14")
        self.test = make_semester(self.b, {"name": "Ann Lee", "class": self.b["classes"][0]})
        self.t = Q.labels()

    def tearDown(self):
        self.env.stop()

    def test_no_fields_sections_per_unit(self):
        items = [r["createItem"]["item"] for r in G.form_requests(self.test, self.b) if "createItem" in r]
        titles = [i["title"] for i in items]
        self.assertNotIn(self.t["form_class_question"], titles)
        self.assertNotIn(self.t["form_name_question"], titles)
        breaks = [i for i in items if "pageBreakItem" in i]
        self.assertEqual([i["title"] for i in breaks], [s["title"] for s in self.test["sections"]])
        self.assertTrue(breaks[0]["description"].startswith(self.t["form_section_topics"]))
        self.assertEqual(len(items), len(breaks) + len(Q.questions(self.test)))
        self.assertEqual(G.field_ids(self.b, {"items": items}), {})

    def test_registry_row_has_no_name_and_finds_the_folder(self):
        b = Q.brief("5", "individual", None, SEM, base="semester", day="2026-12-14", student=self.test["student"])
        path = Path(tempfile.mkdtemp()) / f"{SEM}.md"
        path.write_text("| a | b | c | d | e | f | g | h | i |\n| --- | --- | --- | --- | --- | --- | --- | --- | --- |\n", encoding="utf-8")
        Path(b["dir"]).mkdir(parents=True)
        with mock.patch.object(G, "registry_path", return_value=path):
            row = G.add_registry_row(b, self.test, {"formId": "F1", "responderUri": "u"})
            self.assertNotIn("Lee", row)
            self.assertEqual(G.registry_tests(SEM), [str(Path(b["dir"]) / "test.json")])
            self.assertTrue(G.set_registry_state(b, "state_collected"))

    def test_student_in_title_and_description(self):
        title, _ = G.form_names(self.test, self.b)
        self.assertIn("Ann Lee", title)
        text = G.form_description(self.test, self.b)
        self.assertNotIn("{", text)
        self.assertIn("Ann Lee", text)
        self.assertIn(self.b["classes"][0], text)
        plain = dict(self.test)
        plain.pop("student")
        self.assertNotIn("Ann Lee", G.form_description(plain, self.b))


class Token(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        creds = {"installed": {"client_id": "id", "client_secret": "s", "auth_uri": "https://a", "token_uri": "https://t"}}
        (self.dir / "credentials.json").write_text(json.dumps(creds))
        self.patches = [mock.patch.object(G, "CONFIG", self.dir), mock.patch.object(G, "CREDENTIALS", self.dir / "credentials.json"),
                        mock.patch.object(G, "TOKEN", self.dir / "token.json")]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def test_not_signed_in(self):
        with self.assertRaises(G.AuthError):
            G.access_token()

    def test_no_client_is_no_sign_in(self):
        (self.dir / "credentials.json").unlink()
        with self.assertRaises(G.NoSignIn):
            G.client()

    def test_no_sign_in_prints_mac_command(self):
        lib = Path(tempfile.mkdtemp())
        test = lib / "lessons" / SEM / "base" / "grade-05" / "lesson-10" / "test-unit-2" / "test.json"
        test.parent.mkdir(parents=True)
        test.write_text("{}", encoding="utf-8")
        (test.parent / G.FORM_FILE).write_text(json.dumps({"formId": "F1"}), encoding="utf-8")
        argv = ["gforms.py", "responses", str(test)]
        with mock.patch.dict(os.environ, {"ATA_LIB": str(lib)}), mock.patch.object(sys, "argv", argv), \
                self.assertRaises(SystemExit) as cm:
            G.main()
        msg = str(cm.exception.code)
        self.assertIn("Not signed in", msg)
        self.assertIn(f'cd {G.MAC_REPO} && python3 scripts/gforms.py responses '
                      f'"$(python3 scripts/profiles.py root)/lessons/{SEM}/base/grade-05/lesson-10/test-unit-2/test.json"', msg)

    def test_mac_command_keeps_flags_and_outside_paths(self):
        with mock.patch.object(ST, "find_root", return_value=None):
            self.assertEqual(G.mac_command(["create", "/x/test.json", "--replace"]),
                             f'cd {G.MAC_REPO} && python3 scripts/gforms.py create "/x/test.json" --replace')

    def test_sign_in_files_private_from_the_start(self):
        token = self.dir / "token.json"
        token.write_text("{}", encoding="utf-8")
        token.chmod(0o644)   # a file left with wider rights
        G.save_token({"access_token": "A", "refresh_token": "R", "expires_at": 0})
        self.assertEqual(oct(token.stat().st_mode & 0o777), "0o600")
        with mock.patch.object(G, "APPS_SCRIPT", self.dir / "apps_script.json"):
            G.remember_deployment("AKfycb" + "x" * 30)
            self.assertEqual(oct((self.dir / "apps_script.json").stat().st_mode & 0o777), "0o600")

    def test_valid_token_used_as_is(self):
        G.save_token({"access_token": "A", "refresh_token": "R", "expires_at": time.time() + 600})
        with mock.patch.object(G, "post_form") as post:
            self.assertEqual(G.access_token(), "A")
        post.assert_not_called()

    def test_expired_token_refreshed_and_saved(self):
        G.save_token({"access_token": "old", "refresh_token": "R", "expires_at": time.time() - 1})
        with mock.patch.object(G, "post_form", return_value={"access_token": "new", "expires_in": 3600}) as post:
            self.assertEqual(G.access_token(), "new")
        self.assertEqual(post.call_args[0][1]["grant_type"], "refresh_token")
        self.assertEqual(json.loads((self.dir / "token.json").read_text())["access_token"], "new")
        self.assertEqual(oct((self.dir / "token.json").stat().st_mode & 0o777), "0o600")

    def test_pkce_challenge(self):
        import base64
        import hashlib
        verifier, challenge = G.pkce()
        expected = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        self.assertEqual(challenge, expected)
        self.assertGreaterEqual(len(verifier), 43)


class Settings(unittest.TestCase):
    """Form settings through the Apps Script API, with Google faked."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.patches = [mock.patch.object(G, "CONFIG", self.dir), mock.patch.object(G, "TOKEN", self.dir / "token.json"),
                        mock.patch.object(G, "APPS_SCRIPT", self.dir / "apps_script.json")]
        for p in self.patches:
            p.start()
        G.save_token({"access_token": "A", "refresh_token": "R", "expires_at": time.time() + 600, "scope": " ".join(G.SCOPES)})
        G.remember_deployment("AKfycb" + "x" * 30)
        self.calls = []

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def ok(self, **over):
        result = {"version": G.script_version(), "isQuiz": True, "shuffleQuestions": True, "allowResponseEdits": False,
                  "respondAgainLink": False, "collectsEmail": False, "limitOneResponse": False, **over}
        return lambda method, url, body=None: self.calls.append((method, url, body)) or {"done": True, "response": {"result": result}}

    def test_script_version_read_from_source(self):
        self.assertIsInstance(G.script_version(), int)

    def test_applied(self):
        with mock.patch.object(G, "api", side_effect=self.ok()):
            st = G.apply_settings("F1")
        self.assertEqual(st["state"], "applied")
        self.assertNotIn("outdated", st)
        method, url, body = self.calls[0]
        self.assertEqual(url, f"{G.SCRIPT_API}/AKfycb{'x' * 30}:run")
        self.assertEqual(body, {"function": "applyFormSettings", "parameters": ["F1"], "devMode": True})

    def test_setting_not_taken_is_failure(self):
        with mock.patch.object(G, "api", side_effect=self.ok(allowResponseEdits=True)):
            st = G.apply_settings("F1")
        self.assertEqual((st["state"], st["reason"]), ("failed", "not set: allowResponseEdits"))

    def test_sign_in_still_needed_is_failure(self):
        with mock.patch.object(G, "api", side_effect=self.ok(collectsEmail=True, limitOneResponse=True)):
            st = G.apply_settings("F1")
        self.assertEqual((st["state"], st["reason"]), ("failed", "not set: collectsEmail, limitOneResponse"))

    def test_older_project_without_new_checks_is_failure(self):
        result = {"version": 1, "shuffleQuestions": True, "allowResponseEdits": False, "respondAgainLink": False}
        with mock.patch.object(G, "api", return_value={"response": {"result": result}}):
            st = G.apply_settings("F1")
        self.assertEqual(st["state"], "failed")
        self.assertIn("outdated", st)

    def test_outdated_project_reported(self):
        with mock.patch.object(G, "api", side_effect=self.ok(version=0)):
            st = G.apply_settings("F1")
        self.assertEqual(st["state"], "applied")
        self.assertIn("form_settings.gs", st["outdated"])

    def test_script_error_is_failure(self):
        err = {"error": {"code": 3, "details": [{"errorMessage": "No item with the given ID could be found"}]}}
        with mock.patch.object(G, "api", return_value=err):
            st = G.apply_settings("F1")
        self.assertEqual(st["state"], "failed")
        self.assertIn("No item with the given ID", st["reason"])

    def test_no_deployment_is_manual(self):
        (self.dir / "apps_script.json").unlink()
        with mock.patch.object(G, "api") as api:
            st = G.apply_settings("F1")
        self.assertEqual(st["state"], "manual")
        api.assert_not_called()

    def test_old_sign_in_without_scope(self):
        G.save_token({"access_token": "A", "refresh_token": "R", "expires_at": time.time() + 600, "scope": G.SCOPES[0]})
        with mock.patch.object(G, "api") as api:
            st = G.apply_settings("F1")
        self.assertEqual(st["state"], "failed")
        self.assertIn("gforms.py login", st["reason"])
        api.assert_not_called()

    def test_bad_deployment_id_refused(self):
        with self.assertRaises(SystemExit):
            G.remember_deployment("not an id")
        self.assertEqual(oct((self.dir / "apps_script.json").stat().st_mode & 0o777), "0o600")

    def form(self, items):
        def fake(method, url, body=None):
            self.calls.append((method, url, body))
            return {"items": items} if method == "GET" else {}
        return fake

    def test_name_section_added_to_older_form(self):
        name = G.Q.labels().get("form_name_question", "Name")
        with mock.patch.object(G, "api", side_effect=self.form([{"title": name}, {"title": "Q1", "questionItem": {}}])):
            self.assertTrue(G.ensure_name_section("F1"))
        self.assertEqual(self.calls[-1][2]["requests"][0]["createItem"]["location"], {"index": 1})

    def test_name_section_added_with_a_title(self):
        # an untitled break shows as a blank section: it gets the title of the first test section, or the test's
        name = G.Q.labels().get("form_name_question", "Name")
        with mock.patch.object(G, "api", side_effect=self.form([{"title": name}, {"title": "Q1", "questionItem": {}}])):
            self.assertTrue(G.ensure_name_section("F1", title="T"))
        self.assertEqual(self.calls[-1][2]["requests"][0]["createItem"]["item"]["title"], "T")
        self.assertEqual(G.section_title({"title": "T"}, {"title": ""}), "T")
        self.assertEqual(G.section_title({"title": "T"}, {"title": "Unit 1"}), "Unit 1")

    def test_name_section_kept(self):
        with mock.patch.object(G, "api", side_effect=self.form([{"title": "x"}, {"pageBreakItem": {}}])):
            self.assertFalse(G.ensure_name_section("F1"))
        self.assertEqual([c[0] for c in self.calls], ["GET"])

    def test_unknown_first_item_refused(self):
        with mock.patch.object(G, "api", side_effect=self.form([{"title": "Something else"}, {"questionItem": {}}])), \
                self.assertRaises(G.AuthError):
            G.ensure_name_section("F1")


class Create(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.env = mock.patch.dict(os.environ, {"ATA_LIB": str(self.root)})
        self.env.start()
        self.script = mock.patch.object(G, "APPS_SCRIPT", self.root / "no-apps-script.json")
        self.script.start()
        self.registry = self.root / "registry"
        self.registry.mkdir()
        (self.registry / f"{SEM}.md").write_text('---\nstate_created: "x-created"\n---\n\n| a |\n| --- |\n', encoding="utf-8")
        self.reg = mock.patch.object(G, "REGISTRY", self.registry)
        self.reg.start()
        self.b = Q.brief("6", "lesson", 10, SEM)
        Path(self.b["dir"]).mkdir(parents=True)
        self.path = Path(self.b["files"]["test"])
        self.path.write_text(json.dumps(make_test(self.b)), encoding="utf-8")

    def tearDown(self):
        self.script.stop()
        self.reg.stop()
        self.env.stop()

    def fake_api(self, method, url, body=None):
        self.calls.append((method, url.split("forms/")[-1] if "forms/" in url else "forms", body))
        if method == "POST" and url == G.API:
            return {"formId": self.form_id}
        if method == "GET":
            items = [{"title": f"Question {n}", "questionItem": {"question": {"questionId": f"q{n}"}}} for n in range(1, 11)]
            return {"formId": self.form_id, "responderUri": "https://docs.google.com/forms/d/e/X/viewform", "items": [{}] + items}
        return {}

    form_id = "F1"

    def test_create_publish_record(self):
        self.calls = []
        with mock.patch.object(G, "api", side_effect=self.fake_api):
            info = G.create(str(self.path))
        self.assertEqual([c[:2] for c in self.calls], [("POST", "forms"), ("POST", "F1:batchUpdate"), ("POST", "F1:setPublishSettings"), ("GET", "F1")])
        self.assertEqual(info["settings"]["state"], "manual")   # no Apps Script deployment here: still made and published
        self.assertTrue(self.calls[2][2]["publishSettings"]["publishState"]["isPublished"])
        self.assertEqual(json.loads((self.path.parent / G.FORM_FILE).read_text())["formId"], "F1")
        row = (self.registry / f"{SEM}.md").read_text(encoding="utf-8").splitlines()[-1]
        self.assertIn("| 6/lesson-10 |", row)
        self.assertIn("| F1 | https://docs.google.com/forms/d/e/X/viewform | x-created |", row)
        self.assertEqual(info["items"], 11)
        self.assertEqual(info["questions"]["q3"], 3)
        with mock.patch.object(G, "api", side_effect=self.fake_api), self.assertRaises(SystemExit):
            G.create(str(self.path))  # a second form for the same test is refused without --replace

    def test_failure_after_creating_names_the_form(self):
        def failing(method, url, body=None):
            if url.endswith(":batchUpdate"):
                raise G.AuthError("Forms API POST batchUpdate failed (500)")
            return self.fake_api(method, url, body)
        self.calls = []
        with mock.patch.object(G, "api", side_effect=failing), self.assertRaises(G.AuthError) as cm:
            G.create(str(self.path))
        self.assertIn("The form F1 was created but not finished", str(cm.exception))
        self.assertIn("https://docs.google.com/forms/d/F1/edit", str(cm.exception))
        self.assertFalse((self.path.parent / G.FORM_FILE).exists())

    def test_settings_before_publishing(self):
        self.calls = []
        applied = {"state": "applied"}
        with mock.patch.object(G, "api", side_effect=self.fake_api), \
                mock.patch.object(G, "apply_settings", side_effect=lambda f: self.calls.append(("SCRIPT", f, None)) or applied):
            info = G.create(str(self.path))
        self.assertEqual([c[:2] for c in self.calls][1:3], [("POST", "F1:batchUpdate"), ("SCRIPT", "F1")])
        self.assertEqual(json.loads((self.path.parent / G.FORM_FILE).read_text())["settings"], applied)
        self.assertEqual(info["settings"], applied)

    def test_replace_rewrites_form_and_row(self):
        self.calls = []
        with mock.patch.object(G, "api", side_effect=self.fake_api):
            G.create(str(self.path))
            self.form_id = "F2"
            info = G.create(str(self.path), replace=True)
        self.assertEqual(info["replaces"], "F1")
        self.assertEqual(json.loads((self.path.parent / G.FORM_FILE).read_text())["formId"], "F2")
        rows = [r for r in (self.registry / f"{SEM}.md").read_text(encoding="utf-8").splitlines() if r.startswith("| 6/lesson-10 |")]
        self.assertEqual(len(rows), 1)
        self.assertIn("| F2 |", rows[0])

    def test_no_template_colour_set_by_hand(self):
        self.calls = []
        with mock.patch.object(G, "api", side_effect=self.fake_api), mock.patch.object(G.Q, "kinds", return_value={
                "lesson": {"name": "Current", "color": "#4285F4", "color_name": "blue", "template": "", "skill": "x", **NAMES}}):
            info = G.create(str(self.path))
        self.assertEqual(info["color"], {"kind": "lesson", "color": "#4285F4", "name": "blue", "template": None, "state": "manual"})
        self.assertEqual(self.calls[0], ("POST", "forms", {"info": {"title": "Current, 6: T", "documentTitle": "6. L10. Current. T"}}))

    def test_copy_of_the_template_keeps_its_colour(self):
        self.calls = []
        kinds = {"lesson": {"name": "Current", "color": "#4285F4", "color_name": "blue", "template": "T" * 30, "skill": "x", **NAMES}}
        token = self.root / "token.json"
        token.write_text(json.dumps({"access_token": "A", "expires_at": time.time() + 600, "scope": " ".join(G.SCOPES)}))

        def fake(method, url, body=None):
            if url.startswith(G.DRIVE_API):
                self.calls.append((method, "drive", body))
                return {"id": "F1"}
            if method == "GET" and not any(c[1] == "F1:batchUpdate" for c in self.calls):
                self.calls.append((method, "F1", body))
                return {"formId": "F1", "items": []}   # the template is empty
            return self.fake_api(method, url, body)
        with mock.patch.object(G, "api", side_effect=fake), mock.patch.object(G.Q, "kinds", return_value=kinds), \
                mock.patch.object(G, "TOKEN", token):
            info = G.create(str(self.path))
        self.assertEqual(info["file_name"], "6. L10. Current. T")
        self.assertEqual(self.calls[0], ("POST", "drive", {"name": "6. L10. Current. T"}))   # Drive name: the file name template
        first = self.calls[2][2]["requests"][0]
        self.assertEqual(first["updateFormInfo"], {"info": {"title": "Current, 6: T"}, "updateMask": "title"})
        self.assertEqual(info["color"]["state"], "template")
        self.assertEqual(json.loads((self.path.parent / G.FORM_FILE).read_text())["color"]["template"], "T" * 30)

    def test_template_needs_the_drive_permission(self):
        kinds = {"lesson": {"name": "Current", "color": "#4285F4", "color_name": "blue", "template": "T" * 30, "skill": "x", **NAMES}}
        token = self.root / "token.json"
        token.write_text(json.dumps({"access_token": "A", "expires_at": time.time() + 600, "scope": G.SCOPES[0]}))
        with mock.patch.object(G, "api") as api, mock.patch.object(G.Q, "kinds", return_value=kinds), \
                mock.patch.object(G, "TOKEN", token), self.assertRaises(G.AuthError) as cm:
            G.create(str(self.path))
        self.assertIn("gforms.py login", str(cm.exception))
        api.assert_not_called()

    def test_template_id_written_to_its_row(self):
        path = self.root / "test-kinds.md"
        path.write_text("| Kind | a | b | c | Template | d |\n| --- | --- | --- | --- | --- | --- |\n"
                        "| lesson | L | #111111 | x |  | s |\n| unit | U | #222222 | y |  | s |\n", encoding="utf-8")
        with mock.patch.object(G.Q, "KINDS_CONFIG", path):
            G.set_template("unit", "U" * 30)
            self.assertEqual(G.Q.kinds()["unit"]["template"], "U" * 30)
            self.assertEqual(G.Q.kinds()["lesson"]["template"], "")

    def drive(self):
        """Fake Drive for Desktop: <home>/My Drive/Teaching/<root>; returns (home, my_drive, root)."""
        home = Path(tempfile.mkdtemp())
        my_drive = home / "My Drive"
        root = my_drive / "Teaching" / "classroom"
        root.mkdir(parents=True)
        (self.path.parent / G.FORM_FILE).write_text(json.dumps({"formId": "F1"}), encoding="utf-8")
        return home, my_drive, root

    def stub(self, folder, form_id="F1", name="Form.gform"):
        (folder / name).write_text(json.dumps({"doc_id": form_id}), encoding="utf-8")

    def test_track_form_dir(self):
        b = {"semester": SEM, "grade": 7}
        root = Path("/x")
        self.assertEqual(G.form_dir(b, root), root / "forms" / SEM / "grade-07")
        G.L.use_track("patronage")
        try:
            self.assertEqual(G.form_dir(b, root), root / "forms" / SEM / "patronage" / "grade-07")
        finally:
            G.L.use_track(None)

    def test_family_forms_apart(self):
        b = {"semester": SEM, "grade": 5, "kind": Q.FAMILY}
        root = Path("/x")
        self.assertEqual(G.form_dir(b, root), root / "forms" / SEM / "family" / "grade-05")

    def test_file_moves_form_from_my_drive_root(self):
        home, my_drive, root = self.drive()
        self.stub(my_drive, "OTHER", "Other.gform")
        self.stub(my_drive)
        state, dest = G.file_form(str(self.path), wait=0, root=root, home=home)
        self.assertEqual(state, "moved")
        self.assertEqual(dest, root / "forms" / SEM / "grade-06" / "Form.gform")
        self.assertTrue(dest.exists())
        self.assertFalse((my_drive / "Form.gform").exists())
        self.assertTrue((my_drive / "Other.gform").exists())   # another form is left alone
        self.assertEqual(G.file_form(str(self.path), wait=0, root=root, home=home), ("in-place", dest.parent))

    def test_file_waits_and_reports_not_found(self):
        home, my_drive, root = self.drive()
        with mock.patch.object(G, "DRIVE_POLL", 0):
            state, path = G.file_form(str(self.path), wait=0, root=root, home=home)
        self.assertEqual((state, path), ("not-found", root / "forms" / SEM / "grade-06"))
        self.assertFalse(path.exists())   # no empty folder left behind

    def test_file_never_looks_above_home(self):
        home, my_drive, root = self.drive()
        self.stub(home.parent, name=f"{home.name}-outside.gform")
        try:
            self.assertEqual(G.file_form(str(self.path), wait=0, root=root, home=home)[0], "not-found")
        finally:
            (home.parent / f"{home.name}-outside.gform").unlink()

    def rename_setup(self, title="Old title"):
        home, my_drive, root = self.drive()
        (self.path.parent / G.FORM_FILE).write_text(json.dumps({"formId": "F1", "title": title}), encoding="utf-8")
        folder = root / "forms" / SEM / "grade-06"
        folder.mkdir(parents=True)
        self.stub(folder, name="Old file.gform")
        return folder

    def test_rename_plan_shows_current_and_standard(self):
        folder = self.rename_setup()
        with mock.patch.object(G.Q, "kinds", return_value={"lesson": dict(name="Current", **NAMES)}):
            plan = G.rename_plan(str(self.path), root=folder.parents[2])
        self.assertEqual((plan["title"], plan["new_title"]), ("Old title", "Current, 6: T"))
        self.assertEqual((plan["file"], plan["new_file"]), ("Old file", "6. L10. Current. T"))
        self.assertEqual(plan["id"], "6/lesson-10")

    def test_rename_plan_decomposed_file_name_is_standard(self):
        # macOS keeps file names decomposed (NFD): the same name as the composed template is not renamed again
        folder = self.rename_setup(title="Current, 6: \u0439")
        (folder / "Old file.gform").rename(folder / "6. L10. Current. \u0438\u0306.gform")
        test = json.loads(self.path.read_text(encoding="utf-8"))
        self.path.write_text(json.dumps(dict(test, title="\u0439")), encoding="utf-8")
        with mock.patch.object(G.Q, "kinds", return_value={"lesson": dict(name="Current", **NAMES)}):
            plan = G.rename_plan(str(self.path), root=folder.parents[2])
        self.assertEqual((plan["file"], plan["title"]), (plan["new_file"], plan["new_title"]))

    def test_rename_title_by_forms_api_file_by_drive_api(self):
        folder = self.rename_setup()
        token = self.root / "token.json"
        token.write_text(json.dumps({"access_token": "A", "expires_at": time.time() + 600, "scope": " ".join(G.SCOPES)}))
        calls = []
        with mock.patch.object(G.Q, "kinds", return_value={"lesson": dict(name="Current", **NAMES)}), mock.patch.object(G, "TOKEN", token), \
                mock.patch.object(G, "api", side_effect=lambda m, u, b=None: calls.append((m, u, b)) or {}):
            plan = G.rename_plan(str(self.path), root=folder.parents[2])
            self.assertEqual(G.rename(plan), ["title", "file"])
        self.assertEqual(calls[0][2]["requests"][0]["updateFormInfo"], {"info": {"title": "Current, 6: T"}, "updateMask": "title"})
        self.assertEqual((calls[1][0], calls[1][2]), ("PATCH", {"name": "6. L10. Current. T"}))
        info = json.loads((self.path.parent / G.FORM_FILE).read_text(encoding="utf-8"))
        self.assertEqual((info["title"], info["file_name"], info["formId"]), ("Current, 6: T", "6. L10. Current. T", "F1"))

    def test_rename_plan_family_without_a_plan_of_the_grade(self):
        # a family test of a grade with no profile or plan now: the names need only test.json
        folder = Path(tempfile.mkdtemp()) / "grade-08"
        folder.mkdir()
        (folder / "test.json").write_text(json.dumps({"grade": 8, "kind": "family", "number": None, "semester": SEM,
                                                      "title": "Old", "sections": []}), encoding="utf-8")
        (folder / G.FORM_FILE).write_text(json.dumps({"formId": "F8", "title": "Old"}), encoding="utf-8")
        kinds = {"family": {"name": "Family", "form_title": "Test {grade}", "file_name": "{grade}. {kind}"}}
        with mock.patch.object(G.Q, "kinds", return_value=kinds), mock.patch.object(G.Q, "load", side_effect=SystemExit("no grade")):
            plan = G.rename_plan(str(folder / "test.json"), root=Path(tempfile.mkdtemp()))
        self.assertEqual((plan["id"], plan["new_title"], plan["new_file"]), ("8/family", "Test 8", "8. Family"))

    def test_rename_file_through_drive_for_desktop_without_permission(self):
        folder = self.rename_setup(title="Current, 6: T")   # the title is standard already
        token = self.root / "token.json"
        token.write_text(json.dumps({"access_token": "A", "expires_at": time.time() + 600, "scope": G.SCOPES[0]}))
        with mock.patch.object(G.Q, "kinds", return_value={"lesson": dict(name="Current", **NAMES)}), mock.patch.object(G, "TOKEN", token), \
                mock.patch.object(G, "api") as api:
            plan = G.rename_plan(str(self.path), root=folder.parents[2])
            self.assertEqual(G.rename(plan), ["file"])
        api.assert_not_called()
        self.assertEqual([p.name for p in folder.iterdir()], ["6. L10. Current. T.gform"])

    def test_invalid_test_refused(self):
        t = make_test(self.b)
        t["sections"][0]["questions"].pop()
        self.path.write_text(json.dumps(t), encoding="utf-8")
        with mock.patch.object(G, "api") as api, self.assertRaises(SystemExit):
            G.create(str(self.path))
        api.assert_not_called()

    def live_form(self, description=""):
        """The form of the test as the Forms API gives it: class and name fields, a section break, the questions."""
        t = Q.labels()
        fields = [{"title": t[k], "questionItem": {"question": {"questionId": i}}}
                  for k, i in (("form_class_question", "c1"), ("form_name_question", "n1"))]
        items = [{"title": f"Question {n}", "questionItem": {"question": {"questionId": f"q{n}"}}} for n in range(1, 11)]
        return {"formId": self.form_id, "info": {"description": description}, "responderUri": "https://docs.google.com/forms/d/e/X/viewform",
                "items": fields + [{"title": "T", "pageBreakItem": {}}] + items}

    def test_repair_from_the_live_form(self):
        self.calls = []
        with mock.patch.object(G, "api", side_effect=self.fake_api):
            G.create(str(self.path))
        info = json.loads((self.path.parent / G.FORM_FILE).read_text())
        info.pop("fields"), info.pop("questions")   # a form.json of an older version
        (self.path.parent / G.FORM_FILE).write_text(json.dumps(info))
        with mock.patch.object(G, "api", return_value=self.live_form()) as api:
            changed, problems = G.repair(str(self.path))
        self.assertEqual([c.args[0] for c in api.call_args_list], ["GET"])   # reads the form only
        self.assertEqual((changed, problems), (["fields", "questions", "items"], []))
        info = json.loads((self.path.parent / G.FORM_FILE).read_text())
        self.assertEqual((info["fields"], info["questions"]["q3"], info["items"]), ({"class": "c1", "name": "n1"}, 3, 13))

    def test_describe_and_status(self):
        self.calls = []
        with mock.patch.object(G, "api", side_effect=self.fake_api):
            G.create(str(self.path))
        with mock.patch.object(G, "api", return_value=self.live_form()):
            G.repair(str(self.path))
        info = json.loads((self.path.parent / G.FORM_FILE).read_text())
        info.pop("description")   # a form made before the descriptions of every kind
        (self.path.parent / G.FORM_FILE).write_text(json.dumps(info))
        problems = " ".join(G.test_status(str(self.path)))
        self.assertIn("describe", problems)
        self.assertIn("settings manual", problems)
        self.assertNotIn("repair", problems)
        self.assertNotIn("no row", problems)
        with mock.patch.object(G, "api", return_value=self.live_form("old")):
            plan = G.describe_plan(str(self.path))
        self.assertEqual(plan["description"], "old")
        self.assertEqual(plan["new_description"], G.form_description(make_test(self.b), self.b))   # class and name in {fields}
        with mock.patch.object(G, "api", return_value={}) as api:
            G.describe(plan)
        self.assertEqual(api.call_args.args[2]["requests"][0]["updateFormInfo"]["updateMask"], "description")
        self.assertNotIn("describe", " ".join(G.test_status(str(self.path))))
        self.assertEqual(G.all_tests(SEM), [str(self.path)])
        self.assertEqual(G.status(SEM)[0][1], "lessons/grade-06/lesson-10/test")
        ind = Path(Q.brief("6", "individual", 10, SEM, base="lesson", day="2026-12-07")["files"]["test"])
        ind.parent.mkdir(parents=True)
        ind.write_text("{}", encoding="utf-8")   # an individual test not in the registry: found in its own folder
        self.assertIn(str(ind), G.all_tests(SEM))

    def closing(self, published=True, accepting=True, sent=("r1",), obey=True, settings=True):
        """A live form with a publish state; `sent`: ids of its responses. False fields are left out, as the API does."""
        (self.path.parent / G.FORM_FILE).write_text(json.dumps({"formId": "F1"}), encoding="utf-8")
        (self.path.parent / G.RESPONSES_FILE).write_text(json.dumps(
            {"responses": [{"responseId": "r1", "lastSubmittedTime": "t1"}]}), encoding="utf-8")
        live = {"isPublished": published, "isAcceptingResponses": accepting}
        self.calls = []

        def fake(method, url, body=None):
            self.calls.append((method, url.split("forms/")[-1]))
            if url.endswith("/responses"):
                return {"responses": [{"responseId": r, "lastSubmittedTime": r.replace("r", "t")} for r in sent]}
            if method == "POST":
                if obey:
                    live.update(body["publishSettings"]["publishState"])
                return {}
            return {"publishSettings": {"publishState": {k: True for k, v in live.items() if v}}} if settings else {}
        self.live = live
        return mock.patch.object(G, "api", side_effect=fake)

    def info(self):
        return json.loads((self.path.parent / G.FORM_FILE).read_text(encoding="utf-8"))

    def test_close_and_reopen(self):
        with self.closing():
            self.assertEqual(G.set_accepting(str(self.path), False), (True, 0))
            self.assertEqual(self.live, {"isPublished": True, "isAcceptingResponses": False})   # published, but closed
            self.assertEqual(self.calls[-1], ("GET", "F1/responses"))   # read after closing: the last one is not missed
            self.assertEqual(self.info()["closed"], G.date.today().isoformat())
            self.assertIn("closed", G.state_note(str(self.path)))
            self.assertEqual(G.set_accepting(str(self.path), True), (True, 0))
        self.assertTrue(self.live["isAcceptingResponses"])
        self.assertNotIn("closed", self.info())
        self.assertEqual(G.state_note(str(self.path)), "")

    def test_close_counts_responses_not_downloaded(self):
        with self.closing(sent=("r1", "r2", "r3")):
            self.assertEqual(G.set_accepting(str(self.path), False), (True, 2))
        saved = json.loads((self.path.parent / G.RESPONSES_FILE).read_text(encoding="utf-8"))
        self.assertEqual(len(saved["responses"]), 1)   # only counted: `responses` downloads them

    def test_close_already_closed_keeps_the_date(self):
        with self.closing(accepting=False):
            (self.path.parent / G.FORM_FILE).write_text(json.dumps({"formId": "F1", "closed": "2026-01-02"}), encoding="utf-8")
            self.assertEqual(G.set_accepting(str(self.path), False), (False, 0))
        self.assertNotIn("POST", [c[0] for c in self.calls])
        self.assertEqual(self.info()["closed"], "2026-01-02")

    def test_close_never_publishes_an_unpublished_form(self):
        with self.closing(published=False, accepting=False):
            self.assertEqual(G.set_accepting(str(self.path), False)[0], False)
        self.assertFalse(self.live["isPublished"])

    def test_close_not_taken_or_not_supported_is_an_error(self):
        for kw in ({"obey": False}, {"settings": False}):
            with self.subTest(kw), self.closing(**kw), self.assertRaises(G.AuthError):
                G.set_accepting(str(self.path), False)
            self.assertNotIn("closed", self.info())

    def on(self, day):
        """The status as of a day (the real lesson days of grade 6, lesson 10 in the examples)."""
        with mock.patch.object(G, "date") as d:
            d.today.return_value = date.fromisoformat(day)
            return G.test_status(str(self.path)), G.state_note(str(self.path))

    def test_status_without_a_form(self):
        days = sorted(e["date"] for e in G.P.paths("6", 10, SEM)["days"])
        for day in (days[0], days[-1]):   # the last lesson day itself is not over yet
            problems, note = self.on(day)
            self.assertEqual((len(problems), note), (1, ""))
            self.assertIn("no form", problems[0])
        after = (date.fromisoformat(days[-1]) + timedelta(days=1)).isoformat()
        self.assertEqual(self.on(after), ([], " (no form, its lessons have passed)"))

    def test_status_without_a_form_of_an_unfinished_test(self):
        self.path.write_text("{", encoding="utf-8")   # still being written
        problems, note = self.on("2027-06-01")
        self.assertIn("no form", problems[0])
        self.assertEqual(note, "")

    def recorded(self, **kw):
        """form.json of a form with every question, as `create` leaves it, with changes."""
        test = json.loads(self.path.read_text(encoding="utf-8"))
        info = {"formId": "F1", "fields": {"class": "c1", "name": "n1"}, "questions": {f"q{n}": n for n in range(1, 11)},
                "description": G.form_description(test, self.b), **kw}
        (self.path.parent / G.FORM_FILE).write_text(json.dumps(info), encoding="utf-8")

    def test_question_excluded_by_the_teacher_may_be_deleted(self):
        self.recorded(questions={f"q{n}": n for n in range(1, 11) if n not in (3, 7)})
        self.assertIn("repair", " ".join(G.test_status(str(self.path))))
        grading = self.path.parent / G.GRADING_FILE
        grading.write_text(json.dumps({"excluded": [3]}), encoding="utf-8")
        self.assertIn("repair", " ".join(G.test_status(str(self.path))))   # 7 is still missing
        live = self.live_form()
        live["items"] = [i for i in live["items"] if i["title"] not in ("Question 3", "Question 7")]
        with mock.patch.object(G, "api", return_value=live):
            self.assertEqual(G.repair(str(self.path))[1], ["question(s) 7 not found: the form differs from test.json"])
            grading.write_text(json.dumps({"excluded": [3, 7]}), encoding="utf-8")
            self.assertEqual(G.repair(str(self.path))[1], [])
        self.assertNotIn("repair", " ".join(G.test_status(str(self.path))))

    def test_description_of_a_closed_form_is_history(self):
        self.recorded(description="old")
        self.assertIn("describe", " ".join(G.test_status(str(self.path))))
        self.recorded(description="old", closed="2026-12-19")
        self.assertNotIn("describe", " ".join(G.test_status(str(self.path))))


class ResponsesState(unittest.TestCase):
    """Fetching responses again must not undo grading, unless new responses came."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.env = mock.patch.dict(os.environ, {"ATA_LIB": str(self.root)})
        self.env.start()
        self.registry = self.root / "registry"
        self.registry.mkdir()
        self.reg = mock.patch.object(G, "REGISTRY", self.registry)
        self.reg.start()
        self.b = Q.brief("6", "lesson", 10, SEM)
        Path(self.b["dir"]).mkdir(parents=True)
        self.path = Path(self.b["files"]["test"])
        self.path.write_text(json.dumps(make_test(self.b)), encoding="utf-8")
        (self.path.parent / G.FORM_FILE).write_text(json.dumps({"formId": "F1"}), encoding="utf-8")
        self.items = [{"responseId": "R1"}, {"responseId": "R2"}]

    def tearDown(self):
        self.reg.stop()
        self.env.stop()

    def registry_with(self, state):
        (self.registry / f"{SEM}.md").write_text(
            '---\nstate_created: "x-created"\nstate_collected: "x-collected"\nstate_graded: "x-graded"\n---\n\n| a |\n| --- |\n'
            f"| 6/lesson-10 | d | c | 10 | 10 | F1 | https://r | {state} | lessons/t |\n", encoding="utf-8")

    def state(self):
        row = [r for r in (self.registry / f"{SEM}.md").read_text(encoding="utf-8").splitlines() if r.startswith("| 6/lesson-10 |")][0]
        return row.split("|")[-3].strip()

    def fetch(self, n):
        with mock.patch.object(G, "api", return_value={"responses": self.items[:n]}):
            G.responses(str(self.path))

    def test_created_becomes_collected(self):
        self.registry_with("x-created")
        self.fetch(2)
        self.assertEqual(self.state(), "x-collected")

    def test_graded_stays_graded_without_new_responses(self):
        self.registry_with("x-created")
        self.fetch(2)
        G.set_registry_state(self.b, "state_graded")
        self.fetch(2)
        self.assertEqual(self.state(), "x-graded")

    def test_new_responses_after_grading_are_collected_again(self):
        self.registry_with("x-created")
        self.fetch(1)
        G.set_registry_state(self.b, "state_graded")
        self.fetch(2)
        self.assertEqual(self.state(), "x-collected")


if __name__ == "__main__":
    unittest.main()
