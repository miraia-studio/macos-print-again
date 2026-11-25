from __future__ import annotations

# The Capture_Tool: ask one real printer for its identity over IPP and PJL,
# remove identifying values, and save the replies as a Profile.
#
#   python3 -m fakeprinter.capture <address> [--pjl-port N] [--ipp-port N]
#                                  [--yes] [--output PATH] [--overwrite]
#                                  [--debug]
#
# Order of work (design.md, "fakeprinter/capture.py: the Capture_Tool"):
#   1. file-exists check for --output, before anything is sent
#   2. IPP query through system.run                 (task 5.3)
#   3. PJL notice and confirmation                  (task 5.4)
#   4. PJL queries                                  (task 5.4)
#   5. stop if nothing was received                 (task 5.5)
#   6. build the Profile                            (task 5.5)
#   7. redact; default path from the redacted model, exists check (task 5.5)
#   8. print removals, warn, save                   (task 5.5)

import argparse
import datetime
import getpass
import json
import re
import socket
import sys
import time
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Sequence

from fakeprinter.profile import (
    Failure,
    IppAttempt,
    Profile,
    ProfileError,
    _pagecount_digit_run,
    default_profile_path,
    profile_file_name,
    save,
)
from fakeprinter.redact import redact_profile
from resurrect import system

DEFAULT_PJL_PORT = 9100
DEFAULT_IPP_PORT = 631

# URI paths and IPP versions in the order they are tried. On each path,
# 2.0 comes first; 1.1 is tried only when 2.0 on that path did not answer.
# "/ipp" is tried only when no attempt on "/ipp/print" answered.
IPP_PATHS = ("/ipp/print", "/ipp")
IPP_VERSIONS = ("2.0", "1.1")
IPP_TIMEOUT = 30          # seconds, the limit given to system.run
IPPTOOL_TIMEOUT = "10"    # seconds, ipptool -T
IPP_REQUEST_FILE = Path(__file__).resolve().parent / "get-printer-attributes.test"

# An attribute line of `ipptool -tv`: "<spaces><name> (<type>) = <value>".
# Same form as rule 1 in redact.py, so a line that counts here is also a
# line that redaction recognises. The value is the rest of the line,
# without the line ending.
_IPP_LINE = re.compile(
    r"^ *(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*) \([^()\r\n]+\) = "
    r"(?P<v>[^\n]*[^\r\n])(?=\r?(?:\n|\Z))",
    re.MULTILINE,
)

# The status line of the reply in `ipptool -tv` output:
# "<spaces>status-code = <value> (<value>)". `ipptool -tv` first prints the
# attributes of the request it sends, so attribute lines alone do not show
# that the printer answered. Only this line comes from the reply.
# "p" is the text inside the parentheses after the value, up to the last
# ")" on the line, when there is one.
_STATUS_CODE = re.compile(
    r"^ *status-code = (?P<v>[^\s(]+)[ \t]*(?:\((?P<p>[^\r\n]*)\))?",
    re.MULTILINE,
)

# The line ipptool prints when it sent no request or got nothing back. The
# status-code that follows it was filled in by ipptool, not by the printer.
_RECEIVED_NOTHING = re.compile(
    r"^[ \t]*RECEIVED: 0 bytes in response[ \t]*\r?$", re.MULTILINE)

# Characters that may not appear in <address>. Whitespace is checked separately.
_ADDRESS_FORBIDDEN = "/@?#"
# Brackets get their own message: the tool adds them for an IPv6 address.
_ADDRESS_BRACKETS = "[]"

# PJL. Each query is sent on its own connection as exactly
# UEL + "@PJL\r\n" + "@PJL " + key + "\r\n" + UEL. Nothing else is ever sent.
UEL = b"\x1b%-12345X"
FORM_FEED = b"\x0c"
# (key, label) in the order sent. The label is used in printed messages.
PJL_QUERIES = (
    ("INFO ID", "INFO ID"),
    ("INFO STATUS", "INFO STATUS 1"),
    ("INFO STATUS", "INFO STATUS 2"),
    ("INFO PAGECOUNT", "INFO PAGECOUNT"),
)
PJL_PROMPT = "Send the PJL queries? [y/N] "
PJL_DECLINED_REASON = "the person declined the PJL queries"

PJL_CLOSED_REASON = "the printer closed the connection without sending a reply"
# Followed by the OS error text, for a reset or a failed send with no reply.
PJL_CONNECTION_ERROR_REASON = "connection error"

NOTHING_RECEIVED = "The printer did not answer over IPP or PJL. No profile was saved."
INTERRUPTED = "Stopped by Ctrl-C."
NOTHING_REMOVED = "No identifying values were found."
PAGECOUNT_WARNING = (
    "Warning: the PJL INFO PAGECOUNT reply does not contain exactly one "
    "number. The fake printer will refuse to load this profile."
)
REMINDER = (
    "Read the profile before you commit it. Make sure it contains nothing "
    "that identifies your printer or your network."
)


def profiles_dir() -> Path:
    """The directory for Profiles saved without --output.

    Looked up at call time, so tests patch ``fakeprinter.capture.profiles_dir``
    to point at a temporary directory.
    """
    return default_profile_path().parent


def _address(value: str) -> str:
    """argparse type for <address>: a hostname, IPv4 or IPv6 address."""
    if value == "":
        raise argparse.ArgumentTypeError("the address must not be empty")
    if value.startswith("-"):
        raise argparse.ArgumentTypeError(
            f"the address must not start with '-': {value!r}"
        )
    for char in value:
        if char.isspace():
            raise argparse.ArgumentTypeError(
                f"the address must not contain whitespace: {value!r}"
            )
        if char in _ADDRESS_FORBIDDEN:
            raise argparse.ArgumentTypeError(
                f"the address must not contain {char!r}: {value!r}"
            )
        if char in _ADDRESS_BRACKETS:
            raise argparse.ArgumentTypeError(
                f"the address must not contain '[' or ']'; give an IPv6 "
                f"address without brackets: {value!r}"
            )
    return value


def _port(value: str) -> int:
    """argparse type for --pjl-port and --ipp-port: an integer from 1 to 65535."""
    try:
        number = int(value, 10)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"the port must be a whole number from 1 to 65535: {value!r}"
        ) from None
    if not 1 <= number <= 65535:
        raise argparse.ArgumentTypeError(
            f"the port must be from 1 to 65535: {value!r}"
        )
    return number


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python3 -m fakeprinter.capture",
        description=(
            "Ask one printer for its identity with read-only IPP and PJL "
            "queries, remove identifying values, and save the replies as a "
            "profile for the fake printer. No print data is sent."
        ),
    )
    parser.add_argument(
        "address",
        type=_address,
        help="hostname, IPv4 address or IPv6 address of the printer",
    )
    parser.add_argument(
        "--pjl-port",
        type=_port,
        default=DEFAULT_PJL_PORT,
        metavar="N",
        help=f"TCP port for the PJL queries (default {DEFAULT_PJL_PORT})",
    )
    parser.add_argument(
        "--ipp-port",
        type=_port,
        default=DEFAULT_IPP_PORT,
        metavar="N",
        help=f"TCP port in the IPP URI (default {DEFAULT_IPP_PORT})",
    )
    parser.add_argument(
        "--yes",
        action="store_true",
        help="send the PJL queries without asking first",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        metavar="PATH",
        help="where to save the profile (default: fakeprinter/profiles/<model>.json)",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="replace the profile file if it already exists",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="show a Python traceback when an error happens",
    )
    return parser


def target_exists(path: Path, overwrite: bool) -> bool:
    """Print the "File exists" message and return True if ``path`` must not be written.

    Used before any query for --output (step 1) and for the default path
    chosen from the model (step 7).
    """
    if overwrite or not path.exists():
        return False
    print(f"Profile already exists: {path}", file=sys.stderr)
    print(
        "Use --overwrite to replace it, or --output <path> to choose another path.",
        file=sys.stderr,
    )
    return True


@dataclass
class IppResult:
    """What the IPP step hands to the build step (task 5.5)."""
    version: str | None                # the version that answered, or None
    path: str | None                   # the URI path that answered, or None
    layout_recognised: bool | None     # True, False or None, as ipp_layout_recognised
    attempts: list[IppAttempt]
    output: bytes | None               # stored stdout, never empty bytes
    failures: list[Failure]            # part "ipp", query = "<path> <version>"
    model: str | None


def ipp_uri(address: str, port: int, path: str) -> str:
    """ipp://<host>:<port>/<path without leading slash>. Brackets an IPv6 host.

    The port is always written, also when it is 631.
    """
    host = f"[{address}]" if ":" in address else address
    return f"ipp://{host}:{port}/{path.lstrip('/')}"


def ipptool_args(address: str, port: int, path: str, version: str) -> list[str]:
    """The ipptool argument list for one attempt."""
    return [
        "ipptool", "-tv", "-V", version, "-T", IPPTOOL_TIMEOUT,
        ipp_uri(address, port, path), str(IPP_REQUEST_FILE),
    ]


def status_codes(stdout: bytes) -> list[str]:
    """The values of every status-code line in stdout, in order."""
    return [m.group("v") for m in _STATUS_CODE.finditer(stdout.decode("latin-1"))]


def _first_status_parentheses(stdout: bytes) -> str | None:
    """The text inside the parentheses on the first status-code line, or None."""
    match = _STATUS_CODE.search(stdout.decode("latin-1"))
    if match is None or match.group("p") is None:
        return None
    text = match.group("p").strip()
    return text or None


def received_nothing(stdout: bytes) -> bool:
    """True if stdout has the line "RECEIVED: 0 bytes in response"."""
    return _RECEIVED_NOTHING.search(stdout.decode("latin-1")) is not None


def has_answered(stdout: bytes) -> bool:
    """The "answered" rule: a status-code value starts with "successful-ok"."""
    return any(code.startswith("successful-ok") for code in status_codes(stdout))


def _last_stderr_line(stderr: bytes) -> str | None:
    """The last line of stderr that is not empty, without surrounding whitespace."""
    for line in reversed(stderr.decode("latin-1").split("\n")):
        line = line.strip()
        if line:
            return line
    return None


def _no_answer_reason(result: system.CommandResult) -> str:
    """Failure reason for an attempt that ran but did not answer.

    When stdout has the line "RECEIVED: 0 bytes in response", ipptool sent
    no request or got nothing back and filled in the status-code itself, so
    the reason says there was no reply and adds the text in parentheses of
    the first status-code line, if any. Otherwise, with a status-code line,
    the reason names its first value. Without one, it says whether ipptool
    printed anything on stdout.
    """
    codes = status_codes(result.stdout)
    if received_nothing(result.stdout):
        text = (f"ipptool exited with status {result.returncode} "
                f"and got no reply from the printer")
        parentheses = _first_status_parentheses(result.stdout)
        if parentheses is not None:
            text = f"{text} ({parentheses})"
    elif codes:
        text = (f"ipptool exited with status {result.returncode} "
                f"and the printer replied with status-code {codes[0]}")
    elif result.stdout:
        text = (f"ipptool exited with status {result.returncode} "
                f"and printed no status-code line")
    else:
        text = (f"ipptool exited with status {result.returncode} "
                f"and printed nothing on standard output")
    last = _last_stderr_line(result.stderr)
    return text if last is None else f"{text}: {last}"


def read_model(output: bytes) -> str | None:
    """The model from the IPP output of the attempt that answered.

    The MFG and MDL values of the first printer-device-id line, joined by a
    space; otherwise the first printer-make-and-model value; otherwise None.
    If only one of MFG and MDL is present, that one value is the model.
    """
    text = output.decode("latin-1")
    device_id = None
    make_and_model = None
    for match in _IPP_LINE.finditer(text):
        name = match.group("name")
        if name == "printer-device-id" and device_id is None:
            device_id = match.group("v")
        elif name == "printer-make-and-model" and make_and_model is None:
            make_and_model = match.group("v")
    if device_id is not None:
        values = {}
        for item in device_id.split(";"):
            key, sep, value = item.partition(":")
            key = key.strip().upper()
            if sep and key in ("MFG", "MDL") and key not in values:
                values[key] = value.strip()
        parts = [values[key] for key in ("MFG", "MDL") if values.get(key)]
        if parts:
            return " ".join(parts)
    if make_and_model is not None and make_and_model.strip():
        return make_and_model.strip()
    return None


def query_ipp(address: str, port: int = DEFAULT_IPP_PORT) -> IppResult:
    """Step 2: run ipptool on the paths and versions in IPP_PATHS and IPP_VERSIONS.

    The order is /ipp/print 2.0, /ipp/print 1.1, /ipp 2.0, /ipp 1.1. The
    query stops at the first attempt that answered, so 1.1 on a path is
    tried only when 2.0 on that path did not answer, and /ipp only when no
    attempt on /ipp/print answered. At most four ipptool calls.

    An attempt answered when its stdout has a status-code line whose value
    starts with "successful-ok" (has_answered).

    Prints the IPP messages from design.md and returns the stored data.
    """
    print(f"Querying {address} over IPP with ipptool.")
    attempts: list[IppAttempt] = []
    failures: list[Failure] = []
    answered: int | None = None          # index into attempts
    first_output: int | None = None      # first attempt that wrote stdout
    outputs: list[bytes] = []            # stdout per attempt, b"" for CommandError

    for path in IPP_PATHS:
        for version in IPP_VERSIONS:
            label = f"{path} {version}"
            try:
                result = system.run(ipptool_args(address, port, path, version),
                                    timeout=IPP_TIMEOUT)
            except system.CommandError as exc:
                reason = str(exc) or type(exc).__name__
                attempts.append(IppAttempt(version=version, path=path,
                                           exit_status=None, stored=False))
                outputs.append(b"")
                failures.append(Failure(part="ipp", query=label, reason=reason))
                print(f"IPP {label}: no successful reply ({reason}).")
                continue
            attempts.append(IppAttempt(version=version, path=path,
                                       exit_status=result.returncode,
                                       stored=False))
            outputs.append(result.stdout)
            if has_answered(result.stdout):
                answered = len(attempts) - 1
                break
            if result.stdout and first_output is None:
                first_output = len(attempts) - 1
            reason = _no_answer_reason(result)
            failures.append(Failure(part="ipp", query=label, reason=reason))
            print(f"IPP {label}: no successful reply ({reason}).")
        if answered is not None:
            break

    if answered is not None:
        attempt = attempts[answered]
        attempt.stored = True
        output = outputs[answered]
        print(f"IPP {attempt.path} {attempt.version}: received {len(output)} "
              f"bytes (ipptool exit status {attempt.exit_status}).")
        return IppResult(version=attempt.version, path=attempt.path,
                         layout_recognised=True, attempts=attempts,
                         output=output, failures=failures,
                         model=read_model(output))

    if first_output is not None:
        attempt = attempts[first_output]
        attempt.stored = True
        output = outputs[first_output]
        print(f"IPP: no attempt got a successful reply. Stored the IPP "
              f"{attempt.path} {attempt.version} output ({len(output)} bytes). "
              f"Check the profile by hand.")
        return IppResult(version=None, path=None, layout_recognised=False,
                         attempts=attempts, output=output, failures=failures,
                         model=None)

    print("IPP: no output from ipptool. No IPP data was stored.")
    return IppResult(version=None, path=None, layout_recognised=None,
                     attempts=attempts, output=None, failures=failures,
                     model=None)


@dataclass
class PjlResult:
    """What the PJL step hands to the build step (task 5.5)."""
    pjl_id: bytes | None = None
    pjl_status: list[bytes] = field(default_factory=list)   # in the order received
    pjl_pagecount: bytes | None = None
    failures: list[Failure] = field(default_factory=list)   # part "pjl"

    @property
    def received(self) -> bool:
        """True if at least one PJL reply was stored."""
        return (self.pjl_id is not None or bool(self.pjl_status)
                or self.pjl_pagecount is not None)


def _seconds(value: float) -> str:
    """A number of seconds for messages: 5.0 -> "5", 0.5 -> "0.5"."""
    if value == int(value):
        return str(int(value))
    return repr(float(value))


def _os_error_text(exc: OSError) -> str:
    return exc.strerror or str(exc) or type(exc).__name__


def pjl_query_bytes(key: str) -> bytes:
    """The exact bytes sent for one INFO_Query."""
    return UEL + b"@PJL\r\n" + b"@PJL " + key.encode("ascii") + b"\r\n" + UEL


def read_reply(
    conn: socket.socket,
    settle: float,
    idle: float,
    first_byte: float,
    total: float,
) -> tuple[bytes, bool, OSError | None]:
    """Read one PJL reply. Return every byte received, unchanged, whether
    reading stopped because the peer closed the connection, and the
    connection error that stopped reading, or None.

    Stops at the first of: the peer closes; a form feed was received and
    then nothing arrives for ``settle`` seconds; bytes were received, no
    form feed, and nothing arrives for ``idle`` seconds; no byte within
    ``first_byte`` seconds; ``total`` seconds since the query was sent.
    A connection error, such as a reset, also stops reading; bytes before
    it are kept.
    """
    start = time.monotonic()
    end_total = start + total
    received = bytearray()
    form_feed_seen = False
    closed = False
    error: OSError | None = None
    last_byte = start
    while True:
        if not received:
            wait_until = start + first_byte
        elif form_feed_seen:
            wait_until = last_byte + settle
        else:
            wait_until = last_byte + idle
        wait_until = min(wait_until, end_total)
        remaining = wait_until - time.monotonic()
        if remaining <= 0:
            break
        conn.settimeout(remaining)
        try:
            chunk = conn.recv(65536)
        except socket.timeout:
            continue          # the next pass sees remaining <= 0 and stops
        except OSError as exc:
            error = exc
            break
        if not chunk:
            closed = True
            break
        received += chunk
        last_byte = time.monotonic()
        if FORM_FEED in chunk:
            form_feed_seen = True
    return bytes(received), closed, error


def confirm_pjl(address: str, port: int, yes: bool) -> bool:
    """Step 3: print the notice and ask, unless ``yes``. True means send."""
    print(f"Next: send read-only PJL queries (INFO ID, INFO STATUS twice, "
          f"INFO PAGECOUNT) to {address} port {port}.")
    print("A printer that does not understand PJL may print the query text on paper.")
    if yes:
        print("Sending the PJL queries (--yes was given).")
        return True
    try:
        answer = input(PJL_PROMPT)
    except EOFError:
        print()               # end the prompt line
        return False
    except KeyboardInterrupt:
        print()               # end the prompt line; main prints the message
        raise
    return answer.strip().lower() in ("y", "yes")


def query_pjl(
    address: str,
    port: int,
    yes: bool,
    settle: float,
    idle: float,
    first_byte: float,
    total: float,
) -> PjlResult:
    """Steps 3 and 4: confirmation, then the four PJL queries.

    Each query uses its own connection. A connect failure is recorded and
    the remaining queries are skipped. Prints the PJL messages from design.md.
    """
    result = PjlResult()
    if not confirm_pjl(address, port, yes):
        print("PJL queries skipped.")
        result.failures.append(
            Failure(part="pjl", query=None, reason=PJL_DECLINED_REASON))
        return result

    no_reply_reason = f"no reply within {_seconds(min(first_byte, total))} seconds"
    for key, label in PJL_QUERIES:
        try:
            conn = socket.create_connection((address, port), timeout=first_byte)
        except OSError as exc:
            text = _os_error_text(exc)
            print(f"PJL: cannot connect to {address} port {port} ({text}). "
                  f"Skipping the PJL queries.")
            result.failures.append(
                Failure(part="pjl", query=None, reason=f"cannot connect: {text}"))
            return result
        closed = False
        error: OSError | None = None
        try:
            try:
                conn.sendall(pjl_query_bytes(key))
            except OSError as exc:
                reply, error = b"", exc
            else:
                reply, closed, error = read_reply(conn, settle, idle,
                                                  first_byte, total)
        finally:
            conn.close()

        if not reply:
            if error is not None:
                reason = f"{PJL_CONNECTION_ERROR_REASON}: {_os_error_text(error)}"
            elif closed:
                reason = PJL_CLOSED_REASON
            else:
                reason = no_reply_reason
            print(f"PJL {label}: no reply ({reason}).")
            result.failures.append(Failure(part="pjl", query=key, reason=reason))
            continue
        print(f"PJL {label}: received {len(reply)} bytes.")
        if key == "INFO ID":
            result.pjl_id = reply
        elif key == "INFO STATUS":
            result.pjl_status.append(reply)
        else:
            result.pjl_pagecount = reply
    return result


def capture(
    args: argparse.Namespace,
    settle: float = 0.5,
    idle: float = 2.0,
    first_byte: float = 5.0,
    total: float = 15.0,
) -> int:
    """Run the Capture_Tool with parsed arguments and return the exit status.

    ``settle``, ``idle``, ``first_byte`` and ``total`` are the PJL reply
    timeouts in seconds from design.md. Tests pass short values.
    """
    # Step 1: nothing is sent when --output names an existing file.
    if args.output is not None and target_exists(args.output, args.overwrite):
        return 1

    # Step 2: the IPP query.
    ipp = query_ipp(args.address, args.ipp_port)

    # Steps 3 and 4: PJL notice, confirmation and queries.
    pjl = query_pjl(args.address, args.pjl_port, args.yes,
                    settle, idle, first_byte, total)

    # Step 5: stored IPP output counts as a reply, also the stored output of
    # an attempt that did not answer (1.6).
    if ipp.output is None and not pjl.received:
        print(NOTHING_RECEIVED, file=sys.stderr)
        return 1

    # Step 6: build the Profile. PJL replies are not parsed here.
    profile = Profile(
        model=ipp.model,
        captured=datetime.datetime.now(datetime.timezone.utc).date().isoformat(),
        failures=ipp.failures + pjl.failures,
        ipp_version=ipp.version,
        ipp_path=ipp.path,
        ipp_layout_recognised=ipp.layout_recognised,
        ipp_attempts=ipp.attempts,
        ipp_output=ipp.output,
        pjl_id=pjl.pjl_id,
        pjl_status=pjl.pjl_status,
        pjl_pagecount=pjl.pjl_pagecount,
    )

    # Redaction runs before the path is chosen, so the default file name is
    # built from the redacted model. The user name and home directory are
    # read now, so tests can patch getpass.getuser and Path.home.
    redacted, removals = redact_profile(
        profile, args.address, getpass.getuser(), str(Path.home()))

    # Step 7: the default path comes from the redacted model. The removals
    # are printed only after this check, so nothing is reported as removed
    # when no file is written.
    if args.output is not None:
        path = args.output
    else:
        path = profiles_dir() / profile_file_name(redacted.model)
        if target_exists(path, args.overwrite):
            return 1

    # Step 8: report the removals, warn, save.
    if removals:
        for removal in removals:
            print(f"Removed {json.dumps(removal.value)} from {removal.where}.")
    else:
        print(NOTHING_REMOVED)

    if redacted.pjl_pagecount is not None:
        try:
            _pagecount_digit_run(redacted.pjl_pagecount)
        except ProfileError:
            print(PAGECOUNT_WARNING)

    try:
        save(redacted, path, overwrite=args.overwrite)
    except FileExistsError:
        # Created by someone else after the check above.
        target_exists(path, args.overwrite)
        return 1
    except OSError as exc:
        print(f"Cannot save profile {path}: {_os_error_text(exc)}.",
              file=sys.stderr)
        return 1

    print(f"Saved profile: {path}")
    print(REMINDER)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Parse the arguments, run the capture, and return the exit status.

    Invalid arguments make argparse exit with status 2. Ctrl-C gives one
    line and status 1, without a traceback. Every other exception gives a
    short message and status 1, with the traceback only when --debug is
    given.
    """
    args = build_parser().parse_args(argv)
    try:
        return capture(args)
    except KeyboardInterrupt:
        print(INTERRUPTED, file=sys.stderr)
        return 1
    except Exception as exc:
        if args.debug:
            traceback.print_exc()
        message = str(exc) or type(exc).__name__
        print(f"Error: {message}", file=sys.stderr)
        if not args.debug:
            print("Run again with --debug to see the details.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
