"""Tests for scripts/textbook_import.py: one way to keep every textbook (PDF, Markdown, index)."""
import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _data  # noqa: E402,F401  (examples/data before the scripts are imported)
import lessons as L  # noqa: E402
import textbook_import as T  # noqa: E402

TOC = [("1", "1", "Objects and data", 3), ("1", "2", "Messages", 5), ("2", "1", "Algorithms", 7), ("2", "2", "Programs", 9)]


def make_book(folder):
    """A dummy PDF with OCR page texts: title, contents, 8 body pages with section headings."""
    pages = ["Book title\nPublisher 2024", "Contents\n" + "\n".join(f"{u}.{n}. {t} .......... {p}" for u, n, t, p in TOC)]
    heads = {p: f"{u}.{n}. {t.upper()}" for u, n, t, p in TOC}
    for printed in range(3, 11):
        body = [str(printed)] + ([heads[printed]] if printed in heads else [])
        pages.append("\n".join(body + ["Body text of the page with enough words to count as a real page of a textbook."] * 2))
    (folder / "pages").mkdir(parents=True)
    for i, p in enumerate(pages, 1):
        (folder / "pages" / f"page-{i:03d}.txt").write_text(p, encoding="utf-8")
    pdf = folder / "source.pdf"
    pdf.write_bytes(b"%PDF-1.4 dummy")
    return pdf, ["--pages-dir", str(folder / "pages")]


class Import(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.root, self.cur, self.trash = base / "root", base / "curriculum", base / "Trash"
        (self.root / "materials").mkdir(parents=True)
        self.trash.mkdir()
        self.pdf, self.options = make_book(base / "src")
        self.patches = [mock.patch.dict(os.environ, {"ATA_LIB": str(self.root)}),
                        mock.patch.object(T, "curriculum", lambda: self.cur)]
        for p in self.patches:
            p.start()
        fm, _ = T.settings()
        self.title = T.book_title(fm, 7, "A. Author, B. Author", "Pub", "2024")

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def run_import(self, replace=False):
        with redirect_stdout(io.StringIO()):
            return T.run(self.pdf, 7, self.title, self.options, replace=replace, trash=self.trash)

    def test_title_follows_the_template(self):
        fm, _ = T.settings()
        self.assertTrue(T.name_pattern(fm).fullmatch(self.title))
        self.assertEqual(T.name_pattern(fm).fullmatch(self.title)["grade"], "7")
        self.assertIn("A. Author, B. Author", self.title)

    def test_plan_writes_nothing(self):
        p = T.plan(self.pdf, 7, self.title, self.options)
        self.assertEqual([r[0] for r in p["sections"]], ["1.1", "1.2", "2.1", "2.2"])
        self.assertEqual(p["problems"], [])
        self.assertEqual(p["existing"], [])
        self.assertFalse(p["pdf"].exists())
        self.assertFalse(self.cur.exists())

    def test_run_keeps_the_book_the_common_way(self):
        r = self.run_import()
        self.assertEqual(r["pdf"].name, self.title + ".pdf")
        self.assertTrue(self.pdf.exists())   # the source is only read
        self.assertEqual(r["markdown"].name, "grade-07")
        self.assertIn(f'book: "{self.title}"', (r["markdown"] / "s1-01.md").read_text(encoding="utf-8"))
        index = L.frontmatter((self.cur / "textbook-grade-07.md").read_text(encoding="utf-8"))
        self.assertEqual((index["textbook"], index["sections"]), (self.title, "4"))
        self.assertEqual(r["problems"], [])
        rows, odd = T.status()
        self.assertEqual([(g, problems) for g, _, _, _, problems in rows], [("7", [])])
        self.assertEqual(odd, [])

    def test_second_import_needs_replace(self):
        self.run_import()
        with self.assertRaises(SystemExit) as e:
            self.run_import()
        self.assertIn("--replace", str(e.exception))
        self.run_import(replace=True)
        self.assertEqual(sorted(p.name for p in self.trash.iterdir()), sorted([self.title + ".pdf", "grade-07"]))
        self.assertTrue((self.root / "materials/textbooks" / (self.title + ".pdf")).exists())

    def test_pdf_already_in_place_is_converted(self):
        target = self.root / "materials/textbooks" / (self.title + ".pdf")
        target.parent.mkdir(parents=True)
        target.write_bytes(self.pdf.read_bytes())
        self.assertTrue(T.plan(target, 7, self.title, self.options)["in_place"])
        self.assertEqual(T.plan(target, 7, self.title, self.options)["existing"], [])
        with redirect_stdout(io.StringIO()):
            r = T.run(target, 7, self.title, self.options, trash=self.trash)
        self.assertTrue(target.exists())
        self.assertEqual(list(self.trash.iterdir()), [])
        self.assertEqual(len(r["sections"]), 4)

    def test_textbook_of_several_grades(self):
        fm, _ = T.settings()
        title = T.book_title(fm, "10-11", "A. Author", "Pub", "2018")
        self.assertEqual(T.name_pattern(fm).fullmatch(title)["grade"], "10-11")
        with redirect_stdout(io.StringIO()):
            r = T.run(self.pdf, "10-11", title, self.options, trash=self.trash)
        self.assertEqual(r["markdown"].name, "grade-10-11")
        index = self.cur / "textbook-grade-10-11.md"
        self.assertEqual(L.frontmatter(index.read_text(encoding="utf-8"))["grade"], "10-11")
        with mock.patch.object(L, "DATA", self.cur.parent):
            self.assertEqual(L.textbook_index(11), index)
            self.assertIsNone(L.textbook_index(9))
        rows, _ = T.status()
        self.assertEqual([(g, problems) for g, _, _, _, problems in rows], [("10-11", [])])
        with self.assertRaises(SystemExit):   # grade 11 already has the 10-11 textbook
            T.run(self.pdf, 11, T.book_title(fm, 11, "A. Author", "Pub", "2020"), self.options, trash=self.trash)

    def test_pdf_in_the_folder_under_another_name_is_renamed(self):
        old = self.root / "materials/textbooks" / "Old name.pdf"
        old.parent.mkdir(parents=True)
        old.write_bytes(self.pdf.read_bytes())
        with redirect_stdout(io.StringIO()):
            r = T.run(old, 7, self.title, self.options, trash=self.trash)
        self.assertFalse(old.exists())
        self.assertTrue(r["pdf"].exists())
        self.assertEqual(sorted(p.name for p in old.parent.iterdir()), [self.title + ".pdf"])

    def test_bad_grade(self):
        for bad in ("11-10", "x", "7-"):
            with self.assertRaises(SystemExit):
                T.grade_spec(bad)

    def test_status_finds_what_is_not_uniform(self):
        self.run_import()
        (self.root / "materials/textbooks/Other book.pdf").write_bytes(b"%PDF")
        (self.cur / "textbook-grade-07.md").unlink()
        rows, odd = T.status()
        self.assertEqual([p.name for p in odd], ["Other book.pdf"])
        self.assertEqual(rows[0][4], ["no index"])

    def test_gaps_and_legacy_letters_reported(self):
        out = Path(self.tmp.name) / "md"
        out.mkdir()
        for name, sec, a, b, body in (("s1-01.md", "1.1", 3, 4, "text " * 20), ("s1-02.md", "1.2", 7, 8, "\u00c0\u00c1 " + "text " * 20)):
            (out / name).write_text(f'---\nsection: "{sec}"\ntitle: "T"\npage_start: {a}\npage_end: {b}\npdf_start: {a}\n---\n{body}\n', encoding="utf-8")
        _, problems = T.sections_report(out)
        self.assertTrue([p for p in problems if "pages 5-6 belong to no section" in p], problems)
        self.assertTrue([p for p in problems if "legacy-encoded" in p], problems)

    def test_letters(self):
        self.assertEqual(T.letters("\u0410\u0431 \u00c0"), (2, 1))


if __name__ == "__main__":
    unittest.main()
