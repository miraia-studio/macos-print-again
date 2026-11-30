from __future__ import annotations
# Example tests for resurrect/site/pages.py: the Home_Page and the
# Model_Page, read back with html.parser. All inputs are synthetic.
import contextlib
import copy
import io
import posixpath
import unittest
from html.parser import HTMLParser
from pathlib import Path
from typing import List, Optional, Union

from hypothesis import assume, given, settings
from hypothesis import strategies as st

from resurrect.builder.errors import Stop
from resurrect.site import pages, texts
from resurrect.site.checks import RESERVED_SLUGS, is_https, slug
from resurrect.site.datafile import Driver, load_data_file
from resurrect.site.reports import Reports, load_reports
from tests import site_inputs
from tests.site_inputs import (ARCHIVE_FILE, COMMIT, DRIVER_ID, PACKAGE_FILE,
                               SiteInputs, synthetic_data, synthetic_reports)

VOID = {"meta", "link", "br", "hr", "img", "input"}
SETTINGS = site_inputs.SETTINGS_FOLDER
LINKS = {PACKAGE_FILE: PACKAGE_FILE, ARCHIVE_FILE: ARCHIVE_FILE}


# A small tree of the parsed page.

class Node:
    def __init__(self, tag: str, attrs: dict, parent: Optional["Node"]):
        self.tag = tag
        self.attrs = attrs
        self.parent = parent
        self.children: List[Union["Node", str]] = []

    def nodes(self) -> List["Node"]:
        return [c for c in self.children if isinstance(c, Node)]

    def text(self) -> str:
        """All text inside, with each run of whitespace collapsed."""
        parts: List[str] = []

        def walk(node: "Node") -> None:
            for child in node.children:
                if isinstance(child, str):
                    parts.append(child)
                else:
                    walk(child)
        walk(self)
        return " ".join("".join(parts).split())

    def raw_text(self) -> str:
        """All text inside, unchanged."""
        return "".join(c if isinstance(c, str) else c.raw_text()
                       for c in self.children)

    def own_text(self) -> str:
        """The text of this node without the text of nested lists."""
        parts: List[str] = []
        for child in self.children:
            if isinstance(child, str):
                parts.append(child)
            elif child.tag not in ("ul", "ol"):
                parts.append(child.raw_text())
        return " ".join("".join(parts).split())

    def find_all(self, tag: Optional[str] = None,
                 cls: Optional[str] = None) -> List["Node"]:
        found: List[Node] = []
        for child in self.nodes():
            if ((tag is None or child.tag == tag)
                    and (cls is None or child.attrs.get("class") == cls)):
                found.append(child)
            found.extend(child.find_all(tag, cls))
        return found

    def find(self, tag: Optional[str] = None,
             cls: Optional[str] = None) -> "Node":
        found = self.find_all(tag, cls)
        if not found:
            raise AssertionError(f"no <{tag}> of class {cls}")
        return found[0]


class TreeParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Node("#root", {}, None)
        self.current = self.root
        self.tags: List[str] = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        node = Node(tag, dict(attrs), self.current)
        self.current.children.append(node)
        if tag not in VOID:
            self.current = node

    def handle_startendtag(self, tag, attrs):
        self.tags.append(tag)
        self.current.children.append(Node(tag, dict(attrs), self.current))

    def handle_endtag(self, tag):
        node = self.current
        while node is not None and node.tag != tag:
            node = node.parent
        if node is None or node.parent is None:
            raise AssertionError(f"unmatched </{tag}>")
        self.current = node.parent

    def handle_data(self, data):
        self.current.children.append(data)


def parse(page: str) -> TreeParser:
    parser = TreeParser()
    parser.feed(page)
    parser.close()
    return parser


def collapse(text: str) -> str:
    return " ".join(text.split())


# Building drivers from synthetic inputs, through the real loaders.

def make_driver(data: Optional[dict] = None, reports=None) -> Driver:
    with SiteInputs(data=data, reports=reports) as inputs:
        driver = load_data_file(inputs.data_file)
        driver.reports = load_reports(driver, inputs.recipes,
                                      say=lambda line: None)
    return driver


def other_driver_data() -> dict:
    """A second synthetic driver with the id "another", whose id sorts
    before "synthetic"."""
    data = synthetic_data()
    data["driver"]["id"] = "another"
    data["driver"]["name"] = "another synthetic driver"
    data["driver"]["credit"] = "Another Synthetic Author"
    for entry in data["installed"]:
        entry["path"] = entry["path"].replace(DRIVER_ID, "another")
    data["models"] = [copy.deepcopy(data["models"][0])]
    data["models"][0]["model_name"] = "Another Synthetic Model"
    data["models"][0]["use_name"] = "Another Synthetic Model (Resurrect)"
    data["excluded"] = []
    return data


def brlaser_like_installed(driver_id: str) -> List[dict]:
    """The shape of the brlaser `installed` list, sorted by path: three
    settings files, the notes folder, one filter."""
    return [
        {"path": f"{SETTINGS}Resurrect-{driver_id}-Synthetic-A.ppd.gz", "mode": "644"},
        {"path": f"{SETTINGS}Resurrect-{driver_id}-Synthetic-B.ppd.gz", "mode": "644"},
        {"path": f"{SETTINGS}Resurrect-{driver_id}-Synthetic-C.ppd.gz", "mode": "644"},
        {"path": f"/Library/Printers/Resurrect/{driver_id}/COPYING", "mode": "644"},
        {"path": f"/Library/Printers/Resurrect/{driver_id}/SOURCE.txt", "mode": "644"},
        {"path": f"/usr/libexec/cups/filter/rasterto{driver_id}-resurrect-1.0",
         "mode": "755"},
    ]


def model_of(driver: Driver, name: str) -> dict:
    return next(m for m in driver.data["models"] if m["model_name"] == name)


def main_of(tree: TreeParser) -> Node:
    return tree.root.find("main")


class ModelParts:
    """The parts of a parsed Model_Page, found by their elements and
    classes as in the design's "Model_Page"."""

    def __init__(self, tree: TreeParser):
        main = main_of(tree)
        self.main = main
        self.for_you = main.find("section", "card for-you")
        self.tested = main.find("p", "tested")
        self.notes = [n for n in main.nodes() if n.attrs.get("class") == "note"]
        self.get = main.find("div", "get")
        self.install = main.find("ol", "steps")
        self.not_done = main.find("section", "card")
        self.removal = main.find("section", "removal")
        self.tech = main.find("details", "tech")


def parts_of(page: str) -> ModelParts:
    return ModelParts(parse(page))


class CommonPageTests(unittest.TestCase):
    """Requirements 3.10, 4.6, 4.11: every page has lang="en"; only a
    Model_Page has images, the screenshots of pages.SCREENSHOTS."""

    def test_lang_and_images(self):
        driver = make_driver()
        home = pages.home_page([driver], LINKS)
        model = pages.model_page(driver, driver.data["models"][0], LINKS)
        for page in (home, model):
            tree = parse(page)
            html_node = tree.root.find("html")
            self.assertEqual(html_node.attrs.get("lang"), "en")
            self.assertTrue(page.startswith("<!DOCTYPE html>\n"))
        self.assertNotIn("img", parse(home).tags)
        images = parse(model).root.find_all("img")
        self.assertEqual([(i.attrs["src"], i.attrs["alt"]) for i in images],
                         [(name, alt) for _s, _n, name, alt in pages.SCREENSHOTS])

    def test_screenshots_follow_their_sub_steps(self):
        driver = make_driver()
        tree = parse(pages.model_page(driver, driver.data["models"][0], LINKS))
        steps = tree.root.find("ol", "steps").nodes()
        for step, sub, name, _alt in pages.SCREENSHOTS:
            item = steps[step - 1].find("ol").nodes()[sub - 1]
            self.assertEqual([i.attrs["src"] for i in item.find_all("img")],
                             [name])
            # Half the pixel size, read from the PNG header.
            data = pages.screenshot_bytes(name)
            self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
            width = int.from_bytes(data[16:20], "big")
            self.assertEqual(item.find("img").attrs["width"], str(width // 2))

    def test_bin_note_before_the_steps(self):
        driver = make_driver()
        parts = parts_of(pages.model_page(driver, driver.data["models"][0], LINKS))
        top = parts.main.nodes()
        note = top.index(parts.install) - 1
        self.assertEqual(top[note].attrs.get("class"), "bin-note")
        self.assertEqual(top[note].text(),
                         "On a Mac set to British English, Trash is called Bin.")


class HomePageTests(unittest.TestCase):
    """Requirements 2.6 to 2.8, 2.10, 5.6."""

    def setUp(self):
        self.synthetic = make_driver()
        self.another = make_driver(other_driver_data())
        self.page = pages.home_page([self.synthetic, self.another], LINKS)
        self.tree = parse(self.page)
        self.main = main_of(self.tree)

    def test_heading_and_problem_first(self):
        heading = "Does your printer print blank pages from your Mac?"
        problem = ("macOS can pick a general driver that the printer does not "
                   "understand. The pages can then come out blank, or nothing "
                   "prints, and macOS shows no error. Find your printer below. "
                   "For each model you get one free installer with an "
                   "open-source driver, and short steps. The drivers are written "
                   "by their open-source authors; we only package them.")
        self.assertEqual(texts.HOME_HEADING, heading)
        self.assertEqual(texts.HOME_PROBLEM, problem)
        hero = self.main.nodes()[0]
        self.assertEqual([n.tag for n in hero.nodes()[:3]], ["h1", "p", "p"])
        self.assertEqual(hero.nodes()[0].text(), heading)
        self.assertEqual(hero.nodes()[1].text(), texts.HOME_FREE)
        self.assertEqual(hero.nodes()[2].text(), problem)
        # The heading and the problem come before the first brand Fold.
        top = self.main.nodes()
        brand_at = next(i for i, n in enumerate(top)
                        if n.attrs.get("class") == "brand")
        self.assertLess(0, brand_at)

    def test_models_grouped_by_brand_in_name_order(self):
        found = self.main.find_all("details", "brand")
        self.assertEqual([s.find("summary").text() for s in found],
                         ["Synthetic (3)"])
        self.assertEqual(
            [a.text() for a in found[0].find("ul", "model-list")
             .find_all("a", "model-name")],
            ["Another Synthetic Model", "Synthetic One", "Synthetic Two"])

    def test_model_links_are_slug_html(self):
        brand = self.main.find("details", "brand")
        hrefs = [a.attrs["href"] for a in brand.find_all("a", "model-name")]
        self.assertEqual(hrefs, ["another-synthetic-model.html",
                                 "synthetic-one.html", "synthetic-two.html"])

    def test_excluded_model_with_reason_and_no_link(self):
        fold = self.main.find("details", "excluded")
        excluded = [li for li in fold.find_all("li")
                    if li.find_all("span", "reason")]
        self.assertEqual(len(excluded), 1)
        item = excluded[0]
        self.assertEqual(item.text(), "Synthetic Excluded: a synthetic reason "
                                      "for leaving this model out")
        self.assertEqual(item.find("span", "model-name").raw_text(),
                         "Synthetic Excluded")
        self.assertEqual(item.find("span", "reason").raw_text(),
                         "a synthetic reason for leaving this model out")
        self.assertEqual(item.find_all("a"), [])
        hrefs = [a.attrs.get("href") for a in self.tree.root.find_all("a")]
        self.assertNotIn("synthetic-excluded.html", hrefs)

    def test_driver_name_credit_licence_source(self):
        sources = self.main.find("section", "sources")
        self.assertEqual(sources.find("h2").text(), "Where the drivers come from")
        self.assertEqual([h.text() for h in sources.find_all("h3")],
                         ["another synthetic driver", "synthetic driver"])
        lines = [p.text() for p in sources.find_all("p")]
        self.assertIn("Credit: Synthetic Author.", lines)
        self.assertIn("Licence: GPL-2.0-or-later.", lines)
        source = "https://example.invalid/synthetic/driver.git"
        self.assertIn(f"Source: {source}", lines)
        self.assertIn(source, [a.attrs["href"] for a in sources.find_all("a")])

    def test_development_line(self):
        line = "Development build. Do not publish."
        self.assertEqual(texts.DEVELOPMENT, line)
        marked = [p.text() for p in self.tree.root.find_all("p", "development")]
        self.assertEqual(marked, [line])
        released = make_driver(synthetic_data(development_build=False))
        tree = parse(pages.home_page([released], LINKS))
        self.assertEqual(tree.root.find_all("p", "development"), [])
        self.assertNotIn(line, tree.root.text())


class HomePageLayoutTests(unittest.TestCase):
    """Task 11.2: Requirements 2.7, 2.8, 2.10 to 2.13, 5.6. The brand
    Folds themselves are tested in tests/test_site_brands.py."""

    def setUp(self):
        self.synthetic = make_driver()
        self.another = make_driver(other_driver_data())
        self.page = pages.home_page([self.synthetic, self.another], LINKS)
        self.tree = parse(self.page)
        self.main = main_of(self.tree)

    def test_heading_and_problem_first_in_window(self):
        window = self.tree.root.find("div", "window")
        self.assertEqual([(n.tag, n.attrs.get("class")) for n in window.nodes()],
                         [("div", "titlebar"), ("main", None)])
        self.assertIs(window.find("main"), self.main)
        hero = self.main.nodes()[0]
        self.assertEqual(hero.attrs.get("class"), "hero")
        self.assertEqual([(n.tag, n.attrs.get("class"), n.text())
                          for n in hero.nodes()[:3]],
                         [("h1", None, texts.HOME_HEADING),
                          ("p", "free", texts.HOME_FREE),
                          ("p", None, texts.HOME_PROBLEM)])
        self.assertEqual(self.main.find_all("h1"), [hero.nodes()[0]])
        # The first text of <main> is the heading, the free line, then the
        # problem.
        self.assertTrue(self.main.text().startswith(
            f"{texts.HOME_HEADING} {texts.HOME_FREE} "
            f"{collapse(texts.HOME_PROBLEM)} "))
        # Both come before the search block.
        tags = [(n.tag, n.attrs.get("class")) for n in hero.nodes()]
        self.assertLess(tags.index(("p", None)), tags.index(("div", "search")))

    def test_search_block_hidden_and_hint_shown(self):
        hero = self.main.nodes()[0]
        search = hero.find("div", "search")
        self.assertIn("hidden", search.attrs)
        self.assertEqual(search.find("label").text(), texts.SEARCH_LABEL)
        self.assertEqual(search.find("label").attrs.get("for"), "q")
        field = search.find("input")
        self.assertEqual(field.attrs.get("id"), "q")
        self.assertEqual(field.attrs.get("type"), "search")
        self.assertEqual(field.attrs.get("placeholder"), texts.SEARCH_PLACEHOLDER)
        self.assertEqual(self.tree.root.find_all("form"), [])
        hints = self.tree.root.find_all("p", "search-hint")
        self.assertEqual(len(hints), 1)
        self.assertEqual(hints[0].text(), texts.SEARCH_HINT)
        self.assertNotIn("hidden", hints[0].attrs)
        self.assertEqual(hints[0].parent, hero)
        # The hint follows the search block in the hero.
        self.assertEqual(hero.nodes().index(hints[0]),
                         hero.nodes().index(search) + 1)

    def test_order_of_parts(self):
        top = [(n.tag, n.attrs.get("class")) for n in self.main.nodes()]
        brands = [i for i, part in enumerate(top) if part == ("details", "brand")]
        self.assertTrue(brands)
        self.assertEqual(brands, list(range(1, 1 + len(brands))))
        self.assertEqual(top[0], ("div", "hero"))
        self.assertEqual(top[brands[-1] + 1:], [
            ("section", "card build-block"), ("section", "familiar"),
            ("details", "excluded"), ("section", "sources")])
        block = self.main.find("section", "card build-block")
        self.assertEqual(block.find("h2").text(), texts.HOME_BUILD_HEADING)
        familiar = self.main.find("section", "familiar")
        self.assertEqual(familiar.find("h2").text(), texts.FAMILIAR_HEADING)
        sources = self.main.nodes()[-1]
        self.assertEqual(sources.find("h2").text(), texts.SOURCES_HEADING)

    def test_excluded_fold_with_count(self):
        folds = self.main.find_all("details", "excluded")
        self.assertEqual(len(folds), 1)
        # site_inputs has one entry with printer true and one with false;
        # only the first is counted and listed.
        self.assertEqual(folds[0].find("summary").text(),
                         texts.EXCLUDED_SUMMARY.format(count=1))
        self.assertEqual(
            texts.EXCLUDED_SUMMARY.format(count=1),
            "Models the driver lists but this installer does not serve (1)")
        items = folds[0].find("ul").nodes()
        self.assertEqual([li.find("span", "model-name").raw_text()
                          for li in items], ["Synthetic Excluded"])
        self.assertNotIn("Synthetic Test Entry", self.tree.root.text())

    def test_development_line_exactly_once(self):
        # Both drivers are development builds: the line is still shown once,
        # in the hero after HOME_PROBLEM.
        self.assertTrue(self.synthetic.data["development_build"])
        self.assertTrue(self.another.data["development_build"])
        lines = self.tree.root.find_all("p", "development")
        self.assertEqual([p.text() for p in lines], [texts.DEVELOPMENT])
        self.assertEqual(self.tree.root.text().count(texts.DEVELOPMENT), 1)
        hero = self.main.nodes()[0]
        self.assertEqual(hero.nodes()[3], lines[0])

    def test_development_line_absent_when_false(self):
        released = [make_driver(synthetic_data(development_build=False))]
        other = other_driver_data()
        other["development_build"] = False
        released.append(make_driver(other))
        tree = parse(pages.home_page(released, LINKS))
        self.assertEqual(tree.root.find_all("p", "development"), [])
        self.assertNotIn(texts.DEVELOPMENT, tree.root.text())
        hero = main_of(tree).nodes()[0]
        self.assertEqual([n.attrs.get("class") for n in hero.nodes()[:4]],
                         [None, "free", None, "search"])


class ModelPageTests(unittest.TestCase):
    """Requirements 3.1 to 3.11, 3.19 to 3.21, 5.6."""

    def setUp(self):
        self.driver = make_driver()
        self.model = model_of(self.driver, "Synthetic One")
        self.links = {PACKAGE_FILE: "https://example.invalid/r/" + PACKAGE_FILE,
                      ARCHIVE_FILE: "https://example.invalid/r/" + ARCHIVE_FILE}
        self.page = pages.model_page(self.driver, self.model, self.links)
        self.tree = parse(self.page)
        self.parts = ModelParts(self.tree)
        self.for_you_line = texts.FOR_YOU.format(model_name="Synthetic One")

    def test_part_order(self):
        top = self.parts.main.nodes()
        self.assertEqual([(n.tag, n.attrs.get("class")) for n in top], [
            ("nav", None), ("h1", None), ("p", "development"),
            ("section", "card for-you"), ("p", "tested"),
            ("p", "macos-support"), ("div", "get"), ("p", "bin-note"),
            ("ol", "steps"), ("section", "card"), ("section", "removal"),
            ("details", "tech")])
        nav = top[0]
        self.assertEqual(nav.find("a").attrs["href"], "index.html")
        self.assertEqual(nav.find("a").text(), texts.SITE_NAME)
        self.assertEqual(nav.find("span", "crumb").raw_text(), "Synthetic")
        self.assertEqual(top[1].raw_text(), "Synthetic One on a Mac")
        self.assertEqual(self.parts.for_you.find("h2").text(), "Is this for you?")
        self.assertEqual(self.parts.not_done.find("h2").text(),
                         "What this does not do")
        self.assertEqual(self.parts.removal.find("h2").text(),
                         "Remove the driver again")
        self.assertEqual(self.parts.tech.find("summary").text(),
                         "Technical details: driver, licence, checksums and "
                         "installed files")

    def test_no_free_line(self):
        # Requirement 2.10: the free line is on the Home_Page only.
        self.assertNotIn(texts.HOME_FREE, self.tree.root.text())
        self.assertEqual(self.tree.root.find_all("p", "free"), [])

    def test_not_reported_literal(self):
        sentence = ("Nobody has reported a print with this model yet. "
                    "It is on the list of the driver's authors.")
        self.assertEqual(texts.NOT_REPORTED, sentence)
        self.assertEqual([p.text() for p in self.parts.for_you.find_all("p")],
                         [self.for_you_line])
        self.assertEqual(self.parts.tested.text(),
                         f"{texts.TESTED_LABEL} {sentence}")

    def test_printed_and_vendor_note(self):
        reports = synthetic_reports(site_inputs.sha256(site_inputs.PACKAGE_BYTES))
        later = dict(reports["print_reports"][0], date="2026-03-05", macos="27.1")
        reports["print_reports"].append(later)
        driver = make_driver(reports=reports)
        found = parts_of(pages.model_page(
            driver, model_of(driver, "Synthetic One"), LINKS))
        self.assertEqual([p.text() for p in found.for_you.find_all("p")],
                         [self.for_you_line])
        self.assertEqual(found.tested.text(),
                         f"{texts.TESTED_LABEL} "
                         "Printed on paper with macOS 27 on 5 March 2026.")
        self.assertEqual([n.text() for n in found.notes], [
            "A synthetic sentence about the vendor driver. "
            "(Checked on 3 January 2026.)"])
        self.assertEqual(found.notes[0].find("span", "vendor-note").raw_text(),
                         "A synthetic sentence about the vendor driver.")
        # The other model has no report and no note.
        other = parts_of(pages.model_page(
            driver, model_of(driver, "Synthetic Two"), LINKS))
        self.assertEqual([p.text() for p in other.for_you.find_all("p")],
                         [texts.FOR_YOU.format(model_name="Synthetic Two")])
        self.assertEqual(other.tested.text(),
                         f"{texts.TESTED_LABEL} {texts.NOT_REPORTED}")
        self.assertEqual(other.notes, [])

    def test_report_for_other_package_is_left_out_silently(self):
        driver = make_driver(reports=synthetic_reports("f" * 64))
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            page = pages.model_page(driver, model_of(driver, "Synthetic One"),
                                    LINKS)
        self.assertEqual(out.getvalue(), "")
        parts = parts_of(page)
        self.assertEqual(parts.tested.text(),
                         f"{texts.TESTED_LABEL} {texts.NOT_REPORTED}")
        self.assertIn(texts.REMOVAL_UNTRIED,
                      [p.text() for p in parts.removal.find_all("p")])

    def test_downloads(self):
        data = self.driver.data
        package, archive = data["package"], data["source_archive"]
        # One download button, for the Package only.
        buttons = self.tree.root.find_all("a", "download")
        self.assertEqual(len(buttons), 1)
        self.assertEqual(buttons[0].attrs["href"], self.links[package["file"]])
        self.assertEqual(buttons[0].text(), "Download the installer")
        size = texts.format_size(package["size"])
        support = "This package supports macOS 13 and later. Only macOS 26 was tested."
        self.assertEqual(texts.MACOS_SUPPORT, support)
        self.assertEqual(self.parts.main.find("p", "macos-support").text(),
                         support)
        # DOWNLOAD_LINE is the only line under the button.
        self.assertEqual([p.text() for p in self.parts.get.find_all("p")], [
            f"{package['file']}, {size}. Free. Not signed yet, so step 1 takes "
            "a few more clicks."])
        # The technical Fold: the source link first, and the only link to
        # the archive; then sizes and SHA-256, no bytes.
        tech = self.parts.tech
        first = tech.nodes()[1]
        self.assertEqual(first.find("a", "source-link").text(),
                         f"{texts.SOURCE_LINK}, "
                         f"{texts.format_size(archive['size'])}")
        archive_links = [a for a in self.tree.root.find_all("a")
                         if a.attrs.get("href") == self.links[archive["file"]]]
        self.assertEqual(archive_links, [first.find("a", "source-link")])
        lines = [p.text() for p in tech.find_all("p")]
        self.assertIn(f"Installer package: {package['file']}", lines)
        self.assertIn(f"Source code archive: {archive['file']}", lines)
        items = [li.text() for li in tech.find_all("li")]
        for facts in (package, archive):
            self.assertIn(f"Size: {texts.format_size(facts['size'])}.", items)
            self.assertIn(f"SHA-256: {facts['sha256']}", items)
            self.assertIn(facts["sha256"], [c.raw_text() for c in
                                            tech.find_all("code", "sha256")])
        self.assertNotIn("bytes", self.tree.root.text())

    def test_install_steps_each_own_li(self):
        install = self.parts.install
        steps = install.nodes()
        self.assertEqual([n.tag for n in steps], ["li"] * len(texts.INSTALL_STEPS))
        use = self.model["use_name"]
        for li, (step, subs) in zip(steps, texts.INSTALL_STEPS):
            self.assertEqual(li.find("span", "step").text(), collapse(step))
            sub_lists = [n for n in li.nodes() if n.tag == "ol"]
            if not subs:
                self.assertEqual(sub_lists, [])
                continue
            self.assertEqual(len(sub_lists), 1)
            items = sub_lists[0].nodes()
            self.assertEqual([n.tag for n in items], ["li"] * len(subs))
            self.assertEqual([n.text() for n in items],
                             [collapse(s.format(file=PACKAGE_FILE, use_name=use))
                              for s in subs])
            for item in items:
                self.assertEqual(item.find_all("ol") + item.find_all("ul"), [])
        # WHY_BLOCKED inside step 1, before its sub-steps.
        first = steps[0].nodes()
        self.assertEqual(first[1].tag, "p")
        self.assertEqual(first[1].text(), texts.WHY_BLOCKED)
        self.assertEqual(first[2].tag, "ol")

    def test_use_name_and_steps(self):
        step = self.parts.install.nodes()[1]
        self.assertEqual(step.find("span", "use-name").raw_text(),
                         "Synthetic One (Resurrect)")
        fold = step.find("details")
        self.assertEqual(fold.find("summary").text(),
                         "If the Use field says something else")
        use = self.model["use_name"]
        self.assertEqual([li.text() for li in fold.find("ol").nodes()],
                         [collapse(s.format(use_name=use))
                          for s in texts.CHOOSE_BY_HAND_STEPS])

    def test_not_done_literal(self):
        sentence = ("This installer adds printing only. It does not make the "
                    "printer visible to an iPhone, and it does not set up "
                    "scanning on a model that can scan.")
        self.assertEqual(texts.NOT_DONE, sentence)
        self.assertEqual([p.text() for p in self.parts.not_done.find_all("p")],
                         [sentence])

    def test_source_credit_licence_commit(self):
        lines = [p.text() for p in self.parts.tech.find_all("p")][1:5]
        self.assertEqual(lines, [
            "Driver: synthetic driver.",
            "Credit: Synthetic Author.",
            "Licence: GPL-2.0-or-later.",
            f"Built from the upstream commit {COMMIT}."])

    def test_commit_link_as_written(self):
        data = synthetic_data()
        url = (f"https://example.invalid/synthetic/driver/-/commit/{COMMIT}"
               "?view=parallel&w=1")
        data["driver"]["commit_url"] = url
        driver = make_driver(data)
        tech = parts_of(pages.model_page(driver, driver.data["models"][0],
                                         LINKS)).tech
        links = [a for a in tech.find_all("a") if a.text() == COMMIT]
        self.assertEqual(len(links), 1)
        self.assertEqual(links[0].attrs["href"], url)
        self.assertEqual([a.attrs["href"] for a in tech.find_all("a")],
                         [LINKS[ARCHIVE_FILE], url, "build-it-yourself.html"])
        last = tech.nodes()[-1]
        self.assertEqual(last.attrs.get("class"), "build-model")
        self.assertEqual(last.find("a", "build-link").text(),
                         texts.MODEL_BUILD_LINK)

    def test_development_line_absent_when_false(self):
        driver = make_driver(synthetic_data(development_build=False))
        tree = parse(pages.model_page(driver, driver.data["models"][0], LINKS))
        self.assertEqual(tree.root.find_all("p", "development"), [])
        self.assertNotIn(texts.DEVELOPMENT, tree.root.text())
        self.assertEqual(
            [p.text() for p in self.tree.root.find_all("p", "development")],
            ["Development build. Do not publish."])


class RemovalSectionTests(unittest.TestCase):
    """Requirements 3.12 to 3.18, 3.22."""

    def setUp(self):
        data = synthetic_data()
        data["installed"] = brlaser_like_installed(DRIVER_ID)
        self.data = data
        self.driver = make_driver(data)
        self.parts = self.render(self.driver)
        self.removal = self.parts.removal

    @staticmethod
    def render(driver: Driver) -> ModelParts:
        return parts_of(pages.model_page(driver, driver.data["models"][0], LINKS))

    def steps(self) -> List[Node]:
        return self.removal.find("details").find("ol").nodes()

    def test_step_order_and_count(self):
        items = self.steps()
        self.assertEqual(len(items), 4)
        self.assertEqual(self.removal.find("summary").text(),
                         "Show the 4 removal steps")
        self.assertEqual(items[0].own_text(), collapse(texts.REMOVE_PRINTER))
        self.assertTrue(items[0].own_text().startswith(
            "Open the Apple menu, choose System Settings, then click "
            "Printers & Scanners."))
        self.assertEqual(texts.REMOVE_PRINTER, (
            "Open the Apple menu, choose System Settings, then click Printers "
            "& Scanners. Click the printer, then click Remove Printer\u2026. "
            "Click Remove Printer to confirm."))
        trash = ("Choose File > Move to Trash. Finder asks for permission: use "
                 "Touch ID, or click Use Password\u2026 and enter your password.")
        self.assertEqual(texts.TRASH, trash)
        settings = (f"Open the folder {SETTINGS} in Finder: choose Go > Go to "
                    f"Folder, type {SETTINGS} and press Return. Select the 3 files "
                    f"whose names start with Resurrect-{DRIVER_ID}-. To do this, "
                    "choose View > as List, click Name to sort by name, click the "
                    "first of these files, then hold Shift and click the last one. "
                    + trash + " Finder's question names the number of items. "
                    "It must say 3.")
        notes = ("Open the folder /Library/Printers/Resurrect/ in Finder: choose "
                 "Go > Go to Folder, type /Library/Printers/Resurrect/ and press "
                 f"Return. Select the folder {DRIVER_ID}. " + trash)
        filters = ("Open the folder /usr/libexec/cups/filter/ in Finder: choose "
                   "Go > Go to Folder, type /usr/libexec/cups/filter/ and press "
                   f"Return. Select the file rasterto{DRIVER_ID}-resurrect-1.0. "
                   "In icon view, this file has a blank icon with a question "
                   "mark; the other filters have a black icon that says exec. "
                   + trash)
        self.assertEqual([li.own_text() for li in items[1:]],
                         [settings, notes, filters])

    def test_fold_ends_with_what_stays(self):
        fold_nodes = self.removal.find("details").nodes()
        self.assertEqual([n.tag for n in fold_nodes], ["summary", "ol", "p"])
        self.assertEqual(fold_nodes[-1].text(), (
            "An empty folder /Library/Printers/Resurrect/ and the installer's "
            "records stay on the Mac. They do not affect printing."))

    def test_steps_list_no_path(self):
        installed = [e["path"] for e in self.data["installed"]]
        for li in self.steps():
            self.assertEqual(li.find_all(cls="path"), [])
            self.assertEqual(li.nodes(), [])
            for path in installed:
                self.assertNotIn(path, li.raw_text())

    def test_every_path_shown_and_source_note(self):
        installed = [e["path"] for e in self.data["installed"]]
        tech = self.parts.tech
        self.assertEqual(tech.find("h3").text(), "Files the installer places (6)")
        self.assertEqual([li.raw_text() for li in tech.find_all("li", "path")],
                         installed)
        self.assertEqual(len(self.parts.main.find_all(cls="path")),
                         len(installed))
        note_path = f"/Library/Printers/Resurrect/{DRIVER_ID}/SOURCE.txt"
        # The line after the path list, before the build link.
        note = tech.find_all("p")[-2]
        self.assertEqual(note.text(), f"The file {note_path} lists the same paths.")
        self.assertEqual(note.find("code").raw_text(), note_path)

    def test_files_in_other_folder_are_named(self):
        data = synthetic_data()
        data["installed"] = brlaser_like_installed(DRIVER_ID) + [
            {"path": "/usr/libexec/cups/filter/synthetic-second", "mode": "755"}]
        removal = self.render(make_driver(data)).removal
        items = removal.find("details").find("ol").nodes()
        self.assertEqual(len(items), 4)
        self.assertIn(f"Select the files rasterto{DRIVER_ID}-resurrect-1.0 and "
                      "synthetic-second.", items[3].own_text())

    def test_wrong_prefix_in_settings_folder_stops(self):
        data = synthetic_data()
        data["installed"] = brlaser_like_installed(DRIVER_ID) + [
            {"path": f"{SETTINGS}Other-Synthetic.ppd.gz", "mode": "644"}]
        driver = make_driver(data)
        with self.assertRaises(Stop) as caught:
            pages.removal_steps(driver)
        self.assertEqual(caught.exception.step, "pages")
        self.assertEqual(caught.exception.message,
                         f"the installed path {SETTINGS}Other-Synthetic.ppd.gz is "
                         f"in the settings folder but does not start with "
                         f"Resurrect-{DRIVER_ID}-")

    def test_untried_sentence(self):
        sentence = ("Nobody has tried these removal steps yet. They will be "
                    "checked on a real Mac before we call them tested.")
        self.assertEqual(texts.REMOVAL_UNTRIED, sentence)
        first = self.removal.nodes()[1]
        self.assertEqual(first.tag, "p")
        self.assertEqual(first.text(), sentence)
        self.assertLess(self.removal.nodes().index(first),
                        self.removal.nodes().index(self.removal.find("details")))

    def test_tried_sentence(self):
        reports = synthetic_reports(site_inputs.sha256(site_inputs.PACKAGE_BYTES))
        reports["removal_reports"].append(
            {"date": "2026-02-07", "macos": "26.3", "package_sha256": "e" * 64})
        removal = self.render(make_driver(self.data, reports)).removal
        self.assertEqual(removal.nodes()[1].text(),
                         "These removal steps were tried on macOS 26 on "
                         "4 January 2026.")


class ModelPageOutlineTests(unittest.TestCase):
    """Task 11.3: Requirements 3.1 to 3.3, 3.7, 3.8, 3.10, 3.12 to 3.14,
    3.16 to 3.22, 3.24, 3.25.

    Items of task 11.3 already covered by earlier tests in this file:
    - top-level order of 3.19 without notes: ModelPageTests.test_part_order;
    - macos-support right after the tested line and before the download
      area: ModelPageTests.test_part_order and test_downloads;
    - one a.download and DOWNLOAD_LINE: ModelPageTests.test_downloads;
    - the Fold starts with a.source-link and ends with a.build-link:
      ModelPageTests.test_downloads and test_commit_link_as_written;
    - INSTALL_STEPS, each sub-step its own <li>, WHY_BLOCKED in step 1:
      ModelPageTests.test_install_steps_each_own_li;
    - the by-hand Fold: ModelPageTests.test_use_name_and_steps;
    - NOT_DONE: ModelPageTests.test_not_done_literal;
    - removal heading, sentence outside the Fold, steps inside:
      ModelPageTests.test_part_order, RemovalSectionTests.test_untried_sentence,
      test_tried_sentence and test_step_order_and_count;
    - the settings step with its count and no path list:
      RemovalSectionTests.test_step_order_and_count and test_steps_list_no_path;
    - sizes from format_size and SHA-256 in the Fold:
      ModelPageTests.test_downloads;
    - each installed path once as a path element:
      RemovalSectionTests.test_every_path_shown_and_source_note.
    The tests below add what those do not check."""

    REASON = "a synthetic reason for the corrected maker"

    def setUp(self):
        data = synthetic_data()
        data["installed"] = brlaser_like_installed(DRIVER_ID)
        # Sizes whose digits cannot occur by chance in the page text.
        data["package"]["size"] = 244904
        data["source_archive"]["size"] = 1048577
        for model in data["models"]:
            if model["model_name"] == "Synthetic One":
                model["maker_fix_reason"] = self.REASON
        reports = synthetic_reports(site_inputs.sha256(site_inputs.PACKAGE_BYTES))
        self.driver = make_driver(data, reports)
        self.model = model_of(self.driver, "Synthetic One")
        self.page = pages.model_page(self.driver, self.model, LINKS)
        self.tree = parse(self.page)
        self.parts = ModelParts(self.tree)

    def test_full_order_with_note_and_maker_fix(self):
        top = [(n.tag, n.attrs.get("class")) for n in self.parts.main.nodes()]
        self.assertEqual(top, [
            ("nav", None), ("h1", None), ("p", "development"),
            ("section", "card for-you"), ("p", "tested"),
            ("p", "macos-support"), ("p", "note"), ("div", "get"),
            ("p", "bin-note"), ("ol", "steps"), ("section", "card"),
            ("section", "removal"), ("details", "tech")])
        tech = self.parts.tech.nodes()
        self.assertEqual([(n.tag, n.attrs.get("class")) for n in tech], [
            ("summary", None), ("p", None), ("p", None), ("p", None),
            ("p", None), ("p", "maker-fix-line"), ("p", None),
            ("p", None), ("ul", None), ("p", None), ("ul", None),
            ("h3", None), ("ul", "paths"), ("p", None), ("p", "build-model")])
        info = self.driver.data["driver"]
        package = self.driver.data["package"]
        archive = self.driver.data["source_archive"]
        self.assertEqual(tech[0].text(), texts.TECH_SUMMARY)
        self.assertEqual([a.attrs.get("class") for a in tech[1].find_all("a")],
                         ["source-link"])
        self.assertEqual([n.text() for n in tech[2:5]], [
            f"Driver: {info['name']}.", f"Credit: {info['credit']}.",
            f"Licence: {info['licence']['spdx']}."])
        self.assertEqual(tech[5].find("span", "maker-fix-label").text(),
                         texts.MAKER_FIX_LABEL)
        self.assertEqual(tech[5].find("span", "maker-fix").raw_text(),
                         self.REASON)
        self.assertEqual(tech[6].find("a").attrs["href"], info["commit_url"])
        self.assertEqual(tech[7].text(), f"Installer package: {package['file']}")
        self.assertEqual(tech[9].text(), f"Source code archive: {archive['file']}")
        self.assertEqual(tech[11].text(), texts.FILES_HEADING.format(count=6))
        self.assertEqual(tech[14].find("a", "build-link").attrs["href"],
                         "build-it-yourself.html")
        # The other model has no maker fix and no maker-fix line.
        other = parts_of(pages.model_page(
            self.driver, model_of(self.driver, "Synthetic Two"), LINKS))
        self.assertEqual(other.tech.find_all(cls="maker-fix-line"), [])
        self.assertEqual(other.tech.find_all(cls="maker-fix"), [])

    def test_for_you_card_holds_heading_and_line_only(self):
        card = self.parts.for_you
        self.assertEqual([(n.tag, n.text()) for n in card.nodes()], [
            ("h2", texts.FOR_YOU_HEADING),
            ("p", collapse(texts.FOR_YOU.format(model_name="Synthetic One")))])

    def test_download_area_is_button_then_line(self):
        get = self.parts.get
        nodes = get.nodes()
        self.assertEqual([(n.tag, n.attrs.get("class")) for n in nodes],
                         [("a", "download"), ("p", None)])
        self.assertEqual(nodes[0].text(), texts.DOWNLOAD_BUTTON)
        self.assertEqual(nodes[0].attrs["href"], LINKS[PACKAGE_FILE])
        self.assertEqual(nodes[1].text(), collapse(texts.DOWNLOAD_LINE.format(
            file=PACKAGE_FILE, size="240 KB")))
        self.assertEqual(len(self.tree.root.find_all("a", "download")), 1)
        # After the download area: the Bin note, then the install steps.
        top = self.parts.main.nodes()
        self.assertEqual(top[top.index(get) + 1].attrs.get("class"), "bin-note")
        self.assertIs(top[top.index(get) + 2], self.parts.install)

    def test_sizes_from_format_size_and_no_byte_count(self):
        items = [li.text() for li in self.parts.tech.find_all("li")]
        self.assertIn("Size: 240 KB.", items)
        self.assertIn("Size: 1.1 MB.", items)
        self.assertEqual(self.parts.tech.find("a", "source-link").text(),
                         f"{texts.SOURCE_LINK}, 1.1 MB")
        text = self.tree.root.text()
        for size in ("244904", "244,904", "244 904", "1048577", "1,048,577",
                     "1 048 577"):
            self.assertNotIn(size, text)
        self.assertNotIn("bytes", text.lower())
        shas = [c.raw_text() for c in self.parts.tech.find_all("code", "sha256")]
        self.assertEqual(shas, [self.driver.data["package"]["sha256"],
                                self.driver.data["source_archive"]["sha256"]])

    def test_each_installed_path_once_in_page_text(self):
        text = self.tree.root.raw_text()
        note_path = f"/Library/Printers/Resurrect/{DRIVER_ID}/SOURCE.txt"
        for entry in self.driver.data["installed"]:
            path = entry["path"]
            expected = 2 if path == note_path else 1
            self.assertEqual(text.count(path), expected, path)
        self.assertEqual(len(self.parts.main.find_all(cls="path")),
                         len(self.driver.data["installed"]))


# Property 1: Escaping round trip.
#
# The drivers are built directly, as a Driver and a reports.Reports, not
# through the loaders: the loaders would reject many of the drawn values
# (installed paths with a ".." part, a banned phrase in a Vendor_Note),
# and the property is about the pages, not the loaders.
#
# The alphabet leaves out two Unicode categories:
# - Cc, control characters (except tab and newline, which stay in): HTML
#   text cannot carry most of them, and a parser may change "\r" and
#   "\r\n" to "\n". A Data_File value with a control character is not a
#   value a page has to show.
# - Cs, surrogates: they are not characters and cannot be written as UTF-8.
# Everything else stays in, including "&", "<", ">", '"', "'", text that
# looks like a character reference such as "&amp;", and non-ASCII text.

_SPECIAL = "&<>\"'"
_alphabet = st.one_of(
    st.sampled_from(_SPECIAL + "&amp;#x3C;é漢ß€ \t\n"),
    st.characters(exclude_categories=("Cc", "Cs"), include_characters="\t\n"))
_texts = st.text(alphabet=_alphabet, min_size=1, max_size=40)
_segment = st.text(alphabet=_alphabet.filter(lambda c: c != "/"),
                   min_size=1, max_size=15)
_installed_path = st.lists(_segment, min_size=1, max_size=4).map(
    lambda parts: "/" + "/".join(parts))


def _round_trip_driver(model_name: str, use_name: str, excluded_name: str,
                       reason: str, sentence: str, paths: List[str],
                       settings_suffixes: List[str], href_text: str,
                       maker_fix_reason: Optional[str] = None) -> Driver:
    """A synthetic driver with the drawn values in place."""
    data = synthetic_data()
    data["models"] = [dict(data["models"][0], model_name=model_name,
                           use_name=use_name,
                           maker_fix_reason=maker_fix_reason)]
    data["excluded"] = [{"model_name": excluded_name,
                         "source_file": "synthetic.drv", "reason": reason,
                         "printer": True}]
    settings = [f"{SETTINGS}Resurrect-{DRIVER_ID}-{s}" for s in settings_suffixes]
    data["installed"] = ([{"path": p, "mode": "644"} for p in settings]
                         + [{"path": p, "mode": "644"} for p in paths])
    data["driver"]["commit_url"] = ("https://example.invalid/synthetic/commit?q="
                                    + href_text)
    folder = Path("synthetic-folder")
    found = Reports(path=folder / "reports.json", found=True,
                    vendor_notes=[{"model_name": model_name, "sentence": sentence,
                                   "checked": "2026-01-03"}])
    return Driver(data=data, path=folder / "data.json", folder=folder,
                  reports=found)


class EscapingRoundTripTests(unittest.TestCase):
    """Property 1. Validates: Requirements 4.1, 4.2, 3.1, 3.6, 3.26."""

    @classmethod
    def setUpClass(cls) -> None:
        # The familiar section is fixed text (FAMILIAR_ITEMS, FAMILIAR_NOTE).
        # It is read once from a Home_Page of the plain synthetic driver and
        # must be the same on every page built from drawn values.
        folder = Path("synthetic-folder")
        plain = Driver(data=synthetic_data(), path=folder / "data.json",
                       folder=folder,
                       reports=Reports(path=folder / "reports.json",
                                       found=False))
        home = parse(pages.home_page([plain], {})).root
        cls.familiar = home.find("section", "familiar").raw_text()

    # Feature: website, Property 1: Escaping round trip
    @settings(max_examples=100, deadline=None)
    @given(model_name=_texts, use_name=_texts, excluded_name=_texts,
           reason=_texts, sentence=_texts,
           paths=st.lists(_installed_path, min_size=1, max_size=4),
           settings_suffixes=st.lists(_segment, max_size=3),
           href_text=_texts,
           maker_fix_reason=st.one_of(st.none(), _texts))
    def test_values_read_back_equal(self, model_name, use_name, excluded_name,
                                    reason, sentence, paths, settings_suffixes,
                                    href_text, maker_fix_reason):
        assume(slug(model_name) != ""
               and slug(model_name) not in RESERVED_SLUGS)
        # A drawn path in the settings folder would need the prefix.
        assume(all(posixpath.dirname(p) + "/" != SETTINGS for p in paths))
        driver = _round_trip_driver(model_name, use_name, excluded_name, reason,
                                    sentence, paths, settings_suffixes, href_text,
                                    maker_fix_reason)
        installed = [e["path"] for e in driver.data["installed"]]
        links = {PACKAGE_FILE: "https://example.invalid/r/" + href_text,
                 ARCHIVE_FILE: "https://example.invalid/a/" + href_text}

        home = parse(pages.home_page([driver], links)).root
        link = home.find("a", "model-name")
        self.assertEqual([a.raw_text() for a in home.find_all("a", "model-name")],
                         [model_name])
        self.assertEqual(link.attrs["href"], slug(model_name) + ".html")
        self.assertEqual([s.raw_text() for s in home.find_all("span", "model-name")],
                         [excluded_name])
        self.assertEqual([s.raw_text() for s in home.find_all("span", "reason")],
                         [reason])
        self.assertEqual(home.find("section", "familiar").raw_text(),
                         self.familiar)

        page = parse(pages.model_page(driver, driver.data["models"][0], links)).root
        # On the Model_Page the model name is plain text in the heading, not
        # a model-name element (design, "Model_Page").
        self.assertEqual(page.find_all(cls="model-name"), [])
        self.assertEqual(page.find("main").find("h1").raw_text(),
                         model_name + " on a Mac")
        self.assertEqual([s.raw_text() for s in page.find_all("span", "use-name")],
                         [use_name])
        self.assertEqual([s.raw_text() for s in page.find_all("span", "vendor-note")],
                         [sentence])
        tech = page.find("details", "tech")
        self.assertEqual([c.raw_text() for c in tech.find_all("li", "path")],
                         installed)
        self.assertEqual(len(page.find_all(cls="path")), len(installed))
        # The maker-fix reason (3.26): read back from span.maker-fix inside
        # the technical Fold; no maker-fix element at all when it is null.
        if maker_fix_reason is None:
            self.assertEqual(page.find_all(cls="maker-fix"), [])
            self.assertEqual(page.find_all(cls="maker-fix-line"), [])
        else:
            self.assertEqual([s.raw_text() for s in page.find_all(cls="maker-fix")],
                             [maker_fix_reason])
            self.assertEqual(
                [s.raw_text() for s in tech.find_all("span", "maker-fix")],
                [maker_fix_reason])
        # The Build_Page is a function of `repository` only (design,
        # "Build_Page"); no drawn value reaches it, so it is not read here.
        hrefs = [a.attrs.get("href") for a in page.find_all("a")]
        self.assertIn(links[PACKAGE_FILE], hrefs)
        self.assertIn(links[ARCHIVE_FILE], hrefs)
        self.assertIn(driver.data["driver"]["commit_url"], hrefs)


# Property 8: Removal steps by folder.
#
# Paths are drawn in four kinds: settings files with the Resurrect-<id>-
# prefix, files in /Library/Printers/Resurrect/<id>/, filters in
# /usr/libexec/cups/filter/, and files in other synthetic absolute folders.
# The list is shuffled and has no duplicate path. The expected folder order
# is computed here without the code under test.

_NOTES = f"/Library/Printers/Resurrect/{DRIVER_ID}/"
_FILTERS = "/usr/libexec/cups/filter/"
_name = st.text(alphabet="abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
                         "0123456789-_.&<>", min_size=1, max_size=12).filter(
    lambda s: s not in (".", ".."))
_other_folder = st.lists(_name, min_size=1, max_size=3).map(
    lambda parts: "/synthetic-" + "/".join(parts) + "/")
_removal_path = st.one_of(
    _name.map(lambda n: f"{SETTINGS}Resurrect-{DRIVER_ID}-{n}"),
    _name.map(lambda n: _NOTES + n),
    _name.map(lambda n: _FILTERS + n),
    st.tuples(_other_folder, _name).map(lambda t: t[0] + t[1]))


def _removal_driver(paths: List[str]) -> Driver:
    """A synthetic driver whose `installed` list is ``paths``."""
    data = synthetic_data()
    data["installed"] = [{"path": p, "mode": "644"} for p in paths]
    folder = Path("synthetic-folder")
    return Driver(data=data, path=folder / "data.json", folder=folder,
                  reports=Reports(path=folder / "reports.json", found=False))


class RemovalStepsPropertyTests(unittest.TestCase):
    """Property 8. Validates: Requirements 3.12, 3.13, 3.14, 3.15, 3.16, 3.22."""

    # Feature: website, Property 8: Removal steps by folder
    @settings(max_examples=200, deadline=None)
    @given(st.lists(_removal_path, min_size=1, max_size=12, unique=True)
           .flatmap(st.permutations))
    def test_removal_steps_by_folder(self, paths):
        driver = _removal_driver(paths)

        # Expected folders, in order of first appearance, with their paths.
        order: List[str] = []
        members: dict = {}
        for path in paths:
            folder = path[:path.rindex("/") + 1]
            if folder not in members:
                order.append(folder)
                members[folder] = []
            members[folder].append(path)

        steps = pages.removal_steps(driver)
        self.assertEqual(steps[0].text, texts.REMOVE_PRINTER)
        self.assertEqual(len(steps), 1 + len(order))
        for folder, step in zip(order, steps[1:]):
            shown = "/Library/Printers/Resurrect/" if folder == _NOTES else folder
            self.assertTrue(step.text.startswith(
                texts.OPEN_FOLDER.format(folder=shown)), step.text)
            # The settings step ends with the count check after the Trash.
            tail = texts.TRASH
            if folder == SETTINGS:
                tail += " " + texts.COUNT_CHECK.format(count=len(members[folder]))
            self.assertTrue(step.text.endswith(tail), step.text)
            # What the step selects, between opening the folder and the Trash.
            middle = step.text[len(texts.OPEN_FOLDER.format(folder=shown)):
                               len(step.text) - len(tail)].strip()
            if folder == SETTINGS:
                # Only the count and the prefix: no file name, no path list
                # (Requirement 3.14).
                count = len(members[folder])
                self.assertEqual(middle, texts.SELECT_PREFIX.format(
                    count=count, id=DRIVER_ID))
            elif folder == _NOTES:
                # The whole folder <id>, not the single files (3.15).
                self.assertEqual(middle, f"Select the folder {DRIVER_ID}.")
            else:
                names = [p[len(folder):] for p in members[folder]]
                if len(names) == 1:
                    select = f"Select the file {names[0]}."
                else:
                    select = ("Select the files " + ", ".join(names[:-1])
                              + " and " + names[-1] + ".")
                self.assertIn(select, step.text)
            # No step text holds a full installed path (Requirement 3.14).
            # Compared by word, because a drawn folder such as /synthetic-a/b/
            # holds the path /synthetic-a/b as a prefix without naming it.
            words = step.text.split()
            words = set(words) | {w.rstrip(".,") for w in words}
            for path in paths:
                self.assertNotIn(path, words)

        # Every path appears once as a path element, in order, in the
        # technical Fold; the removal Fold holds the steps.
        tree = parse(pages.model_page(driver, driver.data["models"][0], LINKS))
        parts = ModelParts(tree)
        self.assertEqual([c.raw_text() for c in parts.tech.find_all("li", "path")],
                         paths)
        # Exactly once on the whole page: no path element outside the Fold.
        self.assertEqual(len(tree.root.find_all(cls="path")), len(paths))
        fold = parts.removal.find("details")
        self.assertEqual(fold.find("summary").own_text(),
                         texts.REMOVAL_SUMMARY.format(count=len(steps)))
        items = fold.find("ol").nodes()
        self.assertEqual(len(items), len(steps))
        self.assertEqual([li.own_text() for li in items],
                         [collapse(s.text) for s in steps])
        note = parts.tech.find_all("p")[-2].find("code").raw_text()
        self.assertEqual(note, _NOTES + "SOURCE.txt")


# Task 11.11: the Build_Page and the familiar section.
# Covered elsewhere and not repeated here:
# - texts has no BUILD_OWN_MAC, BUILD_README, BUILD_ASSISTANT or
#   BUILD_NOT_PUBLISHED: tests/test_site_build.py
#   OldTextsGoneTest.test_old_texts_not_in_texts (task 11.22).
# - the familiar section comes right after the Build_Block and right before
#   the excluded Fold: HomePageLayoutTests.test_order_of_parts above, and
#   tests/test_site_build.py BuildBlockTest.test_place_and_content (11.20).
# - build-it-yourself.html written by main, with and without --repository:
#   tests/test_site_main.py RepositoryLinkTest (task 11.12).

SYNTHETIC_REPOSITORY = "https://example.invalid/synthetic/repository"


class BuildPageTests(unittest.TestCase):
    """Requirements 9.1, 9.2: the parts of the Build_Page in the design's
    order, the repository step, no script."""

    def parts(self, repository: Optional[str]) -> List[Node]:
        tree = parse(pages.build_page(repository))
        self.assertNotIn("script", tree.tags)
        return main_of(tree).nodes()

    def test_order_of_parts(self):
        for repository in (None, SYNTHETIC_REPOSITORY):
            with self.subTest(repository=repository):
                top = self.parts(repository)
                self.assertEqual([n.tag for n in top],
                                 ["h1", "p", "h2", "ul", "h2", "ol", "p"])
                self.assertEqual(top[0].text(), texts.BUILD_HEADING)
                self.assertEqual(top[1].text(), texts.BUILD_INTRO)
                self.assertEqual(top[2].text(), texts.BUILD_FOR_HEADING)
                self.assertEqual([li.text() for li in top[3].nodes()],
                                 [texts.BUILD_CASE_OWN, texts.BUILD_CASE_NEW])
                self.assertEqual([li.tag for li in top[3].nodes()],
                                 ["li", "li"])
                self.assertEqual(top[4].text(), texts.BUILD_HOW_HEADING)
                steps = top[5].nodes()
                self.assertEqual([li.tag for li in steps], ["li", "li"])
                self.assertEqual(steps[1].text(), texts.BUILD_STEP_README)
                self.assertEqual(top[6].text(), texts.BUILD_POWER)

    def test_repository_step_links_the_url(self):
        steps = self.parts(SYNTHETIC_REPOSITORY)[5].nodes()
        self.assertEqual(
            steps[0].text(),
            texts.BUILD_STEP_REPO.format(link=SYNTHETIC_REPOSITORY))
        links = steps[0].find_all("a")
        self.assertEqual(len(links), 1)
        self.assertEqual(links[0].attrs.get("href"), SYNTHETIC_REPOSITORY)
        self.assertEqual(links[0].raw_text(), SYNTHETIC_REPOSITORY)
        self.assertNotIn(texts.BUILD_NO_REPO, steps[0].text())

    def test_no_repository_step(self):
        steps = self.parts(None)[5].nodes()
        self.assertEqual(steps[0].text(), texts.BUILD_NO_REPO)
        self.assertEqual(steps[0].find_all("a"), [])


class FamiliarSectionTests(unittest.TestCase):
    """Requirement 2.12: the familiar section on the Home_Page."""

    # Copied word for word from requirements.md "Fixed texts". The same
    # literal is also in tests/test_site_texts.py RequiredFixedTextTests.
    NOTE = ("These are reports from people with printers like yours. We do "
            "not know whether our installer fixes each of them. Our driver is "
            "built for Apple silicon and Intel Macs, so it does not need "
            "Rosetta. We tested it only on macOS 26.")

    def setUp(self):
        tree = parse(pages.home_page([make_driver()], LINKS))
        found = main_of(tree).find_all("section", "familiar")
        self.assertEqual(len(found), 1)
        self.section = found[0]

    def test_note_literal(self):
        self.assertEqual(texts.FAMILIAR_NOTE, self.NOTE)

    def test_heading_items_note(self):
        self.assertEqual([n.tag for n in self.section.nodes()],
                         ["h2", "ul", "p"])
        heading, items, note = self.section.nodes()
        self.assertEqual(heading.text(), texts.FAMILIAR_HEADING)
        self.assertEqual(note.text(), texts.FAMILIAR_NOTE)
        lis = items.nodes()
        self.assertEqual(len(lis), len(texts.FAMILIAR_ITEMS))
        self.assertTrue(any(i[3] is None for i in texts.FAMILIAR_ITEMS))
        for li, (text, source, date, url) in zip(lis, texts.FAMILIAR_ITEMS):
            with self.subTest(text=text):
                self.assertEqual(li.tag, "li")
                where = texts.FAMILIAR_SOURCE.format(source=source, date=date)
                self.assertEqual(li.text(), collapse(f"{text} {where}"))
                links = li.find_all("a")
                if url is None:
                    self.assertEqual(links, [])
                    self.assertIn(collapse(where), li.text())
                else:
                    self.assertEqual(len(links), 1)
                    self.assertEqual(links[0].attrs.get("href"), url)
                    self.assertEqual(links[0].attrs.get("target"), "_blank")
                    self.assertEqual(links[0].attrs.get("rel"),
                                     "noopener noreferrer")
                    self.assertEqual(links[0].text(), collapse(where))

    def test_every_url_is_https(self):
        urls = [i[3] for i in texts.FAMILIAR_ITEMS if i[3] is not None]
        self.assertTrue(urls)
        for url in urls:
            with self.subTest(url=url):
                self.assertTrue(is_https(url))


def second_driver_data() -> dict:
    """A second synthetic driver whose name, credit, licence and source
    share no text with the first, so each can be counted on a page."""
    data = other_driver_data()
    info = data["driver"]
    info["name"] = "second synthetic program"
    info["credit"] = "Second Writer Of Code"
    info["licence"]["spdx"] = "MIT"
    info["source"] = "https://example.invalid/second/program.git"
    info["commit_url"] = f"https://example.invalid/second/program/commit/{COMMIT}"
    return data


class CreditsTestedSourceTests(unittest.TestCase):
    """Task 11.13: Requirements 2.8, 3.3 to 3.6, 3.11, 3.19, 3.23, 3.24.

    Items of task 11.13 already covered by earlier tests in this file:
    - the tested line has class `tested` and is the child of <main> right
      after the FOR_YOU box: ModelPageTests.test_part_order;
    - its text is TESTED_LABEL and then the sentence of 3.5 or 3.4:
      ModelPageTests.test_not_reported_literal and test_printed_and_vendor_note;
    - the FOR_YOU box holds only its heading and FOR_YOU:
      ModelPageOutlineTests.test_for_you_card_holds_heading_and_line_only;
    - the Vendor_Notes follow p.macos-support as children of <main>,
      outside the box: ModelPageOutlineTests.test_full_order_with_note_and_maker_fix;
    - the source link: class, SOURCE_LINK with the size from format_size,
      the Source_Archive href, first in the Fold and the only link to the
      Source_Archive: ModelPageTests.test_downloads (release links),
      ModelPageOutlineTests.test_full_order_with_note_and_maker_fix and
      test_sizes_from_format_size_and_no_byte_count.
    The tests below add what those do not check: the label in its own
    element before the sentence, the footers of every page, each driver
    once in the sources block over two drivers, the credit only in the
    Fold, and the source link as the first element of the Fold on every
    Model_Page with local links."""

    def setUp(self):
        self.first = make_driver()
        self.second = make_driver(second_driver_data())
        self.drivers = [self.first, self.second]

    def model_pages(self) -> List[str]:
        return [pages.model_page(d, m, LINKS) for d in self.drivers
                for m in d.data["models"]]

    def check_tested(self, page: str, sentence: str) -> None:
        main = main_of(parse(page))
        lines = main.find_all("p", "tested")
        self.assertEqual(len(lines), 1)
        line = lines[0]
        box = main.find("section", "card for-you")
        self.assertIs(line.parent, main)
        self.assertEqual(box.find_all(cls="tested"), [])
        # The label in its own element first, then the sentence as text.
        label = line.children[0]
        self.assertIsInstance(label, Node)
        self.assertEqual((label.tag, label.attrs.get("class")),
                         ("span", "tested-label"))
        self.assertEqual(label.text(), texts.TESTED_LABEL)
        self.assertEqual(line.nodes(), [label])
        rest = "".join(c for c in line.children[1:] if isinstance(c, str))
        self.assertEqual(collapse(rest), sentence)
        # After the box, before the download area.
        top = main.nodes()
        self.assertLess(top.index(box), top.index(line))
        self.assertLess(top.index(line), top.index(main.find("div", "get")))

    def test_tested_label_in_own_element_then_sentence(self):
        model = model_of(self.first, "Synthetic One")
        self.check_tested(pages.model_page(self.first, model, LINKS),
                          texts.NOT_REPORTED)
        reports = synthetic_reports(site_inputs.sha256(site_inputs.PACKAGE_BYTES))
        driver = make_driver(reports=reports)
        self.check_tested(
            pages.model_page(driver, model_of(driver, "Synthetic One"), LINKS),
            "Printed on paper with macOS 26 on 2 January 2026.")

    def test_no_footer_holds_a_driver_credit(self):
        all_pages = ([pages.home_page(self.drivers, LINKS),
                      pages.build_page(None)] + self.model_pages())
        values = []
        for driver in self.drivers:
            info = driver.data["driver"]
            values.extend([info["credit"],
                           texts.CREDIT_LINE.format(credit=info["credit"])])
        for page in all_pages:
            for footer in parse(page).root.find_all("footer"):
                for value in values:
                    self.assertNotIn(value, footer.raw_text())
        # The Build_Page names no driver credit at all.
        build_text = parse(pages.build_page(None)).root.raw_text()
        for value in values:
            self.assertNotIn(value, build_text)

    def test_sources_block_shows_each_driver_once(self):
        tree = parse(pages.home_page(self.drivers, LINKS))
        page_text = tree.root.raw_text()
        sources = main_of(tree).find("section", "sources")
        self.assertEqual(sources.find("h2").text(), texts.SOURCES_HEADING)
        hrefs = [a.attrs.get("href") for a in tree.root.find_all("a")]
        expected_names, expected_lines = [], []
        for driver in sorted(self.drivers, key=lambda d: d.id):
            info = driver.data["driver"]
            expected_names.append(info["name"])
            expected_lines.extend([
                texts.CREDIT_LINE.format(credit=info["credit"]),
                texts.LICENCE_LINE.format(licence=info["licence"]["spdx"]),
                texts.SOURCE_LINE.format(source=info["source"])])
            for value in (info["name"], info["credit"], info["source"]):
                self.assertEqual(page_text.count(value), 1, value)
            self.assertEqual(sources.raw_text().count(info["licence"]["spdx"]),
                             1)
            self.assertEqual(hrefs.count(info["source"]), 1)
        self.assertEqual([h.text() for h in sources.find_all("h3")],
                         expected_names)
        self.assertEqual([p.text() for p in sources.find_all("p")],
                         expected_lines)

    def test_model_page_credit_only_in_tech_fold(self):
        for driver in self.drivers:
            info = driver.data["driver"]
            for model in driver.data["models"]:
                tree = parse(pages.model_page(driver, model, LINKS))
                tech = main_of(tree).find("details", "tech")
                whole, inside = tree.root.raw_text(), tech.raw_text()
                lines = [p.text() for p in tech.find_all("p")]
                for line in (texts.DRIVER_LINE.format(name=info["name"]),
                             texts.CREDIT_LINE.format(credit=info["credit"]),
                             texts.LICENCE_LINE.format(
                                 licence=info["licence"]["spdx"])):
                    self.assertEqual(lines.count(line), 1, line)
                for value in (info["name"], info["credit"]):
                    self.assertEqual(inside.count(value), 1, value)
                    self.assertEqual(whole.count(value), 1, value)

    def test_source_link_first_in_fold_with_local_links(self):
        for driver in self.drivers:
            archive = driver.data["source_archive"]
            for model in driver.data["models"]:
                tree = parse(pages.model_page(driver, model, LINKS))
                tech = main_of(tree).find("details", "tech")
                first = tech.nodes()[1]
                self.assertEqual(first.tag, "p")
                self.assertEqual(len(first.nodes()), 1)
                source = first.nodes()[0]
                self.assertIs(first.children[0], source)
                self.assertEqual((source.tag, source.attrs.get("class")),
                                 ("a", "source-link"))
                self.assertEqual(source.attrs["href"], LINKS[archive["file"]])
                self.assertEqual(
                    source.text(),
                    f"{texts.SOURCE_LINK}, {texts.format_size(archive['size'])}")
                self.assertEqual(tree.root.find_all("a", "source-link"),
                                 [source])
                to_archive = [a for a in tree.root.find_all("a")
                              if a.attrs.get("href") == LINKS[archive["file"]]]
                self.assertEqual(to_archive, [source])


if __name__ == "__main__":
    unittest.main()
