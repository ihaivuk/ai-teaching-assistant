#!/usr/bin/env python3
"""Check the skills and pack them into a plugin file for Claude (Cowork / claude.ai).

Usage:
  python3 scripts/build_plugin.py            # check, then write dist/<name>.plugin
  python3 scripts/build_plugin.py --check    # check only

The plugin holds .claude-plugin/plugin.json and skills/ only: data, scripts and
materials stay in the repository and in iCloud, the skills find them at run time.
Checks: manifest name and semver version; every skills/<dir>/SKILL.md has front
matter with name == <dir> (kebab-case), a description of at most 1024 characters without
XML-like tags (claude.ai refuses '<' and '>' there: write placeholders as {semester}) and a semver version. Exit code 1 if a check fails.
A WARNING (not a failure) compares the skills with the last built dist/<name>.plugin: a skill whose
files changed while its version stayed the same, and a plugin version that stayed the same while
skills changed (Cowork does not offer an update for the same version).
"""
import json
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / ".claude-plugin/plugin.json"
SKILLS = ROOT / "skills"
DIST = ROOT / "dist"
KEBAB = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
SEMVER = re.compile(r"^\d+\.\d+\.\d+$")
SKIP = {".DS_Store", "__pycache__", "node_modules", "evals"}  # evals: test prompts stay in the repository
DESCRIPTION_MAX = 1024


def front_matter(path):
    """Flat front matter of a SKILL.md (quoted values unquoted, "..." and '...' alike:
    the copy claude.ai syncs to the Mac writes versions as '0.1.0')."""
    m = re.match(r"^---\n(.*?)\n---\n", path.read_text(encoding="utf-8"), re.S)
    if not m:
        return None
    fm = {}
    for line in m[1].splitlines():
        if ":" in line and not line.startswith(" "):
            key, value = line.split(":", 1)
            fm[key.strip()] = unquote(value.strip())
    return fm


def unquote(value):
    """'x' -> x (YAML '' -> '), "x" -> x; other values as they are."""
    if len(value) >= 2 and value[0] == value[-1] == "'":
        return value[1:-1].replace("''", "'")
    return value.strip('"')


def check():
    """(manifest, [(skill, version)], [problems])."""
    problems = []
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if not KEBAB.match(manifest.get("name", "")):
        problems.append(f"{MANIFEST.relative_to(ROOT)}: name must be kebab-case")
    if not SEMVER.match(manifest.get("version", "")):
        problems.append(f"{MANIFEST.relative_to(ROOT)}: version must be MAJOR.MINOR.PATCH")
    skills = []
    for d in sorted(p for p in SKILLS.iterdir() if p.is_dir()):
        path = d / "SKILL.md"
        where = str(path.relative_to(ROOT))
        fm = front_matter(path) if path.exists() else None
        if fm is None:
            problems.append(f"{where}: missing file or front matter")
            continue
        if fm.get("name") != d.name or not KEBAB.match(d.name):
            problems.append(f"{where}: name '{fm.get('name')}' must equal the folder name in kebab-case")
        if not fm.get("description"):
            problems.append(f"{where}: no description")
        elif len(fm["description"]) > DESCRIPTION_MAX:
            problems.append(f"{where}: description longer than {DESCRIPTION_MAX} characters")
        elif re.search(r"[<>]", fm["description"]):
            problems.append(f"{where}: description cannot contain '<' or '>' (claude.ai reads them as XML tags); write {{semester}}")
        if not SEMVER.match(fm.get("version", "")):
            problems.append(f"{where}: version must be MAJOR.MINOR.PATCH")
        skills.append((d.name, fm.get("version")))
    if not skills:
        problems.append("no skills found")
    return manifest, skills, problems


def files():
    """Files that go into the plugin, as (path on disk, path in the archive)."""
    yield MANIFEST, ".claude-plugin/plugin.json"
    for p in sorted(SKILLS.rglob("*")):
        if p.is_file() and not SKIP & set(p.relative_to(SKILLS).parts):
            yield p, str(p.relative_to(ROOT))


def archive_path(manifest):
    return DIST / f"{manifest['name']}.plugin"


def unbumped(manifest, skills, old):
    """Warnings for changes since the archive `old` was built without a version bump."""
    if not old.exists():
        return []
    with zipfile.ZipFile(old) as z:
        before = {n: z.read(n) for n in z.namelist() if n.startswith("skills/")}
        try:
            old_version = json.loads(z.read(".claude-plugin/plugin.json")).get("version")
        except (KeyError, ValueError):
            old_version = None
    now = {arc: path.read_bytes() for path, arc in files() if arc.startswith("skills/")}
    changed = {n.split("/")[1] for n in set(before) | set(now) if before.get(n) != now.get(n)}
    old_versions = {}
    for n, data in before.items():
        parts = n.split("/")
        if len(parts) == 3 and parts[2] == "SKILL.md":
            m = re.search(r"^version:\s*['\"]?([^'\"\s]+)", data.decode("utf-8", "replace"), re.M)
            old_versions[parts[1]] = m[1] if m else None
    where = old.relative_to(ROOT) if old.is_relative_to(ROOT) else old
    warnings = [f"skills/{name}: changed since {where} was built, version still {version}: raise it in SKILL.md"
                for name, version in skills if name in changed and old_versions.get(name) == version]
    if changed and old_version == manifest.get("version"):
        warnings.append(f"{MANIFEST.relative_to(ROOT)}: skills changed since {where} was built "
                        f"({', '.join(sorted(changed))}), plugin version still {old_version}: raise it")
    return warnings


def build(manifest):
    DIST.mkdir(exist_ok=True)
    out = archive_path(manifest)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for path, arc in files():
            z.write(path, arc)
    return out


def main():
    manifest, skills, problems = check()
    print(f"{manifest.get('name')} {manifest.get('version')}")
    for name, version in skills:
        print(f"  {name:<28} {version}")
    for p in problems:
        print("ERROR", p)
    if problems:
        sys.exit(1)
    for w in unbumped(manifest, skills, archive_path(manifest)):
        print("WARNING", w)
    if "--check" not in sys.argv:
        out = build(manifest)
        count = len(zipfile.ZipFile(out).namelist())
        print(f"Wrote {out.relative_to(ROOT)} ({count} files, {out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
