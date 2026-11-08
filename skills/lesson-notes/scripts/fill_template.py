#!/usr/bin/env python3
"""Fill the lesson plan template: replace {{placeholders}}, clone paragraphs for lists.

Usage: python3 fill_template.py template.docx values.json out.docx
A list value repeats the paragraph once per item. An empty value removes the paragraph.
"""
import json
import re
import sys
import zipfile
from xml.sax.saxutils import escape

TOKEN = re.compile(r"\{\{([a-z_]+)\}\}")


def fill(xml, values):
    used = set()

    def paragraph(match):
        text = match.group(0)
        keys = TOKEN.findall(text)
        if not keys:
            return text
        used.update(keys)
        if any(k not in values for k in keys):
            sys.exit("Missing values: " + ", ".join(k for k in keys if k not in values))
        if any(values[k] in ("", []) for k in keys):
            return ""
        if len(keys) == 1 and isinstance(values[keys[0]], list):
            return "".join(text.replace("{{%s}}" % keys[0], escape(item)) for item in values[keys[0]])
        for k in keys:
            text = text.replace("{{%s}}" % k, escape(str(values[k])))
        return text

    result = re.sub(r"<w:p(?: [^>]*)?>.*?</w:p>", paragraph, xml, flags=re.S)
    if "{{" in result:
        sys.exit("Placeholders left in the document")
    unused = set(values) - used
    if unused:
        sys.exit("Values not in the template: " + ", ".join(sorted(unused)))
    return result


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    template, values_path, out = sys.argv[1:]
    with open(values_path, encoding="utf-8") as f:
        values = json.load(f)
    source = zipfile.ZipFile(template)
    xml = fill(source.read("word/document.xml").decode("utf-8"), values)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as target:
        for item in source.infolist():
            data = xml.encode("utf-8") if item.filename == "word/document.xml" else source.read(item.filename)
            target.writestr(item, data)
    print("ok", out)


if __name__ == "__main__":
    main()
