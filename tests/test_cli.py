from __future__ import annotations
# Tests for the Fake_Printer command line (fakeprinter/__main__.py).
#
# main() runs in a thread of this process, or in a child Python process
# for the signal tests. Every Fake_Printer listens on localhost on a port
# chosen by the system. Profiles are synthetic and are written to a
# temporary directory.

import contextlib
import io
import json
import os
import re
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import fakeprinter
import fakeprinter.__main__ as cli
from fakeprinter.profile import Profile, default_profile_path, load, to_json
from fakeprinter.server import FakePrinter

TIMEOUT = 5.0
UEL = b"\x1b%-12345X"
REPO_ROOT = Path(fakeprinter.__file__).resolve().parent.parent
RUN_AGAIN = "Run again with --debug to see the details."
LISTENING = re.compile(r"^Fake printer listening on port (\d+)\. Profile: (.*)$")

SYNTHETIC_ID = b"synthetic-id-reply\x0c"


def synthetic_profile() -> Profile:
    return Profile(model=None, captured="2000-01-01", failures=[],
                   ipp_version=None, ipp_path=None, ipp_layout_recognised=None,
                   ipp_attempts=[], ipp_output=None,
                   pjl_id=SYNTHETIC_ID, pjl_status=[b"synthetic-status\x0c"],
                   pjl_pagecount=b"synthetic-count 7\x0c")


def query(port: int, data: bytes) -> bytes:
    """Send ``data`` to the Fake_Printer, half-close, read until EOF."""
    with socket.create_connection(("127.0.0.1", port), timeout=TIMEOUT) as conn:
        conn.sendall(data)
        conn.shutdown(socket.SHUT_WR)
        received = bytearray()
        while True:
            chunk = conn.recv(65536)
            if not chunk:
                return bytes(received)
            received += chunk


class RecordingFakePrinter(FakePrinter):
    """FakePrinter that remembers every instance, so a test can stop it."""

    instances: list[FakePrinter] = []

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        RecordingFakePrinter.instances.append(self)


class CliTestBase(unittest.TestCase):

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.profile_path = self.tmp / "synthetic.json"
        self.profile_path.write_text(to_json(synthetic_profile()), encoding="ascii")

    def run_main(self, argv: list[str]) -> tuple[int, str, str]:
        """Run main() to the end in this thread. For runs that do not listen."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                status = cli.main(argv)
            except SystemExit as exc:
                status = exc.code
        return status, out.getvalue(), err.getvalue()

    @contextlib.contextmanager
    def running(self, argv: list[str]):
        """Run main() in a thread until it prints the listening line.

        Yields (port, stdout buffer, result dict). Leaving the block stops
        the Fake_Printer and waits for main() to return.
        """
        RecordingFakePrinter.instances = []
        out, err = io.StringIO(), io.StringIO()
        result: dict = {}

        def target() -> None:
            result["status"] = cli.main(argv)

        with mock.patch("fakeprinter.__main__.FakePrinter", RecordingFakePrinter), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            thread = threading.Thread(target=target, daemon=True)
            thread.start()
            port = None
            deadline = time.monotonic() + TIMEOUT
            while port is None and time.monotonic() < deadline and thread.is_alive():
                for line in out.getvalue().splitlines():
                    match = LISTENING.match(line)
                    if match:
                        port = int(match.group(1))
                time.sleep(0.01)
            try:
                self.assertIsNotNone(port, f"no listening line: {out.getvalue()!r} {err.getvalue()!r}")
                yield port, out, result
            finally:
                for fake in RecordingFakePrinter.instances:
                    fake.stop()
                thread.join(TIMEOUT)
        self.assertFalse(thread.is_alive())
        result["stdout"] = out.getvalue()
        result["stderr"] = err.getvalue()


class CliListenTest(CliTestBase):

    def test_defaults(self) -> None:
        # 6.1: --port defaults to 9100, --profile to the Default_Profile.
        args = cli.build_parser().parse_args([])
        self.assertEqual(args.port, 9100)
        self.assertIsNone(args.profile)

    def test_port_0_prints_the_real_port_and_serves_the_profile(self) -> None:
        # 6.1 and 6.2.
        argv = ["--port", "0", "--profile", str(self.profile_path)]
        with self.running(argv) as (port, out, result):
            self.assertNotEqual(port, 0)
            self.assertEqual(query(port, UEL + b"@PJL INFO ID\r\n" + UEL), SYNTHETIC_ID)
            query(port, b"synthetic job\n")
            instance = RecordingFakePrinter.instances[0]
            instance.wait_for_closed(2, timeout=TIMEOUT)
        self.assertEqual(result["status"], 0)
        self.assertEqual(result["stdout"].splitlines(), [
            f"Fake printer listening on port {port}. Profile: {self.profile_path}",
            "Press Ctrl-C to stop.",
            "Stored print job 1 (14 bytes).",
            "Fake printer stopped.",
        ])
        self.assertEqual(result["stderr"], "")

    def signal_child(self, signum: int) -> None:
        # The child gets the default SIGINT handler even when this test runs
        # where SIGINT is ignored, so Python turns SIGINT into KeyboardInterrupt.
        child = subprocess.Popen(
            [sys.executable, "-m", "fakeprinter", "--port", "0",
             "--profile", str(self.profile_path)],
            cwd=REPO_ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))
        try:
            first = child.stdout.readline().decode("ascii")
            match = LISTENING.match(first.rstrip("\n"))
            self.assertIsNotNone(match, first)
            self.assertEqual(child.stdout.readline(), b"Press Ctrl-C to stop.\n")
            child.send_signal(signum)
            rest, err = child.communicate(timeout=TIMEOUT)
        finally:
            if child.poll() is None:
                child.kill()
                child.communicate()
        self.assertEqual(rest, b"Fake printer stopped.\n")
        self.assertEqual(err, b"")
        self.assertEqual(child.returncode, 0)

    def test_ctrl_c_stops_with_status_0(self) -> None:
        self.signal_child(signal.SIGINT)

    def test_sigterm_stops_with_status_0(self) -> None:
        self.signal_child(signal.SIGTERM)


class CliProfileErrorTest(CliTestBase):
    """6.3: the path and the problem, exit status 1, nothing on stdout."""

    def assert_load_error(self, argv: list[str], lines: list[str]) -> None:
        status, out, err = self.run_main(argv)
        self.assertEqual(status, 1)
        self.assertEqual(out, "")
        self.assertEqual(err.splitlines(), lines)

    def write(self, content: bytes) -> Path:
        path = self.tmp / "bad.json"
        path.write_bytes(content)
        return path

    def test_missing_file_given_with_profile(self) -> None:
        path = self.tmp / "missing.json"
        self.assert_load_error(["--profile", str(path)],
                               [f"Cannot load profile {path}: file not found."])

    def test_missing_default_profile(self) -> None:
        missing = self.tmp / "profiles" / "missing-default.json"
        with mock.patch("fakeprinter.__main__.default_profile_path", return_value=missing):
            # The patched function, resolved to an absolute path as design.md says.
            absolute = cli.default_profile_path().resolve()
            self.assert_load_error(["--port", "0"], [
                f"Cannot load profile {absolute}: file not found.",
                "The default profile is made by capturing the real printer:",
                f"  python3 -m fakeprinter.capture <address> --output {absolute}",
                "Use --profile <path> to load another profile.",
            ])

    def test_file_not_readable(self) -> None:
        path = self.write(to_json(synthetic_profile()).encode("ascii"))
        os.chmod(path, 0)
        self.addCleanup(os.chmod, path, 0o600)
        self.assert_load_error(["--profile", str(path)],
                               [f"Cannot load profile {path}: Permission denied."])

    def test_not_utf_8(self) -> None:
        path = self.write(b'{"format": 2, "x": "\xff"}')
        self.assert_load_error(
            ["--profile", str(path)],
            [f"Cannot load profile {path}: not valid UTF-8 text (byte 20)."])

    def test_not_json(self) -> None:
        path = self.write(b'{\n  "format": 2,\n')
        self.assert_load_error(
            ["--profile", str(path)],
            [f"Cannot load profile {path}: not valid JSON (line 3, column 1)."])

    def test_invalid_content(self) -> None:
        document = json.loads(to_json(synthetic_profile()))
        del document["metadata"]
        path = self.write(json.dumps(document).encode("ascii"))
        self.assert_load_error(["--profile", str(path)],
                               [f"Cannot load profile {path}: metadata: is missing."])

    def test_format_1(self) -> None:
        # 6.3 and 3.7.
        document = json.loads(to_json(synthetic_profile()))
        document["format"] = 1
        path = self.write(json.dumps(document).encode("ascii"))
        self.assert_load_error(["--profile", str(path)], [
            f"Cannot load profile {path}: format: version 1 is no longer supported; "
            "capture the profile again with python3 -m fakeprinter.capture."])

    def test_bad_pagecount(self) -> None:
        document = json.loads(to_json(synthetic_profile()))
        document["pjl"]["INFO PAGECOUNT"] = "synthetic 1 count 2"
        path = self.write(json.dumps(document).encode("ascii"))
        self.assert_load_error(["--profile", str(path)], [
            f"Cannot load profile {path}: pjl.INFO PAGECOUNT: must contain exactly "
            "one decimal number, found 2."])

    def test_profile_error_happens_before_binding(self) -> None:
        path = self.tmp / "missing.json"
        with mock.patch("fakeprinter.__main__.FakePrinter",
                        side_effect=AssertionError("FakePrinter was created")):
            status, _, _ = self.run_main(["--profile", str(path)])
        self.assertEqual(status, 1)


class CliExitStatusTest(CliTestBase):
    """6.5: 2 for invalid arguments, 1 for failed work, tracebacks only with --debug."""

    def test_invalid_arguments_give_2(self) -> None:
        for argv in (["--port", "abc"], ["--port", "-1"], ["--port", "65536"],
                     ["--unknown"], ["extra"]):
            with self.subTest(argv=argv):
                status, out, err = self.run_main(argv)
                self.assertEqual(status, 2)
                self.assertIn("usage: python3 -m fakeprinter", err)

    def test_port_in_use_gives_1(self) -> None:
        with FakePrinter(synthetic_profile(), port=0) as running:
            port = running.port
            status, out, err = self.run_main(
                ["--port", str(port), "--profile", str(self.profile_path)])
        self.assertEqual(status, 1)
        self.assertEqual(out, "")
        self.assertEqual(err.splitlines(),
                         [f"Cannot listen on port {port}: the port is already in use."])

    def run_with_internal_error(self, debug: bool) -> tuple[int, str, str]:
        argv = ["--port", "0", "--profile", str(self.profile_path)]
        if debug:
            argv.append("--debug")
        with mock.patch.object(FakePrinter, "serve_forever",
                               side_effect=RuntimeError("synthetic internal error")):
            return self.run_main(argv)

    def test_internal_error_without_debug_has_no_traceback(self) -> None:
        status, out, err = self.run_with_internal_error(debug=False)
        self.assertEqual(status, 1)
        self.assertNotIn("Traceback", err)
        self.assertEqual(err.splitlines(), ["Error: synthetic internal error", RUN_AGAIN])

    def test_internal_error_with_debug_prints_the_traceback(self) -> None:
        status, out, err = self.run_with_internal_error(debug=True)
        self.assertEqual(status, 1)
        self.assertIn("Traceback (most recent call last)", err)
        self.assertIn("RuntimeError: synthetic internal error", err)
        self.assertEqual(err.splitlines()[-1], "Error: synthetic internal error")


class DefaultProfileTest(CliTestBase):
    """3.5 and 6.1: the committed Default_Profile is valid and is served by default."""

    def test_default_profile_is_valid_and_served_without_profile(self) -> None:
        path = default_profile_path()
        # Fails, not skips, when the file is missing.
        self.assertTrue(path.is_file(), f"the Default_Profile is missing: {path}")
        stored = load(path)

        # Each INFO_Query that has a stored reply, with the reply a fresh
        # Fake_Printer must send: STATUS in the stored order, PAGECOUNT
        # unchanged because no job has been stored.
        expected: list[tuple[bytes, bytes]] = []
        if stored.pjl_id is not None:
            expected.append((b"INFO ID", stored.pjl_id))
        for reply in stored.pjl_status:
            expected.append((b"INFO STATUS", reply))
        if stored.pjl_pagecount is not None:
            expected.append((b"INFO PAGECOUNT", stored.pjl_pagecount))
        self.assertNotEqual(expected, [], "the Default_Profile has no PJL reply")

        with self.running(["--port", "0"]) as (port, out, result):
            for key, reply in expected:
                with self.subTest(query=key):
                    data = UEL + b"@PJL\r\n@PJL " + key + b"\r\n" + UEL
                    self.assertEqual(query(port, data), reply)
        self.assertEqual(result["status"], 0)
        self.assertEqual(result["stdout"].splitlines()[0],
                         f"Fake printer listening on port {port}. "
                         f"Profile: {path.resolve()}")


if __name__ == "__main__":
    unittest.main()
