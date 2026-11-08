// Shared theme, original artwork and theme writer for the deck builders.
const fs = require("fs");
const path = require("path");
const React = require("react");
const { renderToStaticMarkup } = require("react-dom/server");
const sharp = require("sharp");
const fa = require("react-icons/fa");

const THEMES = {
  bright: {
    name: "Bright lesson",
    colors: {
      dk1: "241049", lt1: "FFFFFF", dk2: "4A2A8F", lt2: "F1ECFB",
      accent1: "2EA7FF", accent2: "FF8A00", accent3: "00BFA6",
      accent4: "FF4F8B", accent5: "FFD23F", accent6: "8A63F0",
      hlink: "2EA7FF", folHlink: "8A63F0",
    },
  },
  calm: {
    name: "Calm lesson",
    colors: {
      dk1: "1F2A44", lt1: "FFFFFF", dk2: "33507A", lt2: "EDF1F7",
      accent1: "2F6DB5", accent2: "C2702A", accent3: "2A8577",
      accent4: "A8476A", accent5: "E2B33C", accent6: "6657A8",
      hlink: "2F6DB5", folHlink: "6657A8",
    },
  },
};

function themeFor(name) {
  const base = THEMES[name] || THEMES.bright;
  return { ...base, headFontFace: "Calibri", bodyFontFace: "Calibri" };
}

async function icon(name, color = "241049", size = 256) {
  const Component = fa[name] || fa.FaStar;
  const svg = renderToStaticMarkup(React.createElement(Component, { color: "#" + color, size }));
  const buf = await sharp(Buffer.from(svg))
    .resize(size, size, { fit: "contain", background: { r: 0, g: 0, b: 0, alpha: 0 } })
    .png().toBuffer();
  return "image/png;base64," + buf.toString("base64");
}

// Original character: a friendly blue robot guide.
async function robot(size = 600) {
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 340" width="300" height="340">
  <line x1="150" y1="50" x2="150" y2="18" stroke="#FFD23F" stroke-width="8" stroke-linecap="round"/>
  <circle cx="150" cy="16" r="13" fill="#FF4F8B"/>
  <rect x="58" y="50" width="184" height="136" rx="38" fill="#2EA7FF"/>
  <rect x="34" y="96" width="26" height="50" rx="11" fill="#FF8A00"/>
  <rect x="240" y="96" width="26" height="50" rx="11" fill="#FF8A00"/>
  <rect x="82" y="78" width="136" height="74" rx="26" fill="#241049"/>
  <circle cx="120" cy="112" r="15" fill="#00BFA6"/><circle cx="180" cy="112" r="15" fill="#00BFA6"/>
  <path d="M124 136 Q150 152 176 136" stroke="#FFFFFF" stroke-width="6" fill="none" stroke-linecap="round"/>
  <rect x="86" y="196" width="128" height="102" rx="26" fill="#2EA7FF"/>
  <rect x="50" y="206" width="30" height="72" rx="15" fill="#FF8A00"/>
  <rect x="220" y="206" width="30" height="72" rx="15" fill="#FF8A00"/>
  <path d="M150 214 L184 226 V252 C184 272 168 284 150 290 C132 284 116 272 116 252 V226 Z" fill="#FFD23F"/>
  <path d="M136 250 L148 262 L168 238" stroke="#241049" stroke-width="7" fill="none" stroke-linecap="round" stroke-linejoin="round"/>
  <rect x="104" y="298" width="36" height="32" rx="10" fill="#241049"/>
  <rect x="160" y="298" width="36" height="32" rx="10" fill="#241049"/>
  </svg>`;
  const buf = await sharp(Buffer.from(svg), { density: 300 }).resize({ height: size }).png().toBuffer();
  return "image/png;base64," + buf.toString("base64");
}

// pptxgenjs cannot write theme colors, so they are written into the saved file.
async function applyTheme(file, theme) {
  const JSZip = require(require.resolve("jszip", { paths: [path.dirname(require.resolve("pptxgenjs"))] }));
  const zip = await JSZip.loadAsync(fs.readFileSync(file));
  for (const name of Object.keys(zip.files).filter((n) => /^ppt\/theme\/theme\d+\.xml$/.test(n))) {
    let xml = await zip.file(name).async("string");
    for (const [key, value] of Object.entries(theme.colors)) {
      xml = xml.replace(new RegExp(`<a:${key}>.*?</a:${key}>`, "s"), `<a:${key}><a:srgbClr val="${value}"/></a:${key}>`);
    }
    zip.file(name, xml);
  }
  fs.writeFileSync(file, await zip.generateAsync({ type: "nodebuffer", compression: "DEFLATE" }));
}

module.exports = { themeFor, icon, robot, applyTheme };
