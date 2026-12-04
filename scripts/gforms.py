#!/usr/bin/env python3
"""Google Forms quizzes from test.json: sign in, create and publish, fetch responses.

Usage:
  python3 scripts/gforms.py login                 # once; again when Google asks (Testing apps: every 7 days)
  python3 scripts/gforms.py create <test.json> [--replace]
      quiz form: name field (one line) alone in the first section, unnumbered questions, open answers in a multi-line field,
      points, correct answers, shuffled options, sections; form settings through Apps Script (below); published;
      form.json next to test.json (with the ids of the first-section fields); row in data/tests/<semester>.md.
      A family test (quiz.py brief <grade> family): title and description from data/config/family-test.md,
      class and name fields in the first section, a section per plan unit with its topics as the section description.
      --replace: a new form for a test that already has one; form.json and the registry row are rewritten,
      the old form id is printed (trash it in Google Drive: the script has no Drive access)
      then the form is filed on Google Drive (as `file` below)
  python3 scripts/gforms.py file <test.json>     # move the form into forms_dir of data/config/drive-copy.md
      (forms/<semester>/grade-NN/ in the Drive root; a track: forms/<semester>/<track>/grade-NN/; a family test:
      family_forms_dir, forms/<semester>/family/grade-NN/). The Forms API has no folder parameter: every new form
      lands in the My Drive root. The move goes through the Google Drive for Desktop folder: the script waits
      for the form's .gform file (matched by form id) next to the Drive root and moves it; nothing else is touched.
  python3 scripts/gforms.py responses <test.json> # responses -> responses.json next to test.json (iCloud only);
                                                  # registry state -> collected; grading: scripts/test_grading.py
  python3 scripts/gforms.py settings <test.json>  # form settings for a form made earlier (or when create could not set them);
      an older form whose name field shares the first section with questions gets a section break after it first
  python3 scripts/gforms.py apps-script <deployment id>   # once per Mac: remember the Apps Script deployment

Form settings the Forms API lacks (shuffle question order, no editing after submit, no link to answer again,
no one-response limit) go through the Apps Script API, which also checks that no e-mail is collected, so pupils
never need a Google account: scripts/apps_script/form_settings.gs runs in the teacher's own Apps Script project
(same Google Cloud project, deployed as an API executable); its deployment id is in apps_script.json below.
Shuffling works within a section, so the name field always sits alone in the first section.
Without apps_script.json the form is still made; the settings are then set by hand (Settings -> Presentation).

Standard library only. OAuth 2.0 for installed apps (loopback redirect, PKCE, state).
Secrets live outside the repository and iCloud, readable only by the user:
  ~/.config/ai-teaching-assistant/google/credentials.json  (OAuth client, "Desktop app")
  ~/.config/ai-teaching-assistant/google/token.json        (refresh token)
  ~/.config/ai-teaching-assistant/google/apps_script.json  (Apps Script deployment id; not a secret, kept with the sign-in)
Scopes: create/edit forms (Forms API and FormApp in Apps Script), read responses. Nothing else in the Google account is touched.
The sign-in exists only on the teacher's Mac. Without it (Cowork, another computer) `create` and `responses`
print the same command for the Terminal on the Mac, with the test path relative to the iCloud root.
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
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from datetime import date
from pathlib import Path

import drive_sync as DS
import lessons as L
import profiles as P
import quiz as Q

CONFIG = Path.home() / ".config/ai-teaching-assistant/google"
CREDENTIALS = CONFIG / "credentials.json"
TOKEN = CONFIG / "token.json"
APPS_SCRIPT = CONFIG / "apps_script.json"
SCRIPT_SCOPE = "https://www.googleapis.com/auth/forms"   # FormApp in Apps Script; the Forms API itself does not accept it
SCOPES = ["https://www.googleapis.com/auth/forms.body", "https://www.googleapis.com/auth/forms.responses.readonly", SCRIPT_SCOPE]
API = "https://forms.googleapis.com/v1/forms"
SCRIPT_API = "https://script.googleapis.com/v1/scripts"
SCRIPT_SOURCE = Path(__file__).resolve().parent / "apps_script" / "form_settings.gs"
WANTED_SETTINGS = {"shuffleQuestions": True, "allowResponseEdits": False, "respondAgainLink": False,
                   "collectsEmail": False, "limitOneResponse": False}   # the last two: no Google sign-in for pupils
REGISTRY = L.TESTS   # data/tests, or data/tracks/<track>/tests with ATA_TRACK
FORM_FILE = "form.json"
FIGURE_SPACE = "\u2007"   # leading spaces of code lines in a question: kept by Forms and wide enough to show
RESPONSES_FILE = "responses.json"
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
        name = "Apps Script API" if url.startswith(SCRIPT_API) else "Forms API"
        raise AuthError(f"{name} {method} {url.split('?')[0]} failed ({e.code}): {e.read().decode('utf-8', 'replace')[:400]}")


# ---------- form ----------
def form_requests(test, b):
    """batchUpdate requests that turn an empty form into the quiz of test.json."""
    t = Q.labels()
    # quiz; no e-mail asked, whatever the account default for new forms is (Apps Script checks it again)
    reqs = [{"updateSettings": {"settings": {"quizSettings": {"isQuiz": True}, "emailCollectionType": "DO_NOT_COLLECT"},
                                "updateMask": "quizSettings.isQuiz,emailCollectionType"}}]
    family = b["kind"] == Q.FAMILY
    if family:   # the form description: how to answer and how points become a grade
        reqs.append({"updateFormInfo": {"info": {"description": family_description(test, b)}, "updateMask": "description"}})
    items = [{"title": title, "questionItem": {"question": {"required": True, "textQuestion": {"paragraph": False}}}}
             for title in field_titles(b)]
    for i, s in enumerate(test["sections"]):
        if i == 0 or s.get("title"):   # the fields alone in the first section: questions are shuffled within a section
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


def field_titles(b):
    """Titles of the fields of the first section: the name; a family test asks the class first."""
    t = Q.labels()
    name = t.get("form_name_question", "Name")
    return [t.get("form_class_question", "Class"), name] if b["kind"] == Q.FAMILY else [name]


def family_description(test, b):
    """Form description of a family test: the template of family-test.md with the numbers of this test."""
    qs = Q.questions(test)
    return Q.family_config()["description"].format(
        sections=len(test["sections"]), options=b["params"]["choice_options"],
        max_points=sum(q["points"] for q in qs), scale_max=b["scale_max"])


def form_title(test, b):
    if b["kind"] == Q.FAMILY:
        return b["title"]
    t = Q.labels()
    kind = t.get(f"kind_{b['kind']}", b["kind"])
    return f"{test['title']} ({b['grade']} {t.get('grade_word', '')}, {kind.lower()})".replace("  ", " ")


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
           f"{form['formId']} | {form['responderUri']} | {fm.get('state_created', 'created')} | {Path(b['dir']).relative_to(P.find_root())} |")
    key = f"| {b['grade']}/{b['id']} |"
    lines = path.read_text(encoding="utf-8").rstrip("\n").split("\n")
    old = [i for i, line in enumerate(lines) if line.startswith(key)]
    if old:
        lines[old[0]] = row
    else:
        lines.append(row)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return row


def set_registry_state(b, state_key):
    """Set the state of the test row in the registry (state names from its front matter)."""
    path = registry_path(b["semester"])
    if not path.exists():
        return False
    fm = L.frontmatter(path.read_text(encoding="utf-8"))
    key = f"| {b['grade']}/{b['id']} |"
    lines = path.read_text(encoding="utf-8").split("\n")
    for i, line in enumerate(lines):
        if line.startswith(key):
            cells = line.split("|")
            cells[-3] = f" {fm.get(state_key, state_key)} "   # state is the column before the test folder
            lines[i] = "|".join(cells)
            path.write_text("\n".join(lines), encoding="utf-8")
            return True
    return False


def field_ids(b, form):
    """Ids of the first-section fields by role: {"name": id} and, in a family test, "class"."""
    roles = dict(zip(field_titles(b), ["class", "name"] if b["kind"] == Q.FAMILY else ["name"]))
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
    title = form_title(test, b)
    created = api("POST", API, {"info": {"title": title, "documentTitle": title}})
    form_id = created["formId"]
    try:
        api("POST", f"{API}/{form_id}:batchUpdate", {"requests": form_requests(test, b)})
        form_settings = apply_settings(form_id)   # before publishing: pupils never see the form without them
        api("POST", f"{API}/{form_id}:setPublishSettings",
            {"publishSettings": {"publishState": {"isPublished": True, "isAcceptingResponses": True}}, "updateMask": "publishState"})
        form = api("GET", f"{API}/{form_id}")
    except AuthError as e:   # the form exists but is not finished: no form.json, so name it for the Trash
        raise AuthError(f"{e}\nThe form {form_id} was created but not finished and is not saved for this test: "
                        f"trash it in Google Drive (https://docs.google.com/forms/d/{form_id}/edit), then run create again") from None
    info = {"formId": form_id, "responderUri": form.get("responderUri"), "editUri": f"https://docs.google.com/forms/d/{form_id}/edit",
            "title": title, "created": date.today().isoformat(), "items": len(form.get("items", [])),
            "questions": question_ids(test, form), "fields": field_ids(b, form), "settings": form_settings}
    if old:
        info["replaces"] = old
    (folder / FORM_FILE).write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    add_registry_row(b, test, info)
    return info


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
    try:
        return SCRIPT_SCOPE in json.loads(TOKEN.read_text(encoding="utf-8")).get("scope", "").split()
    except (OSError, ValueError):
        return False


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
    titles = field_titles(b) if b else [Q.labels().get("form_name_question", "Name")]
    k = len(titles)
    if len(items) <= k or "pageBreakItem" in items[k]:
        return False
    if [i.get("title") for i in items[:k]] != titles:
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
    added = ensure_name_section(info["formId"], b, section_title(test, test["sections"][0]))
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
    fm, _ = DS.settings()
    root = root or DS.find_drive(fm)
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
    _, b, _ = Q.load(test_path)
    target = form_dir(b, root)
    if target is None:
        return "no-drive", None
    if find_stub(form_id, [target]):
        return "in-place", target
    home = home or Path.home()
    drive_root = root or DS.find_drive(DS.settings()[0])
    # new forms land in the My Drive root, an ancestor of the Drive root; never look above the home folder
    places = [a for a in drive_root.parents if home in a.parents]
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


def responses(test_path):
    folder = Path(test_path).parent
    if not (folder / FORM_FILE).exists():
        sys.exit("No form for this test yet: gforms.py create")
    info = json.loads((folder / FORM_FILE).read_text(encoding="utf-8"))
    items, token = [], None
    while True:
        page = api("GET", f"{API}/{info['formId']}/responses" + (f"?pageToken={token}" if token else ""))
        items += page.get("responses", [])
        token = page.get("nextPageToken")
        if not token:
            break
    out = folder / RESPONSES_FILE
    out.write_text(json.dumps({"formId": info["formId"], "fetched": date.today().isoformat(), "responses": items}, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    if items:
        _, b, _ = Q.load(test_path)
        set_registry_state(b, "state_collected")
    return out, len(items)


def mac_command(args):
    """The same gforms.py command for the Terminal on the teacher's Mac; the test path relative to the iCloud root."""
    test = args[1]
    try:
        rel = Path(test).resolve().relative_to(P.find_root().resolve()).as_posix()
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
            print(f"Form: {info['editUri']}\nFor pupils: {info['responderUri']}\nItems: {info['items']}")
            print_settings(info["settings"], args[1])
            if info.get("replaces"):
                print(f"Old form to trash in Google Drive: {info['replaces']}")
            print_filed(*file_form(args[1]), args[1])
        elif len(args) == 2 and args[0] == "file":
            print_filed(*file_form(args[1]), args[1])
        elif len(args) == 2 and args[0] == "settings":
            print_settings(settings(args[1]), args[1])
        elif len(args) == 2 and args[0] == "apps-script":
            print(f"Saved to {remember_deployment(args[1])}; sign in again for the new permission: python3 scripts/gforms.py login")
        elif len(args) == 2 and args[0] == "responses":
            out, n = responses(args[1])
            print(f"{n} response(s) -> {out}")
        else:
            sys.exit(__doc__)
    except NoSignIn as e:
        sys.exit(f"{e}\n{no_sign_in_hint(args)}" if len(args) >= 2 and args[0] in ("create", "responses", "settings") else str(e))
    except NoScript as e:
        sys.exit(f"{e}: docs/SETUP.md, Google Forms (Apps Script step), then  python3 scripts/gforms.py apps-script <deployment id>")
    except AuthError as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
