from __future__ import annotations
# Reading and checking the Reports_File of one driver.
#
# load_reports() reads <recipes>/<driver id>/reports.json, checks every
# entry against the rules in the website design ("Reports_File" table),
# checks that each Print_Report for this package and each Vendor_Note names
# a model the package serves, and checks each Vendor_Note for a
# Banned_Phrase. The privacy check (privacy.py) runs after the field checks
# and before the model and Banned_Phrase checks, because those stop texts
# quote the model name. A missing file means no reports; one line says so.
#
# shown() picks the Print_Reports and Removal_Reports whose SHA-256 is the
# Package SHA-256 and gives one line for each report it leaves out.
# latest() picks the report a sentence uses ("Shown reports").
#
# Every problem raises Stop("reports", ...) with the reason text of the
# design's "Error Handling".
import datetime
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, List, Optional

from resurrect.builder.errors import Stop
from resurrect.site import privacy
from resurrect.site.checks import find_banned

STEP = "reports"
FORMAT = 1
FILE_NAME = "reports.json"

LISTS = ("print_reports", "vendor_notes", "removal_reports")
# Optional lists: absent means empty (Requirement 1.15).
OPTIONAL_LISTS = ("driver_notes",)
TOP_KEYS = ("format",) + LISTS + OPTIONAL_LISTS

_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_MACOS = re.compile(r"[0-9]+(?:\.[0-9]+)*")
_SHA256 = re.compile(r"[0-9a-f]{64}")

MISSING_LINE = "No reports for {id}: {path} does not exist."
LEFT_OUT_PRINT = ("Left out a print report for {model} on {date}: "
                  "its SHA-256 {sha} is not the package SHA-256.")
LEFT_OUT_REMOVAL = ("Left out a removal report for {id} on {date}: "
                    "its SHA-256 {sha} is not the package SHA-256.")


@dataclass
class Reports:
    """The checked Reports_File of one driver. ``found`` is False when the
    file does not exist; the three lists are then empty."""

    path: Path
    found: bool
    print_reports: List[dict] = field(default_factory=list)
    vendor_notes: List[dict] = field(default_factory=list)
    removal_reports: List[dict] = field(default_factory=list)
    driver_notes: List[dict] = field(default_factory=list)


@dataclass
class Shown:
    """The reports whose SHA-256 is the Package SHA-256, in file order."""

    print_reports: List[dict]
    removal_reports: List[dict]


class _Invalid(Exception):
    """A field is missing or not valid; ``field`` is its path."""

    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.field = name


class _Unknown(Exception):
    """An entry has a key its list does not define."""

    def __init__(self, entry: str, key: str) -> None:
        super().__init__(entry, key)
        self.entry = entry
        self.key = key


# Value rules. Each returns True when the value is valid.

def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _text(value: Any) -> bool:
    return isinstance(value, str) and value.strip() != ""


def _date(value: Any) -> bool:
    if not isinstance(value, str) or _DATE.fullmatch(value) is None:
        return False
    try:
        datetime.date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _macos(value: Any) -> bool:
    return isinstance(value, str) and _MACOS.fullmatch(value) is not None


def _sha256(value: Any) -> bool:
    return isinstance(value, str) and _SHA256.fullmatch(value) is not None


def _use_filled_by(value: Any) -> bool:
    return isinstance(value, str) and value in ("macos", "human")


def _counter(value: Any) -> bool:
    """An integer, 0 or more, or None when the counter was not read."""
    return value is None or (_is_int(value) and value >= 0)


def _text_list(value: Any) -> bool:
    return isinstance(value, list)


# The keys of each list, in the order they are checked, with their rules.
_PRINT_RULES = (
    ("model_name", _text),
    ("date", _date),
    ("macos", _macos),
    ("package_sha256", _sha256),
    ("use_filled_by", _use_filled_by),
    ("job", _text),
    ("page_counter_before", _counter),
    ("page_counter_after", _counter),
    ("not_checked", _text_list),
    ("paper", _text),
    ("removed_before", _text_list),
)
_VENDOR_RULES = (
    ("model_name", _text),
    ("sentence", _text),
    ("checked", _date),
)
_REMOVAL_RULES = (
    ("date", _date),
    ("macos", _macos),
    ("package_sha256", _sha256),
)
RULES = {
    "print_reports": _PRINT_RULES,
    "vendor_notes": _VENDOR_RULES,
    "removal_reports": _REMOVAL_RULES,
    "driver_notes": (("sentence", _text),),
}


def _check_entry(name: str, entry: Any, rules) -> None:
    if not isinstance(entry, dict):
        raise _Invalid(name)
    for key, rule in rules:
        if key not in entry or not rule(entry[key]):
            raise _Invalid(f"{name}.{key}")
    known = {key for key, _ in rules}
    for key in entry:
        if key not in known:
            raise _Unknown(name, key)


def _check_print(name: str, entry: dict) -> None:
    before = entry["page_counter_before"]
    after = entry["page_counter_after"]
    if before is None and after is not None:
        raise _Invalid(f"{name}.page_counter_before")
    if after is None and before is not None:
        raise _Invalid(f"{name}.page_counter_after")
    if before is not None and after <= before:
        raise _Invalid(f"{name}.page_counter_after")
    for key in ("not_checked", "removed_before"):
        for i, item in enumerate(entry[key]):
            if not _text(item):
                raise _Invalid(f"{name}.{key}[{i}]")
    # Without counters, the report must say what was not checked and why.
    if before is None and not entry["not_checked"]:
        raise _Invalid(f"{name}.not_checked")


def check_fields(data: Any) -> None:
    """Raise _Invalid or _Unknown for the first problem, top level first,
    then each list in the order of LISTS, each entry in file order."""
    if not isinstance(data, dict):
        raise _Invalid("format")
    if "format" not in data or not _is_int(data["format"]) \
            or data["format"] != FORMAT:
        raise _Invalid("format")
    for key in LISTS:
        if key not in data or not isinstance(data[key], list):
            raise _Invalid(key)
    for key in OPTIONAL_LISTS:
        if key in data and not isinstance(data[key], list):
            raise _Invalid(key)
    for key in data:
        if key not in TOP_KEYS:
            raise _Unknown("", key)
    for key in LISTS + OPTIONAL_LISTS:
        for i, entry in enumerate(data.get(key, [])):
            name = f"{key}[{i}]"
            _check_entry(name, entry, RULES[key])
            if key == "print_reports":
                _check_print(name, entry)


# Reading.

def _json_line(raw: bytes, position: int) -> int:
    return raw.count(b"\n", 0, position) + 1


def _read(path: Path) -> Any:
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise Stop(STEP, f"cannot read {path}: {exc.strerror or exc}") from exc
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        line = _json_line(raw, exc.start)
        raise Stop(STEP, f"{path} is not valid JSON: the bytes are not UTF-8 "
                         f"at line {line}") from exc
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise Stop(STEP, f"{path} is not valid JSON: {exc.msg} "
                         f"at line {exc.lineno}") from exc


def reports_path(driver, recipes_dir) -> Path:
    """<recipes_dir>/<driver id>/reports.json."""
    return Path(recipes_dir) / driver.id / FILE_NAME


def _served(driver) -> set:
    """The model names the package serves. Excluded models are not in
    models[], so they do not count."""
    return {model["model_name"] for model in driver.data["models"]}


def _check_models(driver, path: Path, reports: Reports) -> None:
    served = _served(driver)
    package_sha = driver.data["package"]["sha256"]
    for i, entry in enumerate(reports.print_reports):
        if entry["package_sha256"] != package_sha:
            continue
        if entry["model_name"] not in served:
            raise Stop(STEP, f'{path}: print_reports[{i}] names the model '
                             f'"{entry["model_name"]}", which the package of '
                             f"{driver.id} does not serve")
    for i, entry in enumerate(reports.vendor_notes):
        name = entry["model_name"]
        if name not in served:
            raise Stop(STEP, f'{path}: vendor_notes[{i}] names the model '
                             f'"{name}", which the package of {driver.id} '
                             "does not serve")
        phrase = find_banned(entry["sentence"])
        if phrase is not None:
            raise Stop(STEP, f'{path}: vendor_notes[{i}] for "{name}" '
                             f'contains the banned phrase "{phrase}"')


def load_reports(driver, recipes_dir,
                 say: Callable[[str], None] = print) -> Reports:
    """Read and check the Reports_File of driver. When it does not exist,
    say the missing line and return empty Reports."""
    path = reports_path(driver, recipes_dir)
    if not path.exists():
        say(MISSING_LINE.format(id=driver.id, path=path))
        return Reports(path=path, found=False)
    data = _read(path)
    try:
        check_fields(data)
    except _Invalid as exc:
        raise Stop(STEP, f"{path}: the field {exc.field} is missing "
                         "or not valid") from None
    except _Unknown as exc:
        if exc.entry:
            raise Stop(STEP, f"{path}: {exc.entry} has the unknown field "
                             f"{exc.key}") from None
        raise Stop(STEP, f"{path} has the unknown field {exc.key}") from None
    reports = Reports(path=path, found=True,
                      print_reports=data["print_reports"],
                      vendor_notes=data["vendor_notes"],
                      removal_reports=data["removal_reports"],
                      driver_notes=data.get("driver_notes", []))
    # Private_Text before the model and Banned_Phrase checks: their stop
    # texts quote the model name, which may hold Private_Text (1.11).
    privacy.check_entries(path, reports.print_reports, reports.vendor_notes,
                          reports.driver_notes)
    _check_models(driver, path, reports)
    for i, entry in enumerate(reports.driver_notes):
        phrase = find_banned(entry["sentence"])
        if phrase is not None:
            raise Stop(STEP, f'{path}: driver_notes[{i}] contains the banned '
                             f'phrase "{phrase}"')
    return reports


# Shown reports.

def shown(reports: Reports, sha256: str, driver_id: Optional[str] = None,
          say: Callable[[str], None] = print, same_files_as=()) -> Shown:
    """The Print_Reports and Removal_Reports whose package_sha256 equals
    sha256. Say one line for each one left out: print reports first, then
    removal reports, each in file order. driver_id names the driver in the
    removal line; without it, the name of the Reports_File's folder."""
    if driver_id is None:
        driver_id = reports.path.parent.name
    # A report on an earlier package with the same installed files counts
    # (website Requirement 1.16).
    accepted = {sha256, *same_files_as}
    prints: List[dict] = []
    for entry in reports.print_reports:
        if entry["package_sha256"] in accepted:
            prints.append(entry)
        else:
            say(LEFT_OUT_PRINT.format(model=entry["model_name"],
                                      date=entry["date"],
                                      sha=entry["package_sha256"]))
    removals: List[dict] = []
    for entry in reports.removal_reports:
        if entry["package_sha256"] in accepted:
            removals.append(entry)
        else:
            say(LEFT_OUT_REMOVAL.format(id=driver_id, date=entry["date"],
                                        sha=entry["package_sha256"]))
    return Shown(print_reports=prints, removal_reports=removals)


def latest(entries: List[dict], model_name: Optional[str] = None
           ) -> Optional[dict]:
    """The entry with the latest date, the first in the list among entries
    with the same date, or None. With model_name, only entries for that
    model count."""
    best: Optional[dict] = None
    for entry in entries:
        if model_name is not None and entry.get("model_name") != model_name:
            continue
        if best is None or entry["date"] > best["date"]:
            best = entry
    return best
