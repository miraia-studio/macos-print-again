from __future__ import annotations
# Settings files (PPD): read, and later exclude, rewrite, name and gzip them.
#
# A file is treated as bytes. It is split into lines with their line endings
# kept (LF, CRLF or CR), and a value is decoded as Latin-1 only to read it.
# Only the rewritten lines are encoded again (as Latin-1, so the bytes of
# the kept values round-trip); every other line comes out byte for byte.
#
# A main keyword line is "*Keyword: value" or "*Keyword option/text: value".
# A quoted value may span several lines; those lines are kept as they are
# and are not read as keyword lines. The lines the builder rewrites
# (*cupsFilter, *cupsFilter2, *NickName, and *Manufacturer, *ModelName and
# *ShortNickName in a file with a Maker_Fix) must each be one complete line.
#
# Every problem raises Stop("settings files", ...) naming the file.
import gzip
import io
import re
from dataclasses import dataclass, field, replace
from pathlib import PurePosixPath
from typing import Dict, List, Optional, Sequence

from resurrect.builder.errors import Stop

STEP = "settings files"

REQUIRED = ("ModelName", "Manufacturer", "NickName")
FILTER_KEYWORDS = ("cupsFilter", "cupsFilter2")
REWRITTEN = FILTER_KEYWORDS + ("NickName",)
# Rewritten only in a file with a Maker_Fix.
MAKER_FIXED = ("Manufacturer", "ModelName", "ShortNickName")

# *Keyword, an optional option part (option or option/text), a colon, the value.
_MAIN = re.compile(r"\*([^\s:/%][^\s:/]*)(?:[ \t]+([^:]*))?:[ \t]*(.*)", re.DOTALL)
_COMPRESSION = re.compile(r"cupsCompression\s+(-?[0-9]+)")


@dataclass
class KeywordLine:
    """A main keyword line. ``index`` is its position in ``lines``."""

    index: int
    keyword: str
    option: Optional[str]
    value: str  # quotes removed when quoted; Latin-1 decoded
    quoted: bool
    complete: bool  # the value ends on this line


@dataclass
class FilterLine:
    index: int
    keyword: str  # "cupsFilter" or "cupsFilter2"
    program: str  # the last word of the quoted value


@dataclass
class SettingsFile:
    """One Settings_File as read. ``lines`` hold the original bytes."""

    name: str  # the source file name or Recipe path, used in messages
    lines: List[bytes]
    hand_written: bool
    model_name: str
    manufacturer: str
    nick_name: str
    nick_name_index: int
    product: Optional[str] = None
    device_id: Optional[str] = None
    filters: List[FilterLine] = field(default_factory=list)
    compression: List[int] = field(default_factory=list)
    # The first main line (no option part) of each keyword, as read from the
    # source. A Maker_Fix does not update these values.
    main: Dict[str, KeywordLine] = field(default_factory=dict)
    maker_fix_reason: Optional[str] = None  # set when a Maker_Fix was applied

    @property
    def programs(self) -> List[str]:
        return [f.program for f in self.filters]

    @property
    def data(self) -> bytes:
        return b"".join(self.lines)


def split_lines(data: bytes) -> List[bytes]:
    """Split into lines with LF, CRLF and CR endings kept."""
    return data.splitlines(keepends=True)


def line_ending(line: bytes) -> bytes:
    if line.endswith(b"\r\n"):
        return b"\r\n"
    if line.endswith(b"\n") or line.endswith(b"\r"):
        return line[-1:]
    return b""


def _strip_ending(line: bytes) -> bytes:
    ending = line_ending(line)
    return line[: len(line) - len(ending)] if ending else line


def keyword_lines(lines: List[bytes]) -> List[KeywordLine]:
    """Every main keyword line, skipping comments and quoted continuations."""
    result = []
    in_quote = False
    for index, raw in enumerate(lines):
        text = _strip_ending(raw).decode("latin-1")
        if in_quote:
            if '"' in text:
                in_quote = False
            continue
        if not text.startswith("*") or text.startswith("*%"):
            continue
        match = _MAIN.fullmatch(text)
        if not match:
            continue  # for example *End, or a line without a colon
        keyword, option, value = match.group(1), match.group(2), match.group(3)
        quoted = value.startswith('"')
        complete = True
        if quoted:
            close = value.find('"', 1)
            if close < 0:
                complete = False
                in_quote = True
                value = value[1:]
            else:
                value = value[1:close]
        else:
            value = value.rstrip()
        if option is not None:
            option = option.rstrip()
        result.append(KeywordLine(index, keyword, option, value, quoted, complete))
    return result


def read(name: str, data: bytes, hand_written: bool = False) -> SettingsFile:
    """Read one Settings_File. Raises Stop at "settings files"."""
    lines = split_lines(data)
    found = {}
    filters = []
    for kw in keyword_lines(lines):
        if kw.option is not None:
            continue
        line_no = kw.index + 1
        if kw.keyword in REWRITTEN and not kw.complete:
            raise Stop(
                STEP,
                f"{name}: the *{kw.keyword} value on line {line_no} "
                "does not end on that line",
            )
        if kw.keyword in FILTER_KEYWORDS:
            words = kw.value.split()
            if not kw.quoted or not words:
                raise Stop(
                    STEP,
                    f"{name}: the *{kw.keyword} line {line_no} names no program",
                )
            filters.append(FilterLine(kw.index, kw.keyword, words[-1]))
            continue
        if kw.keyword not in found:
            found[kw.keyword] = kw
    for keyword in REQUIRED:
        if keyword not in found:
            raise Stop(STEP, f"{name}: *{keyword} is missing")
    text = data.decode("latin-1")
    compression = [int(n) for n in _COMPRESSION.findall(text)]
    product = found.get("Product")
    device_id = found.get("1284DeviceID")
    return SettingsFile(
        name=name,
        lines=lines,
        hand_written=hand_written,
        model_name=found["ModelName"].value,
        manufacturer=found["Manufacturer"].value,
        nick_name=found["NickName"].value,
        nick_name_index=found["NickName"].index,
        product=None if product is None else product.value,
        device_id=None if device_id is None else device_id.value,
        filters=filters,
        compression=compression,
        main=found,
    )


@dataclass
class Excluded:
    """A Generated_File left out by an Exclude_Rule."""

    model_name: str
    source_file: str
    reason: str
    printer: bool = True  # the printer flag of the Exclude_Rule that matched


@dataclass
class Decision:
    kept: List[SettingsFile]
    excluded: List[Excluded]


def rule_matches(rule, sf: SettingsFile) -> bool:
    """Whether one Exclude_Rule (recipe.ExcludeRule) matches a file."""
    if rule.kind == "filter_not":
        programs = sf.programs
        return not programs or any(p != rule.program for p in programs)
    if rule.kind == "cups_compression_in":
        return any(v in rule.values for v in sf.compression)
    if rule.kind == "model_name_in":
        return sf.model_name in rule.names
    raise ValueError(f"unknown exclude rule kind: {rule.kind}")


def check_filter(sf: SettingsFile, program: str) -> None:
    """Stop when a kept file has no filter line or names another program."""
    if not sf.filters:
        raise Stop(STEP, f"{sf.name}: no *cupsFilter or *cupsFilter2 line")
    for f in sf.filters:
        if f.program != program:
            raise Stop(
                STEP,
                f"{sf.name}: *{f.keyword} on line {f.index + 1} names "
                f"{f.program}, not {program}",
            )


def source_file_name(sf: SettingsFile) -> str:
    """The file name part of a Generated_File's name, as a Maker_Fix names it."""
    return PurePosixPath(sf.name).name


def _replace_value(line: bytes, keyword: str, value: str) -> bytes:
    return f'*{keyword}: "{value}"'.encode("latin-1") + line_ending(line)


def apply_maker_fix(sf: SettingsFile, fix) -> SettingsFile:
    """The file with its *Manufacturer, *ModelName and *ShortNickName lines
    rewritten from one Maker_Fix (recipe.MakerFix), line endings kept. A
    file without *ShortNickName gets none. Every other line is unchanged.
    From here on the file's manufacturer and model name are the new values.
    Raises Stop when one of these lines does not end on its line."""
    values = {"Manufacturer": fix.manufacturer, "ModelName": fix.model_name,
              "ShortNickName": fix.model_name}
    lines = list(sf.lines)
    for keyword in MAKER_FIXED:
        kw = sf.main.get(keyword)
        if kw is None:
            continue
        if not kw.complete:
            raise Stop(
                STEP,
                f"{sf.name}: the *{keyword} value on line {kw.index + 1} "
                "does not end on that line",
            )
        lines[kw.index] = _replace_value(lines[kw.index], keyword, values[keyword])
    return replace(sf, lines=lines, manufacturer=fix.manufacturer,
                   model_name=fix.model_name, maker_fix_reason=fix.reason)


def check_maker_fixes(files: List[SettingsFile], left_out: Dict[str, int],
                      maker_fixes: Sequence) -> None:
    """Stop when a Maker_Fix names no Generated_File, or one that was left
    out. ``left_out`` maps a source file name to the position (from 1) of
    the Exclude_Rule that left it out. Hand_Written_Files do not count."""
    generated = {source_file_name(sf) for sf in files if not sf.hand_written}
    for i, fix in enumerate(maker_fixes, start=1):
        name = fix.source_file
        if name not in generated:
            raise Stop(STEP, f"maker_fixes[{i}]: {name} is not a settings file "
                             "made from the driver source")
        if name in left_out:
            raise Stop(STEP, f"maker_fixes[{i}]: {name} is left out by "
                             f"exclude_rules[{left_out[name]}]")


def decide(files: List[SettingsFile], rules, program: str,
           maker_fixes: Sequence = ()) -> Decision:
    """Apply the Exclude_Rules to Generated_Files, in Recipe order; check the
    Maker_Fixes (recipe.MakerFix) against them; check the filter lines of
    every kept file; then apply each Maker_Fix to its file. ``program`` is
    the upstream program name. Raises Stop at "settings files"."""
    kept = []
    excluded = []
    left_out: Dict[str, int] = {}
    for sf in files:
        if not sf.hand_written:
            match = next(((j, r) for j, r in enumerate(rules, start=1)
                          if rule_matches(r, sf)), None)
            if match is not None:
                j, rule = match
                excluded.append(Excluded(sf.model_name, sf.name, rule.reason,
                                         rule.printer))
                left_out[source_file_name(sf)] = j
                continue
        kept.append(sf)
    check_maker_fixes(files, left_out, maker_fixes)
    for sf in kept:
        check_filter(sf, program)
    if not kept:
        raise Stop(STEP, "no settings file is left to install")
    fixes = {fix.source_file: fix for fix in maker_fixes}
    kept = [apply_maker_fix(sf, fixes[source_file_name(sf)])
            if not sf.hand_written and source_file_name(sf) in fixes else sf
            for sf in kept]
    return Decision(kept, excluded)


# Writing: rewrite the filter and NickName lines, name and gzip each file.

_NOT_NAME = re.compile(r"[^A-Za-z0-9]+")


@dataclass
class Prepared:
    """One kept Settings_File, ready for the package and the Data_File."""

    source: str  # SettingsFile.name
    hand_written: bool
    file_name: str  # Resurrect-<id>-<model>.ppd.gz
    use_name: str  # the rewritten *NickName value
    model_name: str
    manufacturer: str
    product: Optional[str]
    device_id: Optional[str]
    data: bytes  # the rewritten file, not compressed
    gz: bytes  # the gzipped file as installed
    maker_fix_reason: Optional[str] = None  # the Maker_Fix reason, if any


def use_name(sf: SettingsFile) -> str:
    """<Manufacturer> <ModelName> (Resurrect), without the manufacturer when
    *ModelName already starts with it and a space, or when it is empty."""
    maker = sf.manufacturer
    if not maker or sf.model_name.startswith(maker + " "):
        return f"{sf.model_name} (Resurrect)"
    return f"{maker} {sf.model_name} (Resurrect)"


def file_name(sf: SettingsFile, recipe_id: str) -> str:
    """Resurrect-<id>-<model>.ppd.gz. Raises Stop when <model> is empty."""
    model = sf.model_name
    prefix = sf.manufacturer + " "
    if sf.manufacturer and model.startswith(prefix):
        model = model[len(prefix):]
    model = _NOT_NAME.sub("-", model).strip("-")
    if not model:
        raise Stop(
            STEP,
            f"{sf.name}: the *ModelName {sf.model_name!r} gives no file name "
            "(it has no ASCII letters or digits)",
        )
    return f"Resurrect-{recipe_id}-{model}.ppd.gz"


def _rewrite_filter(line: bytes, program: str, installed: str) -> bytes:
    """Replace the last word of the quoted value with ``installed``."""
    ending = line_ending(line)
    text = _strip_ending(line).decode("latin-1")
    open_q = text.index('"', text.index(":"))
    close_q = text.index('"', open_q + 1)
    inner = text[open_q + 1:close_q]
    end = len(inner.rstrip())
    start = end - len(program)
    if inner[start:end] != program:  # read() found this program; a safeguard
        raise ValueError(f"program {program!r} not at the end of {inner!r}")
    inner = inner[:start] + installed + inner[end:]
    text = text[: open_q + 1] + inner + text[close_q:]
    return text.encode("latin-1") + ending


def rewrite(sf: SettingsFile, installed: str) -> bytes:
    """The file with its *cupsFilter, *cupsFilter2 and *NickName lines
    rewritten. Every other line is kept byte for byte."""
    lines = list(sf.lines)
    for f in sf.filters:
        lines[f.index] = _rewrite_filter(lines[f.index], f.program, installed)
    old = lines[sf.nick_name_index]
    new = f'*NickName: "{use_name(sf)}"'.encode("latin-1")
    lines[sf.nick_name_index] = new + line_ending(old)
    return b"".join(lines)


def gzip_bytes(data: bytes) -> bytes:
    """Gzip with no file name and a fixed time: the same input gives the
    same bytes."""
    out = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=out, mtime=0,
                       compresslevel=9) as gz:
        gz.write(data)
    return out.getvalue()


def prepare(kept: List[SettingsFile], recipe_id: str,
            installed: str) -> List[Prepared]:
    """Rewrite, name and gzip every kept file. ``installed`` is the
    installed Filter name, <install_base>-<package_version>. Raises Stop
    when two files get one name."""
    result = []
    seen = {}
    for sf in kept:
        name = file_name(sf, recipe_id)
        if name in seen:
            raise Stop(
                STEP,
                f"{seen[name]} and {sf.name} would both be installed as {name}",
            )
        seen[name] = sf.name
        data = rewrite(sf, installed)
        result.append(Prepared(
            source=sf.name,
            hand_written=sf.hand_written,
            file_name=name,
            use_name=use_name(sf),
            model_name=sf.model_name,
            manufacturer=sf.manufacturer,
            product=sf.product,
            device_id=sf.device_id,
            data=data,
            gz=gzip_bytes(data),
            maker_fix_reason=sf.maker_fix_reason,
        ))
    return result
