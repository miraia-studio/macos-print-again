from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from resurrect import system
from resurrect.builder import __main__ as main_module
from resurrect.builder import data as data_module
from resurrect.builder import notarize
from resurrect.builder.errors import Stop

PROFILE = "synthetic-profile"
SUBMISSION = "00000000-0000-0000-0000-000000000000"


def _ok(stdout=b""):
    return system.CommandResult(args=(), returncode=0, stdout=stdout, stderr=b"")


class FakeApple:
    """Stands in for system.run. ``status`` is the notarytool answer.
    stapler staple appends bytes to the package, as stapling changes it."""

    def __init__(self, status="Accepted", submit_stdout=None, log=None):
        self.calls = []
        self.status = status
        self.submit_stdout = submit_stdout
        self.log = log or {"issues": [{"path": "synthetic.pkg/filter",
                                        "message": "The binary is not signed."}]}

    def __call__(self, args, timeout, cwd=None):
        args = list(args)
        self.calls.append(args)
        if args[:3] == ["xcrun", "notarytool", "submit"]:
            if self.submit_stdout is not None:
                return _ok(self.submit_stdout)
            return _ok(json.dumps({"id": SUBMISSION, "status": self.status,
                                   "message": "Processing complete"}).encode())
        if args[:3] == ["xcrun", "notarytool", "log"]:
            return _ok(json.dumps(self.log).encode())
        if args[:3] == ["xcrun", "stapler", "staple"]:
            with open(args[3], "ab") as handle:
                handle.write(b" stapled ticket")
        if args[0] == "spctl":
            return system.CommandResult(args=(), returncode=0, stdout=b"",
                                        stderr=b"synthetic.pkg: accepted\n"
                                               b"source=Notarized Developer ID\n")
        return _ok()


class NotarizeCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name)
        self.pkg = self.folder / "resurrect-synthetic-1.pkg"
        self.pkg.write_bytes(b"signed synthetic package")
        facts = data_module.file_facts(self.pkg)
        self.data = {"format": 2, "package": {
            "file": self.pkg.name, "sha256": facts["sha256"], "size": facts["size"],
            "signed": True, "notarized": False}}
        self.write_data()

    def tearDown(self):
        self.tmp.cleanup()

    def write_data(self):
        (self.folder / "data.json").write_text(data_module.dumps(self.data), encoding="utf-8")

    def read_data(self):
        return json.loads((self.folder / "data.json").read_text(encoding="utf-8"))

    def run_notarize(self, fake, answer="y"):
        def ask(prompt):
            self.prompt = prompt
            if isinstance(answer, BaseException):
                raise answer
            return answer
        out = io.StringIO()
        with mock.patch("resurrect.system.run", fake), contextlib.redirect_stdout(out):
            try:
                status = notarize.notarize(self.folder, PROFILE, ask)
            except Stop as exc:
                status = exc
        return status, out.getvalue()


class AcceptedTests(NotarizeCase):
    def test_accepted(self):
        fake = FakeApple()
        status, out = self.run_notarize(fake)
        self.assertEqual(status, 0)
        pkg = str(self.pkg)
        self.assertEqual(fake.calls, [
            notarize.submit_args(pkg, PROFILE),
            ["xcrun", "stapler", "staple", pkg],
            ["xcrun", "stapler", "validate", pkg],
            ["spctl", "--assess", "--type", "install", "-v", pkg],
        ])
        self.assertEqual(notarize.submit_args(pkg, PROFILE),
                         ["xcrun", "notarytool", "submit", pkg, "--keychain-profile",
                          PROFILE, "--wait", "--output-format", "json"])
        data = self.read_data()
        facts = data_module.file_facts(self.pkg)
        self.assertIs(data["package"]["notarized"], True)
        self.assertEqual(data["package"]["sha256"], facts["sha256"])
        self.assertEqual(data["package"]["size"], facts["size"])
        self.assertNotEqual(data["package"]["sha256"], self.data["package"]["sha256"])
        lines = out.splitlines()
        self.assertTrue(lines[0].startswith("Next: xcrun notarytool submit "))
        self.assertEqual(lines[1], "This sends the package to Apple.")
        self.assertEqual(self.prompt, "Send it? [y/N] ")
        self.assertIn(f"Apple's answer: Accepted (submission {SUBMISSION}).", lines)
        self.assertIn("  source=Notarized Developer ID", lines)
        self.assertEqual(lines[-1], f"Notarized: {self.pkg.name} SHA-256 {facts['sha256']}")
        self.assertNotIn("@", out)
        self.assertEqual(sorted(p.name for p in self.folder.iterdir()),
                         ["data.json", self.pkg.name])

    def test_yes_with_spaces_and_case(self):
        status, _ = self.run_notarize(FakeApple(), answer="  YES ")
        self.assertEqual(status, 0)


class RefusalTests(NotarizeCase):
    def check_nothing_sent(self, answer):
        fake = FakeApple()
        status, _ = self.run_notarize(fake, answer)
        self.assertIsInstance(status, Stop)
        self.assertEqual(status.message, "nothing was sent")
        self.assertEqual(fake.calls, [])
        self.assertEqual(self.read_data(), self.data)

    def test_no(self):
        self.check_nothing_sent("n")

    def test_empty(self):
        self.check_nothing_sent("")

    def test_end_of_input(self):
        self.check_nothing_sent(EOFError())


class RejectedTests(NotarizeCase):
    def test_invalid_prints_issues_and_keeps_data(self):
        fake = FakeApple(status="Invalid")
        status, out = self.run_notarize(fake)
        self.assertEqual(status, 1)
        self.assertEqual(fake.calls[1], ["xcrun", "notarytool", "log", SUBMISSION,
                                         "--keychain-profile", PROFILE])
        self.assertEqual(len(fake.calls), 2)
        self.assertIn("Apple did not accept the package (status Invalid).\n", out)
        self.assertIn("  synthetic.pkg/filter: The binary is not signed.\n", out)
        self.assertEqual(self.read_data(), self.data)

    def test_bad_json_stops(self):
        status, _ = self.run_notarize(FakeApple(submit_stdout=b"not json\n"))
        self.assertIsInstance(status, Stop)
        self.assertTrue(status.message.startswith("cannot read the notarytool answer"))
        self.assertIn("not json", status.message)


class PreconditionTests(NotarizeCase):
    def stops(self, message):
        fake = FakeApple()
        status, _ = self.run_notarize(fake)
        self.assertIsInstance(status, Stop)
        self.assertEqual(status.message, message)
        self.assertEqual(fake.calls, [])

    def test_wrong_sha256(self):
        self.pkg.write_bytes(b"other bytes")
        self.stops(f"{self.pkg} does not have the SHA-256 that data.json names")

    def test_unsigned(self):
        self.data["package"]["signed"] = False
        self.write_data()
        self.stops(f"{self.pkg.name} is not signed; build it with --sign-installer")

    def test_already_notarized(self):
        self.data["package"]["notarized"] = True
        self.write_data()
        self.stops(f"{self.pkg.name} is already notarized")

    def test_missing_package(self):
        self.pkg.unlink()
        self.stops(f"{self.pkg} is not a file")

    def test_package_name_with_slash(self):
        self.data["package"]["file"] = "../x.pkg"
        self.write_data()
        self.stops("data.json names the package '../x.pkg', not a file name")

    def test_no_signed_field(self):
        del self.data["package"]["signed"]
        self.write_data()
        self.stops(f"{self.folder / 'data.json'} has no package object with file, "
                   "sha256, size and signed")


class CommandLineTests(unittest.TestCase):
    def test_profile_required(self):
        with mock.patch("sys.stderr", new_callable=io.StringIO), \
                self.assertRaises(SystemExit) as caught:
            main_module.main(["notarize", "/tmp"])
        self.assertEqual(caught.exception.code, 2)

    def test_stop_line(self):
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch("sys.stderr", new_callable=io.StringIO) as err:
            status = main_module.main(["notarize", tmp, "--keychain-profile", PROFILE])
        self.assertEqual(status, 1)
        self.assertTrue(err.getvalue().startswith("Stopped at notarize: cannot read "))


if __name__ == "__main__":
    unittest.main()
