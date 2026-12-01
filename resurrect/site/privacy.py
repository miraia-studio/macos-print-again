"""The Private_Text check over the free-text fields of a driver's reports.

The patterns and their order are fixed in the website design, section
"Private_Text". They are heuristics. A stop names the file, the list and
position of the entry, the field and the kind, never the matched text.
"""

from __future__ import annotations

import re
from typing import Any, List, Optional, Pattern, Tuple

from resurrect.builder.errors import Stop

STEP = "reports"

_FLAGS = re.IGNORECASE

PATTERNS: List[Tuple[str, Pattern[str]]] = [
    ("home path", re.compile(r"(?:/Users/|/home/|~/)", _FLAGS)),
    ("IPv4 address", re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", _FLAGS)),
    # MAC before IPv6: the IPv6 pattern also matches aa:bb:cc:dd:ee:ff.
    ("MAC address", re.compile(r"\b[0-9a-f]{2}(?::[0-9a-f]{2}){5}\b", _FLAGS)),
    ("IPv6 address", re.compile(
        r"(?:\b[0-9a-f]{1,4}(?::[0-9a-f]{1,4}){2,7}\b|::[0-9a-f])", _FLAGS)),
    (".local host name", re.compile(
        r"\b[a-z0-9][a-z0-9-]*(?:\.[a-z0-9-]+)*\.local\b", _FLAGS)),
    ("email address", re.compile(r"\b[^@\s]+@[^@\s]+\.[a-z]{2,}\b", _FLAGS)),
    ("UUID", re.compile(
        r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b",
        _FLAGS)),
    ("serial number", re.compile(
        r"\b(?=[0-9a-z]*[a-z])(?=[0-9a-z]*[0-9])[0-9a-z]{10,}\b", _FLAGS)),
]

# The free-text fields of each list. Every other field is structured and has
# its own format rule in reports.py, so it is not read here.
_TEXT_FIELDS = {
    "print_reports": ("model_name", "job", "paper"),
    "vendor_notes": ("model_name", "sentence"),
    "driver_notes": ("sentence",),
}


# Kinds that start with a vowel sound take "an" in the stop text.
_AN_KINDS = frozenset(("IPv4 address", "IPv6 address", "email address"))


def article(kind: str) -> str:
    """Return "an" or "a" for ``kind``."""
    return "an" if kind in _AN_KINDS else "a"


def find_private(text: str) -> Optional[str]:
    """Return the kind of the first pattern that matches ``text``, or None."""
    for kind, pattern in PATTERNS:
        if pattern.search(text):
            return kind
    return None


def _texts(print_reports: Any, vendor_notes: Any, driver_notes: Any = None):
    """Yield (list name, position, field name, text) for each free-text field.

    An entry of ``removed_before`` or ``not_checked`` is named
    ``removed_before[<j>]`` or ``not_checked[<j>]``.
    """
    lists = {"print_reports": print_reports, "vendor_notes": vendor_notes,
             "driver_notes": driver_notes}
    for list_name in ("print_reports", "vendor_notes", "driver_notes"):
        for i, entry in enumerate(lists[list_name] or []):
            for field in _TEXT_FIELDS[list_name]:
                value = entry.get(field)
                if isinstance(value, str):
                    yield list_name, i, field, value
            if list_name == "print_reports":
                for field in ("removed_before", "not_checked"):
                    for j, value in enumerate(entry.get(field) or []):
                        if isinstance(value, str):
                            yield list_name, i, f"{field}[{j}]", value


def check_reports(driver: Any) -> None:
    """Stop at the first free-text field of ``driver.reports`` that holds
    Private_Text.

    ``driver.reports`` is a ``reports.Reports``. When it is None or its
    ``found`` is False there is no Reports_File and nothing to check.
    """
    reports = driver.reports
    if reports is None or not reports.found:
        return
    check_entries(reports.path, reports.print_reports, reports.vendor_notes,
                  reports.driver_notes)


def check_entries(path: Any, print_reports: Any, vendor_notes: Any,
                  driver_notes: Any = None) -> None:
    """Stop at the first free-text field of the given Print_Reports and
    Vendor_Notes that holds Private_Text. ``path`` names the Reports_File
    in the stop text. reports.load_reports and check_reports both use this.
    """
    for list_name, i, field, text in _texts(print_reports, vendor_notes,
                                            driver_notes):
        kind = find_private(text)
        if kind is not None:
            raise Stop(STEP, f"{path}: {list_name}[{i}] field {field} "
                             f"contains {article(kind)} {kind}")
