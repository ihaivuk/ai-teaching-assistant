#!/usr/bin/env python3
"""Check that this Mac can run the project: tools, packages, folders, hook, plugin.

Usage:
  python3 scripts/check_env.py          # exit code 1 if something required is missing

Groups (what needs them):
  core       every skill: Python 3.9+, git, the data repository in data/ (private, with a remote), valid data,
             the iCloud root folder
  materials  lesson files (slides, cards, documents): Node.js and its global packages (package.json)
  render     checking files as PDF/images: LibreOffice, poppler
  xlsx       .xlsx files: the openpyxl package of requirements.txt (test results, plan export, journal fill and check,
             Mriia backups, student lists)
  repo       working on the repositories: pre-commit and pre-push hooks of the code, pre-commit hook of data/, plugin checks
  backup     dated copies of the iCloud folders outside iCloud (scripts/backup_lessons.py), a copy outside this Mac (Time Machine)
  drive      copies of lesson packs on Google Drive (scripts/drive_sync.py): Google Drive for Desktop
  forms      Google Forms (scripts/gforms.py): OAuth client, sign-in and Apps Script deployment in ~/.config/ai-teaching-assistant/google
  access     Claude Code may open the iCloud and Google Drive folders without asking
             (permissions.additionalDirectories in .claude/settings.local.json)
  account    the plugin synced from the claude.ai account vs the repository

FAIL - required for the group 'core'; WARN - a feature will not work or needs a look.
The software the project depends on (also what is not checked here: services, connectors, apps) is REQUIREMENTS.md.
Standard library only.
"""
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_plugin  # noqa: E402
import lessons as L  # noqa: E402
from lib import drive as DR
from lib import storage as ST

MIN_PYTHON = (3, 9)
EXTRA_DIRS = ["/opt/homebrew/bin", "/usr/local/bin"]
SOFFICE_MAC = "/Applications/LibreOffice.app/Contents/MacOS/soffice"
# Node packages and their versions: package.json (installed globally); Python packages: requirements.txt
NODE_DEPENDENCIES = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["dependencies"]
NODE_PACKAGES = sorted(NODE_DEPENDENCIES)
POPPLER = [("pdfinfo", "page counts"), ("pdftoppm", "page images"), ("pdfunite", "print files 00_*.pdf")]
HOOK = ROOT / ".git/hooks/pre-commit"
PUSH_HOOK, PUSH_HOOK_SOURCE = ROOT / ".git/hooks/pre-push", ROOT / "scripts/pre-push"
HOOK_SOURCE = ROOT / "scripts/pre-commit"
DATA_HOOK_SOURCE = ROOT / "scripts/pre-commit-data"
DATA_CLONE = "git clone <URL of the private data repository> data   (docs/SETUP.md, setup on a new computer)"
SYNCED = Path.home() / ".claude/plugins/synced"
SYNCED_SKILLS = Path.home() / ".claude/skills/synced"
CLAUDE_SETTINGS = [ROOT / ".claude/settings.local.json", ROOT / ".claude/settings.json", Path.home() / ".claude/settings.json"]
LOCAL_SETTINGS = CLAUDE_SETTINGS[0]

rows = []


def add(group, name, status, detail="", hint=""):
    rows.append({"group": group, "name": name, "status": status, "detail": detail, "hint": hint})


def find_tool(name, extra=()):
    """(path, in PATH?) of a command, also looking in Homebrew folders; (None, False) if absent."""
    hit = shutil.which(name)
    if hit:
        return hit, True
    for d in list(EXTRA_DIRS) + list(extra):
        p = Path(d) / name if Path(d).is_dir() else Path(d)
        if p.is_file() and os.access(p, os.X_OK):
            return str(p), False
    return None, False


def run(cmd, env=None):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=60, env=env)
        return r.returncode, (r.stdout + r.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, str(e)


def tool(group, name, needed_for, hint, extra=(), required=False):
    path, in_path = find_tool(name, extra)
    if path is None:
        add(group, name, "FAIL" if required else "WARN", f"not found; needed for {needed_for}", hint)
    elif not in_path:
        add(group, name, "OK", f"{path} (not in PATH, skills look there)")
    else:
        add(group, name, "OK", path)
    return path


def check_data(data=None):
    """The teacher's data: a separate private git repository cloned into data/ (or ATA_DATA)."""
    data = Path(data or L.DATA)
    if not (data / "config/teacher.yaml").exists():
        add("core", "data repository", "FAIL", f"no data in {data}", DATA_CLONE)
        return
    if not (data / ".git").exists():
        add("core", "data repository", "WARN", f"{data} is not a git repository: no history of data changes",
            "clone the data repository instead of a plain folder: " + DATA_CLONE)
        return
    code, out = run(["git", "-C", str(data), "remote", "get-url", "origin"])
    if code != 0 or not out.strip():
        add("core", "data repository", "WARN", "no remote 'origin': the data has no copy outside this Mac",
            "git -C data remote add origin <URL of the private data repository>")
        return
    add("core", "data repository", "OK", out.strip().splitlines()[0])


def check_core():
    version = sys.version_info[:3]
    ok = version[:2] >= MIN_PYTHON
    add("core", "python", "OK" if ok else "FAIL", f"{'.'.join(map(str, version))} at {sys.executable}",
        "" if ok else "install Python 3.9 or newer (xcode-select --install gives 3.9)")
    tool("core", "git", "the data commit in logs and pack.md", "xcode-select --install", required=True)
    code, out = run([sys.executable, str(ROOT / "scripts/validate.py")])
    summary = out.splitlines()[-1] if out else ""
    add("core", "data (validate.py)", "OK" if code == 0 else "FAIL", summary, "" if code == 0 else "run scripts/validate.py and fix the errors")
    fm, _ = ST.storage()
    root = ST.find_root(fm)
    if root is None:
        add("core", "iCloud root", "FAIL", "not found: " + ", ".join(fm["root_candidates"]),
            "turn on iCloud Drive and let Teaching/ai-teaching-assistant-files download; in Cowork add the folder")
        return
    add("core", "iCloud root", "OK", str(root))
    for sub in (fm.get("materials_dir", "materials"), fm["base_dir"].split("/")[0], fm.get("logs_dir", "logs")):
        p = root / sub
        add("core", f"  {sub}/", "OK" if p.is_dir() else "WARN", "" if p.is_dir() else "missing",
            "" if p.is_dir() else "wait for iCloud to download it, or create it")
    template = root / fm.get("lesson_plan_template", "")
    add("core", "  lesson plan template", "OK" if template.is_file() else "WARN", fm.get("lesson_plan_template", ""),
        "" if template.is_file() else "needed by lesson-notes; check iCloud materials/templates")


def check_materials():
    node = tool("materials", "node", "presentations, cards and documents", "brew install node")
    if not node:
        return
    npm = str(Path(node).with_name("npm"))
    code, out = run([npm, "root", "-g"])
    if code != 0:
        add("materials", "npm root -g", "WARN", out[:80], "reinstall Node.js")
        return
    env = dict(os.environ, NODE_PATH=out, PATH=str(Path(node).parent) + os.pathsep + os.environ.get("PATH", ""))
    missing = []
    for pkg in NODE_PACKAGES:
        code, _ = run([node, "-e", f"require('{pkg}')"], env=env)
        if code != 0:
            missing.append(pkg)
    add("materials", "node packages", "WARN" if missing else "OK",
        ("cannot load: " + ", ".join(missing)) if missing else ", ".join(NODE_PACKAGES) + f" in {out}",
        ("npm install -g " + " ".join(f"{p}@{NODE_DEPENDENCIES[p]}" for p in missing)) if missing else "")


def check_render():
    tool("render", "soffice", "PDF previews and page counts", "brew install --cask libreoffice", extra=[SOFFICE_MAC])
    for name, use in POPPLER:
        tool("render", name, use, "brew install poppler")


def check_xlsx():
    try:
        import openpyxl  # noqa: F401
        add("xlsx", "openpyxl", "OK", f"{openpyxl.__version__} for {sys.executable}")
    except ImportError:
        add("xlsx", "openpyxl", "WARN", f"not installed for {sys.executable}; needed for test results, plan export, "
            "journal fill and check, Mriia backups, student lists", f"{sys.executable} -m pip install --user -r {ROOT / 'requirements.txt'}")


def check_forms(config=None):
    """Google Forms: the OAuth client and a saved sign-in (whether it still works shows on first use)."""
    import gforms as G
    config = config or G.CONFIG
    creds, token = config / "credentials.json", config / "token.json"
    add("forms", "OAuth client", "OK" if creds.is_file() else "WARN", str(creds) if creds.is_file() else f"not found: {creds}",
        "" if creds.is_file() else "copy credentials.json from another Mac (never through the repository or iCloud)")
    add("forms", "sign-in", "OK" if token.is_file() else "WARN", str(token) if token.is_file() else "not signed in",
        "" if token.is_file() else "python3 scripts/gforms.py login")
    script = config / G.APPS_SCRIPT.name
    add("forms", "Apps Script (form settings)", "OK" if script.is_file() else "WARN",
        str(script) if script.is_file() else "no deployment: shuffling and no-edit settings are set by hand in each form",
        "" if script.is_file() else "docs/SETUP.md, Google Forms (Apps Script step); or copy apps_script.json from another Mac")
    if token.is_file() and script.is_file():
        try:
            scopes = json.loads(token.read_text(encoding="utf-8")).get("scope", "").split()
        except ValueError:
            scopes = []
        ok = G.SCRIPT_SCOPE in scopes
        add("forms", "form settings permission", "OK" if ok else "WARN", "in the sign-in" if ok else "the sign-in predates Apps Script",
            "" if ok else "python3 scripts/gforms.py login")
    if token.is_file():
        try:
            scopes = json.loads(token.read_text(encoding="utf-8")).get("scope", "").split()
        except ValueError:
            scopes = []
        ok = G.DRIVE_SCOPE in scopes
        add("forms", "form colour permission", "OK" if ok else "WARN",
            "in the sign-in" if ok else "the sign-in predates the form templates: forms get no colour of their kind",
            "" if ok else "python3 scripts/gforms.py login (Drive API enabled in the Cloud project: docs/SETUP.md, Google Forms)")


def check_repo():
    for name, hook, source in (("pre-commit", HOOK, HOOK_SOURCE), ("pre-push", PUSH_HOOK, PUSH_HOOK_SOURCE)):
        problem = ("not installed" if not hook.exists() else f"differs from scripts/{name}" if hook.read_bytes() != source.read_bytes()
                   else "" if os.access(hook, os.X_OK) else "not executable: git skips it")
        add("repo", f"{name} hook", "WARN" if problem else "OK", problem or f"same as scripts/{name}",
            f"cp scripts/{name} .git/hooks/{name} && chmod +x .git/hooks/{name}" if problem else "")
    data_hook = L.DATA / ".git/hooks/pre-commit"
    hint = "cp scripts/pre-commit-data data/.git/hooks/pre-commit && chmod +x data/.git/hooks/pre-commit"
    if (L.DATA / ".git").is_dir():
        same = data_hook.exists() and data_hook.read_bytes() == DATA_HOOK_SOURCE.read_bytes()
        add("repo", "data pre-commit hook", "OK" if same else "WARN",
            "same as scripts/pre-commit-data" if same else ("differs from scripts/pre-commit-data" if data_hook.exists() else "not installed"),
            "" if same else hint)
    manifest, skills, problems = build_plugin.check()
    add("repo", "plugin checks", "WARN" if problems else "OK",
        "; ".join(problems) if problems else f"{manifest['name']} {manifest['version']}, {len(skills)} skills",
        "run scripts/build_plugin.py --check" if problems else "")


def synced_plugin(name, synced=None):
    """Synced copy of the plugin from the account, or None.

    Each upload of the plugin syncs into a folder of its own: <name>, then <name>~g2, <name>~g3 ...;
    the folders left from earlier uploads are listed in staleDirs of manifest.json and are never the copy."""
    synced = synced or SYNCED
    found = []
    for account in sorted(synced.iterdir()) if synced.is_dir() else []:
        try:
            stale = set(json.loads((account / "manifest.json").read_text(encoding="utf-8")).get("staleDirs", []))
        except (OSError, ValueError):
            stale = set()
        for d in account.glob(f"{name}*"):
            m = re.fullmatch(re.escape(name) + r"(?:~g(\d+))?", d.name)
            if m and d.name not in stale and (d / ".claude-plugin/plugin.json").is_file():
                found.append((int(m[1] or 1), d))
    return max(found)[1] if found else None


def check_backup():
    import backup_lessons as B
    import datetime as dt
    try:
        _, sets, target, _ = B.settings()
    except SystemExit:
        return
    for name in sets:
        newest = B.copies(target, name)
        if not newest:
            add("backup", f"{name} backup", "WARN", f"no copies in {target}", "python3 scripts/backup_lessons.py")
            continue
        age = (dt.datetime.now() - dt.datetime.fromtimestamp(newest[-1].stat().st_mtime)).days
        add("backup", f"{name} backup", "OK" if age <= 7 else "WARN", f"{len(newest)} copies, newest {age} day(s) old: {newest[-1].name}",
            "" if age <= 7 else "python3 scripts/backup_lessons.py")


def check_outside_copy(info=None):
    """The copies of backup_dir lie on this Mac only: Time Machine on another disk keeps them (macOS)."""
    if info is None:
        if platform.system() != "Darwin":
            return
        info = run(["tmutil", "destinationinfo"])[1]
    names = re.findall(r"^Name\s*:\s*(.+?)\s*$", info, re.M)
    if names:
        add("backup", "copy outside this Mac", "OK", f"Time Machine is set up: {', '.join(names)} (the last backup: System Settings)")
    else:
        add("backup", "copy outside this Mac", "WARN", "no Time Machine disk: the archives and the repositories' local work are only on this Mac",
            "docs/SETUP.md, setup on a new computer: an external disk, encrypted")


def check_drive():
    fm, _ = DR.settings()
    drive = DR.find_drive(fm)
    if drive is None:
        add("drive", "Google Drive folder", "WARN", "Google Drive for Desktop folder not found: lesson packs are not copied to Drive",
            "install Google Drive for Desktop and sign in, or fix parent_candidates in data/config/drive-copy.md")
    else:
        add("drive", "Google Drive folder", "OK", str(drive) + ("" if drive.is_dir() else " (created by the first copy)"))


def allowed_dirs(files=None):
    """Folders Claude Code may open outside the repository (permissions.additionalDirectories)."""
    out = []
    for f in files or CLAUDE_SETTINGS:
        try:
            data = json.loads(Path(f).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for d in data.get("permissions", {}).get("additionalDirectories", []):
            out.append(Path(os.path.expanduser(d)).resolve())
    return out


def covered(folder, allowed):
    folder = Path(folder).resolve()
    return any(folder == a or a in folder.parents for a in allowed)


def check_access(root=None, drive=None, allowed=None):
    """Whether the folders the project works in are open to Claude Code without a prompt each time."""
    if root is None:
        root = ST.find_root()
    if drive is None:
        drive = DR.find_drive(DR.settings()[0])
    allowed = allowed_dirs() if allowed is None else allowed
    for name, folder in (("iCloud root", root), ("Google Drive folder", drive)):
        if folder is None:
            continue
        if covered(folder, allowed):
            add("access", name, "OK", "in additionalDirectories")
        else:
            part = [str(a) for a in allowed if Path(folder).resolve() in a.parents]
            add("access", name, "WARN", ("only part of it: " + ", ".join(part)) if part else "not in additionalDirectories",
                f'add "{folder}" to permissions.additionalDirectories in {LOCAL_SETTINGS} (or answer the prompt with "always")')


def plugins_sync_here(files=None):
    """False when syncClaudeAiPlugins turns off the plugins synced from the account: Claude Code reads it from the local
    and the user settings, not from .claude/settings.json."""
    for f in files or (CLAUDE_SETTINGS[0], CLAUDE_SETTINGS[2]):
        try:
            if json.loads(Path(f).read_text(encoding="utf-8")).get("syncClaudeAiPlugins") is False:
                return False
        except (OSError, ValueError):
            continue
    return True


def check_account(sync=None):
    sync = plugins_sync_here() if sync is None else sync
    add("account", "plugin sync here", "WARN" if sync else "OK",
        "the account plugin is loaded next to skills/: every skill twice, the second one maybe older" if sync
        else "off in this project: only skills/ is used",
        f'add "syncClaudeAiPlugins": false to {LOCAL_SETTINGS}' if sync else "")
    manifest, skills, _ = build_plugin.check()
    copy = synced_plugin(manifest["name"])
    if copy is None:
        add("account", "plugin in account", "WARN", "no synced copy on this Mac",
            "install dist/ai-teaching-assistant.plugin (Settings > Customize > Plugins), it syncs with the next session")
    else:
        theirs = json.loads((copy / ".claude-plugin/plugin.json").read_text(encoding="utf-8")).get("version")
        differ = []
        for name, version in skills:
            fm = build_plugin.front_matter(copy / "skills" / name / "SKILL.md") if (copy / "skills" / name / "SKILL.md").exists() else None
            if not fm or fm.get("version") != version:
                differ.append(f"{name} {fm.get('version') if fm else '-'} -> {version}")
        same = theirs == manifest["version"] and not differ
        add("account", "plugin in account", "OK" if same else "WARN",
            f"{theirs}" + ("" if same else f", repository {manifest['version']}; " + "; ".join(differ)),
            "" if same else "build and upload the plugin again"
            + ("" if sync else " (uploaded already? sync is off here: a session in another folder refreshes this copy)"))
    names = {n for n, _ in skills}
    stale = sorted(p.parent.name for p in SYNCED_SKILLS.glob("*/*/SKILL.md") if p.parent.name in names) if SYNCED_SKILLS.is_dir() else []
    if stale:
        add("account", "separate skills", "WARN", "also installed outside the plugin: " + ", ".join(stale),
            "remove them in Settings > Customize > Skills")


def main():
    for check in (check_core, check_data, check_materials, check_render, check_xlsx, check_repo, check_backup, check_outside_copy, check_drive, check_forms, check_access, check_account):
        check()
    print(f"Environment check: {platform.node()}, macOS {platform.mac_ver()[0] or '?'}")
    group = None
    for r in rows:
        if r["group"] != group:
            group = r["group"]
            print(f"\n[{group}]")
        print(f"  {r['status']:<5} {r['name']:<24} {r['detail']}")
        if r["hint"]:
            print(f"        -> {r['hint']}")
    fails = [r for r in rows if r["status"] == "FAIL"]
    warns = [r for r in rows if r["status"] == "WARN"]
    print(f"\n{len(fails)} required missing, {len(warns)} warning(s)")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
