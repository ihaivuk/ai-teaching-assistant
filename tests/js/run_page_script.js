// Runs a page script of a skill (locate.js, ...) in Node on a small made-up page. Used by tests/test_locate_js.py.
// stdin: {script, T, page: {model, innerWidth, elements}}; stdout: what the script returns in the browser.
// An element: {tag, attrs, rect: [x, y, width, height], text, value, checked, focused, children}.
// The page is read only: a click, a key press, a request or a new value of a field throws.
const fs = require("fs");
const { script, T, page } = JSON.parse(fs.readFileSync(0, "utf8"));
const never = (what) => () => { throw new Error("the script must only read the page: " + what); };

class Element {
  constructor(spec, parent = null) {
    const { tag = "div", attrs = {}, rect = [0, 0, 0, 0], text = "", value, checked, focused, children = [] } = spec;
    Object.assign(this, { tagName: tag.toUpperCase(), attrs, rect, text, checked, focused: !!focused, parent });
    Object.defineProperty(this, "value", { get: () => value, set: never("value") });
    this.children = children.map((c) => new Element(c, this));
  }
  get className() { return this.attrs.class || ""; }
  get innerText() { return [this.text, ...this.children.map((c) => c.innerText)].join(""); }
  getAttribute(name) { return name in this.attrs ? String(this.attrs[name]) : null; }
  getBoundingClientRect() { const [x, y, width, height] = this.rect; return { x, y, width, height }; }
  scrollIntoView() {}
  all() { return this.children.flatMap((c) => [c, ...c.all()]); }
  contains(el) { for (let e = el; e; e = e.parent) if (e === this) return true; return false; }
  closest(selector) { for (let e = this; e; e = e.parent) if (matches(e, selector)) return e; return null; }
  querySelectorAll(selector) { return this.all().filter((e) => matches(e, selector)); }
  querySelector(selector) { return this.querySelectorAll(selector)[0] || null; }
}
for (const name of ["click", "focus", "dispatchEvent", "setAttribute", "remove"]) Element.prototype[name] = never(name);

// tag, .class, [attribute], [attribute=value], descendants ("a b") and lists ("a, b"); anything else throws
function matchesOne(el, compound) {
  const parts = compound.match(/^([a-z]+)?((?:\.[\w-]+|\[[\w-]+(?:="?[^"\]]*"?)?\])*)$/i);
  if (!parts) throw new Error("selector is not supported by the test page: " + compound);
  if (parts[1] && el.tagName !== parts[1].toUpperCase()) return false;
  return (parts[2].match(/\.[\w-]+|\[[^\]]+\]/g) || []).every((p) => {
    if (p[0] === ".") return el.className.split(/\s+/).includes(p.slice(1));
    const [, name, value] = p.match(/^\[([\w-]+)(?:="?([^"\]]*)"?)?\]$/);
    return value === undefined ? el.getAttribute(name) !== null : el.getAttribute(name) === value;
  });
}
function matches(el, selector) {
  return selector.split(",").some((one) => {
    const chain = one.trim().split(/\s+/);
    if (!matchesOne(el, chain.pop())) return false;
    let up = el.parent;
    while (chain.length && up) { if (matchesOne(up, chain[chain.length - 1])) chain.pop(); up = up.parent; }
    return !chain.length;
  });
}

const body = new Element({ tag: "body", children: page.elements || [] });
const inside = (el, x, y) => { const [ex, ey, w, h] = el.rect; return w > 0 && h > 0 && x >= ex && x < ex + w && y >= ey && y < ey + h; };
const document = {
  querySelector: (s) => body.querySelector(s),
  querySelectorAll: (s) => body.querySelectorAll(s),
  // what is drawn last is on top
  elementFromPoint: (x, y) => body.all().filter((e) => inside(e, x, y)).pop() || null,
  activeElement: body.all().find((e) => e.focused) || body,
};
const window = { innerWidth: page.innerWidth || 1000 };

const lines = fs.readFileSync(script, "utf8").split("\n");
const settings = lines.findIndex((l) => l.startsWith("const T = {"));
lines[settings] = `const T = ${JSON.stringify(T)};`;
const last = lines.findLastIndex((l) => l.trim());
lines[last] = "return " + lines[last];   // the browser returns the value of the last line
const names = ["window", "document", "model", "setTimeout", "fetch", "XMLHttpRequest"];
const AsyncFunction = (async () => {}).constructor;
new AsyncFunction(...names, lines.join("\n"))(window, document, page.model, (f) => setImmediate(f), never("fetch"), never("XMLHttpRequest"))
  .then((out) => process.stdout.write(out), (e) => { console.error(e.stack); process.exit(1); });
