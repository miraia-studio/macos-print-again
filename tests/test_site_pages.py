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
from resurrect.site.checks import slug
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
    """Requirements 3.10, 4.6: every page has lang="en" and no image."""

    def test_lang_and_no_img(self):
        driver = make_driver()
        for page in (pages.home_page([driver], LINKS),
                     pages.model_page(driver, driver.data["models"][0], LINKS)):
            tree = parse(page)
            html_node = tree.root.find("html")
            self.assertEqual(html_node.attrs.get("lang"), "en")
            self.assertNotIn("img", tree.tags)
            self.assertTrue(page.startswith("<!DOCTYPE html>\n"))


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
        self.assertEqual([n.tag for n in hero.nodes()[:2]], ["h1", "p"])
        self.assertEqual(hero.nodes()[0].text(), heading)
        self.assertEqual(hero.nodes()[1].text(), problem)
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
            ("p", "macos-support"), ("div", "get"), ("ol", "steps"),
            ("section", "card"), ("section", "removal"), ("details", "tech")])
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
        trash = "Choose File > Move to Trash, and confirm with an administrator password."
        self.assertEqual(texts.TRASH, trash)
        settings = (f"Open the folder {SETTINGS} in Finder: choose Go > Go to "
                    f"Folder, type {SETTINGS} and press Return. Select the 3 files "
                    f"whose names start with Resurrect-{DRIVER_ID}-. To do this, "
                    "choose View > as List, click Name to sort by name, click the "
                    "first of these files, then hold Shift and click the last one. "
                    + trash)
        notes = ("Open the folder /Library/Printers/Resurrect/ in Finder: choose "
                 "Go > Go to Folder, type /Library/Printers/Resurrect/ and press "
                 f"Return. Select the folder {DRIVER_ID}. " + trash)
        filters = ("Open the folder /usr/libexec/cups/filter/ in Finder: choose "
                   "Go > Go to Folder, type /usr/libexec/cups/filter/ and press "
                   f"Return. Select the file rasterto{DRIVER_ID}-resurrect-1.0. "
                   + trash)
        self.assertEqual([li.own_text() for li in items[1:]],
                         [settings, notes, filters])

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
                       settings_suffixes: List[str], href_text: str) -> Driver:
    """A synthetic driver with the drawn values in place."""
    data = synthetic_data()
    data["models"] = [dict(data["models"][0], model_name=model_name,
                           use_name=use_name)]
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
    """Property 1. Validates: Requirements 4.1, 4.2, 3.1, 3.6."""

    # Feature: website, Property 1: Escaping round trip
    @settings(max_examples=100, deadline=None)
    @given(model_name=_texts, use_name=_texts, excluded_name=_texts,
           reason=_texts, sentence=_texts,
           paths=st.lists(_installed_path, min_size=1, max_size=4),
           settings_suffixes=st.lists(_segment, max_size=3),
           href_text=_texts)
    def test_values_read_back_equal(self, model_name, use_name, excluded_name,
                                    reason, sentence, paths, settings_suffixes,
                                    href_text):
        assume(slug(model_name) not in ("", "index"))
        # A drawn path in the settings folder would need the prefix.
        assume(all(posixpath.dirname(p) + "/" != SETTINGS for p in paths))
        driver = _round_trip_driver(model_name, use_name, excluded_name, reason,
                                    sentence, paths, settings_suffixes, href_text)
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
            self.assertTrue(step.text.endswith(texts.TRASH))
            if folder == SETTINGS:
                count = len(members[folder])
                self.assertIn(texts.SELECT_PREFIX.format(count=count,
                                                         id=DRIVER_ID), step.text)
            elif folder == _NOTES:
                self.assertIn(f"Select the folder {DRIVER_ID}.", step.text)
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
        parts = parts_of(pages.model_page(driver, driver.data["models"][0], LINKS))
        self.assertEqual([c.raw_text() for c in parts.tech.find_all("li", "path")],
                         paths)
        self.assertEqual(len(parts.main.find_all(cls="path")), len(paths))
        items = parts.removal.find("details").find("ol").nodes()
        self.assertEqual(len(items), len(steps))
        self.assertEqual([li.own_text() for li in items],
                         [collapse(s.text) for s in steps])
        note = parts.tech.find_all("p")[-2].find("code").raw_text()
        self.assertEqual(note, _NOTES + "SOURCE.txt")


if __name__ == "__main__":
    unittest.main()
