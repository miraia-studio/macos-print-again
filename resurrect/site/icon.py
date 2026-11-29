"""The site icon: icon.svg and icon.png, the four-bar mark (design, "Site icon").

ICON_SVG is a fixed text, never built from data. icon_png() packs the same
mark as a 64 by 64 RGBA PNG with the standard library only (zlib and
struct). It uses no time and no random value, so the bytes are the same on
every run.
"""
from __future__ import annotations

import struct
import zlib
from typing import List, Tuple

ICON_SVG = """\
<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 64 64">
<style>.k{fill:#14181C}@media (prefers-color-scheme: dark){.k{fill:#E8EDF1}}</style>
<rect x="2" y="4" width="12" height="56" fill="#00A3D9"/>
<rect x="18" y="4" width="12" height="56" fill="#D6247F"/>
<rect x="34" y="4" width="12" height="56" fill="#F2C200"/>
<rect class="k" x="50" y="4" width="12" height="56"/>
</svg>
"""

SIZE = 64
BAR_WIDTH = 12
BAR_TOP = 4
BAR_HEIGHT = 56
# (x of the left edge, RGB) for each bar, in the design's order. The fourth
# bar has the light-mode text colour; a PNG has no dark mode.
BARS: Tuple[Tuple[int, Tuple[int, int, int]], ...] = (
    (2, (0x00, 0xA3, 0xD9)),
    (18, (0xD6, 0x24, 0x7F)),
    (34, (0xF2, 0xC2, 0x00)),
    (50, (0x14, 0x18, 0x1C)),
)
SIGNATURE = b"\x89PNG\r\n\x1a\n"


def _chunk(kind: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(kind + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc)


def _pixel(x: int, y: int) -> bytes:
    if BAR_TOP <= y < BAR_TOP + BAR_HEIGHT:
        for left, (red, green, blue) in BARS:
            if left <= x < left + BAR_WIDTH:
                return bytes((red, green, blue, 0xFF))
    return b"\x00\x00\x00\x00"


def icon_png() -> bytes:
    """The bytes of icon.png: signature, IHDR (64 by 64, bit depth 8,
    colour type 6, compression 0, filter 0, interlace 0), one IDAT, IEND."""
    rows: List[bytes] = []
    for y in range(SIZE):
        rows.append(b"\x00" + b"".join(_pixel(x, y) for x in range(SIZE)))
    header = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 6, 0, 0, 0)
    return (SIGNATURE + _chunk(b"IHDR", header)
            + _chunk(b"IDAT", zlib.compress(b"".join(rows), 9))
            + _chunk(b"IEND", b""))
