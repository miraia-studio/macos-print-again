from __future__ import annotations
# Tests for the synthetic driver and its git helper (tests/synthetic_git.py).
#
# Everything happens in temporary folders. No network, no printer, no sudo.
import re
import shutil
import tempfile
import unittest
from pathlib import Path

from resurrect import system
from resurrect.builder.recipe import Recipe
from tests import synthetic_git

DRIVER_FILES = [
    "COPYING-synthetic",
    "build-steps.json",
    "synthetic-filter.c",
    "synthetic.drv",
]


def _replace(step, src: Path, work: Path):
    return [arg.replace("{src}", str(src)).replace("{work}", str(work)) for arg in step]


@unittest.skipIf(shutil.which("git") is None, "git is not installed")
class RepositoryTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.url, self.commit = synthetic_git.make_repository(self.tmp)
        self.repo = self.tmp / synthetic_git.REPOSITORY_NAME

    def tearDown(self):
        self._tmp.cleanup()

    def test_url_is_file_url_of_the_new_repository(self):
        self.assertTrue(self.url.startswith("file://"))
        self.assertEqual(self.url, self.repo.resolve().as_uri())

    def test_commit_is_40_hexadecimal_characters(self):
        self.assertRegex(self.commit, r"\A[0-9a-f]{40}\Z")

    def test_the_four_files_are_committed(self):
        result = system.run(
            ["git", "-C", str(self.repo), "ls-files"], timeout=synthetic_git.GIT_TIMEOUT
        )
        self.assertEqual(result.returncode, 0)
        names = sorted(result.stdout.decode("utf-8").split())
        self.assertEqual(names, DRIVER_FILES)

    def test_head_is_the_returned_commit(self):
        result = system.run(
            ["git", "-C", str(self.repo), "rev-parse", "HEAD"],
            timeout=synthetic_git.GIT_TIMEOUT,
        )
        self.assertEqual(result.stdout.decode("ascii").strip(), self.commit)

    def test_synthetic_recipe_fields(self):
        recipe = synthetic_git.synthetic_recipe(self.url, self.commit)
        self.assertIsInstance(recipe, Recipe)
        self.assertEqual(recipe.source, self.url)
        self.assertEqual(recipe.commit, self.commit)
        self.assertEqual(recipe.licence.file, "COPYING-synthetic")
        self.assertEqual(recipe.filter.built, "synthetic-filter")
        self.assertIn("resurrect", recipe.filter.install_base)
        self.assertEqual(recipe.ppds.kind, "ppdc")
        self.assertEqual(recipe.ppds.drv, ["synthetic.drv"])
        self.assertEqual(recipe.build, synthetic_git.synthetic_build_steps())

    def test_synthetic_recipe_override_and_unknown_field(self):
        recipe = synthetic_git.synthetic_recipe(self.url, self.commit, package_version="7")
        self.assertEqual(recipe.package_version, "7")
        with self.assertRaises(TypeError):
            synthetic_git.synthetic_recipe(self.url, self.commit, no_such_field=1)


@unittest.skipIf(shutil.which("git") is None, "git is not installed")
@unittest.skipIf(shutil.which("clang") is None, "clang is not installed")
class ClangBuildTest(unittest.TestCase):
    def test_clang_builds_the_filter_from_the_committed_files(self):
        with tempfile.TemporaryDirectory() as tmp_name:
            tmp = Path(tmp_name)
            synthetic_git.make_repository(tmp)
            src = tmp / synthetic_git.REPOSITORY_NAME
            work = tmp / "work"
            work.mkdir()
            steps = synthetic_git.synthetic_build_steps()
            self.assertEqual(steps[0][0], "clang")
            for step in steps:
                args = _replace(step, src, work)
                for arg in args:
                    self.assertIsNone(re.search(r"\{(src|work)\}", arg))
                result = system.run(args, timeout=120)
                self.assertEqual(
                    result.returncode, 0,
                    f"{args} failed: {result.stderr.decode('utf-8', 'replace')}",
                )
            built = work / "synthetic-filter"
            self.assertTrue(built.is_file())
            self.assertTrue(built.stat().st_mode & 0o111)
            self.assertTrue((work / "synthetic.drv").is_file())


if __name__ == "__main__":
    unittest.main()
