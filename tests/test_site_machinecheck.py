from __future__ import annotations

import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from hypothesis import given, strategies as st

from resurrect import system
from resurrect.site import machinecheck

# Synthetic names; none is a name of a real Mac.
NAMES = [("computer name", "Synthetic Mac Mini"),
         ("LocalHostName", "Synthetic-Mac-Mini"),
         ("user name", "synthuser")]


def _result(stdout: bytes, code: int = 0) -> system.CommandResult:
    return system.CommandResult(args=(), returncode=code, stdout=stdout, stderr=b"")


class FindTests(unittest.TestCase):
    def test_clean_text(self):
        self.assertEqual(machinecheck.find_in_text(
            "Brother DCP-1610W (Resurrect)\n<host> <printer> <user>\n", NAMES), [])

    def test_each_kind(self):
        text = "\n".join([
            "made on Synthetic Mac Mini",
            "https://synthetic-mac-mini.local:631/",
            "owner SYNTHUSER",
            "file /Users/someone/x",
            "lpd://192.168.77.77/",
            "ipp://10.0.0.7/",
            "ipp://172.20.1.2/",
            "BRN0123456789AB._ipp._tcp",
        ])
        self.assertEqual(machinecheck.find_in_text(text, NAMES), [
            (1, "computer name"), (2, "LocalHostName"), (3, "user name"),
            (4, "home path"), (5, "private IPv4 address"),
            (6, "private IPv4 address"), (7, "private IPv4 address"),
            (8, "printer Bonjour name")])

    def test_not_inside_longer_words_or_public_addresses(self):
        text = "synthusers\n8.8.8.8\n172.32.0.1\n110.0.0.1\nmacOS 26.5.2\nBRNO\n"
        self.assertEqual(machinecheck.find_in_text(text, NAMES), [])

    @given(st.text())
    def test_never_raises(self, text):
        machinecheck.find_in_text(text, NAMES)


class CheckTests(unittest.TestCase):
    def test_output_names_kind_not_value(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "site"
            folder.mkdir()
            (folder / "index.html").write_text("ok\nby synthuser\n", encoding="utf-8")
            (folder / "data.json").write_text("{}\n", encoding="utf-8")
            (folder / "pkg.pkg").write_bytes(b"\xff\xfe\x00")
            out = io.StringIO()
            count = machinecheck.check([folder], NAMES, out)
        text = out.getvalue()
        self.assertEqual(count, 1)
        self.assertIn("index.html:2: user name\n", text)
        self.assertIn("Not read (not UTF-8 text): ", text)
        self.assertIn("Found 1. Do not publish until they are removed.\n", text)
        self.assertNotIn("synthuser", text)

    def test_clean_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "a.html").write_text("ok\n", encoding="utf-8")
            out = io.StringIO()
            self.assertEqual(machinecheck.check([Path(tmp)], NAMES, out), 0)
        self.assertEqual(out.getvalue(), "No machine names found in 1 files.\n")


class MainTests(unittest.TestCase):
    def _fake(self, answers):
        def run(args, timeout, cwd=None):
            return answers[tuple(args)]
        return run

    def test_names_read_at_run_time(self):
        answers = {("scutil", "--get", "ComputerName"): _result(b"Synthetic Mac Mini\n"),
                   ("scutil", "--get", "LocalHostName"): _result(b"Synthetic-Mac-Mini\n"),
                   ("id", "-un"): _result(b"synthuser\n")}
        with mock.patch("resurrect.system.run", self._fake(answers)):
            self.assertEqual(machinecheck.machine_names(), NAMES)

    def test_failed_name_stops(self):
        answers = {("scutil", "--get", "ComputerName"): _result(b"", 1)}
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch("resurrect.system.run", self._fake(answers)), \
                mock.patch("sys.stderr", new_callable=io.StringIO) as err:
            self.assertEqual(machinecheck.main([tmp]), 1)
        self.assertEqual(err.getvalue(), "Cannot read the computer name: "
                         "scutil --get ComputerName failed. Do not publish.\n")

    def test_exit_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "a.html").write_text("BRN0123456789AB\n", encoding="utf-8")
            with mock.patch.object(machinecheck, "machine_names", return_value=NAMES), \
                    mock.patch("sys.stdout", new_callable=io.StringIO):
                self.assertEqual(machinecheck.main([tmp]), 1)
            (Path(tmp) / "a.html").write_text("ok\n", encoding="utf-8")
            with mock.patch.object(machinecheck, "machine_names", return_value=NAMES), \
                    mock.patch("sys.stdout", new_callable=io.StringIO):
                self.assertEqual(machinecheck.main([tmp]), 0)

    def test_missing_path_exit_2(self):
        with mock.patch("sys.stderr", new_callable=io.StringIO):
            with self.assertRaises(SystemExit) as cm:
                machinecheck.main(["/nonexistent-synthetic-path"])
        self.assertEqual(cm.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
