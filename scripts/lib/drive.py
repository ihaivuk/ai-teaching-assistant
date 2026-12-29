"""One-way copies iCloud -> Google Drive: settings of data/config/drive-copy.md, states of the files, copying.

The rules and the states are described in scripts/drive_sync.py (copies of the days); also used by
evacuation_lists.py, test_links.py and gforms.py, which copy their own files right after writing them.
"""
import fnmatch
import glob
import io
import re
import shutil
import unicodedata
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

import lessons as L
from lib import storage as ST

CONFIG = L.DATA / "config/drive-copy.md"
TOLERANCE = 2.0          # seconds: file systems round modification times
COPY = ("new", "updated")
REPORT = ("conflict", "extra", "cloud")


def settings():
    """(front matter, read-me text) of data/config/drive-copy.md."""
    text = CONFIG.read_text(encoding="utf-8")
    m = re.search(r"^```[a-z]*\n(.*?)^```", text, re.S | re.M)
    return L.frontmatter(text), (m[1] if m else "")


def find_drive(fm):
    """Copies folder in the first existing parent candidate (it may not exist yet), or None."""
    for pattern in fm.get("parent_candidates", []):
        for hit in sorted(glob.glob(str(ST.candidate_path(pattern)))):
            if Path(hit).is_dir():
                return Path(hit) / fm["folder"]
    return None


def skipped(name, patterns):
    return any(fnmatch.fnmatch(name, p) for p in patterns)


def compare(src, dst):
    """State of one source file against its Drive copy."""
    if not dst.exists():
        return "new"
    s, d = src.stat(), dst.stat()
    if d.st_mtime > s.st_mtime + TOLERANCE:
        return "conflict"
    if abs(d.st_mtime - s.st_mtime) <= TOLERANCE:
        return "same" if d.st_size == s.st_size else "conflict"
    return "updated"


def plan_file(src, dst):
    return [{"state": compare(src, dst), "src": src, "dst": dst}]


def plan_folder(src_dir, dst_dir, patterns, exclude=()):
    """States of every file of a folder (recursive) and of files only on Drive.
    exclude: names of files at the top of the folder and of folders anywhere in it that are left out."""
    items, seen = [], set()
    for src in sorted(p for p in Path(src_dir).rglob("*") if p.is_file()):
        rel = src.relative_to(src_dir)
        if exclude and (skipped(rel.parts[0], exclude) or any(skipped(d, exclude) for d in rel.parts[:-1])):
            continue
        real = ST.placeholder(src.name)
        if real:
            seen.add(rel.with_name(real))
            items.append({"state": "cloud", "src": src, "dst": dst_dir / rel.with_name(real)})
            continue
        if skipped(src.name, patterns):
            continue
        seen.add(rel)
        if ST.is_dataless(src):
            items.append({"state": "cloud", "src": src, "dst": dst_dir / rel})
            continue
        items.append({"state": compare(src, dst_dir / rel), "src": src, "dst": dst_dir / rel})
    if Path(dst_dir).is_dir():
        for dst in sorted(p for p in Path(dst_dir).rglob("*") if p.is_file()):
            rel = dst.relative_to(dst_dir)
            if exclude and any(skipped(part, exclude) for part in rel.parts):
                continue
            if rel not in seen and not skipped(dst.name, patterns):
                items.append({"state": "extra", "src": None, "dst": dst})
    return items


def apply(items):
    for i in items:
        if i["state"] in COPY:
            i["dst"].parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(i["src"], i["dst"])

DOCX_TYPES = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Override PartName="/word/document.xml" '
    'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
    '<Override PartName="/word/styles.xml" '
    'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
    '<Override PartName="/word/numbering.xml" '
    'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.numbering+xml"/>'
    '</Types>')
DOCX_RELS = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" Target="word/document.xml" '
    'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"/>'
    '</Relationships>')
DOCX_DOC_RELS = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" Target="styles.xml" '
    'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles"/>'
    '<Relationship Id="rId2" Target="numbering.xml" '
    'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/numbering"/>'
    '</Relationships>')
W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
DOCX_STYLES = (
    f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:styles {W}>'
    '<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Arial" w:hAnsi="Arial" w:cs="Arial"/>'
    '<w:sz w:val="24"/><w:szCs w:val="24"/><w:lang w:val="uk-UA"/></w:rPr></w:rPrDefault>'
    '<w:pPrDefault><w:pPr><w:spacing w:after="120" w:line="276" w:lineRule="auto"/></w:pPr></w:pPrDefault>'
    '</w:docDefaults></w:styles>')
BULLET = chr(0x2022)
DOCX_NUMBERING = (
    f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:numbering {W}>'
    '<w:abstractNum w:abstractNumId="0"><w:multiLevelType w:val="singleLevel"/>'
    f'<w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="bullet"/><w:lvlText w:val="{BULLET}"/>'
    '<w:lvlJc w:val="left"/><w:pPr><w:ind w:left="400" w:hanging="300"/></w:pPr>'
    '<w:rPr><w:rFonts w:ascii="Arial" w:hAnsi="Arial" w:cs="Arial"/></w:rPr></w:lvl></w:abstractNum>'
    '<w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num></w:numbering>')
ZIP_TIME = (2026, 1, 1, 0, 0, 0)   # fixed, so the same text gives the same bytes


def docx_paragraphs(text):
    """[(kind, text)] of the read-me markup: title, heading, item, para."""
    out, para = [], []

    def flush():
        if para:
            out.append(("para", " ".join(para)))
            para.clear()
    for raw in text.splitlines():
        line = raw.strip()
        for mark, kind in (("# ", "title"), ("## ", "heading"), ("- ", "item")):
            if line.startswith(mark):
                flush()
                out.append((kind, line[len(mark):].strip()))
                break
        else:
            if line:
                para.append(line)
            else:
                flush()
    flush()
    return out


def docx_paragraph(kind, text):
    """One w:p; formatting is set on the paragraph itself (some viewers ignore style defaults)."""
    after, size, bold = {"title": (240, 34, True), "heading": (80, 27, True),
                         "item": (60, 24, False)}.get(kind, (120, 24, False))
    ppr = '<w:keepNext/>' if kind == "heading" else ""
    if kind == "item":
        ppr += '<w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr>'
    ppr += (f'<w:spacing w:before="{240 if kind == "heading" else 0}" w:after="{after}" '
            'w:line="276" w:lineRule="auto"/>')
    if kind == "item":
        ppr += '<w:ind w:left="400" w:hanging="300"/>'
    rpr = ('<w:rFonts w:ascii="Arial" w:hAnsi="Arial" w:cs="Arial"/>' + ("<w:b/>" if bold else "")
           + f'<w:sz w:val="{size}"/><w:szCs w:val="{size}"/>')
    return (f'<w:p><w:pPr>{ppr}</w:pPr><w:r><w:rPr>{rpr}</w:rPr>'
            f'<w:t xml:space="preserve">{escape(text)}</w:t></w:r></w:p>')


def readme_docx(text):
    """Bytes of a small Word file with the read-me text."""
    body = "".join(docx_paragraph(k, t) for k, t in docx_paragraphs(text))
    document = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document {W}><w:body>{body}'
                '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
                '<w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1418" w:header="709" '
                'w:footer="709" w:gutter="0"/></w:sectPr></w:body></w:document>')
    parts = [("[Content_Types].xml", DOCX_TYPES), ("_rels/.rels", DOCX_RELS),
             ("word/_rels/document.xml.rels", DOCX_DOC_RELS), ("word/styles.xml", DOCX_STYLES),
             ("word/numbering.xml", DOCX_NUMBERING),
             ("word/document.xml", document)]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, xml in parts:
            z.writestr(zipfile.ZipInfo(name, ZIP_TIME), xml.encode("utf-8"), zipfile.ZIP_DEFLATED)
    return buf.getvalue()


def readme_bytes(name, text):
    return readme_docx(text) if name.lower().endswith(".docx") else text.encode("utf-8")


def write_readme(drive, fm, text):
    """Create or refresh the read-me file of the copies folder; True if written."""
    name = fm.get("readme")
    if not name or not text:
        return False
    path, data = drive / name, readme_bytes(name, text)
    if path.exists() and path.read_bytes() == data:
        return False
    drive.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return True


def evacuation_folder(root, sem):
    """The evacuation lists folder of a semester in the root (storage.md evacuation_dir), or None."""
    pattern = ST.storage()[0].get("evacuation_dir")
    return Path(root) / pattern.format(semester=sem) if pattern else None


def plan_evacuation(sem, root, drive, patterns):
    """States of the evacuation lists of a semester against their Drive copies, or None (no folder in iCloud)."""
    folder = evacuation_folder(root, sem)
    if not folder or not folder.is_dir():
        return None
    return plan_folder(folder, Path(drive) / folder.relative_to(root), patterns)


def plan_test_docs(sem, root, drive):
    """States of the notes and board files of the family and individual tests of a semester against their Drive
    copies (nothing else of a test folder), or None (no such tests in iCloud). A file only on Drive: extra."""
    fm, artifacts = ST.storage()
    names = {n for n in (fm.get("test_note_file"), Path(artifacts.get("test_board", {}).get("file") or "").name) if n}
    nfc = lambda p: unicodedata.normalize("NFC", p.as_posix())   # names may come back decomposed
    names = {unicodedata.normalize("NFC", n) for n in names}
    items, found = [], False
    for key in ("family_tests_dir", "individual_tests_dir"):
        if not fm.get(key):
            continue
        rel = fm[key].split("/grade-")[0].format(semester=sem)
        top, copies, seen = Path(root) / rel, Path(drive) / rel, set()
        if not top.is_dir():
            continue
        found = True
        for src in sorted(p for p in top.rglob("*") if p.is_file()):
            real = ST.placeholder(src.name)
            if unicodedata.normalize("NFC", real or src.name) not in names:
                continue
            path = src.relative_to(top).with_name(real or src.name)
            seen.add(nfc(path))
            items.append({"state": "cloud" if real or ST.is_dataless(src) else compare(src, copies / path), "src": src, "dst": copies / path})
        for dst in sorted(p for p in copies.rglob("*") if p.is_file()) if copies.is_dir() else []:
            if unicodedata.normalize("NFC", dst.name) in names and nfc(dst.relative_to(copies)) not in seen:
                items.append({"state": "extra", "src": None, "dst": dst})
    return items if found else None


def copy_test_docs(sem, drive=None, root=None):
    """Copy the notes and board files of a semester now (after one was written). Returns printable lines."""
    fm, readme = settings()
    drive, root = drive or find_drive(fm), root or ST.find_root()
    if drive is None or root is None:
        return ["Google Drive folder not found (data/config/drive-copy.md): not copied; drive_sync.py copies them later"]
    items = plan_test_docs(sem, root, drive) or []
    apply(items)
    write_readme(drive, fm, readme)
    return [f"Google Drive, test notes and board files: {summary(items) or 'nothing to copy'}"] + \
        [f"  {i['state']}: {i['dst'].relative_to(drive)}" for i in items if i["state"] in COPY + REPORT]


def summary(items):
    counts = {}
    for i in items:
        counts[i["state"]] = counts.get(i["state"], 0) + 1
    return ", ".join(f"{k} {v}" for k, v in sorted(counts.items()))
