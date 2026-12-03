from __future__ import annotations
# The power holds general knowledge only (Requirements 2.5, 3.5, 4).
#
# BAN_LIST catches only the strings listed here. Passing it does not prove
# that the power holds no other driver-specific answer.
import contextlib
import io
import json
import re
import unittest
from pathlib import Path
from typing import List, Optional

from hypothesis import given, settings
from hypothesis import strategies as st

from resurrect.builder.__main__ import main

ROOT = Path(__file__).resolve().parent.parent
POWER = ROOT / "power"
RECIPES = ROOT / "recipes"



def _identity_words() -> List[str]:
    """The maintainer's family name and Team ID, read from the signing
    identity names in tech.md, so that this file does not hold them."""
    text = (ROOT / ".kiro" / "steering" / "tech.md").read_text(encoding="utf-8")
    found = re.findall(r"Developer ID (?:Application|Installer): (.+?) \(([A-Z0-9]{10})\)", text)
    if not found:
        raise AssertionError("tech.md names no signing identity")
    words = set()
    for name, team in found:
        words.add(name.split()[-1])
        words.add(team)
    return sorted(words)


# Driver names, upstream owners and filters, makers and models, and
# driver-specific values (Requirement 4.2), and the maintainer's signing
# identity (package-signing). Matched anywhere, in any case.
BAN_LIST = [
    # OpenPrinting is the general printer database the Skill searches; only
    # its GitHub owner path, the upstream of a recipe, is banned.
    "brlaser", "splix", "pdewacht", "owl-maintain", "github.com/openprinting",
    "carps", "ondrej-zary", "mf3110",
    "rastertobrlaser", "rastertoqpdl", "pstoqpdl",
    "brother", "samsung", "xerox", "fuji", "lenovo", "phaser",
    "jbig", "qpdl", "600dpi", "CMAKE_POLICY_VERSION_MINIMUM",
    json.loads((RECIPES / "brlaser" / "recipe.json").read_text(encoding="utf-8"))["commit"],
] + _identity_words()
# Model prefixes, matched only at the start of a word, so that "html-"
# does not match "ml-".
MODEL_PREFIXES = ["dcp-", "hl-", "mfc-", "ml-", "clp-", "clx-"]

_PLAIN = re.compile("|".join(re.escape(w) for w in BAN_LIST), re.IGNORECASE)
_PREFIX = re.compile(r"(?<![A-Za-z0-9])(" + "|".join(re.escape(p) for p in MODEL_PREFIXES) + ")",
                     re.IGNORECASE)


def find_banned(text: str) -> Optional[str]:
    """The first banned word or model prefix in text, in its written case, or None."""
    found = [m for m in (_PLAIN.search(text), _PREFIX.search(text)) if m]
    if not found:
        return None
    return min(found, key=lambda m: m.start()).group(0)


# Paths of this repository outside power/ (Requirement 2.5). A ".." segment
# is caught where a path climbs out to name another file ("../"). The paths
# the builder uses in the User's workspace (recipes/<id>/, build/dist/) and
# macOS system paths are allowed.
def repository_paths() -> List[re.Pattern]:
    ids = sorted(p.name for p in RECIPES.iterdir() if (p / "recipe.json").is_file())
    words = [r"\.\./", r"tests/", r"fakeprinter/", r"resurrect/site/"]
    words += [r"recipes/" + re.escape(i) + r"(?![A-Za-z0-9_-])" for i in ids]
    found = [re.compile(r"(?<![A-Za-z0-9_.-])" + w) for w in words]
    # .kiro/ of this repository; the User's own ~/.kiro/ and $HOME/.kiro/ are allowed.
    found.append(re.compile(r"(?<![A-Za-z0-9_.-])(?<!~/)(?<!\$HOME/)\.kiro/"))
    return found


def power_files() -> List[Path]:
    return sorted(p for p in POWER.rglob("*") if p.is_file())


def lines_with(pattern_find, path: Path) -> List[str]:
    found = []
    text = path.read_bytes().decode("utf-8", errors="replace")
    for number, line in enumerate(text.splitlines(), start=1):
        word = pattern_find(line)
        if word:
            found.append(f"{path.relative_to(ROOT)}:{number}: {word}")
    return found


class BanListTest(unittest.TestCase):
    def test_power_has_files(self) -> None:
        self.assertTrue(power_files())

    def test_no_banned_word_in_the_power(self) -> None:
        found = []
        for path in power_files():
            found += lines_with(find_banned, path)
            name = find_banned(path.relative_to(POWER).as_posix())
            if name:
                found.append(f"{path.relative_to(ROOT)}: file name: {name}")
        self.assertEqual(found, [])

    def test_examples(self) -> None:
        self.assertEqual(find_banned("Uses the BRLASER driver"), "BRLASER")
        self.assertEqual(find_banned("model ML-1610"), "ML-")
        self.assertEqual(find_banned("(hl-2030)"), "hl-")
        self.assertIsNone(find_banned("an html-page and xml-file"))
        self.assertIsNone(find_banned("a printer with a CUPS filter"))

    def test_builder_help_names_no_driver(self) -> None:
        for args in (["--help"], ["check", "--help"], ["build", "--help"]):
            out = io.StringIO()
            with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as caught:
                main(args)
            self.assertEqual(caught.exception.code, 0)
            self.assertIsNone(find_banned(out.getvalue()), args)


class PathRuleTest(unittest.TestCase):
    def find_path(self, line: str) -> Optional[str]:
        for pattern in self.patterns:
            m = pattern.search(line)
            if m:
                return m.group(0)
        return None

    def setUp(self) -> None:
        self.patterns = repository_paths()

    def test_no_repository_path_in_the_power(self) -> None:
        found = []
        for path in power_files():
            found += lines_with(self.find_path, path)
        self.assertEqual(found, [])

    def test_examples(self) -> None:
        self.assertEqual(self.find_path("see ../recipes"), "../")
        self.assertEqual(self.find_path("in .kiro/steering"), ".kiro/")
        self.assertIsNone(self.find_path("under ~/.kiro/powers/installed/"))
        self.assertIsNone(self.find_path('find "$HOME/.kiro/powers"'))
        self.assertEqual(self.find_path("tests/test_x.py"), "tests/")
        self.assertEqual(self.find_path("recipes/brlaser/recipe.json"), "recipes/brlaser")
        self.assertIsNone(self.find_path("write recipes/<id>/recipe.json"))
        self.assertIsNone(self.find_path("output in build/dist/<id>-<version>"))
        self.assertIsNone(self.find_path("/usr/libexec/cups/filter/"))
        self.assertIsNone(self.find_path("mycontests/ and unittests/"))


class FileKindTest(unittest.TestCase):
    def test_no_recipe_settings_lessons_profile_or_fake_printer(self) -> None:
        bad = []
        for path in power_files():
            rel = path.relative_to(POWER)
            name = path.name.lower()
            if (name.endswith((".ppd", ".ppd.gz", ".drv"))
                    or name in ("recipe.json", "reports.json")
                    or name.startswith("lessons-")
                    or "profiles" in rel.parts
                    or any("fakeprinter" in part.lower() for part in rel.parts)):
                bad.append(rel.as_posix())
        self.assertEqual(bad, [])


_TEXT = st.text(alphabet=st.characters(blacklist_categories=("Cs",)), max_size=40)
_ALNUM = st.sampled_from("abcxyzABCXYZ0189")


class BanProperty(unittest.TestCase):
    # Feature: power, Property 1: Ban matching at word start
    @settings(max_examples=200)
    @given(a=_TEXT, p=st.sampled_from(MODEL_PREFIXES), c=_ALNUM, upper=st.booleans())
    def test_prefix_only_at_word_start(self, a, p, c, upper) -> None:
        p = p.upper() if upper else p
        found = find_banned(a + " " + p)
        self.assertIsNotNone(found)
        # Only the prefix itself, or a banned word inside a, can come first.
        self.assertTrue(found.lower() == p.lower() or find_banned(a) is not None, found)
        # Preceded by a letter or digit, the prefix is not found.
        self.assertIsNone(_PREFIX.search(c + p))

    # Feature: power, Property 1: Ban matching at word start
    @settings(max_examples=200)
    @given(before=_TEXT, after=_TEXT, w=st.sampled_from(BAN_LIST), case=st.sampled_from(["lower", "upper", "same"]))
    def test_plain_words_anywhere(self, before, after, w, case) -> None:
        word = {"lower": w.lower(), "upper": w.upper(), "same": w}[case]
        self.assertIsNotNone(_PLAIN.search(before + word + after))


if __name__ == "__main__":
    unittest.main()
