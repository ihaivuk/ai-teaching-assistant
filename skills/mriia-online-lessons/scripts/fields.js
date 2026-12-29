// The text fields of the open "lesson format" window of a Mriia lesson page (skill mriia-online-lessons), before "Save".
// Read only: no requests, no clicks, no key presses. Set T and run in the lesson tab.
//   T.expect - values of the fields from top to bottom: [link for all lessons, link for this lesson];
//              add or replace a link: ["", "<link>"]; remove it: [""]
// Returns {ok, problems, fields}. Press "Save" only when ok is true.
const T = { expect: [] };
const problems = [];
// the page is in shadow roots: querySelector does not see into them
const walk = (root, f) => root.querySelectorAll("*").forEach((e) => { f(e); if (e.shadowRoot) walk(e.shadowRoot, f); });
const inWindow = (e) => { for (let n = e; n; n = n.parentElement || (n.getRootNode && n.getRootNode().host)) if (n.matches && n.matches("[role=dialog], .modal, dialog")) return true; return false; };
const fields = [];
walk(document, (e) => { if (e.tagName === "INPUT" && e.type === "text" && inWindow(e)) fields.push(e.value); });
if (!fields.length) problems.push("no text fields: the window is not open");
else if (JSON.stringify(fields) !== JSON.stringify(T.expect)) problems.push(`expected ${JSON.stringify(T.expect)}`);
JSON.stringify({ ok: !problems.length, problems, fields });
