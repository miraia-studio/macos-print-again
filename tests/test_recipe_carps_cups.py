from __future__ import annotations
# Tests for the real carps-cups recipe in recipes/carps-cups. The recipe was
# made in a blind Window_Check and reviewed; these tests pin what the review
# checked. Nothing here fetches source or builds.
import contextlib
import io
import unittest
from pathlib import Path

from resurrect.builder import checktext, recipe
from resurrect.builder.__main__ import main

ROOT = Path(__file__).resolve().parent.parent
RECIPE_DIR = ROOT / "recipes" / "carps-cups"
SOURCE = "https://github.com/ondrej-zary/carps-cups"
# The head of master; the project has no tags.
COMMIT = "b9af5a7588d0bb92164a0a651d9adbc38d3cca47"
# The models whose settings files set Compression G4, the only path that
# uses libtiff (carps.drv and rastertocarps.c at COMMIT).
G4_MODELS = ["Canon L120", "Canon MF3200 Series"]


class CarpsCupsRecipeTest(unittest.TestCase):
    def setUp(self) -> None:
        self.recipe = recipe.load(RECIPE_DIR)

    def test_check_exits_0(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            status = main(["check", str(RECIPE_DIR)])
        self.assertEqual(status, 0)
        self.assertEqual(out.getvalue(), checktext.check_text(self.recipe))
        self.assertTrue(out.getvalue().startswith("Recipe carps-cups is valid.\n"))

    def test_source_commit_licence_version(self) -> None:
        r = self.recipe
        self.assertEqual((r.source, r.commit), (SOURCE, COMMIT))
        # The project gives itself no version; 1.0 was the human's answer.
        self.assertEqual(r.package_version, "1.0")
        self.assertEqual((r.licence.spdx, r.licence.file), ("GPL-3.0-only", "LICENSE"))
        self.assertEqual(r.installed_filter, "rastertocarps-resurrect-1.0")

    def test_stand_in_header_instead_of_libtiff(self) -> None:
        stub, compile_step, copy_drv = self.recipe.build
        self.assertEqual(stub[:2], ["/bin/sh", "-c"])
        self.assertIn("cat > '{work}/stub/tiffio.h'", stub[2])
        self.assertIn("Stand-in for libtiff", stub[2])
        self.assertIn("#define TIFFClientOpen(...) ((TIFF *)0)", stub[2])
        self.assertIn("-I{work}/stub", compile_step)
        for flag in ("-arch", "arm64", "x86_64", "-mmacosx-version-min=11.0", "-O2"):
            self.assertIn(flag, compile_step)
        self.assertNotIn("-ltiff", compile_step)
        self.assertNotIn("-g", compile_step)
        self.assertFalse(any("/opt/" in a for a in compile_step))
        self.assertEqual(copy_drv, ["cp", "{src}/carps.drv", "{work}/carps.drv"])

    def test_g4_models_left_out(self) -> None:
        self.assertEqual((self.recipe.ppds.kind, self.recipe.ppds.drv),
                         ("ppdc", ["carps.drv"]))
        [rule] = self.recipe.exclude_rules
        self.assertEqual((rule.kind, rule.names, rule.printer),
                         ("model_name_in", G4_MODELS, True))
        self.assertIn("libtiff", rule.reason)
        self.assertEqual(self.recipe.maker_fixes, [])
        self.assertEqual(self.recipe.hand_written, [])


if __name__ == "__main__":
    unittest.main()
