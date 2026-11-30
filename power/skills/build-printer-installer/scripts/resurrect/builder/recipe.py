from __future__ import annotations
# Load and check a Recipe (recipes/<id>/recipe.json).
#
# load() runs no external command and uses no network. Every problem raises
# Stop("recipe", ...) with one line that names the file and the field.
# The Recipe dataclass can also be built directly, for example by tests that
# use a file:// source; the https:// rule is checked only in load().
import json
import re
import shlex
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any, List, Optional, Sequence
from urllib.parse import urlparse

from resurrect.builder.errors import Stop

STEP = "recipe"
RECIPE_FILE = "recipe.json"
FORMAT = 1
PLACEHOLDERS = ("{src}", "{work}", "{jobs}")

FIELDS = (
    "format", "id", "name", "credit", "source", "commit", "commit_url",
    "package_version", "licence", "filter", "build", "ppds",
    "exclude_rules", "hand_written",
)
OPTIONAL_FIELDS = ("maker_fixes",)
LICENCE_FIELDS = ("spdx", "file")
FILTER_FIELDS = ("built", "install_base")
PPDS_FIELDS = {
    "ppdc": ("kind", "drv"),
    "files": ("kind", "glob", "exclude_names"),
}
RULE_FIELDS = {
    "filter_not": ("kind", "program", "printer", "reason"),
    "cups_compression_in": ("kind", "values", "printer", "reason"),
    "model_name_in": ("kind", "names", "printer", "reason"),
}
MAKER_FIX_FIELDS = ("source_file", "manufacturer", "model_name", "reason")
# *ModelName of a Maker_Fix is also written as *ShortNickName, whose PPD
# limit is 31 characters.
SHORT_NICKNAME_MAX = 31

_ID = re.compile(r"[a-z0-9-]+")
_COMMIT = re.compile(r"[0-9a-f]{40}")
_VERSION = re.compile(r"[0-9]+(\.[0-9]+)*")


@dataclass
class Licence:
    spdx: str
    file: str


@dataclass
class FilterNames:
    built: str
    install_base: str


@dataclass
class PpdSource:
    kind: str  # "ppdc" or "files"
    drv: Optional[str] = None
    glob: Optional[str] = None
    exclude_names: List[str] = field(default_factory=list)


@dataclass
class ExcludeRule:
    kind: str  # "filter_not", "cups_compression_in" or "model_name_in"
    reason: str
    program: Optional[str] = None
    values: List[int] = field(default_factory=list)
    names: List[str] = field(default_factory=list)
    # True when the left-out entry is a real printer. Required in a
    # recipe.json; the default is only for Recipes built directly in code.
    printer: bool = True


@dataclass
class MakerFix:
    source_file: str  # file name of a Generated_File
    manufacturer: str
    model_name: str  # starts with manufacturer and a space, at most 31 characters
    reason: str


@dataclass
class HandWritten:
    path: str  # relative path in the Recipe_Folder, as written in the Recipe
    data: bytes


@dataclass
class Recipe:
    id: str
    name: str
    credit: str
    source: str
    commit: str
    commit_url: str
    package_version: str
    licence: Licence
    filter: FilterNames
    build: List[List[str]]
    ppds: PpdSource
    exclude_rules: List[ExcludeRule] = field(default_factory=list)
    hand_written: List[HandWritten] = field(default_factory=list)
    maker_fixes: List[MakerFix] = field(default_factory=list)
    folder: Optional[Path] = None
    format: int = FORMAT

    @property
    def upstream_program(self) -> str:
        return PurePosixPath(self.filter.built).name

    @property
    def installed_filter(self) -> str:
        return f"{self.filter.install_base}-{self.package_version}"


def load(recipe_dir) -> Recipe:
    """Read and check ``<recipe_dir>/recipe.json`` and its hand-written files."""
    folder = Path(recipe_dir)
    path = folder / RECIPE_FILE
    if not folder.is_dir():
        raise Stop(STEP, f"{folder}: not a folder")
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise Stop(STEP, f"{path}: file not found") from None
    except (OSError, UnicodeDecodeError) as exc:
        raise Stop(STEP, f"{path}: cannot be read: {_one_line(exc)}") from None
    try:
        raw = json.loads(text)
    except json.JSONDecodeError as exc:
        raise Stop(
            STEP,
            f"{path}: not valid JSON: {exc.msg} at line {exc.lineno} "
            f"column {exc.colno}",
        ) from None
    except RecursionError:
        raise Stop(STEP, f"{path}: not valid JSON: nested too deeply") from None
    return _Checker(path, folder).recipe(raw)


def _one_line(exc: BaseException) -> str:
    return " ".join(str(exc).split())


def _printable(text: str) -> str:
    # A value from the Recipe may hold a newline or another control
    # character; show it as an escape so the stop stays one line.
    return "".join(
        c if c.isprintable() else c.encode("unicode_escape", "backslashreplace").decode("ascii")
        for c in text
    )


class _Checker:
    def __init__(self, path: Path, folder: Path) -> None:
        self.path = path
        self.folder = folder

    def fail(self, name: str, problem: str) -> Stop:
        return Stop(STEP, _printable(f'{self.path}: field "{name}" {problem}'))

    # Shapes

    def fields(self, value: Any, name: Optional[str], allowed: Sequence[str],
               optional: Sequence[str] = ()) -> None:
        if not isinstance(value, dict):
            if name is None:
                raise Stop(STEP, f"{self.path}: the top level must be a JSON object")
            raise self.fail(name, "must be a JSON object")
        prefix = "" if name is None else name + "."
        unknown = sorted(k for k in value if k not in allowed and k not in optional)
        if unknown:
            raise self.fail(prefix + unknown[0], "is not a known field")
        for key in allowed:
            if key not in value:
                raise self.fail(prefix + key, "is missing")

    def text(self, value: Any, name: str) -> str:
        if not isinstance(value, str):
            raise self.fail(name, "must be text")
        if not value.strip():
            raise self.fail(name, "must not be empty")
        return value

    def rel_path(self, value: Any, name: str) -> str:
        value = self.text(value, name)
        pure = PurePosixPath(value)
        if value.startswith("/") or pure.is_absolute():
            raise self.fail(name, f"must be a relative path, not {value}")
        if ".." in pure.parts:
            raise self.fail(name, f"must not contain a .. part: {value}")
        if "\x00" in value:
            raise self.fail(name, "must not contain a NUL character")
        return value

    def file_name(self, value: Any, name: str) -> str:
        value = self.text(value, name)
        if "/" in value or value in (".", "..") or "\x00" in value:
            raise self.fail(name, f"must be a file name without folders: {value}")
        return value

    def https(self, value: Any, name: str) -> str:
        value = self.text(value, name)
        parsed = urlparse(value)
        if parsed.scheme != "https" or not parsed.netloc or not value.startswith("https://"):
            raise self.fail(name, f"must be an https:// URL: {value}")
        return value

    def items(self, value: Any, name: str) -> list:
        if not isinstance(value, list):
            raise self.fail(name, "must be a list")
        return value

    # The Recipe

    def recipe(self, raw: Any) -> Recipe:
        self.fields(raw, None, FIELDS, OPTIONAL_FIELDS)

        fmt = raw["format"]
        if isinstance(fmt, bool) or not isinstance(fmt, int) or fmt != FORMAT:
            raise self.fail("format", f"must be {FORMAT}")

        recipe_id = self.text(raw["id"], "id")
        if not _ID.fullmatch(recipe_id):
            raise self.fail("id", "must hold only lowercase letters, digits and hyphens")
        folder_name = self.folder.resolve().name
        if recipe_id != folder_name:
            raise self.fail(
                "id", f"is {recipe_id} but the recipe folder is named {folder_name}"
            )

        name = self.text(raw["name"], "name")
        credit = self.text(raw["credit"], "credit")
        source = self.https(raw["source"], "source")

        commit = self.text(raw["commit"], "commit")
        if not _COMMIT.fullmatch(commit):
            raise self.fail("commit", "must be 40 lowercase hexadecimal characters")

        commit_url = self.https(raw["commit_url"], "commit_url")
        if "{commit}" not in commit_url:
            raise self.fail("commit_url", "must contain {commit}")

        version = self.text(raw["package_version"], "package_version")
        if not _VERSION.fullmatch(version):
            raise self.fail(
                "package_version",
                f"must be whole numbers separated by dots, like 6 or 6.1, not {version}",
            )

        lic = raw["licence"]
        self.fields(lic, "licence", LICENCE_FIELDS)
        licence = Licence(
            spdx=self.text(lic["spdx"], "licence.spdx"),
            file=self.rel_path(lic["file"], "licence.file"),
        )

        flt = raw["filter"]
        self.fields(flt, "filter", FILTER_FIELDS)
        built = self.rel_path(flt["built"], "filter.built")
        base = self.file_name(flt["install_base"], "filter.install_base")
        if "resurrect" not in base:
            raise self.fail("filter.install_base", f"must contain resurrect: {base}")
        if base == PurePosixPath(built).name:
            raise self.fail(
                "filter.install_base",
                f"must differ from the upstream program name {base}",
            )

        return Recipe(
            format=fmt,
            id=recipe_id,
            name=name,
            credit=credit,
            source=source,
            commit=commit,
            commit_url=commit_url,
            package_version=version,
            licence=licence,
            filter=FilterNames(built=built, install_base=base),
            build=self.build(raw["build"]),
            ppds=self.ppds(raw["ppds"]),
            exclude_rules=self.rules(raw["exclude_rules"]),
            hand_written=self.hand_written(raw["hand_written"]),
            maker_fixes=self.maker_fixes(raw.get("maker_fixes", [])),
            folder=self.folder,
        )

    def build(self, value: Any) -> List[List[str]]:
        steps = self.items(value, "build")
        if not steps:
            raise self.fail("build", "must hold at least one step")
        result = []
        for i, step in enumerate(steps, start=1):
            name = f"build[{i}]"
            if not isinstance(step, list) or not step:
                raise self.fail(name, "must be a non-empty list of strings")
            for arg in step:
                if not isinstance(arg, str):
                    raise self.fail(name, "must be a non-empty list of strings")
                rest = arg
                for placeholder in PLACEHOLDERS:
                    rest = rest.replace(placeholder, "")
                if "{" in rest or "}" in rest:
                    raise self.fail(
                        name,
                        f"uses a placeholder other than {{src}}, {{work}} and {{jobs}}: {arg}",
                    )
            result.append(list(step))
        return result

    def ppds(self, value: Any) -> PpdSource:
        if not isinstance(value, dict):
            raise self.fail("ppds", "must be a JSON object")
        kind = value.get("kind")
        if not isinstance(kind, str) or kind not in PPDS_FIELDS:
            raise self.fail("ppds.kind", "must be ppdc or files")
        self.fields(value, "ppds", PPDS_FIELDS[kind])
        if kind == "ppdc":
            return PpdSource(kind=kind, drv=self.rel_path(value["drv"], "ppds.drv"))
        names = [
            self.file_name(item, f"ppds.exclude_names[{i}]")
            for i, item in enumerate(self.items(value["exclude_names"], "ppds.exclude_names"), start=1)
        ]
        return PpdSource(
            kind=kind, glob=self.rel_path(value["glob"], "ppds.glob"), exclude_names=names
        )

    def rules(self, value: Any) -> List[ExcludeRule]:
        result = []
        for i, rule in enumerate(self.items(value, "exclude_rules"), start=1):
            name = f"exclude_rules[{i}]"
            if not isinstance(rule, dict):
                raise self.fail(name, "must be a JSON object")
            kind = rule.get("kind")
            if not isinstance(kind, str) or kind not in RULE_FIELDS:
                raise self.fail(
                    name + ".kind",
                    "must be filter_not, cups_compression_in or model_name_in",
                )
            self.fields(rule, name, RULE_FIELDS[kind])
            printer = rule["printer"]
            if not isinstance(printer, bool):
                raise self.fail(name + ".printer", "must be true or false")
            reason = self.text(rule["reason"], name + ".reason")
            if kind == "filter_not":
                program = self.file_name(rule["program"], name + ".program")
                result.append(ExcludeRule(kind=kind, reason=reason, program=program,
                                          printer=printer))
                continue
            if kind == "model_name_in":
                names = self.items(rule["names"], name + ".names")
                if not names or any(
                    not isinstance(n, str) or not n.strip() for n in names
                ):
                    raise self.fail(name + ".names", "must be a non-empty list of model names")
                result.append(ExcludeRule(kind=kind, reason=reason, names=list(names),
                                          printer=printer))
                continue
            values = self.items(rule["values"], name + ".values")
            if not values or any(
                isinstance(v, bool) or not isinstance(v, int) for v in values
            ):
                raise self.fail(name + ".values", "must be a non-empty list of whole numbers")
            result.append(ExcludeRule(kind=kind, reason=reason, values=list(values),
                                      printer=printer))
        return result

    def ppd_string(self, value: Any, name: str) -> str:
        # Written into a quoted PPD string, so printable ASCII without '"'.
        value = self.text(value, name)
        if any(not (" " <= c <= "~") or c == '"' for c in value):
            raise self.fail(name, "must be printable ASCII without '\"'")
        return value

    def maker_fixes(self, value: Any) -> List[MakerFix]:
        result: List[MakerFix] = []
        for i, item in enumerate(self.items(value, "maker_fixes"), start=1):
            name = f"maker_fixes[{i}]"
            self.fields(item, name, MAKER_FIX_FIELDS)
            source_file = self.file_name(item["source_file"], name + ".source_file")
            manufacturer = self.ppd_string(item["manufacturer"], name + ".manufacturer")
            model_name = self.ppd_string(item["model_name"], name + ".model_name")
            if not model_name.startswith(manufacturer + " "):
                raise self.fail(
                    name + ".model_name",
                    f'must start with the manufacturer "{manufacturer}" and a space',
                )
            if len(model_name) > SHORT_NICKNAME_MAX:
                raise self.fail(
                    name + ".model_name",
                    f"must be at most {SHORT_NICKNAME_MAX} characters "
                    "(the PPD limit for ShortNickName)",
                )
            reason = self.text(item["reason"], name + ".reason")
            for j, earlier in enumerate(result, start=1):
                if earlier.source_file == source_file:
                    raise self.fail(
                        name + ".source_file",
                        f"names {source_file}, like maker_fixes[{j}]",
                    )
            result.append(MakerFix(source_file=source_file, manufacturer=manufacturer,
                                   model_name=model_name, reason=reason))
        return result

    def hand_written(self, value: Any) -> List[HandWritten]:
        result = []
        root = self.folder.resolve()
        for i, item in enumerate(self.items(value, "hand_written"), start=1):
            name = f"hand_written[{i}]"
            rel = self.rel_path(item, name)
            path = self.folder / rel
            try:
                resolved = path.resolve()
                resolved.relative_to(root)
            except (OSError, RuntimeError, ValueError):
                raise self.fail(name, f"points outside the recipe folder: {path}") from None
            try:
                exists = path.exists()
                regular = path.is_file()
            except OSError as exc:
                reason = exc.strerror or _one_line(exc)
                raise self.fail(name, f"cannot be read: {path}: {reason}") from None
            if not exists:
                raise self.fail(name, f"names a file that does not exist: {path}")
            if not regular:
                raise self.fail(name, f"is not a regular file: {path}")
            try:
                data = path.read_bytes()
            except OSError as exc:
                raise self.fail(name, f"cannot be read: {path}: {_one_line(exc)}") from None
            result.append(HandWritten(path=rel, data=data))
        return result


def check_text(recipe: Recipe) -> str:
    """The text the ``check`` command prints for a valid Recipe.

    Build steps are shown with shlex.join and their placeholders unreplaced.
    """
    lines = [
        f"Recipe {recipe.id} is valid.",
        f"  Source: {recipe.source}",
        f"  Commit: {recipe.commit}",
        f"  Licence: {recipe.licence.spdx} ({recipe.licence.file})",
        f"  Package version: {recipe.package_version}",
        f"  Filter: {recipe.upstream_program}, installed as {recipe.installed_filter}",
        "  Build steps:",
    ]
    for i, step in enumerate(recipe.build, start=1):
        lines.append(f"    {i}. {shlex.join(step)}")
    lines.append("  Settings files: " + _ppds_text(recipe.ppds))
    if recipe.exclude_rules:
        lines.append("  Exclude rules:")
        for rule in recipe.exclude_rules:
            flag = "printer" if rule.printer else "not a printer"
            lines.append(f"    - {rule.kind} {_rule_subject(rule)} ({flag}): {rule.reason}")
    else:
        lines.append("  Exclude rules: none")
    if recipe.maker_fixes:
        lines.append("  Maker fixes:")
        for fix in recipe.maker_fixes:
            lines.append(f"    - {fix.source_file}: {fix.manufacturer}, "
                         f"{fix.model_name}: {fix.reason}")
    else:
        lines.append("  Maker fixes: none")
    if recipe.hand_written:
        names = ", ".join(item.path for item in recipe.hand_written)
    else:
        names = "none"
    lines.append(f"  Hand-written settings files: {names}")
    return "\n".join(lines) + "\n"


def _ppds_text(ppds: PpdSource) -> str:
    if ppds.kind == "ppdc":
        return f"made by ppdc from {ppds.drv}"
    text = f"{ppds.glob} in the source"
    if ppds.exclude_names:
        text += ", without " + ", ".join(ppds.exclude_names)
    return text


def _rule_subject(rule: ExcludeRule) -> str:
    if rule.kind == "filter_not":
        return str(rule.program)
    if rule.kind == "model_name_in":
        return ", ".join(rule.names)
    return ", ".join(str(v) for v in rule.values)
