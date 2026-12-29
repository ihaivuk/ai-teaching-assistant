#!/usr/bin/env python3
"""Claude Code hook (PreToolUse): no direct write requests from JavaScript run in the browser.

Mriia is changed only through its pages, as the teacher does it, after a preview and an explicit yes; code run in the
tab may only read (GET). This hook, set in .claude/settings.json, stops a browser tool call before it runs when its
JavaScript has:
  - fetch() or new Request() with a method other than GET or HEAD, with a body, or with options that cannot be read
    from the code (a variable, a spread, a computed key), and fetch.call / fetch.apply;
  - 'method' set to POST, PUT, PATCH or DELETE anywhere;
  - XMLHttpRequest, sendBeacon, jQuery post / ajax, axios, form.submit() / requestSubmit().
It reads the tool call as JSON from stdin and checks javascript_tool, the same steps inside browser_batch, and
navigate to a javascript: address. The call names a tab, not its address, so the rule holds for every site.

Not seen here: clicks and typing (allowed: that is how grades are entered, after the yes), functions of the page
itself that send requests, and code that hides a request on purpose. The rules of the skills still apply.

Output: nothing when the call may run; a 'deny' decision with the reason when not. Input that cannot be read is an
error with exit code 2, which also stops the call.
"""
import json
import re
import sys

VERBS = "POST|PUT|PATCH|DELETE"
READ_METHODS = {"GET", "HEAD"}
APIS = [
    (re.compile(r"\bXMLHttpRequest\b"), "XMLHttpRequest"),
    (re.compile(r"\bsendBeacon\b"), "sendBeacon"),
    (re.compile(r"(?:\$|\bjQuery)\s*\.\s*(?:post|ajax|ajaxSetup)\b"), "a jQuery request"),
    (re.compile(r"\baxios\b"), "axios"),
    (re.compile(r"\.\s*(?:submit|requestSubmit)\s*\("), "a form submit"),
]
METHOD = re.compile(r"\bmethod[\"'`]?\s*\]?\s*[:=]\s*[\"'`](?:%s)[\"'`]" % VERBS, re.I)
INDIRECT = re.compile(r"\bfetch\s*\.\s*(?:call|apply)\s*\(")
REQUEST = re.compile(r"\b(?:fetch(?:[\"'`]\s*\])?|new\s+Request)\s*(?:\?\.\s*)?\(")
LITERAL = re.compile(r"^([\"'`])([A-Za-z]+)\1$")
KEY = re.compile(r"^(?:([A-Za-z_$][\w$]*)|([\"'])([^\"']*)\2)\s*(?::(.*))?$", re.S)
PAIRS = {"(": ")", "[": "]", "{": "}"}

REASON = ("Blocked by scripts/mriia_write_guard.py: the JavaScript has {what}. Code run in the browser may only read "
          "(fetch(url), GET). Mriia is changed only by clicks and typing on its pages, after the preview and the "
          "teacher's yes (skills/mriia-core/SKILL.md, section 5). Do not look for another way to send the request: "
          "use the steps of the skill or tell the teacher.")


def skip_string(code, i):
    """Index after the string or template literal that starts at i; None when it does not end."""
    quote = code[i]
    i += 1
    while i < len(code):
        if code[i] == "\\":
            i += 2
        elif code[i] == quote:
            return i + 1
        elif quote == "`" and code.startswith("${", i):
            inner = split_args(code, i + 2, "}")
            if inner is None:
                return None
            i = inner[1]
        else:
            i += 1
    return None


def split_args(code, i, close=")"):
    """(comma-separated parts from i up to the closing bracket, index after it), or None when it cannot be read."""
    parts, start, stack = [], i, []
    while i < len(code):
        ch = code[i]
        if ch in "\"'`":
            i = skip_string(code, i)
            if i is None:
                return None
            continue
        if ch in PAIRS:
            stack.append(PAIRS[ch])
        elif not stack and ch == close:
            parts.append(code[start:i].strip())
            return [p for p in parts if p], i + 1
        elif ch in ")]}":
            if not stack or stack.pop() != ch:
                return None
        elif ch == "," and not stack:
            parts.append(code[start:i].strip())
            start = i + 1
        i += 1
    return None


def options_problem(options):
    """Why the options of fetch() or new Request() are not surely a read, or None."""
    unknown = "a request whose options cannot be read from the code"
    if not options.startswith("{"):
        return unknown
    inner = split_args(options, 1, "}")
    if inner is None or options[inner[1]:].strip():
        return unknown
    for item in inner[0]:
        m = KEY.match(item)
        if not m:
            return unknown   # a spread, a computed key, a method definition
        key, value = m[1] or m[3], (m[4] or "").strip()
        if key == "body":
            return "a request with a body"
        if key == "method":
            literal = LITERAL.match(value)
            if not literal:
                return unknown
            if literal[2].upper() not in READ_METHODS:
                return f"a {literal[2].upper()} request"
    return None


def problem(code):
    """What in the code may send a write request, or None when it only reads."""
    for pattern, name in APIS:
        if pattern.search(code):
            return name
    if METHOD.search(code):
        return "a request method other than GET"
    if INDIRECT.search(code):
        return "fetch.call or fetch.apply"
    for m in REQUEST.finditer(code):
        args = split_args(code, m.end())
        if args is None or any(a.startswith("...") for a in args[0]):
            return "a request whose arguments cannot be read from the code"
        if len(args[0]) > 1:
            found = options_problem(args[0][1])
            if found:
                return found
    return None


def scripts(tool, data):
    """JavaScript texts of a tool call, the steps of a browser_batch included."""
    name = str(tool).split("__")[-1]
    if name == "browser_batch":
        actions = data.get("actions") or []
        for step in json.loads(actions) if isinstance(actions, str) else actions:
            yield from scripts(step.get("name", ""), step.get("input") or {})
    elif name == "javascript_tool":
        yield from (v for k, v in data.items() if k != "action" and isinstance(v, str))
    elif name == "navigate" and re.match(r"\s*javascript:", str(data.get("url", "")), re.I):
        yield data["url"]


def decide(call):
    """The hook's answer for a tool call: a deny decision, or None when it may run."""
    for code in scripts(call["tool_name"], call["tool_input"]):
        what = problem(code)
        if what:
            return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                           "permissionDecisionReason": REASON.format(what=what)}}
    return None


def main():
    try:
        answer = decide(json.load(sys.stdin))
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError) as e:
        print(f"scripts/mriia_write_guard.py could not read the tool call ({type(e).__name__}): not run", file=sys.stderr)
        return 2
    if answer:
        print(json.dumps(answer))
    return 0


if __name__ == "__main__":
    sys.exit(main())
