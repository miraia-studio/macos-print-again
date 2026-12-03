from __future__ import annotations
# Tests for the Skill (Requirements 2.1 to 2.4 and 5): the folder, the
# frontmatter, sizes, the fixed sentences of design.md, the recipe format
# names, the stop steps, and the complete example.
import contextlib
import io
import json
import re
import tempfile
import unittest
from pathlib import Path
from typing import Dict, Tuple

from resurrect.builder import recipe
from resurrect.builder.__main__ import main

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ROOT / "power" / "skills"
SKILL_DIR = SKILLS / "build-printer-installer"
SKILL = SKILL_DIR / "SKILL.md"

# design.md, "SKILL.md", fixed sentences, by criterion.
FIXED = {
    "5.1": ["Check the tools before you fetch or build anything. Do not install anything "
            "yourself: name each missing tool and show the User how to install it."],
    "5.2": ["Use only an open-source driver with a licence file in its source. Never use "
            "a vendor's driver. If the User asks for one, stop and say that this skill "
            "cannot use it."],
    "5.3": ["Show the source URL and ask before you fetch any source.",
            "Never run a command with sudo. Installing the package is the User's own step."],
    "5.6": ["Pin a full 40-character commit."],
    "5.7": ["A build with the default identifier prefix is a development build.",
            "Nothing built with this skill is published on the printagain website."],
    "5.8": ["Only you can say what is on the paper.",
            "Name every file to remove by its full path, taken from the list in the "
            "package's SOURCE.txt, with no wildcard. Remove no folder except the "
            "package's own folder under /Library/Printers/.",
            "If macOS does not open the package",
            "macOS asks once more whether to open the package. Click Open Anyway there, "
            "not Move to Trash, even though Move to Trash is the blue button.",
            "Both dns-sd commands keep running until they are stopped. Run each one in "
            "the background and stop it after five seconds, never in the foreground, and "
            "never ask the User to copy their output:"],
    "5.6 build steps": ["A build step never fetches anything from the network and never "
                        "writes outside {work}.",
                        "Show the User the build steps before the first build."],
    "early check": [
        "Any `python3` of version 3.9 or later works, because the builder uses only "
        "the standard library.",
        "Also check every program that the driver's build files call, for example "
        "pkg-config, and show the User how to install a missing one.",
        "Prefer the newest release tag. If the main branch has commits after it, list "
        "them to the User and let the User choose.",
        "When the source files disagree about the version, use the version of the "
        "pinned tag and tell the User.",
        "If the build writes into its own source folder, copy the source into {work} "
        "first and build in that copy.",
        "A variable given on the make command line replaces the Makefile's own value, "
        "including every +=. Read the Makefile and carry over the flags it needs.",
        "Settings files committed to a repository can be older than the driver's own "
        "list of models. Translated copies with the same *ModelName make the builder "
        "stop on clashing names.",
        "A second filter that calls the first by its upstream name at a fixed path "
        "cannot work after the rename. Leave its models out with a filter_not rule.",
        "In a .drv file, the cupsCompression value is the last field of the ColorModel line.",
        "check cannot tell whether the build steps will work. Only build shows that.",
        "When the settings files come from several .drv files, list them all in drv, "
        "in the order of the driver's own list.",
    ],
    "window check": [
        "If you find more than one SKILL.md, use the one under ~/.kiro/powers/installed/. "
        "Never use a copy under ~/.kiro/sessions/: those are snapshots of earlier sessions.",
        "Reading a public web page of the project needs no yes. Cloning or downloading "
        "its source does.",
        "If the User wants a package for every model the driver can serve, do not ask "
        "for one model. Say which models the package serves and which it leaves out.",
        "If a missing tool only gives the build a value you can set yourself, you may set "
        "that make variable instead of asking the User to install the tool. Tell the User "
        "which tool was missing, which variables you set, and why.",
        "If the Makefile has no variable that turns off dependency files, you may set the "
        "variable that lists them to empty. Tell the User.",
        "If a build script uses an option of a GNU tool, such as sed -r, try that command "
        "on this Mac with made-up input before the build, and tell the User the result.",
        "When you are done, list what stays on the User's Mac: the clone in sources/<id>, "
        "any log you wrote, the output folder, and the builder's clone in "
        "~/Library/Caches/resurrect-builder/<id>. Remove none of them yourself.",
    ],
    "carps-cups check": [
        'If the build system has no option to leave out a part that only left-out models need, stop and tell the User. Write a stand-in header or library for that part only after the User says yes, and tell the User that the package is built with it.',
        'If no source file states which version of the licence applies, tell the User and use the -only SPDX name.',
        "List every file the project's own install step places, and tell the User which ones the package leaves out and why.",
    ],
    "5.9": ["Building runs the driver's own build scripts on your Mac, under your account.",
            "Build only after the User says yes."],
}
# The 5.9 message template, line by line, in one block.
CONSENT_LINES = [
    "Building runs the driver's own build scripts on your Mac, under your account.",
    "Source: <URL>",
    "Commit: <commit>",
    "Shall I build it? (yes or no)",
]
# installer-builder design.md, "Error Handling".
STOP_STEPS = ["start", "recipe", "fetch", "archive", "build", "filter check",
              "settings files", "package", "package check", "output"]


def split_skill() -> Tuple[Dict[str, str], str]:
    text = SKILL.read_text(encoding="utf-8")
    lines = text.split("\n")
    if lines[0] != "---":
        raise AssertionError("SKILL.md must start with a --- line")
    end = lines.index("---", 1)
    front = {}
    for line in lines[1:end]:
        key, sep, value = line.partition(":")
        if not sep:
            raise AssertionError(f"frontmatter line without a colon: {line!r}")
        front[key.strip()] = value.strip()
    return front, "\n".join(lines[end + 1:])


def flat(text: str) -> str:
    return re.sub(r"\s+", " ", text)


class SkillFolderTest(unittest.TestCase):
    def test_one_skill_folder_with_skill_md(self) -> None:
        self.assertEqual([p.name for p in SKILLS.iterdir()], ["build-printer-installer"])
        self.assertTrue(SKILL.is_file())

    def test_frontmatter(self) -> None:
        front, _ = split_skill()
        self.assertLessEqual(set(front), {"name", "description", "license", "metadata"})
        self.assertEqual(front["name"], SKILL_DIR.name)
        description = front["description"]
        self.assertLessEqual(len(description), 1024)
        self.assertIn("Use when", description)
        self.assertRegex(description, r"^[A-Z][a-z]+s ")  # a verb such as "Writes"

    def test_body_line_count(self) -> None:
        _, body = split_skill()
        count = len(body.rstrip("\n").split("\n"))
        self.assertGreaterEqual(count, 400)
        self.assertLessEqual(count, 800)

    def test_sizes(self) -> None:
        files = [p for p in SKILL_DIR.rglob("*") if p.is_file()]
        self.assertLess(sum(p.stat().st_size for p in files), 2 * 1024 * 1024)
        for path in (SKILL_DIR / "scripts").rglob("*"):
            if path.is_file():
                lines = path.read_bytes().count(b"\n")
                self.assertLess(lines, 500, path.relative_to(ROOT))


class SkillTextTest(unittest.TestCase):
    def setUp(self) -> None:
        _, self.body = split_skill()
        self.flat = flat(self.body)

    def test_fixed_sentences(self) -> None:
        for criterion, sentences in FIXED.items():
            for sentence in sentences:
                self.assertTrue(sentence in self.flat, f"{criterion}: {sentence}")

    def test_tool_folders(self) -> None:
        rows = {m.group(1): m.group(2) for m in
                re.finditer(r"(?m)^\| `([a-z+]+)` \|.*\| ([^|]*) \|$", self.body)}
        self.assertIn("/usr/sbin", rows["pkgutil"])
        for tool in ("cupstestppd", "pkgbuild", "productbuild", "lsbom", "ppdc"):
            self.assertIn("/usr/bin", rows[tool], tool)

    def test_search_starts_in_the_powers_folder(self) -> None:
        self.assertIn('find "$HOME/.kiro/powers" -name SKILL.md', self.body)
        self.assertNotIn('find "$HOME/.kiro" ', self.body)

    def test_no_wrapper_trick(self) -> None:
        for text in ("\\173", "\\175", "printf"):
            self.assertNotIn(text, self.body)

    def test_consent_message_is_one_block(self) -> None:
        blocks = re.findall(r"```\n(.*?)```", self.body, re.S)
        ok = [b for b in blocks
              if all(line in b.split("\n") for line in CONSENT_LINES)
              and [b.split("\n").index(line) for line in CONSENT_LINES]
              == sorted(b.split("\n").index(line) for line in CONSENT_LINES)]
        self.assertTrue(ok, "no code block holds the 5.9 message lines in order")

    def test_recipe_format_names(self) -> None:
        names = set(recipe.FIELDS) | set(recipe.OPTIONAL_FIELDS)
        names |= set(recipe.LICENCE_FIELDS) | set(recipe.FILTER_FIELDS)
        names |= set(recipe.MAKER_FIX_FIELDS) | set(recipe.PLACEHOLDERS)
        names |= set(recipe.PPDS_FIELDS) | set(recipe.RULE_FIELDS)
        for fields in list(recipe.PPDS_FIELDS.values()) + list(recipe.RULE_FIELDS.values()):
            names |= set(fields)
        for name in sorted(names):
            self.assertTrue(f"`{name}`" in self.body, name)

    def test_stop_steps_in_the_table(self) -> None:
        for step in STOP_STEPS:
            self.assertRegex(self.body, r"(?m)^\| `" + re.escape(step) + r"` \|", step)

    def test_complete_example_passes_check(self) -> None:
        match = re.search(r"### Complete example\n.*?```json\n(.*?)```", self.body, re.S)
        self.assertIsNotNone(match)
        example = json.loads(match.group(1))
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "recipes" / example["id"]
            folder.mkdir(parents=True)
            (folder / "recipe.json").write_text(match.group(1), encoding="utf-8")
            loaded = recipe.load(folder)
            self.assertEqual(loaded.id, example["id"])
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                status = main(["check", str(folder)])
            self.assertEqual(status, 0)
            self.assertIn(f"Recipe {example['id']} is valid.", out.getvalue())


if __name__ == "__main__":
    unittest.main()
