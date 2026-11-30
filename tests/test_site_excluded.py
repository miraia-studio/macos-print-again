from __future__ import annotations
# Tests for the excluded-model filter (website requirements 2.7, 2.16;
# design "Home_Page", item 5, and the Testing Strategy item
# "Excluded-model filter").
#
# Sites are written by main into temporary folders from synthetic
# Data_Files. Entries with printer true must be listed in the excluded
# Fold with their reasons and count; entries with printer false must be
# on no generated file at all. The names and reasons below are made
# unique, so finding one of them can only come from that entry.
# All inputs are synthetic. No network, no printer, no sudo.
import contextlib
import io
import os
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from typing import List, Optional, Tuple

from resurrect.site import texts
from resurrect.site.__main__ import main
from resurrect.site.checks import page_text
from tests.site_inputs import (ARCHIVE_FILE, DRIVER_ID, PACKAGE_FILE,
                               synthetic_data, write_data_file)

OTHER_ID = "synthetic-other"


def _entry(name: str, reason: str, printer: bool) -> dict:
    return {"model_name": name, "source_file": "synthetic-list.drv",
            "reason": reason, "printer": printer}


# Driver "synthetic" (sorted first) and driver "synthetic-other".
FIRST_EXCLUDED = [
    _entry("Synthetic Kept Qa7", "synthetic kept reason Qa7 & <more>", True),
    _entry("Synthetic Hidden Zx9k", "synthetic hidden reason Zx9k", False),
    _entry("Synthetic Kept Qb8", "synthetic kept reason Qb8", True),
]
OTHER_EXCLUDED = [
    _entry("Synthetic Hidden Wv3m", "synthetic hidden reason Wv3m", False),
    _entry("Synthetic Kept Qc9", "synthetic kept reason Qc9 \u00e9", True),
]
# Written out by hand: driver id order, then the order in the Data_File.
EXPECTED_KEPT = [
    ("Synthetic Kept Qa7", "synthetic kept reason Qa7 & <more>"),
    ("Synthetic Kept Qb8", "synthetic kept reason Qb8"),
    ("Synthetic Kept Qc9", "synthetic kept reason Qc9 \u00e9"),
]
HIDDEN = [(x["model_name"], x["reason"])
          for x in FIRST_EXCLUDED + OTHER_EXCLUDED if not x["printer"]]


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
        model["model_name"] = model["model_name"].replace("Synthetic",
                                                          "Synthetic Other")
        model["use_name"] = f"{model['model_name']} (Resurrect)"
        model["settings_file"] = model["settings_file"].replace(
            f"Resurrect-{DRIVER_ID}-", f"Resurrect-{OTHER_ID}-")
    return data


class _Excluded(HTMLParser):
    """The excluded Folds: summary text, and per <li> the text of
    span.model-name and span.reason, and any link inside the Fold."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.folds: List[dict] = []
        self._fold: Optional[dict] = None
        self._depth = 0
        self._target: Optional[str] = None
        self._summary = False

    def handle_starttag(self, tag, attrs) -> None:
        classes = (dict(attrs).get("class") or "").split()
        if self._fold is None:
            if tag == "details" and "excluded" in classes:
                self._fold = {"summary": "", "items": [], "links": 0}
                self._depth = 1
                self.folds.append(self._fold)
            return
        if tag == "details":
            self._depth += 1
        elif tag == "summary":
            self._summary = True
        elif tag == "li":
            self._fold["items"].append({"model-name": "", "reason": ""})
        elif tag == "a":
            self._fold["links"] += 1
        elif tag == "span" and self._fold["items"]:
            for name in ("model-name", "reason"):
                if name in classes:
                    self._target = name

    def handle_endtag(self, tag) -> None:
        if self._fold is None:
            return
        if tag == "summary":
            self._summary = False
        elif tag == "span":
            self._target = None
        elif tag == "details":
            self._depth -= 1
            if self._depth == 0:
                self._fold = None

    def handle_data(self, data) -> None:
        if self._fold is None:
            return
        if self._summary:
            self._fold["summary"] += data
        if self._target is not None:
            self._fold["items"][-1][self._target] += data


def _build(first_excluded: List[dict],
           other_excluded: List[dict]) -> Tuple[int, str, Path, object]:
    """Write two synthetic Data_Files with the given excluded lists and run
    main into a temporary site folder. Returns the exit code, stderr, the
    site folder and the temporary folder (to clean up)."""
    temp = tempfile.TemporaryDirectory(prefix="synthetic-site-")
    root = Path(os.path.realpath(temp.name))
    first = synthetic_data()
    first["excluded"] = [dict(x) for x in first_excluded]
    other = _other_data()
    other["excluded"] = [dict(x) for x in other_excluded]
    paths = [write_data_file(root / "dist-1", first),
             write_data_file(root / "dist-2", other)]
    recipes = root / "recipes"
    recipes.mkdir()
    out = root / "site"
    stdout, stderr = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        code = main([str(p) for p in paths]
                    + ["--out", str(out), "--recipes", str(recipes)])
    return code, stderr.getvalue(), out, temp


def _folds(out: Path) -> List[dict]:
    reader = _Excluded()
    reader.feed((out / "index.html").read_text(encoding="utf-8"))
    reader.close()
    return reader.folds


class MixedExcludedTest(unittest.TestCase):
    # **Validates: Requirements 2.7, 2.16**

    @classmethod
    def setUpClass(cls) -> None:
        code, err, out, temp = _build(FIRST_EXCLUDED, OTHER_EXCLUDED)
        cls.addClassCleanup(temp.cleanup)
        cls.code, cls.err, cls.out = code, err, out

    def test_run_succeeds(self) -> None:
        self.assertEqual((self.code, self.err), (0, ""))

    def test_inputs_have_both_kinds(self) -> None:
        self.assertEqual(len(HIDDEN), 2)
        self.assertEqual(len(EXPECTED_KEPT), 3)

    def test_one_fold_with_only_printer_entries(self) -> None:
        folds = _folds(self.out)
        self.assertEqual(len(folds), 1)
        items = [(i["model-name"], i["reason"]) for i in folds[0]["items"]]
        self.assertEqual(items, EXPECTED_KEPT)
        self.assertEqual(folds[0]["links"], 0)

    def test_summary_has_count(self) -> None:
        folds = _folds(self.out)
        self.assertEqual(folds[0]["summary"],
                         texts.EXCLUDED_SUMMARY.format(count=3))
        self.assertEqual(
            folds[0]["summary"],
            "Models the drivers list but these installers do not serve (3)")

    def test_no_page_for_any_excluded_entry(self) -> None:
        names = sorted(p.name for p in self.out.glob("*.html"))
        for x in FIRST_EXCLUDED + OTHER_EXCLUDED:
            slug_part = x["model_name"].split()[-1].lower()
            self.assertFalse([n for n in names if slug_part in n], x)

    def test_hidden_entries_in_no_generated_file(self) -> None:
        files = [p for p in self.out.rglob("*") if p.is_file()]
        self.assertIn("style.css", {p.name for p in files})
        self.assertIn("search.js", {p.name for p in files})
        self.assertIn("index.html", {p.name for p in files})
        for path in files:
            raw = path.read_bytes()
            text = raw.decode("utf-8", errors="replace")
            visible = page_text(text) if path.suffix == ".html" else ""
            for name, reason in HIDDEN:
                for value in (name, reason, name.split()[-1]):
                    with self.subTest(file=path.name, value=value):
                        self.assertNotIn(value.encode("utf-8"), raw)
                        self.assertNotIn(value, visible)


class NoPrinterExcludedTest(unittest.TestCase):
    # **Validates: Requirements 2.7, 2.16**

    def _check(self, first: List[dict], other: List[dict]) -> Path:
        code, err, out, temp = _build(first, other)
        self.addCleanup(temp.cleanup)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(_folds(out), [])
        home = (out / "index.html").read_text(encoding="utf-8")
        self.assertNotIn('class="excluded"', home)
        self.assertNotIn("these installers do not serve", page_text(home))
        return out

    def test_only_printer_false_entries(self) -> None:
        hidden = [x for x in FIRST_EXCLUDED + OTHER_EXCLUDED
                  if not x["printer"]]
        out = self._check(hidden[:1], hidden[1:])
        for path in (p for p in out.rglob("*") if p.is_file()):
            raw = path.read_bytes()
            for name, reason in HIDDEN:
                for value in (name, reason):
                    with self.subTest(file=path.name, value=value):
                        self.assertNotIn(value.encode("utf-8"), raw)

    def test_no_excluded_entries(self) -> None:
        self._check([], [])


if __name__ == "__main__":
    unittest.main()
