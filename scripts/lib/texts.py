"""Texts of the materials: the visible text of a file, what a text for students must not hold (class names, dates,
programs that the classroom does not have)."""
import html
import re
import zipfile
from pathlib import Path

import lessons as L

FULL_DATE = re.compile(r"(?<!\d)(\d{2}\.\d{2}\.(\d{4}|\d{2})|\d{4}-\d{2}-\d{2})(?!\d)")
SECTION_SIGN = "\u00a7"


def text_of(path):
    """Visible text of an artifact."""
    path = Path(path)
    if path.suffix == ".pptx":
        z = zipfile.ZipFile(path)
        parts = [z.read(n).decode("utf-8") for n in z.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)]
        return html.unescape(" ".join(t for xml in parts for t in re.findall(r"<a:t>([^<]*)</a:t>", xml)))
    if path.suffix == ".docx":   # the body, then headers and footers: a date in a footer is seen too
        z = zipfile.ZipFile(path)
        parts = ["word/document.xml"] + sorted(n for n in z.namelist() if re.match(r"word/(header|footer)\d*\.xml$", n))
        xml = " ".join(z.read(n).decode("utf-8") for n in parts)
        return html.unescape(" ".join(re.findall(r"<w:t(?: [^>]*)?>([^<]*)</w:t>", xml)))
    return path.read_text(encoding="utf-8")


def class_names():
    """Class names from data/config/teacher.yaml and the teacher.yaml of every track."""
    return [c for _, path in L.teacher_files() for c in L.read_teacher(path)["classes"]]


def class_and_date_mentions(text):
    """Class names (with or without the hyphen) and full dates found in a text for students."""
    found = []
    for name in class_names():
        variants = {name, name.replace("-", "")}
        found += [name for v in variants if re.search(rf"(?<![\w-]){re.escape(v)}(?![\w])", text)]
    found += [m[0] for m in FULL_DATE.finditer(text)]
    return sorted(set(found))


def program_problems(text, classroom_fm, settings):
    """Forbidden programs and known programs that the classroom does not have, mentioned in a text."""
    allowed = [list(p.values())[1].lower() for p in settings["classroom"]["programs"] if len(p) > 1]
    found = [b for b in forbidden_names(settings, classroom_fm.get("forbidden_section")) if b and b.lower() in text.lower()]
    # Program names are proper nouns: match case-sensitively, so code words such as Pascal's type 'word' do not count.
    for name in classroom_fm.get("known_programs", []):
        if re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text) and not any(name.lower() in a for a in allowed):
            found.append(name)
    return sorted(set(found))


def forbidden_names(settings, section):
    """Program names listed in the classroom section 'section' (text before a dash)."""
    items = settings["classroom"]["notes"].get(section, []) if section else []
    return [re.split("\\s+[\u2013\u2014-]\\s+", item)[0].rstrip(".") for item in items]
