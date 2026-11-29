from __future__ import annotations

# Removal of Identifying_Values from captured replies.
#
# All work is on latin-1 text: each byte of a reply is one character. Every
# removed value is replaced with PLACEHOLDER.
#
# Protected spans are never changed, except by rule 1 (see below):
# - the IEEE 1284 device ID keys MFG, MANUFACTURER, MDL, MODEL, CMD and
#   COMMAND SET, each together with the one boundary character before it
#   (none at the start of the text), its ":" and its value, marked once
#   before any rule runs;
# - every placeholder in the text. A match may contain a whole placeholder,
#   but it may not start or end inside one.
#
# A match that overlaps a protected span is skipped, with three exceptions:
# a home path match (rule 0a) whose last character is the boundary character
# of a protected span is shortened by that character; a rule 2 match ends
# before the first protected span that starts inside it; and rule 1 ignores
# protected spans. The value of a listed IPP attribute is free text set by
# the owner, not a device ID, so rule 1 replaces it whole. Every protected
# span that a rule 1 replacement overlaps is dropped.
#
# Rule 0a skips a match that starts at the second "/" of "<scheme>://".
# Rule 2 replaces the userinfo, its "@" and the host there as one
# placeholder, so a home path or user name in the userinfo goes with it.
#
# The rules run in this order: 0a home path, 1 IPP attribute values (IPP
# output only), 2 URI hosts, 3 UUIDs, 4 MAC addresses, 5 keyed serial
# numbers, 6 the given address, 0b user name. Rule 0b runs last, so a user
# name equal to a serial key, a URI scheme or an IPP attribute name cannot
# stop rules 1 to 6 from matching. All rules run again until a pass changes
# nothing.

import dataclasses
import re
from dataclasses import dataclass
from typing import Callable, Match, Optional, Pattern, Tuple

from fakeprinter.profile import Failure, Profile, bytes_to_text, text_to_bytes

PLACEHOLDER = "<removed>"


@dataclass(frozen=True)
class Removal:
    value: str     # the removed text, as latin-1 text
    where: str     # e.g. "IPP output", "PJL INFO STATUS reply 2", "metadata"


# Device ID keys whose values stay unchanged (requirement 2.2), except
# inside the value of a listed IPP attribute, which rule 1 replaces. The key
# follows the start of the text or a boundary character (";", "=", a quote
# or whitespace), and is followed by ":". The value runs to the next ";" or
# line end. The protected span is the boundary character, the key, the ":"
# and the value, so no rule can change the key or the character it must
# follow, and a second call finds every key again.
_BOUNDARY = re.compile(r"""[;="'\s]""")
_PROTECTED_KEY = re.compile(
    r"(?P<p>(?:^|" + _BOUNDARY.pattern + r")"
    r"(?:MFG|MANUFACTURER|MDL|MODEL|CMD|COMMAND SET):"
    r"[^;\r\n]*)",
    re.IGNORECASE,
)

_PLACEHOLDER_RE = re.compile(re.escape(PLACEHOLDER))

# Rule 1: attribute lines of `ipptool -tv`, "<spaces><name> (<type>) = <value>".
# The value is the rest of the line, without the line ending.
_IPP_LINE = re.compile(
    r"^ *(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*) \([^()\r\n]+\) = "
    r"(?P<v>[^\n]*[^\r\n])(?=\r?(?:\n|\Z))",
    re.MULTILINE,
)

# Proposed attribute lists. They are not a claim about what any printer returns.
IPP_IDENTIFYING_ATTRIBUTES = frozenset((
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
))

IPP_ADDRESS_ATTRIBUTES = frozenset((
    "printer-uri-supported",
    "printer-more-info",
    "printer-icons",
    "printer-supply-info-uri",
    "printer-strings-uri",
    "printer-xri-supported",
))

_IPP_NAME_PARTS = ("ssid", "serial", "uuid")

# A URI scheme, shared by rule 0a and rule 2.
_SCHEME = r"[A-Za-z][A-Za-z0-9+.\-]*"

# Rule 0a: text that ends in "<scheme>:/". A home path match that starts
# right after it starts at the second "/" of "<scheme>://".
_SCHEME_SLASH_END = re.compile(_SCHEME + r":/\Z")

# Rule 2: the userinfo with its "@", when present, and the host of
# "<scheme>://[userinfo@]<host>[:port]", replaced together. The userinfo can
# hold a user name or a password.
_URI_HOST = re.compile(
    _SCHEME + r"://"
    r"(?P<v>(?:[^/\s@?#\[\]]*@)?"
    r"(?:\[[^\]\s/]*\]|[^/:\[\]@?#\s]+))"
)

# Rule 3: 8-4-4-4-12 hexadecimal digits.
_UUID = re.compile(
    r"(?<![0-9A-Fa-f-])"
    r"[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}"
    r"(?![0-9A-Fa-f-])"
)

# Rule 4: six pairs of hexadecimal digits, all separated by ":" or all by "-".
_MAC = re.compile(
    r"(?<![0-9A-Fa-f:-])"
    r"[0-9A-Fa-f]{2}(?P<sep>[:-])[0-9A-Fa-f]{2}(?:(?P=sep)[0-9A-Fa-f]{2}){4}"
    r"(?![0-9A-Fa-f:-])"
)

# Rule 5: the value after a serial number key, optionally quoted. The key
# list is a proposal.
# - Quoted value: runs to the next quote of the same character, which may be
#   preceded by ";", whitespace or the other quote character. With no closing
#   quote on the line, it runs to the line end. The quotes stay.
# - Unquoted value: runs to a quote, ";", whitespace or line end.
_SERIAL = re.compile(
    r"(?:SERIAL-NUMBER|SERIAL_NUMBER|SERIALNUMBER|SERN|SN)[:=]"
    r"""(?:(?P<q>["'])|(?!["']))"""
    r"""(?P<v>(?(q)[^\r\n]*?|[^"';\s]+))"""
    r"(?(q)(?:(?P=q)|(?=[\r\n]|\Z)))",
    re.IGNORECASE,
)


def _protected_spans(text: str) -> list[tuple[int, int]]:
    spans = []
    for match in _PROTECTED_KEY.finditer(text):
        spans.append(match.span("p"))
    return spans


def _trim_end(text: str, start: int, end: int,
              spans: list[tuple[int, int]]) -> int:
    """Rule 0a only. If the match ends on the boundary character of a
    protected span, return the end without that character."""
    if end - start < 1:
        return end
    last = end - 1
    for span_start, _span_end in spans:
        if span_start == last and _BOUNDARY.fullmatch(text[last]):
            return last
    return end


def _acceptable(text: str, start: int, end: int,
                spans: list[tuple[int, int]],
                ignore_spans: bool = False) -> bool:
    if start >= end:
        return False
    if text[start:end] == PLACEHOLDER:
        return False
    if not ignore_spans:
        for span_start, span_end in spans:
            if start < span_end and span_start < end:
                return False
    for placeholder in _PLACEHOLDER_RE.finditer(text):
        p_start, p_end = placeholder.span()
        if p_start < start < p_end or p_start < end < p_end:
            return False
    return True


def _end_before_span(start: int, end: int,
                     spans: list[tuple[int, int]]) -> int:
    """Rule 2 only. Return the end moved back to the start of the first
    protected span that starts inside the match, if there is one."""
    for span_start, _span_end in spans:
        if start < span_start < end:
            end = span_start
    return end


def _not_after_scheme(match: re.Match) -> bool:
    """Rule 0a only. False for a match that starts at the second "/" of
    "<scheme>://". Rule 2 replaces the userinfo and host there; replacing the
    home path would break "://" and stop rule 2."""
    return _SCHEME_SLASH_END.search(match.string, 0, match.start()) is None


def _uri_host_matches(text: str, spans: list[tuple[int, int]]):
    """Rule 2 only. Yield the matches finditer would yield, except after a
    match whose userinfo and host overlap a protected span: the search then
    goes on at the end of the first such span, if that is before the end of
    the match. In "MFG://0;ipp://192.0.2.0" the host "0;ipp" overlaps
    "MFG://0", and the search goes on at ";ipp://192.0.2.0" instead of after
    "ipp"."""
    position = 0
    while True:
        match = _URI_HOST.search(text, position)
        if match is None:
            return
        yield match
        position = match.end()
        start, end = match.span("v")
        for span_start, span_end in spans:
            if start < span_end and span_start < end:
                position = min(span_end, position)
                break


def _apply(text: str, spans: list[tuple[int, int]], pattern: re.Pattern,
           where: str, removals: list[Removal],
           accept: Callable[[re.Match], bool] | None = None,
           trim: bool = False,
           ignore_spans: bool = False,
           ) -> tuple[str, list[tuple[int, int]], bool]:
    """Apply one rule. Return the new text, the moved protected spans, and
    whether anything changed. With ignore_spans (rule 1 only), a match may
    overlap protected spans, and every span a replacement overlaps is
    dropped."""
    chosen = []
    if pattern is _URI_HOST:
        matches = _uri_host_matches(text, spans)
    else:
        matches = pattern.finditer(text)
    for match in matches:
        if accept is not None and not accept(match):
            continue
        if "v" in pattern.groupindex:
            start, end = match.span("v")
        else:
            start, end = match.span()
        if trim:
            end = _trim_end(text, start, end, spans)
        if pattern is _URI_HOST:
            end = _end_before_span(start, end, spans)
        if _acceptable(text, start, end, spans, ignore_spans):
            chosen.append((start, end))
    if not chosen:
        return text, spans, False

    parts = []
    position = 0
    for start, end in chosen:
        parts.append(text[position:start])
        parts.append(PLACEHOLDER)
        removals.append(Removal(value=text[start:end], where=where))
        position = end
    parts.append(text[position:])

    moved = []
    for span_start, span_end in spans:
        if any(start < span_end and span_start < end for start, end in chosen):
            # Only possible with ignore_spans: the span lost its key or value.
            continue
        shift = sum(len(PLACEHOLDER) - (end - start)
                    for start, end in chosen if end <= span_start)
        moved.append((span_start + shift, span_end + shift))
    return "".join(parts), moved, True


def _ipp_name_matches(match: re.Match) -> bool:
    name = match.group("name")
    if name in IPP_IDENTIFYING_ATTRIBUTES or name in IPP_ADDRESS_ATTRIBUTES:
        return True
    lowered = name.lower()
    return any(part in lowered for part in _IPP_NAME_PARTS)


_Rule = Tuple[Pattern, Optional[Callable[[Match], bool]], bool, bool]


def _rules(address: str, user: str, home: str, ipp: bool) -> list[_Rule]:
    """Each rule is (pattern, accept, trim, ignore_spans). Only rule 0a
    trims. Only rule 1 ignores protected spans."""
    rules: list[_Rule] = []
    # 0a. The home directory path, matched exactly. Skipped for "" and "/".
    # A match at the second "/" of "<scheme>://" is left to rule 2.
    if home not in ("", "/"):
        rules.append((re.compile(re.escape(home)), _not_after_scheme, True,
                      False))
    # 1. Values of listed IPP attributes. IPP output only.
    if ipp:
        rules.append((_IPP_LINE, _ipp_name_matches, False, True))
    # 2 to 5.
    rules.append((_URI_HOST, None, False, False))
    rules.append((_UUID, None, False, False))
    rules.append((_MAC, None, False, False))
    rules.append((_SERIAL, None, False, False))
    # 6. The given address, any case, not part of a longer name or address.
    # Skipped for "", because an empty pattern would match everywhere.
    if address != "":
        rules.append((re.compile(
            r"(?<![\w.\-:])" + re.escape(address) + r"(?![\w.\-:])",
            re.IGNORECASE), None, False, False))
    # 0b. The user name as a whole token, any case. Skipped for "". Runs
    # after rules 1 to 6, so it cannot replace a key or scheme they need.
    if user != "":
        rules.append((re.compile(
            r"(?<![\w.\-])" + re.escape(user) + r"(?![\w.\-])",
            re.IGNORECASE), None, False, False))
    return rules


def redact(text: str, address: str, user: str, home: str, where: str,
           ipp: bool) -> tuple[str, list[Removal]]:
    """Replace every Identifying_Value in text with PLACEHOLDER.

    Return the new text and one Removal per replaced value, in the order the
    replacements were made.
    """
    removals: list[Removal] = []
    spans = _protected_spans(text)
    rules = _rules(address, user, home, ipp)
    changed = True
    while changed:
        changed = False
        for pattern, accept, trim, ignore_spans in rules:
            text, spans, rule_changed = _apply(
                text, spans, pattern, where, removals, accept, trim,
                ignore_spans)
            changed = changed or rule_changed
    return text, removals


def _redact_reply(data: bytes | None, address: str, user: str, home: str,
                  where: str, ipp: bool,
                  removals: list[Removal]) -> bytes | None:
    """Redact one stored reply as latin-1 text. None stays None."""
    if data is None:
        return None
    text, found = redact(bytes_to_text(data), address, user, home, where, ipp)
    removals.extend(found)
    # PLACEHOLDER is ASCII and the rest of the text came from latin-1, so
    # this cannot raise.
    return text_to_bytes(text, where)


def _redact_text(text: str | None, address: str, user: str, home: str,
                 removals: list[Removal]) -> str | None:
    """Redact one metadata string. None stays None."""
    if text is None:
        return None
    result, found = redact(text, address, user, home, "metadata", False)
    removals.extend(found)
    return result


def redact_profile(profile: Profile, address: str, user: str,
                   home: str) -> tuple[Profile, list[Removal]]:
    """Return a redacted copy of profile and every removal made.

    Redacts the IPP output (with rule 1), each PJL reply, the model and
    every failure reason. The input Profile is not changed. Removals are in
    this order: IPP output, INFO ID, each INFO STATUS reply, INFO
    PAGECOUNT, model, failure reasons.
    """
    removals: list[Removal] = []
    ipp_output = _redact_reply(profile.ipp_output, address, user, home,
                               "IPP output", True, removals)
    pjl_id = _redact_reply(profile.pjl_id, address, user, home,
                           "PJL INFO ID reply", False, removals)
    pjl_status = [
        _redact_reply(reply, address, user, home,
                      f"PJL INFO STATUS reply {index}", False, removals)
        for index, reply in enumerate(profile.pjl_status, start=1)
    ]
    pjl_pagecount = _redact_reply(profile.pjl_pagecount, address, user, home,
                                  "PJL INFO PAGECOUNT reply", False, removals)
    model = _redact_text(profile.model, address, user, home, removals)
    failures = [
        Failure(part=failure.part, query=failure.query,
                reason=_redact_text(failure.reason, address, user, home,
                                    removals))
        for failure in profile.failures
    ]
    redacted = dataclasses.replace(
        profile,
        model=model,
        failures=failures,
        ipp_attempts=[dataclasses.replace(attempt)
                      for attempt in profile.ipp_attempts],
        ipp_output=ipp_output,
        pjl_id=pjl_id,
        pjl_status=pjl_status,
        pjl_pagecount=pjl_pagecount,
    )
    return redacted, removals
