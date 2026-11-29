from __future__ import annotations
# Task 11.24: the maker-fix line in the technical Fold of a Model_Page and
# the brand Fold of a model with a Maker_Fix (website requirements 2.6,
# 3.19, 3.26, 6.7; design "Model_Page", item 8, and the Testing Strategy
# item "Maker-fix line").
#
# The site is written by main() into a temporary folder from the synthetic
# Data_File of tests/site_inputs.py, changed so that "Synthetic Two" has a
# maker_fix_reason and a corrected manufacturer that no other model has,
# and "Synthetic One" keeps null. No network, no printer, no sudo.
import contextlib
import io
import unittest
from pathlib import Path
from typing import Dict, List

from resurrect.site import texts
from resurrect.site.__main__ import main
from tests.site_inputs import SiteInputs, synthetic_data
from tests.test_site_pages import Node, TreeParser

HOME = "index.html"
FIXED_MODEL = "Synthetic Two"
FIXED_PAGE = "synthetic-two.html"
PLAIN_PAGE = "synthetic-one.html"
CORRECTED_MAKER = "Corrected Maker"
# Holds &, <, >, both quote marks and non-ASCII letters, single spaces only
# (Node.text() collapses runs of whitespace).
REASON = 'The file said "Synth" & <Two>; it\'s Café Ž by the maker.'
# Copied word for word from requirements.md, "Fixed texts".
MAKER_FIX_LABEL_LITERAL = "Maker and model name changed by us:"


def parse(html: str) -> Node:
    parser = TreeParser()
    parser.feed(html)
    parser.close()
    return parser.root


def classes(node: Node) -> List[str]:
    return (node.attrs.get("class") or "").split()


def all_nodes(node: Node) -> List[Node]:
    found: List[Node] = []
    for child in node.nodes():
        found.append(child)
        found.extend(all_nodes(child))
    return found


def with_class(node: Node, tag: str, cls: str) -> List[Node]:
    return [n for n in all_nodes(node) if n.tag == tag and cls in classes(n)]


def any_with_class(node: Node, cls: str) -> List[Node]:
    return [n for n in all_nodes(node) if cls in classes(n)]


def maker_data() -> dict:
    data = synthetic_data()
    fixed = [m for m in data["models"] if m["model_name"] == FIXED_MODEL]
    assert len(fixed) == 1
    fixed[0]["manufacturer"] = CORRECTED_MAKER
    fixed[0]["maker_fix_reason"] = REASON
    others = [m for m in data["models"] if m["model_name"] != FIXED_MODEL]
    assert others and all(m["maker_fix_reason"] is None for m in others)
    assert all(m["manufacturer"] != CORRECTED_MAKER for m in others)
    return data


def write_site(inputs: SiteInputs) -> Dict[str, str]:
    args = [str(inputs.data_file), "--out", str(inputs.out),
            "--recipes", str(inputs.recipes)]
    stdout, stderr = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        code = main(args)
    if code != 0:
        raise AssertionError(f"main exited {code}: {stderr.getvalue()}")
    return {path.name: path.read_text(encoding="utf-8")
            for path in sorted(Path(inputs.out).iterdir())
            if path.name.endswith(".html")}


class MakerFixTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls) -> None:
        cls.inputs = SiteInputs(maker_data())
        cls.data = cls.inputs.data
        cls.pages = write_site(cls.inputs)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.inputs.close()

    def tech_fold(self, page: str) -> Node:
        folds = with_class(parse(self.pages[page]).find("main"), "details", "tech")
        self.assertEqual(len(folds), 1)
        return folds[0]

    def test_label_constant_equals_requirements_text(self) -> None:
        self.assertEqual(texts.MAKER_FIX_LABEL, MAKER_FIX_LABEL_LITERAL)

    def test_one_line_on_fixed_page_inside_technical_fold(self) -> None:
        main_node = parse(self.pages[FIXED_PAGE]).find("main")
        lines = with_class(main_node, "p", "maker-fix-line")
        self.assertEqual(len(lines), 1)
        folds = with_class(main_node, "details", "tech")
        self.assertEqual(len(folds), 1)
        inside = with_class(folds[0], "p", "maker-fix-line")
        self.assertEqual(len(inside), 1)
        self.assertIs(inside[0], lines[0])

    def test_label_and_reason_read_back(self) -> None:
        line = with_class(self.tech_fold(FIXED_PAGE), "p", "maker-fix-line")[0]
        spans = line.nodes()
        self.assertEqual([s.tag for s in spans], ["span", "span"])
        self.assertEqual(classes(spans[0]), ["maker-fix-label"])
        self.assertEqual(classes(spans[1]), ["maker-fix"])
        self.assertEqual(spans[0].text(), texts.MAKER_FIX_LABEL)
        self.assertEqual(spans[1].text(), REASON)
        self.assertEqual(spans[1].nodes(), [])

    def test_after_credit_and_before_commit_link(self) -> None:
        children = self.tech_fold(FIXED_PAGE).nodes()
        credit_text = texts.CREDIT_LINE.format(credit=self.data["driver"]["credit"])
        commit_url = self.data["driver"]["commit_url"]
        credit = [i for i, n in enumerate(children)
                  if n.tag == "p" and n.text() == credit_text]
        fix = [i for i, n in enumerate(children)
               if "maker-fix-line" in classes(n)]
        commit = [i for i, n in enumerate(children)
                  if n.tag == "p" and any(a.tag == "a"
                                          and a.attrs.get("href") == commit_url
                                          for a in all_nodes(n))]
        self.assertEqual(len(credit), 1)
        self.assertEqual(len(fix), 1)
        self.assertEqual(len(commit), 1)
        self.assertLess(credit[0], fix[0])
        self.assertLess(fix[0], commit[0])

    def test_no_line_for_null_reason(self) -> None:
        root = parse(self.pages[PLAIN_PAGE])
        for cls in ("maker-fix-line", "maker-fix-label", "maker-fix"):
            self.assertEqual(any_with_class(root, cls), [], cls)
        self.assertNotIn(texts.MAKER_FIX_LABEL, root.text())
        self.assertNotIn(REASON, root.text())

    def test_fixed_model_in_brand_fold_of_corrected_maker(self) -> None:
        main_node = parse(self.pages[HOME]).find("main")
        folds: Dict[str, List[str]] = {}
        for fold in with_class(main_node, "details", "brand"):
            summary = fold.find("summary").text()
            names = [a.text() for a in with_class(fold, "a", "model-name")]
            folds[summary] = names
        corrected = texts.BRAND_SUMMARY.format(manufacturer=CORRECTED_MAKER,
                                               count=1)
        self.assertIn(corrected, folds)
        self.assertEqual(folds[corrected], [FIXED_MODEL])
        for summary, names in folds.items():
            if summary != corrected:
                self.assertNotIn(FIXED_MODEL, names, summary)


if __name__ == "__main__":
    unittest.main()
