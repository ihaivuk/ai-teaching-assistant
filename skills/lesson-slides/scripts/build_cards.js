#!/usr/bin/env node
// Build flash cards: odd slide = question, even slide = answer.
// Usage: node build_cards.js cards.json out.pptx
// JSON: { "title", "theme", "mascot", "counter": "{n} / {total}", "cards": [{ "q", "a" }] }
const fs = require("fs");
const pptxgen = require("pptxgenjs");
const { themeFor, robot, applyTheme } = require("./lib");

(async () => {
  const [input, out] = process.argv.slice(2);
  const data = JSON.parse(fs.readFileSync(input, "utf8"));
  const THEME = themeFor(data.theme);
  const pres = new pptxgen();
  pres.layout = "LAYOUT_WIDE";
  pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
  pres.title = data.title || "";
  const C = pres.SchemeColor;
  const A = [C.accent1, C.accent2, C.accent3, C.accent4, C.accent5, C.accent6];
  const ph = (o) => ({ placeholder: { options: { name: "title", type: "title", margin: 0, color: C.text1, ...o }, text: "" } });
  const qw = data.mascot ? 7.6 : 11.5;
  pres.defineSlideMaster({ title: "QUESTION", background: { color: C.background1 }, objects: [ph({ x: 0.9, y: 1.5, w: qw, h: 4.3, fontSize: 40, bold: true, align: "left", valign: "middle" })] });
  pres.defineSlideMaster({ title: "ANSWER", background: { color: C.background1 }, objects: [ph({ x: 1.4, y: 1.3, w: 10.5, h: 4.6, fontSize: 34, align: "center", valign: "middle" })] });
  const bot = data.mascot ? await robot() : null;
  pres.addSection({ title: "Cards" });
  const total = data.cards.length;
  const counter = (s, i) => s.addText(data.counter.replace("{n}", i + 1).replace("{total}", total), { isTextBox: true, x: 0.9, y: 6.2, w: 11.5, h: 0.5, fontSize: 20, color: C.text1, margin: 0, align: "right", valign: "middle" });
  data.cards.forEach(({ q, a }, i) => {
    const color = A[i % A.length];
    const qs = pres.addSlide({ masterName: "QUESTION", sectionTitle: "Cards" });
    qs.background = { color };
    qs.addText(q, { placeholder: "title" });
    if (bot) {
      qs.addShape(pres.ShapeType.ellipse, { x: 8.95, y: 1.45, w: 3.8, h: 4.2, fill: { color: C.background1 }, line: { color: C.background1, width: 0 }, objectName: "robot backdrop" });
      qs.addImage({ data: bot, x: 9.3, y: 1.8, w: 3.09, h: 3.5, altText: "guide" });
    }
    counter(qs, i);
    const as = pres.addSlide({ masterName: "ANSWER", sectionTitle: "Cards" });
    as.addShape(pres.ShapeType.rect, { x: 0.45, y: 0.45, w: 12.43, h: 6.6, fill: { color: C.background1 }, line: { color, width: 10 }, objectName: "card frame" });
    as.addText(a, { placeholder: "title" });
    counter(as, i);
  });
  await pres.writeFile({ fileName: out });
  await applyTheme(out, THEME);
  console.log("cards ok,", total * 2, "slides");
})().catch((e) => { console.error(e); process.exit(1); });
