"""Tests for the LibreOffice interface reference: scripts/lo_ui.py and validate.check_libreoffice_ui."""
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _data  # noqa: E402,F401  (examples/data before the scripts are imported)
import lo_ui as U  # noqa: E402
import validate as V  # noqa: E402

SEP = " > "
CONFIG = """---
program: LibreOffice
version: 9.9.1
ui_language: xx
reference_dir: {ref}
generated: 2026-11-29
---

| key | name |
| --- | --- |
| swriter | LibreOffice Writer / main |
| writer | Writer dialogs |
| shared | Shared dialogs |
| tab | tab |
| frame | frame |
| radio | radio |
| button | button |
| dialog | dialog |
| label | label |
| col_program | Program |
| col_window | Window |
| col_path | Path |
| col_command | Command |
| col_file | File |
| col_dialog | Dialog |
| col_place | Place |
| col_kind | Kind |
| col_text | Text |
| menus_title | Menus |
"""
MENUS_CFG = f'---\nstep_separator: "{SEP}"\n---\n'

REGISTRY = """<?xml version="1.0"?>
<oor:data xmlns:oor="http://openoffice.org/2001/registry">
 <oor:component-data oor:name="GenericCommands" oor:package="org.openoffice.Office.UI">
  <node oor:name="UserInterface"><node oor:name="Commands">
   <node oor:name=".uno:FormatMenu"><prop oor:name="Label"><value xml:lang="xx">F~ormat</value></prop></node>
   <node oor:name=".uno:ParagraphDialog">
    <prop oor:name="Label"><value xml:lang="xx">Paragraph label</value></prop>
    <prop oor:name="ContextLabel"><value xml:lang="xx">P~aragraph...</value></prop>
    <prop oor:name="PopupLabel"><value xml:lang="xx">Paragraph popup</value></prop>
   </node>
   <node oor:name=".uno:Fontwork">
    <prop oor:name="Label"><value xml:lang="xx">Insert %PRODUCTNAME art</value></prop>
    <prop oor:name="PopupLabel"><value xml:lang="xx">Art popup</value></prop>
   </node>
  </node></node>
 </oor:component-data>
</oor:data>
"""
MENUBAR = """<?xml version="1.0"?>
<menu:menubar xmlns:menu="http://openoffice.org/2001/menu" menu:id="menubar">
 <menu:menu menu:id=".uno:FormatMenu"><menu:menupopup>
  <menu:menuitem menu:id=".uno:ParagraphDialog"/>
  <menu:menuseparator/>
  <menu:menuitem menu:id=".uno:Fontwork"/>
 </menu:menupopup></menu:menu>
</menu:menubar>
"""
UI = """<?xml version="1.0"?>
<interface domain="cui">
 <object class="GtkDialog" id="Dlg">
  <property name="title" translatable="yes" context="dlg|Dlg">Paragraph</property>
  <child><object class="GtkNotebook" id="nb">
   <child><object class="GtkGrid" id="page">
    <child><object class="GtkRadioButton" id="b"><property name="label" translatable="yes" context="dlg|b">_Bottom</property></object>
     <packing><property name="top-attach">1</property></packing></child>
    <child><object class="GtkFrame" id="fr">
      <child><object class="GtkRadioButton" id="a"><property name="label" translatable="yes" context="dlg|a">_Justified</property></object></child>
      <child type="label"><object class="GtkLabel" id="cap"><property name="label" translatable="yes" context="dlg|cap">Options</property></object></child>
     </object>
     <packing><property name="top-attach">0</property></packing></child>
   </object></child>
   <child type="tab"><object class="GtkLabel" id="t"><property name="label" translatable="yes" context="dlg|t">Alignment</property></object></child>
  </object></child>
 </object>
</interface>
"""
CATALOG = {"dlg|Dlg\x04Paragraph": "Abzats", "dlg|t\x04Alignment": "Vyrivniuvannia",
           "dlg|cap\x04Options": "Parametry", "dlg|a\x04_Justified": "U _shyrynu", "dlg|b\x04_Bottom": "Zny_zu"}


def write_mo(path, catalog):
    """A minimal GNU gettext .mo file."""
    keys = sorted(catalog)
    ids = b"".join(k.encode() + b"\0" for k in keys)
    strs = b"".join(catalog[k].encode() + b"\0" for k in keys)
    n, start = len(keys), 28
    table_ids, table_strs = start, start + 8 * len(keys)
    data = table_strs + 8 * len(keys)
    offs_ids, offs_strs, o = [], [], 0
    for k in keys:
        offs_ids.append((len(k.encode()), data + o))
        o += len(k.encode()) + 1
    base = data + len(ids)
    o = 0
    for k in keys:
        offs_strs.append((len(catalog[k].encode()), base + o))
        o += len(catalog[k].encode()) + 1
    head = struct.pack("<7I", 0x950412de, 0, n, table_ids, table_strs, 0, 0)
    body = b"".join(struct.pack("<2I", *x) for x in offs_ids) + b"".join(struct.pack("<2I", *x) for x in offs_strs)
    Path(path).write_bytes(head + body + ids + strs)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = Path(self.tmp.name)
        self.ref = t / "ref"
        (t / "config.md").write_text(CONFIG.format(ref=self.ref), encoding="utf-8")
        (t / "menus.md").write_text(MENUS_CFG, encoding="utf-8")
        self.lo = t / "lo"
        (self.lo / "share/registry").mkdir(parents=True)
        (self.lo / "share/registry/main.xcd").write_text(REGISTRY, encoding="utf-8")
        mb = self.lo / "share/config/soffice.cfg/modules/swriter/menubar"
        mb.mkdir(parents=True)
        (mb / "menubar.xml").write_text(MENUBAR, encoding="utf-8")
        ui = self.lo / "share/config/soffice.cfg/cui/ui"
        ui.mkdir(parents=True)
        (ui / "paradlg.ui").write_text(UI, encoding="utf-8")
        mo = self.lo / "program/resource/xx/LC_MESSAGES"
        mo.mkdir(parents=True)
        write_mo(mo / "cui.mo", CATALOG)
        self.patches = [mock.patch.object(U, "CONFIG", t / "config.md"), mock.patch.object(U, "MENUS_CFG", t / "menus.md")]
        for p in self.patches:
            p.start()
        U.dump(str(self.lo))

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()


class Dump(Base):
    def test_every_file_names_the_license(self):
        for f in sorted(Path(self.ref).glob("*.md")) + sorted((U.ROOT / "reference/libreoffice").glob("*.md")):
            head = f.read_text(encoding="utf-8").split("\n---\n", 1)[0]
            self.assertIn(f'license: "{U.LICENSE}"', head, f)

    def test_menu_labels_as_the_menu_bar_shows_them(self):
        paths = [m["path"] for m in U.load_menus()]
        # ContextLabel over Label; Label (not PopupLabel) when there is no ContextLabel; mnemonics and product name resolved
        self.assertEqual(paths, ["Format", "Format > Paragraph...", "Format > Insert LibreOffice art"])
        self.assertEqual(U.load_menus()[1]["command"], "`.uno:ParagraphDialog`")

    def test_dialog_texts_in_screen_order(self):
        rows = [(d["dialog"], d["place"], d["kind"], d["text"]) for d in U.load_dialogs()]
        self.assertEqual(rows, [("Abzats", "", "dialog", "Abzats"),
                                ("Abzats", "", "tab", "Vyrivniuvannia"),
                                ("Abzats", "Vyrivniuvannia", "frame", "Parametry"),
                                ("Abzats", "Vyrivniuvannia > Parametry", "radio", "U shyrynu"),
                                ("Abzats", "Vyrivniuvannia", "radio", "Znyzu")])
        self.assertEqual({d["group"] for d in U.load_dialogs()}, {"shared"})


class FindCheck(Base):
    def test_find_by_label_and_command(self):
        self.assertEqual([m["path"] for m in U.find("paragraph")["menus"]], ["Format > Paragraph..."])
        self.assertEqual([m["path"] for m in U.find("FONTWORK")["menus"]], ["Format > Insert LibreOffice art"])
        self.assertEqual([d["text"] for d in U.find("shyr")["dialogs"]], ["U shyrynu"])
        self.assertEqual(U.find("nothing"), {"menus": [], "dialogs": [], "more": 0})

    def test_check_example_sequence(self):
        res = U.check("libreoffice writer", "Format > Paragraph\u2026 > tab \u00abVyrivniuvannia\u00bb > U shyrynu")
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["menu"]["command"], "`.uno:ParagraphDialog`")
        self.assertEqual([s["found"]["kind"] for s in res["dialog_steps"]], ["tab", "radio"])

    def test_check_invented_steps(self):
        res = U.check("LibreOffice Writer", "Format > Paragraph popup")
        self.assertFalse(res["ok"])
        self.assertEqual(res["missing"], ["Paragraph popup"])
        res = U.check("LibreOffice Writer", "Insert > Table")
        self.assertFalse(res["ok"])
        self.assertIn("Insert", res["missing"])
        self.assertIn("error", U.check("LibreOffice Calc", "Format"))


class Real(unittest.TestCase):
    def test_reference_finds_known_menu_items(self):
        res = U.check("LibreOffice Writer", "\u0412\u0441\u0442\u0430\u0432\u043a\u0430" + U.separator()
                      + "\u0422\u0435\u043a\u0441\u0442\u043e\u0432\u0456 \u0435\u0444\u0435\u043a\u0442\u0438...")
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["menu"]["command"], "`.uno:FontworkGalleryFloater`")

    def test_example_config_is_valid(self):
        V.errors.clear()
        V.warnings.clear()
        V.check_libreoffice_ui()
        self.assertEqual(V.errors, [])
        self.assertEqual(V.warnings, [])


class Validate(unittest.TestCase):
    def setUp(self):
        V.errors.clear()
        V.warnings.clear()
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def test_missing_reference_and_other_version(self):
        path = Path(self.tmp.name, "libreoffice-ui.md")
        text = (V.DATA / "config/libreoffice-ui.md").read_text(encoding="utf-8")
        text = text.replace("version: 24.2.7", "version: 7.1.0").replace("reference_dir: reference/libreoffice",
                                                                         f"reference_dir: {self.tmp.name}/none")
        path.write_text(text, encoding="utf-8")
        V.check_libreoffice_ui(path)
        self.assertTrue([w for w in V.warnings if "rebuild it" in w], V.warnings)
        self.assertTrue([e for e in V.errors if "not found" in e], V.errors)


if __name__ == "__main__":
    unittest.main()
