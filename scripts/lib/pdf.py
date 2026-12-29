"""PDF files: the tools (LibreOffice, poppler), conversion, page count, pieces of flat ODF documents."""
import shutil
import subprocess
import sys
from pathlib import Path
from xml.sax.saxutils import escape

PT_MM = 25.4 / 72
SOFFICE_MAC = "/Applications/LibreOffice.app/Contents/MacOS/soffice"
BOLD, ITALIC = ' fo:font-weight="bold"', ' fo:font-style="italic"'   # attributes of a flat ODF text style


def tool(name, mac=None):
    """Path of a command: in PATH, at mac or in the Homebrew folder; None if absent."""
    return shutil.which(name) or next((p for p in (mac, f"/opt/homebrew/bin/{name}") if p and Path(p).exists()), None)


def info(path):
    """{"pages": n, "keywords": text} of a PDF (pdfinfo)."""
    pdfinfo = tool("pdfinfo")
    if not pdfinfo:
        sys.exit("pdfinfo is needed (brew install poppler)")
    r = subprocess.run([pdfinfo, str(path)], capture_output=True, text=True, timeout=60)
    out = {"pages": 0, "keywords": ""}
    for line in r.stdout.splitlines():
        key, _, value = line.partition(":")
        if key == "Pages":
            out["pages"] = int(value.strip() or 0)
        elif key == "Keywords":
            out["keywords"] = value.strip()
    return out


def x(s):
    return escape(str(s), {'"': "&quot;"})


def para(style, text):
    return f'<text:p text:style-name="{style}">{x(text)}</text:p>'


def office():
    """Path of LibreOffice or None."""
    return tool("soffice", SOFFICE_MAC)


def convert(sources, tmp, to="pdf", timeout=600):
    """Documents converted by LibreOffice into tmp, one run for all: {source: result}. The caller checks that a result
    exists: a document LibreOffice cannot read gives none."""
    soffice = office()
    if not soffice:
        sys.exit("LibreOffice (soffice) is needed")
    subprocess.run([soffice, f"-env:UserInstallation=file://{tmp}/lo", "--headless", "--convert-to", to,
                    "--outdir", str(tmp), *map(str, sources)], capture_output=True, timeout=timeout)
    return {src: Path(tmp) / f"{Path(src).stem}.{to.partition(':')[0]}" for src in sources}
