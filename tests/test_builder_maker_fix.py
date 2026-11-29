from __future__ import annotations
# Property test for the Maker_Fix rewrite in resurrect/builder/ppd.py.
# Kept apart from tests/test_builder_ppd.py, which is already long; the
# filler-line strategies and value strategies are imported from there.
# Every generated file is synthetic: filler keywords start with "Synthetic".
import unittest
from typing import List, Optional

from hypothesis import given, settings
from hypothesis import strategies as st

from resurrect.builder import ppd
from resurrect.builder.recipe import SHORT_NICKNAME_MAX, MakerFix
from tests.test_builder_ppd import ENDINGS, PROGRAM, VALUE, filler_chunk

INSTALLED = "synthetic-resurrect-6"
SOURCE_FILE = "synthetic-generated.ppd"

# Printable ASCII without '"', as recipe.load allows for a Maker_Fix value.
PPD_ASCII = st.characters(min_codepoint=0x20, max_codepoint=0x7E,
                          exclude_characters='"')


@st.composite
def maker_fix(draw) -> MakerFix:
    """A Maker_Fix that recipe.load accepts: manufacturer and model name of
    printable ASCII without '"', the model name starting with the
    manufacturer and a space, at most 31 characters."""
    manufacturer = draw(st.text(PPD_ASCII, min_size=1, max_size=20)
                        .filter(lambda t: t.strip()))
    room = SHORT_NICKNAME_MAX - len(manufacturer) - 1
    rest = draw(st.text(PPD_ASCII, min_size=0, max_size=max(room, 0)))
    return MakerFix(SOURCE_FILE, manufacturer, manufacturer + " " + rest,
                    "synthetic maker fix reason")


@st.composite
def ppdc_file(draw):
    """A synthetic Generated_File with the lines ppdc writes, placed between
    random filler, with random line endings.

    Returns (data, tags): ``tags[i]`` names the ppdc line at index i, or is
    None for a filler line."""
    model = draw(VALUE)
    required = [
        ("Manufacturer", f'*Manufacturer: "{draw(VALUE)}"'),
        ("Product", f'*Product: "{draw(VALUE)}"'),
        ("ModelName", f'*ModelName: "{model}"'),
        ("NickName", f'*NickName: "{draw(VALUE)}"'),
        ("1284DeviceID", f'*1284DeviceID: "{draw(VALUE)}"'),
    ]
    if draw(st.booleans()):
        required.append(("ShortNickName", f'*ShortNickName: "{model}"'))
    program = draw(PROGRAM)
    for keyword in draw(st.lists(st.sampled_from(["cupsFilter", "cupsFilter2"]),
                                 min_size=1, max_size=2)):
        required.append(("filter", f'*{keyword}: "application/vnd.cups-raster '
                                   f'0 {program}"'))
    chunks: List[List[bytes]] = draw(st.lists(filler_chunk(), max_size=8))
    tagged = [(None, chunk) for chunk in chunks]
    for tag, text in required:
        tagged.insert(draw(st.integers(0, len(tagged))),
                      (tag, [text.encode("latin-1")]))
    contents: List[bytes] = []
    tags: List[Optional[str]] = []
    for tag, chunk in tagged:
        for content in chunk:
            contents.append(content)
            tags.append(tag)
    endings = draw(st.lists(st.sampled_from(ENDINGS),
                            min_size=len(contents), max_size=len(contents)))
    if draw(st.booleans()):
        endings[-1] = b""
    # A CR ending followed by an empty line would join into CRLF.
    for i in range(1, len(contents)):
        if endings[i - 1] == b"\r" and not contents[i]:
            endings[i - 1] = b"\n"
    data = b"".join(c + e for c, e in zip(contents, endings))
    return data, program, tags


CHANGED = {"Manufacturer", "ModelName", "ShortNickName", "NickName", "filter"}


class MakerFixPropertyTest(unittest.TestCase):
    """**Validates: Requirements 4.6, 4.12**"""

    @settings(max_examples=300, deadline=None)
    @given(case=ppdc_file(), fix=maker_fix())
    def test_only_maker_nick_and_filter_lines_change(self, case, fix):
        data, program, tags = case
        original = ppd.read(SOURCE_FILE, data)
        decision = ppd.decide([original], [], program, [fix])
        [fixed] = decision.kept
        out = ppd.split_lines(ppd.rewrite(fixed, INSTALLED))
        self.assertEqual(len(out), len(original.lines))
        expected = {
            "Manufacturer": f'*Manufacturer: "{fix.manufacturer}"',
            "ModelName": f'*ModelName: "{fix.model_name}"',
            "ShortNickName": f'*ShortNickName: "{fix.model_name}"',
            "NickName": f'*NickName: "{fix.model_name} (Resurrect)"',
        }
        for i, (tag, before, after) in enumerate(zip(tags, original.lines, out)):
            if tag not in CHANGED:
                # Filler, *Product and *1284DeviceID: byte for byte.
                self.assertEqual(after, before, f"line {i + 1} ({tag})")
                continue
            self.assertEqual(ppd.line_ending(after), ppd.line_ending(before))
            if tag == "filter":
                text = after.decode("latin-1")
                self.assertEqual(text.replace(INSTALLED, program, 1),
                                 before.decode("latin-1"))
            else:
                self.assertEqual(after, expected[tag].encode("latin-1")
                                 + ppd.line_ending(before), tag)
        self.assertEqual(tags.count("ShortNickName"),
                         sum(line.startswith(b"*ShortNickName") for line in out))
        self.assertEqual(fixed.product, original.product)
        self.assertEqual(fixed.device_id, original.device_id)
        self.assertEqual(ppd.use_name(fixed), f"{fix.model_name} (Resurrect)")


if __name__ == "__main__":
    unittest.main()
