#!/usr/bin/env node
// Build the lesson presentation. Usage: node build_deck.js slides.json out.pptx
// All visible text comes from the JSON; see SKILL.md for the slide types.
const fs = require("fs");
const pptxgen = require("pptxgenjs");
const { themeFor, icon, robot, applyTheme } = require("./lib");

(async () => {
  const [input, out] = process.argv.slice(2);
  const data = JSON.parse(fs.readFileSync(input, "utf8"));
  const THEME = themeFor(data.theme);
  const calm = data.theme === "calm";
  const pres = new pptxgen();
  pres.layout = "LAYOUT_WIDE";
  pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
  pres.title = data.title || "";
  const C = pres.SchemeColor;
  const A = [C.accent1, C.accent2, C.accent3, C.accent4, C.accent5, C.accent6];
  const titlePh = (color) => ({ placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.35, w: 12.1, h: 0.95, fontSize: 36, bold: true, color, align: "left", valign: "middle", margin: 0 }, text: "" } });
  const number = (color) => ({ x: 12.3, y: 7.0, w: 0.6, h: 0.3, fontSize: 11, color });
  pres.defineSlideMaster({ title: "CONTENT", background: { color: C.background1 }, objects: [titlePh(C.text1)], slideNumber: number(C.text2) });
  pres.defineSlideMaster({ title: "DARK", background: { color: C.text1 }, objects: [titlePh(C.background1)], slideNumber: number(C.background1) });
  pres.defineSlideMaster({ title: "TITLE", background: { color: C.text1 }, objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.8, y: 1.9, w: 7.8, h: 2.1, fontSize: 54, bold: true, color: C.background1, align: "left", valign: "bottom", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: 0.8, y: 4.2, w: 7.8, h: 1.3, fontSize: 24, color: C.accent5, align: "left", valign: "top", margin: 0 }, text: "" } },
  ] });

  const bot = data.mascot ? await robot() : null;
  const T = (s, text, o) => s.addText(text, { isTextBox: true, color: C.text1, margin: 0, valign: "top", ...o });
  const box = (s, x, y, w, h, fill, name) => s.addShape(pres.ShapeType.roundRect, { x, y, w, h, rectRadius: 0.14, fill: { color: fill }, line: { color: fill, width: 0 }, objectName: name || "panel" });
  const dot = (s, x, y, d, fill) => s.addShape(pres.ShapeType.ellipse, { x, y, w: d, h: d, fill: { color: fill }, line: { color: fill, width: 0 } });

  async function badge(s, x, y, d, name, i) {
    dot(s, x, y, d, calm ? A[i % 6] : C.background1);
    s.addImage({ data: await icon(name, calm ? "FFFFFF" : THEME.colors.dk1), x: x + d * 0.22, y: y + d * 0.22, w: d * 0.56, h: d * 0.56, altText: name });
  }
  const fill = (i) => (calm ? C.background2 : A[i % 6]);
  const link = (s, x1, y1, x2, y2) => s.addShape(pres.ShapeType.line, { x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.abs(x2 - x1), h: Math.abs(y2 - y1), flipV: (x2 - x1) * (y2 - y1) < 0, line: { color: C.text2, width: 2 }, objectName: "link" });

  async function tile(s, { x, y, w, h, i, ic, head, body, headSize = 22, bodySize = 20 }) {
    box(s, x, y, w, h, fill(i), "tile");
    let tx = x + 0.25;
    if (ic) {
      await badge(s, x + 0.22, y + 0.22, 0.75, ic, i);
      tx = x + 1.15;
    }
    T(s, head, { x: tx, y: y + 0.22, w: x + w - tx - 0.15, h: 0.75, fontSize: headSize, bold: true, valign: "middle" });
    if (body) T(s, body, { x: x + 0.25, y: y + 1.1, w: w - 0.5, h: h - 1.25, fontSize: bodySize });
  }
  const bullets = (items, numbered) => items.map((text, n) => ({ text, options: { bullet: numbered ? { type: "number", numberStartAt: n + 1 } : true, breakLine: n < items.length - 1 } }));

  const layouts = {
    async title(s, d) {
      s.addText(d.title, { placeholder: "title" });
      if (d.subtitle) s.addText(d.subtitle, { placeholder: "body" });
      if (bot) s.addImage({ data: bot, x: 9.1, y: 1.5, w: 3.53, h: 4, altText: "guide" });
    },
    async message(s, d) {
      box(s, 0.6, 1.55, 6.2, 5.1, C.background2, "phone screen");
      await badge(s, 0.9, 1.8, 0.75, d.sender_icon || "FaUserSecret", 3);
      T(s, d.sender, { x: 1.85, y: 1.8, w: 4.6, h: 0.75, fontSize: 24, bold: true, valign: "middle" });
      s.addShape(pres.ShapeType.roundRect, { x: 0.95, y: 2.85, w: 5.5, h: 3.45, rectRadius: 0.2, fill: { color: C.background1 }, line: { color: C.accent4, width: 2 }, objectName: "message" });
      T(s, d.text, { x: 1.25, y: 3.1, w: 4.9, h: 3, fontSize: 24 });
      T(s, d.question, { x: 7.3, y: 1.55, w: 5.4, h: 0.7, fontSize: 30, bold: true, color: C.text2 });
      d.options.forEach((t, i) => {
        box(s, 7.3, 2.45 + i * 1.45, 5.4, 1.2, fill([3, 4, 2][i] ?? i), "option");
        T(s, t, { x: 7.6, y: 2.45 + i * 1.45, w: 4.8, h: 1.2, fontSize: 26, bold: true, valign: "middle" });
      });
    },
    async columns(s, d) {
      const n = d.items.length, gap = 0.28, w = (12.1 - gap * (n - 1)) / n;
      d.items.forEach((it, i) => {
        const x = 0.6 + i * (w + gap);
        box(s, x, 1.6, w, 3.7, fill([0, 4, 2, 3][i] ?? i), "column");
        T(s, it.n, { x: x + 0.3, y: 1.8, w: w - 0.6, h: 1.05, fontSize: 60, bold: true });
        T(s, it.head, { x: x + 0.3, y: 2.95, w: w - 0.5, h: 0.7, fontSize: n > 3 ? 24 : 32, bold: true });
        T(s, it.body, { x: x + 0.3, y: 3.7, w: w - 0.5, h: 1.4, fontSize: 20 });
      });
      if (bot) s.addImage({ data: bot, x: 0.75, y: 5.5, w: 1.24, h: 1.4, altText: "guide" });
      if (d.footer) T(s, d.footer, { x: bot ? 2.25 : 0.6, y: 5.6, w: bot ? 10.4 : 12.1, h: 1.2, fontSize: 26, bold: true, color: C.text2, valign: "middle" });
    },
    async tiles(s, d) {
      const n = d.items.length;
      if (n <= 2) {
        for (const [i, it] of d.items.entries()) {
          const x = 0.6 + i * 6.2, withEx = !!it.example;
          await tile(s, { x, y: 1.55, w: 5.9, h: withEx ? 3.85 : 5.2, i: it.color ?? i, ic: it.icon, head: it.head, body: it.body, headSize: 28, bodySize: 25 });
          if (withEx) {
            box(s, x, 5.6, 5.9, 1.15, C.background2, "examples");
            T(s, [{ text: it.example_label + " ", options: { bold: true } }, { text: it.example }], { x: x + 0.25, y: 5.6, w: 5.4, h: 1.15, fontSize: 20, valign: "middle" });
          }
        }
        return;
      }
      const cols = n === 4 ? 2 : 3, rows = Math.ceil(n / cols), gap = cols === 2 ? 0.3 : 0.28;
      const w = (12.1 - gap * (cols - 1)) / cols, h = rows === 1 ? 5.2 : 2.45;
      for (const [i, it] of d.items.entries()) {
        await tile(s, { x: 0.6 + (i % cols) * (w + gap), y: 1.55 + Math.floor(i / cols) * 2.7, w, h, i: it.color ?? i, ic: it.icon, head: it.head, body: it.body, headSize: rows === 1 ? 26 : cols === 2 ? 28 : 20, bodySize: rows === 1 ? 24 : 20 });
      }
    },
    async panels(s, d) {
      // Two wide tiles and an optional narrow callout.
      const wide = d.callout ? 4.55 : 5.9;
      for (const [i, it] of d.items.entries()) {
        await tile(s, { x: 0.6 + i * (wide + 0.25), y: 1.55, w: wide, h: 5.2, i: it.color ?? [3, 0][i], ic: it.icon, head: it.head, body: it.body, headSize: 22, bodySize: 25 });
      }
      if (d.callout) {
        box(s, 10.2, 1.55, 2.5, 5.2, C.text1, "callout");
        T(s, d.callout.value, { x: 10.3, y: 2.1, w: 2.3, h: 1.5, fontSize: 80, bold: true, color: C.accent5, align: "center", valign: "middle" });
        T(s, d.callout.text, { x: 10.4, y: 3.9, w: 2.1, h: 2.4, fontSize: 20, color: C.background1, align: "center" });
      }
    },
    async flow(s, d) {
      box(s, 0.6, 1.5, 12.1, 1.75, C.background2, "definition");
      T(s, [{ text: d.term, options: { bold: true } }, { text: " \u2014 " + d.definition }], { x: 0.9, y: 1.62, w: 11.5, h: 1.5, fontSize: 22, valign: "middle" });
      const n = d.nodes.length, step = 8.72 / Math.max(n - 1, 1);
      for (const [i, node] of d.nodes.entries()) {
        const cx = 2.3 + i * step;
        dot(s, cx - 0.7, 3.55, 1.4, A[[0, 1, 2][i] ?? i]);
        s.addImage({ data: await icon(node.icon, calm ? "FFFFFF" : THEME.colors.dk1), x: cx - 0.36, y: 3.89, w: 0.72, h: 0.72, altText: node.label });
        T(s, node.label, { x: cx - 1.6, y: 5.05, w: 3.2, h: 0.5, fontSize: 20, bold: true, align: "center" });
        if (i < n - 1 && d.arrows !== false) s.addShape(pres.ShapeType.line, { x: cx + 0.95, y: 4.25, w: step - 1.9, h: 0, line: { color: C.text2, width: 3, endArrowType: "triangle" }, objectName: "arrow" });
      }
      if (d.footer) T(s, d.footer, { x: 0.6, y: 5.95, w: 12.1, h: 0.6, fontSize: 22, align: "center" });
    },
    async rows(s, d) {
      box(s, 0.6, 1.55, 4.1, 5.2, C.text1, "definition");
      T(s, d.term, { x: 0.9, y: 1.85, w: 3.5, h: 0.9, fontSize: 28, bold: true, color: C.accent5 });
      T(s, d.definition, { x: 0.9, y: 2.8, w: 3.5, h: 1.8, fontSize: 22, color: C.background1 });
      if (bot) s.addImage({ data: bot, x: 1.7, y: 4.65, w: 1.77, h: 2, altText: "guide" });
      const h = 5.2 / d.items.length;
      for (const [i, it] of d.items.entries()) {
        const y = 1.55 + i * h;
        box(s, 4.95, y, 7.75, h - 0.1, fill(i), "row");
        await badge(s, 5.1, y + (h - 0.1 - 0.7) / 2, 0.7, it.icon, i);
        T(s, it.text, { x: 6.0, y, w: 6.5, h: h - 0.1, fontSize: 22, bold: true, valign: "middle" });
      }
    },
    async spotlight(s, d) {
      dot(s, 0.8, 1.9, 3.5, C.accent6);
      s.addImage({ data: await icon(d.icon, "FFFFFF"), x: 1.6, y: 2.7, w: 1.9, h: 1.9, altText: d.term });
      if (d.caption) T(s, d.caption, { x: 0.6, y: 5.6, w: 3.9, h: 1.2, fontSize: 18, bold: true, color: C.text2, align: "center" });
      T(s, [{ text: d.term, options: { bold: true } }, { text: " \u2014 " + d.definition }], { x: 4.9, y: 1.6, w: 7.8, h: 1.75, fontSize: 24 });
      box(s, 4.9, 3.5, 7.8, 3.25, calm ? C.background2 : C.accent5, "questions");
      T(s, d.box_title, { x: 5.2, y: 3.68, w: 7.2, h: 0.6, fontSize: 24, bold: true });
      T(s, bullets(d.box_items), { x: 5.2, y: 4.4, w: 7.2, h: 2.15, fontSize: 24, paraSpaceAfter: 8 });
    },
    async stats(s, d) {
      const n = d.items.length, w = (12.1 - 0.28 * (n - 1)) / n;
      d.items.forEach((it, i) => {
        const x = 0.6 + i * (w + 0.28);
        T(s, it.value, { x, y: 1.9, w, h: 1.6, fontSize: 80, bold: true, color: calm ? C.accent5 : [C.accent1, C.accent5, C.accent3, C.accent4][i] ?? C.accent2 });
        T(s, it.text, { x, y: 3.7, w: w - 0.15, h: 2.6, fontSize: 24, color: C.background1 });
      });
    },
    async table(s, d) {
      const n = d.headers.length, colW = 12.1 / n;
      const cell = (text, color, extra = {}) => ({ text, options: { fill: { color }, color: C.text1, fontSize: 19, valign: "middle", margin: [0.03, 0.15, 0.03, 0.15], ...extra } });
      const heads = d.headers.map((h, i) => cell(h, calm ? C.background2 : [C.accent3, C.accent4, C.accent1][i] ?? C.accent2, { bold: true, fontSize: 24 }));
      const rowH = Math.min(0.74, 4.6 / d.rows.length);
      s.addTable([heads, ...d.rows.map((r) => r.map((t) => cell(t, C.background2)))], { x: 0.6, y: 1.5, w: 12.1, colW: Array(n).fill(colW), rowH: [0.62, ...d.rows.map(() => rowH)], border: { type: "solid", pt: 3, color: "FFFFFF" }, objectName: "table" });
    },
    async code(s, d) {
      // Program text on a dark panel, explanation beside it.
      box(s, 0.6, 1.55, 7.6, 5.2, C.text1, "code");
      T(s, d.code.join("\n"), { x: 0.9, y: 1.8, w: 7.0, h: 4.7, fontFace: "Courier New", fontSize: d.code_size || 22, color: C.background1 });
      box(s, 8.45, 1.55, 4.25, 5.2, C.background2, "explanation");
      T(s, bullets(d.points), { x: 8.7, y: 1.8, w: 3.8, h: 4.7, fontSize: 20, paraSpaceAfter: 10 });
    },
    async hub(s, d) {
      // Central idea with up to six surrounding cards.
      const cx = 6.665, cy = 4.15, n = d.nodes.length, perSide = Math.ceil(n / 2), cardW = 3.75, cardH = 1.5;
      const step = perSide > 1 ? (5.2 - cardH) / (perSide - 1) : 0;
      const place = d.nodes.map((node, i) => {
        const left = i < perSide;
        const k = left ? i : i - perSide;
        const y = perSide > 1 ? 1.55 + k * step : cy - cardH / 2;
        return { node, i, x: left ? 0.6 : 12.7 - cardW, y, left };
      });
      for (const p of place) link(s, cx, cy, p.left ? p.x + cardW : p.x, p.y + cardH / 2);
      dot(s, cx - 1.25, cy - 1.25, 2.5, C.text1);
      T(s, d.center, { x: cx - 1.1, y: cy - 0.9, w: 2.2, h: 1.8, fontSize: 18, bold: true, color: C.background1, align: "center", valign: "middle" });
      for (const { node, i, x, y } of place) {
        box(s, x, y, cardW, cardH, fill(i), "node");
        await badge(s, x + 0.15, y + 0.15, 0.62, node.icon, i);
        T(s, node.label, { x: x + 0.87, y: y + 0.12, w: cardW - 0.97, h: 0.68, fontSize: 18, bold: true, valign: "middle" });
        if (node.text) T(s, node.text, { x: x + 0.2, y: y + 0.82, w: cardW - 0.35, h: 0.62, fontSize: 15 });
      }
    },
    async timeline(s, d) {
      const n = d.items.length, gap = 12.1 / n, y = 3.1, dark = d.dark;
      s.addShape(pres.ShapeType.line, { x: 0.6, y, w: 12.1, h: 0, line: { color: dark ? C.background1 : C.text2, width: 3 }, objectName: "axis" });
      d.items.forEach((it, i) => {
        const x = 0.6 + i * gap, w = gap - 0.25;
        dot(s, x + 0.05, y - 0.17, 0.34, A[i % 6]);
        T(s, it.value, { x, y: 1.75, w, h: 1, fontSize: 46, bold: true, color: dark ? C.accent5 : C.text2, valign: "bottom" });
        T(s, it.text, { x, y: 3.5, w, h: 2.9, fontSize: 22, color: dark ? C.background1 : C.text1 });
      });
    },
    async tree(s, d) {
      const n = d.children.length, gap = 0.28, w = (12.1 - gap * (n - 1)) / n, rootW = 6.4, rootX = 6.665 - rootW / 2, top = 2.75;
      d.children.forEach((c, i) => link(s, 6.665, 2.4, 0.6 + i * (w + gap) + w / 2, top));
      box(s, rootX, 1.5, rootW, 0.95, C.text1, "root");
      T(s, d.root, { x: rootX + 0.2, y: 1.5, w: rootW - 0.4, h: 0.95, fontSize: 21, bold: true, color: C.background1, align: "center", valign: "middle" });
      d.children.forEach((c, i) => {
        const x = 0.6 + i * (w + gap);
        box(s, x, top, w, 4.0, fill(c.color ?? i), "branch");
        T(s, c.head, { x: x + 0.25, y: top + 0.15, w: w - 0.5, h: 0.65, fontSize: 24, bold: true, valign: "middle" });
        if (c.text) T(s, c.text, { x: x + 0.25, y: top + 0.85, w: w - 0.5, h: 3.0, fontSize: 19 });
        if (c.items) T(s, bullets(c.items), { x: x + 0.25, y: top + 0.85, w: w - 0.5, h: 3.05, fontSize: 19, paraSpaceAfter: 4 });
      });
    },
    async array(s, d) {
      const n = d.values.length, size = Math.min(1.4, 11 / n), x0 = 6.665 - (n * size) / 2;
      T(s, d.name, { x: x0 - 1.0, y: 2.35, w: 0.9, h: size, fontFace: "Courier New", fontSize: 28, bold: true, align: "right", valign: "middle" });
      d.values.forEach((v, i) => {
        const x = x0 + i * size;
        s.addShape(pres.ShapeType.rect, { x, y: 2.35, w: size, h: size, fill: { color: C.background2 }, line: { color: C.text2, width: 1.5 }, objectName: "cell" });
        T(s, String(v), { x, y: 2.35, w: size, h: size, fontFace: "Courier New", fontSize: 22, bold: true, align: "center", valign: "middle" });
        T(s, String(i), { x, y: 1.75, w: size, h: 0.5, fontSize: 18, color: C.text2, align: "center", valign: "middle" });
      });
      if (d.index_label) T(s, d.index_label, { x: 0.6, y: 1.75, w: Math.max(x0 - 0.7, 1), h: 0.5, fontSize: 18, color: C.text2, align: "right", valign: "middle" });
      box(s, 0.6, 4.2, 12.1, 2.55, C.background2, "explanation");
      T(s, bullets(d.points), { x: 0.9, y: 4.4, w: 11.5, h: 2.2, fontSize: 21, paraSpaceAfter: 8 });
    },
    async array_ops(s, d) {
      const size = 0.6, h = 5.2 / d.rows.length;
      const cells = (values, x, y, marks, color) => values.forEach((v, i) => {
        const on = (marks || []).includes(i);
        s.addShape(pres.ShapeType.rect, { x: x + i * size, y, w: size, h: size, fill: { color: on ? color : C.background2 }, line: { color: C.text2, width: 1 }, objectName: "cell" });
        T(s, String(v), { x: x + i * size, y, w: size, h: size, fontFace: "Courier New", fontSize: 18, bold: true, align: "center", valign: "middle", color: on ? C.background1 : C.text1 });
      });
      d.rows.forEach((r, i) => {
        const y = 1.55 + i * h + (h - size) / 2;
        T(s, r.code, { x: 0.6, y, w: 3.6, h: size, fontFace: "Courier New", fontSize: 20, bold: true, valign: "middle" });
        cells(r.before, 4.3, y, r.gone, C.accent4);
        s.addShape(pres.ShapeType.line, { x: 7.5, y: y + size / 2, w: 0.85, h: 0, line: { color: C.text2, width: 2.5, endArrowType: "triangle" }, objectName: "arrow" });
        cells(r.after, 8.6, y, r.mark, C.accent3);
      });
    },
    async pipeline(s, d) {
      const n = d.steps.length, gap = 0.5, w = (12.1 - gap * (n - 1)) / n, y = 1.6, h = d.footer ? 3.9 : 5.1;
      for (const [i, st] of d.steps.entries()) {
        const x = 0.6 + i * (w + gap);
        box(s, x, y, w, h, fill(i), "step");
        if (st.icon) await badge(s, x + 0.22, y + 0.2, 0.75, st.icon, i);
        const ty = st.icon ? y + 1.05 : y + 0.25;
        T(s, st.title, { x: x + 0.22, y: ty, w: w - 0.4, h: 0.75, fontSize: st.code ? 19 : 23, fontFace: st.code ? "Courier New" : undefined, bold: true, valign: "middle" });
        T(s, st.text, { x: x + 0.22, y: ty + 0.8, w: w - 0.4, h: 1.2, fontSize: 19 });
        if (st.value) T(s, st.value, { x: x + 0.22, y: y + h - 1.15, w: w - 0.4, h: 1, fontFace: "Courier New", fontSize: 15, bold: true, valign: "bottom" });
        if (i < n - 1) s.addShape(pres.ShapeType.line, { x: x + w + 0.05, y: y + h / 2, w: gap - 0.1, h: 0, line: { color: C.text2, width: 3, endArrowType: "triangle" }, objectName: "arrow" });
      }
      if (d.footer) {
        box(s, 0.6, 5.7, 12.1, 1.05, C.text1, "footer");
        T(s, d.footer, { x: 0.9, y: 5.7, w: 11.5, h: 1.05, fontFace: d.footer_code ? "Courier New" : undefined, fontSize: 20, bold: true, color: C.background1, valign: "middle", align: "center" });
      }
    },
    async numbered(s, d) {
      const perColumn = d.items.length <= 4 ? 2 : 3, cardH = perColumn === 2 ? 2.5 : 1.6, rowStep = perColumn === 2 ? 2.7 : 1.8;
      d.items.forEach((t, i) => {
        const y = 1.5 + (i % perColumn) * rowStep, x = 0.6 + Math.floor(i / perColumn) * 6.2, dy = (cardH - 0.8) / 2;
        box(s, x, y, 5.9, cardH, fill(i), "item");
        dot(s, x + 0.2, y + dy, 0.8, calm ? A[i % 6] : C.background1);
        T(s, String(i + 1), { x: x + 0.2, y: y + dy, w: 0.8, h: 0.8, fontSize: 30, bold: true, align: "center", valign: "middle", color: calm ? C.background1 : C.text1 });
        T(s, t, { x: x + 1.2, y: y + 0.08, w: 4.5, h: cardH - 0.16, fontSize: 21, bold: true, valign: "middle" });
      });
    },
    async steps(s, d) {
      d.steps.forEach((t, i) => {
        const y = 1.5 + i * 0.88;
        dot(s, 0.6, y + 0.05, 0.68, A[i % 6]);
        T(s, String(i + 1), { x: 0.6, y: y + 0.05, w: 0.68, h: 0.68, fontSize: 24, bold: true, align: "center", valign: "middle", color: calm ? C.background1 : C.text1 });
        T(s, t, { x: 1.5, y, w: 6.9, h: 0.8, fontSize: 21, valign: "middle" });
      });
      box(s, 8.7, 1.55, 4, 5.2, C.background2, "note");
      s.addImage({ data: await icon(d.note_icon || "FaDesktop", THEME.colors.dk2), x: 10.2, y: 1.8, w: 1, h: 1, altText: "note" });
      const lines = [{ text: d.note_title, options: { bold: true, breakLine: true, fontSize: 24 } }, ...d.note_lines.map((t) => ({ text: t, options: { breakLine: true } }))];
      if (d.note_accent) lines.push({ text: " ", options: { breakLine: true, fontSize: 10 } }, { text: d.note_accent, options: { bold: true, color: C.text2 } });
      T(s, lines, { x: 9, y: 3, w: 3.4, h: 3.5, fontSize: 20, align: "center" });
    },
    async summary(s, d) {
      await tile(s, { x: 0.6, y: 1.55, w: 6.6, h: 5.2, i: 2, ic: "FaCheck", head: d.left_title, headSize: 28 });
      T(s, bullets(d.left_items), { x: 0.9, y: 2.75, w: 6, h: 3.8, fontSize: 24, paraSpaceAfter: 10 });
      await tile(s, { x: 7.45, y: 1.55, w: 5.25, h: 5.2, i: 4, ic: "FaQuestion", head: d.right_title, headSize: 28 });
      T(s, bullets(d.right_items, true), { x: 7.75, y: 2.75, w: 4.7, h: 3.8, fontSize: 24, paraSpaceAfter: 10 });
    },
    async closing(s, d) {
      d.tasks.forEach((t, i) => {
        const y = 1.65 + i * 1.3;
        dot(s, 0.6, y + 0.1, 0.85, A[i % 6]);
        T(s, String(i + 1), { x: 0.6, y: y + 0.1, w: 0.85, h: 0.85, fontSize: 30, bold: true, align: "center", valign: "middle", color: calm ? C.background1 : C.text1 });
        T(s, t, { x: 1.75, y, w: bot ? 7.1 : 10.9, h: 1.1, fontSize: 25, color: C.background1, valign: "middle" });
      });
      if (bot) s.addImage({ data: bot, x: 9.5, y: 1.5, w: 2.83, h: 3.2, altText: "guide" });
      T(s, d.thanks, { x: 0.6, y: 5.75, w: 12.1, h: 1, fontSize: 44, bold: true, color: C.accent5, align: "center", valign: "middle" });
    },
  };

  const masters = { title: "TITLE", stats: "DARK", closing: "DARK" };
  const master = (d) => (d.type === "timeline" && d.dark ? "DARK" : masters[d.type] || "CONTENT");
  let section = null;
  for (const d of data.slides) {
    if (!layouts[d.type]) throw new Error("Unknown slide type: " + d.type);
    if (d.section && d.section !== section) {
      section = d.section;
      pres.addSection({ title: section });
    }
    const masterName = master(d);
    const s = pres.addSlide({ masterName, sectionTitle: section || undefined });
    if (masterName !== "TITLE") s.addText(d.title, { placeholder: "title" });
    await layouts[d.type](s, d);
    if (d.notes) s.addNotes(d.notes);
  }
  await pres.writeFile({ fileName: out });
  await applyTheme(out, THEME);
  console.log("deck ok,", data.slides.length, "slides");
})().catch((e) => { console.error(e); process.exit(1); });
