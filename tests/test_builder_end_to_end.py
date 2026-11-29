from __future__ import annotations
# End-to-end test of `build` with the synthetic driver and the real tools.
#
# main(["build", ...]) runs once for the class with the real system.run:
# git (a local file:// repository made by tests/synthetic_git.py), clang,
# lipo, otool, ppdc, cupstestppd, pkgbuild, productbuild, pkgutil and lsbom.
# recipe.load is patched to return the synthetic Recipe, because the real
# load accepts only https:// sources. --cache points into a temporary folder;
# the default cache is never used. Nothing is installed and nothing uses the
# network or sudo.
import contextlib
import hashlib
import io
import json
import os
import shutil
import stat
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path, PurePosixPath
from unittest import mock

from resurrect import system
from resurrect.builder import data as data_module
from resurrect.builder import recipe as recipe_module
from resurrect.builder.__main__ import main
from tests.synthetic_git import make_repository, synthetic_recipe

TOOLS = ("git", "clang", "lipo", "otool", "ppdc", "cupstestppd",
         "pkgbuild", "productbuild", "pkgutil", "lsbom")
PKG_NAME = "resurrect-synthetic-1.pkg"


def missing_tool():
    for tool in TOOLS:
        if shutil.which(tool) is None:
            return tool
    return None


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def payload(package: Path, expanded: Path) -> dict:
    """{installed path: mode} from pkgutil --expand and lsbom -p fmug on each
    component Bom, folders and "._" entries left out."""
    result = system.run(["pkgutil", "--expand", str(package), str(expanded)], timeout=120)
    if result.returncode != 0:
        raise AssertionError(result.stderr.decode("utf-8", "replace"))
    found = {}
    for component in sorted(expanded.iterdir()):
        info = component / "PackageInfo"
        if not info.is_file():
            continue
        location = ET.parse(info).getroot().get("install-location")
        listing = system.run(["lsbom", "-p", "fmug", str(component / "Bom")], timeout=60)
        if listing.returncode != 0:
            raise AssertionError(listing.stderr.decode("utf-8", "replace"))
        for line in listing.stdout.decode("utf-8").splitlines():
            if not line:
                continue
            entry, mode_text, _uid, _gid = line.split("\t")
            mode = int(mode_text, 8)
            if stat.S_ISDIR(mode) or PurePosixPath(entry).name.startswith("._"):
                continue
            relative = entry[2:] if entry.startswith("./") else entry.lstrip("/")
            found[location.rstrip("/") + "/" + relative] = format(stat.S_IMODE(mode), "o")
    return found


@unittest.skipIf(missing_tool() is not None,
                 f"needs {missing_tool()}, which is not installed")
class EndToEndTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(prefix="synthetic-end-to-end-")
        cls.root = Path(cls._tmp.name).resolve()
        cls.tmpdir = cls.root / "tmp"
        cls.tmpdir.mkdir()
        url, cls.commit = make_repository(cls.root)
        cls.recipe = synthetic_recipe(url, cls.commit)
        cls.out = cls.root / "out" / "synthetic-1"
        cls.cache = cls.root / "cache"
        argv = ["build", "recipes/synthetic", "--out", str(cls.out),
                "--cache", str(cls.cache), "--yes"]
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(tempfile, "tempdir", str(cls.tmpdir)))
            stack.enter_context(mock.patch.object(
                recipe_module, "load", mock.Mock(return_value=cls.recipe)))
            stack.enter_context(contextlib.redirect_stdout(stdout))
            stack.enter_context(contextlib.redirect_stderr(stderr))
            cls.status = main(argv)
        cls.stdout, cls.stderr = stdout.getvalue(), stderr.getvalue()

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def setUp(self):
        self.assertEqual(self.status, 0, self.stdout + self.stderr)

    def data(self) -> dict:
        return json.loads((self.out / "data.json").read_text(encoding="utf-8"))

    def test_exit_and_messages(self):  # 6.1, 6.11
        self.assertEqual(self.stderr, "")
        self.assertIn(f"$ git clone --no-checkout -- {self.recipe.source} "
                      f"{self.cache / 'synthetic'}\n", self.stdout)
        self.assertTrue(self.stdout.endswith(data_module.DEVELOPMENT_LINE + "\n"))

    def test_out_holds_exactly_the_three_files(self):  # 6.1, 6.3
        self.assertEqual(sorted(os.listdir(self.out)),
                         sorted([PKG_NAME, f"synthetic-{self.commit}.tar.gz", "data.json"]))
        self.assertEqual([p.name for p in self.out.parent.iterdir()], ["synthetic-1"])

    def test_work_folder_removed(self):  # 6.5
        self.assertEqual(list(self.tmpdir.glob("resurrect-builder-synthetic-*")), [])

    def test_installed_paths_equal_the_payload(self):  # 6.8
        expanded = self.root / "expanded"
        self.addCleanup(shutil.rmtree, expanded, True)
        actual = payload(self.out / PKG_NAME, expanded)
        recorded = {i["path"]: i["mode"] for i in self.data()["installed"]}
        self.assertEqual(actual, recorded)
        self.assertIn("/usr/libexec/cups/filter/synthetic-filter-resurrect-1", recorded)

    def test_sha256_and_sizes_match_the_files(self):  # 6.9
        data = self.data()
        for key, name in [("package", PKG_NAME),
                          ("source_archive", f"synthetic-{self.commit}.tar.gz")]:
            with self.subTest(key=key):
                path = self.out / name
                self.assertEqual(data[key]["file"], name)
                self.assertEqual(data[key]["sha256"], sha256(path))
                self.assertEqual(data[key]["size"], path.stat().st_size)
                self.assertIn(f"  {name}  SHA-256 {sha256(path)}\n", self.stdout)

    def test_data_file_facts(self):  # 6.6
        data = self.data()
        self.assertEqual(data["format"], 2)
        self.assertEqual([m["maker_fix_reason"] for m in data["models"]], [None, None])
        self.assertIs(data["development_build"], True)
        self.assertEqual(data["driver"]["commit"], self.commit)
        self.assertEqual(data["package"]["version"], "1")
        self.assertEqual(data["package"]["identifier_prefix"], "invalid.resurrect")
        self.assertEqual([m["model_name"] for m in data["models"]],
                         ["SyntheticModel One", "SyntheticModel Two"])
        self.assertEqual(data["excluded"], [])


if __name__ == "__main__":
    unittest.main()
