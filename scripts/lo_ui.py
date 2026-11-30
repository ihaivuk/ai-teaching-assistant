#!/usr/bin/env python3
"""Reference of the LibreOffice user interface in the classroom language: menus and dialogs.

Usage:
  python3 scripts/lo_ui.py find <text> [--program <program>] [--limit N] [--json]
      menu items and dialog texts that contain <text> (case and trailing dots ignored)
  python3 scripts/lo_ui.py check <program> "<step> -> <step> ..." [--json]
      are the steps of a sequence real: the longest start of it must be a menu path of the
      program, every other step a dialog text; exit code 1 when something is not found
  python3 scripts/lo_ui.py dump [--lo-root DIR] [--out DIR]
      rebuild the reference from an installed LibreOffice with its language pack
      (Linux: libreoffice, libreoffice-l10n-<lang>, libreoffice-base, libreoffice-report-builder)

Settings, the names of windows and dialog groups and every word the reference needs
come from data/config/libreoffice-ui.md; the step separator from data/config/menus.md.
The reference lives in its 'reference_dir': menus.md and dialogs-<group>.md. Its texts are
LibreOffice's and keep LibreOffice's license (MPL-2.0, the 'license' line of every file).
Menus: modules/<module>/menubar/menubar.xml give the structure, the command labels come
from the registry (main *.xcd and res/registry_<lang>.xcd): ContextLabel, else Label, as the
menu bar shows them (PopupLabel is what context menus show). Dialogs: the .ui files of
share/config/soffice.cfg give the structure, the texts come from the gettext catalogs
program/resource/<lang>/LC_MESSAGES/<domain>.mo (key 'context\\x04msgid').
"""
import glob
import gettext
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lessons as L  # noqa: E402

CONFIG = L.DATA / "config/libreoffice-ui.md"
MENUS_CFG = L.DATA / "config/menus.md"
ROOT = L.REPO

OOR = "{http://openoffice.org/2001/registry}"
XMLNS = "{http://www.w3.org/XML/1998/namespace}"
MENU = "{http://openoffice.org/2001/menu}"

# module -> registry components with its command labels (GenericCommands is always added)
COMMANDS = {"swriter": ["WriterCommands"], "scalc": ["CalcCommands"],
            "simpress": ["DrawImpressCommands"], "sdraw": ["DrawImpressCommands"],
            "dbapp": ["DbuCommands"], "dbtable": ["DbuCommands"], "dbtdata": ["DbuCommands"],
            "dbquery": ["DbuCommands"], "dbrelation": ["DbuCommands"], "dbreport": ["ReportCommands"]}
# module -> dialog group of the same program
MODULE_GROUP = {"swriter": "writer", "scalc": "calc", "simpress": "impress-draw", "sdraw": "impress-draw",
                "dbapp": "base", "dbtable": "base", "dbtdata": "base", "dbquery": "base",
                "dbrelation": "base", "dbreport": "base"}
COMMON_GROUPS = ("shared", "chart")
# labels the program gives at run time (no registry entry): domain and English text of the catalog
RUNTIME = {".uno:FormSlots/saveRecord": ("svx", "Save Record"),
           ".uno:FormSlots/undoRecord": ("svx", "Undo: Data entry")}
# dialog groups: .ui folders under share/config/soffice.cfg
GROUPS = {
    "writer": ["modules/swriter/ui", "modules/swform/ui", "modules/swreport/ui", "modules/sglobal/ui"],
    "calc": ["modules/scalc/ui"],
    "impress-draw": ["modules/simpress/ui", "modules/sdraw/ui"],
    "base": ["dbaccess/ui", "modules/dbreport/ui", "modules/sabpilot/ui"],
    "chart": ["modules/schart/ui"],
    "shared": ["cui/ui", "svx/ui", "sfx/ui", "svt/ui", "vcl/ui", "uui/ui", "xmlsec/ui", "desktop/ui",
               "filter/ui", "fps/ui", "formula/ui", "editeng/ui", "writerperfect/ui",
               "modules/spropctrlr/ui", "modules/BasicIDE/ui", "modules/sbibliography/ui",
               "modules/scanner/ui", "modules/smath/ui"],
}
# GTK class -> element key of the config
KIND = {
    "GtkDialog": "dialog", "GtkAssistant": "dialog", "GtkMessageDialog": "dialog", "GtkWindow": "window",
    "GtkPopover": "popover", "GtkMenu": "menu", "GtkLabel": "label", "GtkButton": "button",
    "GtkToggleButton": "toggle", "GtkCheckButton": "check", "GtkRadioButton": "radio",
    "GtkFrame": "frame", "GtkExpander": "expander", "GtkMenuButton": "menubutton",
    "GtkMenuItem": "menuitem", "GtkCheckMenuItem": "menuitem", "GtkRadioMenuItem": "menuitem",
    "GtkComboBoxText": "combo", "GtkEntry": "entry", "GtkSpinButton": "spin",
    "GtkToolButton": "tool", "GtkToggleToolButton": "tool", "GtkMenuToolButton": "tool",
    "GtkLinkButton": "link", "GtkTreeViewColumn": "column",
}
TOP = ("dialog", "window", "popover")
CONTAINERS = ("tab", "frame", "expander")
PROPS = ("title", "label", "text", "secondary_text", "placeholder_text", "placeholder-text")
ELLIPSIS = "\u2026"
QUOTES = "\"'\u00ab\u00bb\u201c\u201d\u201e"


def read(path):
    return Path(path).read_text(encoding="utf-8")


def config():
    """Front matter and the key -> name table of data/config/libreoffice-ui.md."""
    text = read(CONFIG)
    return L.frontmatter(text), {r[0]: r[1] for r in L.table_rows(text) if len(r) > 1}


def separator():
    return L.frontmatter(read(MENUS_CFG)).get("step_separator", " > ")


def ref_dir(fm):
    return ROOT / fm["reference_dir"]


def cell(s):
    """A table cell: no '|', no line breaks, mnemonic marks and the product placeholder resolved."""
    s = (s or "").replace("%PRODUCTNAME", "LibreOffice").replace("\n", " ").replace("|", "/")
    return re.sub(r"\s+", " ", s).strip()


def norm(s, drop=()):
    """For comparing: lower case, no quotes, no trailing dots, ellipsis or colon, no leading element word."""
    s = cell(s).lower().replace(ELLIPSIS, "...")
    s = "".join(ch for ch in s if ch not in QUOTES).strip()
    for word in drop:
        if s.startswith(word + " "):
            s = s[len(word) + 1:].strip()
    return s.rstrip(".:").strip()


# ---------- reference files ----------
# the texts are LibreOffice's own (its language pack): they keep LibreOffice's license, not the project's MIT
LICENSE = "MPL-2.0: interface texts of LibreOffice, (c) The Document Foundation and contributors, https://www.mozilla.org/MPL/2.0/"


def front(fm, extra):
    keys = ("program", "version", "ui_language", "source", "generated")
    lines = ["---"] + [f'{k}: "{fm[k]}"' if k == "source" else f"{k}: {fm[k]}" for k in keys if k in fm]
    return "\n".join(lines + [f'license: "{LICENSE}"'] + [f"{k}: {v}" for k, v in extra] + ["---", ""])


def table(header, rows):
    out = ["| " + " | ".join(header) + " |", "|" + " --- |" * len(header)]
    out += ["| " + " | ".join(r) + " |" for r in rows]
    return "\n".join(out)


def load_menus(fm=None, names=None):
    """Rows of menus.md: dicts program, window, path, command."""
    if fm is None:
        fm, names = config()
    path = ref_dir(fm) / "menus.md"
    if not path.exists():
        return []
    return [dict(zip(("program", "window", "path", "command"), r)) for r in L.table_rows(read(path)) if len(r) == 4]


def load_dialogs(fm=None, names=None):
    """Rows of every dialogs-<group>.md: dicts group, file, dialog, place, kind, text."""
    if fm is None:
        fm, names = config()
    out = []
    for p in sorted(ref_dir(fm).glob("dialogs-*.md")):
        group = p.stem[len("dialogs-"):]
        for r in L.table_rows(read(p)):
            if len(r) == 5:
                out.append(dict(zip(("file", "dialog", "place", "kind", "text"), r), group=group))
    return out


def same_program(a, b):
    return norm(a) == norm(b)


def program_groups(program, names):
    """Dialog groups a program uses: its own and the common ones."""
    own = {g for m, g in MODULE_GROUP.items() if m in names and same_program(names[m].split("/")[0], program)}
    return own | set(COMMON_GROUPS)


# ---------- find / check ----------
def find(text, program=None, limit=50):
    fm, names = config()
    sep = separator()
    q = norm(text)
    menus = [m for m in load_menus(fm, names) if (program is None or same_program(m["program"], program))
             and (q in norm(m["path"].split(sep)[-1]) or q in m["command"].lower())]
    dialogs = [d for d in load_dialogs(fm, names) if q in norm(d["text"])]
    return {"menus": menus[:limit], "dialogs": dialogs[:limit],
            "more": max(0, len(menus) - limit) + max(0, len(dialogs) - limit)}


def check(program, steps_text):
    """Longest start of the steps that is a menu path of the program; other steps must be dialog texts."""
    fm, names = config()
    sep = separator()
    drop = [norm(names[k]) for k in KIND.values() if k in names] + [norm(names[k]) for k in CONTAINERS if k in names]
    steps = [s.strip() for s in steps_text.split(sep.strip()) if s.strip()]
    menus = [m for m in load_menus(fm, names) if same_program(m["program"], program)]
    if not menus:
        return {"program": program, "error": "no menus for this program in the reference", "ok": False}
    paths = {}
    for m in menus:
        paths.setdefault(tuple(norm(x) for x in m["path"].split(sep)), m)
    k, menu = 0, None
    for i in range(len(steps), 0, -1):
        key = tuple(norm(s) for s in steps[:i])
        if key in paths:
            k, menu = i, paths[key]
            break
    texts = {}
    for d in load_dialogs(fm, names):
        texts.setdefault(norm(d["text"]), []).append(d)
    groups = program_groups(program, names)
    rest, missing = [], []
    prev_file, prev_step = None, steps[k - 1] if k else None
    for s in steps[k:]:
        def rank(d):
            if d["file"] == prev_file:
                return 0
            if prev_step and norm(d["dialog"]) == norm(prev_step, drop):
                return 1
            return 2 if d["group"] in groups else 3
        found = sorted(texts.get(norm(s, drop), []), key=rank)
        d = found[0] if found and rank(found[0]) < 3 else None
        rest.append({"step": s, "found": d, "elsewhere": found[0] if found and d is None else None})
        if d is None:
            missing.append(s)
        else:
            prev_file = d["file"]
        prev_step = s
    if k == 0:
        missing = [steps[0]] + [m for m in missing if m != steps[0]] if steps else missing
    return {"program": program, "steps": steps, "menu": menu, "dialog_steps": rest,
            "missing": missing, "ok": not missing and k > 0}


# ---------- dump ----------
def load_labels(lo, lang):
    """(component, command) -> {property: {lang: text}} from the registry of an installation."""
    files = sorted(glob.glob(f"{lo}/share/registry/*.xcd"))
    files += sorted(set(glob.glob(f"{lo}/share/registry/res/registry_{lang}.xcd")
                        + glob.glob(f"/etc/libreoffice/registry/res/registry_{lang}.xcd")))
    labels = {}
    for f in files:
        for comp in ET.parse(f).getroot().iter(f"{OOR}component-data"):
            cname = comp.get(f"{OOR}name")
            if not cname.endswith("Commands"):
                continue
            for grp in comp.iter("node"):
                if grp.get(f"{OOR}name") not in ("Commands", "Popups"):
                    continue
                for node in grp.findall("node"):
                    d = labels.setdefault((cname, node.get(f"{OOR}name")), {})
                    for p in node.findall("prop"):
                        for v in p.findall("value"):
                            d.setdefault(p.get(f"{OOR}name"), {})[v.get(f"{XMLNS}lang") or "en-US"] = v.text or ""
    return labels


class Catalogs:
    def __init__(self, lo, lang):
        self.lo, self.lang, self.cache = lo, lang, {}

    def get(self, domain):
        if domain not in self.cache:
            p = f"{self.lo}/program/resource/{self.lang}/LC_MESSAGES/{domain}.mo"
            self.cache[domain] = {}
            if os.path.exists(p):
                with open(p, "rb") as fh:
                    self.cache[domain] = gettext.GNUTranslations(fh)._catalog
        return self.cache[domain]

    def tr(self, domain, ctx, msg):
        if msg is None:
            return None
        cat = self.get(domain)
        return cat.get(f"{ctx}\x04{msg}") if ctx else cat.get(msg)

    def any_context(self, domain, msg):
        """Translation of an English text whatever its context (labels the program sets at run time)."""
        for key, val in self.get(domain).items():
            if isinstance(key, str) and (key == msg or key.endswith("\x04" + msg)):
                return val
        return None


def menu_rows(lo, lang, module, labels, cats, sep):
    comps = COMMANDS[module] + ["GenericCommands"]

    def label(cmd, fallback):
        if cmd in RUNTIME:
            found = cats.any_context(*RUNTIME[cmd])
            if found:
                return found
        for c in comps:
            d = labels.get((c, cmd), {})
            for prop in ("ContextLabel", "Label"):  # the menu bar shows ContextLabel; PopupLabel is for context menus
                if prop in d:
                    v = d[prop].get(lang) or d[prop].get("en-US")
                    if v:
                        return v
        return fallback or cmd

    rows = []

    def walk(el, trail):
        for ch in el:
            tag = ch.tag.replace(MENU, "")
            if tag == "menupopup":
                walk(ch, trail)
            elif tag in ("menu", "menuitem"):
                cmd = ch.get(f"{MENU}id")
                name = cell(label(cmd, ch.get(f"{MENU}label")).replace("~", ""))
                rows.append((trail + [name], cmd))
                if tag == "menu":
                    for pop in ch.findall(f"{MENU}menupopup"):
                        walk(pop, trail + [name])

    path = f"{lo}/share/config/soffice.cfg/modules/{module}/menubar/menubar.xml"
    walk(ET.parse(path).getroot(), [])
    return [(sep.join(t), f"`{c}`") for t, c in rows]


def ui_rows(path, cats, names, sep):
    """(dialog title, rows of place, kind, text) of one .ui file in screen order."""
    root = ET.parse(path).getroot()
    domain = root.get("domain") or ""
    rows = []

    def texts(el):
        out = []
        for p in el.findall("property"):
            if p.get("translatable") == "yes" and p.get("name") in PROPS:
                out.append((p.get("name"), cell((cats.tr(domain, p.get("context"), p.text) or p.text).replace("_", ""))))
        return out

    def emit(place, key, text):
        if text:
            rows.append((sep.join(place), names.get(key, key), text))

    def walk(el, place, as_tab=False):
        cls = el.get("class")
        key = "tab" if as_tab and cls == "GtkLabel" else KIND.get(cls)
        own = texts(el)
        for name, t in own:
            if key:
                emit(place, "text" if name == "secondary_text" else key, t)
        items = el.find("items")
        if items is not None:
            for it in items.findall("item"):
                if it.get("translatable") == "yes":
                    emit(place, "option", cell(cats.tr(domain, it.get("context"), it.text) or it.text))
        data = el.find("data")
        if cls == "GtkListStore" and data is not None:
            for row in data.findall("row"):
                for col in row.findall("col"):
                    if col.get("translatable") == "yes":
                        emit(place, "row", cell(cats.tr(domain, col.get("context"), col.text) or col.text))
        children = el.findall("child")
        if cls in ("GtkFrame", "GtkExpander"):
            caption = []
            for c in (c for c in children if c.get("type") == "label"):
                for o in c.findall("object"):
                    caption += [t for _, t in texts(o)]
            inner = place + caption[:1]
            if caption:
                emit(place, "frame" if cls == "GtkFrame" else "expander", caption[0])
            for name, t in own:  # an expander's own label
                if cls == "GtkExpander" and not caption:
                    inner = place + [t]
            for c in (c for c in children if c.get("type") != "label"):
                for o in c.findall("object"):
                    walk(o, inner)
            return
        if cls == "GtkNotebook":
            pending = None
            for c in children:
                if c.get("type") == "tab":
                    tab = [t for o in c.findall("object") for _, t in texts(o)]
                    for t in tab[:1]:
                        emit(place, "tab", t)
                    if pending is not None:
                        for o in pending.findall("object"):
                            walk(o, place + tab[:1])
                    pending = None
                else:
                    if pending is not None:
                        for o in pending.findall("object"):
                            walk(o, place)
                    pending = c
            if pending is not None:
                for o in pending.findall("object"):
                    walk(o, place)
            return
        if cls == "GtkGrid":
            def pos(c):
                pk = {p.get("name"): p.text for p in c.findall("packing/property")}
                return int(pk.get("top-attach") or 0), int(pk.get("left-attach") or 0)
            children = sorted(children, key=pos)
        for c in children:
            for o in c.findall("object"):
                walk(o, place, c.get("type") == "tab")

    for o in root.findall("object"):
        walk(o, [])
    title = next((t for p, k, t in rows if k in [names.get(x, x) for x in TOP] and not p), "")
    return title, rows


def dump(lo, out=None):
    fm, names = config()
    lang, sep = fm["ui_language"], separator()
    out = Path(out) if out else ref_dir(fm)
    out.mkdir(parents=True, exist_ok=True)
    labels, cats = load_labels(lo, lang), Catalogs(lo, lang)
    rows = []
    for module, cmds in COMMANDS.items():
        if module not in names or not os.path.exists(f"{lo}/share/config/soffice.cfg/modules/{module}/menubar/menubar.xml"):
            continue
        program, window = [x.strip() for x in names[module].split("/", 1)]
        rows += [(program, window, p, c) for p, c in menu_rows(lo, lang, module, labels, cats, sep)]
    header = [names[k] for k in ("col_program", "col_window", "col_path", "col_command")]
    (out / "menus.md").write_text(front(fm, [("step_separator", f'"{sep}"')]) + f"\n# {names['menus_title']}\n\n"
                                  + table(header, rows) + "\n", encoding="utf-8")
    counts = {"menus": len(rows)}
    cfg = f"{lo}/share/config/soffice.cfg"
    for group, dirs in GROUPS.items():
        grows = []
        for d in dirs:
            for f in sorted(glob.glob(f"{cfg}/{d}/*.ui")):
                title, items = ui_rows(f, cats, names, sep)
                rel = f"`{os.path.relpath(f, cfg)}`"
                grows += [(rel, title, p, k, t) for p, k, t in items]
        header = [names[k] for k in ("col_file", "col_dialog", "col_place", "col_kind", "col_text")]
        (out / f"dialogs-{group}.md").write_text(front(fm, [("step_separator", f'"{sep}"')])
                                                 + f"\n# {names.get(group, group)}\n\n" + table(header, grows) + "\n",
                                                 encoding="utf-8")
        counts[group] = len(grows)
    return counts


# ---------- output ----------
def show_find(res):
    for m in res["menus"]:
        print(f"{m['program']} ({m['window']}): {m['path']}   {m['command']}")
    for d in res["dialogs"]:
        where = d["dialog"] or d["file"]
        place = f" / {d['place']}" if d["place"] else ""
        print(f"[{d['kind']}] {d['text']}   <- {where}{place}   {d['file']}")
    if res["more"]:
        print(f"... {res['more']} more (use --limit)")
    if not res["menus"] and not res["dialogs"]:
        print("not found")


def show_check(res):
    if res.get("error"):
        print(res["error"])
        return
    m = res["menu"]
    print(f"menu: {m['path']} ({m['window']}, {m['command']})" if m else "menu: no menu path matches the first step")
    for s in res["dialog_steps"]:
        d = s["found"]
        e = s.get("elsewhere")
        print(f"  {s['step']}: " + (f"[{d['kind']}] {d['text']} <- {d['dialog'] or d['file']}" if d else
                                    f"NOT FOUND (only in {e['dialog'] or e['file']}, another program)" if e else "NOT FOUND"))
    print("OK" if res["ok"] else "not found: " + "; ".join(res["missing"]))


def main(argv):
    as_json = "--json" in argv
    argv = [a for a in argv if a != "--json"]
    program, argv = L.take_option(argv, "--program")
    limit, argv = L.take_option(argv, "--limit")
    lo, argv = L.take_option(argv, "--lo-root")
    out, argv = L.take_option(argv, "--out")
    if argv[:1] == ["find"] and len(argv) == 2:
        res = find(argv[1], program, int(limit or 50))
        print(json.dumps(res, ensure_ascii=False, indent=1)) if as_json else show_find(res)
        return 0
    if argv[:1] == ["check"] and len(argv) == 3:
        res = check(argv[1], argv[2])
        print(json.dumps(res, ensure_ascii=False, indent=1)) if as_json else show_check(res)
        return 0 if res["ok"] else 1
    if argv[:1] == ["dump"] and len(argv) == 1:
        counts = dump(lo or "/usr/lib/libreoffice", out)
        print(json.dumps(counts) if as_json else ", ".join(f"{k}: {v} rows" for k, v in counts.items()))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
