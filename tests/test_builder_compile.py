from __future__ import annotations
# Tests for resurrect/builder/compile.py with a fake system.run and recorded
# tool outputs, and RealBuildTest, which builds the synthetic filter from a
# local synthetic git repository with the real tools. No network, no sudo.
#
# The fixture texts are shaped after real output of `lipo -archs`,
# `otool -arch <a> -L` and `otool -arch <a> -l`, captured once from a
# clang-built synthetic binary in a temporary folder.
import contextlib
import io
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from resurrect import system
from resurrect.builder import compile as builder_compile
from resurrect.builder import errors
from resurrect.builder import source
from resurrect.builder.errors import Stop
from tests.synthetic_git import make_repository, synthetic_recipe


def otool_libraries(path, *libraries):
    lines = [f"{path}:"]
    for library in libraries:
        lines.append(
            f"\t{library} (compatibility version 1.0.0, current version 1356.0.0)"
        )
    return "\n".join(lines) + "\n"


def otool_load_commands(path, minos="11.0", build_version=True):
    text = (
        f"{path}:\n"
        "Load command 0\n"
        "      cmd LC_SEGMENT_64\n"
        "  cmdsize 72\n"
        "  segname __PAGEZERO\n"
        "   vmaddr 0x0000000000000000\n"
        "   vmsize 0x0000000100000000\n"
        "Load command 1\n"
        "      cmd LC_UUID\n"
        "  cmdsize 24\n"
        "    uuid 59DA7BBE-C2CE-39D9-A706-A7FF054ADF23\n"
    )
    if build_version:
        text += (
            "Load command 2\n"
            "      cmd LC_BUILD_VERSION\n"
            "  cmdsize 32\n"
            " platform 1\n"
            f"    minos {minos}\n"
            "      sdk 26.5\n"
            "   ntools 1\n"
            "     tool 3\n"
            "  version 1267.0\n"
        )
    else:
        text += (
            "Load command 2\n"
            "      cmd LC_VERSION_MIN_MACOSX\n"
            "  cmdsize 16\n"
            "  version 11.0\n"
            "      sdk 26.5\n"
        )
    text += (
        "Load command 3\n"
        "      cmd LC_LOAD_DYLIB\n"
        "  cmdsize 56\n"
        "     name /usr/lib/libSystem.B.dylib (offset 24)\n"
    )
    return text


class FakeTools:
    """Stands in for system.run: answers by argument list, records calls."""

    def __init__(self, outputs=None, failures=None):
        self.outputs = outputs or {}
        self.failures = failures or {}
        self.calls = []

    def __call__(self, args, timeout):
        args = list(args)
        self.calls.append((args, timeout))
        key = tuple(args)
        if key in self.failures:
            code, stderr = self.failures[key]
            return system.CommandResult(args=key, returncode=code,
                                        stdout=b"", stderr=stderr)
        return system.CommandResult(args=key, returncode=0,
                                    stdout=self.outputs.get(key, "").encode(),
                                    stderr=b"")


def good_outputs(path):
    p = str(path)
    outputs = {("lipo", "-archs", p): "x86_64 arm64\n"}
    for arch in builder_compile.ARCHITECTURES:
        outputs[("otool", "-arch", arch, "-L", p)] = otool_libraries(
            p, "/usr/lib/libSystem.B.dylib", "/System/Library/Frameworks/"
            "CoreFoundation.framework/Versions/A/CoreFoundation")
        outputs[("otool", "-arch", arch, "-l", p)] = otool_load_commands(p)
    return outputs


def call(fake, function, *args):
    """Run function with the fake; return (result or Stop, printed text)."""
    out = io.StringIO()
    with mock.patch("resurrect.system.run", fake), contextlib.redirect_stdout(out):
        try:
            outcome = function(*args)
        except Stop as stop:
            outcome = stop
    return outcome, out.getvalue()


class FilterFileTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.work_folder = Path(self.tmp.name)
        self.path = self.work_folder / "build" / "synthetic-filter"
        self.path.parent.mkdir()
        self.path.write_bytes(b"synthetic filter binary")


class RunStepsTest(unittest.TestCase):
    def test_steps_run_in_order_with_placeholders_replaced(self):
        steps = [
            ["cmake", "-S", "{src}", "-B", "{work}", "-DX={src}/a;{work}/b"],
            ["make", "-C", "{work}", "-j", "{jobs}", "synthetic-filter"],
            ["cp", "{src}/synthetic.drv", "{work}/synthetic.drv"],
        ]
        recipe = synthetic_recipe("file:///synthetic", "a" * 40, build=steps)
        fake = FakeTools()
        with mock.patch("os.cpu_count", return_value=7):
            result, printed = call(fake, builder_compile.run_steps,
                                   recipe, "/w/src/s", "/w/build")
        self.assertIsNone(result)
        self.assertEqual(fake.calls, [
            (["cmake", "-S", "/w/src/s", "-B", "/w/build",
              "-DX=/w/src/s/a;/w/build/b"], errors.BUILD_STEP_TIMEOUT),
            (["make", "-C", "/w/build", "-j", "7", "synthetic-filter"],
             errors.BUILD_STEP_TIMEOUT),
            (["cp", "/w/src/s/synthetic.drv", "/w/build/synthetic.drv"],
             errors.BUILD_STEP_TIMEOUT),
        ])
        for args, _ in fake.calls:
            self.assertIsInstance(args, list)
        self.assertEqual(printed.splitlines()[1],
                         "$ make -C /w/build -j 7 synthetic-filter")

    def test_unknown_cpu_count_gives_one_job(self):
        with mock.patch("os.cpu_count", return_value=None):
            self.assertEqual(builder_compile.expand(["-j", "{jobs}"], "s", "w"),
                             ["-j", "1"])

    def test_failing_step_stops_at_build_and_runs_no_later_step(self):
        steps = [["cmake", "-B", "{work}"], ["make", "-C", "{work}"],
                 ["cp", "a", "b"]]
        recipe = synthetic_recipe("file:///synthetic", "a" * 40, build=steps)
        fake = FakeTools(failures={
            ("make", "-C", "/w/build"): (2, b"error: synthetic.c:1: oops\n"),
        })
        stop, _ = call(fake, builder_compile.run_steps, recipe, "/w/src", "/w/build")
        self.assertIsInstance(stop, Stop)
        self.assertEqual(stop.step, "build")
        self.assertEqual(stop.message,
                         "make -C /w/build exited with status 2\n"
                         "Last lines of its error output:\n"
                         "error: synthetic.c:1: oops")
        self.assertEqual(len(fake.calls), 2)


class BuildFolderTest(unittest.TestCase):
    def test_creates_empty_build_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = builder_compile.make_build_folder(tmp)
            self.assertEqual(path, Path(tmp) / "build")
            self.assertEqual(list(path.iterdir()), [])

    def test_existing_folder_stops(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "build").mkdir()
            with self.assertRaises(Stop) as caught:
                builder_compile.make_build_folder(tmp)
        self.assertEqual(caught.exception.step, "build")
        self.assertEqual(caught.exception.message,
                         f"cannot create the build folder {Path(tmp) / 'build'}: "
                         "File exists")

    def test_folder_that_cannot_be_made_stops(self):
        with tempfile.TemporaryDirectory() as tmp:
            blocker = Path(tmp) / "work"
            blocker.write_bytes(b"synthetic file in the way")
            with self.assertRaises(Stop) as caught:
                builder_compile.make_build_folder(blocker)
        self.assertEqual(caught.exception.step, "build")
        self.assertEqual(caught.exception.message,
                         f"cannot create the build folder {blocker / 'build'}: "
                         "Not a directory")


class FilterPathTest(unittest.TestCase):
    def test_filter_is_in_work(self):
        recipe = synthetic_recipe("file:///synthetic", "a" * 40)
        self.assertEqual(builder_compile.filter_path(recipe, "/w/build"),
                         Path("/w/build/synthetic-filter"))


class CheckFilterTest(FilterFileTest):
    def check(self, outputs):
        fake = FakeTools(outputs)
        outcome, _ = call(fake, builder_compile.check_filter, self.path, self.work_folder)
        return outcome, fake

    def assertStop(self, outcome, message):
        self.assertIsInstance(outcome, Stop)
        self.assertEqual(outcome.step, "filter check")
        self.assertEqual(outcome.message, message)

    def test_good_filter_passes_with_all_commands(self):
        outcome, fake = self.check(good_outputs(self.path))
        self.assertIsNone(outcome)
        p = str(self.path)
        self.assertEqual([args for args, _ in fake.calls], [
            ["lipo", "-archs", p],
            ["otool", "-arch", "arm64", "-L", p],
            ["otool", "-arch", "x86_64", "-L", p],
            ["otool", "-arch", "arm64", "-l", p],
            ["otool", "-arch", "x86_64", "-l", p],
        ])
        for _, timeout in fake.calls:
            self.assertEqual(timeout, errors.COMMAND_TIMEOUT)

    def test_missing_filter(self):
        self.path.unlink()
        outcome, fake = self.check(good_outputs(self.path))
        self.assertStop(outcome, f"the filter {self.path} was not built")
        self.assertEqual(fake.calls, [])

    def test_filter_that_is_a_folder(self):
        self.path.unlink()
        self.path.mkdir()
        outcome, _ = self.check(good_outputs(self.path))
        self.assertStop(outcome, f"the filter {self.path} was not built")

    def test_one_architecture_only(self):
        outputs = good_outputs(self.path)
        outputs[("lipo", "-archs", str(self.path))] = "arm64\n"
        outcome, fake = self.check(outputs)
        self.assertStop(outcome, f"lipo -archs lists arm64 for {self.path}; "
                                 "it must list arm64 and x86_64")
        self.assertEqual(len(fake.calls), 1)

    def test_empty_lipo_output(self):
        outputs = good_outputs(self.path)
        outputs[("lipo", "-archs", str(self.path))] = ""
        outcome, _ = self.check(outputs)
        self.assertStop(outcome, f"lipo -archs lists nothing for {self.path}; "
                                 "it must list arm64 and x86_64")

    def test_library_under_opt(self):
        outputs = good_outputs(self.path)
        outputs[("otool", "-arch", "arm64", "-L", str(self.path))] = otool_libraries(
            self.path, "/usr/lib/libSystem.B.dylib", "/opt/homebrew/lib/libfoo.dylib")
        outcome, fake = self.check(outputs)
        self.assertStop(outcome,
                        f"the arm64 part of {self.path} links against "
                        "/opt/homebrew/lib/libfoo.dylib, which is outside "
                        "/usr/lib/ and /System/")
        self.assertEqual(len(fake.calls), 2)

    def test_disallowed_library_only_in_x86_64_half(self):
        outputs = good_outputs(self.path)
        outputs[("otool", "-arch", "x86_64", "-L", str(self.path))] = otool_libraries(
            self.path, "/usr/lib/libSystem.B.dylib", "/usr/local/lib/libbar.1.dylib")
        outcome, fake = self.check(outputs)
        self.assertStop(outcome,
                        f"the x86_64 part of {self.path} links against "
                        "/usr/local/lib/libbar.1.dylib, which is outside "
                        "/usr/lib/ and /System/")
        self.assertEqual([args[2] for args, _ in fake.calls[1:]],
                         ["arm64", "x86_64"])

    def test_minos_12_in_one_half(self):
        outputs = good_outputs(self.path)
        outputs[("otool", "-arch", "x86_64", "-l", str(self.path))] = (
            otool_load_commands(self.path, minos="12.0"))
        outcome, fake = self.check(outputs)
        self.assertStop(outcome, f"the x86_64 part of {self.path} has minos 12.0; "
                                 "it must be 11.0")
        self.assertEqual(len(fake.calls), 5)

    def test_no_build_version(self):
        outputs = good_outputs(self.path)
        outputs[("otool", "-arch", "arm64", "-l", str(self.path))] = (
            otool_load_commands(self.path, build_version=False))
        outcome, _ = self.check(outputs)
        self.assertStop(outcome, f"the arm64 part of {self.path} has no "
                                 "LC_BUILD_VERSION with minos")

    def test_failing_lipo_stops_at_filter_check(self):
        fake = FakeTools(good_outputs(self.path), failures={
            ("lipo", "-archs", str(self.path)): (1, b"fatal error: not a file\n"),
        })
        outcome, _ = call(fake, builder_compile.check_filter, self.path, self.work_folder)
        self.assertStop(outcome,
                        f"lipo -archs {self.path} exited with status 1\n"
                        "Last lines of its error output:\n"
                        "fatal error: not a file")


    def test_work_folder_path_in_filter_stops_after_all_commands(self):
        self.path.write_bytes(b"\x00synthetic\x00" + str(self.work_folder).encode()
                              + b"/build/CMakeFiles/synthetic.dir/main.cc.o\x00")
        outcome, fake = self.check(good_outputs(self.path))
        self.assertStop(outcome,
                        f"the filter {self.path} contains the work folder path "
                        f"{os.path.abspath(self.work_folder)}; build it without "
                        "debug information")
        self.assertEqual(len(fake.calls), 5)

    def test_work_folder_path_with_links_resolved_stops(self):
        real = self.work_folder / "real"
        real.mkdir()
        link = self.work_folder / "link"
        link.symlink_to(real)
        self.path.write_bytes(b"\x00" + os.path.realpath(link).encode() + b"/src\x00")
        fake = FakeTools(good_outputs(self.path))
        outcome, _ = call(fake, builder_compile.check_filter, self.path, link)
        self.assertStop(outcome,
                        f"the filter {self.path} contains the work folder path "
                        f"{os.path.realpath(link)}; build it without debug "
                        "information")

    def test_other_temporary_paths_pass(self):
        self.path.write_bytes(b"/usr/lib/libcups.2.dylib\x00/tmp/elsewhere\x00")
        outcome, _ = self.check(good_outputs(self.path))
        self.assertIsNone(outcome)


class WorkFolderFormsTest(unittest.TestCase):
    def test_private_prefix_is_also_searched_without_it(self):
        forms = builder_compile.work_folder_forms("/private/var/synthetic-work")
        self.assertIn("/private/var/synthetic-work", forms)
        self.assertIn("/var/synthetic-work", forms)

    def test_forms_have_no_duplicates(self):
        forms = builder_compile.work_folder_forms("/synthetic-work-that-does-not-exist")
        self.assertEqual(forms, ["/synthetic-work-that-does-not-exist"])


INTEGRATION_TOOLS = ("git", "clang", "lipo", "otool", "cp")


def missing_tool():
    for tool in INTEGRATION_TOOLS:
        if shutil.which(tool) is None:
            return tool
    return None


@unittest.skipIf(missing_tool() is not None,
                 f"needs {missing_tool()}, which is not installed")
class RealBuildTest(unittest.TestCase):
    """Builds the synthetic filter with the real tools, through the same
    source path as the builder: fetch into a temporary Cache, make the
    Source_Archive, unpack it, then run the steps and the Filter checks."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="synthetic-compile-")
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.url, self.commit = make_repository(self.tmp)
        self.work = self.tmp / "work"
        self.work.mkdir()

    def quiet(self, function, *args, **kwargs):
        with contextlib.redirect_stdout(io.StringIO()):
            return function(*args, **kwargs)

    def build(self, recipe):
        clone = self.quiet(source.ensure_commit, recipe,
                           cache=self.tmp / "cache", yes=True)
        out = self.tmp / "out"
        out.mkdir()
        archive, _ = self.quiet(source.make_archive, recipe, clone, out)
        src = source.unpack(recipe, archive, self.work)
        work = builder_compile.make_build_folder(self.work)
        self.quiet(builder_compile.run_steps, recipe, src, work)
        return builder_compile.filter_path(recipe, work)

    def test_synthetic_filter_passes_every_check(self):
        recipe = synthetic_recipe(self.url, self.commit)
        path = self.build(recipe)
        self.assertEqual(path, self.work / "build" / "synthetic-filter")
        self.assertIsNone(self.quiet(builder_compile.check_filter, path, self.work))

    def test_single_architecture_filter_stops_at_lipo(self):
        steps = [["clang", "-arch", "arm64", "-mmacosx-version-min=11.0",
                  "-o", "{work}/synthetic-filter", "{src}/synthetic-filter.c"]]
        recipe = synthetic_recipe(self.url, self.commit, build=steps)
        path = self.build(recipe)
        with self.assertRaises(Stop) as caught:
            self.quiet(builder_compile.check_filter, path, self.work)
        self.assertEqual(caught.exception.step, "filter check")
        self.assertEqual(caught.exception.message,
                         f"lipo -archs lists arm64 for {path}; "
                         "it must list arm64 and x86_64")


    def test_filter_with_debug_information_stops_at_work_folder(self):
        steps = [["clang", "-g", "-arch", "arm64", "-arch", "x86_64",
                  "-mmacosx-version-min=11.0",
                  "-o", "{work}/synthetic-filter", "{src}/synthetic-filter.c"]]
        recipe = synthetic_recipe(self.url, self.commit, build=steps)
        path = self.build(recipe)
        with self.assertRaises(Stop) as caught:
            self.quiet(builder_compile.check_filter, path, self.work)
        self.assertEqual(caught.exception.step, "filter check")
        self.assertIn("contains the work folder path", caught.exception.message)
        self.assertTrue(caught.exception.message.endswith(
            "; build it without debug information"))

class ParserTest(unittest.TestCase):
    def test_libraries_skip_header_line(self):
        text = otool_libraries("/w/f", "/usr/lib/libSystem.B.dylib",
                               "/usr/lib/libc++.1.dylib")
        self.assertEqual(builder_compile.libraries(text),
                         ["/usr/lib/libSystem.B.dylib", "/usr/lib/libc++.1.dylib"])

    def test_minos_values_read_only_build_version(self):
        self.assertEqual(builder_compile.minos_values(otool_load_commands("/w/f")),
                         ["11.0"])
        self.assertEqual(builder_compile.minos_values(
            otool_load_commands("/w/f", build_version=False)), [])


if __name__ == "__main__":
    unittest.main()
