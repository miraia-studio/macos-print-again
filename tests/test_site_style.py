"""Tests of the stylesheet: colours (task 11.15), font sizes (task 11.26)."""
from __future__ import annotations

import re
import unittest

from resurrect.site import pages, style

# The colour table of the design's "Look", copied as literals.
TABLE_COLOURS = {
    # page background
    "#F3F5F7", "#0F1418",
    # cards and window
    "#FFFFFF", "#171D22",
    # text (and the fourth bar of the mark)
    "#14181C", "#E8EDF1",
    # quiet text
    "#5B6670", "#9AA6B0",
    # lines
    "#D5DBE0", "#2B343C",
    # accent (button, links)
    "#0B6FA4", "#4DB3E6",
    # text on the accent
    "#FFFFFF", "#06202E",
    # window title bar
    "#E7EBEF", "#1E252B",
}

MARK_COLOURS = {"#00A3D9", "#D6247F", "#F2C200"}

# Any hex colour of 3 to 8 digits, so a short or alpha form is caught too.
HEX = re.compile(r"#[0-9A-Fa-f]{3,8}(?![0-9A-Za-z_-])")


def hex_colours(text: str) -> set:
    return {value.upper() for value in HEX.findall(text)}


class StylesheetColoursTest(unittest.TestCase):

    def test_pages_uses_the_same_stylesheet(self) -> None:
        self.assertIs(pages.STYLESHEET, style.STYLESHEET)

    def test_hex_colours_are_exactly_the_table_and_the_mark(self) -> None:
        expected = {c.upper() for c in TABLE_COLOURS | MARK_COLOURS}
        self.assertEqual(hex_colours(style.STYLESHEET), expected)

    def test_no_functional_colour_notation(self) -> None:
        lowered = style.STYLESHEET.lower()
        for word in ("rgb(", "rgba(", "hsl(", "hsla("):
            with self.subTest(word=word):
                self.assertNotIn(word, lowered)

    def test_hex_finder_on_sample(self) -> None:
        sample = "a{color:#abc} b{color:#0b6fa4} #search{} .x{color:#11223344}"
        self.assertEqual(hex_colours(sample),
                         {"#ABC", "#0B6FA4", "#11223344"})


# The four sizes of the design's "Font sizes", copied as literals.
DESIGN_FONT_SIZES = {"26px", "21px", "17px", "15px"}

COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)


def declarations(text: str, prop: str) -> list:
    """Return the values of every `prop:` declaration in a stylesheet.

    Comments are removed first. A declaration starts after `{` or `;`
    (or at the start), so a selector such as `.font-size` is not taken.
    Rules inside a media query are found the same way.
    """
    clean = COMMENT.sub(" ", text)
    pattern = re.compile(
        r"(?:^|[{;])\s*" + re.escape(prop) + r"\s*:\s*([^;{}]*)")
    return [value.strip() for value in pattern.findall(clean)]


class StylesheetFontSizesTest(unittest.TestCase):

    def test_font_sizes_are_exactly_the_four_of_the_design(self) -> None:
        sizes = set(declarations(style.STYLESHEET, "font-size"))
        self.assertEqual(sizes, DESIGN_FONT_SIZES)

    def test_every_font_size_is_whole_px(self) -> None:
        for value in declarations(style.STYLESHEET, "font-size"):
            with self.subTest(value=value):
                self.assertRegex(value, r"^[0-9]+px$")

    def test_no_other_unit_or_keyword_after_font_size(self) -> None:
        clean = COMMENT.sub(" ", style.STYLESHEET).lower()
        for word in ("em", "rem", "%", "vw", "vh", "small", "large",
                     "medium", "smaller", "larger"):
            with self.subTest(word=word):
                self.assertIsNone(re.search(
                    r"font-size\s*:[^;{}]*" + re.escape(word), clean))

    def test_only_font_shorthand_is_inherit(self) -> None:
        values = declarations(style.STYLESHEET, "font")
        self.assertEqual(set(values), {"inherit"})

    def test_extraction_on_sample(self) -> None:
        sample = (
            "/* font-size: 99px; */\n"
            ".font-size-x { color: #000; font-size: 12px }\n"
            "a{font-size:13px;font:inherit}\n"
            "@media (max-width: 600px) {\n"
            "  p { margin: 0; font-size: 14px; }\n"
            "}\n"
        )
        self.assertEqual(declarations(sample, "font-size"),
                         ["12px", "13px", "14px"])
        self.assertEqual(declarations(sample, "font"), ["inherit"])


if __name__ == "__main__":
    unittest.main()
