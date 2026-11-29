from __future__ import annotations
# Tests for the build command in resurrect/builder/__main__.py.
#
# No real tool runs here. Each test either replaces resurrect.system.run
# with a fake, or replaces the module functions build_recipe calls. Work
# folders are made under a temporary folder (tempfile.tempdir is patched),
# so the tests can find them by name and leave nothing behind. Every
# recipe, source and output is synthetic.
import contextlib
import hashlib
import io
import json
import os
import shlex
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from resurrect import system
from resurrect.builder import compile as compile_module
from resurrect.builder import data as data_module
from resurrect.builder import package as package_module
from resurrect.builder import pkgcheck, ppdfiles, source
from resurrect.builder import recipe as recipe_module
from resurrect.builder.__main__ import main
from resurrect.builder.errors import Stop
from resurrect.builder.ppd import Excluded, Prepared
from tests.synthetic_git import DRIVER_DIR, synthetic_recipe
from tests.test_builder_recipe import synthetic_raw, write_folder

URL = "file:///synthetic-driver-repository"
COMMIT = "0123456789abcdef0123456789abcdef01234567"
TOP = f"synthetic-{COMMIT}"
ARCHIVE_NAME = f"synthetic-{COMMIT}.tar.gz"
PKG_NAME = "resurrect-synthetic-1.pkg"
PKG_BYTES = b"synthetic package bytes"
ARCHIVE_BYTES = b"synthetic archive bytes"
DEV_LINE = ("Development build: the identifier prefix is invalid.resurrect. "
            "Do not publish this package.")
OTHER_PREFIX = "io.github.synthetic"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def prepared(model: str) -> Prepared:
    return Prepared(
        source=f"{model}.ppd", hand_written=False,
        file_name=f"Resurrect-synthetic-{model.replace(' ', '-')}.ppd.gz",
        use_name=f"Synthetic {model} (Resurrect)", model_name=f"Synthetic {model}",
        manufacturer="Synthetic", product=None, device_id=None,
        data=b"synthetic", gz=b"synthetic gz")


def source_tar() -> bytes:
    """A tar of tests/synthetic_driver/ under <id>-<commit>/, as git archive
    would give it."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as tar:
        folder = tarfile.TarInfo(TOP)
        folder.type, folder.mode = tarfile.DIRTYPE, 0o755
        tar.addfile(folder)
        for path in sorted(DRIVER_DIR.iterdir()):
            content = path.read_bytes()
            info = tarfile.TarInfo(f"{TOP}/{path.name}")
            info.size, info.mode = len(content), 0o644
            tar.addfile(info, io.BytesIO(content))
    return buffer.getvalue()


class FakeGitAndFailingBuild:
    """Stands in for system.run: answers git clone, rev-parse and archive,
    and fails the first build step. Records every argument list."""

    STDERR = b"synthetic-filter.c:1: synthetic error\n"

    def __init__(self):
        self.calls = []

    def __call__(self, args, timeout):
        args = list(args)
        self.calls.append(args)
        stdout, code, stderr = b"", 0, b""
        if args[:2] == ["git", "clone"]:
            Path(args[-1]).mkdir(parents=True)
        elif args[0] == "git" and "archive" in args:
            stdout = source_tar()
        elif args[0] == "clang":
            code, stderr = 1, self.STDERR
        return system.CommandResult(args=tuple(args), returncode=code,
                                    stdout=stdout, stderr=stderr)


class NoCommands:
    """A system.run that records calls; tests assert it stays empty."""

    def __init__(self):
        self.calls = []

    def __call__(self, args, timeout):
        self.calls.append(list(args))
        raise AssertionError(f"unexpected command {args}")


class MainCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="synthetic-main-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.tmpdir = self.root / "tmp"
        self.tmpdir.mkdir()
        patcher = mock.patch.object(tempfile, "tempdir", str(self.tmpdir))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.cache = self.root / "cache"
        self.out = self.root / "out" / "synthetic-out"
        self.recipe = synthetic_recipe(URL, COMMIT)
        self.load = mock.Mock(return_value=self.recipe)
        self.prefixes = []

    def run_main(self, argv, run=None):
        """Run main() with recipe.load patched; return (status, stdout, stderr)."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(recipe_module, "load", self.load))
            stack.enter_context(mock.patch("resurrect.system.run", run or NoCommands()))
            stack.enter_context(contextlib.redirect_stdout(out))
            stack.enter_context(contextlib.redirect_stderr(err))
            try:
                status = main(argv)
            except SystemExit as exc:
                status = exc.code
        return status, out.getvalue(), err.getvalue()

    def build_args(self, *extra, out=None):
        out = self.out if out is None else out
        return ["build", "recipes/synthetic", "--out", str(out),
                "--cache", str(self.cache), *extra]

    def work_folders(self):
        return sorted(self.tmpdir.glob("resurrect-builder-synthetic-*"))

    def partials(self, parent=None):
        parent = self.out.parent if parent is None else parent
        return sorted(parent.glob(".*.partial-*")) if parent.exists() else []

    def fake_steps(self, stack, run_steps=None):
        """Replace every module function build_recipe calls that would run
        a tool. data.build_data and write_data stay real."""
        def make_archive(recipe, clone, temp_out):
            path = Path(temp_out) / ARCHIVE_NAME
            path.write_bytes(ARCHIVE_BYTES)
            return path, sha(ARCHIVE_BYTES)

        def unpack(recipe, archive, work_folder):
            src = Path(work_folder) / "src" / TOP
            src.mkdir(parents=True)
            return src

        def make_package(recipe, built_filter, prepared_files, src, archive_name,
                         archive_sha256, prefix, work_folder, temp_out):
            self.prefixes.append(prefix)
            path = Path(temp_out) / PKG_NAME
            path.write_bytes(PKG_BYTES)
            return package_module.PackageResult(
                path=path,
                identifiers=[f"{prefix}.synthetic.{p}" for p in ("filter", "ppds", "docs")],
                components=[],
                installed=[package_module.Installed(
                    "/usr/libexec/cups/filter/synthetic-filter-resurrect-1", "755")])

        patches = [
            (source, "ensure_commit", mock.Mock(return_value=self.cache / "synthetic")),
            (source, "make_archive", make_archive),
            (source, "unpack", unpack),
            (source, "check_licence", mock.Mock(return_value=None)),
            (compile_module, "run_steps", run_steps or mock.Mock(return_value=None)),
            (compile_module, "check_filter", mock.Mock(return_value=None)),
            (ppdfiles, "prepare_settings", mock.Mock(return_value=(
                [prepared("Model One"), prepared("Model Two")],
                [Excluded("Synthetic Excluded", "excluded.ppd", "synthetic: left out")]))),
            (package_module, "make_package", make_package),
            (pkgcheck, "check_package", mock.Mock(return_value=0)),
            (data_module, "macos_version", mock.Mock(return_value="26.0")),
        ]
        for module, name, value in patches:
            stack.enter_context(mock.patch.object(module, name, value))

    def faked_build(self, argv, run_steps=None):
        with contextlib.ExitStack() as stack:
            self.fake_steps(stack, run_steps)
            return self.run_main(argv)

    def summary(self, out_shown) -> str:
        return (
            f"Built synthetic 1 at commit {COMMIT}.\n"
            f"Files in {out_shown}:\n"
            f"  {PKG_NAME}  SHA-256 {sha(PKG_BYTES)}\n"
            f"  {ARCHIVE_NAME}  SHA-256 {sha(ARCHIVE_BYTES)}\n"
            "  data.json\n"
            'Models (2), with the name to expect in "Use":\n'
            "  Synthetic Model One  ->  Synthetic Model One (Resurrect)\n"
            "  Synthetic Model Two  ->  Synthetic Model Two (Resurrect)\n"
            "Left out (1):\n"
            "  Synthetic Excluded: synthetic: left out\n"
        )


class StartTest(MainCase):
    def test_root_stops_before_anything_else(self):  # 5.1
        run = NoCommands()
        with mock.patch("os.geteuid", return_value=0):
            status, out, err = self.run_main(self.build_args("--yes"), run)
        self.assertEqual(status, 1)
        self.assertEqual(out, "")
        self.assertEqual(err, "Stopped at start: do not run the builder as root or with sudo.\n")
        self.assertEqual(run.calls, [])
        self.load.assert_not_called()
        self.assertEqual(self.work_folders(), [])
        self.assertFalse(self.out.parent.exists())
        self.assertFalse(self.cache.exists())

    def test_bad_prefix_exits_2_before_anything(self):  # 5.3, 7.1
        for value in ["invalid", "", "Invalid.Resurrect", "a..b", ".a.b", "a.b.",
                      "a_b.c", "a b.c", "a.b/c", "é.b"]:
            with self.subTest(value=value):
                status, out, err = self.run_main(
                    self.build_args("--identifier-prefix", value))
                self.assertEqual(status, 2)
                self.assertEqual(out, "")
                self.assertIn(f"argument --identifier-prefix: {value!r} is not two or more "
                              "parts of lowercase letters, digits and hyphens separated "
                              "by dots", err)
        self.load.assert_not_called()
        self.assertEqual(self.work_folders(), [])
        self.assertFalse(self.out.parent.exists())

    def test_other_invalid_arguments_exit_2(self):  # 7.1
        for argv in [["build"], ["build", "recipes/synthetic", "--unknown"], []]:
            with self.subTest(argv=argv):
                status, out, _ = self.run_main(argv)
                self.assertEqual(status, 2)
                self.assertEqual(out, "")
        self.load.assert_not_called()

    def test_out_exists_stops_and_is_untouched(self):  # 6.2
        self.out.mkdir(parents=True)
        (self.out / "synthetic-kept.txt").write_bytes(b"synthetic")
        status, out, err = self.run_main(self.build_args("--yes"))
        self.assertEqual(status, 1)
        self.assertEqual(out, "")
        self.assertEqual(err, f"Stopped at output: {self.out} already exists. "
                              "Choose another --out or remove it yourself.\n")
        self.assertEqual(os.listdir(self.out), ["synthetic-kept.txt"])
        self.assertEqual((self.out / "synthetic-kept.txt").read_bytes(), b"synthetic")
        self.load.assert_not_called()
        self.assertEqual(self.work_folders(), [])
        self.assertEqual(self.partials(), [])

    def test_https_rule_applies_to_a_file_url_recipe(self):
        # The real recipe.load, on a folder whose recipe.json has a file:// source.
        raw = synthetic_raw()
        raw["source"] = URL
        folder = write_folder(self.root / "recipes", raw)
        run = NoCommands()
        out, err = io.StringIO(), io.StringIO()
        with mock.patch("resurrect.system.run", run), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            status = main(["build", str(folder), "--out", str(self.out),
                           "--cache", str(self.cache), "--yes"])
        self.assertEqual(status, 1)
        self.assertEqual(out.getvalue(), "")
        self.assertEqual(err.getvalue(),
                         f'Stopped at recipe: {folder / "recipe.json"}: field "source" '
                         f"must be an https:// URL: {URL}.\n")
        self.assertEqual(run.calls, [])
        self.assertEqual(self.work_folders(), [])
        self.assertFalse(self.cache.exists())
        self.assertFalse(self.out.parent.exists())


class StopHalfwayTest(MainCase):
    def test_failing_build_step_through_build_recipe(self):  # 6.3, 6.4, 7.2
        run = FakeGitAndFailingBuild()
        status, out, err = self.run_main(self.build_args("--yes"), run)
        self.assertEqual(status, 1)
        works = self.work_folders()
        self.assertEqual(len(works), 1)
        work = works[0]
        step = [a.replace("{work}", str(work / "build"))
                 .replace("{src}", str(work / "src" / TOP))
                for a in json.loads((DRIVER_DIR / "build-steps.json").read_text())[0]]
        self.assertEqual(err,
                         f"Stopped at build: {shlex.join(step)} exited with status 1.\n"
                         "Last lines of its error output:\n"
                         "synthetic-filter.c:1: synthetic error\n"
                         f"Work folder kept: {work}\n")
        self.assertNotIn("Traceback", out + err)
        clone = self.cache / "synthetic"
        self.assertIn(f"$ git clone --no-checkout -- {URL} {clone}\n", out)
        self.assertEqual([c[0] for c in run.calls], ["git", "git", "git", "clang"])
        self.assertEqual(run.calls[-1], step)
        # No --out, no temporary output folder; the work folder holds the source.
        self.assertFalse(self.out.exists())
        self.assertEqual(self.partials(), [])
        self.assertTrue((work / "src" / TOP / "COPYING-synthetic").is_file())
        self.assertTrue((work / "build").is_dir())

    def test_debug_prints_a_traceback(self):  # 7.2
        stop = mock.Mock(side_effect=Stop("build", "synthetic stop"))
        status, _, err = self.faked_build(self.build_args("--debug"), run_steps=stop)
        self.assertEqual(status, 1)
        self.assertIn("Traceback", err)
        work = self.work_folders()[0]
        self.assertTrue(err.endswith("Stopped at build: synthetic stop.\n"
                                     f"Work folder kept: {work}\n"))
        self.assertFalse(self.out.exists())
        self.assertEqual(self.partials(), [])

    def test_ctrl_c(self):  # 7.3
        status, out, err = self.faked_build(
            self.build_args(), run_steps=mock.Mock(side_effect=KeyboardInterrupt))
        self.assertEqual(status, 1)
        works = self.work_folders()
        self.assertEqual(len(works), 1)
        self.assertEqual(err, f"Stopped by Ctrl-C.\nWork folder kept: {works[0]}\n")
        self.assertNotIn("Traceback", out + err)
        self.assertFalse(self.out.exists())
        self.assertEqual(self.partials(), [])
        self.assertTrue((works[0] / "src" / TOP).is_dir())


class SuccessTest(MainCase):
    def read_data(self, out):
        return json.loads((out / "data.json").read_text(encoding="utf-8"))

    def test_development_build(self):  # 6.1, 6.3, 6.5, 6.6, 6.7, 6.10, 6.11
        status, out, err = self.faked_build(self.build_args())
        self.assertEqual(status, 0)
        self.assertEqual(err, "")
        self.assertEqual(out, self.summary(self.out) + DEV_LINE + "\n")
        self.assertEqual(sorted(os.listdir(self.out)),
                         sorted([PKG_NAME, ARCHIVE_NAME, "data.json"]))
        data = self.read_data(self.out)
        self.assertIs(data["development_build"], True)
        self.assertEqual(data["package"]["identifier_prefix"], "invalid.resurrect")
        self.assertEqual(data["package"]["sha256"], sha(PKG_BYTES))
        self.assertEqual(self.prefixes, ["invalid.resurrect"])
        self.assertEqual(self.work_folders(), [])
        self.assertEqual(self.partials(), [])

    def test_other_prefix_is_not_a_development_build(self):  # 6.7, 6.11
        status, out, err = self.faked_build(
            self.build_args("--identifier-prefix", OTHER_PREFIX))
        self.assertEqual(status, 0)
        self.assertEqual(err, "")
        self.assertEqual(out, self.summary(self.out))
        data = self.read_data(self.out)
        self.assertIs(data["development_build"], False)
        self.assertEqual(data["package"]["identifier_prefix"], OTHER_PREFIX)
        self.assertEqual(data["package"]["identifiers"][0], f"{OTHER_PREFIX}.synthetic.filter")
        self.assertEqual(self.prefixes, [OTHER_PREFIX])

    def test_keep_work(self):  # 6.5
        status, out, err = self.faked_build(self.build_args("--keep-work"))
        self.assertEqual(status, 0)
        self.assertEqual(err, "")
        works = self.work_folders()
        self.assertEqual(len(works), 1)
        self.assertTrue((works[0] / "src" / TOP).is_dir())
        self.assertEqual(out, self.summary(self.out) + DEV_LINE + "\n"
                         + f"Work folder kept: {works[0]}\n")

    def test_default_out(self):
        cwd = os.getcwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, cwd)
        argv = ["build", "recipes/synthetic", "--cache", str(self.cache)]
        status, out, err = self.faked_build(argv)
        self.assertEqual(status, 0)
        self.assertEqual(err, "")
        self.assertEqual(out, self.summary("build/dist/synthetic-1") + DEV_LINE + "\n")
        default = self.root / "build" / "dist" / "synthetic-1"
        self.assertEqual(sorted(os.listdir(default)),
                         sorted([PKG_NAME, ARCHIVE_NAME, "data.json"]))
        self.assertEqual(self.partials(default.parent), [])

        # A second run finds the default --out and stops after the Recipe.
        status, out, err = self.faked_build(argv)
        self.assertEqual(status, 1)
        self.assertEqual(out, "")
        self.assertEqual(err, "Stopped at output: build/dist/synthetic-1 already exists. "
                              "Choose another --out or remove it yourself.\n")
        self.assertEqual(self.work_folders(), [])


class TextTest(unittest.TestCase):
    DATA = {
        "driver": {"id": "synthetic", "commit": COMMIT},
        "package": {"file": PKG_NAME, "version": "2.1", "sha256": "a" * 64},
        "source_archive": {"file": ARCHIVE_NAME, "sha256": "b" * 64},
        "models": [
            {"model_name": "Synthetic A", "use_name": "Synthetic A (Resurrect)"},
            {"model_name": "Synthetic B", "use_name": "Synthetic B (Resurrect)"},
        ],
        "excluded": [],
    }

    def test_summary_text(self):  # 6.10, 7.5
        self.assertEqual(
            data_module.summary_text(self.DATA, "build/dist/synthetic-2.1"),
            f"Built synthetic 2.1 at commit {COMMIT}.\n"
            "Files in build/dist/synthetic-2.1:\n"
            f"  {PKG_NAME}  SHA-256 {'a' * 64}\n"
            f"  {ARCHIVE_NAME}  SHA-256 {'b' * 64}\n"
            "  data.json\n"
            'Models (2), with the name to expect in "Use":\n'
            "  Synthetic A  ->  Synthetic A (Resurrect)\n"
            "  Synthetic B  ->  Synthetic B (Resurrect)\n"
            "Left out (0):\n")

    def test_development_line_and_rule(self):  # 6.7, 6.11, 7.5
        self.assertEqual(data_module.DEVELOPMENT_LINE, DEV_LINE)
        self.assertTrue(data_module.development_build("invalid.resurrect"))
        for prefix in [OTHER_PREFIX, "invalid.resurrect.x", "x.invalid.resurrect"]:
            with self.subTest(prefix=prefix):
                self.assertFalse(data_module.development_build(prefix))


if __name__ == "__main__":
    unittest.main()
