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
# Source file and *ModelName as ppdc writes them, and the planned Maker_Fix
# values (design.md "Recipe format").
WRONG_MAKER = {
    "fxp265d.ppd": ("Brother DocuPrint P265 dw", "Fuji Xerox",
                    "Fuji Xerox DocuPrint P265 dw"),
    "lnj2650d.ppd": ("Brother LJ2650DN", "Lenovo", "Lenovo LJ2650DN"),
}
MAKER_FIX_REASON = (
    "The driver lists this printer under Brother. Its own name and maker "
    "are in the driver's NickName and device ID."
)


def synthetic_generated(model_name: str, name: str = "") -> ppd.SettingsFile:
    """A synthetic generated file with only the lines the rules look at."""
    data = (
        '*PPD-Adobe: "4.3"\n'
        '*Manufacturer: "Brother"\n'
        f'*ModelName: "{model_name}"\n'
        f'*ShortNickName: "{model_name}"\n'
        f'*NickName: "{model_name}, synthetic"\n'
        '*cupsFilter: "application/vnd.cups-raster 33 rastertobrlaser"\n'
    ).encode("latin-1")
    return ppd.read(name or f"synthetic-{len(model_name)}.ppd", data)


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
        self.assertEqual(self.loaded.package_version, "6.2.8.1")
        self.assertEqual(self.loaded.installed_filter, "rastertobrlaser-resurrect-6.2.8.1")
        self.assertEqual(
            self.loaded.commit_url,
            "https://github.com/Owl-Maintain/brlaser/commit/{commit}",
        )

    def test_cmake_step_builds_without_debug_information(self) -> None:
        # At COMMIT, CMakeLists.txt defaults to RelWithDebInfo (-O2 -g), and
        # -g puts work folder paths into the filter. Release with -O2 keeps
        # the optimisation level and drops -g.
        cmake = self.loaded.build[0]
        self.assertEqual(cmake[0], "cmake")
        self.assertIn("-DCMAKE_BUILD_TYPE=Release", cmake)
        self.assertIn("-DCMAKE_CXX_FLAGS_RELEASE=-O2", cmake)
        for step in self.loaded.build:
            self.assertNotIn("-g", step)

    def test_no_hand_written_file(self) -> None:
        self.assertEqual(self.loaded.hand_written, [])
        self.assertFalse((RECIPE_DIR / "ppd").exists())

    def test_rules_leave_out_only_test_entries(self) -> None:
        self.assertEqual(len(self.loaded.exclude_rules), 1)
        files = [synthetic_generated(n) for n in TEST_ENTRIES]
        files += [synthetic_generated(old, name)
                  for name, (old, _, _) in WRONG_MAKER.items()]
        files.append(synthetic_generated("Brother DCP-1610W series"))
        decision = ppd.decide(files, self.loaded.exclude_rules, "rastertobrlaser",
                              self.loaded.maker_fixes)
        self.assertEqual(sorted(e.model_name for e in decision.excluded),
                         sorted(TEST_ENTRIES))
        for excluded in decision.excluded:
            self.assertFalse(excluded.printer)
            self.assertEqual(
                excluded.reason,
                "Not a printer. The driver has this entry for trying printers "
                "that are not on its list.",
            )
        self.assertEqual(
            sorted(sf.model_name for sf in decision.kept),
            sorted([new for _, _, new in WRONG_MAKER.values()]
                   + ["Brother DCP-1610W series"]),
        )

    def test_maker_fixes_rename_the_two_printers(self) -> None:
        self.assertEqual(
            [(f.source_file, f.manufacturer, f.model_name, f.reason)
             for f in self.loaded.maker_fixes],
            [(name, maker, new, MAKER_FIX_REASON)
             for name, (_, maker, new) in WRONG_MAKER.items()],
        )
        files = [synthetic_generated(old, name)
                 for name, (old, _, _) in WRONG_MAKER.items()]
        decision = ppd.decide(files, self.loaded.exclude_rules, "rastertobrlaser",
                              self.loaded.maker_fixes)
        for sf, (old, maker, new) in zip(decision.kept, WRONG_MAKER.values()):
            text = b"".join(sf.lines).decode("latin-1")
            self.assertEqual((sf.manufacturer, sf.model_name), (maker, new))
            self.assertIn(f'*Manufacturer: "{maker}"\n', text)
            self.assertIn(f'*ModelName: "{new}"\n', text)
            self.assertIn(f'*ShortNickName: "{new}"\n', text)
            self.assertNotIn(old, text.replace(f"{old}, synthetic", ""))
            self.assertEqual(ppd.use_name(sf), f"{new} (Resurrect)")
            self.assertEqual(sf.maker_fix_reason, MAKER_FIX_REASON)


if __name__ == "__main__":
    unittest.main()
