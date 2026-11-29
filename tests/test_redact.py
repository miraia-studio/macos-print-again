from __future__ import annotations

import copy
import re
import unittest
from dataclasses import dataclass

from hypothesis import example, given, settings
from hypothesis import strategies as st

from fakeprinter.profile import Failure, IppAttempt, Profile
from fakeprinter.redact import PLACEHOLDER, Removal, redact, redact_profile

# Values written here from design.md, not imported from fakeprinter.redact,
# so the test does not depend on the code it checks.
_DEVICE_KEYS = ("MFG", "MANUFACTURER", "MDL", "MODEL", "CMD", "COMMAND SET")
_SERIAL_KEYS = ("SN", "SERN", "SERIALNUMBER", "SERIAL-NUMBER", "SERIAL_NUMBER")
_IPP_LISTED_NAMES = (
    "printer-uuid",
    "printer-serial-number",
    "printer-name",
    "printer-dns-sd-name",
    "printer-info",
    "printer-location",
    "printer-geo-location",
    "printer-organization",
    "printer-organizational-unit",
    "printer-contact-col",
    "printer-uri-supported",
    "printer-more-info",
    "printer-icons",
    "printer-supply-info-uri",
    "printer-strings-uri",
    "printer-xri-supported",
)
_IPP_NAME_PARTS = ("ssid", "serial", "uuid")
_URI_SCHEMES = ("ipp", "ipps", "http", "https", "socket", "lpd", "dnssd")

_KEYS = "|".join(re.escape(key) for key in _DEVICE_KEYS)
# The key, ":" and value of a device ID entry, as design.md defines it. The
# boundary character before the key is not part of the match, so a value
# that stays only because it touches that character is still reported.
_PROTECTED = re.compile(r"""(?:^|(?<=[;="'\s]))(?:""" + _KEYS + r"):[^;\r\n]*", re.I)
_PLACEHOLDER_RE = re.compile(re.escape(PLACEHOLDER))
# An attribute line after redaction. The name may have become the
# placeholder when it equals the user name.
_IPP_RESULT_LINE = re.compile(
    r" *(?:[A-Za-z0-9._-]|" + re.escape(PLACEHOLDER) + r")+ \([^()\r\n]+\) = (?P<v>.*)"
)

_LOWER = "abcdefghijklmnopqrstuvwxyz"
_DIGITS = "0123456789"
_HEX = "0123456789abcdefABCDEF"
# Characters that may appear next to an item outside a device ID entry.
_TOKEN_END = " \t;=\"'"
_SERIAL_END = " \t;\"'"
_WHITESPACE = " \t"


@dataclass
class _Doc:
    lines: list        # line texts, without line endings
    endings: list      # one ending per line
    address: str
    user: str
    home: str
    ipp: bool
    checks: list       # (line index, kind, needle)

    def text(self) -> str:
        return "".join(line + ending for line, ending in zip(self.lines, self.endings))


def _random_case(draw, text: str) -> str:
    flips = draw(st.lists(st.booleans(), min_size=len(text), max_size=len(text)))
    return "".join(c.swapcase() if flip else c for c, flip in zip(text, flips))


# Synthetic user names only. Some equal a device ID key or the placeholder
# word, which design.md names as cases to handle. Others equal a serial key,
# a URI scheme or an IPP attribute name, which rule 0b must not break.
_USERS = st.one_of(
    st.tuples(
        st.sampled_from(_LOWER),
        st.text(alphabet=_LOWER + _DIGITS + "_.-", max_size=11),
    ).map("".join),
    st.sampled_from(
        ["synthuser", "removed", "mfg", "mdl", "cmd", "model", "manufacturer"]
        + [key.lower() for key in _SERIAL_KEYS]
        + list(_URI_SCHEMES)
        + list(_IPP_NAME_PARTS)
        + list(_IPP_LISTED_NAMES)
    ),
)

# Home paths start with "/" and are not "/". They contain no ":", so a home
# path cannot form a device ID key, and no line break.
_HOME_CHARS = _LOWER + "ABCXYZ" + _DIGITS + "/._- ;=\"'"


@st.composite
def _homes(draw, user: str):
    return draw(st.one_of(
        st.just("/Users/" + user),
        st.just("/synthetic/home/" + user),
        st.sampled_from(list(_TOKEN_END)).map(lambda end: "/Users/" + user + end),
        # Known limit 5 in design.md: a home path that starts with "//" can
        # match the "//" of "<scheme>://", and the URI host may then stay.
        st.text(alphabet=_HOME_CHARS, min_size=1, max_size=15)
        .filter(lambda rest: not rest.startswith("/"))
        .map(lambda rest: "/" + rest),
    ))


# Addresses from the documentation ranges and reserved names only.
_IPV4 = st.builds(
    lambda prefix, last: f"{prefix}.{last}",
    st.sampled_from(["192.0.2", "198.51.100", "203.0.113"]),
    st.integers(min_value=0, max_value=255),
)
_HEX_GROUP = st.text(alphabet="0123456789abcdef", min_size=1, max_size=4)
_IPV6 = st.one_of(
    _HEX_GROUP.map(lambda group: "2001:db8::" + group),
    st.lists(_HEX_GROUP, min_size=6, max_size=6).map(
        lambda groups: "2001:db8:" + ":".join(groups)
    ),
)
_HOSTNAME = st.builds(
    lambda first, rest, suffix: first + rest + suffix,
    st.sampled_from(_LOWER + _DIGITS),
    st.text(alphabet=_LOWER + _DIGITS + "-", max_size=10),
    st.sampled_from([".example", ".test", ".invalid", ".example.org"]),
)
_ADDRESSES = st.one_of(_IPV4, _IPV6, _HOSTNAME)

_DEVICE_VALUE = st.text(alphabet=_LOWER + "ABCXYZ" + _DIGITS + " .-_,/", max_size=12)


@st.composite
def _device_entry(draw) -> str:
    key = _random_case(draw, draw(st.sampled_from(_DEVICE_KEYS)))
    return key + ":" + draw(_DEVICE_VALUE)


@st.composite
def _left(draw) -> str:
    """Text before an item. It ends outside any device ID value."""
    kind = draw(st.sampled_from(["plain", "entry", "two entries", "space entry"]))
    if kind == "plain":
        return draw(st.sampled_from(["", " ", "\t", ";", "=", "\"", "'"]))
    if kind == "entry":
        return draw(_device_entry()) + ";"
    if kind == "two entries":
        return draw(_device_entry()) + ";" + draw(_device_entry()) + ";"
    return " " + draw(_device_entry()) + ";"


@st.composite
def _right(draw, first: str, key_direct: bool = False) -> str:
    """Text after an item. It starts with one character of first, or is
    empty. With key_direct, it may start with a device ID key."""
    kinds = ["empty", "char", "char entry"] + (["entry"] if key_direct else [])
    kind = draw(st.sampled_from(kinds))
    if kind == "empty":
        return ""
    if kind == "entry":
        return draw(_device_entry()) + draw(st.sampled_from(["", ";"]))
    char = draw(st.sampled_from(list(first)))
    if kind == "char":
        return char
    return char + draw(_device_entry()) + draw(st.sampled_from(["", ";"]))


@st.composite
def _uuid_item(draw, doc):
    digits = draw(st.text(alphabet=_HEX, min_size=32, max_size=32))
    value = "-".join(
        (digits[:8], digits[8:12], digits[12:16], digits[16:20], digits[20:])
    )
    line = draw(_left()) + value + draw(_right(_TOKEN_END))
    return line, [("exact", value)]


@st.composite
def _mac_item(draw, doc):
    pairs = draw(st.lists(st.text(alphabet=_HEX, min_size=2, max_size=2),
                          min_size=6, max_size=6))
    value = draw(st.sampled_from([":", "-"])).join(pairs)
    line = draw(_left()) + value + draw(_right(_TOKEN_END))
    return line, [("exact", value)]


@st.composite
def _serial_item(draw, doc):
    # The check records where the value starts, not the value text: a short
    # value can also occur inside the key, as "s" does in "sERN".
    key = _random_case(draw, draw(st.sampled_from(_SERIAL_KEYS)))
    separator = draw(st.sampled_from([":", "="]))
    form = draw(st.sampled_from(["unquoted", "quoted", "quoted without end"]))
    if form == "unquoted":
        value = draw(st.text(alphabet=_LOWER + "ABCXYZ" + _DIGITS + "._-/+",
                             min_size=1, max_size=10))
        left = draw(_left())
        line = left + key + separator + value + draw(_right(_SERIAL_END))
        return line, [("serial", (len(left), key, separator, "", form))]
    quote = draw(st.sampled_from(["\"", "'"]))
    other = "'" if quote == "\"" else "\""
    value = draw(
        st.text(alphabet=_LOWER + "ABC" + _DIGITS + " ;._-" + other,
                min_size=1, max_size=10)
        .filter(lambda v: any(c.isalnum() for c in v))
    )
    if form == "quoted":
        right = draw(_right(_TOKEN_END, key_direct=True))
        left = draw(_left())
        line = left + key + separator + quote + value + quote + right
    else:
        # Without a closing quote the value runs to the line end.
        left = draw(_left())
        line = left + key + separator + quote + value
    return line, [("serial", (len(left), key, separator, quote, form))]


# Characters that end the userinfo of a URI, as rule 2 defines it.
_NOT_USERINFO = re.compile(r"[/\s@?#\[\]]")


@st.composite
def _uri_item(draw, doc):
    scheme = _random_case(draw, draw(st.sampled_from(_URI_SCHEMES)))
    # The userinfo may hold the user name, a password, or the home path
    # without its first "/", which is then the second "/" of "://".
    userinfo_kinds = ["none", "synth", "user", "user password"]
    # Known limit 4 in design.md: a home path that does not fit in the
    # userinfo (it has "/" or whitespace after its first "/") may stay in
    # part or in whole after "<scheme>:/". Such a home is not inserted here.
    if _NOT_USERINFO.search(doc.home[1:]) is None:
        userinfo_kinds += ["home", "home password"]
    userinfo_kind = draw(st.sampled_from(userinfo_kinds))
    userinfo = {
        "none": "",
        "synth": "synth@",
        "user": doc.user + "@",
        "user password": doc.user + ":synth-secret@",
        "home": doc.home[1:] + "@",
        "home password": doc.home[1:] + ":" + doc.user + "@",
    }[userinfo_kind]
    host = draw(st.one_of(st.just(doc.address), _ADDRESSES))
    host_text = "[" + host + "]" if ":" in host else host
    tail = draw(st.sampled_from(["", ":631", "/ipp/print", ":631/ipp/print", "/"]))
    # Without a port or path, only whitespace or the line end ends the host.
    right = draw(_right(_WHITESPACE if tail == "" else _TOKEN_END))
    line = draw(_left()) + scheme + "://" + userinfo + host_text + tail + right
    checks = [("exact", host)]
    if userinfo_kind in ("user", "user password", "home password"):
        checks.append(("user", doc.user))
    if userinfo_kind == "user password":
        checks.append(("exact", "synth-secret"))
    if userinfo_kind in ("home", "home password"):
        checks.append(("exact", doc.home))
    return line, checks


@st.composite
def _address_item(draw, doc):
    value = _random_case(draw, doc.address)
    line = draw(_left()) + value + draw(_right(_TOKEN_END))
    return line, [("address", doc.address)]


@st.composite
def _home_item(draw, doc):
    # A device ID key may follow the home path directly, so a home path that
    # ends in a boundary character exercises the trim of rule 0a.
    line = draw(_left()) + doc.home + draw(_right(_TOKEN_END, key_direct=True))
    return line, [("exact", doc.home)]


@st.composite
def _user_item(draw, doc):
    value = _random_case(draw, doc.user)
    line = draw(_left()) + value + draw(_right(_TOKEN_END))
    return line, [("user", doc.user)]


@st.composite
def _ipp_name(draw) -> str:
    listed = st.sampled_from(_IPP_LISTED_NAMES)
    containing = st.builds(
        lambda prefix, part, suffix: prefix + part + suffix,
        st.text(alphabet="abcXYZ019", max_size=4).map(lambda p: p + "-" if p else p),
        st.sampled_from(_IPP_NAME_PARTS).flatmap(
            lambda part: st.lists(st.booleans(), min_size=len(part), max_size=len(part))
            .map(lambda flips: "".join(
                c.upper() if flip else c for c, flip in zip(part, flips)))
        ),
        st.text(alphabet=_LOWER + _DIGITS + "._-", max_size=6),
    )
    return draw(st.one_of(listed, containing))


@st.composite
def _ipp_item(draw, doc):
    # Values may contain a device ID key. Rule 1 replaces the whole value of
    # a listed attribute anyway.
    value = draw(
        st.one_of(
            st.text(alphabet=st.characters(max_codepoint=255,
                                           blacklist_characters="\r\n"),
                    min_size=1, max_size=20),
            st.sampled_from([doc.user, doc.home, doc.address,
                             "ipp://" + doc.address + "/ipp/print",
                             "urn:uuid:01234567-89ab-cdef-0123-456789abcdef",
                             "Room 4; Model: old one", "MFG:Synth;MDL:S-1;"]),
        )
    )
    attribute_type = draw(st.sampled_from(
        ["textWithoutLanguage", "nameWithoutLanguage", "uri", "1setOf uri", "keyword"]))
    line = (" " * draw(st.integers(min_value=0, max_value=8)) + draw(_ipp_name())
            + " (" + attribute_type + ") = " + value)
    return line, [("ipp", None)] if doc.ipp else []


_FRAGMENTS = [
    "SN=", "SN=\"", "serialnumber:'", "ipp://", "://", "@", "[", "]",
    PLACEHOLDER, "<removed", "\"", "'", ";", "=", "MFG:", ";MDL:", " CMD:",
    "@PJL INFO ID", "\x0c", "192.0.2.1", "1.2.3.4",
]


@st.composite
def _filler_item(draw, doc):
    kind = draw(st.sampled_from(["text", "device id", "fragments"]))
    if kind == "text":
        line = draw(st.text(alphabet=st.characters(max_codepoint=255,
                                                   blacklist_characters="\n"),
                            max_size=30))
    elif kind == "device id":
        entries = draw(st.lists(_device_entry(), min_size=1, max_size=4))
        line = ";".join(entries) + draw(st.sampled_from(["", ";"]))
    else:
        line = "".join(draw(st.lists(st.sampled_from(_FRAGMENTS), max_size=6)))
    return line, []


_ITEMS = (
    _uuid_item, _mac_item, _serial_item, _uri_item, _address_item,
    _home_item, _user_item, _ipp_item, _filler_item,
)


@st.composite
def _documents(draw):
    user = draw(_USERS)
    doc = _Doc(lines=[], endings=[], address=draw(_ADDRESSES), user=user,
               home=draw(_homes(user)), ipp=draw(st.booleans()), checks=[])
    count = draw(st.integers(min_value=1, max_value=8))
    for index in range(count):
        item = draw(st.sampled_from(_ITEMS))
        line, checks = draw(item(doc))
        doc.lines.append(line)
        last = index == count - 1
        doc.endings.append(draw(st.sampled_from(
            ["", "\n", "\r\n", "\r\n\x0c"] if last else ["\n", "\r\n"])))
        doc.checks.extend((index, kind, needle) for kind, needle in checks)
    return doc


def _allowed(line: str, start: int, end: int) -> bool:
    """True if line[start:end] overlaps a device ID key or value, or lies
    inside a placeholder. Property 10 makes no claim about those."""
    for match in _PROTECTED.finditer(line):
        if start < match.end() and match.start() < end:
            return True
    for match in _PLACEHOLDER_RE.finditer(line):
        if match.start() <= start and end <= match.end():
            return True
    return False


def _remaining(line: str, kind: str, needle: str) -> list:
    """Every occurrence of needle in line that Property 10 says must be gone."""
    if kind == "exact":
        pattern = re.compile("(?=(" + re.escape(needle) + "))")
    elif kind == "address":
        pattern = re.compile("(?=(" + re.escape(needle) + "))", re.I)
    else:  # "user": a whole token, any case, as rule 0b defines it
        pattern = re.compile(
            r"(?<![\w.\-])(?=(" + re.escape(needle) + r")(?![\w.\-]))", re.I)
    found = []
    for match in pattern.finditer(line):
        start, end = match.span(1)
        if not _allowed(line, start, end):
            found.append((start, line[start:end]))
    return found


# What may follow a serial value that rule 5 replaced, by form of the value.
_SERIAL_VALUE_END = {
    "unquoted": r"(?=[\"';\s]|\Z)",
    "quoted without end": r"\Z",
}


def _serial_replaced(line: str, needle: tuple) -> bool:
    """True if the serial value at its place in line is exactly one
    placeholder. needle is (start, key, separator, quote, form), where start
    is the index of the key. The text before the key is never changed. The
    key may have become the placeholder when it equals the user name."""
    start, key, separator, quote, form = needle
    if line.endswith("\r"):
        line = line[:-1]
    end = _SERIAL_VALUE_END.get(form, re.escape(quote))
    pattern = re.compile(
        "(?:" + re.escape(key) + "|" + re.escape(PLACEHOLDER) + ")"
        + re.escape(separator + quote) + re.escape(PLACEHOLDER) + end)
    return pattern.match(line, start) is not None


class RedactionRemovesAndIsIdempotentPropertyTest(unittest.TestCase):
    # Feature: fake-printer, Property 10: Redaction removes every Identifying_Value and is idempotent
    # Validates: Requirements 2.1, 2.2
    @settings(max_examples=200, deadline=None)
    @given(doc=_documents())
    # Rule 0a trim: the home path ends in the boundary character before MFG.
    @example(doc=_Doc(
        lines=["/Users/synthuser;MFG:synthuser;", "MFG:Synth;SynthUser;"],
        endings=["\n", ""],
        address="192.0.2.10", user="synthuser", home="/Users/synthuser;",
        ipp=False,
        checks=[(0, "exact", "/Users/synthuser;"), (1, "user", "synthuser")],
    ))
    # A quoted serial runs to the matching closing quote.
    @example(doc=_Doc(
        lines=["SERIAL-NUMBER=\"Q 9\";MDL:Model 1;", "sn='a;b\"c'\"CMD:PJL;"],
        endings=["\r\n", "\r\n\x0c"],
        address="synth-host.example", user="synthuser", home="/synthetic/home/synthuser",
        ipp=False,
        checks=[(0, "serial", (0, "SERIAL-NUMBER", "=", "\"", "quoted")),
                (1, "serial", (0, "sn", "=", "'", "quoted"))],
    ))
    # A one-character serial value that also occurs in the key.
    @example(doc=_Doc(
        lines=["sERN:s"], endings=[""],
        address="2001:db8::0", user="a", home="/Users/a", ipp=False,
        checks=[(0, "serial", (0, "sERN", ":", "", "unquoted"))],
    ))
    # A user name equal to a device ID key, and one equal to the placeholder word.
    @example(doc=_Doc(
        lines=["MFG:Synth;mfg;", "Mfg"], endings=["\n", ""],
        address="198.51.100.7", user="mfg", home="/Users/mfg", ipp=False,
        checks=[(0, "user", "mfg"), (1, "user", "mfg")],
    ))
    @example(doc=_Doc(
        lines=[PLACEHOLDER + " removed"], endings=[""],
        address="203.0.113.5", user="removed", home="/Users/removed", ipp=False,
        checks=[(0, "user", "removed")],
    ))
    # IPP attribute lines, a bracketed IPv6 URI host and the address.
    @example(doc=_Doc(
        lines=[
            "    printer-uuid (uri) = urn:uuid:01234567-89ab-cdef-0123-456789abcdef",
            "  Wifi-SSID (nameWithoutLanguage) = synth-net",
            "ipp://[2001:db8::1]:631/ipp/print",
            "2001:DB8::1;CMD:PJL",
        ],
        endings=["\n", "\n", "\n", ""],
        address="2001:db8::1", user="synthuser", home="/Users/synthuser", ipp=True,
        checks=[(0, "ipp", None), (1, "ipp", None), (2, "exact", "2001:db8::1"),
                (3, "address", "2001:db8::1")],
    ))
    # A user name equal to a serial key, a URI scheme or an IPP attribute
    # name does not stop the serial, URI host or IPP rule.
    @example(doc=_Doc(
        lines=["SN:Q123"], endings=[""],
        address="198.51.100.7", user="sn", home="/Users/sn", ipp=False,
        checks=[(0, "serial", (0, "SN", ":", "", "unquoted")), (0, "user", "sn")],
    ))
    @example(doc=_Doc(
        lines=["ipp://192.0.2.5/ipp/print"], endings=[""],
        address="198.51.100.7", user="ipp", home="/Users/ipp", ipp=False,
        checks=[(0, "exact", "192.0.2.5"), (0, "user", "ipp")],
    ))
    @example(doc=_Doc(
        lines=["  ssid (nameWithoutLanguage) = synth-net"], endings=[""],
        address="198.51.100.7", user="ssid", home="/Users/ssid", ipp=True,
        checks=[(0, "ipp", None), (0, "user", "ssid")],
    ))
    # A skipped URI match over a device ID entry does not hide a later URI.
    @example(doc=_Doc(
        lines=["MFG://0;ipp://192.0.2.0"], endings=[""],
        address="a.example", user="a", home="/Users/a", ipp=False,
        checks=[(0, "exact", "192.0.2.0")],
    ))
    # A home path whose first "/" is the second "/" of "://" sits in the
    # userinfo. Rule 0a must not break "://" before rule 2 runs.
    @example(doc=_Doc(
        lines=["ipp://f@192.0.2.0:631"], endings=[""],
        address="192.0.2.0", user="f", home="/f", ipp=False,
        checks=[(0, "exact", "192.0.2.0"), (0, "exact", "/f"), (0, "user", "f")],
    ))
    def test_removes_every_inserted_value_and_is_idempotent(self, doc):
        text = doc.text()
        result, _removals = redact(text, doc.address, doc.user, doc.home,
                                   "synthetic reply", doc.ipp)

        # No rule removes or adds a line feed, so lines keep their index.
        result_lines = result.split("\n")
        self.assertEqual(len(result_lines), len(text.split("\n")))

        for index, kind, needle in doc.checks:
            line = result_lines[index]
            if kind == "ipp":
                match = _IPP_RESULT_LINE.fullmatch(line.rstrip("\r"))
                self.assertIsNotNone(match, repr(line))
                self.assertEqual(match.group("v"), PLACEHOLDER, repr(line))
            elif kind == "serial":
                self.assertTrue(_serial_replaced(line, needle),
                                f"serial value after {needle[1]!r} at index "
                                f"{needle[0]} is not {PLACEHOLDER!r} in {line!r}")
            else:
                self.assertEqual(_remaining(line, kind, needle), [],
                                 f"{kind} {needle!r} remains in {line!r}")

        again, more = redact(result, doc.address, doc.user, doc.home,
                             "synthetic reply", doc.ipp)
        self.assertEqual(again, result)
        self.assertEqual(more, [])


# Property 11 inputs. Lines that must stay are inserted between the lines of
# a Property 10 document, so they sit among values that are removed.

# Rules 3 and 4 as design.md states them. A generated word that contains a
# UUID or MAC address is not a word that contains only the user name.
_UUID_IN_TEXT = re.compile(
    r"(?<![0-9A-Fa-f-])[0-9A-Fa-f]{8}(?:-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}(?![0-9A-Fa-f-])"
)
_MAC_IN_TEXT = re.compile(
    r"(?<![0-9A-Fa-f:-])[0-9A-Fa-f]{2}([:-])[0-9A-Fa-f]{2}(?:\1[0-9A-Fa-f]{2}){4}(?![0-9A-Fa-f:-])"
)

_UUID_TEXT = st.text(alphabet=_HEX, min_size=32, max_size=32).map(
    lambda d: "-".join((d[:8], d[8:12], d[12:16], d[16:20], d[20:]))
)
_MAC_TEXT = st.builds(
    lambda sep, pairs: sep.join(pairs),
    st.sampled_from([":", "-"]),
    st.lists(st.text(alphabet=_HEX, min_size=2, max_size=2), min_size=6, max_size=6),
)

# Text before a device ID. Each ends in a boundary character or is empty.
_DEVICE_PREFIXES = [
    "", " ", "\t", "\"", "'", "=",
    "printer-device-id (textWithoutLanguage) = ",
    "  printer-device-id (textWithoutLanguage) = ",
]
_DEVICE_KEY_NAMES = [("MFG", "MANUFACTURER"), ("MDL", "MODEL"), ("CMD", "COMMAND SET")]

# Text around a dotted quad: plain text, version strings and IPP attributes
# that are not listed and whose names do not contain ssid, serial or uuid.
_QUAD_LEFT = [
    "", " ", "\t", "(", "firmware ", "Ver.", "version=", "CODE=",
    "@PJL INFO STATUS ",
    "  printer-firmware-string-version (textWithoutLanguage) = ",
    "    printer-firmware-version (octetString) = ",
]
# Text after a kept item. None of these characters is touched by any rule.
_SAFE_RIGHT = ["", " ", ";", ",", ")", "\x0c"]
# Text before a word. None of these is a letter, digit, "_", "." or "-".
_WORD_LEFT = ["", " ", "\t", "(", "\"", "'", ";", "="]
_WORD_AFFIX = st.text(alphabet=_LOWER + "ABCXYZ" + _DIGITS + "_.-", max_size=5)


@dataclass
class _KeepDoc:
    lines: list        # line texts, without line endings
    endings: list      # one ending per line
    address: str
    user: str
    home: str
    ipp: bool
    checks: list       # (line index, kind, text the line must still end with)

    def text(self) -> str:
        return "".join(line + ending for line, ending in zip(self.lines, self.endings))


@st.composite
def _device_value(draw, user: str, home: str) -> str:
    """A device ID value. It has no ";" and no line break, because either
    one ends the value. A home path with ";" is therefore not inserted."""
    kinds = ["text", "user", "quad", "uuid", "mac", "serial", "uri"]
    if ";" not in home:
        kinds.append("home")
    parts = []
    for kind in draw(st.lists(st.sampled_from(kinds), max_size=4)):
        if kind == "text":
            parts.append(draw(st.text(
                alphabet=_LOWER + "ABCXYZ" + _HEX + " .-_,:/()=\"'", max_size=8)))
        elif kind == "user":
            parts.append(_random_case(draw, user))
        elif kind == "home":
            parts.append(home)
        elif kind == "quad":
            parts.append(draw(_IPV4))
        elif kind == "uuid":
            parts.append(draw(_UUID_TEXT))
        elif kind == "mac":
            parts.append(draw(_MAC_TEXT))
        elif kind == "serial":
            parts.append(draw(st.sampled_from(["SN=Q1", "sn:'Q 2", "SERN=\"Q3\""])))
        else:
            parts.append("ipp://" + draw(_IPV4) + "/ipp/print")
        parts.append(draw(st.sampled_from(["", " ", ".", ",", "-"])))
    return "".join(parts)


@st.composite
def _kept_device_line(draw, doc):
    entries = []
    for names in draw(st.permutations(_DEVICE_KEY_NAMES)):
        key = _random_case(draw, draw(st.sampled_from(names)))
        value = draw(_device_value(doc.user, doc.home).filter(
            lambda v: v != doc.address))
        entries.append(key + ":" + value)
    kept = ";".join(entries) + draw(st.sampled_from(["", ";"]))
    return draw(st.sampled_from(_DEVICE_PREFIXES)) + kept, "device ID values", kept


@st.composite
def _kept_quad_line(draw, doc):
    quad = draw(_IPV4.filter(lambda q: q != doc.address))
    kept = quad + draw(st.sampled_from(_SAFE_RIGHT))
    return draw(st.sampled_from(_QUAD_LEFT)) + kept, "dotted quad", kept


@st.composite
def _user_word(draw, user: str) -> str:
    prefix, suffix = draw(st.tuples(_WORD_AFFIX, _WORD_AFFIX).filter(
        lambda pair: pair[0] or pair[1]))
    return prefix + _random_case(draw, user) + suffix


@st.composite
def _kept_word_line(draw, doc):
    # A word equal to the address, or one that holds a UUID or MAC address,
    # is an Identifying_Value under rules 6, 3 and 4.
    word = draw(_user_word(doc.user).filter(
        lambda w: w.lower() != doc.address.lower()
        and not _UUID_IN_TEXT.search(w) and not _MAC_IN_TEXT.search(w)))
    kept = word + draw(st.sampled_from(_SAFE_RIGHT))
    return draw(st.sampled_from(_WORD_LEFT)) + kept, "longer word", kept


_KEPT_ITEMS = (_kept_device_line, _kept_quad_line, _kept_word_line)


@st.composite
def _keep_documents(draw):
    base = draw(_documents())
    rows = [(line, ending, None) for line, ending in zip(base.lines, base.endings)]
    for item in draw(st.lists(st.sampled_from(_KEPT_ITEMS), min_size=1, max_size=4)):
        line, kind, kept = draw(item(base))
        # Never after the last line, whose ending may be empty.
        position = draw(st.integers(min_value=0, max_value=len(rows) - 1))
        rows.insert(position, (line, draw(st.sampled_from(["\n", "\r\n"])), (kind, kept)))
    checks = [(index, row[2][0], row[2][1])
              for index, row in enumerate(rows) if row[2] is not None]
    return _KeepDoc(lines=[row[0] for row in rows], endings=[row[1] for row in rows],
                    address=base.address, user=base.user, home=base.home,
                    ipp=base.ipp, checks=checks)


class RedactionKeepsWhatItMustKeepPropertyTest(unittest.TestCase):
    # Feature: fake-printer, Property 11: Redaction keeps what it must keep
    # Validates: Requirements 2.2
    @settings(max_examples=200, deadline=None)
    @given(doc=_keep_documents())
    # Values with the user name, the home path, digits, dots and hexadecimal.
    @example(doc=_KeepDoc(
        lines=["MFG:synthuser;MDL:/Users/synthuser 192.0.2.10 SN=Q1;CMD:PJL,PCL;"],
        endings=[""], address="198.51.100.7", user="synthuser",
        home="/Users/synthuser", ipp=False,
        checks=[(0, "device ID values",
                 "MFG:synthuser;MDL:/Users/synthuser 192.0.2.10 SN=Q1;CMD:PJL,PCL;")],
    ))
    # A home path in a value that ends in the boundary character of a
    # nested key: the rule 0a trim must not apply inside a value.
    @example(doc=_KeepDoc(
        lines=["MFG:/Users/synthuser MDL:x;MDL:M1;CMD:PJL"], endings=[""],
        address="203.0.113.5", user="synthuser", home="/Users/synthuser ", ipp=False,
        checks=[(0, "device ID values", "MFG:/Users/synthuser MDL:x;MDL:M1;CMD:PJL")],
    ))
    # A user name equal to a key, in a printer-device-id IPP line.
    @example(doc=_KeepDoc(
        lines=["  printer-device-id (textWithoutLanguage) = "
               "MFG:Synth;MDL:mdl 01:23:45:67:89:ab;CMD:mdl"],
        endings=[""], address="synth-host.example", user="mdl", home="/Users/mdl",
        ipp=True,
        checks=[(0, "device ID values", "MFG:Synth;MDL:mdl 01:23:45:67:89:ab;CMD:mdl")],
    ))
    # Dotted quads near the address, and words that contain the user name.
    @example(doc=_KeepDoc(
        lines=["firmware 192.0.2.7", "Ver.203.0.113.9;", "synthuser2",
               "(my.synthuser)", "SynthUser-test"],
        endings=["\n", "\r\n", "\n", "\n", ""], address="192.0.2.70",
        user="synthuser", home="/Users/synthuser", ipp=True,
        checks=[(0, "dotted quad", "192.0.2.7"), (1, "dotted quad", "203.0.113.9;"),
                (2, "longer word", "synthuser2"), (3, "longer word", "my.synthuser)"),
                (4, "longer word", "SynthUser-test")],
    ))
    def test_keeps_device_id_values_dotted_quads_and_longer_words(self, doc):
        text = doc.text()
        result, _removals = redact(text, doc.address, doc.user, doc.home,
                                   "synthetic reply", doc.ipp)

        # No rule removes or adds a line feed, so lines keep their index.
        text_lines = text.split("\n")
        result_lines = result.split("\n")
        self.assertEqual(len(result_lines), len(text_lines))

        for index, kind, kept in doc.checks:
            line = result_lines[index]
            if line.endswith("\r"):
                line = line[:-1]
            self.assertTrue(line.endswith(kept),
                            f"{kind} {kept!r} changed: {text_lines[index]!r} "
                            f"became {line!r}")


# Example tests. Expected texts and removals follow the rules in design.md.
# All values are synthetic.
_USER = "synthuser"
_HOME = "/Users/synthuser"
_ADDRESS = "192.0.2.10"
_WHERE = "synthetic reply"


class RedactRuleExampleTest(unittest.TestCase):
    """One example per rule of design.md."""

    def check(self, text, expected, removed, address=_ADDRESS, user=_USER,
              home=_HOME, ipp=False):
        result, removals = redact(text, address, user, home, _WHERE, ipp)
        self.assertEqual(result, expected)
        self.assertEqual(removals, [Removal(value=value, where=_WHERE)
                                    for value in removed])

    def test_rule_0a_home_path(self):
        self.check("path=/Users/synthuser/cache", "path=<removed>/cache",
                   ["/Users/synthuser"])

    def test_rule_1_listed_ipp_attribute_value(self):
        self.check("  printer-location (textWithoutLanguage) = Room 5\n",
                   "  printer-location (textWithoutLanguage) = <removed>\n",
                   ["Room 5"], ipp=True)

    def test_rule_1_replaces_value_that_contains_a_device_id_key(self):
        self.check("  printer-location (textWithoutLanguage) = Room 4; Model: old one\n",
                   "  printer-location (textWithoutLanguage) = <removed>\n",
                   ["Room 4; Model: old one"], ipp=True)

    def test_rule_1_attribute_name_containing_ssid(self):
        self.check("  wifi-SSID (nameWithoutLanguage) = synth-net\n",
                   "  wifi-SSID (nameWithoutLanguage) = <removed>\n",
                   ["synth-net"], ipp=True)

    def test_rule_1_leaves_an_empty_value_empty(self):
        # An empty value has nothing to remove. The line form, with nothing
        # after "= ", is the one in fakeprinter/profiles/ippeveprinter.json.
        text = "        printer-location (textWithoutLanguage) = \n"
        self.check(text, text, [], ipp=True)

    def test_rule_1_does_not_apply_outside_ipp_output(self):
        text = "  printer-location (textWithoutLanguage) = Room 5\n"
        self.check(text, text, [], ipp=False)

    def test_rule_2_uri_host(self):
        self.check("see http://synth-host.example:8080/status",
                   "see http://<removed>:8080/status", ["synth-host.example"])

    def test_rule_2_ipv6_uri_host(self):
        self.check("ipp://[2001:db8::5]:631/ipp/print",
                   "ipp://<removed>:631/ipp/print", ["[2001:db8::5]"])

    def test_rule_3_uuid(self):
        self.check("id 01234567-89ab-cdef-0123-456789ABCDEF end",
                   "id <removed> end", ["01234567-89ab-cdef-0123-456789ABCDEF"])

    def test_rule_4_mac_address(self):
        self.check("mac 00:1b:2c:3d:4e:5f;", "mac <removed>;",
                   ["00:1b:2c:3d:4e:5f"])

    def test_rule_5_unquoted_serial(self):
        self.check("SERN=Q123;", "SERN=<removed>;", ["Q123"])

    def test_rule_5_quoted_serial_runs_to_matching_quote(self):
        self.check('SERIAL-NUMBER="Q 9";', 'SERIAL-NUMBER="<removed>";', ["Q 9"])

    def test_rule_6_given_address(self):
        self.check("connected to 192.0.2.10 ok", "connected to <removed> ok",
                   ["192.0.2.10"])

    def test_rule_6_given_hostname_any_case(self):
        self.check("host SYNTH-HOST.EXAMPLE up", "host <removed> up",
                   ["SYNTH-HOST.EXAMPLE"], address="synth-host.example")

    def test_rule_0b_user_name_whole_token_only(self):
        self.check("owner synthuser; synthuser2", "owner <removed>; synthuser2",
                   ["synthuser"])


class RedactEdgeCaseExampleTest(unittest.TestCase):
    """Edge cases named in the task and decisions recorded in design.md."""

    def test_user_name_equal_to_placeholder_word(self):
        result, removals = redact("<removed> removed", _ADDRESS, "removed",
                                  "/Users/removed", _WHERE, False)
        self.assertEqual(result, "<removed> <removed>")
        self.assertEqual(removals, [Removal(value="removed", where=_WHERE)])

    def test_empty_user_and_root_home_change_nothing(self):
        text = "/ synthuser /Users/synthuser"
        result, removals = redact(text, _ADDRESS, "", "/", _WHERE, False)
        self.assertEqual(result, text)
        self.assertEqual(removals, [])

    def test_dotted_quad_in_version_string_stays(self):
        text = "firmware Ver.192.0.2.7 build 1.20.3.4"
        result, removals = redact(text, "192.0.2.70", _USER, _HOME, _WHERE, True)
        self.assertEqual(result, text)
        self.assertEqual(removals, [])

    def test_user_equal_to_device_id_key_leaves_device_id(self):
        text = "MFG:Brother;MDL:DCP-1610W;"
        result, removals = redact(text, _ADDRESS, "MFG", "/Users/MFG", _WHERE, False)
        self.assertEqual(result, text)
        self.assertEqual(removals, [])

    def test_rule_0a_trim_before_protected_key(self):
        result, removals = redact("/Users/synthuser;MFG:synthuser", _ADDRESS,
                                  _USER, "/Users/synthuser;", _WHERE, False)
        self.assertEqual(result, "<removed>;MFG:synthuser")
        self.assertEqual(removals, [Removal(value="/Users/synthuser", where=_WHERE)])

    def test_rule_order_user_equal_to_serial_key(self):
        result, removals = redact("SN:Q123", _ADDRESS, "sn", "/Users/sn",
                                  _WHERE, False)
        self.assertEqual(result, "<removed>:<removed>")
        self.assertEqual(removals, [Removal(value="Q123", where=_WHERE),
                                    Removal(value="SN", where=_WHERE)])

    def test_rule_order_user_equal_to_uri_scheme(self):
        result, removals = redact("ipp://192.0.2.5/ipp/print", "198.51.100.7",
                                  "ipp", "/Users/ipp", _WHERE, False)
        self.assertEqual(result, "<removed>://<removed>/<removed>/print")
        self.assertEqual(removals, [Removal(value="192.0.2.5", where=_WHERE),
                                    Removal(value="ipp", where=_WHERE),
                                    Removal(value="ipp", where=_WHERE)])

    def test_rule_order_user_equal_to_ipp_attribute_name(self):
        result, removals = redact("  ssid (nameWithoutLanguage) = synth-net",
                                  "198.51.100.7", "ssid", "/Users/ssid",
                                  _WHERE, True)
        self.assertEqual(result, "  <removed> (nameWithoutLanguage) = <removed>")
        self.assertEqual(removals, [Removal(value="synth-net", where=_WHERE),
                                    Removal(value="ssid", where=_WHERE)])

    def test_uri_after_device_id_value_that_looks_like_a_uri(self):
        # "MFG://0;ipp" looks like a URI whose host "0;ipp" overlaps the
        # protected MFG entry. Skipping it must not use up "ipp://".
        result, removals = redact("MFG://0;ipp://192.0.2.0", "a.example", "a",
                                  "/Users/a", _WHERE, False)
        self.assertEqual(result, "MFG://0;ipp://<removed>")
        self.assertEqual(removals, [Removal(value="192.0.2.0", where=_WHERE)])

    def test_home_path_in_uri_userinfo(self):
        # Rule 0a skips "/f" at the second "/" of "ipp://". Rule 2 replaces
        # the userinfo, "@" and host as one placeholder.
        result, removals = redact("ipp://f@192.0.2.0:631", "192.0.2.0", "f",
                                  "/f", _WHERE, False)
        self.assertEqual(result, "ipp://<removed>:631")
        self.assertEqual(removals, [Removal(value="f@192.0.2.0", where=_WHERE)])

    def test_uri_userinfo_that_starts_with_home_path(self):
        result, removals = redact("ipp://fred@192.0.2.0/ipp/print",
                                  "192.0.2.0", "a", "/f", _WHERE, False)
        self.assertEqual(result, "ipp://<removed>/ipp/print")
        self.assertEqual(removals,
                         [Removal(value="fred@192.0.2.0", where=_WHERE)])

    def test_uri_userinfo_with_password(self):
        result, removals = redact("ipp://user:secret@printer.example:631/ipp",
                                  "192.0.2.9", "a", "/Users/a", _WHERE, False)
        self.assertEqual(result, "ipp://<removed>:631/ipp")
        self.assertEqual(
            removals,
            [Removal(value="user:secret@printer.example", where=_WHERE)])

    def test_uri_userinfo_up_to_a_device_id_entry(self):
        # The protected ";MFG:x@192.0.2.0" starts inside the rule 2 match,
        # so the match ends before it.
        result, removals = redact("ipp://a;MFG:x@192.0.2.0", "198.51.100.1",
                                  "b", "/a", _WHERE, False)
        self.assertEqual(result, "ipp://<removed>;MFG:x@192.0.2.0")
        self.assertEqual(removals, [Removal(value="a", where=_WHERE)])


_FAILURE_REASON = ("could not reach ipp://192.0.2.10/ipp/print using "
                   "/Users/synthuser/fakeprinter/get-printer-attributes.test")
_FAILURE_REASON_REDACTED = ("could not reach ipp://<removed>/ipp/print using "
                            "<removed>/fakeprinter/get-printer-attributes.test")


def _full_profile() -> Profile:
    return Profile(
        model="Synth-1 at 192.0.2.10",
        captured="2026-01-01",
        failures=[Failure(part="ipp", query="/ipp/print 2.0", reason=_FAILURE_REASON),
                  Failure(part="pjl", query=None, reason="connection refused")],
        ipp_version="1.1",
        ipp_path="/ipp/print",
        ipp_layout_recognised=True,
        ipp_attempts=[
            IppAttempt(version="2.0", path="/ipp/print", exit_status=1, stored=False),
            IppAttempt(version="1.1", path="/ipp/print", exit_status=0, stored=True),
        ],
        ipp_output=(b"  printer-uuid (uri) = "
                    b"urn:uuid:01234567-89ab-cdef-0123-456789abcdef\n"),
        pjl_id=b"@PJL INFO ID\r\nSN:Q1\r\n\x0c",
        pjl_status=[b"CODE=10001\r\nhost 192.0.2.10\r\n", b"owner synthuser\r\n"],
        pjl_pagecount=b"PAGECOUNT=42 mac 00:1b:2c:3d:4e:5f\r\n\x0c",
    )


class RedactProfileExampleTest(unittest.TestCase):

    def test_redacts_every_part_with_where_labels(self):
        profile = _full_profile()
        before = copy.deepcopy(profile)

        result, removals = redact_profile(profile, _ADDRESS, _USER, _HOME)

        self.assertEqual(result, Profile(
            model="Synth-1 at <removed>",
            captured="2026-01-01",
            failures=[Failure(part="ipp", query="/ipp/print 2.0",
                              reason=_FAILURE_REASON_REDACTED),
                      Failure(part="pjl", query=None, reason="connection refused")],
            ipp_version="1.1",
            ipp_path="/ipp/print",
            ipp_layout_recognised=True,
            ipp_attempts=[
                IppAttempt(version="2.0", path="/ipp/print", exit_status=1, stored=False),
                IppAttempt(version="1.1", path="/ipp/print", exit_status=0, stored=True),
            ],
            ipp_output=b"  printer-uuid (uri) = <removed>\n",
            pjl_id=b"@PJL INFO ID\r\nSN:<removed>\r\n\x0c",
            pjl_status=[b"CODE=10001\r\nhost <removed>\r\n",
                        b"owner <removed>\r\n"],
            pjl_pagecount=b"PAGECOUNT=42 mac <removed>\r\n\x0c",
        ))
        self.assertEqual(removals, [
            Removal("urn:uuid:01234567-89ab-cdef-0123-456789abcdef", "IPP output"),
            Removal("Q1", "PJL INFO ID reply"),
            Removal("192.0.2.10", "PJL INFO STATUS reply 1"),
            Removal("synthuser", "PJL INFO STATUS reply 2"),
            Removal("00:1b:2c:3d:4e:5f", "PJL INFO PAGECOUNT reply"),
            Removal("192.0.2.10", "metadata"),
            Removal("/Users/synthuser", "metadata"),
            Removal("192.0.2.10", "metadata"),
        ])
        self.assertEqual(profile, before)

    def test_ipp_path_and_attempt_paths_are_kept(self):
        # The address and the user name appear in the profile, so redaction
        # has work to do. The IPP path fields must still come out unchanged.
        profile = Profile(
            model="Synth-1 at 192.0.2.10", captured="2026-01-01",
            failures=[Failure(part="ipp", query="/ipp/print 2.0", reason=_FAILURE_REASON),
                      Failure(part="ipp", query="/ipp/print 1.1", reason=_FAILURE_REASON),
                      Failure(part="ipp", query="/ipp 2.0", reason=_FAILURE_REASON)],
            ipp_version="1.1", ipp_path="/ipp", ipp_layout_recognised=True,
            ipp_attempts=[
                IppAttempt(version="2.0", path="/ipp/print", exit_status=1, stored=False),
                IppAttempt(version="1.1", path="/ipp/print", exit_status=1, stored=False),
                IppAttempt(version="2.0", path="/ipp", exit_status=None, stored=False),
                IppAttempt(version="1.1", path="/ipp", exit_status=0, stored=True),
            ],
            ipp_output=b"  printer-uri-supported (uri) = ipp://192.0.2.10:631/ipp\n",
            pjl_id=None, pjl_status=[], pjl_pagecount=None,
        )
        before = copy.deepcopy(profile)
        result, removals = redact_profile(profile, _ADDRESS, _USER, _HOME)

        self.assertNotEqual(removals, [])
        self.assertEqual(result.ipp_path, "/ipp")
        self.assertEqual(result.ipp_version, "1.1")
        self.assertEqual(result.ipp_attempts, before.ipp_attempts)
        self.assertEqual([a.path for a in result.ipp_attempts],
                         ["/ipp/print", "/ipp/print", "/ipp", "/ipp"])
        self.assertEqual([f.query for f in result.failures],
                         ["/ipp/print 2.0", "/ipp/print 1.1", "/ipp 2.0"])
        self.assertEqual(result.ipp_output,
                         b"  printer-uri-supported (uri) = <removed>\n")
        self.assertEqual(profile, before)

    def test_failure_reasons_are_redacted(self):
        profile = Profile(
            model=None, captured="2026-01-01",
            failures=[Failure(part="ipp", query="/ipp/print 1.1", reason=_FAILURE_REASON)],
            ipp_version=None, ipp_path=None, ipp_layout_recognised=None, ipp_attempts=[],
            ipp_output=None, pjl_id=b"synthetic-id-reply", pjl_status=[],
            pjl_pagecount=None,
        )
        result, removals = redact_profile(profile, _ADDRESS, _USER, _HOME)
        self.assertEqual(result.failures, [
            Failure(part="ipp", query="/ipp/print 1.1", reason=_FAILURE_REASON_REDACTED)])
        self.assertEqual(removals, [Removal("/Users/synthuser", "metadata"),
                                    Removal("192.0.2.10", "metadata")])

    def test_none_fields_stay_none(self):
        profile = Profile(
            model=None, captured="2026-01-01", failures=[],
            ipp_version=None, ipp_path=None, ipp_layout_recognised=None, ipp_attempts=[],
            ipp_output=None, pjl_id=None, pjl_status=[], pjl_pagecount=None,
        )
        before = copy.deepcopy(profile)
        result, removals = redact_profile(profile, _ADDRESS, _USER, _HOME)
        self.assertEqual(result, before)
        self.assertIsNone(result.model)
        self.assertIsNone(result.ipp_output)
        self.assertIsNone(result.pjl_id)
        self.assertIsNone(result.pjl_pagecount)
        self.assertEqual(removals, [])
        self.assertEqual(profile, before)


if __name__ == "__main__":
    unittest.main()
