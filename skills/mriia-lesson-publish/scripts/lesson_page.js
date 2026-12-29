// Fills the fields of a Mriia lesson page (skill mriia-lesson-publish) after the teacher's yes. No requests, no clicks:
// the buttons "publish" and "send" are pressed by the skill, after the result of this script is checked.
// Set T and run in the lesson tab, one step at a time:
//   step "notes"     T.html - study notes (without the title comment) into the open, empty editor, as a paste: Mriia then
//                    keeps the allowed tags only (never insertHTML, which lets everything through)
//   step "homework"  T.text - the description into the textarea of the open homework window. The page has a second
//                    textarea, the teacher's private note: it must stay as it was
//   step "catch"     before the click on the button that adds a file: the hidden file field that the page opens is kept and
//                    shown at the top left as "claude hw file" (read_page finds it there) instead of the system dialog
//   step "return"    after file_upload into that field: puts it back, for React does not see a change outside its shadow root,
//                    and reports the change. T.file - the file name expected in the field; T.place - "window" (homework)
//                    or "page" (lesson files: the exact place, and Mriia PUBLISHES the file at once - check by GET first)
// Returns {ok, problems, ...}. Not ok: nothing was put into the page unless the problem says so; stop.
const T = { step: "", html: "", text: "", file: "", place: "window" };
const problems = [];
const out = { ok: false, step: T.step, problems };
// the page is in shadow roots: querySelector does not see into them
const walk = (root, f) => root.querySelectorAll("*").forEach((e) => { f(e); if (e.shadowRoot) walk(e.shadowRoot, f); });
const inWindow = (e) => { for (let n = e; n; n = n.parentElement || (n.getRootNode && n.getRootNode().host)) if (n.matches && n.matches("[role=dialog], .modal, dialog")) return true; return false; };
const nfc = (s) => String(s || "").normalize("NFC");
if (T.step === "notes") {
  const ed = document.querySelector(".note-editable");
  if (!T.html) problems.push("T.html is empty");
  if (!ed) problems.push("the study notes editor is not open");
  else if (ed.innerText.trim()) problems.push("the editor already has text: nothing pasted");
  if (!problems.length) {
    ed.focus();
    const dt = new DataTransfer();
    dt.setData("text/html", T.html);
    dt.setData("text/plain", "");
    ed.dispatchEvent(new ClipboardEvent("paste", { clipboardData: dt, bubbles: true, cancelable: true }));
    out.chars = ed.innerText.trim().length;
    if (!out.chars) problems.push("the editor is still empty after the paste");
  }
} else if (T.step === "homework") {
  const areas = [];
  walk(document, (e) => { if (e.tagName === "TEXTAREA") areas.push(e); });
  const inside = areas.filter(inWindow), outside = areas.filter((e) => !inWindow(e));
  if (!T.text) problems.push("T.text is empty");
  if (inside.length !== 1 || outside.length !== 1) problems.push(`textareas: ${inside.length} in the window, ${outside.length} outside, expected one and one`);
  if (!problems.length) {
    const area = inside[0], note = outside[0].value;
    area.focus();
    Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value").set.call(area, T.text);   // past the setter of React
    area.setSelectionRange(T.text.length, T.text.length);
    area.dispatchEvent(new InputEvent("input", { bubbles: true, inputType: "insertText" }));
    if (area.value !== T.text) problems.push("the description in the window is not the text of T: cancel the window");
    if (outside[0].value !== note) problems.push("the teacher's private note was changed: do not save, tell the teacher");
  }
} else if (T.step === "catch") {
  window.__origClick = window.__origClick || HTMLInputElement.prototype.click;
  window.__fi = null;
  HTMLInputElement.prototype.click = function () {
    if (this.type !== "file") return window.__origClick.call(this);
    window.__fi = this;
    window.__fiParent = this.parentNode;
    window.__fiNext = this.nextSibling;
    this.setAttribute("aria-label", "claude hw file");
    this.style.cssText = "position:fixed;top:5px;left:5px;z-index:99999;display:block;opacity:1;width:200px;height:30px";
    document.body.appendChild(this);
  };
} else if (T.step === "return") {
  const field = window.__fi;
  const files = field ? [...field.files] : [];
  let parent = window.__fiParent;
  if (!field) problems.push("no file field was caught: run the step 'catch', then click the button that adds a file");
  else if (files.length !== 1) problems.push(`${files.length} files in the field, expected one`);
  else if (nfc(files[0].name) !== nfc(T.file)) problems.push(`the field has the file '${files[0].name}', expected '${T.file}'`);
  if (field && !parent && T.place === "window") {  // a field that was never in the page: next to the button "Add"
    let add = null;
    walk(document, (e) => { if (!e.children.length && e.textContent.trim() === "\u0414\u043e\u0434\u0430\u0442\u0438") add = e; });
    parent = add && add.closest("div") && add.closest("div").parentElement;
  }
  if (field && !parent) problems.push("the place of the file field is not known");
  if (!problems.length) {
    HTMLInputElement.prototype.click = window.__origClick;
    field.style.cssText = "display:none";
    if (T.place === "page") parent.insertBefore(field, window.__fiNext);
    else parent.appendChild(field);
    out.file = { name: files[0].name, size: files[0].size };
    window.__fi = null;   // a second run must not report the change again
    field.dispatchEvent(new Event("change", { bubbles: true }));
  }
} else problems.push(`unknown step '${T.step}'`);
out.ok = problems.length === 0;
JSON.stringify(out);
