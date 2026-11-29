from __future__ import annotations

import contextlib
import importlib.util
import io
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

from resurrect import system
from resurrect.builder import errors

REPO = Path(__file__).resolve().parents[1]
BUILDER = REPO / "resurrect" / "builder"


class FakeRun:
    """Stands in for resurrect.system.run and records each call."""

    def __init__(self, returncode=0, stdout=b"", stderr=b"", error=None):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr
        self.error = error
        self.calls = []

    def __call__(self, args, timeout):
        self.calls.append((list(args), timeout))
        if self.error is not None:
            raise self.error
        return system.CommandResult(
            args=tuple(args),
            returncode=self.returncode,
            stdout=self.stdout,
            stderr=self.stderr,
        )


def run_with(fake, args, step="build", **kwargs):
    """Call errors.run with a fake system.run; return (result or Stop, stdout)."""
    out = io.StringIO()
    with mock.patch("resurrect.system.run", fake), contextlib.redirect_stdout(out):
        try:
            outcome = errors.run(args, step, **kwargs)
        except errors.Stop as stop:
            outcome = stop
    return outcome, out.getvalue()


class PrintedCommandTest(unittest.TestCase):
    def test_prints_dollar_and_quoted_command_before_running(self):
        fake = FakeRun(stdout=b"arm64 x86_64\n")
        result, printed = run_with(fake, ["lipo", "-archs", "/tmp/a b/filter"])
        self.assertEqual(printed, "$ lipo -archs '/tmp/a b/filter'\n")
        self.assertEqual(fake.calls, [(["lipo", "-archs", "/tmp/a b/filter"], 300)])
        self.assertEqual(result.stdout, b"arm64 x86_64\n")

    def test_timeout_is_passed_on(self):
        fake = FakeRun()
        run_with(fake, ["make"], timeout=errors.BUILD_STEP_TIMEOUT)
        self.assertEqual(fake.calls, [(["make"], 1800)])

    def test_command_is_printed_when_it_fails(self):
        fake = FakeRun(returncode=1)
        _, printed = run_with(fake, ["make", "-j", "8"])
        self.assertEqual(printed, "$ make -j 8\n")


class StopTextTest(unittest.TestCase):
    def test_non_zero_status_with_last_20_lines_of_stderr(self):
        stderr = "".join(f"line {n}\n" for n in range(1, 26)).encode()
        fake = FakeRun(returncode=2, stderr=stderr)
        stop, _ = run_with(fake, ["make", "-C", "/tmp/work"], step="build")
        self.assertIsInstance(stop, errors.Stop)
        self.assertEqual(stop.step, "build")
        expected = (
            "make -C /tmp/work exited with status 2\n"
            "Last lines of its error output:\n"
            + "\n".join(f"line {n}" for n in range(6, 26))
        )
        self.assertEqual(stop.message, expected)
        self.assertEqual(str(stop), expected)

    def test_non_zero_status_without_stderr(self):
        fake = FakeRun(returncode=1)
        stop, _ = run_with(fake, ["cupstestppd", "-W", "filters", "x.ppd.gz"],
                           step="settings files")
        self.assertEqual(stop.step, "settings files")
        self.assertEqual(
            str(stop), "cupstestppd -W filters x.ppd.gz exited with status 1"
        )

    def test_show_stdout_adds_whole_output_before_stderr_tail(self):
        stdout = "".join(f"out {n}\n" for n in range(1, 31)).encode()
        fake = FakeRun(returncode=1, stdout=stdout, stderr=b"synthetic error\n")
        stop, _ = run_with(fake, ["cupstestppd", "-W", "filters", "x.ppd.gz"],
                           step="settings files", show_stdout=True)
        self.assertEqual(
            str(stop),
            "cupstestppd -W filters x.ppd.gz exited with status 1\n"
            "Its output:\n"
            + "\n".join(f"out {n}" for n in range(1, 31))
            + "\nLast lines of its error output:\nsynthetic error",
        )

    def test_show_stdout_with_empty_output_adds_nothing(self):
        fake = FakeRun(returncode=1)
        stop, _ = run_with(fake, ["cupstestppd", "x.ppd.gz"],
                           step="settings files", show_stdout=True)
        self.assertEqual(str(stop), "cupstestppd x.ppd.gz exited with status 1")

    def test_stdout_not_shown_by_default(self):
        fake = FakeRun(returncode=1, stdout=b"synthetic output\n")
        stop, _ = run_with(fake, ["make"])
        self.assertEqual(str(stop), "make exited with status 1")

    def test_missing_program(self):
        fake = FakeRun(error=system.CommandError("lipo was not found"))
        stop, _ = run_with(fake, ["lipo", "-archs", "filter"], step="filter check")
        self.assertIsInstance(stop, errors.Stop)
        self.assertEqual(stop.step, "filter check")
        self.assertEqual(
            str(stop), "lipo -archs filter could not run: lipo was not found"
        )


class ModuleNameTest(unittest.TestCase):
    """No builder module may share a name with a module found on sys.path.

    The power runs the builder from its scripts/ folder, so a module such as
    errors.py must not hide or be hidden by a standard library module.
    """

    def _outside_path(self):
        repo_folders = {REPO, REPO / "tests"}
        kept = []
        for entry in sys.path:
            folder = Path(entry or os.getcwd()).resolve()
            if folder not in repo_folders:
                kept.append(entry)
        return kept

    def test_builder_module_names_are_not_taken(self):
        names = sorted(
            p.stem for p in BUILDER.glob("*.py")
            if p.name not in ("__init__.py", "__main__.py")
        )
        self.assertIn("errors", names)
        with mock.patch.object(sys, "path", self._outside_path()):
            importlib.invalidate_caches()
            for name in names:
                with self.subTest(module=name):
                    self.assertIsNone(
                        importlib.util.find_spec(name),
                        f"{name}.py in resurrect/builder/ has the name of "
                        "another module",
                    )


if __name__ == "__main__":
    unittest.main()
