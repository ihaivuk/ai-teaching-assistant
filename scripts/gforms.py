#!/usr/bin/env python3
"""Google Forms quizzes from test.json: sign in, create and publish, fetch responses.

Usage:
  python3 scripts/gforms.py login                 # once; again when Google asks (Testing apps: every 7 days)
  python3 scripts/gforms.py create <test.json> [--replace]
      quiz form: class and name fields (one line each) alone in the first section (an individual test that names its
      student, test.json "student": no fields, the student named in the title and description), unnumbered questions, open answers
      in a multi-line field, points, correct answers, shuffled options, sections; form settings through Apps Script
      (below); published; form.json next to test.json (with the ids of the first-section fields); row in
      data/tests/<semester>.md. Form title (for students), file name on Google Drive and description: templates of the
      kind in data/config/test-kinds.md. A test over the semester (family, individual semester): a section per plan
      unit with its topics as the section description.
      --replace: a new form for a test that already has one; form.json and the registry row are rewritten,
      the old form id is printed (trash it in Google Drive: the script has no Drive access)
      then the form is filed on Google Drive (as `file` below) and the documents for the teacher are written
      (scripts/test_links.py): a lesson or unit test in every day folder of its lesson, a family or individual test
      the note in its folder (--replace: rewritten)
  python3 scripts/gforms.py file <test.json>     # move the form into forms_dir of data/config/drive-copy.md
      (forms/<semester>/grade-NN/ in the Drive root; a track: forms/<semester>/<track>/grade-NN/; a family test:
      family_forms_dir, forms/<semester>/family/grade-NN/). The Forms API has no folder parameter: every new form
      lands in the My Drive root. The move goes through the Google Drive for Desktop folder: the script waits
      for the form's .gform file (matched by form id) next to the Drive root and moves it; nothing else is touched.
  python3 scripts/gforms.py rename [<test.json>...] [--semester S] [--yes]
      standard names for forms made earlier: the form title and the file name on Google Drive from the templates
      of the kind (data/config/test-kinds.md); without test.json every form in the registry of the semester;
      without --yes only shows the current and the standard names; form.json follows
  python3 scripts/gforms.py describe [<test.json>...] [--semester S] [--yes]
      the form description of the kind (data/config/test-kinds.md) for forms made earlier; without test.json every
      form of the semester (as status); without --yes only shows which differ; form.json follows
  python3 scripts/gforms.py repair <test.json>     # form.json from the live form (GET only): the ids of the
      first-section fields and of the questions, the number of items; for a form.json made by an older version
  python3 scripts/gforms.py status [--semester S]  # every test of the semester (lesson folders, family tests and the
      registry): form, registry row, standard names, description, settings, field and question ids, filed on Drive,
      answer key file, the documents for the teacher; what to run for each problem. No Google sign-in needed.
      Not a problem: a question deleted from the form that the teacher excluded from grading, the description of a
      closed form, a lesson or unit test that never got a form when all its lessons have passed.
  python3 scripts/gforms.py responses <test.json> # responses -> responses.json next to test.json (iCloud only);
                                                  # registry state -> collected (a graded test stays graded unless new responses came); grading: scripts/test_grading.py
  python3 scripts/gforms.py close <test.json>     # the test no longer accepts responses: students see Google's "closed" page
      instead of the questions; the link, the responses and the grades stay. Checked on the live form; then says how many
      responses are not downloaded yet (`responses`). A form is shared by every class of the parallel: it closes for all
  python3 scripts/gforms.py reopen <test.json>    # accept responses again, by the same link
  python3 scripts/gforms.py settings <test.json>  # form settings for a form made earlier (or when create could not set them);
      an older form whose name field shares the first section with questions gets a section break after it first
  python3 scripts/gforms.py apps-script <deployment id>   # once per Mac: remember the Apps Script deployment
  python3 scripts/gforms.py template <kind>       # once per kind: an empty form template, its id in data/config/test-kinds.md,
      filed in templates_forms_dir of drive-copy.md; then set the colour of the kind in it by hand (Customize theme)
  python3 scripts/gforms.py templates             # kinds, colours and templates; whether this sign-in can copy each template

Form colour: neither the Forms API nor Apps Script sets the theme of a form. A copy of a form keeps it, so
`create` copies the empty template of the test kind (Drive API files.copy, scope drive.file: only files this
app made, so the template must come from `template`) and fills the copy. No template: a plain new form, and
the colour to set by hand is printed. Kinds, colours and templates: data/config/test-kinds.md.

Form settings the Forms API lacks (shuffle question order, no editing after submit, no link to answer again,
no one-response limit) go through the Apps Script API, which also checks that no e-mail is collected, so students
never need a Google account: scripts/apps_script/form_settings.gs runs in the teacher's own Apps Script project
(same Google Cloud project, deployed as an API executable); its deployment id is in apps_script.json below.
Shuffling works within a section, so the name field always sits alone in the first section.
Without apps_script.json the form is still made; the settings are then set by hand (Settings -> Presentation).

Standard library only. OAuth 2.0 for installed apps (loopback redirect, PKCE, state).
Secrets live outside the repository and iCloud, readable only by the user:
  ~/.config/ai-teaching-assistant/google/credentials.json  (OAuth client, "Desktop app")
  ~/.config/ai-teaching-assistant/google/token.json        (refresh token)
  ~/.config/ai-teaching-assistant/google/apps_script.json  (Apps Script deployment id; not a secret, kept with the sign-in)
Scopes: create/edit forms (Forms API and FormApp in Apps Script), read responses, copy the form templates this app made
(drive.file). Nothing else in the Google account is touched.
The sign-in exists only on the teacher's Mac. Without it (Cowork, another computer) `create`, `responses`,
`close` and `reopen` print the same command for the Terminal on the Mac, with the test path relative to the iCloud root.
No language-specific literals: labels from data/config/reports.md, states from the registry header.
"""
import base64
import hashlib
import http.server
import json
import os
import re
import secrets
import sys
import threading
import unicodedata
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from datetime import date
from pathlib import Path

import lessons as L
import profiles as P
import quiz as Q
import test_links as TL
from lib import drive as DR
from lib import storage as ST

CONFIG = Path.home() / ".config/ai-teaching-assistant/google"
CREDENTIALS = CONFIG / "credentials.json"
TOKEN = CONFIG / "token.json"
APPS_SCRIPT = CONFIG / "apps_script.json"
SCRIPT_SCOPE = "https://www.googleapis.com/auth/forms"   # FormApp in Apps Script; the Forms API itself does not accept it
DRIVE_SCOPE = "https://www.googleapis.com/auth/drive.file"   # copy the form templates this app made; no other Drive file
SCOPES = ["https://www.googleapis.com/auth/forms.body", "https://www.googleapis.com/auth/forms.responses.readonly", SCRIPT_SCOPE,
          DRIVE_SCOPE]
API = "https://forms.googleapis.com/v1/forms"
DRIVE_API = "https://www.googleapis.com/drive/v3/files"
SCRIPT_API = "https://script.googleapis.com/v1/scripts"
SCRIPT_SOURCE = Path(__file__).resolve().parent / "apps_script" / "form_settings.gs"
WANTED_SETTINGS = {"shuffleQuestions": True, "allowResponseEdits": False, "respondAgainLink": False,
                   "collectsEmail": False, "limitOneResponse": False}   # the last two: no Google sign-in for students
REGISTRY = L.TESTS   # data/tests, or data/tracks/<track>/tests with ATA_TRACK
FORM_FILE = "form.json"
FIGURE_SPACE = "\u2007"   # leading spaces of code lines in a question: kept by Forms and wide enough to show
RESPONSES_FILE = "responses.json"
GRADING_FILE = "grading.json"   # written by test_grading.py
STUB_GLOB = "*.gform"     # Google Drive for Desktop file of a form: JSON with doc_id
DRIVE_WAIT = 180          # seconds to wait for Drive for Desktop to show a new form
DRIVE_POLL = 5


MAC_REPO = "~/Projects/ai-teaching-assistant"   # the repository on the teacher's Mac (docs/SETUP.md: new computer setup)


class AuthError(Exception):
    pass


class NoSignIn(AuthError):
    """No Google sign-in on this computer (Cowork does not see the Mac's ~/.config)."""


class NoScript(Exception):
    """No Apps Script deployment remembered on this Mac: form settings are set by hand."""


# ---------- sign in ----------
def client():
    if not CREDENTIALS.exists():
        raise NoSignIn(f"No OAuth client: put the Desktop app JSON at {CREDENTIALS}")
    data = json.loads(CREDENTIALS.read_text(encoding="utf-8"))
    return data.get("installed") or data.get("web")


def write_private(path, text):
    """Write a sign-in file readable by the user only, from the first byte (never world-readable for a moment)."""
    CONFIG.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.fchmod(fd, 0o600)   # a file made earlier with wider rights
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)


def save_token(token):
    write_private(TOKEN, json.dumps(token))


def post_form(url, fields):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(fields).encode(), method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        if "invalid_grant" in body:
            raise AuthError("Google no longer accepts the saved sign-in: run  python3 scripts/gforms.py login")
        raise AuthError(f"Token request failed ({e.code}): {body[:300]}")


def pkce():
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def login():
    """Browser sign-in with a one-shot local listener on 127.0.0.1."""
    c = client()
    verifier, challenge = pkce()
    state = secrets.token_urlsafe(24)
    result = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            result.update({k: v[0] for k, v in query.items()})
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"Done. You can close this tab and return to the terminal.")

        def log_message(self, *args):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    redirect = f"http://127.0.0.1:{server.server_port}"
    url = c["auth_uri"] + "?" + urllib.parse.urlencode({
        "client_id": c["client_id"], "redirect_uri": redirect, "response_type": "code", "scope": " ".join(SCOPES),
        "state": state, "code_challenge": challenge, "code_challenge_method": "S256",
        "access_type": "offline", "prompt": "consent"})
    thread = threading.Thread(target=server.handle_request, daemon=True)
    thread.start()
    print("Opening the browser for Google sign-in. If it does not open, visit:\n" + url)
    webbrowser.open(url)
    thread.join(timeout=300)
    server.server_close()
    if result.get("state") != state:
        sys.exit("Sign-in failed: the answer did not come back or its state does not match")
    if "code" not in result:
        sys.exit("Sign-in cancelled: " + result.get("error", "no code"))
    token = post_form(c["token_uri"], {"code": result["code"], "client_id": c["client_id"], "client_secret": c["client_secret"],
                                       "redirect_uri": redirect, "grant_type": "authorization_code", "code_verifier": verifier})
    if "refresh_token" not in token:
        sys.exit("Google returned no refresh token; run login again")
    token["expires_at"] = time.time() + token.get("expires_in", 3600) - 60
    save_token(token)
    print("Signed in. Token saved to", TOKEN)


def access_token():
    """A valid access token, refreshed when needed."""
    if not TOKEN.exists():
        raise NoSignIn("Not signed in: run  python3 scripts/gforms.py login")
    token = json.loads(TOKEN.read_text(encoding="utf-8"))
    if time.time() < token.get("expires_at", 0):
        return token["access_token"]
    c = client()
    fresh = post_form(c["token_uri"], {"client_id": c["client_id"], "client_secret": c["client_secret"],
                                       "refresh_token": token["refresh_token"], "grant_type": "refresh_token"})
    token.update(access_token=fresh["access_token"], expires_at=time.time() + fresh.get("expires_in", 3600) - 60)
    save_token(token)
    return token["access_token"]


def api(method, url, body=None):
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": "Bearer " + access_token(), "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        name = "Apps Script API" if url.startswith(SCRIPT_API) else "Drive API" if url.startswith(DRIVE_API) else "Forms API"
        raise AuthError(f"{name} {method} {url.split('?')[0]} failed ({e.code}): {e.read().decode('utf-8', 'replace')[:400]}")


# ---------- form ----------
def form_requests(test, b):
    """batchUpdate requests that turn an empty form into the quiz of test.json."""
    t = Q.labels()
    # quiz; no e-mail asked, whatever the account default for new forms is (Apps Script checks it again)
    reqs = [{"updateSettings": {"settings": {"quizSettings": {"isQuiz": True}, "emailCollectionType": "DO_NOT_COLLECT"},
                                "updateMask": "quizSettings.isQuiz,emailCollectionType"}}]
    family = Q.semesterly(b)
    description = form_description(test, b)   # how to answer and how points become a grade (test-kinds.md)
    if description:
        reqs.append({"updateFormInfo": {"info": {"description": description}, "updateMask": "description"}})
    items = [{"title": title, "questionItem": {"question": {"required": True, "textQuestion": {"paragraph": False}}}}
             for title in ([] if test.get("student") else field_titles(b))]
    for i, s in enumerate(test["sections"]):
        # the fields alone in the first section: questions are shuffled within a section (no fields: no empty first one)
        if (i == 0 and items) or (i > 0 and s.get("title")) or (i == 0 and family and s.get("title")):
            item = {"title": section_title(test, s), "pageBreakItem": {}}
            if family and s.get("topics"):
                item["description"] = "\n".join([t.get("form_section_topics", "Topics:")] + ["\u2022 " + x for x in s["topics"]])
            items.append(item)
        for q in s["questions"]:
            question = {"required": True, "grading": {"pointValue": q["points"]}}
            if q["type"] == "choice":
                question["choiceQuestion"] = {"type": "RADIO", "shuffle": True, "options": [{"value": o} for o in q["options"]]}
                question["grading"]["correctAnswers"] = {"answers": [{"value": q["options"][q["answer"]]}]}
            else:
                question["textQuestion"] = {"paragraph": True}   # multi-line field for open answers
            items.append(dict(question_text(q["text"]), questionItem={"question": question}))
    reqs += [{"createItem": {"item": item, "location": {"index": i}}} for i, item in enumerate(items)]
    return reqs


def section_title(test, section):
    """Title of the section break of a test section. An untitled section (a lesson test has one) is named
    after the test: a break without a title shows as a blank section in the form."""
    return section.get("title") or test.get("title", "")


def question_text(text):
    """Title and description of a question item. A title cannot hold line breaks (Forms API: "Displayed text
    cannot contain newlines"): the first line is the title, the rest (a code fragment, the question) the description."""
    first, _, rest = str(text).strip().partition("\n")
    return {"title": first.strip(), "description": keep_indent(rest)} if rest.strip() else {"title": first.strip()}


def keep_indent(text):
    """Leading spaces of every line as figure spaces, so code indentation stays visible in the form. Forms has
    no monospace font: plain spaces show too narrow to tell the levels apart, and it turns no-break spaces
    (U+00A0) back into plain ones; figure spaces (U+2007, as wide as a digit) are kept as they are."""
    lines = []
    for line in text.split("\n"):
        body = line.lstrip(" ")
        lines.append(FIGURE_SPACE * (len(line) - len(body)) + body)
    return "\n".join(lines)


def item_text(item):
    """The test text of a form item: its title and, when there is one, its description on the next lines."""
    desc = item.get("description", "")
    return item.get("title", "") + ("\n" + desc if desc else "")


ROLES = ("class", "name")   # the fields of the first section, in this order (every kind since 07.12.2026)


def field_titles(b=None, roles=ROLES):
    """Titles of the fields of the first section: the class, then the name (forms made before 07.12.2026 that are
    not family tests have only the name: roles from the "fields" of their form.json)."""
    t = Q.labels()
    title = {"class": t.get("form_class_question", "Class"), "name": t.get("form_name_question", "Name")}
    return [title[r] for r in ROLES if r in roles]


def form_description(test, b, roles=ROLES):
    """Form description shown to students: the template of the kind in test-kinds.md with the numbers of this test;
    {fields}: what to fill in first (the first-section fields of this form). An individual test that names its
    student: the template description_individual_student, with {name} and {class}. {ai_notice}: the warning about traps
    for AI (section description_ai_notice), a paragraph of its own, only when a question has salt. Plain text: the Forms
    API has no bold or colour here. '' without a template."""
    student = test.get("student")
    cfg = Q.kinds_config()
    if student:
        template = Q.section_text(Q.KINDS_CONFIG.read_text(encoding="utf-8"), cfg.get(f"description_{b['kind']}_student", "")) \
            if cfg.get(f"description_{b['kind']}_student") else ""
    else:
        template = cfg["descriptions"].get(b["kind"], "")
    if not template:
        return ""
    qs = Q.questions(test)
    unit = b.get("unit") or [None, ""]
    fields = ", ".join(x[:1].lower() + x[1:] for x in field_titles(b, roles))
    notice = cfg["ai_notice"] if any(q.get("salt") for q in qs) else ""
    if not notice:
        template = re.sub(r"\{ai_notice\}\n*", "", template).rstrip()
    return template.format(fields=fields, kind=Q.kind_name(b["kind"]), title=test.get("title", ""), ai_notice=notice,
                           **{k: (student or {}).get(k, "") for k in Q.STUDENT_FIELDS},
                           unit=unit[0] if unit[0] is not None else "", unit_title=unit[1] or "",
                           questions=len(qs), choice=sum(q["type"] == "choice" for q in qs), open=sum(q["type"] == "open" for q in qs),
                           max_points=sum(q["points"] for q in qs), scale_max=b.get("scale_max") or Q.scale_max(),
                           sections=len(test["sections"]), options=b.get("params", {}).get("choice_options", ""))


def form_names(test, b):
    """(form title, Drive file name): the templates of the kind in data/config/test-kinds.md (a named student:
    the student templates)."""
    return Q.form_names(b, test.get("title", ""), test.get("student"))


def form_title(test, b):
    return form_names(test, b)[0]


def registry_path(sem):
    return REGISTRY / f"{sem}.md"


def add_registry_row(b, test, form):
    """Append the new form to data/tests/<semester>.md, or rewrite the row of the same test."""
    path = registry_path(b["semester"])
    if not path.exists():
        sys.exit(f"No registry {path}: create it from docs/FORMAT.md")
    fm = L.frontmatter(path.read_text(encoding="utf-8"))
    lessons_cell = ", ".join(str(s["lesson"]) for s in b["sources"])
    n = len(Q.questions(test))
    row = (f"| {b['grade']}/{b['id']} | {date.today().isoformat()} | {', '.join(b['classes'])} | {lessons_cell} | {n} | "
           f"{form['formId']} | {form['responderUri']} | {fm.get('state_created', 'created')} | {Q.registry_folder(b).relative_to(ST.find_root())} |")
    key = f"| {b['grade']}/{b['id']} |"
    lines = path.read_text(encoding="utf-8").rstrip("\n").split("\n")
    old = [i for i, line in enumerate(lines) if line.startswith(key)]
    if old:
        lines[old[0]] = row
    else:
        lines.append(row)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return row


STATE_ORDER = ["state_created", "state_given", "state_collected", "state_graded"]


def set_registry_state(b, state_key, forward_only=False):
    """Set the state of the test row in the registry (state names from its front matter). forward_only: keep a
    later state as it is (fetching the same responses again does not undo grading)."""
    path = registry_path(b["semester"])
    if not path.exists():
        return False
    fm = L.frontmatter(path.read_text(encoding="utf-8"))
    key = f"| {b['grade']}/{b['id']} |"
    lines = path.read_text(encoding="utf-8").split("\n")
    for i, line in enumerate(lines):
        if line.startswith(key):
            cells = line.split("|")
            if forward_only:
                names = {fm.get(k, k): k for k in STATE_ORDER}
                now = names.get(cells[-3].strip())
                if now and STATE_ORDER.index(now) >= STATE_ORDER.index(state_key):
                    return False
            cells[-3] = f" {fm.get(state_key, state_key)} "   # state is the column before the test folder
            lines[i] = "|".join(cells)
            path.write_text("\n".join(lines), encoding="utf-8")
            return True
    return False


def field_ids(b, form):
    """Ids of the first-section fields by role: {"class": id, "name": id} (an older form: only those it has)."""
    roles = dict(zip(field_titles(b), ROLES))
    out = {}
    for item in form.get("items", []):
        if "pageBreakItem" in item:
            break
        qid = item.get("questionItem", {}).get("question", {}).get("questionId")
        if qid and item.get("title") in roles:
            out[roles[item["title"]]] = qid
    return out


def question_ids(test, form):
    """Form question id -> test question number, matched by title and description (they carry no numbers)."""
    by_text = {item_text(question_text(q["text"])): q["n"] for q in Q.questions(test)}
    out = {}
    for item in form.get("items", []):
        qid = item.get("questionItem", {}).get("question", {}).get("questionId")
        if qid and item_text(item) in by_text:
            out[qid] = by_text[item_text(item)]
    return out


def missing_questions(test_path, test, ids):
    """Numbers of the test questions that the form does not have (ids: form question id -> number), without those the
    teacher excluded from grading (grading.json, test_grading.py exclude): a faulty question may be deleted from the form."""
    path = Path(test_path).parent / GRADING_FILE
    excluded = json.loads(path.read_text(encoding="utf-8")).get("excluded", []) if path.exists() else []
    return sorted({q["n"] for q in Q.questions(test)} - set(ids.values()) - set(excluded))


def publish(form_id, accepting):
    """Publish the form; accepting False: published but closed (students see the closed page)."""
    api("POST", f"{API}/{form_id}:setPublishSettings",
        {"publishSettings": {"publishState": {"isPublished": True, "isAcceptingResponses": accepting}}, "updateMask": "publishState"})


def create(test_path, replace=False):
    test, b, settings = Q.load(test_path)
    errors = Q.check(test, b, settings)
    if errors:
        sys.exit("Fix the test first (quiz.py check): " + "; ".join(errors[:3]))
    folder = Path(test_path).parent
    old = None
    if (folder / FORM_FILE).exists():
        if not replace:
            sys.exit(f"A form already exists for this test: {folder / FORM_FILE} (a new one: --replace)")
        old = json.loads((folder / FORM_FILE).read_text(encoding="utf-8")).get("formId")
    title, file_name = form_names(test, b)
    form_id, color = new_form(title, file_name, b["kind"])
    try:
        reqs = form_requests(test, b)
        if color["template"]:   # a copy keeps the title of the template
            if api("GET", f"{API}/{form_id}").get("items"):
                raise AuthError(f"The template {color['template']} of '{b['kind']}' is not empty: leave only its colour")
            reqs.insert(0, {"updateFormInfo": {"info": {"title": title}, "updateMask": "title"}})
        api("POST", f"{API}/{form_id}:batchUpdate", {"requests": reqs})
        form_settings = apply_settings(form_id)   # before publishing: students never see the form without them
        publish(form_id, accepting=True)
        form = api("GET", f"{API}/{form_id}")
    except AuthError as e:   # the form exists but is not finished: no form.json, so name it for the Trash
        raise AuthError(f"{e}\nThe form {form_id} was created but not finished and is not saved for this test: "
                        f"trash it in Google Drive (https://docs.google.com/forms/d/{form_id}/edit), then run create again") from None
    info = {"formId": form_id, "responderUri": form.get("responderUri"), "editUri": f"https://docs.google.com/forms/d/{form_id}/edit",
            "title": title, "file_name": file_name, "description": form_description(test, b), "created": date.today().isoformat(), "items": len(form.get("items", [])),
            "questions": question_ids(test, form), "fields": field_ids(b, form), "settings": form_settings, "color": color}
    if old:
        info["replaces"] = old
    (folder / FORM_FILE).write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    add_registry_row(b, test, info)
    return info


# ---------- form colour: copies of templates ----------
def has_scope(scope):
    """The saved sign-in includes this permission (sign-ins made before it was added do not)."""
    try:
        return scope in json.loads(TOKEN.read_text(encoding="utf-8")).get("scope", "").split()
    except (OSError, ValueError):
        return False


def new_form(title, file_name, kind):
    """A new empty form named file_name on Google Drive: a copy of the template of the kind (its colour comes along),
    or a plain form titled title (a copy gets its title in create). Returns (form id, colour record for form.json)."""
    k = Q.kinds().get(kind, {})
    template = k.get("template") or None
    color = {"kind": kind, "color": k.get("color"), "name": k.get("color_name"), "template": template,
             "state": "template" if template else "manual"}
    if not template:
        return api("POST", API, {"info": {"title": title, "documentTitle": file_name}})["formId"], color
    access_token()
    if not has_scope(DRIVE_SCOPE):
        raise AuthError("The saved sign-in has no permission to copy the form templates (form colour): "
                        "run  python3 scripts/gforms.py login")
    return api("POST", f"{DRIVE_API}/{template}/copy?fields=id", {"name": file_name})["id"], color


def print_color(color):
    if not color:
        return
    if color["state"] == "template":
        print(f"Form colour: {color['name']} {color['color']} (template {color['template']})")
    else:
        print(f"Form colour NOT set (no template for '{color['kind']}' in data/config/test-kinds.md): set by hand, "
              f"Customize theme -> {color['color']} ({color['name']}); for the next forms: python3 scripts/gforms.py template {color['kind']}")


def set_template(kind, form_id):
    """Write the template id into the row of the kind in data/config/test-kinds.md (column 5)."""
    lines = Q.KINDS_CONFIG.read_text(encoding="utf-8").split("\n")
    for i, line in enumerate(lines):
        if line.startswith(f"| {kind} |"):
            cells = line.split("|")
            cells[5] = f" {form_id} "
            lines[i] = "|".join(cells)
            Q.KINDS_CONFIG.write_text("\n".join(lines), encoding="utf-8")
            return
    sys.exit(f"No row '{kind}' in {Q.KINDS_CONFIG}")


def make_template(kind):
    """An empty form for the kind: its id in test-kinds.md, filed in templates_forms_dir. The colour is set by hand."""
    k = Q.kinds().get(kind)
    if not k:
        sys.exit(f"Unknown kind '{kind}': {', '.join(Q.kinds())} (data/config/test-kinds.md)")
    if k.get("template"):
        sys.exit(f"'{kind}' has a template already: https://docs.google.com/forms/d/{k['template']}/edit "
                 f"(a new one: clear its cell in {Q.KINDS_CONFIG} first)")
    access_token()
    if not has_scope(DRIVE_SCOPE):
        raise AuthError("The saved sign-in has no permission to copy the form templates: run  python3 scripts/gforms.py login")
    title = f"{Q.labels().get('form_template', 'Template')}: {k['name']} ({k['color_name']})"
    form_id = api("POST", API, {"info": {"title": title, "documentTitle": title}})["formId"]
    set_template(kind, form_id)
    fm, _ = DR.settings()
    root = DR.find_drive(fm)
    filed = ("no-drive", None) if root is None or not fm.get("templates_forms_dir") else \
        move_form(form_id, root / fm["templates_forms_dir"], root)
    return form_id, k, filed


def templates():
    """Every kind with its colour and template; whether this sign-in can open (and so copy) the template."""
    out = []
    scope = TOKEN.exists() and has_scope(DRIVE_SCOPE)
    for kind, k in Q.kinds().items():
        state = "none"
        if k.get("template"):
            state = "no-permission"
            if scope:
                try:
                    meta = api("GET", f"{DRIVE_API}/{k['template']}?fields=id,trashed")
                    state = "trashed" if meta.get("trashed") else "ok"
                except AuthError:
                    state = "no-access"
        out.append(dict(k, kind=kind, state=state))
    return out


# ---------- form settings through Apps Script ----------
def script_version():
    """VERSION of scripts/apps_script/form_settings.gs: the code the Apps Script project should have."""
    m = re.search(r"^var VERSION = (\d+);", SCRIPT_SOURCE.read_text(encoding="utf-8"), re.M)
    return int(m.group(1)) if m else None


def deployment_id():
    if not APPS_SCRIPT.exists():
        raise NoScript(f"No Apps Script deployment on this Mac ({APPS_SCRIPT})")
    sid = json.loads(APPS_SCRIPT.read_text(encoding="utf-8")).get("deployment_id")
    if not sid:
        raise NoScript(f"No deployment_id in {APPS_SCRIPT}")
    return sid


def remember_deployment(sid):
    sid = sid.strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{20,}", sid):
        sys.exit("This does not look like a deployment id (Deploy -> Manage deployments -> Deployment ID)")
    write_private(APPS_SCRIPT, json.dumps({"deployment_id": sid}))
    return APPS_SCRIPT


def has_script_scope():
    """The saved sign-in includes the FormApp permission (sign-ins made before the Apps Script step do not)."""
    return has_scope(SCRIPT_SCOPE)


def run_script(function, form_id):
    """Run a function of form_settings.gs for one form; its return value."""
    sid = deployment_id()
    access_token()
    if not has_script_scope():
        raise AuthError("The saved sign-in has no permission for form settings: run  python3 scripts/gforms.py login")
    out = api("POST", f"{SCRIPT_API}/{sid}:run", {"function": function, "parameters": [form_id], "devMode": True})
    if "error" in out:
        details = (out["error"].get("details") or [{}])[0]
        raise AuthError(f"Apps Script {function} failed: {details.get('errorMessage') or out['error'].get('message', out['error'])}")
    return out.get("response", {}).get("result") or {}


def ensure_name_section(form_id, b=None, title=""):
    """Older forms: put a section break right after the first-section fields (the name; a family test: class
    and name) so shuffling never moves them; title: its title (section_title of the first test section). True if added."""
    items = api("GET", f"{API}/{form_id}").get("items", [])
    known = field_titles(b)
    k = 0
    while k < len(items) and items[k].get("title") in known and "pageBreakItem" not in items[k]:
        k += 1   # the leading fields: the class and the name, or only the name in an older form
    if len(items) <= max(k, 1) or "pageBreakItem" in items[max(k, 1)]:
        return False   # already apart (a first item under another title: an older label, kept as it is)
    if not k:
        raise AuthError("The first items of the form are not the name fields: set the settings by hand (Settings -> Presentation)")
    api("POST", f"{API}/{form_id}:batchUpdate",
        {"requests": [{"createItem": {"item": {"title": title, "pageBreakItem": {}}, "location": {"index": k}}}]})
    return True


def apply_settings(form_id):
    """Set the form settings; a dict for form.json: state applied | manual | failed, and what went wrong."""
    try:
        result = run_script("applyFormSettings", form_id)
    except NoScript as e:
        return {"state": "manual", "reason": str(e)}
    except AuthError as e:
        return {"state": "failed", "reason": str(e)}
    wrong = sorted(k for k, v in WANTED_SETTINGS.items() if result.get(k) is not v)
    out = {"state": "failed" if wrong else "applied", "date": date.today().isoformat(),
           **{k: result.get(k) for k in WANTED_SETTINGS}}
    if wrong:
        out["reason"] = "not set: " + ", ".join(wrong)
    if result.get("version") != script_version():
        out["outdated"] = (f"the Apps Script project has version {result.get('version')}, the repository {script_version()}: "
                           f"paste {SCRIPT_SOURCE.name} into it again and save")
    return out


def settings(test_path):
    """Form settings for the form of this test (made earlier, or create could not set them); form.json updated."""
    folder = Path(test_path).parent
    if not (folder / FORM_FILE).exists():
        sys.exit("No form for this test yet: gforms.py create")
    info = json.loads((folder / FORM_FILE).read_text(encoding="utf-8"))
    deployment_id()   # without the Apps Script step nothing changes in the form
    test, b, _ = Q.load(test_path)
    added = not test.get("student") and ensure_name_section(info["formId"], b, section_title(test, test["sections"][0]))
    info["settings"] = apply_settings(info["formId"])
    if added:
        info["settings"]["name_section_added"] = True
    (folder / FORM_FILE).write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    return info["settings"]


def print_settings(st, test_path):
    if st["state"] == "applied":
        print("Form settings: question order shuffled, no editing after submit, no link to answer again, "
              "no e-mail or Google sign-in asked"
              + (" (a section break now keeps the name field first)" if st.get("name_section_added") else ""))
    else:
        print(f"Form settings NOT set ({st.get('reason', '')}).\n  Set by hand in the form: Settings -> Presentation "
              f"(shuffle question order on; edit after submit, link to submit another response off) "
              f"and Settings -> Responses (collect email addresses: do not collect; limit to 1 response off)"
              + ("" if st["state"] == "manual" else f",\n  or after fixing: python3 scripts/gforms.py settings {test_path}"))
    if st.get("outdated"):
        print("Apps Script: " + st["outdated"])


# ---------- place on Google Drive ----------
def form_dir(b, root=None):
    """Drive folder for the form: forms_dir of drive-copy.md in the Drive root (a track, ATA_TRACK:
    track_forms_dir; a family test: family_forms_dir, apart from the other tests); None without Drive for Desktop."""
    fm, _ = DR.settings()
    root = root or DR.find_drive(fm)
    key = "track_forms_dir" if L.TRACK else "family_forms_dir" if b.get("kind") == Q.FAMILY else "forms_dir"
    if root is None or not fm.get(key):
        return None
    return root / fm[key].format(semester=b["semester"], grade=f"{int(b['grade']):02d}", track=L.TRACK or "")


def find_stub(form_id, places):
    """The .gform file of this form in one of the folders (not recursive), or None."""
    for d in places:
        for p in sorted(d.glob(STUB_GLOB)) if d.is_dir() else []:
            try:
                if json.loads(p.read_text(encoding="utf-8")).get("doc_id") == form_id:
                    return p
            except (OSError, ValueError):
                continue
    return None


def file_form(test_path, wait=DRIVE_WAIT, root=None, home=None):
    """Move the form's .gform file into its Drive folder. Returns (state, path):
    moved | in-place | no-drive | not-found (Drive for Desktop has not shown it yet: run `file` again later)."""
    folder = Path(test_path).parent
    if not (folder / FORM_FILE).exists():
        sys.exit("No form for this test yet: gforms.py create")
    form_id = json.loads((folder / FORM_FILE).read_text(encoding="utf-8"))["formId"]
    _, b = Q.load_loose(test_path)
    target = form_dir(b, root)
    if target is None:
        return "no-drive", None
    return move_form(form_id, target, root or DR.find_drive(DR.settings()[0]), wait, home)


def move_form(form_id, target, drive_root, wait=DRIVE_WAIT, home=None):
    """Move the .gform file of a form into target; see file_form for the states."""
    if find_stub(form_id, [target]):
        return "in-place", target
    home = home or Path.home()
    # new forms land in the My Drive root, an ancestor of the Drive root; never look above the home folder;
    # a copy of a template lands next to the template
    places = [a for a in drive_root.parents if home in a.parents]
    fm, _ = DR.settings()
    if fm.get("templates_forms_dir"):
        places.append(drive_root / fm["templates_forms_dir"])
    deadline = time.time() + wait
    while True:
        stub = find_stub(form_id, places)
        if stub:
            target.mkdir(parents=True, exist_ok=True)
            dest = target / stub.name
            stub.rename(dest)
            return "moved", dest
        if time.time() >= deadline:
            return "not-found", target
        time.sleep(DRIVE_POLL)


def print_filed(state, path, test_path):
    if state in ("moved", "in-place"):
        print(f"Google Drive: {path}")
    elif state == "no-drive":
        print("Google Drive for Desktop not found (data/config/drive-copy.md): the form stays in the My Drive root")
    else:
        print(f"Google Drive: the form is not on this Mac yet; later: python3 scripts/gforms.py file {test_path}")


# ---------- standard names of forms made earlier ----------
def registry_tests(sem=None):
    """test.json of every form in the registry data/tests/<semester>.md (last column: the test folder, from the iCloud root;
    Q.find_folder: the folder of an individual test ends with the name of the student, the registry has a code)."""
    path = registry_path(L.pick_semester(sem))
    if not path.exists():
        sys.exit(f"No registry {path}")
    root = ST.find_root()
    return [str(Q.find_folder(root / r[-1]) / "test.json") for r in L.table_rows(path.read_text(encoding="utf-8")) if r and r[-1]]


def rename_plan(test_path, root=None):
    """Current and standard names of the form of a test: title (form.json) and file name on Google Drive
    (its Drive for Desktop file in the form folder, else form.json)."""
    folder = Path(test_path).parent
    if not (folder / FORM_FILE).exists():
        sys.exit(f"No form for this test yet: {folder / FORM_FILE}")
    info = json.loads((folder / FORM_FILE).read_text(encoding="utf-8"))
    test, b = Q.load_loose(test_path)   # a family test of a grade with no plan now: names from test.json
    new_title, new_file = form_names(test, b)
    target = form_dir(b, root)
    stub = find_stub(info["formId"], [target]) if target else None
    return {"test": str(test_path), "id": f"{b['grade']}/{b['id']}", "form_id": info["formId"],
            "title": info.get("title", ""), "new_title": new_title,
            # macOS gives file names decomposed (NFD): compare them composed, as the templates are
            "file": unicodedata.normalize("NFC", stub.stem) if stub else info.get("file_name"), "new_file": new_file, "stub": stub}


def rename(plan):
    """Give a form its standard title (Forms API) and file name (Drive API; a sign-in without the Drive
    permission, or a form it cannot rename: the Drive for Desktop file). form.json follows. Returns what changed."""
    changed = []
    if plan["title"] != plan["new_title"]:
        api("POST", f"{API}/{plan['form_id']}:batchUpdate",
            {"requests": [{"updateFormInfo": {"info": {"title": plan["new_title"]}, "updateMask": "title"}}]})
        changed.append("title")
    if plan["file"] != plan["new_file"]:
        try:
            if not has_scope(DRIVE_SCOPE):
                raise AuthError("The saved sign-in has no Drive permission (python3 scripts/gforms.py login)")
            api("PATCH", f"{DRIVE_API}/{plan['form_id']}?fields=name", {"name": plan["new_file"]})
        except AuthError:
            if not plan["stub"]:
                raise
            plan["stub"].rename(plan["stub"].with_name(plan["new_file"] + plan["stub"].suffix))
        changed.append("file")
    path = Path(plan["test"]).parent / FORM_FILE
    info = json.loads(path.read_text(encoding="utf-8"))
    if (info.get("title"), info.get("file_name")) != (plan["new_title"], plan["new_file"]):
        info.update(title=plan["new_title"], file_name=plan["new_file"])
        path.write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    return changed


def print_rename(plan):
    same = plan["title"] == plan["new_title"] and plan["file"] == plan["new_file"]
    print(f"{plan['id']}: {'standard' if same else 'to rename'}")
    for key, label in (("title", "title"), ("file", "file ")):
        new = plan["new_" + key]
        print(f"  {label}  {new}" if plan[key] == new else f"  {label}  {plan[key] or '?'}\n     -> {new}")


# ---------- descriptions, repair and status of forms made earlier ----------
def read_info(test_path):
    path = Path(test_path).parent / FORM_FILE
    if not path.exists():
        sys.exit(f"No form for this test yet: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def write_info(test_path, info):
    (Path(test_path).parent / FORM_FILE).write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")


def info_roles(info):
    """Roles of the first-section fields of a form, from its form.json (none recorded: the name only)."""
    return tuple(r for r in ROLES if r in (info.get("fields") or {})) or ("name",)


def describe_plan(test_path):
    """Current (live form) and standard description of the form of a test; its fields from the live form."""
    info = read_info(test_path)
    test, b = Q.load_loose(test_path)
    form = api("GET", f"{API}/{info['formId']}")
    roles = tuple(r for r in ROLES if r in field_ids(b, form)) or info_roles(info)
    return {"test": str(test_path), "id": f"{b['grade']}/{b['id']}", "form_id": info["formId"],
            "description": form.get("info", {}).get("description", ""), "new_description": form_description(test, b, roles)}


def describe(plan):
    """Give a form the description of its kind; form.json follows."""
    api("POST", f"{API}/{plan['form_id']}:batchUpdate",
        {"requests": [{"updateFormInfo": {"info": {"description": plan["new_description"]}, "updateMask": "description"}}]})
    info = read_info(plan["test"])
    info["description"] = plan["new_description"]
    write_info(plan["test"], info)


def repair(test_path):
    """form.json from the live form (GET only): field ids, question ids, number of items. Returns (changed keys, problems)."""
    info = read_info(test_path)
    test, b = Q.load_loose(test_path)
    form = api("GET", f"{API}/{info['formId']}")
    new = {"fields": field_ids(b, form), "questions": question_ids(test, form), "items": len(form.get("items", []))}
    changed = [k for k, v in new.items() if info.get(k) != v]
    info.update(new)
    write_info(test_path, info)
    problems = []
    if not new["fields"] and not test.get("student"):
        problems.append("no class or name field found in the first section")
    missing = missing_questions(test_path, test, new["questions"])
    if missing:
        problems.append(f"question(s) {', '.join(map(str, missing))} not found: the form differs from test.json")
    return changed, problems


def all_tests(sem=None):
    """test.json of every test of the semester: the lesson folders (lesson and unit tests), the family and
    individual tests and the registry rows."""
    sem = L.pick_semester(sem)
    root = ST.find_root()
    fm, _ = ST.storage()
    found = set()
    for key, depth in (("tests_dir", "grade-*/lesson-*/*/test.json"), ("family_tests_dir", "grade-*/test.json"),
                       ("individual_tests_dir", "grade-*/*/test.json")):
        if fm.get(key):   # the part of the path up to the grade folder: lessons/<semester>/base, family-tests/<semester>
            top = root / fm[key].split("/grade-")[0].format(semester=sem)
            found |= {str(p) for p in top.glob(depth)}
    path = registry_path(sem)
    if path.exists():
        found |= {p for p in registry_tests(sem) if Path(p).exists()}
    return sorted(found)


def lesson_days(test_path, b):
    """Dates and day folders of the lesson of a lesson or unit test (its folder: lesson-NN/<test>)."""
    lesson = int(Path(test_path).parent.parent.name.rsplit("-", 1)[-1])
    return lesson, P.paths(str(b["grade"]), lesson, b["semester"])["days"]


def lessons_passed(test_path):
    """True for a lesson or unit test whose lessons have all passed. A test.json still being written: False."""
    try:
        _, b = Q.load_loose(test_path)
        days = lesson_days(test_path, b)[1] if b["kind"] in TL.KINDS and not L.TRACK else []
    except (SystemExit, KeyError, ValueError):
        return False
    return bool(days) and all(e["date"] < date.today().isoformat() for e in days)


def test_status(test_path, root=None):
    """Problems of one test, each with the command that fixes it ([] when all is well); no Google sign-in."""
    folder = Path(test_path).parent
    quoted = f'"{test_path}"'
    run = f"python3 scripts/gforms.py {{}} {quoted}"
    if not (folder / FORM_FILE).exists():
        return [] if lessons_passed(test_path) else ["no form: " + run.format("create")]
    info = read_info(test_path)
    test, b = Q.load_loose(test_path)
    out = []
    path = registry_path(b["semester"])
    rows = L.table_rows(path.read_text(encoding="utf-8")) if path.exists() else []
    if not any(r and r[0] == f"{b['grade']}/{b['id']}" for r in rows):
        out.append(f"no row in {path.name}" + ("" if b.get("classes") else " (no plan for this grade: classes unknown)"))
    title, file_name = form_names(test, b)
    if (info.get("title"), info.get("file_name")) != (title, file_name):
        out.append("names not standard: " + run.format("rename") + " --yes")
    if not info.get("closed") and info.get("description") != form_description(test, b, info_roles(info)):
        out.append("description not standard or not known: " + run.format("describe") + " --yes")
    if (info.get("settings") or {}).get("state") != "applied":
        out.append(f"settings {(info.get('settings') or {}).get('state', 'unknown')}: " + run.format("settings"))
    if (not info.get("fields") and not test.get("student")) or missing_questions(test_path, test, info.get("questions") or {}):
        out.append("field or question ids missing in form.json: " + run.format("repair"))
    target = form_dir(b, root)
    if target is not None and not find_stub(info["formId"], [target]):
        out.append("not filed on Google Drive: " + run.format("file"))
    fm, _ = ST.storage()
    if fm.get("test_key_file") and not (folder / fm["test_key_file"]).exists():
        out.append(f"no {fm['test_key_file']}: python3 scripts/quiz.py key {quoted}")
    if b["kind"] in TL.NOTE_KINDS:
        st = TL.note_state(test_path)
        if st != "current":
            out.append(f"note {st}: python3 scripts/test_links.py test {quoted}" + (" --replace" if st == "outdated" else ""))
    elif b["kind"] in TL.KINDS and not L.TRACK:
        lesson, days = lesson_days(test_path, b)
        for e in days:
            if e["date"] < date.today().isoformat():
                continue   # a past lesson: its day folder is history
            st = TL.state(e)
            if st in ("missing", "outdated"):
                out.append(f"{e['date']} {Path(e['dir']).name}: tests document {st}: python3 scripts/test_links.py lesson "
                           f"{b['grade']} {lesson}" + (" --replace" if st == "outdated" else ""))
    return out


def status(sem=None):
    """[(test.json, id, problems)] of every test of the semester; id: the test folder without the semester
    (lessons/grade-05/lesson-10/test-unit-2, family-tests/grade-04)."""
    out, root = [], ST.find_root()
    for path in all_tests(sem):
        parts = Path(path).parent.relative_to(root).parts
        tid = "/".join(x for i, x in enumerate(parts) if i != 1 and x != "base")
        out.append((path, tid, test_status(path)))
    return out


def fetch_responses(form_id):
    items, token = [], None
    while True:
        page = api("GET", f"{API}/{form_id}/responses" + (f"?pageToken={token}" if token else ""))
        items += page.get("responses", [])
        token = page.get("nextPageToken")
        if not token:
            return items


def publish_state(form_id):
    """(published, accepting) of the live form; the API leaves out fields that are false."""
    state = api("GET", f"{API}/{form_id}").get("publishSettings")
    if state is None:
        raise AuthError(f"The form {form_id} has no publish settings (an old form): close or open it by hand, "
                        f"https://docs.google.com/forms/d/{form_id}/edit -> Responses")
    state = state.get("publishState", {})
    return bool(state.get("isPublished")), bool(state.get("isAcceptingResponses"))


def set_accepting(test_path, accepting):
    """Close (accepting False) or reopen the form of a test; the live form is checked, form.json follows ("closed": date).
    Returns (changed, number of responses not in responses.json yet). The responses are read after closing, so one
    sent at the last moment is counted."""
    info = read_info(test_path)
    form_id = info["formId"]
    published, now = publish_state(form_id)
    changed = now != accepting
    if changed and (accepting or published):   # an unpublished form is closed already: never publish it to close it
        publish(form_id, accepting)
        if publish_state(form_id)[1] != accepting:
            raise AuthError(f"Google did not {'reopen' if accepting else 'close'} the form: https://docs.google.com/forms/d/{form_id}/edit")
    if accepting:
        info.pop("closed", None)
    elif changed or not info.get("closed"):
        info["closed"] = date.today().isoformat()
    write_info(test_path, info)
    path = Path(test_path).parent / RESPONSES_FILE
    saved = json.loads(path.read_text(encoding="utf-8")).get("responses", []) if path.exists() else []
    known = {(r.get("responseId"), r.get("lastSubmittedTime")) for r in saved}
    return changed, sum((r.get("responseId"), r.get("lastSubmittedTime")) not in known for r in fetch_responses(form_id))


def state_note(test_path):
    """' (closed 2026-12-18)' for a test closed by `close`, a note for one that never got a form in time, else ''."""
    path = Path(test_path).parent / FORM_FILE
    if not path.exists():
        return " (no form, its lessons have passed)" if lessons_passed(test_path) else ""
    day = json.loads(path.read_text(encoding="utf-8")).get("closed")
    return f" (closed {day})" if day else ""


def responses(test_path):
    folder = Path(test_path).parent
    if not (folder / FORM_FILE).exists():
        sys.exit("No form for this test yet: gforms.py create")
    info = json.loads((folder / FORM_FILE).read_text(encoding="utf-8"))
    items = fetch_responses(info["formId"])
    out = folder / RESPONSES_FILE
    before = len(json.loads(out.read_text(encoding="utf-8")).get("responses", [])) if out.exists() else 0
    out.write_text(json.dumps({"formId": info["formId"], "fetched": date.today().isoformat(), "responses": items}, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    if items:
        _, b = Q.load_loose(test_path)
        set_registry_state(b, "state_collected", forward_only=len(items) <= before)   # new answers: to be graded again
    return out, len(items)


def mac_command(args):
    """The same gforms.py command for the Terminal on the teacher's Mac; the test path relative to the iCloud root."""
    test = args[1]
    try:
        rel = Path(test).resolve().relative_to(ST.find_root().resolve()).as_posix()
        test = f'"$(python3 scripts/profiles.py root)/{rel}"'
    except (AttributeError, OSError, ValueError):
        test = f'"{test}"'
    return " ".join([f"cd {MAC_REPO} && python3 scripts/gforms.py", args[0], test] + args[2:])


def no_sign_in_hint(args):
    return ("Google sign-in is only on the teacher's Mac (~/.config/ai-teaching-assistant/google). "
            "In Cowork or on another computer, run in the Terminal on the Mac:\n  " + mac_command(args))


def main():
    args = sys.argv[1:]
    try:
        if args == ["login"]:
            login()
        elif len(args) in (2, 3) and args[0] == "create" and args[2:] in ([], ["--replace"]):
            info = create(args[1], replace=args[2:] == ["--replace"])
            print(f"Form: {info['editUri']}\nFor students: {info['responderUri']}\nItems: {info['items']}")
            print_settings(info["settings"], args[1])
            print_color(info["color"])
            if info.get("replaces"):
                print(f"Old form to trash in Google Drive: {info['replaces']}")
            print_filed(*file_form(args[1]), args[1])
            for line in TL.after_create(args[1], replace=args[2:] == ["--replace"]):
                print(f"Tests document: {line}")
            for line in TL.drive_lines(args[1]):
                print(line)
        elif len(args) == 2 and args[0] == "file":
            print_filed(*file_form(args[1]), args[1])
        elif len(args) == 2 and args[0] == "settings":
            print_settings(settings(args[1]), args[1])
        elif len(args) == 2 and args[0] == "apps-script":
            print(f"Saved to {remember_deployment(args[1])}; sign in again for the new permission: python3 scripts/gforms.py login")
        elif len(args) == 2 and args[0] == "template":
            form_id, k, filed = make_template(args[1])
            print(f"Template of '{args[1]}': https://docs.google.com/forms/d/{form_id}/edit (id saved to data/config/test-kinds.md)\n"
                  f"Set its colour by hand: Customize theme (palette) -> colour {k['color']} ({k['color_name']}), "
                  f"background: the lightest shade; leave the form empty")
            state, path = filed
            print(f"Google Drive: {path}" if state in ("moved", "in-place") else
                  "Google Drive: the template is not filed (templates_forms_dir of drive-copy.md); it stays in the My Drive root")
        elif args == ["templates"]:
            for t in templates():
                print(f"{t['kind']:<11} {t['color']} {t['color_name']:<14} {t['template'] or '-':<46} {t['state']}")
        elif args and args[0] == "rename":
            rest, sem = [a for a in args[1:] if a != "--yes"], None
            if "--semester" in rest:
                i = rest.index("--semester")
                if i + 1 == len(rest):
                    sys.exit(__doc__)
                sem, rest = rest[i + 1], rest[:i] + rest[i + 2:]
            plans = [rename_plan(p) for p in (rest or registry_tests(sem))]
            todo = [pl for pl in plans if (pl["title"], pl["file"]) != (pl["new_title"], pl["new_file"])]
            for pl in plans:
                print_rename(pl)
            if "--yes" not in args:
                print(f"{len(todo)} form(s) to rename; apply: the same command with --yes" if todo else "All names are standard")
            for pl in todo if "--yes" in args else []:
                print(f"{pl['id']}: renamed {', '.join(rename(pl))}")
        elif args and args[0] == "describe":
            rest, sem = [a for a in args[1:] if a != "--yes"], None
            if "--semester" in rest:
                i = rest.index("--semester")
                if i + 1 == len(rest):
                    sys.exit(__doc__)
                sem, rest = rest[i + 1], rest[:i] + rest[i + 2:]
            paths = rest or [p for p in all_tests(sem) if (Path(p).parent / FORM_FILE).exists()]
            plans = [describe_plan(p) for p in paths]
            todo = [pl for pl in plans if pl["description"] != pl["new_description"]]
            for pl in plans:
                print(f"{pl['id']}: {'to describe' if pl in todo else 'standard'}")
            if "--yes" not in args:
                print(f"{len(todo)} form(s) to describe; apply: the same command with --yes" if todo else "All descriptions are standard")
            for pl in todo if "--yes" in args else []:
                describe(pl)
                print(f"{pl['id']}: description set")
        elif len(args) == 2 and args[0] == "repair":
            changed, problems = repair(args[1])
            print(f"form.json: {', '.join(changed) or 'nothing'} updated")
            for p in problems:
                print("  " + p)
        elif args[:1] == ["status"] and len(args) in (1, 3) and args[1:2] in ([], ["--semester"]):
            rows = status(args[2] if len(args) == 3 else None)
            for path, tid, problems in rows:
                print(f"{tid}{state_note(path)}: {'ok' if not problems else ''}")
                for p in problems:
                    print("  " + p)
            bad = sum(bool(p) for _, _, p in rows)
            print(f"{len(rows)} test(s), {bad} with problems" if rows else "No tests in this semester")
        elif len(args) == 2 and args[0] == "responses":
            out, n = responses(args[1])
            print(f"{n} response(s) -> {out}")
        elif len(args) == 2 and args[0] in ("close", "reopen"):
            changed, new = set_accepting(args[1], args[0] == "reopen")
            state = "open: accepts responses" if args[0] == "reopen" else "closed: accepts no responses"
            print(f"Form {'' if changed else 'already '}{state}")
            print(f"{new} response(s) not downloaded yet: python3 scripts/gforms.py responses \"{args[1]}\"" if new
                  else "No new responses: all are in responses.json")
        else:
            sys.exit(__doc__)
    except NoSignIn as e:
        sys.exit(f"{e}\n{no_sign_in_hint(args)}" if len(args) >= 2 and args[0] in ("create", "responses", "settings", "repair", "close", "reopen")
                 else str(e))
    except NoScript as e:
        sys.exit(f"{e}: docs/SETUP.md, Google Forms (Apps Script step), then  python3 scripts/gforms.py apps-script <deployment id>")
    except AuthError as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
