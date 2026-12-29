"""Tests for scripts/check_env.py: the logic only, independent of what this Mac has installed."""
import json
import os
import shutil
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _data  # noqa: E402,F401  (examples/data before the scripts are imported)
import build_plugin  # noqa: E402
import check_env as C  # noqa: E402
from lib import drive as DR  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        C.rows.clear()
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def status(self, name):
        return next(r["status"] for r in C.rows if r["name"] == name)

    def detail(self, name):
        return next(r["detail"] for r in C.rows if r["name"] == name)

    def hint(self, name):
        return next(r["hint"] for r in C.rows if r["name"] == name)


class FindTool(Base):
    def test_outside_path(self):
        exe = self.tmp / "sometool"
        exe.write_text("#!/bin/sh\n")
        exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
        with mock.patch.object(C.shutil, "which", return_value=None), mock.patch.object(C, "EXTRA_DIRS", [str(self.tmp)]):
            self.assertEqual(C.find_tool("sometool"), (str(exe), False))
            self.assertEqual(C.find_tool("absent"), (None, False))

    def test_explicit_file_path(self):
        exe = self.tmp / "soffice"
        exe.write_text("#!/bin/sh\n")
        exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
        with mock.patch.object(C.shutil, "which", return_value=None), mock.patch.object(C, "EXTRA_DIRS", []):
            self.assertEqual(C.find_tool("soffice", extra=[str(exe)]), (str(exe), False))

    def test_missing_required_fails_optional_warns(self):
        with mock.patch.object(C, "find_tool", return_value=(None, False)):
            C.tool("core", "git", "x", "hint", required=True)
            C.tool("render", "pdfinfo", "x", "hint")
        self.assertEqual((self.status("git"), self.status("pdfinfo")), ("FAIL", "WARN"))


class Hook(Base):
    attr, name, source = "HOOK", "pre-commit", C.HOOK_SOURCE

    def check(self, hook_text, mode=0o755):
        hook = self.tmp / self.name
        if hook_text is not None:
            hook.write_bytes(hook_text)
            hook.chmod(mode)
        with mock.patch.object(C, self.attr, hook):
            C.check_repo()
        return self.status(f"{self.name} hook")

    def test_missing(self):
        self.assertEqual(self.check(None), "WARN")

    def test_outdated(self):
        self.assertEqual(self.check(b"#!/bin/sh\npython3 scripts/validate.py\n"), "WARN")

    def test_current(self):
        self.assertEqual(self.check(self.source.read_bytes()), "OK")

    def test_not_executable(self):
        self.assertEqual(self.check(self.source.read_bytes(), 0o644), "WARN")


class PushHook(Hook):
    attr, name, source = "PUSH_HOOK", "pre-push", C.PUSH_HOOK_SOURCE


class DataRepository(Base):
    def check(self, data):
        C.check_data(data)
        return self.status("data repository")

    def make_data(self, name):
        data = self.tmp / name
        (data / "config").mkdir(parents=True)
        (data / "config/teacher.yaml").write_text("teacher: x\n", encoding="utf-8")
        return data

    def git(self, data, *args):
        import subprocess
        subprocess.run(["git", "-C", str(data), *args], check=True, capture_output=True)

    def test_missing_fails(self):
        self.assertEqual(self.check(self.tmp / "none"), "FAIL")

    def test_plain_folder_warns(self):
        self.assertEqual(self.check(self.make_data("plain")), "WARN")

    def test_repository_without_remote_warns(self):
        data = self.make_data("local")
        self.git(data, "init", "-q")
        self.assertEqual(self.check(data), "WARN")

    def test_repository_with_remote_ok(self):
        data = self.make_data("cloned")
        self.git(data, "init", "-q")
        self.git(data, "remote", "add", "origin", "git@example.org:me/data.git")
        self.assertEqual(self.check(data), "OK")


class Account(Base):
    def synced_copy(self, plugin_version, skill_versions):
        """A fake synced plugin: every skill of the repository with the given versions."""
        manifest, skills, _ = build_plugin.check()
        root = self.tmp / "synced" / "account-id" / manifest["name"]
        (root / ".claude-plugin").mkdir(parents=True)
        (root / ".claude-plugin/plugin.json").write_text(json.dumps({"name": manifest["name"], "version": plugin_version}))
        for name, version in skills:
            (root / "skills" / name).mkdir(parents=True)
            v = skill_versions.get(name, version)
            (root / "skills" / name / "SKILL.md").write_text(f"---\nname: {name}\ndescription: d\nversion: {v}\n---\n")
        return manifest

    def run_check(self, sync=True):
        with mock.patch.object(C, "SYNCED", self.tmp / "synced"), mock.patch.object(C, "SYNCED_SKILLS", self.tmp / "skills"):
            C.check_account(sync)

    def test_sync_setting(self):
        files = [self.tmp / "local.json", self.tmp / "user.json"]
        self.assertTrue(C.plugins_sync_here(files))
        files[0].write_text('{"permissions": {}}')
        files[1].write_text("not json")
        self.assertTrue(C.plugins_sync_here(files))
        files[0].write_text('{"syncClaudeAiPlugins": false}')
        self.assertFalse(C.plugins_sync_here(files))

    def test_project_settings_do_not_turn_sync_off(self):
        files = [self.tmp / n for n in ("local.json", "project.json", "user.json")]
        files[1].write_text('{"syncClaudeAiPlugins": false}')
        with mock.patch.object(C, "CLAUDE_SETTINGS", files):
            self.assertTrue(C.plugins_sync_here())

    def test_sync_here(self):
        self.synced_copy("0.0.1", {})
        self.run_check(sync=True)
        self.assertEqual(self.status("plugin sync here"), "WARN")
        self.assertNotIn("another folder", self.hint("plugin in account"))
        C.rows.clear()
        self.run_check(sync=False)
        self.assertEqual(self.status("plugin sync here"), "OK")
        self.assertEqual(self.status("plugin in account"), "WARN")
        self.assertIn("another folder", self.hint("plugin in account"))

    def test_no_copy(self):
        self.run_check()
        self.assertEqual(self.status("plugin in account"), "WARN")

    def test_same_version(self):
        manifest = self.synced_copy(build_plugin.check()[0]["version"], {})
        self.run_check()
        self.assertEqual(self.status("plugin in account"), "OK")
        self.assertEqual(self.detail("plugin in account"), manifest["version"])

    def test_same_version_quoted_in_synced_copy(self):
        # the copy claude.ai syncs to the Mac writes versions as '0.1.0'
        _, skills, _ = build_plugin.check()
        self.synced_copy(build_plugin.check()[0]["version"], {name: f"'{version}'" for name, version in skills})
        self.run_check()
        self.assertEqual(self.status("plugin in account"), "OK")

    def test_older_skill(self):
        self.synced_copy(build_plugin.check()[0]["version"], {"mriia-core": "0.0.1"})
        self.run_check()
        self.assertEqual(self.status("plugin in account"), "WARN")
        self.assertIn("mriia-core 0.0.1 ->", self.detail("plugin in account"))

    def test_separate_skill_left_in_account(self):
        (self.tmp / "skills" / "account-id" / "mriia-core").mkdir(parents=True)
        (self.tmp / "skills" / "account-id" / "mriia-core" / "SKILL.md").write_text("---\nname: mriia-core\n---\n")
        (self.tmp / "skills" / "account-id" / "pdf").mkdir(parents=True)
        (self.tmp / "skills" / "account-id" / "pdf" / "SKILL.md").write_text("---\nname: pdf\n---\n")
        self.run_check()
        self.assertEqual(self.status("separate skills"), "WARN")
        self.assertEqual(self.detail("separate skills"), "also installed outside the plugin: mriia-core")


class OutsideCopy(Base):
    def test_no_disk_warns(self):
        C.check_outside_copy("tmutil: No destinations configured.")
        self.assertEqual(self.status("copy outside this Mac"), "WARN")
        self.assertIn("encrypted", self.hint("copy outside this Mac"))

    def test_disk(self):
        C.check_outside_copy("====\nName          : Backup disk\nKind          : Local\nID            : X\n")
        self.assertEqual(self.status("copy outside this Mac"), "OK")
        self.assertIn("Backup disk", self.detail("copy outside this Mac"))


class Drive(Base):
    def run_check(self, drive):
        with mock.patch.object(DR, "find_drive", lambda fm: drive):
            C.check_drive()

    def test_not_found_warns(self):
        self.run_check(None)
        self.assertEqual(self.status("Google Drive folder"), "WARN")

    def test_found(self):
        self.run_check(self.tmp)
        self.assertEqual(self.status("Google Drive folder"), "OK")
        self.assertEqual(self.detail("Google Drive folder"), str(self.tmp))

    def test_not_created_yet(self):
        self.run_check(self.tmp / "copies")
        self.assertIn("created by the first copy", self.detail("Google Drive folder"))


class Forms(Base):
    def test_missing_client_and_sign_in_warn(self):
        C.check_forms(self.tmp)
        self.assertEqual((self.status("OAuth client"), self.status("sign-in")), ("WARN", "WARN"))

    def test_signed_in(self):
        (self.tmp / "credentials.json").write_text("{}")
        (self.tmp / "token.json").write_text("{}")
        C.check_forms(self.tmp)
        self.assertEqual((self.status("OAuth client"), self.status("sign-in")), ("OK", "OK"))
        self.assertEqual(self.status("Apps Script (form settings)"), "WARN")

    def test_apps_script_and_permission(self):
        (self.tmp / "credentials.json").write_text("{}")
        (self.tmp / "token.json").write_text(json.dumps({"scope": "https://www.googleapis.com/auth/forms.body"}))
        (self.tmp / "apps_script.json").write_text('{"deployment_id": "x"}')
        C.check_forms(self.tmp)
        self.assertEqual((self.status("Apps Script (form settings)"), self.status("form settings permission")), ("OK", "WARN"))
        C.rows.clear()
        import gforms as G
        (self.tmp / "token.json").write_text(json.dumps({"scope": " ".join(G.SCOPES)}))
        C.check_forms(self.tmp)
        self.assertEqual(self.status("form settings permission"), "OK")


class Access(Base):
    def test_allowed_dirs_reads_settings(self):
        f = self.tmp / "settings.local.json"
        f.write_text(json.dumps({"permissions": {"additionalDirectories": [str(self.tmp / "a"), "~/x"]}}))
        self.assertEqual(C.allowed_dirs([f, self.tmp / "missing.json"]),
                         [(self.tmp / "a").resolve(), (Path.home() / "x").resolve()])

    def test_root_and_parent_cover(self):
        root = self.tmp / "Teaching/ata"
        self.assertTrue(C.covered(root, [root.resolve()]))
        self.assertTrue(C.covered(root, [(self.tmp / "Teaching").resolve()]))
        self.assertFalse(C.covered(root, [(root / "lessons").resolve()]))

    def test_statuses(self):
        root, drive = self.tmp / "icloud", self.tmp / "drive/classroom"
        C.check_access(root=root, drive=drive, allowed=[(root / "lessons").resolve(), (self.tmp / "drive").resolve()])
        self.assertEqual(self.status("iCloud root"), "WARN")
        self.assertIn("only part of it", self.detail("iCloud root"))
        self.assertEqual(self.status("Google Drive folder"), "OK")


class SyncedPlugin(unittest.TestCase):
    def make(self, root, folder, version):
        d = root / "acct" / folder / ".claude-plugin"
        d.mkdir(parents=True)
        (d / "plugin.json").write_text(json.dumps({"version": version}), encoding="utf-8")

    def test_newest_upload_not_a_stale_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make(root, "ata", "0.4.2")
            self.make(root, "ata~g2", "0.4.4")
            self.make(root, "ata-other", "9")
            (root / "acct/manifest.json").write_text(json.dumps({"staleDirs": ["ata"]}), encoding="utf-8")
            self.assertEqual(C.synced_plugin("ata", root).name, "ata~g2")
            (root / "acct/manifest.json").write_text(json.dumps({"staleDirs": ["ata~g2"]}), encoding="utf-8")
            self.assertEqual(C.synced_plugin("ata", root).name, "ata")
            self.assertIsNone(C.synced_plugin("none", root))


if __name__ == "__main__":
    unittest.main()
