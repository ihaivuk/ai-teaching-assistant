// Shared styles and helpers for the docx artifacts.
const fs = require("fs");
const D = require("docx");
const { Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, WidthType, ShadingType, LevelFormat, AlignmentType, HeadingLevel, BorderStyle } = D;

const FONT = "Calibri";
const FULL = 9638; // A4 text width at 2 cm margins, DXA

function styles(bodySize = 24) {
  return { default: {
    document: { run: { font: FONT, size: bodySize }, paragraph: { spacing: { after: 80 } } },
    title: { run: { font: FONT, size: 36, bold: true, color: "241049" }, paragraph: { spacing: { before: 0, after: 120 }, keepNext: true } },
    heading1: { run: { font: FONT, size: 28, bold: true, color: "4A2A8F" }, paragraph: { spacing: { before: 160, after: 80 }, keepNext: true } },
  } };
}
const numbering = (count) => ({ config: [
  { reference: "bullet", levels: [{ level: 0, format: LevelFormat.BULLET, text: "\u2022", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 400, hanging: 260 } } } }] },
  ...Array.from({ length: count }, (_, i) => ({ reference: "num" + i, levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "%1.", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 440, hanging: 340 } } } }] })),
] });
const page = (margin = 1134) => ({ page: { size: { width: 11906, height: 16838 }, margin: { top: margin, bottom: margin, left: margin, right: margin } } });
const Title = (t) => new Paragraph({ heading: HeadingLevel.TITLE, children: [new TextRun(t)] });
const H1 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun(t)] });
// Text runs with every http(s) address turned into a clickable link (trailing punctuation stays text).
const URL_RE = /https?:\/\/[^\s<>"]*[^\s<>".,;:!?)\]]/g;
function runs(t, o = {}) {
  const out = [];
  let last = 0;
  for (const m of String(t).matchAll(URL_RE)) {
    if (m.index > last) out.push(new TextRun({ text: t.slice(last, m.index), ...o }));
    out.push(new D.ExternalHyperlink({ link: m[0], children: [new TextRun({ text: m[0], ...o, color: "0563C1", underline: {} })] }));
    last = m.index + m[0].length;
  }
  if (last < String(t).length || !out.length) out.push(new TextRun({ text: String(t).slice(last), ...o }));
  return out;
}
const P = (t, o = {}) => new Paragraph({ children: runs(t, o) });
const Item = (t, ref) => new Paragraph({ numbering: { reference: ref, level: 0 }, children: runs(t) });
const line = { style: BorderStyle.SINGLE, size: 4, color: "BBB3D6" };
const borders = { top: line, bottom: line, left: line, right: line };

function cell(children, width, o = {}) {
  return new TableCell({ width: { size: width, type: WidthType.DXA }, borders: o.borders || borders, margins: { top: 60, bottom: 60, left: 100, right: 100 },
    verticalAlign: o.verticalAlign, shading: o.fill ? { type: ShadingType.CLEAR, fill: o.fill, color: "auto" } : undefined, children });
}
const textCell = (t, width, o = {}) => cell([new Paragraph({ spacing: { after: 0 }, children: [new TextRun({ text: t, bold: !!o.bold })] })], width, o);

function simpleTable(widths, rows) {
  return new Table({ width: { size: widths.reduce((a, b) => a + b), type: WidthType.DXA }, columnWidths: widths,
    rows: rows.map((r, i) => new TableRow({ tableHeader: i === 0, cantSplit: true, children: r.map((t, j) => textCell(t, widths[j], i === 0 ? { bold: true, fill: "F1ECFB" } : {})) })) });
}
const headerLines = (lines) => (lines || []).map((t) => P(t, { size: 22 }));

async function save(out, children, o = {}) {
  const doc = new Document({ styles: styles(o.bodySize), numbering: numbering(o.lists || 8), sections: [{ properties: page(o.margin), children }] });
  fs.writeFileSync(out, await Packer.toBuffer(doc));
  console.log("ok", out);
}

module.exports = { D, FULL, Title, H1, P, Item, runs, cell, textCell, simpleTable, headerLines, save, borders };
