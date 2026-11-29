from __future__ import annotations
# Tests for the brand Folds of the Home_Page (website requirements 2.6,
# 2.11, 4.10; design "Home_Page", item 2).
#
# index.html is written by main from two synthetic drivers whose models
# have several manufacturers, among them names whose order changes when
# case is ignored. The <script> element is removed before the page is read,
# so the test sees what a visitor without the script sees. The expected
# order, counts and links are built here, not taken from the generator.
# All inputs are synthetic. No network, no printer, no sudo.

import contextlib
import copy
import io
import os
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from resurrect.site import texts
from resurrect.site.__main__ import main
from tests.site_inputs import (ARCHIVE_FILE, DRIVER_ID, PACKAGE_FILE,
                               synthetic_data, write_data_file)

OTHER_ID = "synthetic-other"
SCRIPT_ELEMENT = '<script src="search.js" defer></script>'

# (model_name, manufacturer, expected slug) per driver. The manufacturers
# "acme", "Beta" and "Zeta" sort as Beta, Zeta, acme by plain string order
# and as acme, Beta, Zeta with case ignored. "ACME" and "acme" differ only
# in case and are two manufacturers. Inside "acme", plain model_name order
# puts "Acme Synthetic C" before "acme synthetic b".
FIRST_MODELS = [
    ("Zeta Synthetic 2", "Zeta", "zeta-synthetic-2"),
    ("acme synthetic b", "acme", "acme-synthetic-b"),
    ("Beta Synthetic 1", "Beta", "beta-synthetic-1"),
    ("ACME Synthetic X", "ACME", "acme-synthetic-x"),
]
OTHER_MODELS = [
    ("Acme Synthetic C", "acme", "acme-synthetic-c"),
    ("Zeta Synthetic 1", "Zeta", "zeta-synthetic-1"),
    ("Beta Synthetic 0", "Beta", "beta-synthetic-0"),
]

# Written out by hand, independent of any sort in the generator.
EXPECTED = [
    ("ACME", [("ACME Synthetic X", "acme-synthetic-x.html")]),
    ("acme", [("Acme Synthetic C", "acme-synthetic-c.html"),
              ("acme synthetic b", "acme-synthetic-b.html")]),
    ("Beta", [("Beta Synthetic 0", "beta-synthetic-0.html"),
              ("Beta Synthetic 1", "beta-synthetic-1.html")]),
    ("Zeta", [("Zeta Synthetic 1", "zeta-synthetic-1.html"),
              ("Zeta Synthetic 2", "zeta-synthetic-2.html")]),
]


def _with_models(data: dict, models: List[Tuple[str, str, str]]) -> dict:
    template = data["models"][0]
    data["models"] = []
    for name, manufacturer, _slug in models:
        model = copy.deepcopy(template)
        model["model_name"] = name
        model["manufacturer"] = manufacturer
        model["use_name"] = f"{name} (Resurrect)"
        data["models"].append(model)
    return data


def _other_data() -> dict:
    """A second synthetic Data_File for the driver OTHER_ID."""
    data = synthetic_data()
    data["driver"]["id"] = OTHER_ID
    data["package"]["file"] = PACKAGE_FILE.replace(DRIVER_ID, OTHER_ID)
    data["package"]["identifiers"] = [
        value.replace(f".{DRIVER_ID}.", f".{OTHER_ID}.")
        for value in data["package"]["identifiers"]]
    data["source_archive"]["file"] = ARCHIVE_FILE.replace(DRIVER_ID, OTHER_ID)
    for entry in data["installed"]:
        entry["path"] = entry["path"].replace(f"Resurrect-{DRIVER_ID}-",
                                              f"Resurrect-{OTHER_ID}-")
        entry["path"] = entry["path"].replace(f"/Resurrect/{DRIVER_ID}/",
                                              f"/Resurrect/{OTHER_ID}/")
    for model in data["models"]:
        model["settings_file"] = model["settings_file"].replace(
            f"Resurrect-{DRIVER_ID}-", f"Resurrect-{OTHER_ID}-")
    return data


class _Brands(HTMLParser):
    """Every start tag, the brand Folds with their attributes, summary text,
    list items and model links, and model links outside any brand Fold."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tags: List[str] = []
        self.brands: List[dict] = []
        self.outside: List[Tuple[str, str]] = []
        self._brand: Optional[dict] = None
        self._depth = 0
        self._summary = False
        self._link: Optional[List[str]] = None

    def handle_starttag(self, tag, attrs) -> None:
        self.tags.append(tag)
        found = dict(attrs)
        classes = (found.get("class") or "").split()
        if self._brand is not None:
            if tag == "details":
                self._depth += 1
            if tag == "li":
                self._brand["items"].append(attrs)
            if "hidden" in found:
                self._brand["hidden"].append(tag)
        elif tag == "details" and "brand" in classes:
            self._brand = {"attrs": attrs, "summary": "", "items": [],
                           "links": [], "hidden": []}
            self._depth = 1
            self.brands.append(self._brand)
        if tag == "summary" and self._brand is not None and self._depth == 1:
            self._summary = True
        if tag == "a" and "model-name" in classes:
            self._link = [found.get("href") or "", ""]

    def handle_endtag(self, tag) -> None:
        if tag == "summary":
            self._summary = False
        if tag == "a" and self._link is not None:
            pair = (self._link[1], self._link[0])
            if self._brand is not None:
                self._brand["links"].append(pair)
            else:
                self.outside.append(pair)
            self._link = None
        if tag == "details" and self._brand is not None:
            self._depth -= 1
            if self._depth == 0:
                self._brand = None

    def handle_data(self, data) -> None:
        if self._summary and self._brand is not None:
            self._brand["summary"] += data
        if self._link is not None:
            self._link[1] += data


class BrandFoldsTest(unittest.TestCase):
    # **Validates: Requirements 2.6, 2.11, 4.10**

    @classmethod
    def setUpClass(cls) -> None:
        temp = tempfile.TemporaryDirectory(prefix="synthetic-site-")
        cls.addClassCleanup(temp.cleanup)
        root = Path(os.path.realpath(temp.name))
        first = write_data_file(root / "dist-1",
                                _with_models(synthetic_data(), FIRST_MODELS))
        other = write_data_file(root / "dist-2",
                                _with_models(_other_data(), OTHER_MODELS))
        recipes = root / "recipes"
        recipes.mkdir()
        out = root / "site"
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), \
                contextlib.redirect_stderr(stderr):
            cls.code = main([str(first), str(other), "--out", str(out),
                             "--recipes", str(recipes)])
        cls.err = stderr.getvalue()
        cls.out = out
        home = (out / "index.html").read_text(encoding="utf-8")
        cls.script_count = home.count(SCRIPT_ELEMENT)
        reader = _Brands()
        reader.feed(home.replace(SCRIPT_ELEMENT, ""))
        reader.close()
        cls.page = reader

    def test_run_succeeds(self) -> None:
        self.assertEqual((self.code, self.err), (0, ""))
        self.assertEqual(self.script_count, 1)
        self.assertNotIn("script", self.page.tags)

    def test_expected_list_matches_inputs(self) -> None:
        # The hand-written EXPECTED holds every served model once, under
        # its manufacturer, with the slug given beside the input.
        served: Dict[str, List[Tuple[str, str]]] = {}
        for name, manufacturer, value in FIRST_MODELS + OTHER_MODELS:
            served.setdefault(manufacturer, []).append((name, value + ".html"))
        self.assertEqual({m: sorted(v) for m, v in served.items()},
                         {m: sorted(v) for m, v in EXPECTED})

    def test_one_fold_per_manufacturer_in_order(self) -> None:
        self.assertEqual(
            [b["summary"] for b in self.page.brands],
            [texts.BRAND_SUMMARY.format(manufacturer=m, count=len(models))
             for m, models in EXPECTED])
        self.assertEqual([b["summary"] for b in self.page.brands],
                         ["ACME (1)", "acme (2)", "Beta (2)", "Zeta (2)"])

    def test_folds_closed_and_nothing_hidden(self) -> None:
        self.assertEqual(len(self.page.brands), len(EXPECTED))
        for brand in self.page.brands:
            attrs = dict(brand["attrs"])
            self.assertNotIn("open", attrs, brand["summary"])
            self.assertNotIn("hidden", attrs, brand["summary"])
            self.assertEqual(brand["hidden"], [], brand["summary"])
            for item in brand["items"]:
                self.assertNotIn("hidden", dict(item), brand["summary"])

    def test_models_in_model_name_order(self) -> None:
        self.assertEqual([b["links"] for b in self.page.brands],
                         [models for _m, models in EXPECTED])
        for brand in self.page.brands:
            self.assertEqual(len(brand["items"]), len(brand["links"]))

    def test_every_served_model_linked_once(self) -> None:
        self.assertEqual(self.page.outside, [])
        every = [link for b in self.page.brands for link in b["links"]]
        self.assertEqual(sorted(every),
                         sorted((name, value + ".html") for name, _m, value
                                in FIRST_MODELS + OTHER_MODELS))
        self.assertEqual(len(every), len(set(every)))
        for _name, href in every:
            self.assertTrue((self.out / href).is_file(), href)


if __name__ == "__main__":
    unittest.main()
