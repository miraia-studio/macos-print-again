"""Tests of icon.svg: the written file, the four bars and check_assets
(task 11.16; Requirements 2.1, 2.14, 4.9)."""
from __future__ import annotations

import contextlib
import io
import os
import re
import unittest
from pathlib import Path
from typing import List, Tuple

from resurrect.builder.errors import Stop
from resurrect.site import checks, icon, pages, script
from resurrect.site.__main__ import main
from tests.site_inputs import SiteInputs

# The bars of the design's "Site icon", as literals: (x, fill). The fourth
# bar has no fill attribute; it takes the text colour from the class "k".
BARS: List[Tuple[str, str]] = [
    ("2", "#00A3D9"),
    ("18", "#D6247F"),
    ("34", "#F2C200"),
]
STYLE_RULE = ("<style>.k{fill:#14181C}"
              "@media (prefers-color-scheme: dark){.k{fill:#E8EDF1}}</style>")
RECT = re.compile(r"<rect\b[^>]*/>")
ATTR = re.compile(r'([a-z]+)="([^"]*)"')

EXTERNAL = "icon.svg loads something external: "
BANNED = "icon.svg uses the banned name "
# Each added text and the exact reason check_assets gives for it.
ADDED: List[Tuple[str, str]] = [
    ("https:", EXTERNAL + "https:"),
    ("http://example.invalid/", EXTERNAL + "http:"),
    ("http://www.w3.org/2000/svg", EXTERNAL + "http:"),
    ("url(", EXTERNAL + "url("),
    ("@import", EXTERNAL + "@import"),
    ("@font-face", EXTERNAL + "@font-face"),
    ("<script", BANNED + "<script"),
    ("href", BANNED + "href"),
]


def with_added(text: str) -> str:
    """ICON_SVG with a <desc> element holding text before </svg>."""
    end = "</svg>\n"
    assert icon.ICON_SVG.endswith(end)
    return icon.ICON_SVG[:-len(end)] + f"<desc>{text}</desc>\n" + end


class WrittenIconTest(unittest.TestCase):

    def test_main_writes_icon_svg_equal_to_icon_svg_constant(self) -> None:
        with SiteInputs() as inputs:
            root = Path(os.path.realpath(inputs.root))
            out = root / "site"
            stdout, stderr = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(stdout), \
                    contextlib.redirect_stderr(stderr):
                code = main([str(root / "dist" / "data.json"),
                             "--out", str(out),
                             "--recipes", str(root / "recipes")])
            self.assertEqual(code, 0, stderr.getvalue())
            written = (out / "icon.svg").read_bytes()
        self.assertEqual(written, icon.ICON_SVG.encode("utf-8"))


class IconBarsTest(unittest.TestCase):

    def rects(self) -> List[dict]:
        return [dict(ATTR.findall(tag)) for tag in RECT.findall(icon.ICON_SVG)]

    def test_four_bars_in_the_design_order_and_colours(self) -> None:
        rects = self.rects()
        self.assertEqual(len(rects), 4)
        for rect, (x, fill) in zip(rects[:3], BARS):
            with self.subTest(x=x):
                self.assertEqual(rect, {"x": x, "y": "4", "width": "12",
                                        "height": "56", "fill": fill})
        self.assertEqual(rects[3], {"class": "k", "x": "50", "y": "4",
                                    "width": "12", "height": "56"})

    def test_fourth_bar_text_colour_and_dark_mode_rule(self) -> None:
        self.assertIn(STYLE_RULE, icon.ICON_SVG)
        self.assertEqual(icon.ICON_SVG.count("<style>"), 1)

    def test_svg_element_and_size(self) -> None:
        self.assertTrue(icon.ICON_SVG.startswith(
            '<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" '
            'viewBox="0 0 64 64">\n'))
        self.assertTrue(icon.ICON_SVG.endswith("</svg>\n"))


class IconCheckAssetsTest(unittest.TestCase):

    def check(self, icon_svg: str) -> None:
        checks.check_assets(pages.STYLESHEET, script.SEARCH_SCRIPT, icon_svg)

    def test_passes_on_icon_svg(self) -> None:
        self.check(icon.ICON_SVG)

    def test_stops_on_each_added_text(self) -> None:
        for text, reason in ADDED:
            for variant in (text, text.upper()):
                with self.subTest(added=variant):
                    with self.assertRaises(Stop) as caught:
                        self.check(with_added(variant))
                    self.assertEqual(caught.exception.step, "pages")
                    self.assertEqual(caught.exception.message, reason)

    def test_namespace_url_in_another_attribute_stops(self) -> None:
        changed = icon.ICON_SVG.replace(
            '<rect x="2"', '<rect id="http://www.w3.org/2000/svg" x="2"')
        self.assertNotEqual(changed, icon.ICON_SVG)
        with self.assertRaises(Stop) as caught:
            self.check(changed)
        self.assertEqual(caught.exception.step, "pages")
        self.assertEqual(caught.exception.message, EXTERNAL + "http:")

    def test_namespace_attribute_with_single_quotes_stops(self) -> None:
        changed = icon.ICON_SVG.replace(
            'xmlns="http://www.w3.org/2000/svg"',
            "xmlns='http://www.w3.org/2000/svg'")
        self.assertNotEqual(changed, icon.ICON_SVG)
        with self.assertRaises(Stop) as caught:
            self.check(changed)
        self.assertEqual(caught.exception.step, "pages")
        self.assertEqual(caught.exception.message, EXTERNAL + "http:")


if __name__ == "__main__":
    unittest.main()
