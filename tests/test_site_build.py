from __future__ import annotations
# Task 11.20: the Build_Block on the Home_Page, the build link at the end of
# the technical Fold of each Model_Page, and Kiro named once on the whole
# site (Requirements 2.13, 3.19, 3.25, 9.5 to 9.7). Every page is read back
# from a site that main() writes into a temporary folder from the synthetic
# inputs of tests/site_inputs.py.
import contextlib
import io
import os
import types
import unittest
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Dict, Iterator, List, Tuple

from resurrect.site import checks, texts
from resurrect.site.__main__ import main
from tests.site_inputs import SiteInputs
from tests.test_site_pages import Node, TreeParser

HOME = "index.html"
BUILD_PAGE = "build-it-yourself.html"
MODEL_PAGES = ("synthetic-one.html", "synthetic-two.html")
REPOSITORY = "https://example.invalid/synthetic/repository"


def values(item: Any) -> Iterator[str]:
    """Every str inside item: the item itself, dict keys and values, and
    the members of lists and tuples, at any depth."""
    if isinstance(item, str):
        yield item
    elif isinstance(item, dict):
        for key, value in item.items():
            yield from values(key)
            yield from values(value)
    elif isinstance(item, (list, tuple)):
        for member in item:
            yield from values(member)


def classes(node: Node) -> List[str]:
    return (node.attrs.get("class") or "").split()


def has_class(node: Node, cls: str) -> bool:
    return cls in classes(node)


def all_nodes(node: Node) -> List[Node]:
    found: List[Node] = []
    for child in node.nodes():
        found.append(child)
        found.extend(all_nodes(child))
    return found


def with_class(node: Node, tag: str, cls: str) -> List[Node]:
    return [n for n in all_nodes(node) if n.tag == tag and has_class(n, cls)]


def parse(html: str) -> Node:
    parser = TreeParser()
    parser.feed(html)
    parser.close()
    return parser.root


class _Classes(HTMLParser):
    """Every class name of every element of a page."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.names: List[str] = []

    def handle_starttag(self, tag, attrs) -> None:
        for name, value in attrs:
            if name == "class" and value is not None:
                self.names.extend(value.split())

    def handle_startendtag(self, tag, attrs) -> None:
        self.handle_starttag(tag, attrs)


def class_names(html: str) -> List[str]:
    reader = _Classes()
    reader.feed(html)
    reader.close()
    return reader.names


def write_site(inputs: SiteInputs, *extra: str) -> Dict[str, str]:
    """Run main() on the inputs and return every .html page by file name."""
    args = [str(inputs.data_file), "--out", str(inputs.out),
            "--recipes", str(inputs.recipes)] + list(extra)
    stdout, stderr = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        code = main(args)
    if code != 0:
        raise AssertionError(f"main exited {code}: {stderr.getvalue()}")
    return {path.name: path.read_text(encoding="utf-8")
            for path in sorted(Path(inputs.out).iterdir())
            if path.name.endswith(".html")}


class SiteTestCase(unittest.TestCase):
    """A site written by main() from the synthetic inputs, without a
    --repository and with one. No input value contains "kiro"."""

    sites: List[Tuple[Path, Dict[str, str]]] = []

    @classmethod
    def setUpClass(cls) -> None:
        cls.sites = []
        cls._inputs: List[SiteInputs] = []
        for extra in ((), ("--repository", REPOSITORY)):
            inputs = SiteInputs()
            cls._inputs.append(inputs)
            for value in values(inputs.data):
                if "kiro" in value.casefold():
                    raise AssertionError(f"input value holds kiro: {value!r}")
            for value in extra:
                if "kiro" in value.casefold():
                    raise AssertionError(f"argument holds kiro: {value!r}")
            pages = write_site(inputs, *extra)
            cls.sites.append((Path(inputs.out), pages))

    @classmethod
    def tearDownClass(cls) -> None:
        for inputs in cls._inputs:
            inputs.close()


class BuildBlockTest(SiteTestCase):
    """Requirements 2.13, 9.5: the Build_Block on the Home_Page."""

    def test_place_and_content(self) -> None:
        for _out, pages in self.sites:
            main_node = parse(pages[HOME]).find("main")
            top = main_node.nodes()
            blocks = [i for i, n in enumerate(top)
                      if n.tag == "section" and has_class(n, "build-block")]
            self.assertEqual(len(blocks), 1)
            self.assertEqual(len(with_class(main_node, "section", "build-block")), 1)
            at = blocks[0]
            brands = [i for i, n in enumerate(top)
                      if n.tag == "details" and has_class(n, "brand")]
            familiar = [i for i, n in enumerate(top)
                        if n.tag == "section" and has_class(n, "familiar")]
            self.assertTrue(brands)
            self.assertEqual(len(familiar), 1)
            self.assertLess(max(brands), at)
            self.assertLess(at, familiar[0])

            block = top[at]
            self.assertEqual([h.text() for h in block.find_all("h2")],
                             [texts.HOME_BUILD_HEADING])
            self.assertIn(texts.HOME_BUILD_TEXT,
                          [p.text() for p in block.find_all("p")])
            links = with_class(block, "a", "build-link")
            self.assertEqual(len(links), 1)
            self.assertEqual(links[0].attrs.get("href"), BUILD_PAGE)
            self.assertEqual(links[0].text(), texts.HOME_BUILD_LINK)
            self.assertEqual(with_class(block, "a", "download"), [])


class ModelBuildLinkTest(SiteTestCase):
    """Requirements 3.19, 3.25, 9.5: the build link is the last item of
    the technical Fold of each Model_Page."""

    def test_last_item_of_technical_fold(self) -> None:
        for _out, pages in self.sites:
            for name in MODEL_PAGES:
                with self.subTest(page=name):
                    main_node = parse(pages[name]).find("main")
                    links = with_class(main_node, "a", "build-link")
                    self.assertEqual(len(links), 1)
                    link = links[0]
                    self.assertEqual(link.attrs.get("href"), BUILD_PAGE)
                    self.assertEqual(link.text(), texts.MODEL_BUILD_LINK)
                    techs = with_class(main_node, "details", "tech")
                    self.assertEqual(len(techs), 1)
                    last = techs[0].nodes()[-1]
                    self.assertEqual(last.tag, "p")
                    self.assertTrue(has_class(last, "build-model"))
                    self.assertEqual(last.nodes(), [link])


class KiroTwiceTest(SiteTestCase):
    """Requirements 9.6, 9.7: Kiro is named in two places on the site,
    HOME_BUILD_TEXT on the Home_Page and BUILD_POWER on the Build_Page."""

    def test_page_text_names_kiro_in_the_two_places(self) -> None:
        for text in (texts.HOME_BUILD_TEXT, texts.BUILD_POWER):
            self.assertEqual(text.casefold().count("kiro"), 1, text)
        for _out, pages in self.sites:
            counts = {name: checks.page_text(html).casefold().count("kiro")
                      for name, html in pages.items()}
            self.assertEqual(sum(counts.values()), 2, counts)
            self.assertEqual(counts["index.html"], 1, counts)
            self.assertEqual(counts[BUILD_PAGE], 1, counts)
            for page, text in (("index.html", texts.HOME_BUILD_TEXT),
                               (BUILD_PAGE, texts.BUILD_POWER)):
                main = parse(pages[page]).find("main")
                holders = [p for p in main.find_all("p")
                           if "kiro" in p.text().casefold()]
                self.assertEqual([p.text() for p in holders], [text], page)

    def test_no_class_name_holds_kiro(self) -> None:
        for _out, pages in self.sites:
            for name, html in pages.items():
                found = [c for c in class_names(html) if "kiro" in c.casefold()]
                self.assertEqual(found, [], name)

    def test_no_file_name_holds_kiro(self) -> None:
        for out, _pages in self.sites:
            for folder, dirs, files in os.walk(out):
                rel = os.path.relpath(folder, out)
                names = dirs + files + ([] if rel == "." else [rel])
                self.assertEqual(
                    [n for n in names if "kiro" in n.casefold()], [])

    def test_no_other_text_constant_holds_kiro(self) -> None:
        found = []
        for name, value in vars(texts).items():
            if name.startswith("__") or isinstance(value, types.ModuleType):
                continue
            if not isinstance(value, (str, tuple, list)):
                continue
            if name in ("BUILD_POWER", "HOME_BUILD_TEXT"):
                continue
            if any("kiro" in s.casefold() for s in values(value)):
                found.append(name)
        self.assertEqual(found, [])
        self.assertIsInstance(texts.BUILD_POWER, str)


# Task 11.22 adds its tests of the old texts and the build links below.

OLD_TEXTS = ("BUILD_LINK", "KIRO_HEADING", "KIRO_TEXT", "KIRO_BUTTON",
             "KIRO_BUTTON_MODEL", "BUILD_KIRO", "BUILD_OWN_MAC",
             "BUILD_README", "BUILD_ASSISTANT", "BUILD_NOT_PUBLISHED")


def links_to_build_page(root: Node) -> List[Node]:
    """Every <a> of the whole document whose href names the Build_Page."""
    found = []
    for node in all_nodes(root):
        if node.tag != "a":
            continue
        href = (node.attrs.get("href") or "").split("#")[0].split("?")[0]
        if href.rsplit("/", 1)[-1] == BUILD_PAGE:
            found.append(node)
    return found


def ancestors(node: Node) -> Iterator[Node]:
    parent = node.parent
    while parent is not None:
        yield parent
        parent = parent.parent


class OldTextsGoneTest(unittest.TestCase):
    """Requirements 3.25, 9.5: the texts removed by tasks 10.7 and 10.10."""

    def test_old_texts_not_in_texts(self) -> None:
        for name in OLD_TEXTS:
            with self.subTest(name=name):
                self.assertFalse(hasattr(texts, name), name)


class BuildPageLinksTest(SiteTestCase):
    """Requirements 2.13, 3.19, 3.25, 9.5: the Build_Page is linked from
    the Build_Block and from the end of each technical Fold, nowhere else."""

    def test_only_build_block_link_on_home(self) -> None:
        for _out, pages in self.sites:
            root = parse(pages[HOME])
            links = links_to_build_page(root)
            self.assertEqual(len(links), 1)
            link = links[0]
            self.assertTrue(has_class(link, "build-link"))
            self.assertEqual(link.attrs.get("href"), BUILD_PAGE)
            self.assertTrue(any(a.tag == "section" and has_class(a, "build-block")
                                for a in ancestors(link)))

    def test_only_tech_fold_link_on_model_pages(self) -> None:
        for _out, pages in self.sites:
            for name in MODEL_PAGES:
                with self.subTest(page=name):
                    root = parse(pages[name])
                    links = links_to_build_page(root)
                    self.assertEqual(len(links), 1)
                    link = links[0]
                    self.assertTrue(has_class(link, "build-link"))
                    techs = with_class(root, "details", "tech")
                    self.assertEqual(len(techs), 1)
                    self.assertIn(techs[0], list(ancestors(link)))
                    self.assertIs(techs[0].nodes()[-1], link.parent)
                    outside = [a for a in links
                               if techs[0] not in list(ancestors(a))]
                    self.assertEqual(outside, [])

    def test_no_other_page_links_to_build_page(self) -> None:
        for _out, pages in self.sites:
            self.assertIn(BUILD_PAGE, pages)
            for name, html in pages.items():
                if name == HOME or name in MODEL_PAGES:
                    continue
                with self.subTest(page=name):
                    self.assertEqual(links_to_build_page(parse(html)), [])


if __name__ == "__main__":
    unittest.main()
