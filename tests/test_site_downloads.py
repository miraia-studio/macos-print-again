"""Download counts on the site (resurrect/site/downloads.py): the marker the
Generator writes, the daily update of a published folder, and the input file.
No network: fetch() is not called here."""
import json
import tempfile
import unittest
from pathlib import Path

from resurrect.site import downloads, texts

PKG = "resurrect-brlaser-6.2.8.1.pkg"
OTHER = "resurrect-splix-2.0.2.pkg"


class LineTests(unittest.TestCase):
    def tearDown(self) -> None:
        downloads.COUNTS = None

    def test_no_counts_no_line(self) -> None:
        downloads.COUNTS = None
        self.assertEqual(downloads.line(texts.MODEL_DOWNLOADS, [PKG]), [])

    def test_line_holds_a_marker_with_the_sum(self) -> None:
        downloads.COUNTS = {PKG: 5, OTHER: 3, "other.zip": 9}
        [html] = downloads.line(texts.HOME_DOWNLOADS, [PKG, OTHER])
        self.assertEqual(html, '<p class="downloads-line">Downloads: '
                               f'<span class="downloads" data-files="{PKG} {OTHER}">8</span></p>')

    def test_unknown_file_counts_zero(self) -> None:
        downloads.COUNTS = {}
        [html] = downloads.line(texts.MODEL_DOWNLOADS, [PKG])
        self.assertIn(">0</span>", html)


class UpdateTests(unittest.TestCase):
    def test_update_rewrites_only_markers_and_reports_changed_pages(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            a = Path(d, "a.html")
            a.write_text(f'<p>x <span class="downloads" data-files="{PKG}">5</span>.</p>', "utf-8")
            Path(d, "b.html").write_text("<p>no marker</p>", "utf-8")
            Path(d, "c.txt").write_text(f'<span class="downloads" data-files="{PKG}">1</span>', "utf-8")
            changed = downloads.update(d, {PKG: 12})
            self.assertEqual(changed, ["a.html"])
            self.assertIn(">12</span>", a.read_text("utf-8"))
            self.assertIn(">1</span>", Path(d, "c.txt").read_text("utf-8"))
            self.assertEqual(downloads.update(d, {PKG: 12}), [])


class LoadTests(unittest.TestCase):
    def test_load_accepts_counts_and_refuses_other_data(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            good, bad = Path(d, "g.json"), Path(d, "b.json")
            good.write_text(json.dumps({PKG: 4}), "utf-8")
            bad.write_text(json.dumps({PKG: -1}), "utf-8")
            self.assertEqual(downloads.load(str(good)), {PKG: 4})
            with self.assertRaises(ValueError):
                downloads.load(str(bad))

    def test_fetch_refuses_a_bad_repository_name(self) -> None:
        with self.assertRaises(ValueError):
            downloads.fetch("not a repo")


if __name__ == "__main__":
    unittest.main()
