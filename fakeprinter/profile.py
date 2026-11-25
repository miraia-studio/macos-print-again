from __future__ import annotations

# Profile data and the helpers that turn stored bytes into JSON text and back.
#
# Every stored reply is bytes. In the Profile file each byte becomes the
# character with the same code point (latin-1), so every byte value from 0 to
# 255 survives the round trip.

import json
import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path

PJL_KEYS = ("INFO ID", "INFO STATUS", "INFO PAGECOUNT")

DEFAULT_PROFILE_NAME = "brother-dcp-1610w.json"
UNKNOWN_PROFILE_NAME = "unknown-printer.json"

_UNSAFE_RUN = re.compile(r"[^a-z0-9]+")
_NAME_LIMIT = 64

_DIGIT_RUN = re.compile(rb"[0-9]+")


@dataclass
class Failure:
    part: str                 # "ipp" or "pjl"
    query: str | None         # a PJL key, an IPP attempt as "<path> <version>" (e.g. "/ipp/print 2.0"), or None for the whole part
    reason: str


@dataclass
class IppAttempt:
    version: str              # "2.0" or "1.1"
    path: str                 # "/ipp/print" or "/ipp"; the path only, never the host
    exit_status: int | None   # ipptool exit status, or None if ipptool could not run or timed out
    stored: bool              # True for the one attempt whose stdout is the stored IPP output


@dataclass
class Profile:
    model: str | None
    captured: str             # UTC date, YYYY-MM-DD
    failures: list[Failure]
    ipp_version: str | None   # the IPP version of the attempt that answered, or None
    ipp_path: str | None      # the path of the attempt that answered, or None
    ipp_layout_recognised: bool | None  # True: answered; False: output stored, no attempt answered; None: no output
    ipp_attempts: list[IppAttempt]
    ipp_output: bytes | None  # None when no attempt wrote stdout; never empty bytes
    pjl_id: bytes | None
    pjl_status: list[bytes]
    pjl_pagecount: bytes | None

    def pagecount_reply(self, jobs: int) -> bytes | None:
        """Return the stored PAGECOUNT reply with its number raised by ``jobs``.

        The number is the single run of ASCII digits in the stored reply. It
        is replaced by the stored number plus ``jobs``, left-padded with zeros
        to the original run length. No other byte changes. The run grows when
        the sum needs more digits. Returns None when no reply is stored.

        Raises ProfileError if the stored reply does not contain exactly one
        run of digits. from_json refuses such a Profile, so this only happens
        for a Profile built directly.
        """
        if self.pjl_pagecount is None:
            return None
        reply = self.pjl_pagecount
        run = _pagecount_digit_run(reply)
        digits = run.group()
        number = str(int(digits) + jobs).zfill(len(digits)).encode("ascii")
        return reply[:run.start()] + number + reply[run.end():]


class ProfileError(Exception):
    """The Profile cannot be read or is not a valid Profile.

    The message has the form "<field>: <problem>" for invalid content.
    For text that is not JSON, the message is
    "not valid JSON (line <line>, column <column>)" and the attributes
    ``line`` and ``column`` are set. Otherwise both are None.
    """

    line: int | None = None
    column: int | None = None


def _pagecount_digit_run(reply: bytes) -> re.Match:
    """Return the single run of ASCII digits in a PAGECOUNT reply.

    Raises ProfileError if the reply does not contain exactly one run.
    """
    runs = list(_DIGIT_RUN.finditer(reply))
    if len(runs) != 1:
        raise ProfileError(
            "pjl.INFO PAGECOUNT: must contain exactly one decimal number, "
            f"found {len(runs)}"
        )
    return runs[0]


def bytes_to_text(data: bytes) -> str:
    """Map each byte to the character with the same code point."""
    return data.decode("latin-1")


def text_to_bytes(text: str, where: str) -> bytes:
    """Reverse bytes_to_text.

    Raises ProfileError naming ``where`` if a character is above code point 255.
    """
    try:
        return text.encode("latin-1")
    except UnicodeEncodeError as exc:
        char = text[exc.start]
        raise ProfileError(
            f"{where}: contains the character U+{ord(char):04X} at position "
            f"{exc.start}, which is above code point 255"
        ) from None


def bytes_to_lines(data: bytes) -> list[str]:
    """Split after every LF byte and decode each part with latin-1.

    Each part keeps its own line ending (LF or CR LF). A bare CR or a form
    feed does not end a line. The last part may have no line ending. Empty
    data gives an empty list. str.splitlines is not used, because it also
    splits at CR, form feed and other characters.
    """
    lines = []
    start = 0
    while start < len(data):
        end = data.find(b"\n", start)
        if end == -1:
            lines.append(bytes_to_text(data[start:]))
            break
        lines.append(bytes_to_text(data[start:end + 1]))
        start = end + 1
    return lines


def lines_to_bytes(lines: list[str], where: str) -> bytes:
    """Join the lines and encode with latin-1, the reverse of bytes_to_lines.

    Raises ProfileError naming ``where`` if a character is above code point 255.
    """
    return text_to_bytes("".join(lines), where)


FORMAT_VERSION = 2

_FORMAT_1_MESSAGE = (
    "format: version 1 is no longer supported; capture the profile again "
    "with python3 -m fakeprinter.capture"
)

_IPP_VERSIONS = ("2.0", "1.1")
_IPP_PATHS = ("/ipp/print", "/ipp")
_FAILURE_PARTS = ("ipp", "pjl")


def to_json(profile: Profile) -> str:
    """Encode a Profile as the text of a Profile file.

    Keys follow the order in design.md. The text is pure ASCII, indented by
    2, and ends with a newline. INFO ID and INFO PAGECOUNT are left out when
    not stored. INFO STATUS is always written. Empty or missing IPP output is
    written as null.
    """
    pjl: dict = {}
    if profile.pjl_id is not None:
        pjl["INFO ID"] = bytes_to_text(profile.pjl_id)
    pjl["INFO STATUS"] = [bytes_to_text(reply) for reply in profile.pjl_status]
    if profile.pjl_pagecount is not None:
        pjl["INFO PAGECOUNT"] = bytes_to_text(profile.pjl_pagecount)

    document = {
        "format": FORMAT_VERSION,
        "metadata": {
            "model": profile.model,
            "captured": profile.captured,
            "failures": [
                {"part": f.part, "query": f.query, "reason": f.reason}
                for f in profile.failures
            ],
            "ipp_version": profile.ipp_version,
            "ipp_path": profile.ipp_path,
            "ipp_layout_recognised": profile.ipp_layout_recognised,
            "ipp_attempts": [
                {"version": a.version, "path": a.path,
                 "exit_status": a.exit_status, "stored": a.stored}
                for a in profile.ipp_attempts
            ],
        },
        "ipp": {
            "output": bytes_to_lines(profile.ipp_output) if profile.ipp_output else None,
        },
        "pjl": pjl,
    }
    return json.dumps(document, indent=2, ensure_ascii=True) + "\n"


def _is_int(value: object) -> bool:
    # bool is a subclass of int in Python, but true and false are not integers in JSON.
    return isinstance(value, int) and not isinstance(value, bool)


def _require(obj: dict, key: str, where: str) -> object:
    if key not in obj:
        raise ProfileError(f"{where}: is missing")
    return obj[key]


def _object(value: object, where: str) -> dict:
    if not isinstance(value, dict):
        raise ProfileError(f"{where}: must be an object")
    return value


def _list(value: object, where: str) -> list:
    if not isinstance(value, list):
        raise ProfileError(f"{where}: must be a list")
    return value


def _string(value: object, where: str) -> str:
    if not isinstance(value, str):
        raise ProfileError(f"{where}: must be a string")
    return value


def _string_or_null(value: object, where: str) -> str | None:
    if value is not None and not isinstance(value, str):
        raise ProfileError(f"{where}: must be a string or null")
    return value


def _reply(value: object, where: str) -> bytes:
    """A stored reply: a non-empty string with no code point above 255."""
    if not isinstance(value, str):
        raise ProfileError(f"{where}: must be a string")
    if value == "":
        raise ProfileError(f"{where}: must not be empty")
    return text_to_bytes(value, where)


def _failures(value: object) -> list[Failure]:
    where = "metadata.failures"
    items = _list(value, where)
    failures = []
    for index, item in enumerate(items):
        item_where = f"{where}[{index}]"
        item = _object(item, item_where)
        part = _string(_require(item, "part", f"{item_where}.part"), f"{item_where}.part")
        if part not in _FAILURE_PARTS:
            raise ProfileError(f'{item_where}.part: must be "ipp" or "pjl"')
        query = _string_or_null(
            _require(item, "query", f"{item_where}.query"), f"{item_where}.query"
        )
        reason = _string(
            _require(item, "reason", f"{item_where}.reason"), f"{item_where}.reason"
        )
        failures.append(Failure(part=part, query=query, reason=reason))
    return failures


def _ipp_attempts(value: object) -> list[IppAttempt]:
    where = "metadata.ipp_attempts"
    items = _list(value, where)
    attempts = []
    for index, item in enumerate(items):
        item_where = f"{where}[{index}]"
        item = _object(item, item_where)
        version = _require(item, "version", f"{item_where}.version")
        if version not in _IPP_VERSIONS:
            raise ProfileError(f'{item_where}.version: must be "2.0" or "1.1"')
        path = _require(item, "path", f"{item_where}.path")
        if path not in _IPP_PATHS:
            raise ProfileError(f'{item_where}.path: must be "/ipp/print" or "/ipp"')
        exit_status = _require(item, "exit_status", f"{item_where}.exit_status")
        if exit_status is not None and not _is_int(exit_status):
            raise ProfileError(f"{item_where}.exit_status: must be an integer or null")
        stored = _require(item, "stored", f"{item_where}.stored")
        if not isinstance(stored, bool):
            raise ProfileError(f"{item_where}.stored: must be true or false")
        attempts.append(IppAttempt(
            version=version, path=path, exit_status=exit_status, stored=stored
        ))
    return attempts


def _ipp_output(value: object) -> bytes | None:
    where = "ipp.output"
    if value is None:
        return None
    if not isinstance(value, list) or not value:
        raise ProfileError(f"{where}: must be null or a non-empty list of non-empty strings")
    last = len(value) - 1
    for index, line in enumerate(value):
        line_where = f"{where}[{index}]"
        if not isinstance(line, str) or line == "":
            raise ProfileError(f"{line_where}: must be a non-empty string")
        if index != last and not line.endswith("\n"):
            raise ProfileError(f"{line_where}: must end with LF, because it is not the last line")
        # Checked per line so the message names the line with the bad character.
        text_to_bytes(line, line_where)
    return lines_to_bytes(value, where)


def _check_ipp_combination(
    recognised: bool | None,
    version: str | None,
    path: str | None,
    attempts: list[IppAttempt],
    output: bytes | None,
) -> None:
    """Refuse IPP fields that disagree, following the valid combinations in design.md."""
    stored = [a for a in attempts if a.stored]
    if output is not None and len(stored) != 1:
        raise ProfileError(
            "metadata.ipp_attempts: exactly one attempt must have stored true when "
            f"ipp.output is not null, found {len(stored)}"
        )
    field = "metadata.ipp_layout_recognised"
    if recognised is True:
        if output is None:
            raise ProfileError(f"{field}: is true but ipp.output is null")
        if version is None:
            raise ProfileError(f"{field}: is true but metadata.ipp_version is null")
        if stored[0].version != version:
            raise ProfileError(
                f'{field}: is true but the stored attempt has version "{stored[0].version}" '
                f'and metadata.ipp_version is "{version}"'
            )
        if path is None:
            raise ProfileError(f"{field}: is true but metadata.ipp_path is null")
        if stored[0].path != path:
            raise ProfileError(
                f'{field}: is true but the stored attempt has path "{stored[0].path}" '
                f'and metadata.ipp_path is "{path}"'
            )
    elif recognised is False:
        if output is None:
            raise ProfileError(f"{field}: is false but ipp.output is null")
        if version is not None:
            raise ProfileError(f"{field}: is false but metadata.ipp_version is not null")
        if path is not None:
            raise ProfileError(f"{field}: is false but metadata.ipp_path is not null")
    else:
        if output is not None:
            raise ProfileError(f"{field}: is null but ipp.output is not null")
        if version is not None:
            raise ProfileError(f"{field}: is null but metadata.ipp_version is not null")
        if path is not None:
            raise ProfileError(f"{field}: is null but metadata.ipp_path is not null")
        if stored:
            raise ProfileError(
                f"{field}: is null but {len(stored)} attempt(s) in "
                "metadata.ipp_attempts have stored true"
            )


def from_json(text: str) -> Profile:
    """Decode and validate the text of a Profile file.

    Raises ProfileError with a message naming the field for every rule in
    the "Validation in from_json" list of design.md.
    """
    try:
        document = json.loads(text)
    except json.JSONDecodeError as exc:
        error = ProfileError(f"not valid JSON (line {exc.lineno}, column {exc.colno})")
        error.line = exc.lineno
        error.column = exc.colno
        raise error from None

    if not isinstance(document, dict):
        raise ProfileError("top level: must be an object")

    format_value = _require(document, "format", "format")
    if _is_int(format_value) and format_value == 1:
        raise ProfileError(_FORMAT_1_MESSAGE)
    if not _is_int(format_value) or format_value != FORMAT_VERSION:
        raise ProfileError(f"format: must be {FORMAT_VERSION}")

    metadata = _object(_require(document, "metadata", "metadata"), "metadata")
    ipp = _object(_require(document, "ipp", "ipp"), "ipp")
    pjl = _object(_require(document, "pjl", "pjl"), "pjl")

    # metadata
    model = _string_or_null(
        _require(metadata, "model", "metadata.model"), "metadata.model"
    )
    captured = _string(
        _require(metadata, "captured", "metadata.captured"), "metadata.captured"
    )
    failures = _failures(_require(metadata, "failures", "metadata.failures"))
    ipp_version = _require(metadata, "ipp_version", "metadata.ipp_version")
    if ipp_version is not None and ipp_version not in _IPP_VERSIONS:
        raise ProfileError('metadata.ipp_version: must be "2.0", "1.1" or null')
    ipp_path = _require(metadata, "ipp_path", "metadata.ipp_path")
    if ipp_path is not None and ipp_path not in _IPP_PATHS:
        raise ProfileError('metadata.ipp_path: must be "/ipp/print", "/ipp" or null')
    recognised = _require(
        metadata, "ipp_layout_recognised", "metadata.ipp_layout_recognised"
    )
    if recognised is not None and not isinstance(recognised, bool):
        raise ProfileError("metadata.ipp_layout_recognised: must be true, false or null")
    attempts = _ipp_attempts(_require(metadata, "ipp_attempts", "metadata.ipp_attempts"))

    # ipp
    ipp_output = _ipp_output(_require(ipp, "output", "ipp.output"))
    _check_ipp_combination(recognised, ipp_version, ipp_path, attempts, ipp_output)

    # pjl
    for key in pjl:
        if key not in PJL_KEYS:
            raise ProfileError(
                f"pjl: unknown key {json.dumps(key)}; allowed keys are "
                '"INFO ID", "INFO STATUS" and "INFO PAGECOUNT"'
            )
    pjl_id = None
    if "INFO ID" in pjl:
        pjl_id = _reply(pjl["INFO ID"], "pjl.INFO ID")
    pjl_status = []
    if "INFO STATUS" in pjl:
        status_list = _list(pjl["INFO STATUS"], "pjl.INFO STATUS")
        for index, reply in enumerate(status_list):
            pjl_status.append(_reply(reply, f"pjl.INFO STATUS[{index}]"))
    pjl_pagecount = None
    if "INFO PAGECOUNT" in pjl:
        pjl_pagecount = _reply(pjl["INFO PAGECOUNT"], "pjl.INFO PAGECOUNT")
        _pagecount_digit_run(pjl_pagecount)

    return Profile(
        model=model,
        captured=captured,
        failures=failures,
        ipp_version=ipp_version,
        ipp_path=ipp_path,
        ipp_layout_recognised=recognised,
        ipp_attempts=attempts,
        ipp_output=ipp_output,
        pjl_id=pjl_id,
        pjl_status=pjl_status,
        pjl_pagecount=pjl_pagecount,
    )


def _load_error(path: Path, detail: str) -> ProfileError:
    return ProfileError(f"Cannot load profile {path}: {detail}.")


def load(path: Path) -> Profile:
    """Read and validate a Profile file.

    Raises ProfileError with the full message from the Error Handling table
    in design.md: "Cannot load profile <path>: <problem>." The cause of the
    error is kept in __cause__, so a caller can tell a missing file
    (FileNotFoundError) from other problems. For text that is not JSON, the
    attributes line and column are copied from the error of from_json.
    """
    path = Path(path)
    try:
        data = path.read_bytes()
    except FileNotFoundError as exc:
        raise _load_error(path, "file not found") from exc
    except OSError as exc:
        raise _load_error(path, exc.strerror or str(exc)) from exc

    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise _load_error(
            path, f"not valid UTF-8 text (byte {exc.start})"
        ) from exc

    try:
        return from_json(text)
    except ProfileError as exc:
        error = _load_error(path, str(exc))
        error.line = exc.line
        error.column = exc.column
        raise error from exc


def save(profile: Profile, path: Path, overwrite: bool) -> None:
    """Write a Profile file without ever leaving half a file behind.

    The text of to_json is written to a temporary file in the target
    directory, then moved into place with os.replace. The directory is
    created if it is missing. If the target exists and overwrite is false,
    FileExistsError is raised and nothing is written. If writing fails, the
    temporary file is removed.
    """
    path = Path(path)
    if not overwrite and path.exists():
        raise FileExistsError(f"{path} already exists")
    text = to_json(profile)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    try:
        with os.fdopen(fd, "w", encoding="ascii", newline="") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        # mkstemp creates the file readable by the owner only. A Profile is
        # a normal repository file.
        os.chmod(temp_name, 0o644)
        os.replace(temp_name, path)
    except BaseException:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass
        raise


def default_profile_path() -> Path:
    """The Default_Profile, next to this module in profiles/."""
    return Path(__file__).parent / "profiles" / DEFAULT_PROFILE_NAME


def profile_file_name(model: str | None) -> str:
    """Make a file name from a model name, following design.md.

    Lowercase, replace every run of characters outside a-z and 0-9 with one
    "-", cut to 64 characters, then strip "-" from both ends, add ".json".
    Cutting first means the name never ends in "-". No model or an empty
    result gives "unknown-printer.json".
    """
    if model is None:
        return UNKNOWN_PROFILE_NAME
    stem = _UNSAFE_RUN.sub("-", model.lower())[:_NAME_LIMIT].strip("-")
    if stem == "":
        return UNKNOWN_PROFILE_NAME
    return stem + ".json"
