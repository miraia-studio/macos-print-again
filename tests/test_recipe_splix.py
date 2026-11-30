from __future__ import annotations
# Tests for the real splix recipe in recipes/splix (power Requirement 6.4,
# 6.6). The recipe was made in the Window_Check and reviewed; these tests
# pin what the review checked. Nothing here fetches source or builds.
import contextlib
import io
import unittest
from pathlib import Path

from resurrect.builder import checktext, recipe
from resurrect.builder.__main__ import main

ROOT = Path(__file__).resolve().parent.parent
RECIPE_DIR = ROOT / "recipes" / "splix"
SOURCE = "https://github.com/OpenPrinting/splix"
# The tag 2.0.2, chosen by the human over three later commits.
COMMIT = "9bde257882a1ebcf15a97ff4685d34053383e3f8"
CREDIT = "Aurélien Croc, Till Kamppeter, ValdikSS and the OpenPrinting contributors"
# The order of the drv target in ppd/Makefile at COMMIT.
DRV = ["splix/ppd/samsung.drv", "splix/ppd/dell.drv", "splix/ppd/xerox.drv",
       "splix/ppd/lexmark.drv", "splix/ppd/toshiba.drv", "splix/ppd/hp.drv"]


class SplixRecipeTest(unittest.TestCase):
    def setUp(self) -> None:
        self.recipe = recipe.load(RECIPE_DIR)

    def test_check_exits_0(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            status = main(["check", str(RECIPE_DIR)])
        self.assertEqual(status, 0)
        self.assertEqual(out.getvalue(), checktext.check_text(self.recipe))
        self.assertTrue(out.getvalue().startswith("Recipe splix is valid.\n"))

    def test_source_commit_licence_credit(self) -> None:
        r = self.recipe
        self.assertEqual((r.source, r.commit, r.package_version), (SOURCE, COMMIT, "2.0.2"))
        self.assertEqual((r.licence.spdx, r.licence.file), ("GPL-2.0-only", "COPYING"))
        self.assertEqual(r.credit, CREDIT)
        self.assertEqual(r.installed_filter, "rastertoqpdl-resurrect-2.0.2")

    def test_build_without_jbig_and_debug_information(self) -> None:
        make = self.recipe.build[1]
        self.assertEqual(self.recipe.build[0], ["cp", "-R", "{src}", "{work}/splix"])
        self.assertIn("DISABLE_JBIG=1", make)
        # Replaces the -g that module.mk adds to OPTIM_CXXFLAGS.
        self.assertIn("OPTIM_CXXFLAGS=-O2", make)
        flags = next(a for a in make if a.startswith("CXXFLAGS="))
        for part in ("-arch arm64", "-arch x86_64", "-mmacosx-version-min=11.0",
                     "-DDISABLE_JBIG"):
            self.assertIn(part, flags)
        self.assertNotIn("-g", flags.split())
        link = next(a for a in make if a.startswith("rastertoqpdl_LDFLAGS="))
        self.assertIn("-arch arm64 -arch x86_64 -mmacosx-version-min=11.0", link)
        self.assertFalse(any("/opt/" in a or "pkg-config" in a for a in make))

    def test_six_drv_files_in_makefile_order(self) -> None:
        self.assertEqual(self.recipe.ppds.kind, "ppdc")
        self.assertEqual(self.recipe.ppds.drv, DRV)
        self.assertEqual(self.recipe.hand_written, [])
        self.assertEqual(self.recipe.maker_fixes, [])

    def test_exclude_rules_second_filter_then_jbig(self) -> None:
        rules = self.recipe.exclude_rules
        self.assertEqual([(r.kind, r.printer) for r in rules],
                         [("filter_not", True), ("cups_compression_in", True)])
        self.assertEqual(rules[0].program, "rastertoqpdl")
        self.assertEqual(rules[1].values, [19, 21])
        self.assertIn("JBIG", rules[1].reason)


if __name__ == "__main__":
    unittest.main()
