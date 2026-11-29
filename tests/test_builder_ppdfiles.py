from __future__ import annotations

# Tests for resurrect/builder/ppdfiles.py: the stops with a fake system.run
# or a temporary folder, the files kind on a synthetic source folder, and
# RealSettingsTest, which runs the real ppdc and cupstestppd on
# tests/synthetic_driver/synthetic.drv.

import contextlib
import gzip
import io
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from resurrect import system
from resurrect.builder import ppd, ppdfiles
from resurrect.builder.errors import Stop
from resurrect.builder.recipe import HandWritten, PpdSource
from tests.synthetic_git import DRIVER_DIR, synthetic_recipe
from tests.test_builder_ppd import synthetic_ppd

SYNTHETIC_URL = "file:///synthetic.invalid/synthetic-driver-repository"
SYNTHETIC_COMMIT = "0" * 40


def recipe(**overrides):
    return synthetic_recipe(SYNTHETIC_URL, SYNTHETIC_COMMIT, **overrides)


class FakeRun:
    """Stands in for resurrect.system.run. ``action(args)`` may change the
    file system; ``results`` maps a program name to (status, stdout)."""

    def __init__(self, results=None, action=None):
        self.results = results or {}
        self.action = action
        self.calls = []

    def __call__(self, args, timeout):
        self.calls.append(list(args))
        if self.action is not None:
            self.action(list(args))
        status, stdout = self.results.get(args[0], (0, b""))
        return system.CommandResult(args=tuple(args), returncode=status,
                                    stdout=stdout, stderr=b"")


def quiet(func, *args, fake=None):
    """Call func with stdout captured and, if given, a fake system.run."""
    out = io.StringIO()
    with contextlib.ExitStack() as stack:
        if fake is not None:
            stack.enter_context(mock.patch("resurrect.system.run", fake))
        stack.enter_context(contextlib.redirect_stdout(out))
        return func(*args)


class TempMixin:
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="synthetic-ppdfiles-")
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.work = self.tmp / "build"
        self.work.mkdir()
        self.src = self.tmp / "src"
        self.src.mkdir()

    def assertStop(self, message, func, *args, fake=None):
        with self.assertRaises(Stop) as cm:
            quiet(func, *args, fake=fake)
        self.assertEqual(cm.exception.step, "settings files")
        self.assertEqual(cm.exception.message, message)


class PpdcStopTest(TempMixin, unittest.TestCase):
    def test_output_folder_exists_before_ppdc(self):
        (self.work / "synthetic.drv").write_bytes(b"// synthetic\n")
        (self.work / "ppdc-out").mkdir()
        fake = FakeRun()
        self.assertStop(f"{self.work / 'ppdc-out'} already exists before ppdc runs",
                        ppdfiles.from_ppdc, "synthetic.drv", self.work, fake=fake)
        self.assertEqual(fake.calls, [])

    def test_drv_not_built(self):
        fake = FakeRun()
        self.assertStop(f"the ppdc source {self.work / 'synthetic.drv'} was not built",
                        ppdfiles.from_ppdc, "synthetic.drv", self.work, fake=fake)
        self.assertEqual(fake.calls, [])

    def test_drv_symlink_is_not_built(self):
        target = self.tmp / "elsewhere.drv"
        target.write_bytes(b"// synthetic\n")
        os.symlink(target, self.work / "synthetic.drv")
        self.assertStop(f"the ppdc source {self.work / 'synthetic.drv'} was not built",
                        ppdfiles.from_ppdc, "synthetic.drv", self.work,
                        fake=FakeRun())

    def test_ppdc_wrote_no_ppd(self):
        (self.work / "synthetic.drv").write_bytes(b"// synthetic\n")
        out = self.work / "ppdc-out"

        def action(args):
            out.mkdir()
            (out / "synthetic-notes.txt").write_bytes(b"synthetic\n")

        fake = FakeRun(action=action)
        self.assertStop(f"ppdc wrote no .ppd file into {out}",
                        ppdfiles.from_ppdc, "synthetic.drv", self.work, fake=fake)
        self.assertEqual(fake.calls, [
            ["ppdc", "-d", str(out), str(self.work / "synthetic.drv")]])

    def test_ppdc_made_no_folder(self):
        (self.work / "synthetic.drv").write_bytes(b"// synthetic\n")
        self.assertStop(f"ppdc did not create {self.work / 'ppdc-out'}",
                        ppdfiles.from_ppdc, "synthetic.drv", self.work,
                        fake=FakeRun())

    def test_ppdc_results_sorted_by_name(self):
        (self.work / "synthetic.drv").write_bytes(b"// synthetic\n")
        out = self.work / "ppdc-out"

        def action(args):
            out.mkdir()
            (out / "synthtwo.ppd").write_bytes(b"two\n")
            (out / "synthone.ppd").write_bytes(b"one\n")

        result = quiet(ppdfiles.from_ppdc, "synthetic.drv", self.work,
                       fake=FakeRun(action=action))
        self.assertEqual(result, [("synthone.ppd", b"one\n"),
                                  ("synthtwo.ppd", b"two\n")])


class FilesKindTest(TempMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        folder = self.src / "ppd"
        folder.mkdir()
        # Made in reverse order, so sorting is tested.
        (folder / "b-synthetic.ppd").write_bytes(synthetic_ppd(model="Synthetic B"))
        (folder / "a-synthetic.ppd").write_bytes(synthetic_ppd(model="Synthetic A"))
        (folder / "skip-synthetic.ppd").write_bytes(synthetic_ppd(model="Synthetic S"))
        (folder / "C-synthetic.PPD").write_bytes(synthetic_ppd(model="Synthetic C"))
        (folder / "folder-synthetic.ppd").mkdir()
        os.symlink(folder / "a-synthetic.ppd", folder / "link-synthetic.ppd")
        (folder / "README-synthetic").write_bytes(b"synthetic\n")
        (self.src / "top-synthetic.ppd").write_bytes(synthetic_ppd(model="Synthetic T"))

    def test_glob_with_folder_part(self):
        result = ppdfiles.from_files("ppd/*.ppd", ["skip-synthetic.ppd"], self.src)
        self.assertEqual([name for name, _ in result],
                         ["ppd/a-synthetic.ppd", "ppd/b-synthetic.ppd"])
        self.assertEqual(result[0][1], synthetic_ppd(model="Synthetic A"))

    def test_glob_without_folder_part(self):
        result = ppdfiles.from_files("*.ppd", [], self.src)
        self.assertEqual([name for name, _ in result], ["top-synthetic.ppd"])

    def test_match_is_case_sensitive(self):
        result = ppdfiles.from_files("ppd/*.PPD", [], self.src)
        self.assertEqual([name for name, _ in result], ["ppd/C-synthetic.PPD"])

    def test_no_match(self):
        self.assertStop("ppds.glob ppd/*.drv matches no file in the source",
                        ppdfiles.from_files, "ppd/*.drv", [], self.src)

    def test_only_excluded_names_match(self):
        self.assertStop("ppds.glob ppd/skip-*.ppd matches no file in the source",
                        ppdfiles.from_files, "ppd/skip-*.ppd",
                        ["skip-synthetic.ppd"], self.src)

    def test_missing_folder(self):
        self.assertStop("the folder missing of ppds.glob missing/*.ppd "
                        "is not in the source",
                        ppdfiles.from_files, "missing/*.ppd", [], self.src)

    def test_collect_adds_hand_written_after(self):
        hand = synthetic_ppd(model="Synthetic Hand")
        r = recipe(ppds=PpdSource(kind="files", glob="ppd/*.ppd",
                                  exclude_names=["skip-synthetic.ppd"]),
                   hand_written=[HandWritten("ppd/hand-synthetic.ppd", hand)])
        files = ppdfiles.collect(r, self.src, self.work)
        self.assertEqual([(f.name, f.hand_written, f.model_name) for f in files], [
            ("ppd/a-synthetic.ppd", False, "Synthetic A"),
            ("ppd/b-synthetic.ppd", False, "Synthetic B"),
            ("ppd/hand-synthetic.ppd", True, "Synthetic Hand"),
        ])


class CupstestppdTest(TempMixin, unittest.TestCase):
    def prepared(self):
        sf = ppd.read("synthetic.ppd", synthetic_ppd())
        return ppd.prepare([sf], "synthetic", "synthetic-filter-resurrect-1")

    def test_failing_cupstestppd_stops_with_its_output(self):
        path = self.work / "settings-check" / "Resurrect-synthetic-Model-One.ppd.gz"
        stdout = (f"{path}: FAIL\n"
                  "      **FAIL**  REQUIRED DefaultImageableArea\n").encode()
        fake = FakeRun(results={"cupstestppd": (1, stdout)})
        self.assertStop(
            f"cupstestppd -W filters {path} exited with status 1\n"
            "Its output:\n"
            f"{path}: FAIL\n"
            "      **FAIL**  REQUIRED DefaultImageableArea",
            ppdfiles.check_gzipped, self.prepared(), self.work, fake=fake)
        self.assertEqual(fake.calls, [["cupstestppd", "-W", "filters", str(path)]])
        self.assertEqual(path.read_bytes(), self.prepared()[0].gz)

    def test_check_folder_exists(self):
        (self.work / "settings-check").mkdir()
        with self.assertRaises(Stop) as cm:
            quiet(ppdfiles.check_gzipped, self.prepared(), self.work, fake=FakeRun())
        self.assertTrue(cm.exception.message.startswith(
            f"cannot create the folder {self.work / 'settings-check'}: "))


INTEGRATION_TOOLS = ("ppdc", "cupstestppd")


def missing_tool():
    for tool in INTEGRATION_TOOLS:
        if shutil.which(tool) is None:
            return tool
    return None


@unittest.skipIf(missing_tool() is not None,
                 f"needs {missing_tool()}, which is not installed")
class RealSettingsTest(TempMixin, unittest.TestCase):
    """The real ppdc and cupstestppd on synthetic.drv, copied into {work}
    as the synthetic build steps do."""

    def test_prepare_settings_with_real_tools(self):
        shutil.copyfile(DRIVER_DIR / "synthetic.drv", self.work / "synthetic.drv")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            prepared, excluded = ppdfiles.prepare_settings(recipe(), self.src,
                                                           self.work)
        self.assertEqual(excluded, [])
        self.assertEqual([p.file_name for p in prepared], [
            "Resurrect-synthetic-SyntheticModel-One.ppd.gz",
            "Resurrect-synthetic-SyntheticModel-Two.ppd.gz",
        ])
        self.assertEqual([p.use_name for p in prepared], [
            "Synthetic SyntheticModel One (Resurrect)",
            "Synthetic SyntheticModel Two (Resurrect)",
        ])
        self.assertEqual([p.source for p in prepared],
                         ["synthone.ppd", "synthtwo.ppd"])
        for p in prepared:
            with self.subTest(file=p.file_name):
                self.assertFalse(p.hand_written)
                text = p.data.decode("latin-1")
                self.assertIn(
                    '*cupsFilter: "application/vnd.cups-raster 0 '
                    'synthetic-filter-resurrect-1"', text)
                self.assertNotIn(' synthetic-filter"', text)
                self.assertIn(f'*NickName: "{p.use_name}"', text)
                checked = self.work / "settings-check" / p.file_name
                self.assertEqual(gzip.decompress(checked.read_bytes()), p.data)
        printed = out.getvalue()
        self.assertIn(f"$ ppdc -d {self.work / 'ppdc-out'} "
                      f"{self.work / 'synthetic.drv'}\n", printed)
        for p in prepared:
            self.assertIn("$ cupstestppd -W filters "
                          f"{self.work / 'settings-check' / p.file_name}\n", printed)


if __name__ == "__main__":
    unittest.main()
