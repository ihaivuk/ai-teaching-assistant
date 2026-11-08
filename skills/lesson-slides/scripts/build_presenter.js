#!/usr/bin/env node
// Presenter notes as a table: slide thumbnail, short text.
// Usage: node build_presenter.js notes.json thumbs_dir out.docx
// thumbs_dir holds slide-NN.jpg rendered from the deck.
// JSON: { "header_lines": [], "title": "", "key_title": "", "key_points": [""], "columns": ["", ""], "rows": [""] }  (one text per slide)
const fs = require("fs");
const path = require("path");
const { D, Title, H1, Item, cell, textCell, headerLines, save, FULL } = require("../../lesson-core/scripts/docx_common");
const { Paragraph, ImageRun, Table, TableRow, WidthType, VerticalAlign } = D;

(async () => {
  const [input, dir, out] = process.argv.slice(2);
  const data = JSON.parse(fs.readFileSync(input, "utf8"));
  const thumbs = fs.readdirSync(dir).filter((f) => /^slide-\d+\.jpg$/.test(f)).sort();
  if (thumbs.length !== data.rows.length) throw new Error(`${thumbs.length} thumbnails, ${data.rows.length} texts`);
  const left = 3200, right = FULL - left;
  const rows = [new TableRow({ tableHeader: true, children: [textCell(data.columns[0], left, { bold: true, fill: "F1ECFB" }), textCell(data.columns[1], right, { bold: true, fill: "F1ECFB" })] })];
  data.rows.forEach((text, i) => {
    const image = new ImageRun({ type: "jpg", data: fs.readFileSync(path.join(dir, thumbs[i])), transformation: { width: 192, height: 108 }, altText: { title: String(i + 1), description: String(i + 1), name: "slide" + (i + 1) } });
    rows.push(new TableRow({ cantSplit: true, children: [cell([new Paragraph({ spacing: { after: 0 }, children: [image] })], left), textCell(text, right, { verticalAlign: VerticalAlign.CENTER })] }));
  });
  const key = data.key_points ? [H1(data.key_title), ...data.key_points.map((t) => Item(t, "bullet"))] : [];
  await save(out, [...headerLines(data.header_lines), Title(data.title), ...key, new Table({ width: { size: FULL, type: WidthType.DXA }, columnWidths: [left, right], rows })], { bodySize: 22, margin: 850 });
})().catch((e) => { console.error(e); process.exit(1); });
