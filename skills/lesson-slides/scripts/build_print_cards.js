#!/usr/bin/env node
// Printable cards: question and answer side by side, dashed cutting lines.
// Usage: node build_print_cards.js cards.json out.docx
// JSON: { "header_lines": [], "cards": [{ "q", "a" }] }
const fs = require("fs");
const { D, cell, headerLines, save, FULL } = require("../../lesson-core/scripts/docx_common");
const { Paragraph, TextRun, Table, TableRow, WidthType, BorderStyle, VerticalAlign, AlignmentType } = D;

(async () => {
  const [input, out] = process.argv.slice(2);
  const data = JSON.parse(fs.readFileSync(input, "utf8"));
  const cut = { style: BorderStyle.DASHED, size: 8, color: "888888" };
  const borders = { top: cut, bottom: cut, left: cut, right: cut };
  const width = Math.floor(FULL / 2);
  const face = (text, bold) => cell([new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 120, after: 120 }, children: [new TextRun({ text, bold, size: 26 })] })], width, { borders, verticalAlign: VerticalAlign.CENTER });
  const rows = data.cards.map(({ q, a }) => new TableRow({ cantSplit: true, height: { value: 1300, rule: "atLeast" }, children: [face(q, true), face(a, false)] }));
  await save(out, [...headerLines(data.header_lines), new Table({ width: { size: width * 2, type: WidthType.DXA }, columnWidths: [width, width], rows })], { margin: 850 });
})().catch((e) => { console.error(e); process.exit(1); });
