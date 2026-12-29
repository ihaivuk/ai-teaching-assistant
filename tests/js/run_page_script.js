// Runs a page script of a skill (locate.js, batch.js, ...) in Node on a small made-up page. Used by tests/_page.py.
// stdin: {code, page, T} - one run, stdout: what the script returns in the browser; or
//        {code, page, actions: [...]} - several steps on the same page, stdout: {results: [...], log: [...], state: {...}}.
// page: {model, innerWidth, elements, later: {after, elements}, writable}
//   an element: {tag, attrs, rect: [x, y, width, height], text, value, checked, focused, children, shadow: [children in a shadow root]}
//   later: elements added to the page after so many timeouts; writable: the script may change the page (see the log).
//   Without writable the page is read only: a click, a key press, an event or a new value of a field throws.
// actions: {run: T} - the script with these settings; {call: [name, ...args]} - window.__sg[name](...args);
//   {press: id} - the page itself calls .click() of the field with this id, as a button of Mriia does;
//   {files: [{name, size}]} - files put into the field labelled "claude hw file" (file_upload).
//   A step that throws gives {error}. state: of every element with an id - value, text, where it is, its style.
const fs = require("fs");
const { code, T, page, actions } = JSON.parse(fs.readFileSync(0, "utf8"));
const log = [];
const never = (what) => () => { throw new Error("the script must only read the page: " + what); };
const guarded = (what, f) => function (...args) { return page.writable ? f.apply(this, args) : never(what)(); };

class Node_ {
  add(specs) { this.children = (specs || []).map((c) => Element.make(c, this)); }
  all() { return this.children.flatMap((c) => [c, ...c.all()]); }
  querySelectorAll(selector) { return this.all().filter((e) => matches(e, selector)); }   // never into a shadow root
  querySelector(selector) { return this.querySelectorAll(selector)[0] || null; }
}
class ShadowRoot extends Node_ {
  constructor(host, specs) { super(); this.host = host; this.add(specs); }
}
class Element extends Node_ {
  static make(spec, parent) { return new ({ input: HTMLInputElement, textarea: HTMLTextAreaElement }[spec.tag] || Element)(spec, parent); }
  constructor(spec, parent = null) {
    super();
    const { tag = "div", attrs = {}, rect = [0, 0, 0, 0], text = "", value, checked, focused, children = [], shadow } = spec;
    Object.assign(this, { tagName: tag.toUpperCase(), attrs, rect, text, checked, focused: !!focused, parent, val: value, style: {}, files: [] });
    this.add(children);
    this.shadowRoot = shadow ? new ShadowRoot(this, shadow) : null;
  }
  get id() { return this.attrs.id || ""; }
  get type() { return this.attrs.type || ""; }
  get className() { return this.attrs.class || ""; }
  get dataset() { return Object.fromEntries(Object.entries(this.attrs).filter(([k]) => k.startsWith("data-")).map(([k, v]) => [k.slice(5), String(v)])); }
  get innerText() { return [this.text, ...this.children.map((c) => c.innerText)].join(""); }
  get textContent() { return this.innerText; }
  get parentNode() { return this.parent; }
  get parentElement() { return this.parent instanceof Element ? this.parent : null; }
  get offsetParent() { return this.rect[2] > 0 ? body : null; }
  get nextSibling() { const all = this.parent ? this.parent.children : []; return all[all.indexOf(this) + 1] || null; }
  getRootNode() { let e = this; while (e instanceof Element && e.parent) e = e.parent; return e instanceof ShadowRoot ? e : document; }
  getAttribute(name) { return name in this.attrs ? String(this.attrs[name]) : null; }
  getBoundingClientRect() { const [x, y, width, height] = this.rect; return { x, y, width, height }; }
  scrollIntoView() {}
  matches(selector) { return matches(this, selector); }
  contains(el) { for (let e = el; e instanceof Element; e = e.parent) if (e === this) return true; return false; }
  closest(selector) { for (let e = this; e instanceof Element; e = e.parent) if (matches(e, selector)) return e; return null; }
}
Object.assign(Element.prototype, {
  focus: guarded("focus", function () { log.push(["focus", this.id]); }),
  setAttribute: guarded("setAttribute", function (name, value) { this.attrs[name] = value; }),
  setSelectionRange: guarded("setSelectionRange", () => {}),
  insertBefore: guarded("insertBefore", function (el, next) {
    if (el.parent) el.parent.children = el.parent.children.filter((c) => c !== el);
    this.children.splice(next ? this.children.indexOf(next) : this.children.length, 0, el);
    el.parent = this;
    return el;
  }),
  appendChild: guarded("appendChild", function (el) { return this.insertBefore(el, null); }),
  dispatchEvent: guarded("dispatchEvent", function (ev) {
    log.push([ev.type, this.id, this.getRootNode() instanceof ShadowRoot ? "shadow" : "document"]);
    // the study notes editor keeps the text of the pasted HTML; "deaf" stands for an editor that ignores the event
    if (ev.type === "paste" && !("deaf" in this.attrs)) this.text = ev.clipboardData.getData("text/html").replace(/<[^>]*>/g, "");
    // a page that does not take the text, or puts it into another field too
    if (ev.type === "input" && "deaf" in this.attrs) this.val = "";
    if (ev.type === "input" && this.attrs.mirror) deep(body).find((e) => e.id === this.attrs.mirror).val = this.val;
  }),
  remove: never("remove"),
  click: never("click"),
});
ShadowRoot.prototype.insertBefore = Element.prototype.insertBefore;
ShadowRoot.prototype.appendChild = Element.prototype.appendChild;
class HTMLInputElement extends Element {
  click() { if (!page.writable) never("click")(); log.push(["system dialog", this.id]); }
}
class HTMLTextAreaElement extends Element {}
for (const c of [Element, HTMLInputElement, HTMLTextAreaElement])
  Object.defineProperty(c.prototype, "value", { configurable: true, get() { return this.val; }, set: guarded("value", function (v) { this.val = v; log.push(["value", this.id]); }) });
class DataTransfer { constructor() { this.data = {}; } setData(k, v) { this.data[k] = v; } getData(k) { return this.data[k] || ""; } }
class Event_ { constructor(type, init = {}) { Object.assign(this, init, { type }); } }

// *, tag, #id, .class, [attribute], [attribute=value], descendants ("a b") and lists ("a, b"); anything else throws
function matchesOne(el, compound) {
  const parts = compound.match(/^(\*|[a-z][a-z0-9]*)?((?:[.#][\w-]+|\[[\w-]+(?:="?[^"\]]*"?)?\])*)$/i);
  if (!parts) throw new Error("selector is not supported by the test page: " + compound);
  if (parts[1] && parts[1] !== "*" && el.tagName !== parts[1].toUpperCase()) return false;
  return (parts[2].match(/[.#][\w-]+|\[[^\]]+\]/g) || []).every((p) => {
    if (p[0] === ".") return el.className.split(/\s+/).includes(p.slice(1));
    if (p[0] === "#") return el.id === p.slice(1);
    const [, name, value] = p.match(/^\[([\w-]+)(?:="?([^"\]]*)"?)?\]$/);
    return value === undefined ? el.getAttribute(name) !== null : el.getAttribute(name) === value;
  });
}
function matches(el, selector) {
  return selector.split(",").some((one) => {
    const chain = one.trim().split(/\s+/);
    if (!matchesOne(el, chain.pop())) return false;
    let up = el.parent;
    while (chain.length && up instanceof Element) { if (matchesOne(up, chain[chain.length - 1])) chain.pop(); up = up.parent; }
    return !chain.length;
  });
}

const body = new Element({ tag: "body", children: page.elements || [] });
const inside = (el, x, y) => { const [ex, ey, w, h] = el.rect; return w > 0 && h > 0 && x >= ex && x < ex + w && y >= ey && y < ey + h; };
const document = {
  body,
  querySelector: (s) => body.querySelector(s),
  querySelectorAll: (s) => body.querySelectorAll(s),
  // what is drawn last is on top
  elementFromPoint: (x, y) => body.all().filter((e) => inside(e, x, y)).pop() || null,
  get activeElement() { return body.all().find((e) => e.focused) || body; },
};
const window = { innerWidth: page.innerWidth || 1000 };
let timeouts = 0;
const setTimeout_ = (f) => setImmediate(() => {
  timeouts += 1;
  if (page.later && timeouts === page.later.after) body.children.push(...page.later.elements.map((c) => Element.make(c, body)));
  f();
});
// everything in the page, also in shadow roots
const deep = (node) => node.children.flatMap((e) => [e, ...deep(e), ...(e.shadowRoot ? deep(e.shadowRoot) : [])]);

const globals = { window, document, model: page.model, setTimeout: setTimeout_, fetch: never("fetch"), XMLHttpRequest: never("XMLHttpRequest"),
                  HTMLInputElement, HTMLTextAreaElement, DataTransfer, ClipboardEvent: Event_, InputEvent: Event_, Event: Event_ };
const AsyncFunction = (async () => {}).constructor;
function run(settings) {
  const lines = code.split("\n");
  lines[lines.findIndex((l) => l.startsWith("const T = {"))] = `const T = ${JSON.stringify(settings)};`;
  const last = lines.findLastIndex((l) => l.startsWith("JSON.stringify("));
  lines[last] = "return " + lines[last];   // the browser returns the value of the last expression
  return new AsyncFunction(...Object.keys(globals), lines.join("\n"))(...Object.values(globals));
}
const steps = {
  run: (settings) => run(settings),
  call: ([name, ...args]) => window.__sg[name](...args),
  press: (id) => { deep(body).find((e) => e.id === id).click(); return "null"; },
  files: (files) => { deep(body).find((e) => e.getAttribute("aria-label") === "claude hw file").files = files; return "null"; },
};
async function main() {
  if (!actions) return run(T);
  const results = [];
  for (const action of actions) {
    const [[name, value]] = Object.entries(action);
    try { results.push(JSON.parse(await steps[name](value))); } catch (e) { results.push({ error: e.message }); }
  }
  const state = Object.fromEntries(deep(body).filter((e) => e.id).map((e) => [e.id, {
    value: e.value, text: e.text, style: e.style.cssText || "", parent: e.parent instanceof ShadowRoot ? "#shadow" : e.parent.id || e.parent.tagName,
    next: e.nextSibling ? e.nextSibling.id : null }]));
  return JSON.stringify({ results, log, state });
}
main().then((out) => process.stdout.write(out), (e) => { console.error(e.stack); process.exit(1); });
