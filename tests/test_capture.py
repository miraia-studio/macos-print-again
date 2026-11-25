from __future__ import annotations

# Example tests for the Capture_Tool (fakeprinter/capture.py).
#
# No test runs ipptool or contacts a real printer: resurrect.system.run is
# replaced with FakeRun, and the PJL queries go to PjlListener, a small TCP
# listener on 127.0.0.1 with a port chosen by the system. getpass.getuser
# and Path.home return synthetic values. Profiles are written only to a
# temporary directory through --output; fakeprinter.capture.profiles_dir is
# also patched to a temporary directory.

import contextlib
import errno
import io
import json
import os
import socket
import struct
import tempfile
import threading
import time
import unittest
from pathlib import Path
from typing import Sequence
from unittest import mock

import fakeprinter
import fakeprinter.capture
from hypothesis import assume, given, settings
from hypothesis import strategies as st
from fakeprinter.capture import build_parser, capture, ipptool_args, main
from fakeprinter.profile import (Failure, IppAttempt, Profile, ProfileError,
                                 from_json, load, to_json)
from fakeprinter.redact import redact_profile
from fakeprinter.server import FakePrinter
from resurrect import system

# The unpatched function, kept before any test patches it (3.1).
ORIGINAL_PROFILES_DIR = fakeprinter.capture.profiles_dir

# Texts written here from design.md, not imported from fakeprinter.capture,
# so the tests do not depend on the code they check.
UEL = b"\x1b%-12345X"
PLACEHOLDER = "<removed>"
REMINDER = (
    "Read the profile before you commit it. Make sure it contains nothing "
    "that identifies your printer or your network."
)
NOTHING_REMOVED = "No identifying values were found."
PROMPT = "Send the PJL queries? [y/N] "
SKIPPED = "PJL queries skipped."
DECLINED = Failure(part="pjl", query=None,
                   reason="the person declined the PJL queries")
NOTHING_RECEIVED = "The printer did not answer over IPP or PJL. No profile was saved."
EXISTS_HINT = "Use --overwrite to replace it, or --output <path> to choose another path."
RUN_AGAIN = "Run again with --debug to see the details."

# The exact bytes design.md gives for each PJL connection, in order.
SENT_ID = b"\x1b%-12345X@PJL\r\n@PJL INFO ID\r\n\x1b%-12345X"
SENT_STATUS = b"\x1b%-12345X@PJL\r\n@PJL INFO STATUS\r\n\x1b%-12345X"
SENT_PAGECOUNT = b"\x1b%-12345X@PJL\r\n@PJL INFO PAGECOUNT\r\n\x1b%-12345X"

SYNTHETIC_USER = "synthuser"
SYNTHETIC_HOME = Path("/Users/synthuser")

# Short PJL timeouts, passed to capture() directly (the values design.md
# gives for Property 9).
SHORT_TIMEOUTS = {"settle": 0.01, "idle": 0.05, "first_byte": 0.5, "total": 2.0}

PACKAGE_DIR = Path(fakeprinter.__file__).resolve().parent
REAL_PROFILES_DIR = PACKAGE_DIR / "profiles"
REQUEST_FILE = PACKAGE_DIR / "get-printer-attributes.test"

# Synthetic PJL replies, one per connection, in the order the Capture_Tool
# sends the queries: INFO ID, INFO STATUS, INFO STATUS, INFO PAGECOUNT.
PJL_ID = b"synthetic-id-reply\x0c"
PJL_STATUS_1 = b"synthetic-status-reply-one\x0c"
PJL_STATUS_2 = b"synthetic-status-reply-two\x0c"
PJL_PAGECOUNT = b"synthetic-count 7\x0c"
PJL_REPLIES = (PJL_ID, PJL_STATUS_1, PJL_STATUS_2, PJL_PAGECOUNT)

# ipptool -tv output for a reply that rejects IPP 2.0, as the user got it
# from the real ipptool against a local stand-in IPP server. Verbatim. The
# request's own attributes come first, so it has attribute lines although
# the printer did not answer.
IPP_REAL_REJECTED_2_0 = (
    b'"fakeprinter/get-printer-attributes.test":\n'
    b"    Get-Printer-Attributes:\n"
    b"        attributes-charset (charset) = utf-8\n"
    b"        attributes-natural-language (naturalLanguage) = en\n"
    b"        printer-uri (uri) = ipp://127.0.0.1:52435/ipp/print\n"
    b"        requested-attributes (keyword) = all\n"
    b"    Get printer attributes                                               [FAIL]\n"
    b"        RECEIVED: 72 bytes in response\n"
    b"        status-code = server-error-version-not-supported (server-error-version-not-supported)\n"
    b"        attributes-charset (charset) = utf-8\n"
    b"        attributes-natural-language (naturalLanguage) = en\n"
    b"        EXPECTED: STATUS successful-ok (got server-error-version-not-supported)\n"
)
# The same shape for a second rejection, with another status-code value.
IPP_REAL_REJECTED_OTHER = IPP_REAL_REJECTED_2_0.replace(
    b"server-error-version-not-supported", b"client-error-bad-request")
# A successful reply in the same shape: the status-code line says
# successful-ok and synthetic printer attribute lines follow.
IPP_REAL_SHAPE_ANSWER = (
    b'"fakeprinter/get-printer-attributes.test":\n'
    b"    Get-Printer-Attributes:\n"
    b"        attributes-charset (charset) = utf-8\n"
    b"        attributes-natural-language (naturalLanguage) = en\n"
    b"        printer-uri (uri) = ipp://127.0.0.1:52435/ipp/print\n"
    b"        requested-attributes (keyword) = all\n"
    b"    Get printer attributes                                               [PASS]\n"
    b"        RECEIVED: 200 bytes in response\n"
    b"        status-code = successful-ok (successful-ok)\n"
    b"        attributes-charset (charset) = utf-8\n"
    b"        attributes-natural-language (naturalLanguage) = en\n"
    b"        printer-device-id (textWithoutLanguage) = "
    b"MFG:SyntheticMaker;MDL:SyntheticModel 2;CMD:SYNTHLANG;\n"
)
IPP_REAL_SHAPE_MODEL = "SyntheticMaker SyntheticModel 2"
# The echoed printer-uri host is removed by the URI host rule.
REMOVED_ECHO_HOST = 'Removed "127.0.0.1" from IPP output.'

# Synthetic successful reply in the same shape, shared by most examples.
# The printer-uri host is already the placeholder, so these examples have
# no removal; the examples above use the real host.
IPP_ANSWER = (
    b'"synthetic-request.test":\n'
    b"    Get-Printer-Attributes:\n"
    b"        printer-uri (uri) = ipp://<removed>/ipp/print\n"
    b"    Get printer attributes                                               [PASS]\n"
    b"        status-code = successful-ok (successful-ok)\n"
    b"        synthetic-attribute (keyword) = synthetic-value\n"
    b"        printer-device-id (textWithoutLanguage) = "
    b"MFG:SyntheticMaker;MDL:SyntheticModel 1;CMD:SYNTHLANG;\n"
)
IPP_ANSWER_MODEL = "SyntheticMaker SyntheticModel 1"
# Synthetic output with no status-code line and no line in the assumed
# attribute form. The device ID text lacks the "(<type>)" part, so no model
# may be read from it.
IPP_NO_LAYOUT_A = (
    b"synthetic output in another layout\n"
    b"printer-device-id = MFG:SyntheticMaker;MDL:SyntheticModel 1;\n"
)
IPP_NO_LAYOUT_B = b"second synthetic output in another layout\n"
IPP_NO_LAYOUT_C = b"third synthetic output in another layout\n"
IPP_NO_LAYOUT_D = b"fourth synthetic output in another layout\n"


class PjlListener:
    """A TCP listener on 127.0.0.1, port 0, that answers with given bytes.

    Connection number i (counting from 0, in the order accepted) gets
    ``replies[i]``; connections after the end of the list get the last
    item. A reply of None sends nothing. The listener reads until it has
    seen two UEL sequences (one complete PJL query as the Capture_Tool sends
    it), end of input, or ``read_timeout`` seconds without data. Then it
    sends the reply. With ``close_after_reply`` it closes at once; without
    it, it keeps reading until the peer closes or the listener stops. With
    ``reset`` each connection ends with a TCP reset instead of a normal close.

    The bytes received on each connection are recorded when the connection
    ends. ``received()`` returns them in connection order.
    """

    def __init__(
        self,
        replies: Sequence[bytes | None],
        close_after_reply: bool = True,
        read_timeout: float = 2.0,
        reset: bool = False,
    ) -> None:
        self._replies = list(replies)
        self._close_after_reply = close_after_reply
        self._reset = reset
        self._read_timeout = read_timeout
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._received: dict[int, bytes] = {}
        self._accepted = 0
        self._handlers: list[threading.Thread] = []
        self._server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._server.bind(("127.0.0.1", 0))
        self._server.listen(8)
        self._server.settimeout(0.05)
        self.address: tuple[str, int] = self._server.getsockname()[:2]
        self._accept_thread = threading.Thread(target=self._accept_loop,
                                               daemon=True)
        self._accept_thread.start()

    def __enter__(self) -> PjlListener:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.stop()

    @property
    def accepted(self) -> int:
        """The number of connections accepted so far."""
        with self._lock:
            return self._accepted

    def received(self) -> list[bytes]:
        """Bytes received per finished connection, in connection order."""
        with self._lock:
            return [self._received[i] for i in sorted(self._received)]

    def stop(self) -> None:
        """Stop accepting, end open connections and wait for the threads."""
        self._stop.set()
        self._accept_thread.join(timeout=2)
        self._server.close()
        with self._lock:
            handlers = list(self._handlers)
        for handler in handlers:
            handler.join(timeout=2)

    def _accept_loop(self) -> None:
        while not self._stop.is_set():
            try:
                conn, _ = self._server.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            with self._lock:
                index = self._accepted
                self._accepted += 1
                handler = threading.Thread(target=self._handle,
                                           args=(conn, index), daemon=True)
                self._handlers.append(handler)
            handler.start()

    def _reply_for(self, index: int) -> bytes | None:
        if not self._replies:
            return None
        return self._replies[min(index, len(self._replies) - 1)]

    def _handle(self, conn: socket.socket, index: int) -> None:
        data = bytearray()
        try:
            conn.settimeout(self._read_timeout)
            while data.count(UEL) < 2 and not self._stop.is_set():
                try:
                    chunk = conn.recv(65536)
                except OSError:          # includes socket.timeout
                    break
                if not chunk:
                    break
                data += chunk
            reply = self._reply_for(index)
            if reply:
                try:
                    conn.sendall(reply)
                except OSError:
                    pass
            if not self._close_after_reply:
                conn.settimeout(0.05)
                while not self._stop.is_set():
                    try:
                        chunk = conn.recv(65536)
                    except socket.timeout:
                        continue
                    except OSError:
                        break
                    if not chunk:
                        break
                    data += chunk
        finally:
            with self._lock:
                self._received[index] = bytes(data)
            if self._reset:
                # Linger on with a time of 0: close sends a reset, not a FIN.
                conn.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER,
                                struct.pack("ii", 1, 0))
            conn.close()


def uri_path(uri: str) -> str:
    """The path of an ipp:// URI, with its leading slash: "/ipp/print"."""
    rest = uri[len("ipp://"):]
    return "/" + rest.split("/", 1)[1]


def call_attempt(args: Sequence[str]) -> str:
    """'<path> <version>' for one ipptool argument list."""
    arg_list = list(args)
    version = arg_list[arg_list.index("-V") + 1]
    return f"{uri_path(arg_list[6])} {version}"


class FakeRun:
    """Replacement for resurrect.system.run. Answers per IPP attempt.

    ``answers`` maps "<path> <version>", for example "/ipp/print 2.0", to
    (returncode, stdout, stderr). The path is read from the URI in the
    argument list. An attempt with no entry fails the test with KeyError.
    Every call is recorded as (argument list, timeout).
    """

    def __init__(self, answers: dict[str, tuple[int, bytes, bytes]]) -> None:
        self.answers = answers
        self.calls: list[tuple[list[str], float]] = []

    def __call__(self, args: Sequence[str], timeout: float) -> system.CommandResult:
        arg_list = list(args)
        self.calls.append((arg_list, timeout))
        returncode, stdout, stderr = self.answers[call_attempt(arg_list)]
        return system.CommandResult(args=tuple(arg_list), returncode=returncode,
                                    stdout=stdout, stderr=stderr)

    def attempts(self) -> list[str]:
        """'<path> <version>' for every call, in order."""
        return [call_attempt(args) for args, _ in self.calls]

    def versions(self) -> list[str]:
        return [args[args.index("-V") + 1] for args, _ in self.calls]

    def paths(self) -> list[str]:
        return [uri_path(args[6]) for args, _ in self.calls]

    def uris(self) -> list[str]:
        return [args[6] for args, _ in self.calls]


# Every attempt that did not answer, in the order the Capture_Tool makes them.
ALL_FOUR = ["/ipp/print 2.0", "/ipp/print 1.1", "/ipp 2.0", "/ipp 1.1"]


class CaptureTestBase(unittest.TestCase):
    """Shared setUp, tearDown and helpers. Has no tests of its own."""

    def setUp(self) -> None:
        self._profiles_before = sorted(os.listdir(REAL_PROFILES_DIR))

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.output = self.tmp / "capture.json"

        for patcher in (
            mock.patch("getpass.getuser", return_value=SYNTHETIC_USER),
            mock.patch("pathlib.Path.home", return_value=SYNTHETIC_HOME),
            mock.patch("fakeprinter.capture.profiles_dir",
                       return_value=self.tmp / "profiles"),
            # --yes is always given, so input must never be called.
            mock.patch("builtins.input",
                       side_effect=AssertionError("input() was called")),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

        self.start_listener(PJL_REPLIES)

    def tearDown(self) -> None:
        self.assertEqual(sorted(os.listdir(REAL_PROFILES_DIR)),
                         self._profiles_before,
                         "a test changed fakeprinter/profiles/")

    # Helpers

    def start_listener(self, replies: Sequence[bytes | None],
                       close_after_reply: bool = True,
                       reset: bool = False) -> PjlListener:
        """Start a new PjlListener and use it for the following captures."""
        self.listener = PjlListener(replies, close_after_reply=close_after_reply,
                                    reset=reset)
        self.addCleanup(self.listener.stop)
        self.host, self.port = self.listener.address
        return self.listener

    def run_args(self, fake_run, argv: list[str],
                 timeouts: dict[str, float] = SHORT_TIMEOUTS,
                 ) -> tuple[int, list[str], str]:
        """Parse ``argv`` and call capture() with ``timeouts``."""
        args = build_parser().parse_args(argv)
        out, err = io.StringIO(), io.StringIO()
        with mock.patch("resurrect.system.run", fake_run), \
                contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err):
            status = capture(args, **timeouts)
        return status, out.getvalue().splitlines(), err.getvalue()

    def run_capture(self, fake_run: FakeRun) -> tuple[int, list[str], str]:
        return self.run_args(fake_run, [
            self.host, "--pjl-port", str(self.port), "--yes",
            "--output", str(self.output),
        ])

    def expected_args(self, path: str, version: str, port: int = 631) -> list[str]:
        return ["ipptool", "-tv", "-V", version, "-T", "10",
                f"ipp://{self.host}:{port}{path}", str(REQUEST_FILE)]

    def assert_attempt_paths(self, profile, calls: list[str]) -> None:
        """1.9: each attempt has the path its call used, without the host.

        ``calls`` is the list of URIs, one per system.run call, in order.
        """
        self.assertEqual([attempt.path for attempt in profile.ipp_attempts],
                         [uri_path(uri) for uri in calls])
        for attempt in profile.ipp_attempts:
            self.assertIn(attempt.path, ("/ipp/print", "/ipp"))
            self.assertNotIn(self.host, attempt.path)

    def pjl_lines(self) -> list[str]:
        return [
            f"Next: send read-only PJL queries (INFO ID, INFO STATUS twice, "
            f"INFO PAGECOUNT) to {self.host} port {self.port}.",
            "A printer that does not understand PJL may print the query text on paper.",
            "Sending the PJL queries (--yes was given).",
            f"PJL INFO ID: received {len(PJL_ID)} bytes.",
            f"PJL INFO STATUS 1: received {len(PJL_STATUS_1)} bytes.",
            f"PJL INFO STATUS 2: received {len(PJL_STATUS_2)} bytes.",
            f"PJL INFO PAGECOUNT: received {len(PJL_PAGECOUNT)} bytes.",
        ]

    def end_lines(self, removed: list[str] | None = None) -> list[str]:
        return (removed or [NOTHING_REMOVED]) + [
            f"Saved profile: {self.output}",
            REMINDER,
        ]

    def assert_pjl_stored(self, profile) -> None:
        self.assertEqual(profile.pjl_id, PJL_ID)
        self.assertEqual(profile.pjl_status, [PJL_STATUS_1, PJL_STATUS_2])
        self.assertEqual(profile.pjl_pagecount, PJL_PAGECOUNT)
        self.assertEqual(self.listener.accepted, 4)


class CaptureIppTest(CaptureTestBase):
    """Examples for requirement 1.1, with 1.5, 2.1 and 2.2 where they apply."""

    # Examples

    def test_ipv6_address_is_bracketed_in_the_uri(self) -> None:
        # 2001:db8::/32 is the documentation prefix, a synthetic address.
        for path in ("/ipp/print", "/ipp"):
            with self.subTest(path=path):
                self.assertEqual(
                    ipptool_args("2001:db8::1", 631, path, "2.0"),
                    ["ipptool", "-tv", "-V", "2.0", "-T", "10",
                     f"ipp://[2001:db8::1]:631{path}", str(REQUEST_FILE)])

    def test_ipv6_address_is_bracketed_in_every_call(self) -> None:
        # The PJL queries are declined, so no connection is made to the
        # synthetic documentation address.
        address = "2001:db8::1"
        fake_run = FakeRun({key: (1, b"", b"") for key in ALL_FOUR})
        patcher = mock.patch("builtins.input", return_value="n")
        patcher.start()
        self.addCleanup(patcher.stop)

        status, out, err = self.run_args(fake_run, [address, "--output",
                                                    str(self.output)])

        # No IPP output and no PJL reply: nothing is saved.
        self.assertEqual(status, 1)
        self.assertEqual(err, NOTHING_RECEIVED + "\n")
        self.assertFalse(self.output.exists())
        self.assertEqual(fake_run.uris(), [
            "ipp://[2001:db8::1]:631/ipp/print",
            "ipp://[2001:db8::1]:631/ipp/print",
            "ipp://[2001:db8::1]:631/ipp",
            "ipp://[2001:db8::1]:631/ipp",
        ])
        self.assertEqual(self.listener.accepted, 0)

    def test_first_call_uses_2_0_and_the_expected_arguments(self) -> None:
        self.assertTrue(REQUEST_FILE.is_file())
        fake_run = FakeRun({"/ipp/print 2.0": (0, IPP_ANSWER, b"")})

        status, out, err = self.run_capture(fake_run)

        self.assertEqual(status, 0)
        self.assertEqual(err, "")
        # /ipp/print 2.0 answered, so neither 1.1 nor /ipp is tried.
        self.assertEqual(fake_run.calls,
                         [(self.expected_args("/ipp/print", "2.0"), 30)])
        self.assertEqual(out, [
            f"Querying {self.host} over IPP with ipptool.",
            f"IPP /ipp/print 2.0: received {len(IPP_ANSWER)} bytes "
            f"(ipptool exit status 0).",
        ] + self.pjl_lines() + self.end_lines())

        profile = load(self.output)
        self.assertEqual(profile.ipp_output, IPP_ANSWER)
        self.assertEqual(profile.ipp_version, "2.0")
        self.assertEqual(profile.ipp_path, "/ipp/print")
        self.assertIs(profile.ipp_layout_recognised, True)
        self.assertEqual(profile.ipp_attempts, [
            IppAttempt(version="2.0", path="/ipp/print", exit_status=0, stored=True),
        ])
        self.assert_attempt_paths(profile, fake_run.uris())
        self.assertEqual(profile.model, IPP_ANSWER_MODEL)
        self.assertEqual(profile.failures, [])
        self.assert_pjl_stored(profile)

    def test_successful_reply_with_non_zero_exit_is_stored(self) -> None:
        uuid_value = "urn:uuid:00000000-0000-0000-0000-000000000000"
        stdout = IPP_ANSWER + f"    printer-uuid (uri) = {uuid_value}\n".encode("ascii")
        fake_run = FakeRun({
            "/ipp/print 2.0": (1, stdout, b"synthetic warning line\n"),
        })

        status, out, err = self.run_capture(fake_run)

        self.assertEqual(status, 0)
        self.assertEqual(err, "")
        self.assertEqual(fake_run.attempts(), ["/ipp/print 2.0"])
        self.assertEqual(out, [
            f"Querying {self.host} over IPP with ipptool.",
            f"IPP /ipp/print 2.0: received {len(stdout)} bytes "
            f"(ipptool exit status 1).",
        ] + self.pjl_lines() + self.end_lines(
            [f"Removed {json.dumps(uuid_value)} from IPP output."]))

        profile = load(self.output)
        # 2.1: the listed attribute value is replaced. 2.2: the MFG, MDL and
        # CMD values of the device ID stay unchanged.
        self.assertEqual(
            profile.ipp_output,
            IPP_ANSWER + f"    printer-uuid (uri) = {PLACEHOLDER}\n".encode("ascii"))
        self.assertEqual(profile.ipp_version, "2.0")
        self.assertEqual(profile.ipp_path, "/ipp/print")
        self.assertIs(profile.ipp_layout_recognised, True)
        self.assertEqual(profile.ipp_attempts, [
            IppAttempt(version="2.0", path="/ipp/print", exit_status=1, stored=True),
        ])
        self.assert_attempt_paths(profile, fake_run.uris())
        self.assertEqual(profile.model, IPP_ANSWER_MODEL)
        self.assertEqual(profile.failures, [])
        self.assert_pjl_stored(profile)

    def test_exit_0_without_attribute_lines_is_not_an_answer(self) -> None:
        no_lines = b"synthetic text without attribute lines\n"
        fake_run = FakeRun({
            "/ipp/print 2.0": (0, no_lines, b""),
            "/ipp/print 1.1": (0, IPP_ANSWER, b""),
        })

        status, out, err = self.run_capture(fake_run)

        self.assertEqual(status, 0)
        self.assertEqual(err, "")
        self.assertEqual(fake_run.calls,
                         [(self.expected_args("/ipp/print", "2.0"), 30),
                          (self.expected_args("/ipp/print", "1.1"), 30)])
        # stderr has no line, so the reason ends after "line".
        reason = "ipptool exited with status 0 and printed no status-code line"
        self.assertEqual(out, [
            f"Querying {self.host} over IPP with ipptool.",
            f"IPP /ipp/print 2.0: no successful reply ({reason}).",
            f"IPP /ipp/print 1.1: received {len(IPP_ANSWER)} bytes "
            f"(ipptool exit status 0).",
        ] + self.pjl_lines() + self.end_lines())

        profile = load(self.output)
        self.assertEqual(profile.ipp_version, "1.1")
        self.assertEqual(profile.ipp_path, "/ipp/print")
        self.assertEqual(profile.ipp_output, IPP_ANSWER)
        self.assert_attempt_paths(profile, fake_run.uris())
        self.assertEqual(profile.failures,
                         [Failure(part="ipp", query="/ipp/print 2.0", reason=reason)])
        self.assert_pjl_stored(profile)

    def test_2_0_without_layout_then_1_1_answers(self) -> None:
        fake_run = FakeRun({
            "/ipp/print 2.0": (1, IPP_NO_LAYOUT_A,
                               b"\nsynthetic first line\nsynthetic last line\n\n"),
            "/ipp/print 1.1": (0, IPP_ANSWER, b""),
        })

        status, out, err = self.run_capture(fake_run)

        self.assertEqual(status, 0)
        self.assertEqual(err, "")
        # 1.1 answered on /ipp/print, so /ipp is not tried.
        self.assertEqual(fake_run.attempts(), ["/ipp/print 2.0", "/ipp/print 1.1"])
        reason = ("ipptool exited with status 1 and printed no status-code line: "
                  "synthetic last line")
        self.assertEqual(out, [
            f"Querying {self.host} over IPP with ipptool.",
            f"IPP /ipp/print 2.0: no successful reply ({reason}).",
            f"IPP /ipp/print 1.1: received {len(IPP_ANSWER)} bytes "
            f"(ipptool exit status 0).",
        ] + self.pjl_lines() + self.end_lines())

        profile = load(self.output)
        self.assertEqual(profile.ipp_output, IPP_ANSWER)
        self.assertEqual(profile.ipp_version, "1.1")
        self.assertEqual(profile.ipp_path, "/ipp/print")
        self.assertIs(profile.ipp_layout_recognised, True)
        self.assertEqual(profile.ipp_attempts, [
            IppAttempt(version="2.0", path="/ipp/print", exit_status=1, stored=False),
            IppAttempt(version="1.1", path="/ipp/print", exit_status=0, stored=True),
        ])
        self.assert_attempt_paths(profile, fake_run.uris())
        self.assertEqual(profile.model, IPP_ANSWER_MODEL)
        self.assertEqual(profile.failures,
                         [Failure(part="ipp", query="/ipp/print 2.0", reason=reason)])
        self.assert_pjl_stored(profile)

    def test_ipp_2_0_answers_after_ipp_print_fails(self) -> None:
        # Neither /ipp/print attempt answered, so /ipp is tried. /ipp 2.0
        # answers, so /ipp 1.1 is not tried.
        fake_run = FakeRun({
            "/ipp/print 2.0": (1, IPP_NO_LAYOUT_A, b""),
            "/ipp/print 1.1": (1, IPP_NO_LAYOUT_B, b""),
            "/ipp 2.0": (0, IPP_ANSWER, b""),
        })

        status, out, err = self.run_capture(fake_run)

        self.assertEqual(status, 0)
        self.assertEqual(err, "")
        self.assertEqual(fake_run.calls,
                         [(self.expected_args("/ipp/print", "2.0"), 30),
                          (self.expected_args("/ipp/print", "1.1"), 30),
                          (self.expected_args("/ipp", "2.0"), 30)])
        reason = "ipptool exited with status 1 and printed no status-code line"
        self.assertEqual(out, [
            f"Querying {self.host} over IPP with ipptool.",
            f"IPP /ipp/print 2.0: no successful reply ({reason}).",
            f"IPP /ipp/print 1.1: no successful reply ({reason}).",
            f"IPP /ipp 2.0: received {len(IPP_ANSWER)} bytes "
            f"(ipptool exit status 0).",
        ] + self.pjl_lines() + self.end_lines())

        profile = load(self.output)
        self.assertEqual(profile.ipp_output, IPP_ANSWER)
        self.assertEqual(profile.ipp_version, "2.0")
        self.assertEqual(profile.ipp_path, "/ipp")
        self.assertIs(profile.ipp_layout_recognised, True)
        self.assertEqual(profile.ipp_attempts, [
            IppAttempt(version="2.0", path="/ipp/print", exit_status=1, stored=False),
            IppAttempt(version="1.1", path="/ipp/print", exit_status=1, stored=False),
            IppAttempt(version="2.0", path="/ipp", exit_status=0, stored=True),
        ])
        self.assert_attempt_paths(profile, fake_run.uris())
        self.assertEqual(profile.model, IPP_ANSWER_MODEL)
        self.assertEqual(profile.failures, [
            Failure(part="ipp", query="/ipp/print 2.0", reason=reason),
            Failure(part="ipp", query="/ipp/print 1.1", reason=reason),
        ])
        self.assert_pjl_stored(profile)

    def test_all_four_without_layout_store_the_ipp_print_2_0_output(self) -> None:
        fake_run = FakeRun({
            "/ipp/print 2.0": (0, IPP_NO_LAYOUT_A, b""),
            "/ipp/print 1.1": (0, IPP_NO_LAYOUT_B, b""),
            "/ipp 2.0": (0, IPP_NO_LAYOUT_C, b""),
            "/ipp 1.1": (0, IPP_NO_LAYOUT_D, b""),
        })

        status, out, err = self.run_capture(fake_run)

        self.assertEqual(status, 0)
        self.assertEqual(err, "")
        self.assertEqual(fake_run.calls,
                         [(self.expected_args("/ipp/print", "2.0"), 30),
                          (self.expected_args("/ipp/print", "1.1"), 30),
                          (self.expected_args("/ipp", "2.0"), 30),
                          (self.expected_args("/ipp", "1.1"), 30)])
        self.assertNotIn("1.0", fake_run.versions())
        reason = "ipptool exited with status 0 and printed no status-code line"
        self.assertEqual(out, [
            f"Querying {self.host} over IPP with ipptool.",
            f"IPP /ipp/print 2.0: no successful reply ({reason}).",
            f"IPP /ipp/print 1.1: no successful reply ({reason}).",
            f"IPP /ipp 2.0: no successful reply ({reason}).",
            f"IPP /ipp 1.1: no successful reply ({reason}).",
            f"IPP: no attempt got a successful reply. Stored the IPP /ipp/print "
            f"2.0 output ({len(IPP_NO_LAYOUT_A)} bytes). Check the profile by hand.",
        ] + self.pjl_lines() + self.end_lines())

        profile = load(self.output)
        self.assertEqual(profile.ipp_output, IPP_NO_LAYOUT_A)
        self.assertIsNone(profile.ipp_version)
        self.assertIsNone(profile.ipp_path)
        self.assertIs(profile.ipp_layout_recognised, False)
        self.assertEqual(profile.ipp_attempts, [
            IppAttempt(version="2.0", path="/ipp/print", exit_status=0, stored=True),
            IppAttempt(version="1.1", path="/ipp/print", exit_status=0, stored=False),
            IppAttempt(version="2.0", path="/ipp", exit_status=0, stored=False),
            IppAttempt(version="1.1", path="/ipp", exit_status=0, stored=False),
        ])
        self.assert_attempt_paths(profile, fake_run.uris())
        self.assertIsNone(profile.model)
        self.assertEqual(profile.failures, [
            Failure(part="ipp", query=query, reason=reason) for query in ALL_FOUR
        ])
        self.assert_pjl_stored(profile)

    def test_only_ipp_attempts_write_stdout_store_the_ipp_2_0_output(self) -> None:
        # 1.11: the first attempt in the order that wrote stdout is stored.
        fake_run = FakeRun({
            "/ipp/print 2.0": (1, b"", b""),
            "/ipp/print 1.1": (1, b"", b""),
            "/ipp 2.0": (0, IPP_NO_LAYOUT_C, b""),
            "/ipp 1.1": (0, IPP_NO_LAYOUT_D, b""),
        })

        status, out, err = self.run_capture(fake_run)

        self.assertEqual(status, 0)
        self.assertEqual(err, "")
        self.assertEqual(fake_run.attempts(), ALL_FOUR)
        nothing = "ipptool exited with status 1 and printed nothing on standard output"
        no_line = "ipptool exited with status 0 and printed no status-code line"
        self.assertEqual(out, [
            f"Querying {self.host} over IPP with ipptool.",
            f"IPP /ipp/print 2.0: no successful reply ({nothing}).",
            f"IPP /ipp/print 1.1: no successful reply ({nothing}).",
            f"IPP /ipp 2.0: no successful reply ({no_line}).",
            f"IPP /ipp 1.1: no successful reply ({no_line}).",
            f"IPP: no attempt got a successful reply. Stored the IPP /ipp 2.0 "
            f"output ({len(IPP_NO_LAYOUT_C)} bytes). Check the profile by hand.",
        ] + self.pjl_lines() + self.end_lines())

        profile = load(self.output)
        self.assertEqual(profile.ipp_output, IPP_NO_LAYOUT_C)
        self.assertIsNone(profile.ipp_version)
        self.assertIsNone(profile.ipp_path)
        self.assertIs(profile.ipp_layout_recognised, False)
        self.assertEqual(profile.ipp_attempts, [
            IppAttempt(version="2.0", path="/ipp/print", exit_status=1, stored=False),
            IppAttempt(version="1.1", path="/ipp/print", exit_status=1, stored=False),
            IppAttempt(version="2.0", path="/ipp", exit_status=0, stored=True),
            IppAttempt(version="1.1", path="/ipp", exit_status=0, stored=False),
        ])
        self.assert_attempt_paths(profile, fake_run.uris())
        self.assertIsNone(profile.model)
        self.assertEqual(profile.failures, [
            Failure(part="ipp", query="/ipp/print 2.0", reason=nothing),
            Failure(part="ipp", query="/ipp/print 1.1", reason=nothing),
            Failure(part="ipp", query="/ipp 2.0", reason=no_line),
            Failure(part="ipp", query="/ipp 1.1", reason=no_line),
        ])
        self.assert_pjl_stored(profile)

    def test_no_stdout_from_any_attempt_stores_no_ipp_output(self) -> None:
        # The ipptool connection-failure form from design.md, with the host
        # given to the capture: the listener's loopback host.
        stderr = (f'ipptool: Unable to connect to "{self.host}" on port 631 - '
                  f'synthetic connection failure\n').encode("ascii")
        fake_run = FakeRun({key: (1, b"", stderr) for key in ALL_FOUR})

        status, out, err = self.run_capture(fake_run)

        self.assertEqual(status, 0)
        self.assertEqual(err, "")
        self.assertEqual(fake_run.attempts(), ALL_FOUR)
        printed = ("ipptool exited with status 1 and printed nothing on standard "
                   f'output: ipptool: Unable to connect to "{self.host}" on port '
                   "631 - synthetic connection failure")
        removed = f"Removed {json.dumps(self.host)} from metadata."
        self.assertEqual(out, [
            f"Querying {self.host} over IPP with ipptool.",
        ] + [f"IPP {query}: no successful reply ({printed})." for query in ALL_FOUR] + [
            "IPP: no output from ipptool. No IPP data was stored.",
        ] + self.pjl_lines() + self.end_lines([removed] * 4))

        profile = load(self.output)
        self.assertIsNone(profile.ipp_output)
        self.assertIsNone(profile.ipp_version)
        self.assertIsNone(profile.ipp_path)
        self.assertIsNone(profile.ipp_layout_recognised)
        self.assertEqual(profile.ipp_attempts, [
            IppAttempt(version="2.0", path="/ipp/print", exit_status=1, stored=False),
            IppAttempt(version="1.1", path="/ipp/print", exit_status=1, stored=False),
            IppAttempt(version="2.0", path="/ipp", exit_status=1, stored=False),
            IppAttempt(version="1.1", path="/ipp", exit_status=1, stored=False),
        ])
        self.assert_attempt_paths(profile, fake_run.uris())
        saved_reason = ("ipptool exited with status 1 and printed nothing on "
                        f'standard output: ipptool: Unable to connect to "{PLACEHOLDER}" '
                        "on port 631 - synthetic connection failure")
        self.assertEqual(profile.failures, [
            Failure(part="ipp", query=query, reason=saved_reason) for query in ALL_FOUR
        ])
        self.assertNotIn(self.host, self.output.read_text(encoding="utf-8"))
        self.assert_pjl_stored(profile)

    # The answered rule with the real ipptool output shape.

    def test_real_rejected_2_0_then_successful_1_1(self) -> None:
        # The 2.0 output has attribute lines (the request echo) but its
        # status-code is not successful-ok, so 1.1 must be tried and stored.
        fake_run = FakeRun({
            "/ipp/print 2.0": (1, IPP_REAL_REJECTED_2_0, b""),
            "/ipp/print 1.1": (0, IPP_REAL_SHAPE_ANSWER, b""),
        })

        status, out, err = self.run_capture(fake_run)

        self.assertEqual(status, 0)
        self.assertEqual(err, "")
        self.assertEqual(fake_run.calls,
                         [(self.expected_args("/ipp/print", "2.0"), 30),
                          (self.expected_args("/ipp/print", "1.1"), 30)])
        reason = ("ipptool exited with status 1 and the printer replied with "
                  "status-code server-error-version-not-supported")
        self.assertEqual(out, [
            f"Querying {self.host} over IPP with ipptool.",
            f"IPP /ipp/print 2.0: no successful reply ({reason}).",
            f"IPP /ipp/print 1.1: received {len(IPP_REAL_SHAPE_ANSWER)} bytes "
            f"(ipptool exit status 0).",
        ] + self.pjl_lines() + self.end_lines([REMOVED_ECHO_HOST]))

        profile = load(self.output)
        self.assertEqual(
            profile.ipp_output,
            IPP_REAL_SHAPE_ANSWER.replace(b"127.0.0.1", PLACEHOLDER.encode("ascii")))
        self.assertEqual(profile.ipp_version, "1.1")
        self.assertEqual(profile.ipp_path, "/ipp/print")
        self.assertIs(profile.ipp_layout_recognised, True)
        self.assertEqual(profile.ipp_attempts, [
            IppAttempt(version="2.0", path="/ipp/print", exit_status=1, stored=False),
            IppAttempt(version="1.1", path="/ipp/print", exit_status=0, stored=True),
        ])
        self.assert_attempt_paths(profile, fake_run.uris())
        self.assertEqual(profile.model, IPP_REAL_SHAPE_MODEL)
        self.assertEqual(profile.failures,
                         [Failure(part="ipp", query="/ipp/print 2.0", reason=reason)])
        self.assert_pjl_stored(profile)

    def test_real_shape_all_four_rejected_store_the_ipp_print_2_0_output(self) -> None:
        fake_run = FakeRun({
            "/ipp/print 2.0": (1, IPP_REAL_REJECTED_2_0, b""),
            "/ipp/print 1.1": (1, IPP_REAL_REJECTED_OTHER, b"synthetic last line\n"),
            "/ipp 2.0": (1, IPP_REAL_REJECTED_OTHER, b""),
            "/ipp 1.1": (1, IPP_REAL_REJECTED_OTHER, b""),
        })

        status, out, err = self.run_capture(fake_run)

        self.assertEqual(status, 0)
        self.assertEqual(err, "")
        self.assertEqual(fake_run.attempts(), ALL_FOUR)
        reason_first = ("ipptool exited with status 1 and the printer replied with "
                        "status-code server-error-version-not-supported")
        reason_second = ("ipptool exited with status 1 and the printer replied with "
                         "status-code client-error-bad-request: synthetic last line")
        reason_other = ("ipptool exited with status 1 and the printer replied with "
                        "status-code client-error-bad-request")
        self.assertEqual(out, [
            f"Querying {self.host} over IPP with ipptool.",
            f"IPP /ipp/print 2.0: no successful reply ({reason_first}).",
            f"IPP /ipp/print 1.1: no successful reply ({reason_second}).",
            f"IPP /ipp 2.0: no successful reply ({reason_other}).",
            f"IPP /ipp 1.1: no successful reply ({reason_other}).",
            f"IPP: no attempt got a successful reply. Stored the IPP /ipp/print "
            f"2.0 output ({len(IPP_REAL_REJECTED_2_0)} bytes). Check the profile "
            f"by hand.",
        ] + self.pjl_lines() + self.end_lines([REMOVED_ECHO_HOST]))

        profile = load(self.output)
        self.assertEqual(
            profile.ipp_output,
            IPP_REAL_REJECTED_2_0.replace(b"127.0.0.1", PLACEHOLDER.encode("ascii")))
        self.assertIsNone(profile.ipp_version)
        self.assertIsNone(profile.ipp_path)
        self.assertIs(profile.ipp_layout_recognised, False)
        self.assertEqual(profile.ipp_attempts, [
            IppAttempt(version="2.0", path="/ipp/print", exit_status=1, stored=True),
            IppAttempt(version="1.1", path="/ipp/print", exit_status=1, stored=False),
            IppAttempt(version="2.0", path="/ipp", exit_status=1, stored=False),
            IppAttempt(version="1.1", path="/ipp", exit_status=1, stored=False),
        ])
        self.assert_attempt_paths(profile, fake_run.uris())
        self.assertIsNone(profile.model)
        self.assertEqual(profile.failures, [
            Failure(part="ipp", query="/ipp/print 2.0", reason=reason_first),
            Failure(part="ipp", query="/ipp/print 1.1", reason=reason_second),
            Failure(part="ipp", query="/ipp 2.0", reason=reason_other),
            Failure(part="ipp", query="/ipp 1.1", reason=reason_other),
        ])
        self.assert_pjl_stored(profile)

    def test_real_shape_successful_2_0_reply(self) -> None:
        fake_run = FakeRun({"/ipp/print 2.0": (0, IPP_REAL_SHAPE_ANSWER, b"")})

        status, out, err = self.run_capture(fake_run)

        self.assertEqual(status, 0)
        self.assertEqual(err, "")
        self.assertEqual(fake_run.calls,
                         [(self.expected_args("/ipp/print", "2.0"), 30)])
        self.assertEqual(out, [
            f"Querying {self.host} over IPP with ipptool.",
            f"IPP /ipp/print 2.0: received {len(IPP_REAL_SHAPE_ANSWER)} bytes "
            f"(ipptool exit status 0).",
        ] + self.pjl_lines() + self.end_lines([REMOVED_ECHO_HOST]))

        profile = load(self.output)
        self.assertEqual(profile.ipp_version, "2.0")
        self.assertEqual(profile.ipp_path, "/ipp/print")
        self.assertIs(profile.ipp_layout_recognised, True)
        self.assertEqual(profile.ipp_attempts, [
            IppAttempt(version="2.0", path="/ipp/print", exit_status=0, stored=True),
        ])
        self.assert_attempt_paths(profile, fake_run.uris())
        self.assertEqual(profile.model, IPP_REAL_SHAPE_MODEL)
        self.assertEqual(profile.failures, [])

    def real_printer_no_reply(self, path: str) -> bytes:
        """The no-reply shape seen on the real printer (accepted point 2).

        Only the RECEIVED and status-code lines are real-printer lines. The
        request echo and the test name line are synthetic.
        """
        return (
            b'"synthetic-request.test":\n'
            b"    Get-Printer-Attributes:\n"
            b"        attributes-charset (charset) = utf-8\n"
            b"        attributes-natural-language (naturalLanguage) = en\n"
            + f"        printer-uri (uri) = ipp://{self.host}:631{path}\n".encode("ascii")
            + b"        requested-attributes (keyword) = all\n"
            b"    Get printer attributes                                               [FAIL]\n"
            b"        RECEIVED: 0 bytes in response\n"
            b"        status-code = server-error-internal-error (No request sent.)\n"
        )

    def test_real_printer_shape_ipp_1_1_answers_after_no_request_sent(self) -> None:
        # The status-code values, exit statuses and failure reasons come from
        # the committed Brother profile (fakeprinter/profiles/
        # brother-dcp-1610w.json): /ipp/print 2.0 and 1.1 sent no request
        # (exit status 1), /ipp 2.0 got server-error-version-not-supported
        # (exit status 1), and /ipp 1.1 answered with [FAIL] and
        # successful-ok (exit status 1). The no-reply lines are those quoted
        # in accepted point 2.
        # Synthetic: the request echo, the RECEIVED counts of the /ipp
        # attempts, the parentheses text on the /ipp 2.0 status-code line,
        # and all attribute values.
        ipp_2_0 = (
            b'"synthetic-request.test":\n'
            b"    Get-Printer-Attributes:\n"
            + f"        printer-uri (uri) = ipp://{self.host}:631/ipp\n".encode("ascii")
            + b"    Get printer attributes                                               [FAIL]\n"
            b"        RECEIVED: 70 bytes in response\n"
            b"        status-code = server-error-version-not-supported "
            b"(server-error-version-not-supported)\n"
        )
        ipp_1_1 = (
            b'"synthetic-request.test":\n'
            b"    Get-Printer-Attributes:\n"
            + f"        printer-uri (uri) = ipp://{self.host}:631/ipp\n".encode("ascii")
            + b"    Get printer attributes                                               [FAIL]\n"
            b"        RECEIVED: 200 bytes in response\n"
            b"        status-code = successful-ok (successful-ok)\n"
            b"        synthetic-attribute (keyword) = synthetic-value\n"
            b"        printer-device-id (textWithoutLanguage) = "
            b"MFG:SyntheticMaker;MDL:SyntheticModel 3;CMD:SYNTHLANG;\n"
        )
        fake_run = FakeRun({
            "/ipp/print 2.0": (1, self.real_printer_no_reply("/ipp/print"), b""),
            "/ipp/print 1.1": (1, self.real_printer_no_reply("/ipp/print"), b""),
            "/ipp 2.0": (1, ipp_2_0, b""),
            "/ipp 1.1": (1, ipp_1_1, b""),
        })

        status, out, err = self.run_capture(fake_run)

        self.assertEqual(status, 0)
        self.assertEqual(err, "")
        self.assertEqual(fake_run.calls,
                         [(self.expected_args("/ipp/print", "2.0"), 30),
                          (self.expected_args("/ipp/print", "1.1"), 30),
                          (self.expected_args("/ipp", "2.0"), 30),
                          (self.expected_args("/ipp", "1.1"), 30)])
        # The /ipp/print stdout has "RECEIVED: 0 bytes in response", so the
        # reason does not claim that the printer replied.
        reason = ("ipptool exited with status 1 and got no reply from the "
                  "printer (No request sent.)")
        reason_2_0 = ("ipptool exited with status 1 and the printer replied "
                      "with status-code server-error-version-not-supported")
        self.assertEqual(out, [
            f"Querying {self.host} over IPP with ipptool.",
            f"IPP /ipp/print 2.0: no successful reply ({reason}).",
            f"IPP /ipp/print 1.1: no successful reply ({reason}).",
            f"IPP /ipp 2.0: no successful reply ({reason_2_0}).",
            f"IPP /ipp 1.1: received {len(ipp_1_1)} bytes (ipptool exit status 1).",
        ] + self.pjl_lines() + self.end_lines([REMOVED_ECHO_HOST]))

        profile = load(self.output)
        self.assertEqual(
            profile.ipp_output,
            ipp_1_1.replace(self.host.encode("ascii"), PLACEHOLDER.encode("ascii")))
        self.assertEqual(profile.ipp_version, "1.1")
        self.assertEqual(profile.ipp_path, "/ipp")
        self.assertIs(profile.ipp_layout_recognised, True)
        self.assertEqual(profile.ipp_attempts, [
            IppAttempt(version="2.0", path="/ipp/print", exit_status=1, stored=False),
            IppAttempt(version="1.1", path="/ipp/print", exit_status=1, stored=False),
            IppAttempt(version="2.0", path="/ipp", exit_status=1, stored=False),
            IppAttempt(version="1.1", path="/ipp", exit_status=1, stored=True),
        ])
        self.assert_attempt_paths(profile, fake_run.uris())
        self.assertEqual(profile.model, "SyntheticMaker SyntheticModel 3")
        self.assertEqual(profile.failures, [
            Failure(part="ipp", query="/ipp/print 2.0", reason=reason),
            Failure(part="ipp", query="/ipp/print 1.1", reason=reason),
            Failure(part="ipp", query="/ipp 2.0", reason=reason_2_0),
        ])
        self.assert_pjl_stored(profile)

    def test_no_reply_reason_forms(self) -> None:
        # The parentheses part is left out when the status-code line has no
        # parentheses text, and the last stderr line is added when there is one.
        def result(stdout: bytes, stderr: bytes = b"") -> system.CommandResult:
            return system.CommandResult(args=("ipptool",), returncode=1,
                                        stdout=stdout, stderr=stderr)

        received_0 = b"        RECEIVED: 0 bytes in response\n"
        cases = [
            (received_0 + b"        status-code = server-error-internal-error "
                          b"(synthetic text)\n", b"",
             "ipptool exited with status 1 and got no reply from the printer "
             "(synthetic text)"),
            (received_0 + b"        status-code = server-error-internal-error "
                          b"(synthetic text)\n", b"synthetic last line\n",
             "ipptool exited with status 1 and got no reply from the printer "
             "(synthetic text): synthetic last line"),
            (received_0 + b"        status-code = server-error-internal-error\n", b"",
             "ipptool exited with status 1 and got no reply from the printer"),
            (received_0 + b"        status-code = server-error-internal-error\n",
             b"synthetic last line\n",
             "ipptool exited with status 1 and got no reply from the printer: "
             "synthetic last line"),
            # Without the RECEIVED line, the status-code reason is used.
            (b"        status-code = server-error-internal-error (synthetic text)\n",
             b"",
             "ipptool exited with status 1 and the printer replied with "
             "status-code server-error-internal-error"),
        ]
        for stdout, stderr, expected in cases:
            with self.subTest(expected=expected):
                self.assertEqual(
                    fakeprinter.capture._no_answer_reason(result(stdout, stderr)),
                    expected)

    def test_no_reply_reason_without_status_code_line(self) -> None:
        # Stdout has the request echo and the RECEIVED line but no
        # status-code line: the no-reply reason is used without the
        # parentheses part. All values are synthetic.
        stdout = (
            b'"synthetic-request.test":\n'
            b"    Get-Printer-Attributes:\n"
            b"        attributes-charset (charset) = utf-8\n"
            b"        attributes-natural-language (naturalLanguage) = en\n"
            b"        printer-uri (uri) = ipp://synthetic-host:631/ipp/print\n"
            b"        requested-attributes (keyword) = all\n"
            b"    Get printer attributes                                               [FAIL]\n"
            b"        RECEIVED: 0 bytes in response\n"
        )
        cases = [
            (b"", "ipptool exited with status 1 and got no reply from the printer"),
            (b"synthetic last line\n",
             "ipptool exited with status 1 and got no reply from the printer: "
             "synthetic last line"),
        ]
        for stderr, expected in cases:
            with self.subTest(expected=expected):
                result = system.CommandResult(args=("ipptool",), returncode=1,
                                              stdout=stdout, stderr=stderr)
                self.assertEqual(fakeprinter.capture._no_answer_reason(result),
                                 expected)


class CaptureExampleBase(CaptureTestBase):
    """Helpers for the examples after 1.1. Has no tests of its own."""

    def answered(self) -> FakeRun:
        """IPP /ipp/print 2.0 answers with IPP_ANSWER."""
        return FakeRun({"/ipp/print 2.0": (0, IPP_ANSWER, b"")})

    def no_ipp_output(self) -> FakeRun:
        """No IPP attempt writes anything to stdout."""
        return FakeRun({key: (1, b"", b"") for key in ALL_FOUR})

    def ipp_answered_lines(self) -> list[str]:
        return [
            f"Querying {self.host} over IPP with ipptool.",
            f"IPP /ipp/print 2.0: received {len(IPP_ANSWER)} bytes "
            f"(ipptool exit status 0).",
        ]

    def ipp_no_output_lines(self) -> list[str]:
        reason = "ipptool exited with status 1 and printed nothing on standard output"
        return [
            f"Querying {self.host} over IPP with ipptool.",
        ] + [f"IPP {query}: no successful reply ({reason})." for query in ALL_FOUR] + [
            "IPP: no output from ipptool. No IPP data was stored.",
        ]

    def notice_lines(self, port: int | None = None) -> list[str]:
        port = self.port if port is None else port
        return [
            f"Next: send read-only PJL queries (INFO ID, INFO STATUS twice, "
            f"INFO PAGECOUNT) to {self.host} port {port}.",
            "A printer that does not understand PJL may print the query text on paper.",
        ]

    def argv(self, *extra: str, yes: bool = True, port: int | None = None) -> list[str]:
        port = self.port if port is None else port
        argv = [self.host, "--pjl-port", str(port), "--output", str(self.output)]
        if yes:
            argv.append("--yes")
        return argv + list(extra)

    def set_input(self, answer, fake_run: FakeRun) -> list[tuple[str, int, int]]:
        """Patch builtins.input to give ``answer`` (a str) or raise it.

        Returns a list that gets one item per call: the prompt, the number
        of PJL connections accepted so far, and the number of IPP calls
        made so far, all taken at the moment input() is called.
        """
        seen: list[tuple[str, int, int]] = []

        def fake_input(prompt: str = "") -> str:
            seen.append((prompt, self.listener.accepted, len(fake_run.calls)))
            if isinstance(answer, BaseException):
                raise answer
            return answer

        patcher = mock.patch("builtins.input", side_effect=fake_input)
        patcher.start()
        self.addCleanup(patcher.stop)
        return seen

    def refused_port(self) -> int:
        """A loopback port with nothing bound to it, so connect is refused.

        The system picks a free port, then the socket is closed. On macOS a
        port that is bound but not listening makes connect time out instead.
        """
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.bind(("127.0.0.1", 0))
            return probe.getsockname()[1]

    def run_main(self, fake_run, argv: list[str]) -> tuple[int, str, str]:
        """Call main(argv). SystemExit from argparse gives its exit code."""
        out, err = io.StringIO(), io.StringIO()
        with mock.patch("resurrect.system.run", fake_run), \
                contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err):
            try:
                status = main(argv)
            except SystemExit as exc:
                status = exc.code
        return status, out.getvalue(), err.getvalue()


class CaptureConfirmTest(CaptureExampleBase):
    """Requirement 1.2: the notice, the confirmation and the port."""

    def test_no_connection_before_yes(self) -> None:
        for number, answer in enumerate(("y", "Y", "yes", "YES")):
            with self.subTest(answer=answer):
                self.start_listener(PJL_REPLIES)
                self.output = self.tmp / f"yes-{number}.json"
                fake_run = self.answered()
                seen = self.set_input(answer, fake_run)

                status, out, err = self.run_args(fake_run, self.argv(yes=False))

                self.assertEqual(status, 0)
                self.assertEqual(err, "")
                # Asked once, after the IPP query, before any PJL connection.
                self.assertEqual(seen, [(PROMPT, 0, 1)])
                self.assertEqual(out, self.ipp_answered_lines() + self.notice_lines()
                                 + self.pjl_lines()[3:] + self.end_lines())
                self.assert_pjl_stored(load(self.output))

    def test_no_connection_after_no_or_end_of_input(self) -> None:
        answers = ("n", "N", "no", "", " ", "yess", EOFError())
        for number, answer in enumerate(answers):
            with self.subTest(answer=answer):
                self.output = self.tmp / f"no-{number}.json"
                fake_run = self.answered()
                seen = self.set_input(answer, fake_run)

                status, out, err = self.run_args(fake_run, self.argv(yes=False))

                self.assertEqual(status, 0)
                self.assertEqual(err, "")
                self.assertEqual(seen, [(PROMPT, 0, 1)])
                self.assertEqual(self.listener.accepted, 0)
                # After end of input, an empty line ends the prompt line.
                end_of_prompt = [""] if isinstance(answer, EOFError) else []
                self.assertEqual(out, self.ipp_answered_lines() + self.notice_lines()
                                 + end_of_prompt + [SKIPPED] + self.end_lines())
                # 1.5: the Profile has the IPP reply and records the decline.
                profile = load(self.output)
                self.assertEqual(profile.ipp_output, IPP_ANSWER)
                self.assertEqual(profile.failures, [DECLINED])
                self.assertIsNone(profile.pjl_id)
                self.assertEqual(profile.pjl_status, [])
                self.assertIsNone(profile.pjl_pagecount)
        self.assertEqual(self.listener.accepted, 0)

    def test_pjl_port_option_is_used(self) -> None:
        self.assertEqual(build_parser().parse_args([self.host]).pjl_port, 9100)
        fake_run = self.answered()
        with mock.patch("socket.create_connection",
                        wraps=socket.create_connection) as connect:
            status, out, err = self.run_args(fake_run, self.argv())

        self.assertEqual(status, 0)
        self.assertEqual(err, "")
        self.assertEqual([call.args[0] for call in connect.call_args_list],
                         [(self.host, self.port)] * 4)
        self.assertEqual(self.listener.accepted, 4)
        self.assertEqual(out, self.ipp_answered_lines() + self.pjl_lines()
                         + self.end_lines())


class CaptureQueryTest(CaptureExampleBase):
    """Requirements 1.3 and 1.4: bytes sent, replies stored, end of a reply."""

    def timed_capture(self, timeouts: dict[str, float]) -> tuple[int, list[str], str, float]:
        start = time.monotonic()
        status, out, err = self.run_args(self.answered(), self.argv(), timeouts)
        elapsed = time.monotonic() - start
        self.listener.stop()          # every connection is recorded after this
        return status, out, err, elapsed

    def test_exact_bytes_sent_on_each_connection(self) -> None:
        # The listener keeps reading until the capture closes, so anything
        # sent after the query would be recorded too.
        self.start_listener(PJL_REPLIES, close_after_reply=False)
        fake_run = self.answered()

        status, out, err = self.run_args(fake_run, self.argv())
        self.listener.stop()

        self.assertEqual(status, 0)
        self.assertEqual(err, "")
        self.assertEqual(self.listener.received(),
                         [SENT_ID, SENT_STATUS, SENT_STATUS, SENT_PAGECOUNT])
        # The only other request is the one IPP attribute request.
        self.assertEqual(fake_run.calls,
                         [(self.expected_args("/ipp/print", "2.0"), 30)])
        self.assert_pjl_stored(load(self.output))

    def test_identical_status_replies_are_both_stored_in_order(self) -> None:
        same = b"synthetic-status-same\x0c"
        self.start_listener((PJL_ID, same, same, PJL_PAGECOUNT))

        status, out, err = self.run_args(self.answered(), self.argv())

        self.assertEqual(status, 0)
        self.assertEqual(err, "")
        self.assertIn(f"PJL INFO STATUS 1: received {len(same)} bytes.", out)
        self.assertIn(f"PJL INFO STATUS 2: received {len(same)} bytes.", out)
        profile = load(self.output)
        self.assertEqual(profile.pjl_id, PJL_ID)
        self.assertEqual(profile.pjl_status, [same, same])
        self.assertEqual(profile.pjl_pagecount, PJL_PAGECOUNT)

    def test_reply_with_form_feed_ends_after_settle(self) -> None:
        # The peer never closes. Each reply has a form feed, so each ends
        # 0.05 s after it, long before the 1 s idle and first-byte limits.
        self.start_listener(PJL_REPLIES, close_after_reply=False)
        timeouts = {"settle": 0.05, "idle": 1.0, "first_byte": 1.0, "total": 3.0}

        status, out, err, elapsed = self.timed_capture(timeouts)

        self.assertEqual(status, 0)
        self.assertEqual(err, "")
        self.assertGreaterEqual(elapsed, 4 * 0.05 * 0.8)
        self.assertLess(elapsed, 1.0)
        self.assert_pjl_stored(load(self.output))

    def test_reply_without_form_feed_ends_after_idle(self) -> None:
        replies = (b"synthetic-id-reply", b"synthetic-status-reply-one",
                   b"synthetic-status-reply-two", b"synthetic-count 7")
        self.start_listener(replies, close_after_reply=False)
        timeouts = {"settle": 0.01, "idle": 0.1, "first_byte": 1.0, "total": 3.0}

        status, out, err, elapsed = self.timed_capture(timeouts)

        self.assertEqual(status, 0)
        self.assertEqual(err, "")
        # Each reply waits the 0.1 s idle time, not the 0.01 s settle time,
        # and ends well before the 1 s first-byte limit.
        self.assertGreaterEqual(elapsed, 4 * 0.1 * 0.8)
        self.assertLess(elapsed, 1.0)
        profile = load(self.output)
        self.assertEqual(profile.pjl_id, replies[0])
        self.assertEqual(profile.pjl_status, [replies[1], replies[2]])
        self.assertEqual(profile.pjl_pagecount, replies[3])

    def test_no_byte_within_first_byte_time_is_no_reply(self) -> None:
        self.start_listener([None], close_after_reply=False)
        timeouts = {"settle": 0.01, "idle": 1.0, "first_byte": 0.1, "total": 3.0}

        status, out, err, elapsed = self.timed_capture(timeouts)

        self.assertEqual(status, 0)
        self.assertEqual(err, "")
        self.assertGreaterEqual(elapsed, 4 * 0.1 * 0.8)
        self.assertLess(elapsed, 1.0)
        self.assertEqual(self.listener.accepted, 4)
        reason = "no reply within 0.1 seconds"
        self.assertEqual(out, self.ipp_answered_lines() + self.pjl_lines()[:3] + [
            f"PJL INFO ID: no reply ({reason}).",
            f"PJL INFO STATUS 1: no reply ({reason}).",
            f"PJL INFO STATUS 2: no reply ({reason}).",
            f"PJL INFO PAGECOUNT: no reply ({reason}).",
        ] + self.end_lines())
        profile = load(self.output)
        self.assertIsNone(profile.pjl_id)
        self.assertEqual(profile.pjl_status, [])
        self.assertIsNone(profile.pjl_pagecount)
        self.assertEqual(profile.failures, [
            Failure(part="pjl", query="INFO ID", reason=reason),
            Failure(part="pjl", query="INFO STATUS", reason=reason),
            Failure(part="pjl", query="INFO STATUS", reason=reason),
            Failure(part="pjl", query="INFO PAGECOUNT", reason=reason),
        ])

    def test_peer_closes_without_a_byte(self) -> None:
        # The listener reads each query, sends nothing and closes. The
        # first-byte limit is long, so only the close can end each read.
        self.start_listener([None], close_after_reply=True)
        timeouts = {"settle": 0.01, "idle": 1.0, "first_byte": 2.0, "total": 3.0}

        status, out, err, elapsed = self.timed_capture(timeouts)

        self.assertEqual(status, 0)
        self.assertEqual(err, "")
        self.assertLess(elapsed, 2.0)
        self.assertEqual(self.listener.accepted, 4)
        reason = "the printer closed the connection without sending a reply"
        self.assert_no_pjl_reply(out, reason)

    def assert_no_pjl_reply(self, out: list[str], reason: str) -> None:
        """All four queries printed and recorded ``reason``; no reply stored."""
        self.assertEqual(out, self.ipp_answered_lines() + self.pjl_lines()[:3] + [
            f"PJL INFO ID: no reply ({reason}).",
            f"PJL INFO STATUS 1: no reply ({reason}).",
            f"PJL INFO STATUS 2: no reply ({reason}).",
            f"PJL INFO PAGECOUNT: no reply ({reason}).",
        ] + self.end_lines())
        profile = load(self.output)
        self.assertIsNone(profile.pjl_id)
        self.assertEqual(profile.pjl_status, [])
        self.assertIsNone(profile.pjl_pagecount)
        self.assertEqual(profile.failures, [
            Failure(part="pjl", query="INFO ID", reason=reason),
            Failure(part="pjl", query="INFO STATUS", reason=reason),
            Failure(part="pjl", query="INFO STATUS", reason=reason),
            Failure(part="pjl", query="INFO PAGECOUNT", reason=reason),
        ])

    def test_peer_resets_without_a_byte(self) -> None:
        # The listener reads each query, sends nothing and resets the
        # connection. The first-byte limit is long, so only the reset can
        # end each read.
        self.start_listener([None], close_after_reply=True, reset=True)
        timeouts = {"settle": 0.01, "idle": 1.0, "first_byte": 2.0, "total": 3.0}

        status, out, err, elapsed = self.timed_capture(timeouts)

        self.assertEqual(status, 0)
        self.assertEqual(err, "")
        self.assertLess(elapsed, 2.0)
        self.assertEqual(self.listener.accepted, 4)
        self.assertEqual(self.listener.received(),
                         [SENT_ID, SENT_STATUS, SENT_STATUS, SENT_PAGECOUNT])
        reason = f"connection error: {os.strerror(errno.ECONNRESET)}"
        self.assert_no_pjl_reply(out, reason)

    def test_failed_send_is_a_connection_error(self) -> None:
        # A failed send cannot be produced reliably over loopback, so the
        # client socket's sendall raises. The listener sends nothing, so it
        # never calls sendall itself.
        self.start_listener([None], close_after_reply=True)
        broken = BrokenPipeError(errno.EPIPE, os.strerror(errno.EPIPE))
        timeouts = {"settle": 0.01, "idle": 1.0, "first_byte": 2.0, "total": 3.0}

        with mock.patch.object(socket.socket, "sendall", side_effect=broken):
            status, out, err, elapsed = self.timed_capture(timeouts)

        self.assertEqual(status, 0)
        self.assertEqual(err, "")
        self.assertLess(elapsed, 2.0)
        self.assertEqual(self.listener.accepted, 4)
        self.assertEqual(self.listener.received(), [b"", b"", b"", b""])
        reason = f"connection error: {os.strerror(errno.EPIPE)}"
        self.assert_no_pjl_reply(out, reason)


class CaptureFailureTest(CaptureExampleBase):
    """Requirements 1.5 and 1.6: parts that do not answer."""

    def test_ipp_failure_keeps_the_pjl_replies(self) -> None:
        fake_run = mock.Mock(side_effect=system.CommandError("synthetic command error"))

        status, out, err = self.run_args(fake_run, self.argv())

        self.assertEqual(status, 0)
        self.assertEqual(err, "")
        self.assertEqual(fake_run.call_count, 4)
        calls = [call.args[0] for call in fake_run.call_args_list]
        self.assertEqual(calls, [self.expected_args("/ipp/print", "2.0"),
                                 self.expected_args("/ipp/print", "1.1"),
                                 self.expected_args("/ipp", "2.0"),
                                 self.expected_args("/ipp", "1.1")])
        self.assertEqual(out, [
            f"Querying {self.host} over IPP with ipptool.",
        ] + [f"IPP {query}: no successful reply (synthetic command error)."
             for query in ALL_FOUR] + [
            "IPP: no output from ipptool. No IPP data was stored.",
        ] + self.pjl_lines() + self.end_lines())
        profile = load(self.output)
        self.assertIsNone(profile.ipp_output)
        self.assertIsNone(profile.ipp_version)
        self.assertIsNone(profile.ipp_path)
        self.assertEqual(profile.ipp_attempts, [
            IppAttempt(version="2.0", path="/ipp/print", exit_status=None, stored=False),
            IppAttempt(version="1.1", path="/ipp/print", exit_status=None, stored=False),
            IppAttempt(version="2.0", path="/ipp", exit_status=None, stored=False),
            IppAttempt(version="1.1", path="/ipp", exit_status=None, stored=False),
        ])
        self.assert_attempt_paths(profile, [args[6] for args in calls])
        self.assertEqual(profile.failures, [
            Failure(part="ipp", query=query, reason="synthetic command error")
            for query in ALL_FOUR
        ])
        self.assert_pjl_stored(profile)

    def test_pjl_connect_failure_keeps_the_ipp_reply(self) -> None:
        port = self.refused_port()
        text = os.strerror(errno.ECONNREFUSED)
        with mock.patch("socket.create_connection",
                        wraps=socket.create_connection) as connect:
            status, out, err = self.run_args(self.answered(), self.argv(port=port))

        self.assertEqual(status, 0)
        self.assertEqual(err, "")
        # The remaining queries are skipped after the first failure.
        self.assertEqual(connect.call_count, 1)
        self.assertEqual(out, self.ipp_answered_lines() + self.notice_lines(port) + [
            "Sending the PJL queries (--yes was given).",
            f"PJL: cannot connect to {self.host} port {port} ({text}). "
            "Skipping the PJL queries.",
        ] + self.end_lines())
        profile = load(self.output)
        self.assertEqual(profile.ipp_output, IPP_ANSWER)
        self.assertEqual(profile.failures,
                         [Failure(part="pjl", query=None, reason=f"cannot connect: {text}")])
        self.assertIsNone(profile.pjl_id)
        self.assertEqual(profile.pjl_status, [])
        self.assertIsNone(profile.pjl_pagecount)

    def test_nothing_received_saves_no_profile_and_exits_1(self) -> None:
        cases = ("declined", "cannot connect", "no reply")
        for case in cases:
            with self.subTest(case=case):
                fake_run = self.no_ipp_output()
                timeouts = SHORT_TIMEOUTS
                if case == "declined":
                    self.set_input("n", fake_run)
                    argv = self.argv(yes=False)
                elif case == "cannot connect":
                    argv = self.argv(port=self.refused_port())
                else:
                    self.start_listener([None], close_after_reply=False)
                    argv = self.argv()
                    timeouts = dict(SHORT_TIMEOUTS, first_byte=0.05)

                status, out, err = self.run_args(fake_run, argv, timeouts)

                self.assertEqual(status, 1)
                self.assertEqual(err, NOTHING_RECEIVED + "\n")
                ipp_lines = self.ipp_no_output_lines()
                self.assertEqual(out[:len(ipp_lines)], ipp_lines)
                self.assertFalse(any(line.startswith("Saved profile") for line in out))
                self.assertNotIn(REMINDER, out)
                self.assertFalse(self.output.exists())
                self.assertFalse((self.tmp / "profiles").exists())


class CaptureSaveTest(CaptureExampleBase):
    """Requirements 2.3, 2.4, 3.1, 3.2 and 6.4."""

    def test_removed_lines_and_reminder(self) -> None:
        uuid_value = "urn:uuid:00000000-0000-0000-0000-000000000000"
        ipp = IPP_ANSWER + f"    printer-uuid (uri) = {uuid_value}\n".encode("ascii")
        self.start_listener((
            b'synthetic-id SN:"Q\\1"\x0c',
            b"synthetic-status 127.0.0.1\x0c",
            b"synthetic-status synthuser\x0c",
            b"synthetic-count 7 /Users/synthuser\x0c",
        ))
        self.assertEqual(self.host, "127.0.0.1")

        status, out, err = self.run_args(
            FakeRun({"/ipp/print 2.0": (0, ipp, b"")}), self.argv())

        self.assertEqual(status, 0)
        self.assertEqual(err, "")
        self.assertEqual(out[-7:], [
            'Removed "urn:uuid:00000000-0000-0000-0000-000000000000" from IPP output.',
            'Removed "Q\\\\1" from PJL INFO ID reply.',
            'Removed "127.0.0.1" from PJL INFO STATUS reply 1.',
            'Removed "synthuser" from PJL INFO STATUS reply 2.',
            'Removed "/Users/synthuser" from PJL INFO PAGECOUNT reply.',
            f"Saved profile: {self.output}",
            REMINDER,
        ])
        profile = load(self.output)
        self.assertEqual(profile.ipp_output,
                         IPP_ANSWER + b"    printer-uuid (uri) = <removed>\n")
        self.assertEqual(profile.pjl_id, b'synthetic-id SN:"<removed>"\x0c')
        self.assertEqual(profile.pjl_status, [b"synthetic-status <removed>\x0c",
                                              b"synthetic-status <removed>\x0c"])
        self.assertEqual(profile.pjl_pagecount, b"synthetic-count 7 <removed>\x0c")

    def test_default_path_is_under_fakeprinter_profiles(self) -> None:
        self.assertEqual(ORIGINAL_PROFILES_DIR().resolve(), REAL_PROFILES_DIR)
        path = self.tmp / "profiles" / "syntheticmaker-syntheticmodel-1.json"
        argv = [self.host, "--pjl-port", str(self.port), "--yes"]

        status, out, err = self.run_args(self.answered(), argv)

        self.assertEqual(status, 0)
        self.assertEqual(err, "")
        self.assertEqual(out[-2:], [f"Saved profile: {path}", REMINDER])
        self.assertEqual(sorted(os.listdir(self.tmp / "profiles")), [path.name])
        self.assertEqual(load(path).model, IPP_ANSWER_MODEL)

    def test_default_path_without_a_model(self) -> None:
        path = self.tmp / "profiles" / "unknown-printer.json"
        argv = [self.host, "--pjl-port", str(self.port), "--yes"]

        status, out, err = self.run_args(self.no_ipp_output(), argv)

        self.assertEqual(status, 0)
        self.assertEqual(err, "")
        self.assertEqual(out[-2:], [f"Saved profile: {path}", REMINDER])
        self.assertIsNone(load(path).model)

    def test_existing_output_sends_no_query(self) -> None:
        self.output.write_bytes(b"synthetic existing file\n")
        fake_run = self.answered()

        status, out, err = self.run_args(fake_run, self.argv())

        self.assertEqual(status, 1)
        self.assertEqual(out, [])
        self.assertEqual(err, f"Profile already exists: {self.output}\n{EXISTS_HINT}\n")
        self.assertEqual(fake_run.calls, [])
        self.assertEqual(self.listener.accepted, 0)
        self.assertEqual(self.output.read_bytes(), b"synthetic existing file\n")

    def test_existing_default_path_is_not_written(self) -> None:
        path = self.tmp / "profiles" / "syntheticmaker-syntheticmodel-1.json"
        path.parent.mkdir()
        path.write_bytes(b"synthetic existing file\n")
        argv = [self.host, "--pjl-port", str(self.port), "--yes"]

        status, out, err = self.run_args(self.answered(), argv)

        self.assertEqual(status, 1)
        self.assertEqual(err, f"Profile already exists: {path}\n{EXISTS_HINT}\n")
        self.assertFalse(any(line.startswith("Saved profile") for line in out))
        self.assertEqual(path.read_bytes(), b"synthetic existing file\n")
        self.assertEqual(sorted(os.listdir(path.parent)), [path.name])

    def model_reply(self, attribute_line: bytes) -> FakeRun:
        """IPP /ipp/print 2.0 answers successfully with one printer attribute line."""
        stdout = (b"    Get printer attributes [PASS]\n"
                  b"        status-code = successful-ok (successful-ok)\n"
                  + attribute_line)
        return FakeRun({"/ipp/print 2.0": (0, stdout, b"")})

    def test_default_file_name_uses_the_redacted_model(self) -> None:
        cases = [
            # The user name in the MDL value of the device ID. It stays in
            # the IPP output (2.2) but is removed from the model.
            ("user name",
             b"        printer-device-id (textWithoutLanguage) = "
             b"MFG:SyntheticMaker;MDL:synthuser 1;\n",
             "SyntheticMaker <removed> 1", "syntheticmaker-removed-1.json"),
            # The address in printer-make-and-model.
            ("address",
             b"        printer-make-and-model (textWithoutLanguage) = "
             b"Synthetic 127.0.0.1 Model\n",
             "Synthetic <removed> Model", "synthetic-removed-model.json"),
        ]
        self.assertEqual(self.host, "127.0.0.1")
        for number, (case, line, model, name) in enumerate(cases):
            with self.subTest(case=case):
                self.start_listener(PJL_REPLIES)
                profiles = self.tmp / f"profiles-{number}"
                argv = [self.host, "--pjl-port", str(self.port), "--yes"]
                with mock.patch("fakeprinter.capture.profiles_dir",
                                return_value=profiles):
                    status, out, err = self.run_args(self.model_reply(line), argv)

                self.assertEqual(status, 0)
                self.assertEqual(err, "")
                self.assertEqual(sorted(os.listdir(profiles)), [name])
                self.assertEqual(out[-2:], [f"Saved profile: {profiles / name}",
                                            REMINDER])
                self.assertEqual(load(profiles / name).model, model)

    def test_existing_redacted_default_path_prints_no_removals(self) -> None:
        path = self.tmp / "profiles" / "syntheticmaker-removed-1.json"
        path.parent.mkdir()
        path.write_bytes(b"synthetic existing file\n")
        argv = [self.host, "--pjl-port", str(self.port), "--yes"]
        fake_run = self.model_reply(
            b"        printer-device-id (textWithoutLanguage) = "
            b"MFG:SyntheticMaker;MDL:synthuser 1;\n")

        status, out, err = self.run_args(fake_run, argv)

        self.assertEqual(status, 1)
        self.assertEqual(err, f"Profile already exists: {path}\n{EXISTS_HINT}\n")
        # Redaction ran to choose the name, but no "Removed" line is printed
        # because nothing is written.
        self.assertEqual(out[-1], f"PJL INFO PAGECOUNT: received {len(PJL_PAGECOUNT)} bytes.")
        self.assertFalse(any(line.startswith("Removed") for line in out))
        self.assertEqual(path.read_bytes(), b"synthetic existing file\n")

    def test_overwrite_replaces_existing_output(self) -> None:
        self.output.write_bytes(b"synthetic existing file\n")

        status, out, err = self.run_args(self.answered(), self.argv("--overwrite"))

        self.assertEqual(status, 0)
        self.assertEqual(err, "")
        self.assertEqual(out[-2:], [f"Saved profile: {self.output}", REMINDER])
        self.assert_pjl_stored(load(self.output))


class CaptureMainTest(CaptureExampleBase):
    """Requirements 6.4 and 6.5 through main()."""

    def test_success_prints_the_saved_path_and_exits_0(self) -> None:
        # Default timeouts. The listener closes after each reply, so each
        # reply ends at once.
        status, out, err = self.run_main(self.answered(), self.argv())

        self.assertEqual(status, 0)
        self.assertEqual(err, "")
        self.assertEqual(out.splitlines()[-2:], [f"Saved profile: {self.output}", REMINDER])

    def test_invalid_arguments_and_ports_exit_with_status_2(self) -> None:
        host = self.host
        cases = [
            [],
            [""],
            ["-x"],
            ["synthetic host"],
            ["synthetic\thost"],
            ["synthetic/host"],
            ["user@synthetic-host"],
            ["synthetic-host?x"],
            ["synthetic-host#x"],
            ["[2001:db8::1]"],
            ["2001:db8::1]"],
            ["[synthetic-host"],
            [host, "--pjl-port", "0"],
            [host, "--pjl-port", "65536"],
            [host, "--pjl-port", "-1"],
            [host, "--pjl-port", "abc"],
            [host, "--pjl-port", ""],
            [host, "--pjl-port", "1.5"],
            [host, "--unknown-option"],
        ]
        for argv in cases:
            with self.subTest(argv=argv):
                fake_run = self.answered()
                status, out, err = self.run_main(fake_run, argv)
                self.assertEqual(status, 2)
                self.assertIn("usage:", err)
                self.assertNotIn("Traceback", err)
                self.assertEqual(fake_run.calls, [])
        self.assertEqual(self.listener.accepted, 0)
        self.assertFalse(self.output.exists())
        # The ends of the port range are accepted.
        for port in ("1", "65535"):
            self.assertEqual(
                build_parser().parse_args([host, "--pjl-port", port]).pjl_port,
                int(port))

    def test_bracketed_address_message(self) -> None:
        status, out, err = self.run_main(self.answered(), ["[2001:db8::1]"])

        self.assertEqual(status, 2)
        self.assertIn("the address must not contain '[' or ']'; give an IPv6 "
                      "address without brackets: '[2001:db8::1]'", err)

    def test_ctrl_c_at_the_prompt_prints_one_line_and_exits_1(self) -> None:
        for extra in ((), ("--debug",)):
            with self.subTest(extra=extra):
                fake_run = self.answered()
                seen = self.set_input(KeyboardInterrupt(), fake_run)

                status, out, err = self.run_main(
                    fake_run, self.argv(*extra, yes=False))

                self.assertEqual(status, 1)
                self.assertEqual(err, "Stopped by Ctrl-C.\n")
                self.assertEqual(seen, [(PROMPT, 0, 1)])
                # An empty line ends the prompt line.
                self.assertEqual(out.splitlines(), self.ipp_answered_lines()
                                 + self.notice_lines() + [""])
                self.assertEqual(self.listener.accepted, 0)
                self.assertFalse(self.output.exists())

    def test_traceback_only_with_debug(self) -> None:
        error = RuntimeError("synthetic internal error")
        with mock.patch("fakeprinter.capture.query_ipp", side_effect=error):
            status, out, err = self.run_main(self.answered(), self.argv())
            self.assertEqual(status, 1)
            self.assertNotIn("Traceback", err)
            self.assertEqual(err, f"Error: synthetic internal error\n{RUN_AGAIN}\n")

            status, out, err = self.run_main(self.answered(), self.argv("--debug"))
            self.assertEqual(status, 1)
            self.assertIn("Traceback (most recent call last):", err)
            self.assertIn("RuntimeError: synthetic internal error", err)
            self.assertIn("Error: synthetic internal error\n", err)
        self.assertEqual(self.listener.accepted, 0)
        self.assertFalse(self.output.exists())


class CaptureIppPortTest(CaptureExampleBase):
    """Requirements 1.12, 6.4 and 6.6: the --ipp-port option."""

    def test_default_ipp_port_is_631_in_every_uri(self) -> None:
        self.assertEqual(build_parser().parse_args([self.host]).ipp_port, 631)
        fake_run = self.no_ipp_output()

        status, out, err = self.run_args(fake_run, self.argv())

        self.assertEqual(status, 0)
        self.assertEqual(err, "")
        self.assertEqual(fake_run.uris(), [
            f"ipp://{self.host}:631/ipp/print",
            f"ipp://{self.host}:631/ipp/print",
            f"ipp://{self.host}:631/ipp",
            f"ipp://{self.host}:631/ipp",
        ])

    def test_ipp_port_option_is_used_in_every_uri(self) -> None:
        fake_run = self.no_ipp_output()

        status, out, err = self.run_args(fake_run, self.argv("--ipp-port", "8631"))

        self.assertEqual(status, 0)
        self.assertEqual(err, "")
        self.assertEqual(fake_run.uris(), [
            f"ipp://{self.host}:8631/ipp/print",
            f"ipp://{self.host}:8631/ipp/print",
            f"ipp://{self.host}:8631/ipp",
            f"ipp://{self.host}:8631/ipp",
        ])
        # The port is not stored in the Profile.
        self.assertNotIn("8631", self.output.read_text(encoding="utf-8"))

    def test_invalid_ipp_port_exits_2_before_any_attempt(self) -> None:
        for value in ("0", "65536", "abc"):
            with self.subTest(value=value):
                fake_run = self.answered()
                status, out, err = self.run_main(
                    fake_run, self.argv("--ipp-port", value))
                self.assertEqual(status, 2)
                self.assertIn("usage:", err)
                self.assertIn("--ipp-port", err)
                self.assertNotIn("Traceback", err)
                self.assertEqual(fake_run.calls, [])
        self.assertEqual(self.listener.accepted, 0)
        self.assertFalse(self.output.exists())
        # The ends of the port range are accepted.
        for port in ("1", "65535"):
            self.assertEqual(
                build_parser().parse_args([self.host, "--ipp-port", port]).ipp_port,
                int(port))




# Generators for Property 9. Reply bytes are arbitrary; the PAGECOUNT reply
# has exactly one run of ASCII digits, so a Fake_Printer can serve it.
P9_REPLY = st.binary(min_size=1, max_size=40)
P9_NO_DIGITS = st.binary(max_size=20).map(
    lambda b: bytes(c for c in b if not 0x30 <= c <= 0x39))
P9_DIGITS = st.text(alphabet="0123456789", min_size=1, max_size=6).map(
    lambda s: s.encode("ascii"))
P9_PAGECOUNT = st.tuples(P9_NO_DIGITS, P9_DIGITS, P9_NO_DIGITS).map(
    lambda t: t[0] + t[1] + t[2])


@st.composite
def p9_profiles(draw) -> Profile:
    return Profile(model=None, captured="2000-01-01", failures=[],
                   ipp_version=None, ipp_path=None, ipp_layout_recognised=None,
                   ipp_attempts=[], ipp_output=None,
                   pjl_id=draw(st.none() | P9_REPLY),
                   pjl_status=draw(st.lists(P9_REPLY, max_size=2)),
                   pjl_pagecount=draw(st.none() | P9_PAGECOUNT))


def p9_answers(profile: Profile) -> list[bytes]:
    """The replies of a fresh Fake_Printer to the four queries the
    Capture_Tool sends, each on its own connection, in the same order."""
    replies = []
    with FakePrinter(profile, port=0) as fake:
        for key in ("INFO ID", "INFO STATUS", "INFO STATUS", "INFO PAGECOUNT"):
            data = UEL + b"@PJL\r\n@PJL " + key.encode("ascii") + b"\r\n" + UEL
            with socket.create_connection(fake.address, timeout=5) as conn:
                conn.sendall(data)
                conn.shutdown(socket.SHUT_WR)
                received = bytearray()
                while True:
                    chunk = conn.recv(65536)
                    if not chunk:
                        break
                    received += chunk
            replies.append(bytes(received))
    return replies


class CaptureFromFakePrinterTest(CaptureTestBase):
    """Property 9: capture a Fake_Printer, then replay the captured Profile."""

    # Feature: fake-printer, Property 9: Capturing a Fake_Printer reproduces its replies
    # 10 examples, not 20: each reply missing from the Profile makes the
    # capture wait the full first-byte time of 0.5 s (design.md, task 12.2).
    @settings(max_examples=10, deadline=None)
    @given(p9_profiles())
    def test_property_9_capture_reproduces_the_replies(self, p: Profile) -> None:
        # The host a Fake_Printer binds to for "localhost", read before
        # redaction because redaction removes the given address.
        address = socket.gethostbyname("localhost")
        r, _ = redact_profile(p, address, SYNTHETIC_USER, str(SYNTHETIC_HOME))
        try:
            from_json(to_json(r))
        except ProfileError:
            # Redaction can take away the PAGECOUNT digit run, as in
            # "SN:5". Such a Profile cannot be served.
            assume(False)

        # Every IPP attempt fails, without stdout.
        fake_run = FakeRun({attempt: (1, b"", b"ipptool: synthetic failure\n")
                            for attempt in ALL_FOUR})
        output = self.tmp / "property-9.json"
        if output.exists():
            output.unlink()

        with FakePrinter(r, port=0) as source:
            host, port = source.address
            self.assertEqual(host, address)
            status, _, err = self.run_args(fake_run, [
                host, "--pjl-port", str(port), "--yes", "--output", str(output),
            ])
            source.wait_for_closed(4, timeout=5)
            self.assertEqual(source.jobs(), [])

        if r.pjl_id is None and not r.pjl_status and r.pjl_pagecount is None:
            # Nothing to capture: no Profile is saved (1.6).
            self.assertEqual(status, 1)
            self.assertFalse(output.exists())
            return
        self.assertEqual(status, 0, err)
        captured = load(output)
        self.assertEqual(p9_answers(captured), p9_answers(r))


if __name__ == "__main__":
    unittest.main()
