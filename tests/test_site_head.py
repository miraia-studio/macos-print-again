from __future__ import annotations

# Tests for the page head of the website (design.md, "Page head";
# Requirements 4.9 and 4.12): the stylesheet link and the two icon links
# on every generated page, and the link rule of check_page.
#
# The site is written by main into a temporary folder from the synthetic
# inputs of tests/site_inputs.py. No network, no printer, no sudo.

import contextlib
import io
import os
import unittest
from html.parser import HTMLParser
from pathlib import Path
from typing import List, Optional, Tuple

from resurrect.builder.errors import Stop
from resurrect.site import checks, texts
from resurrect.site.__main__ import main
from tests.site_inputs import SiteInputs

# The links of Requirement 4.12, held here as literal text so they cannot
# drift from the requirements.
STYLESHEET = '<link rel="stylesheet" href="style.css">'
ICON_SVG = '<link rel="icon" href="icon.svg" type="image/svg+xml">'
ICON_PNG = '<link rel="icon" href="icon.png" type="image/png">'

STYLESHEET_ATTRS = [("rel", "stylesheet"), ("href", "style.css")]
ICON_SVG_ATTRS = [("rel", "icon"), ("href", "icon.svg"),
                  ("type", "image/svg+xml")]
ICON_PNG_ATTRS = [("rel", "icon"), ("href", "icon.png"), ("type", "image/png")]

HOME = "index.html"
BUILD_PAGE = "build-it-yourself.html"
MODEL_PAGES = ["synthetic-one.html", "synthetic-two.html"]
PAGES = [HOME, BUILD_PAGE] + MODEL_PAGES

Attrs = List[Tuple[str, Optional[str]]]


class _Head(HTMLParser):
    """Every start tag in order, and every <link> with its attributes."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tags: List[Tuple[str, Attrs]] = []
        self.links: List[Attrs] = []

    def handle_starttag(self, tag, attrs) -> None:
        self.tags.append((tag, list(attrs)))
        if tag == "link":
            self.links.append(list(attrs))

    def handle_startendtag(self, tag, attrs) -> None:
        self.handle_starttag(tag, attrs)


def read_head(html: str) -> _Head:
    reader = _Head()
    reader.feed(html)
    reader.close()
    return reader


def write_site() -> Tuple[SiteInputs, Path]:
    """Run main on the synthetic inputs; return the folder and --out."""
    inputs = SiteInputs()
    stdout, stderr = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        code = main([str(inputs.data_file), "--out", str(inputs.out),
                     "--recipes", str(inputs.recipes)])
    if code != 0:
        inputs.close()
        raise AssertionError(f"main exited with {code}: {stderr.getvalue()}")
    return inputs, inputs.out


class SiteHeadTestCase(unittest.TestCase):
    """One site written by main for the whole class."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.inputs, cls.out = write_site()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.inputs.close()

    def page(self, name: str) -> str:
        return (self.out / name).read_text(encoding="utf-8")

    def site_files(self) -> List[str]:
        return sorted(os.listdir(self.out))


class IconLinksTest(SiteHeadTestCase):
    """Requirement 4.12, 4.9: every page holds, after the stylesheet link,
    exactly the two icon links, and no other <link>."""

    def test_pages_written(self) -> None:
        html_files = sorted(n for n in self.site_files() if n.endswith(".html"))
        self.assertEqual(html_files, sorted(PAGES))

    def test_every_page_has_exactly_the_three_links(self) -> None:
        for name in PAGES:
            with self.subTest(page=name):
                head = read_head(self.page(name))
                self.assertEqual(head.links, [STYLESHEET_ATTRS, ICON_SVG_ATTRS,
                                              ICON_PNG_ATTRS])

    def test_icon_links_follow_the_stylesheet_link(self) -> None:
        for name in PAGES:
            with self.subTest(page=name):
                tags = read_head(self.page(name)).tags
                index = tags.index(("link", STYLESHEET_ATTRS))
                self.assertEqual(tags[index + 1], ("link", ICON_SVG_ATTRS))
                self.assertEqual(tags[index + 2], ("link", ICON_PNG_ATTRS))

    def test_links_written_as_text(self) -> None:
        for name in PAGES:
            with self.subTest(page=name):
                html = self.page(name)
                self.assertIn(STYLESHEET + "\n" + ICON_SVG + "\n" + ICON_PNG,
                              html)
                self.assertEqual(html.count("<link"), 3)

    def test_icon_files_written(self) -> None:
        self.assertIn("icon.svg", self.site_files())
        self.assertIn("icon.png", self.site_files())


class LinkRuleTest(SiteHeadTestCase):
    """check_page stops at step pages on a page whose links break 4.12."""

    def assert_link_stop(self, name: str, html: str) -> None:
        with self.assertRaises(Stop) as caught:
            checks.check_page(name, html, self.site_files())
        self.assertEqual(caught.exception.step, "pages")
        self.assertEqual(caught.exception.message,
                         f"{name} must have exactly the stylesheet link "
                         "and the two icon links")

    def changed(self, name: str, old: str, new: str) -> str:
        html = self.page(name)
        self.assertEqual(html.count(old), 1)
        return html.replace(old, new)

    def test_generated_pages_pass(self) -> None:
        for name in PAGES:
            with self.subTest(page=name):
                checks.check_page(name, self.page(name), self.site_files())

    def test_missing_svg_icon_link(self) -> None:
        for name in PAGES:
            with self.subTest(page=name):
                self.assert_link_stop(name, self.changed(name, ICON_SVG + "\n",
                                                         ""))

    def test_missing_png_icon_link(self) -> None:
        for name in PAGES:
            with self.subTest(page=name):
                self.assert_link_stop(name, self.changed(name, ICON_PNG + "\n",
                                                         ""))

    def test_extra_link(self) -> None:
        extra = '<link rel="icon" href="icon.svg" type="image/svg+xml">'
        for name in PAGES:
            with self.subTest(page=name):
                self.assert_link_stop(
                    name, self.changed(name, ICON_PNG,
                                       ICON_PNG + "\n" + extra))

    def test_extra_other_link(self) -> None:
        extra = '<link rel="preload" href="style.css">'
        for name in PAGES:
            with self.subTest(page=name):
                self.assert_link_stop(
                    name, self.changed(name, STYLESHEET,
                                       extra + "\n" + STYLESHEET))

    def test_icon_links_in_another_order(self) -> None:
        for name in PAGES:
            with self.subTest(page=name):
                self.assert_link_stop(
                    name, self.changed(name, ICON_SVG + "\n" + ICON_PNG,
                                       ICON_PNG + "\n" + ICON_SVG))

    def test_stylesheet_after_icon_links(self) -> None:
        for name in PAGES:
            with self.subTest(page=name):
                self.assert_link_stop(
                    name, self.changed(
                        name, STYLESHEET + "\n" + ICON_SVG + "\n" + ICON_PNG,
                        ICON_SVG + "\n" + ICON_PNG + "\n" + STYLESHEET))

    def test_attributes_in_another_order(self) -> None:
        swapped = '<link rel="icon" type="image/png" href="icon.png">'
        for name in PAGES:
            with self.subTest(page=name):
                self.assert_link_stop(name, self.changed(name, ICON_PNG,
                                                         swapped))

    def test_attribute_with_another_value(self) -> None:
        other = '<link rel="icon" href="icon.png" type="image/x-icon">'
        for name in PAGES:
            with self.subTest(page=name):
                self.assert_link_stop(name, self.changed(name, ICON_PNG, other))


# Task 11.21 adds the SITE_NAME tests below.

# Requirement 2.15, held as literal text so it cannot drift.
SITE_NAME = "printagain"
TITLE_END = " - printagain"
MODEL_NAMES = {"synthetic-one.html": "Synthetic One",
               "synthetic-two.html": "Synthetic Two"}
VOID_TAGS = {"meta", "link", "br", "img", "input", "hr", "wbr", "source"}


class _Regions(HTMLParser):
    """The text inside <title>, the top row (header.top), the site-name
    link in the top row (with its href), and each span.window-title."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: List[Tuple[str, List[str]]] = []
        self.text = {"title": [], "top": [], "site-name": [],
                     "window-title": []}
        self.site_name_links: List[Attrs] = []
        self.window_titles = 0

    def _inside(self, tag: str, cls: str) -> bool:
        return any(t == tag and cls in c for t, c in self.stack)

    def handle_starttag(self, tag, attrs) -> None:
        classes = (dict(attrs).get("class") or "").split()
        if (tag == "a" and "site-name" in classes
                and self._inside("header", "top")):
            self.site_name_links.append(list(attrs))
        if tag == "span" and "window-title" in classes:
            self.window_titles += 1
        if tag not in VOID_TAGS:
            self.stack.append((tag, classes))

    def handle_endtag(self, tag) -> None:
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                return

    def handle_data(self, data) -> None:
        if any(t == "title" for t, _ in self.stack):
            self.text["title"].append(data)
        if self._inside("header", "top"):
            self.text["top"].append(data)
            if self._inside("a", "site-name"):
                self.text["site-name"].append(data)
        if self._inside("span", "window-title"):
            self.text["window-title"].append(data)

    def joined(self, key: str) -> str:
        return "".join(self.text[key])


def read_regions(html: str) -> _Regions:
    reader = _Regions()
    reader.feed(html)
    reader.close()
    return reader


class SiteNameTest(SiteHeadTestCase):
    """Requirement 2.15: SITE_NAME is printagain, shown next to the mark in
    the top row of every page, in the <title> of every page, and as the
    window title of the Home_Page. "resurrect" is not shown in those places."""

    def expected_title(self, name: str) -> str:
        if name == HOME:
            title = texts.HOME_TITLE
        elif name == BUILD_PAGE:
            title = texts.BUILD_TITLE
        else:
            title = texts.MODEL_TITLE.format(model_name=MODEL_NAMES[name])
        return title + TITLE_END

    def test_site_name_constant(self) -> None:
        self.assertEqual(texts.SITE_NAME, "printagain")
        self.assertEqual(texts.PAGE_TITLE.format(title="X",
                                                 site=texts.SITE_NAME),
                         "X - printagain")

    def test_site_name_link_in_top_row(self) -> None:
        for name in PAGES:
            with self.subTest(page=name):
                regions = read_regions(self.page(name))
                self.assertEqual(len(regions.site_name_links), 1)
                self.assertEqual(dict(regions.site_name_links[0])["href"],
                                 HOME)
                self.assertEqual(regions.joined("site-name").strip(),
                                 SITE_NAME)
                self.assertIn(SITE_NAME, regions.joined("top"))

    def test_site_name_ends_every_title(self) -> None:
        for name in PAGES:
            with self.subTest(page=name):
                regions = read_regions(self.page(name))
                title = regions.joined("title")
                self.assertTrue(title.endswith(TITLE_END), title)
                self.assertEqual(title, self.expected_title(name))
                self.assertEqual(self.page(name).count("<title>"), 1)

    def test_site_name_is_home_window_title(self) -> None:
        regions = read_regions(self.page(HOME))
        self.assertEqual(regions.window_titles, 1)
        self.assertEqual(regions.joined("window-title"), SITE_NAME)

    def test_no_resurrect_in_top_row_titles_or_window_titles(self) -> None:
        for name in PAGES:
            with self.subTest(page=name):
                regions = read_regions(self.page(name))
                self.assertEqual(regions.window_titles, 1)
                for key in ("top", "title", "window-title"):
                    self.assertNotIn("resurrect",
                                     regions.joined(key).lower(), key)


if __name__ == "__main__":
    unittest.main()
