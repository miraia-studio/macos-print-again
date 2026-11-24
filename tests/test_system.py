from __future__ import annotations

import subprocess
import sys
import unittest
from unittest import mock

from resurrect import system


class RunRealCommandTest(unittest.TestCase):
    def test_captures_stdout_stderr_and_zero_status(self):
        code = "import sys; sys.stdout.write('out'); sys.stderr.write('err')"
        result = system.run([sys.executable, "-c", code], timeout=30)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, b"out")
        self.assertEqual(result.stderr, b"err")
        self.assertEqual(result.args, (sys.executable, "-c", code))

    def test_non_zero_status_is_returned_not_raised(self):
        code = "import sys; sys.stderr.write('bad'); sys.exit(3)"
        result = system.run([sys.executable, "-c", code], timeout=30)
        self.assertEqual(result.returncode, 3)
        self.assertEqual(result.stdout, b"")
        self.assertEqual(result.stderr, b"bad")


class RunCallsSubprocessTest(unittest.TestCase):
    def test_passes_list_without_shell_with_capture_and_timeout(self):
        completed = subprocess.CompletedProcess(
            args=["lpstat", "-p"], returncode=0, stdout=b"", stderr=b""
        )
        with mock.patch(
            "resurrect.system.subprocess.run", return_value=completed
        ) as fake_run:
            system.run(("lpstat", "-p"), timeout=7)

        fake_run.assert_called_once()
        call_args, call_kwargs = fake_run.call_args
        self.assertEqual(len(call_args), 1)
        self.assertIsInstance(call_args[0], list)
        self.assertEqual(call_args[0], ["lpstat", "-p"])
        self.assertNotEqual(call_kwargs.get("shell"), True)
        self.assertIs(call_kwargs.get("capture_output"), True)
        self.assertEqual(call_kwargs.get("timeout"), 7)


class RunErrorMessageTest(unittest.TestCase):
    def test_program_not_found(self):
        with mock.patch(
            "resurrect.system.subprocess.run",
            side_effect=FileNotFoundError(2, "No such file or directory"),
        ):
            with self.assertRaises(system.CommandError) as ctx:
                system.run(["ipptool", "-t"], timeout=30)
        self.assertEqual(str(ctx.exception), "ipptool was not found")

    def test_timeout(self):
        with mock.patch(
            "resurrect.system.subprocess.run",
            side_effect=subprocess.TimeoutExpired(cmd=["ipptool"], timeout=30),
        ):
            with self.assertRaises(system.CommandError) as ctx:
                system.run(["ipptool", "-t"], timeout=30)
        self.assertEqual(
            str(ctx.exception), "ipptool did not finish within 30 seconds"
        )


if __name__ == "__main__":
    unittest.main()
