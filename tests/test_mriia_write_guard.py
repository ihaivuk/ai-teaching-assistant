"""Tests for scripts/mriia_write_guard.py: the Claude Code hook that stops direct write requests in the browser."""
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import mriia_write_guard as G  # noqa: E402

SCRIPT = ROOT / "scripts/mriia_write_guard.py"
CHROME = "mcp__claude-in-chrome__"
POST = "await fetch('/api/v2/scores/1', {method: 'POST', body: '{}'})"

READS = [
    "const r = await fetch(u); if (!r.ok) throw new Error(r.status + ' ' + u.split('?')[0]); r.json()",
    "(await fetch(`/api/v2/class-lessons/${id}/materials`)).json()",
    "await fetch(`/api/v2/class-lessons/${x.items.map(i => `${i.id}`)[0]}/materials`, {credentials: 'include'})",
    "fetch('/a(b', { method: \"get\", headers: {'Accept': 'application/json, text/plain'}, })",
    "fetch(new Request('/api/v2/profile/me'))",
    "const old = window.fetch; window.fetch = (...a) => { console.log(a[0]); return old(...a); }",
    "JSON.stringify({del: /DELETE|method:\\s*['\"]delete/i.test(s)})",
    "el.dataset.action === 'delete' || el.innerText === 'POST'",
    "t.dispatchEvent(new InputEvent('input', {bubbles: true})); document.querySelector('form').method",
    "prefetch(a, b); 'Failed to fetch'",
]
WRITES = [
    POST,
    "fetch(u, {method: 'post'})",
    "fetch(u, {\n  credentials: 'include',\n  \"method\": `DELETE`\n})",
    "fetch(u, {method: 'PUT'})",
    "fetch(u, {method: 'PATCH'})",
    "fetch(u, {body: x})",
    "fetch(u, {method: verb})",
    "fetch(u, {method})",
    "fetch(u, {...options})",
    "fetch(u, {['met' + 'hod']: v})",
    "fetch(u, options)",
    "fetch(u, {credentials: 'include'} && options)",
    "fetch(...args)",
    "fetch.call(window, u, options)",
    "window['fetch'](u, options)",
    "window.fetch?.(u, options)",
    "fetch(new Request(u, {method: 'POST'}))",
    "const f = fetch; f(u, {method: 'POST'})",
    "const o = {}; o.method = 'DELETE'; o['method'] = 'PUT'",
    "u.replace(/https?:\\/\\//, ''); fetch(u, {method: 'POST'})",
    "await fetch('/ok'); await fetch('/api', {method: 'DELETE'})",
    "fetch('/unfinished",
    "const x = new XMLHttpRequest(); x.open('GET', u)",
    "navigator.sendBeacon(u, d)",
    "$.post(u, d)",
    "$.ajax({url: u})",
    "jQuery.ajax(u)",
    "axios(u)",
    "document.forms[0].submit()",
    "form.requestSubmit()",
]


def call(name, **data):
    return {"hook_event_name": "PreToolUse", "tool_name": CHROME + name, "tool_input": data}


def run(text):
    return subprocess.run([sys.executable, str(SCRIPT)], input=text, capture_output=True, text=True)


class Code(unittest.TestCase):
    def test_reading_is_allowed(self):
        for code in READS:
            with self.subTest(code=code):
                self.assertIsNone(G.problem(code))

    def test_writing_is_found(self):
        for code in WRITES:
            with self.subTest(code=code):
                self.assertTrue(G.problem(code))

    def test_scripts_of_the_mriia_skills_are_allowed(self):
        files = sorted(ROOT.glob("skills/mriia-*/scripts/*.js"))
        self.assertGreaterEqual(len(files), 5)
        blocks = [(p.name, p.read_text(encoding="utf-8")) for p in files]
        for p in sorted(ROOT.glob("skills/mriia-*/**/*.md")):
            blocks += [(str(p.relative_to(ROOT)), b) for b in re.findall(r"```js\n(.*?)```", p.read_text(encoding="utf-8"), re.S)]
        for name, code in blocks:
            with self.subTest(file=name):
                self.assertIsNone(G.problem(code))


class ToolCall(unittest.TestCase):
    def test_javascript_tool(self):
        self.assertIsNone(G.decide(call("javascript_tool", action="javascript_exec", tabId=1, text="await fetch('/a')")))
        out = G.decide(call("javascript_tool", action="javascript_exec", tabId=1, text=POST))["hookSpecificOutput"]
        self.assertEqual((out["hookEventName"], out["permissionDecision"]), ("PreToolUse", "deny"))
        self.assertIn("a request method other than GET", out["permissionDecisionReason"])

    def test_every_step_of_a_batch(self):
        click = {"name": "computer", "input": {"action": "left_click", "coordinate": [1, 2], "tabId": 1}}
        read = {"name": "javascript_tool", "input": {"action": "javascript_exec", "text": "1 + 1", "tabId": 1}}
        write = {"name": CHROME + "javascript_tool", "input": {"action": "javascript_exec", "text": POST, "tabId": 1}}
        self.assertIsNone(G.decide(call("browser_batch", actions=[click, read])))
        self.assertTrue(G.decide(call("browser_batch", actions=[click, read, write])))
        self.assertTrue(G.decide(call("browser_batch", actions=json.dumps([write]))))

    def test_javascript_address(self):
        self.assertIsNone(G.decide(call("navigate", url="https://school.mriia.gov.ua/", tabId=1)))
        self.assertTrue(G.decide(call("navigate", url=" JavaScript:" + POST, tabId=1)))

    def test_typing_is_not_code(self):
        self.assertIsNone(G.decide(call("computer", action="type", text=POST, tabId=1)))

    def test_command(self):
        ok = run(json.dumps(call("javascript_tool", text="document.title")))
        self.assertEqual((ok.returncode, ok.stdout), (0, ""))
        no = run(json.dumps(call("javascript_tool", text=POST)))
        self.assertEqual(no.returncode, 0)
        self.assertEqual(json.loads(no.stdout)["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_unreadable_input_stops_the_call(self):
        for text in ("", "[]", "{}", '{"tool_name": "x__browser_batch", "tool_input": {"actions": [1]}}'):
            with self.subTest(text=text):
                r = run(text)
                self.assertEqual((r.returncode, r.stdout), (2, ""))
                self.assertIn("could not read the tool call", r.stderr)


class Settings(unittest.TestCase):
    def test_the_hook_is_on(self):
        hooks = json.loads((ROOT / ".claude/settings.json").read_text(encoding="utf-8"))["hooks"]["PreToolUse"]
        mine = [(h["matcher"], c) for h in hooks for c in h["hooks"] if SCRIPT.name in c["command"]]
        self.assertEqual(len(mine), 1)
        matcher, command = mine[0]
        for name in ("javascript_tool", "browser_batch", "navigate"):
            self.assertTrue(re.fullmatch(matcher, CHROME + name), name)
        self.assertFalse(re.fullmatch(matcher, CHROME + "computer"))
        self.assertEqual(command["onFailure"], "block")   # no python3, no script, a timeout: the call does not run


if __name__ == "__main__":
    unittest.main()
