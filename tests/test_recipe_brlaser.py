from __future__ import annotations
# Tests for the real brlaser recipe in recipes/brlaser (Requirement 1.9).
# Nothing here fetches source or touches a printer.
import contextlib
import io
import unittest
from pathlib import Path

from resurrect.builder import ppd, recipe
from resurrect.builder.__main__ import main

ROOT = Path(__file__).resolve().parent.parent
RECIPE_DIR = ROOT / "recipes" / "brlaser"
SOURCE = "https://github.com/Owl-Maintain/brlaser.git"
COMMIT = "edf2770c4573973d5b90ce57ec407e675348c196"

# *ModelName values as ppdc writes them from the fork's brlaser.drv at COMMIT
# (see .kiro/steering/lessons-installer-package.md).
TEST_ENTRIES = ["Brother Test Driver", "Brother Test Driver Duplex"]
WRONG_MAKER = ["Brother DocuPrint P265 dw", "Brother LJ2650DN"]


def synthetic_generated(model_name: str) -> ppd.SettingsFile:
    """A synthetic generated file with only the lines the rules look at."""
    data = (
        '*PPD-Adobe: "4.3"\n'
        '*Manufacturer: "Brother"\n'
        f'*ModelName: "{model_name}"\n'
        f'*NickName: "{model_name}, synthetic"\n'
        '*cupsFilter: "application/vnd.cups-raster 33 rastertobrlaser"\n'
    ).encode("latin-1")
    return ppd.read(f"synthetic-{len(model_name)}.ppd", data)


class BrlaserRecipeTest(unittest.TestCase):
    def setUp(self) -> None:
        self.loaded = recipe.load(RECIPE_DIR)

    def test_check_exits_0(self) -> None:
        out = io.StringIO()
        err = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            status = main(["check", str(RECIPE_DIR)])
        self.assertEqual(status, 0, err.getvalue())
        self.assertIn(COMMIT, out.getvalue())

    def test_source_commit_and_version(self) -> None:
        self.assertEqual(self.loaded.source, SOURCE)
        self.assertEqual(self.loaded.commit, COMMIT)
        self.assertEqual(self.loaded.package_version, "6.2.8")
        self.assertEqual(self.loaded.installed_filter, "rastertobrlaser-resurrect-6.2.8")
        self.assertEqual(
            self.loaded.commit_url,
            "https://github.com/Owl-Maintain/brlaser/commit/{commit}",
        )

    def test_no_hand_written_file(self) -> None:
        self.assertEqual(self.loaded.hand_written, [])
        self.assertFalse((RECIPE_DIR / "ppd").exists())

    def test_rules_leave_out_test_entries_and_wrong_maker(self) -> None:
        names = TEST_ENTRIES + WRONG_MAKER + ["Brother DCP-1610W series"]
        files = [synthetic_generated(n) for n in names]
        decision = ppd.decide(files, self.loaded.exclude_rules, "rastertobrlaser")
        self.assertEqual([sf.model_name for sf in decision.kept],
                         ["Brother DCP-1610W series"])
        reasons = {e.model_name: e.reason for e in decision.excluded}
        self.assertEqual(sorted(reasons), sorted(TEST_ENTRIES + WRONG_MAKER))
        for name in TEST_ENTRIES:
            self.assertEqual(
                reasons[name],
                "Not a printer. The driver has this entry for trying printers "
                "that are not on its list.",
            )
        for name in WRONG_MAKER:
            self.assertEqual(
                reasons[name],
                "The driver lists this printer under the wrong maker name, Brother.",
            )


if __name__ == "__main__":
    unittest.main()
