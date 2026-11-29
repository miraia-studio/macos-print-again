from __future__ import annotations
# Tests for the real brlaser recipe in recipes/brlaser (Requirement 1.9).
# Nothing here fetches source or touches a printer.
import contextlib
import io
import shutil
import unittest
from pathlib import Path

from resurrect import system
from resurrect.builder import recipe
from resurrect.builder.__main__ import main

ROOT = Path(__file__).resolve().parent.parent
RECIPE_DIR = ROOT / "recipes" / "brlaser"
PPD_FILE = RECIPE_DIR / "ppd" / "Brother-DCP-1610W-series.ppd"
COMMIT = "2a49e3287c70c254e7e3ac9dabe9d6a07218c3fa"

# Identity lines from .kiro/steering/lessons-installer-package.md.
IDENTITY_LINES = [
    '*ModelName: "Brother DCP-1610W series"',
    '*1284DeviceID: "MFG:Brother;MDL:DCP-1610W series"',
    '*Manufacturer: "Brother"',
]

# Both *Product lines, in this order. The first equals the Bonjour `product`.
PRODUCT_LINES = [
    '*Product: "(Brother DCP-1610W series)"',
    '*Product: "(DCP-1610W series)"',
]


def _ppd_lines() -> list:
    return PPD_FILE.read_bytes().decode("latin-1").splitlines()


class BrlaserRecipeTest(unittest.TestCase):
    def test_check_exits_0(self) -> None:
        out = io.StringIO()
        err = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            status = main(["check", str(RECIPE_DIR)])
        self.assertEqual(status, 0, err.getvalue())
        self.assertIn(COMMIT, out.getvalue())

    def test_recipe_pins_commit_and_lists_hand_written_file(self) -> None:
        loaded = recipe.load(RECIPE_DIR)
        self.assertEqual(loaded.commit, COMMIT)
        self.assertEqual(len(loaded.hand_written), 1)

    def test_hand_written_file_carries_identity_lines(self) -> None:
        lines = _ppd_lines()
        for line in IDENTITY_LINES:
            self.assertIn(line, lines)

    def test_hand_written_file_has_both_product_lines_in_order(self) -> None:
        products = [l for l in _ppd_lines() if l.startswith("*Product:")]
        self.assertEqual(products, PRODUCT_LINES)

    def test_hand_written_file_has_one_nickname(self) -> None:
        nicknames = [l for l in _ppd_lines() if l.startswith("*NickName:")]
        self.assertEqual(len(nicknames), 1)

    @unittest.skipIf(shutil.which("cupstestppd") is None,
                     "cupstestppd is not installed")
    def test_cupstestppd_passes(self) -> None:
        result = system.run(["cupstestppd", "-W", "filters", str(PPD_FILE)],
                            timeout=60)
        text = (result.stdout + result.stderr).decode("utf-8", "replace")
        self.assertEqual(result.returncode, 0, text)


if __name__ == "__main__":
    unittest.main()
