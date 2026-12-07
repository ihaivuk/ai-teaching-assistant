#!/usr/bin/env node
// One-page step-by-step task for students (practice work or a homework file).
// Usage: node build_task_doc.js task.json out.docx
// JSON: { "header_lines": [], "title": "", "intro": "", "compact": false, "latin_code": false, "blocks": [
//   { "page_break": false, "heading": "", "text": "", "steps": [""], "notes": [""], "memo": { "title": "", "lines": [""] },
//     "code_title": "", "code": [""], "lang": "pascal|python", "line_numbers": false, "marks": [1],
//     "output_title": "", "output": [""], "check": "", "table": [["", ""], ...], "widths": [], "show": { "title": "", "lines": [""] } } ] }
// Code: "lang" colours keywords, strings, numbers and comments; "marks" shades the given 1-based lines;
// a placeholder \u27E6text\u27E7 in code, text, steps or notes shows "text" bold on yellow (a spot the student changes);
// an empty one (\u27E6\u27E7, or only spaces) is a blank yellow underlined slot, as wide as its spaces, at least 4.
// "check" (how the student checks the result) follows the code and the output.
// Younger students: "mascot": true puts the guide character beside the intro in a speech bubble;
// a block "color" (blue, green, orange, pink, purple, yellow) gives its heading a coloured band and its text a light tint;
// "memo" and "show" take "color" too.
// "latin_code": stop if any code or output line has a non-ASCII character (editors without Cyrillic, e.g. DOTS).
// `inline code` in text, steps and notes is set in a monospace font on a light grey background. "compact": 11 pt text and 1.5 cm margins.
const fs = require("fs");
const path = require("path");
const { D, Title, H1, runs, headerLines, simpleTable, save, FULL } = require("./docx_common");

const MONO = "Courier New";
const PH_RE = /\u27E6([^\u27E7]*)\u27E7/g;
const COLORS = { kw: "1F3FA6", builtin: "00796B", str: "B3261E", num: "8A4B08", com: "6B7280", plain: "1F2328", ln: "9AA0A6" };
const FILL = { code: "F3F5F8", mark: "FFF1B8", memo: "F1ECFB", show: "E3F4E6", output: "FFFFFF", inline: "E8ECF2", slot: "FFFF00" };
const LANGS = {
  pascal: {
    ci: true, line: "//", block: [["{", "}"], ["(*", "*)"]], quotes: ["'"],
    kw: "program var const type begin end if then else while do for to downto repeat until case of and or not xor div mod in array record procedure function uses exit break continue",
    builtin: "integer real boolean char string longint byte word true false read readln write writeln random randomize length inc dec abs sqr sqrt round trunc ord chr upcase crt clrscr delay halt",
  },
  python: {
    ci: false, line: "#", block: [], quotes: ["'", '"'],
    kw: "and as break class continue def elif else except False finally for from if import in is lambda None not or pass return True try while with",
    builtin: "print input int float str len range list dict set abs round min max sum random randint choice",
  },
};
for (const l of Object.values(LANGS)) {
  l.kwSet = new Set(l.kw.split(" ").map((w) => (l.ci ? w.toLowerCase() : w)));
  l.biSet = new Set(l.builtin.split(" ").map((w) => (l.ci ? w.toLowerCase() : w)));
}

// Split a code line into [text, kind] tokens; state.close keeps an open block comment across lines.
function tokens(line, lang, state) {
  const out = [];
  const push = (text, kind) => {
    if (!text) return;
    const last = out[out.length - 1];
    if (last && last[1] === kind) last[0] += text; else out.push([text, kind]);
  };
  let i = 0;
  while (i < line.length) {
    if (state.close) {
      const j = line.indexOf(state.close, i);
      if (j < 0) { push(line.slice(i), "com"); return out; }
      push(line.slice(i, j + state.close.length), "com");
      i = j + state.close.length;
      state.close = null;
      continue;
    }
    const rest = line.slice(i);
    if (lang.line && rest.startsWith(lang.line)) { push(rest, "com"); return out; }
    const open = lang.block.find(([o]) => rest.startsWith(o));
    if (open) { push(open[0], "com"); i += open[0].length; state.close = open[1]; continue; }
    if (lang.quotes.includes(line[i])) {
      const q = line[i];
      let j = i + 1;
      for (;;) {
        const k = line.indexOf(q, j);
        if (k < 0) { j = line.length; break; }
        if (lang.ci && line[k + 1] === q) { j = k + 2; continue; } // Pascal '' inside a string
        j = k + 1;
        break;
      }
      push(line.slice(i, j), "str");
      i = j;
      continue;
    }
    let m = /^\d+(\.\d+)?/.exec(rest);
    if (m) { push(m[0], "num"); i += m[0].length; continue; }
    m = /^[A-Za-z_][A-Za-z0-9_]*/.exec(rest);
    if (m) {
      const w = lang.ci ? m[0].toLowerCase() : m[0];
      push(m[0], lang.kwSet.has(w) ? "kw" : lang.biSet.has(w) ? "builtin" : "plain");
      i += m[0].length;
      continue;
    }
    push(line[i], "plain");
    i += 1;
  }
  return out;
}

// Placeholders: highlight for Word and LibreOffice plus run shading for viewers that ignore highlight.
const PH = { bold: true, highlight: "yellow", color: "000000", shading: { type: D.ShadingType.CLEAR, fill: FILL.slot, color: "auto" } };
// Text of a placeholder: its hint, or non-breaking spaces for a blank slot.
const phText = (t) => (t.trim() ? t : "\u00A0".repeat(Math.max(4, t.length)));
const phStyle = (t) => (t.trim() ? PH : { ...PH, underline: {} });
const run = (text, o = {}) => new D.TextRun({ text, ...o });

// Runs of one code line: placeholders first, the rest coloured by the language.
function codeRuns(line, lang, state, size) {
  const out = [];
  let last = 0;
  const plain = (text) => {
    if (!lang) { if (text) out.push(run(text, { font: MONO, size, color: COLORS.plain })); return; }
    for (const [t, kind] of tokens(text, lang, state)) {
      out.push(run(t, { font: MONO, size, color: COLORS[kind], bold: kind === "kw", italics: kind === "com" }));
    }
  };
  for (const m of line.matchAll(PH_RE)) {
    plain(line.slice(last, m.index));
    out.push(run(phText(m[1]), { font: MONO, size, ...phStyle(m[1]) }));
    last = m.index + m[0].length;
  }
  plain(line.slice(last));
  return out.length ? out : [run("", { font: MONO, size })];
}

// Runs of prose: `inline code` in monospace, placeholders highlighted, links clickable.
function rich(t, o = {}) {
  const out = [];
  String(t).split(/(`[^`]*`)/).forEach((part) => {
    if (!part) return;
    const code = part.length > 1 && part.startsWith("`") && part.endsWith("`");
    const text = code ? part.slice(1, -1) : part;
    const style = code ? { ...o, font: MONO, shading: { type: D.ShadingType.CLEAR, fill: FILL.inline, color: "auto" } } : o;
    let last = 0;
    for (const m of text.matchAll(PH_RE)) {
      if (m.index > last) out.push(...runs(text.slice(last, m.index), style));
      out.push(run(phText(m[1]), { ...style, ...phStyle(m[1]) }));
      last = m.index + m[0].length;
    }
    if (last < text.length) out.push(...runs(text.slice(last), style));
  });
  return out.length ? out : [run("")];
}

const tight = { after: 0, line: 240 };
// A low empty paragraph (6 pt) between a shaded block and the next one: a full empty line wastes the page.
const gap = () => new D.Paragraph({ spacing: { before: 0, after: 0, line: 120, lineRule: D.LineRuleType.EXACT }, children: [] });
const box = (fill) => ({ type: D.ShadingType.CLEAR, fill, color: "auto" });
const dashed = { style: D.BorderStyle.DASHED, size: 4, color: "9AA0A6", space: 2 };

function codeBlock(b, size) {
  const lang = b.lang ? LANGS[String(b.lang).toLowerCase()] : null;
  if (b.lang && !lang) throw new Error("unknown lang: " + b.lang + " (known: " + Object.keys(LANGS).join(", ") + ")");
  const marks = new Set(b.marks || []);
  const width = String(b.code.length).length;
  const state = { close: null };
  return b.code.map((line, n) => {
    const children = codeRuns(line, lang, state, size);
    if (b.line_numbers) children.unshift(run(String(n + 1).padStart(width) + "  ", { font: MONO, size, color: COLORS.ln }));
    return new D.Paragraph({ shading: box(marks.has(n + 1) ? FILL.mark : FILL.code), spacing: tight, children });
  });
}

// Block colours for younger students: a strong band for the heading and a light tint of the same hue for the body.
const PALETTE = {
  blue: ["1E88E5", "E8F3FD"], green: ["2E9E5B", "E7F6EC"], orange: ["E67700", "FFF1DE"],
  pink: ["D63A75", "FDE8EF"], purple: ["6A4BC4", "F0EBFB"], yellow: ["B8860B", "FFF6D1"],
  grey: ["607D8B", "ECEFF1"],
};
function palette(name) {
  if (!name) return null;
  const p = PALETTE[name];
  if (!p) throw new Error("unknown color: " + name + " (known: " + Object.keys(PALETTE).join(", ") + ")");
  return { band: p[0], tint: p[1] };
}
const band = (text, color) => new D.Paragraph({ shading: box(color), spacing: { before: 140, after: 0 }, keepNext: true,
  children: [run("  " + text, { bold: true, color: "FFFFFF", size: 26 })] });

// The guide character beside a speech bubble with the task in one sentence.
async function mascotRow(text) {
  const { robot } = require(path.join(__dirname, "..", "..", "lesson-slides", "scripts", "lib"));
  const png = Buffer.from((await robot(300)).split(",")[1], "base64");
  const none = { style: D.BorderStyle.NONE, size: 0, color: "FFFFFF" };
  const noBorders = { top: none, bottom: none, left: none, right: none };
  const bubble = { style: D.BorderStyle.SINGLE, size: 12, color: PALETTE.yellow[0] };
  const cell = (children, width, o = {}) => new D.TableCell({ width: { size: width, type: D.WidthType.DXA }, verticalAlign: D.VerticalAlign.CENTER,
    margins: { top: 80, bottom: 80, left: 140, right: 140 }, borders: o.borders || noBorders, shading: o.fill ? box(o.fill) : undefined, children });
  return new D.Table({ width: { size: FULL, type: D.WidthType.DXA }, columnWidths: [1500, FULL - 1500], borders: D.TableBorders.NONE,
    rows: [new D.TableRow({ children: [
      cell([new D.Paragraph({ alignment: D.AlignmentType.CENTER, children: [new D.ImageRun({ type: "png", data: png, transformation: { width: 66, height: 75 },
        altText: { title: "guide", description: "guide", name: "guide" } })] })], 1500),
      cell([new D.Paragraph({ spacing: { after: 0 }, children: rich(text, { bold: true, size: 26 }) })], FULL - 1500,
        { fill: PALETTE.yellow[1], borders: { top: bubble, bottom: bubble, left: bubble, right: bubble } }),
    ] })] });
}

function framed(title, lines, fill, bandColor) {
  const out = [];
  if (title && bandColor) out.push(band(title, bandColor));
  else if (title) out.push(new D.Paragraph({ shading: box(fill), spacing: tight, keepNext: true, children: rich(title, { bold: true }) }));
  (lines || []).forEach((t) => out.push(new D.Paragraph({ shading: box(fill), spacing: tight, children: rich(t, { size: 22 }) })));
  out.push(gap());
  return out;
}

// Code and output lines with characters an ASCII-only editor cannot take (placeholder brackets aside).
function nonAscii(blocks) {
  const bad = [];
  blocks.forEach((b, i) => ["code", "output"].forEach((key) => (b[key] || []).forEach((line, n) => {
    if (/[^\x00-\x7F]/.test(line.replace(/[\u27E6\u27E7]/g, ""))) bad.push(`block ${i + 1} ${key} line ${n + 1}: ${line}`);
  })));
  return bad;
}

(async () => {
  const [input, out] = process.argv.slice(2);
  const data = JSON.parse(fs.readFileSync(input, "utf8"));
  if (data.latin_code) {
    const bad = nonAscii(data.blocks);
    if (bad.length) throw new Error("latin_code: non-ASCII characters in code\n" + bad.join("\n"));
  }
  const compact = !!data.compact;
  const codeSize = compact ? 19 : 20;
  const body = [...headerLines(data.header_lines), Title(data.title)];
  if (data.intro && data.mascot) body.push(await mascotRow(data.intro), gap());
  else if (data.intro) body.push(new D.Paragraph({ children: rich(data.intro) }));
  let list = 0;
  for (const b of data.blocks) {
    const c = palette(b.color);
    const tint = c ? { shading: box(c.tint), spacing: { before: 0, after: 0, line: 260 } } : {};
    if (b.page_break) body.push(new D.Paragraph({ children: [new D.PageBreak()] }));
    if (b.heading) body.push(c ? band(b.heading, c.band) : H1(b.heading));
    if (b.text) body.push(new D.Paragraph({ ...tint, children: rich(b.text) }));
    if (b.steps) {
      const ref = "num" + list++;
      b.steps.forEach((t) => body.push(new D.Paragraph({ ...tint, numbering: { reference: ref, level: 0 }, children: rich(t) })));
    }
    (b.notes || []).forEach((t) => body.push(new D.Paragraph({ ...tint, numbering: { reference: "bullet", level: 0 }, children: rich(t) })));
    if (c && (b.text || b.steps || b.notes)) body.push(gap());
    if (b.memo) {
      const mc = palette(b.memo.color);
      body.push(...framed(b.memo.title, b.memo.lines, mc ? mc.tint : FILL.memo, mc && mc.band));
    }
    if (b.code) {
      if (b.code_title) body.push(new D.Paragraph({ spacing: { after: 20 }, keepNext: true, children: rich(b.code_title, { bold: true, size: 22 }) }));
      body.push(...codeBlock(b, codeSize));
      body.push(gap());
    }
    if (b.output) {
      if (b.output_title) body.push(new D.Paragraph({ spacing: { after: 20 }, keepNext: true, children: rich(b.output_title, { bold: true, size: 22 }) }));
      const border = { top: dashed, bottom: dashed, left: dashed, right: dashed };
      b.output.forEach((t) => body.push(new D.Paragraph({ border, shading: box(FILL.output), spacing: tight,
        children: codeRuns(t, null, {}, codeSize) })));
      body.push(gap());
    }
    if (b.check) body.push(new D.Paragraph({ children: rich(b.check) }));
    if (b.table) {
      const n = b.table[0].length;
      body.push(simpleTable(b.widths || Array(n).fill(Math.floor(FULL / n)), b.table));
      body.push(gap());
    }
    if (b.show) {
      const sc = palette(b.show.color);
      body.push(...framed(b.show.title, b.show.lines, sc ? sc.tint : FILL.show, sc && sc.band));
    }
  }
  await save(out, body, compact ? { bodySize: 22, margin: 850, lists: Math.max(8, list) } : { bodySize: 24, lists: Math.max(8, list) });
})().catch((e) => { console.error(e); process.exit(1); });
