#!/usr/bin/env python3
"""Convert a textbook (PDF text layer or OCR page texts) into Markdown, one file per section.

Usage:
  python3 scripts/pdf_to_md.py <book.pdf> <out_dir> [--grade 05] [--fix-cp1251] [--pages-dir DIR]

Text source:
  default         pdftotext of <book.pdf>
  --pages-dir DIR per-page OCR texts DIR/page-001.txt ... (used when the text layer is broken)
  --fix-cp1251    repair legacy-font text where cp1251 bytes came out as Latin-1

Sections:
  - numbered books: table-of-contents lines "1.2. Title ... 11"; each section starts at
    the body page whose text has the heading "1.2. TITLE" (mostly upper case);
  - un-numbered books: TOC lines "Title ....... 11"; sections are numbered 1..N and start
    at printed page + offset (offset found by locating the first title in the body);
  - --scan-headings: sections from upper-case body headings; the offset between PDF and
    printed pages is voted by lines that hold only a page number.

Output: <out_dir>/s<unit>-<nn>.md (or t<nn>.md), page markers
<!-- page <printed> (pdf <index>) -->, and index.md with [[links]].
"""
import argparse
import re
import subprocess
import sys
import unicodedata
from collections import Counter
from pathlib import Path

CP1251 = {c: bytes([c]).decode("cp1251") for c in list(range(0xC0, 0x100)) + [0xA5, 0xA8, 0xAA, 0xAF, 0xB2, 0xB3, 0xB4, 0xB8, 0xB9, 0xBA, 0xBF]}
SECTION = re.compile(r"^(\d{1,2})\.\s?(\d{1,2})\.?\s+(\S.*)$")
LEADER = re.compile(r"(\.\s{0,3}){2,}|\u2026|:{2,}|(\.:|:\.)")
TRAIL_NUM = re.compile(r"(\d{1,3})\s*$")
LOWER = re.compile(r"^[a-z\u0430-\u045f\u0491]")
END_PUNCT = tuple(".!?:;)\u00bb\u201d")
BREAK = re.compile(r"^\S+\s+\d+\.\s|\u2116")   # "<Word> 2. ..." chapter lines, lines with the number sign
PAGE_NUM = re.compile(r"^\s*(\d{1,3})\s*$", re.M)   # a line with only a number: the printed page number


def nfc(s):
    return unicodedata.normalize("NFC", s)


SIGNS = (0xD7, 0xF7)   # multiplication and division signs: legacy letters only next to a letter
LEGACY_WORD = re.compile("(?:[^\\W\\d_]|[" + re.escape("".join(chr(c) for c in sorted(CP1251))) + "])+")   # letters and legacy bytes


LEGACY_PAGE = 0.3   # share of legacy letters among the letters of a page: above it the whole page is legacy


def fix_char(text, i):
    """The repaired character at text[i]; the multiplication / division signs only next to a letter."""
    c = text[i]
    if ord(c) not in CP1251:
        return c
    near = (i > 0 and text[i - 1].isalpha()) or (i + 1 < len(text) and text[i + 1].isalpha())
    return CP1251[ord(c)] if ord(c) not in SIGNS or near else c


def fix_legacy(text):
    """Repair cp1251 bytes shown as Latin-1 in a page's text.

    A page set mostly in a legacy font: every legacy byte. A normal page with a few legacy words:
    word by word (a word: letters and legacy bytes, so 'QR-' and the legacy word after it are apart),
    only words with Cyrillic letters or without Latin letters, so a real accented Latin word stays.
    The multiplication / division signs change only next to a letter (1280 x 720 stays)."""
    cyr = sum(1 for c in text if 0x0400 <= ord(c) <= 0x04FF)
    legacy = sum(1 for c in text if 0xC0 <= ord(c) <= 0xFF and c.isalpha())
    if legacy > LEGACY_PAGE * max(cyr + legacy, 1):
        return "".join(fix_char(text, i) for i in range(len(text)))

    def word(m):
        w = m.group()
        if not any(0x0400 <= ord(c) <= 0x04FF for c in w) and any(c.isascii() and c.isalpha() for c in w):
            return w
        return "".join(fix_char(w, i) for i in range(len(w)))
    return LEGACY_WORD.sub(word, text)


def load_pages(a):
    if a.pages_dir:
        files = sorted(Path(a.pages_dir).glob("page-*.txt"))
        pages = [f.read_text(encoding="utf-8", errors="replace") for f in files]
    else:
        out = subprocess.run(["pdftotext", "-q", a.pdf, "-"], capture_output=True, text=True).stdout
        pages = out.split("\f")
    if a.fix_cp1251:
        pages = [fix_legacy(p) for p in pages]
    return [nfc(p) for p in pages]


def toc_pages(pages):
    """Indices of pages that look like a table of contents (many leader lines)."""
    score = []
    for i, p in enumerate(pages):
        lines = [l.strip() for l in p.splitlines() if l.strip()]
        n = sum(1 for l in lines if LEADER.search(l) and (TRAIL_NUM.search(l) or SECTION.match(l)))
        score.append(n)
    return [i for i, s in enumerate(score) if s >= 4]


def clean_title(t):
    m = LEADER.search(t)
    if m:
        t = t[:m.start()]
    return re.sub(r"\s+", " ", t).strip(" .,:")


def parse_toc(pages, idxs):
    lines = [l.strip() for i in idxs for l in pages[i].splitlines() if l.strip()]
    numbered, plain, cur, pending = [], [], None, ""
    for line in lines:
        m = SECTION.match(line)
        if m:
            cur = [int(m[1]), int(m[2]), "", None]
            numbered.append(cur)
            line = m[3]
        elif cur is None or BREAK.search(line):
            cur = None
            if LEADER.search(line) and TRAIL_NUM.search(line):
                plain.append([clean_title((pending + " " + line).strip()), int(TRAIL_NUM.search(line)[1])])
                pending = ""
            else:
                pending = "" if BREAK.search(line) or TRAIL_NUM.fullmatch(line) else line
            continue
        cur[2] = (cur[2] + " " + line).strip()
        if LEADER.search(line):
            num = TRAIL_NUM.search(line)
            cur[3] = int(num[1]) if num else None
            cur[2] = clean_title(cur[2])
            cur = None
    for c in numbered:
        c[2] = clean_title(c[2])
    seen, out = set(), []
    for c in numbered:
        if (c[0], c[1]) not in seen and c[2]:
            seen.add((c[0], c[1]))
            out.append(tuple(c))
    return out, plain


def heading_page(pages, unit, nn, title, start, stop, skip):
    """Body page with the heading 'unit.nn. Title': mostly upper case, or matching the TOC title."""
    pat = re.compile(rf"^\s*{unit}\.\s?{nn}\.?\s+(\S.{{0,60}})", re.M)
    want = key(title)[:12]
    for i in range(start, stop):
        if i in skip:
            continue
        for m in pat.finditer(pages[i]):
            letters = [c for c in m[1] if c.isalpha()]
            upper = len(letters) >= 4 and sum(c.isupper() for c in letters) / len(letters) > 0.6
            if upper or (want and key(m[1]).startswith(want[:8])):
                return i
    return None


def key(s):
    return re.sub(r"[^\w]", "", s.lower())


def title_page(pages, title, start, skip):
    k = key(title)[:25]
    for i in range(start, len(pages)):
        if i not in skip and k and k in key(pages[i]):
            return i
    return None


def scan_headings(pages, start, stop, skip):
    """Sections from upper-case body headings 'U.N. TITLE' in reading order."""
    pat = re.compile(r"^.{0,4}?(\d)\.\s?(\d{1,2})\.?\s+(\S.*)$", re.M)   # OCR may add a few junk chars before the number
    found, last = [], (0, 0)
    for i in range(start, stop):
        if i in skip:
            continue
        lines = pages[i].splitlines()
        for j, line in enumerate(lines):
            m = pat.match(line)
            if not m:
                continue
            letters = [c for c in m[3] if c.isalpha()]
            if len(letters) < 6 or sum(c.isupper() for c in letters) / len(letters) < 0.7:
                continue
            num = (int(m[1]), int(m[2]))
            if num <= last:
                continue
            title = m[3].strip()
            for nxt in lines[j + 1:j + 3]:
                ls = [c for c in nxt if c.isalpha()]
                if ls and sum(c.isupper() for c in ls) / len(ls) > 0.7:
                    title += " " + nxt.strip()
                else:
                    break
            found.append((num[0], num[1], title.capitalize(), i))
            last = num
    return found


def printed_offset(pages, start, stop, skip, min_votes=3):
    """PDF index minus (printed page - 1), voted by lines that hold only a page number.

    Used when sections come from body headings and the TOC gives no printed pages.
    Returns 0 when no offset gets at least min_votes pages.
    """
    votes = Counter()
    for i in range(start, stop):
        if i in skip:
            continue
        nums = {int(m[1]) for m in PAGE_NUM.finditer(pages[i])}
        votes.update({i - (n - 1) for n in nums if n > 0 and i - (n - 1) >= 0})
    if not votes:
        return 0
    offset, n = votes.most_common(1)[0]
    return offset if n >= min_votes else 0


def clean(text):
    out = []
    for line in (l.rstrip() for l in text.splitlines()):
        s = line.strip()
        if not s:
            if out and out[-1] != "":
                out.append("")
            continue
        if out and out[-1]:
            prev = out[-1]
            if prev.endswith("-") and LOWER.match(s):
                out[-1] = prev[:-1] + s
                continue
            if not prev.endswith(END_PUNCT) and LOWER.match(s):
                out[-1] = prev + " " + s
                continue
        out.append(s)
    return "\n".join(out).strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("out")
    ap.add_argument("--grade", default="")
    ap.add_argument("--fix-cp1251", action="store_true")
    ap.add_argument("--pages-dir")
    ap.add_argument("--scan-headings", action="store_true", help="take sections from body headings instead of the TOC")
    a = ap.parse_args()
    pages = load_pages(a)
    tidx = toc_pages(pages)
    if not tidx:
        sys.exit("table of contents not found")
    skip = set(tidx)
    numbered, plain = parse_toc(pages, tidx)
    toc_at_end = min(tidx) > len(pages) / 2
    body_end = min(tidx) if toc_at_end else len(pages)
    body_start = 0 if toc_at_end else max(tidx) + 1
    sections = []   # (file stem, label, title, pdf index)
    if a.scan_headings:
        for unit, nn, title, i in scan_headings(pages, body_start, body_end, skip):
            sections.append((f"s{unit}-{nn:02d}", f"{unit}.{nn}", title, i))
        offset = printed_offset(pages, body_start, body_end, skip)
    elif numbered:
        pos, offsets = body_start, []
        for unit, nn, title, printed in numbered:
            i = heading_page(pages, unit, nn, title, pos, body_end, skip)
            if i is None and printed and offsets:
                i = printed - 1 + offsets[-1]
            if i is None:
                print(f"warning: {unit}.{nn} not located", file=sys.stderr)
                continue
            if printed:
                offsets.append(i - (printed - 1))
            sections.append((f"s{unit}-{nn:02d}", f"{unit}.{nn}", title, i))
            pos = i
        offset = max(set(offsets), key=offsets.count) if offsets else 0
    else:
        plain.sort(key=lambda x: x[1])
        first = title_page(pages, plain[0][0], 0, skip)
        if first is None:
            sys.exit("cannot locate the first section in the body")
        offset = first - (plain[0][1] - 1)
        for k, (title, printed) in enumerate(plain, 1):
            sections.append((f"t{k:02d}", f"{k}", title, printed - 1 + offset))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    book = nfc(Path(a.pdf).stem)
    index = ["---", f'book: "{book}"', f"grade: {a.grade}", f"sections: {len(sections)}", "---", "", f"# {book}", ""]
    for k, (stem, label, title, start) in enumerate(sections):
        end = sections[k + 1][3] if k + 1 < len(sections) else body_end
        end = min(max(end, start + 1), len(pages))
        body = []
        for p in range(start, end):
            body.append(f"<!-- page {p - offset + 1} (pdf {p + 1}) -->")
            body.append(clean(pages[p]))
        fm = ["---", f'book: "{book}"', f"grade: {a.grade}", f'section: "{label}"', f'title: "{title}"',
              f"page_start: {start - offset + 1}", f"page_end: {end - offset}", f"pdf_start: {start + 1}", "---", ""]
        (out / f"{stem}.md").write_text("\n".join(fm + [f"# {label}. {title}", ""] + body) + "\n", encoding="utf-8")
        index.append(f"- [[{stem}|{label}. {title}]] \u2014 {start - offset + 1}")
    (out / "index.md").write_text("\n".join(index) + "\n", encoding="utf-8")
    print(f"{len(sections)} sections, page offset {offset}, written to {out}")


if __name__ == "__main__":
    main()
