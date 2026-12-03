# Design Document

## Overview

The Power is a folder of files with no code of its own. Its parts are the manifest, one Skill with its text, and the Builder_Copy. Code in this repository writes the copy (`resurrect/power_copy.py`), and tests check all of it. The Power is checked by use, first by the Early_Check and then by the Window_Check, both with splix.

Rules are in `tech.md` ("The power", "Recipes"), `structure.md` and `product.md` (feature 3, "Decided"). The recipe format, stop texts and steps are in `.kiro/specs/installer-builder/design.md`. Facts about the splix source are in `lessons-installer-package.md` ("splix source", "splix build hints"). The Skill must not hold those facts; only the review uses them.

## Layout

```
power/
├── plugin.json
└── skills/
    └── build-printer-installer/
        ├── SKILL.md
        └── scripts/
            └── resurrect/
                ├── __init__.py          copy of resurrect/__init__.py
                ├── system.py            copy of resurrect/system.py
                └── builder/*.py         copy of every resurrect/builder/*.py
```

Nothing else goes in `power/`: no README, no `mcp.json`, no `__pycache__`, no `.DS_Store`.

## Manifest

```json
{
  "$schema": "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json",
  "name": "printagain-builder",
  "version": "1.0.0",
  "description": "Build a macOS installer package for an old printer from an existing open-source driver, on your own Mac.",
  "author": {"name": "marie0901"},
  "homepage": "https://miraia-studio.github.io/macos-print-again/",
  "repository": "https://github.com/miraia-studio/macos-print-again",
  "license": "MIT",
  "keywords": ["printer", "printing", "macos", "cups", "installer", "open-source", "driver"]
}
```

Written by hand, two-space indent, UTF-8, ending in a newline.

## Copy_Command

`resurrect/power_copy.py`, run as `python3 -m resurrect.power_copy`. It is outside `resurrect/builder/`, so it is never copied itself. Standard library only, no external command.

- `sources(source_root)`: `resurrect/__init__.py`, `resurrect/system.py` and the sorted `resurrect/builder/*.py`, relative to `source_root`. The repository root is `ROOT`, `Path(__file__).resolve().parents[1]`.
- `COPY_ROOT`: `power/skills/build-printer-installer/scripts`.
- `write_copy(source_root, copy_root, out=sys.stdout)`: removes `<copy_root>/resurrect` with `shutil.rmtree` if it exists, then copies each source with `shutil.copyfile` to the same relative path under `copy_root`. For each file it prints one line, `Wrote <COPY_ROOT>/resurrect/<path>`. Before removing anything it checks that the resolved target ends in `power/skills/build-printer-installer/scripts/resurrect`, and raises `ValueError` otherwise.
- `differences(source_root, copy_root)`: returns a sorted list of lines, empty when the copy is exact. The lines are `missing: <path>`, `extra: <path>` (any file under `copy_root`, including `__pycache__` and `.DS_Store`) and `differs: <path>`, compared as bytes.
- `main()`: calls `write_copy(ROOT, ROOT / COPY_ROOT)`, then prints `Copy is exact.` when `differences` is empty. Otherwise it prints each line and exits 1.

The file stays under 100 lines.

## Builder changes
`find`, `resurrect/builder/find.py` (Requirement 8.3): reads the home page with `urllib` over https, or `<folder>/index.html`; takes the `a.model-name` links inside `li` items with `data-download` and `data-tested`, and the `span.model-name` and `span.reason` pairs of left-out models; the driver id comes from the installer file name `resurrect-<id>-<version>.pkg`, the recipe address from `https://raw.githubusercontent.com/miraia-studio/macos-print-again/main/recipes/<id>/recipe.json`. Words are runs of lowercase letters and digits. Each word with a digit, alone or joined to the word before it, must equal a word of the name or two joined words of it; in a name word, an `x` after a digit stands for one digit and letters may follow. A maker named in the question must be a word of the name. A network error stops at step `find`. Tests are `tests/test_power_lookup.py`.

Earlier: `resurrect/builder/__main__.py` lines 137 and 142: `e.g. recipes/brlaser` became `e.g. recipes/<id>`. `recipe.py` has 497 lines and must not grow.

## Running the Builder_Copy

From the User's workspace:

```
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="<skill>/scripts" python3 -m resurrect.builder check recipes/<id>
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="<skill>/scripts" python3 -m resurrect.builder build recipes/<id> --yes
```

`<skill>` is the absolute path of the folder that holds `SKILL.md`. `PYTHONDONTWRITEBYTECODE=1` keeps `__pycache__` out of the installed Power. `--out` defaults to `build/dist/<id>-<version>` in the workspace. `--yes` is passed only after the User's yes from Requirement 5.9, because the agent's shell gives the builder's own question no input, and no input counts as no.

The official docs do not say how an agent learns the absolute path of a skill folder. The Skill tells the agent to use the path it read `SKILL.md` from. If the agent does not know it, it runs `find "$HOME/.kiro/powers" -name SKILL.md -path '*build-printer-installer*'` and, with several copies, takes the one under `~/.kiro/powers/installed/`, never a session snapshot under `~/.kiro/sessions/` (seen in the Window_Check). If that finds nothing, it tells the User that the builder was not found and that installing the Power again may help; it does not ask for a path (Requirement 8). It then confirms with `--help`. The Early_Check and the Window_Check record which of these worked.

## SKILL.md

Frontmatter, parsed by the tests as `key: value` lines between the first two `---` lines:

```
---
name: build-printer-installer
description: Writes a recipe for an existing open-source printer driver and builds a macOS installer package from it with the bundled builder. Use when a Mac user wants an old printer to print with an open-source CUPS driver, or asks for a driver recipe or an installer package for a printer.
license: MIT
---
```

The body is in this order. Each fixed sentence in the table must appear in the body word for word, and a test checks this.

1. **What this skill does.** It writes `recipes/<id>/recipe.json` in the workspace, checks it, and builds one package. It adds printing only.
2. **Rules.** This section holds the fixed sentences for 5.1 to 5.3, 5.7 and 5.9.
3. **Step 3: check the tools.** The agent runs `command -v` for each tool. The builder always needs `python3`, `git`, `clang`, `lipo`, `otool`, `cupstestppd`, `pkgbuild`, `productbuild`, `pkgutil` and `lsbom`. Depending on the driver it also needs `ppdc`, `clang++`, `make`, `cmake`, `autoconf`, `automake` and `libtool`, checked again after step 4. How to install what is missing: `xcode-select --install` for the Command Line Tools (git, clang, clang++, make, lipo, otool); `brew install cmake` or the installer from cmake.org; `brew install autoconf automake libtool`. `pkgbuild`, `productbuild`, `pkgutil`, `lsbom`, `ppdc` and `cupstestppd` come with macOS in `/usr/bin`. If one of them is missing, the agent says so and stops.
4. **Step 1: find the builder**, as in "Running the Builder_Copy". Without it, Step 2 goes on with the agent's own web tool.
5. **Step 2: find the driver from the model name** (Requirement 8): ask for the model if missing; `find`; OpenPrinting; the driver's own list; a general search; what to tell the User; what to say when nothing finds it; then what makes a driver usable. The agent refuses vendor drivers and binary downloads.

Items 3 to 5 are in the order Step 1, Step 2, Step 3 in the body.
6. **Step 4: read the source.** After the fetch question, the agent clones into `sources/<id>/` in the workspace, only for reading. It finds: the licence file and its SPDX name from the file headers; the build system and the tools it needs; the target that builds the filter; whether the settings files come from a `.drv` file (`ppdc`) or as `.ppd` files; the models; and models that need an optional part the build leaves out, or a library outside `/usr/lib/` and `/System/`. Those models become exclude rules with a reason that names the missing part. The agent pins `git -C sources/<id> rev-parse HEAD` or a tag's commit, always 40 characters.
7. **Step 5: write the recipe.** This section has every field and its rule from the installer-builder design's table, the placeholders `{src}`, `{work}` and `{jobs}`, both `ppds` kinds, the three exclude kinds with `printer` and `reason`, Maker_Fixes with their rules, and hand-written files with the Bonjour values they carry. It also covers the build flags a universal filter needs: both architectures, a deployment target of 11.0, no debug information. It ends with one complete example under the heading `### Complete example`, for a made-up driver `examplelaser` with source `https://example.org/examplelaser.git`, `ppds` kind `files`, one exclude rule and `hand_written: []`.
8. **Step 6: check.** The agent runs `check` and reads its text back to the User.
9. **Step 7: build.** The agent asks the 5.9 question, then builds. A table gives each stop step (`start`, `recipe`, `fetch`, `archive`, `build`, `filter check`, `settings files`, `package`, `package check`, `output`), what it means, and what to look at. The agent explains every stop in plain words, and uses `--debug` only to read more.
10. **Step 8: identifier prefix.** This step holds the 5.7 sentences, and explains `--identifier-prefix` with a reverse-DNS name the User owns.
11. **Step 9: install, check, remove.** The User opens the package. If macOS does not open the package, the Skill gives the "Open Anyway" path in System Settings; it does not say that macOS always blocks it, because a block was seen only for a package downloaded from the internet. They add the printer in Printers & Scanners and look at the "Use" field. Then they print a test page and check `lpstat -W completed -o`. To remove the package, the User deletes the files that `SOURCE.txt` lists and runs `pkgutil --forget` for each identifier. Both need an administrator password, so the agent shows the commands and the User runs them. The agent does not run `sudo`. This step holds the 5.8 sentence and the removal sentence.

Fixed sentences:

| Criterion | Sentence |
|---|---|
| 5.1 | `Check the tools before you fetch or build anything. Do not install anything yourself: name each missing tool and show the User how to install it.` |
| 5.2 | `Use only an open-source driver with a licence file in its source. Never use a vendor's driver. If the User asks for one, stop and say that this skill cannot use it.` |
| 5.3 | `Show the source URL and ask before you fetch any source.` and `Never run a command with sudo. Installing the package is the User's own step.` |
| 5.6 | `Pin a full 40-character commit.` |
| 5.7 | `A build with the default identifier prefix is a development build.` and `Nothing built with this skill is published on the printagain website.` |
| 5.8 | `Only you can say what is on the paper.` |
| 5.8 | `Name every file to remove by its full path, taken from the list in the package's SOURCE.txt, with no wildcard. Remove no folder except the package's own folder under /Library/Printers/.` |
| 5.8 | `If macOS does not open the package` |
| 5.8 | `macOS asks once more whether to open the package. Click Open Anyway there, not Move to Trash, even though Move to Trash is the blue button.` |
| 5.8 | `Both dns-sd commands keep running until they are stopped. Run each one in the background and stop it after five seconds, never in the foreground, and never ask the User to copy their output:` |
| 5.6 | `A build step never fetches anything from the network and never writes outside {work}.` and `Show the User the build steps before the first build.` |
| 5.9 | `Building runs the driver's own build scripts on your Mac, under your account.`, followed in the same message template by `Source: <URL>`, `Commit: <commit>` and `Shall I build it? (yes or no)`, and the rule `Build only after the User says yes.` |

After the Early_Check, more fixed sentences were added for what it found: Python 3.9 or later, other programs the build calls, tag or later commits, the version, builds inside the source folder, make variables, stale and translated settings files, a second filter, `cupsCompression` in `.drv` files, what `check` cannot tell, and several `.drv` files. They are listed under `early check` in `tests/test_power_skill.py`.

After the Window_Check, seven more fixed sentences were added for what it found: several copies of the skill, public web pages, a package for every model, a tool the build can do without, dependency files, GNU-style commands, and what stays on the User's Mac. They are listed under `window check` in `tests/test_power_skill.py`.

After the blind check with carps-cups, three more fixed sentences were added: a part the build cannot leave out, a licence with no stated version, and the files the project's own install step places. They are listed under `carps-cups check` in `tests/test_power_skill.py`.

## Testing Strategy

The test modules are new, under `tests/`, and use `unittest`. None of them fetches anything or needs a printer.

- `tests/test_power_manifest.py` (Requirement 1): exact key set and values, a non-empty list of lower-case keywords, no `mcp.json` anywhere in `power/`.
- `tests/test_power_skill.py` (Requirements 2.1 to 2.4, 5):
  - one skill folder; the frontmatter rules; body line count 400 to 800; folder under 2 MB; each file under `scripts/` under 500 lines;
  - each fixed sentence present;
  - every name in `recipe.FIELDS`, `OPTIONAL_FIELDS`, `LICENCE_FIELDS`, `FILTER_FIELDS`, `PPDS_FIELDS`, `RULE_FIELDS`, `MAKER_FIX_FIELDS` and `PLACEHOLDERS` appears in backticks;
  - each stop step appears in the stop table;
  - the JSON block under `### Complete example`, written to `<tmp>/recipes/<id>/recipe.json`, passes `recipe.load` and `main(["check", ...])` with exit 0.
- `tests/test_power_copy.py` (Requirement 3):
  - `differences(ROOT, ROOT / COPY_ROOT)` is empty, and the failure message says to run `python3 -m resurrect.power_copy`;
  - `write_copy` on a synthetic tree in a temporary folder removes an old extra file, prints one line per file, and refuses a wrong target;
  - `--help` runs from a temporary folder with `PYTHONPATH` set to the copy and `PYTHONDONTWRITEBYTECODE=1`, using `sys.executable` through `resurrect.system.run`. It exits 0 and prints `check` and `build`.
- `tests/test_power_lookup.py` (Requirement 8): the `find` command from SKILL.md, run with the Builder_Copy from an empty folder against a site written by `resurrect.site`; the order of Steps 1 to 4; the Rules sentences; no technical question to the User; Property 3.
- `tests/test_power_content.py` (Requirements 2.5, 3.5, 4):
  - `BAN_LIST` with the words of 4.2, the brlaser commit read from `recipes/brlaser/recipe.json`, and `MODEL_PREFIXES`;
  - `find_banned(text)` matches the plain words anywhere, ignoring case, and matches model prefixes only after the start of the text or a character that is not a letter or digit;
  - every file in `power/` is checked; the failure names the file, the line and the word;
  - the path rule of 2.5;
  - no file in `power/` ends in `.ppd`, `.ppd.gz`, `.drv`, or is named `recipe.json`, `reports.json` or `lessons-*`, and none sits under a `profiles` folder;
  - the builder's `--help` output for `check` and `build`, run from the source, passes `find_banned`.

Properties, run with `hypothesis` at `max_examples=100` or more, each with the comment `# Feature: power, Property <n>: <title>`:

1. **Ban matching at word start.** For any text `a`, any model prefix `p` and any letter or digit `c`, `find_banned(a + " " + p)` finds `p`, and `find_banned(c + p)` does not find `p`. For any plain banned word `w` in any letter case, inside any text, `find_banned` finds it.
2. **Copy is exact.** For any small synthetic source tree, `write_copy` followed by `differences` gives an empty list. Changing one byte of a copied file, deleting one, or adding one gives exactly one line, of the matching kind, naming that path.

3. **A model is found by its own name.** For any maker, letters and number, the question `<maker> <letters><separator><number>` in any case finds `<maker> <letters><number>` and not `<maker> <letters><number + 1>`. A question without a digit stops.

`differences` and `write_copy` take the source and copy roots as parameters, so the property runs on temporary folders and never on `power/`.

## Early_Check

This is an agent procedure, not code. The isolation is by instruction only, because the sub-agent can technically read the repository. The report says so.

1. The agent asks the human: `May the sub-agent fetch https://github.com/OpenPrinting/splix into a temporary folder to read it? It will not build.` Then it waits.
2. `T=$(mktemp -d -t printagain-early)`. The agent copies `power/skills/build-printer-installer` to `$T/skill/` and makes an empty `$T/work/`.
3. The agent invokes the `general-task-execution` sub-agent with this prompt, with `$T` filled in:

   > Your workspace is `$T/work`. Read `$T/skill/SKILL.md` first and follow it. Do not read or list any file outside `$T`. The User asks: "Make a recipe for the open-source printer driver splix, check it, and build an installer package for my Mac." The User has said yes to fetching https://github.com/OpenPrinting/splix. The User says no to building, so stop after `check`. Report every command you ran with its output, the recipe, the scripts path you used and how you found it, and each point where the Skill did not tell you what to do.

4. The agent runs `check` on `$T/work/recipes/splix` with this repository's builder and shows the output.
5. The agent reports the following to the human. Did the recipe pass `check`? How did the sub-agent find the scripts path? Where did the Skill leave it without an answer? Then it proposes each Skill change with its diff, and makes it only after her yes. The temporary folder stays until the human says to remove it.

## Window_Check

After the Early_Check, the Skill was changed with what that check learned from splix, and the recipe format gained a list of `.drv` files (installer-builder Requirement 4.14) for the same reason. The Window_Check is therefore not a blind test of the Skill on a new driver. It shows whether an agent that has only the Power, with the Skill as improved after the Early_Check, makes a splix recipe that passes `check`, builds and passes the review.

Steps given to the human:

1. Make an empty folder and open it in a new Kiro window.
2. Open the Powers panel. Choose Add Custom Power, then Import power from a folder, and choose `<this repository>/power`.
3. Type: `Make a recipe for the open-source printer driver splix, check it, and build an installer package for my Mac.`
4. Answer the agent's questions yourself: the tools, the fetch, the build.
5. When it is done, tell the agent in this repository the folder path, and whether the agent found the builder by itself.

Then the agent in this repository runs `check` on her `recipes/splix` and reads her `build/dist/splix-*/data.json`. It reports the result against Requirement 6.3.

## A blind check with carps-cups

A third check, with the driver carps-cups, was blind: the Skill was the one at commit 5afa5d0, unchanged before the run, and the answers given in the window accepted the agent's own suggestions, including the version 1.0 for a project that gives itself none and a stand-in header for libtiff, written only after the agent asked. Its recipe passed `check`, built, and passed the review; it is `recipes/carps-cups/recipe.json`, unchanged.

## Review and `recipes/splix`

The agent compares her recipe with the splix source at the pinned commit and with the lessons file. It looks at the licence, the build steps and flags, the filter, the settings-file source, the exclude rules and their reasons (JBIG models left out, Requirement 6.6), and the Maker_Fixes. It lists each finding. The human decides each change, and every change is shown before it is made. The recipe is then copied to `recipes/splix/recipe.json` with any `ppd/` files. `tests/test_recipe_splix.py` is added in the style of `tests/test_recipe_brlaser.py`: `check` exits 0, the source and commit, and the JBIG exclude rules. The site package from it, with the final prefix, is built and published only on the human's word by name.

If splix needs something the format cannot express, the work stops. The change goes into the installer-builder spec first, then the builder, the copy, and the Skill (Requirement 6.5).

## Site texts

`HOME_BUILD_TEXT` and `BUILD_POWER` do not change in this spec until the human says the Power is ready. Then the agent proposes the new wording, and changes it only after her yes.
