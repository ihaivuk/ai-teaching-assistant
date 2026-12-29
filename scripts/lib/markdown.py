"""Markdown data files: the first table, list items by heading (front matter: lessons.frontmatter)."""
import re


def table(text):
    """Header cells and data rows of the first markdown table."""
    lines = [ln for ln in text.splitlines() if ln.startswith("|") and not re.match(r"^\|\s*:?-", ln)]
    cells = [[c.strip() for c in ln.strip().strip("|").split("|")] for ln in lines]
    return (cells[0], cells[1:]) if cells else ([], [])


def sections(text):
    """List items grouped under '## heading'."""
    out, current = {}, None
    body = re.sub(r"^---\n.*?\n---\n", "", text, flags=re.S)
    for line in body.splitlines():
        m = re.match(r"^##\s+(.+?)\s*$", line)
        if m:
            current = m[1]
            out.setdefault(current, [])
            continue
        m = re.match(r"^\s*[-*]\s+(.+)$", line)
        if m and current:
            out[current].append(m[1])
    return out
