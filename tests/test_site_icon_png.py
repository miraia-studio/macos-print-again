from __future__ import annotations
# Tests for icon.png (website design, "Site icon"; Requirements 2.1, 2.9,
# 2.14): the PNG structure read back with struct and zlib, the bar pixels,
# and that the bytes are the same on every call and every run of main.
#
# The expected bars come from the design text, not from icon.py: 64 by 64,
# bars 12 wide and 56 high at x = 2, 18, 34 and 50, y = 4, in the colours
# #00A3D9, #D6247F, #F2C200 and #14181C. All inputs are synthetic
# (tests/site_inputs.py). No network, no printer, no sudo.
import contextlib
import io
import struct
import unittest
import zlib
from typing import Dict, List, Tuple

from resurrect.site.__main__ import main
from resurrect.site.icon import icon_png
from tests.site_inputs import SiteInputs

SIGNATURE = b"\x89PNG\r\n\x1a\n"
SIZE = 64
BAR_WIDTH = 12
BAR_TOP = 4
BAR_HEIGHT = 56
DESIGN_BARS: Tuple[Tuple[int, str], ...] = (
    (2, "00A3D9"),
    (18, "D6247F"),
    (34, "F2C200"),
    (50, "14181C"),
)


def chunks(png: bytes) -> List[Tuple[bytes, bytes, int]]:
    """(type, data, stored CRC) for each chunk after the signature."""
    found: List[Tuple[bytes, bytes, int]] = []
    at = len(SIGNATURE)
    while at < len(png):
        (length,) = struct.unpack(">I", png[at:at + 4])
        kind = png[at + 4:at + 8]
        data = png[at + 8:at + 8 + length]
        (crc,) = struct.unpack(">I", png[at + 8 + length:at + 12 + length])
        found.append((kind, data, crc))
        at += 12 + length
    return found


def expected_pixel(x: int, y: int) -> bytes:
    if BAR_TOP <= y < BAR_TOP + BAR_HEIGHT:
        for left, colour in DESIGN_BARS:
            if left <= x < left + BAR_WIDTH:
                return bytes.fromhex(colour) + b"\xff"
    return b"\x00\x00\x00\x00"


class IconPngTest(unittest.TestCase):
    def setUp(self) -> None:
        self.png = icon_png()

    def test_signature_and_chunk_order(self) -> None:
        self.assertEqual(self.png[:8], SIGNATURE)
        kinds = [kind for kind, _, _ in chunks(self.png)]
        self.assertEqual(kinds, [b"IHDR", b"IDAT", b"IEND"])
        self.assertEqual(chunks(self.png)[-1][1], b"")

    def test_header(self) -> None:
        kind, data, _ = chunks(self.png)[0]
        self.assertEqual(kind, b"IHDR")
        self.assertEqual(len(data), 13)
        self.assertEqual(struct.unpack(">IIBBBBB", data),
                         (64, 64, 8, 6, 0, 0, 0))

    def test_crc_of_every_chunk(self) -> None:
        for kind, data, crc in chunks(self.png):
            self.assertEqual(crc, zlib.crc32(kind + data) & 0xFFFFFFFF, kind)

    def rows(self) -> List[bytes]:
        idat = [data for kind, data, _ in chunks(self.png) if kind == b"IDAT"]
        self.assertEqual(len(idat), 1)
        raw = zlib.decompress(idat[0])
        row_length = 1 + SIZE * 4
        self.assertEqual(len(raw), SIZE * row_length)
        return [raw[y * row_length:(y + 1) * row_length] for y in range(SIZE)]

    def test_rows_have_filter_byte_zero(self) -> None:
        rows = self.rows()
        self.assertEqual(len(rows), 64)
        for y, row in enumerate(rows):
            self.assertEqual(row[0], 0, f"row {y}")
            self.assertEqual(len(row) - 1, 64 * 4, f"row {y}")

    def test_pixels_match_design_bars(self) -> None:
        rows = self.rows()
        opaque: Dict[str, int] = {}
        for y, row in enumerate(rows):
            for x in range(SIZE):
                pixel = row[1 + 4 * x:5 + 4 * x]
                self.assertEqual(pixel, expected_pixel(x, y), f"pixel {x},{y}")
                if pixel[3] == 255:
                    key = pixel[:3].hex().upper()
                    opaque[key] = opaque.get(key, 0) + 1
                else:
                    self.assertEqual(pixel[3], 0, f"pixel {x},{y}")
        self.assertEqual(opaque, {colour: BAR_WIDTH * BAR_HEIGHT
                                  for _, colour in DESIGN_BARS})

    def test_same_bytes_on_every_call(self) -> None:
        self.assertEqual(icon_png(), icon_png())


def run_main(args: List[str]) -> Tuple[int, str]:
    stdout, stderr = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        code = main(args)
    return code, stderr.getvalue()


class IconPngWrittenTest(unittest.TestCase):
    def test_two_runs_write_the_same_icon(self) -> None:
        written: List[bytes] = []
        for _ in range(2):
            with SiteInputs() as inputs:
                code, err = run_main([str(inputs.data_file),
                                      "--out", str(inputs.out),
                                      "--recipes", str(inputs.recipes)])
                self.assertEqual((code, err), (0, ""))
                written.append((inputs.out / "icon.png").read_bytes())
        self.assertEqual(written[0], written[1])
        self.assertEqual(written[0], icon_png())


if __name__ == "__main__":
    unittest.main()
