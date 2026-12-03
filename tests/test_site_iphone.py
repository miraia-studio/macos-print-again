# The iPhone page and its links (iphone-printing Requirement 9). All inputs
# are synthetic.
import json
import tempfile
import unittest
from pathlib import Path

from hypothesis import given, strategies as st

from resurrect.builder.errors import Stop
from resurrect.site import checks, iphonepage, pages, texts
from tests.test_site_pages import LINKS, make_driver, parse

SHA = "a" * 64


def app_data(**package):
    data = {"format": 1, "development_build": False,
            "app": {"name": "printagain iPhone Sharing", "version": "1.0",
                    "bundle_id": "invalid.resurrect.iphone-sharing"},
            "package": {"file": "printagain-iphone-sharing-1.0.pkg", "sha256": SHA,
                        "size": 132000, "signed": True, "notarized": True,
                        "identifier": "invalid.resurrect.iphone-sharing.app"},
            "installed": [], "built_with": {"macos": "26.5.2", "builder": "1.0"}}
    data["package"].update(package)
    return data


def write(folder, name, value):
    path = Path(folder) / name
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


class LoadTests(unittest.TestCase):
    def test_load_app(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = iphonepage.load_app(write(tmp, "data.json", app_data()))
        self.assertEqual(data["app"]["version"], "1.0")

    def test_bad_app_data_stops(self):
        for change in ({"notarized": "yes"}, {"size": True}, {"file": "a/b.pkg"},
                       {"sha256": "short"}):
            with self.subTest(change), tempfile.TemporaryDirectory() as tmp:
                with self.assertRaises(Stop) as caught:
                    iphonepage.load_app(write(tmp, "data.json", app_data(**change)))
                self.assertIn("is not a data.json of the iPhone sharing app",
                              caught.exception.message)

    def test_reports(self):
        entry = {"date": "2026-12-03", "macos": "26.5.2", "package_sha256": SHA,
                 "job": "synthetic-1", "paper": "Synthetic page, all there."}
        other = dict(entry, package_sha256="b" * 64)
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(iphonepage.load_reports(Path(tmp) / "none.json", SHA), [])
            path = write(tmp, "reports.json", {"format": 1, "prints": [entry, other]})
            self.assertEqual(iphonepage.load_reports(path, SHA), [entry])
            bad = write(tmp, "bad.json", {"format": 1, "prints": [dict(entry, date="3 Dec")]})
            with self.assertRaises(Stop):
                iphonepage.load_reports(bad, SHA)

    def test_counts_for_a_later_build(self):
        entry = {"date": "2026-12-03", "macos": "26.5.2", "package_sha256": "b" * 64,
                 "job": "synthetic-1", "paper": "Synthetic page.",
                 "counts_for": [SHA], "difference": "one synthetic line of text"}
        with tempfile.TemporaryDirectory() as tmp:
            path = write(tmp, "reports.json", {"format": 1, "prints": [entry]})
            shown = iphonepage.load_reports(path, SHA)
            self.assertEqual(iphonepage.fact(shown),
                             "An earlier build of this version, which differed only in "
                             "one synthetic line of text, printed from an iPhone with "
                             "macOS 26 on 3 December 2026.")
            self.assertEqual(iphonepage.load_reports(path, "c" * 64), [])
            bad = write(tmp, "bad.json", {"format": 1, "prints": [
                dict(entry, difference="")]})
            with self.assertRaises(Stop):
                iphonepage.load_reports(bad, SHA)

    def test_fact(self):
        self.assertEqual(iphonepage.fact([]), iphonepage.NOT_REPORTED)
        prints = [{"date": "2026-12-03", "macos": "26.5.2"},
                  {"date": "2026-11-02", "macos": "26.1"}]
        self.assertEqual(iphonepage.fact(prints),
                         "Printed from an iPhone through this app with macOS 26 on "
                         "3 December 2026.")


class PageTests(unittest.TestCase):
    def render(self, data=None, repository=None):
        data = data or app_data()
        html = iphonepage.iphone_page(data, data["package"]["file"], [], repository)
        checks.check_page(iphonepage.PAGE, html, {data["package"]["file"], "index.html"})
        return html, parse(html).root

    def test_notarized_page(self):
        html, root = self.render(repository="https://example.invalid/repo")
        text = root.text()
        self.assertIn(iphonepage.WARNING, text)
        self.assertIn(iphonepage.TRIED, text)
        self.assertIn("Signed with my Apple Developer ID and checked by Apple.", text)
        self.assertIn("Show to iPhone", text)
        self.assertIn(SHA, text)
        self.assertNotIn("Open Anyway", text)
        self.assertIn('href="https://example.invalid/repo"', html)

    def test_unsigned_page_says_so(self):
        _html, root = self.render(app_data(signed=False, notarized=False))
        self.assertIn("Not signed", root.text())

    @given(st.text(min_size=1, max_size=40))
    def test_values_are_escaped(self, name):
        data = app_data(file=name.replace("/", "_") or "x")
        html = iphonepage.iphone_page(data, "x.pkg", [], None)
        self.assertNotIn("<script", html.lower())


class LinkTests(unittest.TestCase):
    def test_model_page_names_the_app_only_with_the_iphone_page(self):
        driver = make_driver()
        model = driver.data["models"][0]
        plain = parse(pages.model_page(driver, model, LINKS)).root.text()
        with_app = pages.model_page(driver, model, LINKS, iphone=True)
        self.assertIn(" ".join(texts.NOT_DONE.split()), plain)
        self.assertNotIn("iphone.html", pages.model_page(driver, model, LINKS))
        self.assertIn('href="iphone.html"', with_app)
        self.assertIn("a separate app does that", parse(with_app).root.text())

    def test_home_page_links_only_with_the_iphone_page(self):
        driver = make_driver()
        self.assertNotIn("iphone.html", pages.home_page([driver], LINKS))
        self.assertIn('href="iphone.html"', pages.home_page([driver], LINKS, True))


if __name__ == "__main__":
    unittest.main()
