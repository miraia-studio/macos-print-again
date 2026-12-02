from __future__ import annotations
# Reading and checking the Data_Files for the website generator.
#
# load_data_files() reads each data.json given on the command line, checks
# every field of the installer-builder format against the rules in the
# website design ("Data_File" table), and returns one Driver per file.
# check_files() checks that the Package and the Source_Archive are next to
# the Data_File and have the SHA-256 it names.
#
# Every problem raises Stop("data file", ...) with the reason text of the
# design's "Error Handling". A field is named by its path, with list
# positions from 0, for example models[2].use_name. Nothing here runs an
# external command or opens a network connection.
import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable, List, Optional

from resurrect.builder.errors import Stop
from resurrect.site.checks import is_https

STEP = "data file"
FORMAT = 2

_ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
_COMMIT = re.compile(r"[0-9a-f]{40}")
_SHA256 = re.compile(r"[0-9a-f]{64}")
_CHUNK = 1024 * 1024


@dataclass
class Driver:
    """One Data_File: the parsed content, its path, the folder it is in,
    and the driver's Reports once they are loaded."""

    data: dict
    path: Path
    folder: Path
    reports: Optional[Any] = None

    @property
    def id(self) -> str:
        return self.data["driver"]["id"]


class _Invalid(Exception):
    """A field is missing or not valid; ``field`` is its path."""

    def __init__(self, field: str) -> None:
        super().__init__(field)
        self.field = field


# Value rules. Each returns True when the value is valid.

def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _text(value: Any) -> bool:
    return isinstance(value, str) and value.strip() != ""


def _text_or_null(value: Any) -> bool:
    return value is None or isinstance(value, str)


def _nonempty_or_null(value: Any) -> bool:
    return value is None or _text(value)


def _bool(value: Any) -> bool:
    return isinstance(value, bool)


def _format(value: Any) -> bool:
    return _is_int(value) and value == FORMAT


def _driver_id(value: Any) -> bool:
    return isinstance(value, str) and _ID.fullmatch(value) is not None


def _commit(value: Any) -> bool:
    return isinstance(value, str) and _COMMIT.fullmatch(value) is not None


def _sha256(value: Any) -> bool:
    return isinstance(value, str) and _SHA256.fullmatch(value) is not None


def _size(value: Any) -> bool:
    return _is_int(value) and value >= 0


def _file_name(value: Any) -> bool:
    return (isinstance(value, str) and value != "" and "/" not in value
            and not value.startswith("."))


def _installed_path(value: Any) -> bool:
    return (isinstance(value, str) and value.startswith("/")
            and ".." not in value.split("/"))


# Walking the structure.

def _get(obj: dict, key: str, prefix: str) -> Any:
    """obj[key], or _Invalid naming <prefix>.<key> when it is missing."""
    field = f"{prefix}.{key}" if prefix else key
    if not isinstance(obj, dict) or key not in obj:
        raise _Invalid(field)
    return obj[key]


def _check(obj: dict, key: str, prefix: str,
           rule: Callable[[Any], bool]) -> Any:
    value = _get(obj, key, prefix)
    if not rule(value):
        raise _Invalid(f"{prefix}.{key}" if prefix else key)
    return value


def _object(obj: dict, key: str, prefix: str) -> dict:
    return _check(obj, key, prefix, lambda v: isinstance(v, dict))


def _list(obj: dict, key: str, prefix: str) -> list:
    return _check(obj, key, prefix, lambda v: isinstance(v, list))


def _entries(obj: dict, key: str) -> Iterable:
    """(field prefix, entry) for each entry of the top-level list key; an
    entry that is not an object is invalid."""
    items = _list(obj, key, "")
    for i, entry in enumerate(items):
        name = f"{key}[{i}]"
        if not isinstance(entry, dict):
            raise _Invalid(name)
        yield name, entry


def _check_driver(data: dict) -> None:
    driver = _object(data, "driver", "")
    p = "driver"
    _check(driver, "id", p, _driver_id)
    _check(driver, "name", p, _text)
    _check(driver, "credit", p, _text)
    _check(driver, "source", p, is_https)
    commit = _check(driver, "commit", p, _commit)
    _check(driver, "commit_url", p,
           lambda v: is_https(v) and "{commit}" not in v and commit in v)
    licence = _object(driver, "licence", p)
    _check(licence, "spdx", "driver.licence", _text)
    _check(licence, "file", "driver.licence", _text)


def _check_package(data: dict) -> None:
    package = _object(data, "package", "")
    p = "package"
    _check(package, "file", p, _file_name)
    _check(package, "sha256", p, _sha256)
    _check(package, "size", p, _size)
    _check(package, "version", p, _text)
    _check(package, "identifier_prefix", p, _text)
    # Optional (installer-builder --same-files-as): earlier packages whose
    # installed files are byte for byte the same; their reports count.
    if "same_files_as" in package:
        same = _list(package, "same_files_as", p)
        for i, value in enumerate(same):
            if not _sha256(value):
                raise _Invalid(f"package.same_files_as[{i}]")
    # Optional (package-signing): missing means false.
    for key in ("signed", "notarized"):
        if key in package:
            _check(package, key, p, _bool)
    if package.get("notarized") is True and package.get("signed") is not True:
        raise _Invalid("package.notarized")
    identifiers = _list(package, "identifiers", p)
    for i, value in enumerate(identifiers):
        if not isinstance(value, str):
            raise _Invalid(f"package.identifiers[{i}]")
    archive = _object(data, "source_archive", "")
    p = "source_archive"
    _check(archive, "file", p, _file_name)
    _check(archive, "sha256", p, _sha256)
    _check(archive, "size", p, _size)


def _check_lists(data: dict) -> None:
    for name, entry in _entries(data, "installed"):
        _check(entry, "path", name, _installed_path)
        _check(entry, "mode", name, _text)
    for name, entry in _entries(data, "models"):
        for key in ("model_name", "manufacturer", "use_name", "settings_file"):
            _check(entry, key, name, _text)
        _check(entry, "product", name, _text_or_null)
        _check(entry, "device_id", name, _text_or_null)
        _check(entry, "hand_written", name, _bool)
        _check(entry, "maker_fix_reason", name, _nonempty_or_null)
    for name, entry in _entries(data, "excluded"):
        for key in ("model_name", "source_file", "reason"):
            _check(entry, key, name, _text)
        _check(entry, "printer", name, _bool)


def check_fields(data: Any) -> None:
    """Raise _Invalid naming the first field, in the order of the design's
    table, that is missing or outside its rule."""
    if not isinstance(data, dict):
        raise _Invalid("format")
    _check(data, "format", "", _format)
    _check(data, "development_build", "", _bool)
    _check_driver(data)
    _check_package(data)
    _check_lists(data)
    built_with = _object(data, "built_with", "")
    _check(built_with, "macos", "built_with", _text)
    _check(built_with, "builder", "built_with", _text)


# Reading.

def _json_line(raw: bytes, position: int) -> int:
    return raw.count(b"\n", 0, position) + 1


def _read(path: Path) -> Any:
    if not path.exists():
        raise Stop(STEP, f"{path} does not exist")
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


def load_data_file(path) -> Driver:
    """Read and check one Data_File."""
    path = Path(path)
    data = _read(path)
    try:
        check_fields(data)
    except _Invalid as exc:
        raise Stop(STEP, f"{path}: the field {exc.field} is missing "
                         "or not valid") from None
    return Driver(data=data, path=path, folder=path.parent)


def load_data_files(paths: Iterable, release_base: Optional[str]) -> List[Driver]:
    """Read and check every Data_File, in the order given.

    Stops when two files are for one driver id, and when a Release_Base is
    given and a file is a development build."""
    drivers: List[Driver] = []
    seen: dict = {}
    for given in paths:
        driver = load_data_file(given)
        earlier = seen.get(driver.id)
        if earlier is not None:
            raise Stop(STEP, f"{earlier.path} and {driver.path} are both "
                             f"for driver {driver.id}")
        seen[driver.id] = driver
        if release_base is not None and driver.data["development_build"]:
            raise Stop(STEP, f"{driver.path} is a development build and "
                             "cannot be published with --release-base")
        drivers.append(driver)
    return drivers


def _sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(_CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def check_files(driver: Driver) -> None:
    """Check that the Package and the Source_Archive are next to the
    Data_File, as regular files, with the SHA-256 the Data_File names."""
    for key in ("package", "source_archive"):
        name = driver.data[key]["file"]
        target = driver.folder / name
        if not target.is_file():
            raise Stop(STEP, f"{name} named in {driver.path} is not next to it")
        try:
            actual = _sha256_of(target)
        except OSError as exc:
            raise Stop(STEP, f"cannot read {target}: "
                             f"{exc.strerror or exc}") from exc
        if actual != driver.data[key]["sha256"]:
            raise Stop(STEP, f"the SHA-256 of {target} does not match "
                             f"{driver.path}")
