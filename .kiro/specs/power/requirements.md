# Requirements Document

## Introduction

The power `printagain-builder` packages the installer builder for Kiro users, so that a user can write a recipe for an open-source printer driver and build a macOS installer package on their own Mac. It has one skill, `build-printer-installer`, and a copy of the builder. It ships no recipes, and nothing a user builds with it goes onto the website.

The power is checked by using it: first a sub-agent, then the human in a new Kiro window on an empty folder, asks it for a splix recipe. After the maintainers' review that recipe becomes `recipes/splix`, from which the builder makes the site's Samsung and Xerox installer.
After the Early_Check, the Skill was changed with what that check learned from splix, and the recipe format gained a list of `.drv` files (installer-builder Requirement 4.14) for the same reason. The Window_Check is therefore not a blind test of the Skill on a new driver. It shows whether an agent that has only the Power, with the Skill as improved after the Early_Check, makes a splix recipe that passes `check`, builds and passes the review.
A third check, with the driver carps-cups, was blind: the Skill was the one at commit 5afa5d0, unchanged before the run, and the answers given in the window accepted the agent's own suggestions, including the version 1.0 for a project that gives itself none and a stand-in header for libtiff, written only after the agent asked. Its recipe passed `check`, built, and passed the review; it is `recipes/carps-cups/recipe.json`, unchanged.

Binding rules are in `.kiro/steering/product.md` (feature 3, the decisions), `.kiro/steering/tech.md` ("The power", "Recipes") and `.kiro/steering/structure.md`. The recipe format and the builder's behaviour are fixed in `.kiro/specs/installer-builder/`. This document does not repeat them.

## Glossary

- **Power**: the folder `power/` in this repository, in the Agent Plugins 1.0.0 format.
- **Skill**: `power/skills/build-printer-installer/SKILL.md` and the files beside it.
- **Builder_Copy**: the copy of the builder under `power/skills/build-printer-installer/scripts/`.
- **Copy_Command**: the command in this repository that writes the Builder_Copy from its source.
- **Ban_List**: the list, kept in a test, of words, values and model names that belong to one driver.
- **User**: a Kiro user who installs the Power on their own Mac.
- **Window_Check**: the human's check in a new Kiro window on an empty folder with only the Power installed.
- **Early_Check**: the same request given to a sub-agent in an empty temporary folder that sees only the Skill.

## Requirements

### Requirement 1: Manifest

**User Story:** As a User, I want a valid power manifest, so that Kiro can install the Power from a folder or from the repository.

#### Acceptance Criteria

1. THE Power SHALL have `power/plugin.json` with exactly the keys `$schema`, `name`, `version`, `description`, `author`, `homepage`, `repository`, `license` and `keywords`.
2. THE manifest SHALL have `$schema` `https://agent-plugins.org/schemas/1.0.0/plugin.schema.json`, `name` `printagain-builder`, `version` `1.0.0`, `author` `{"name": "marie0901"}`, `homepage` `https://miraia-studio.github.io/macos-print-again/`, `repository` `https://github.com/miraia-studio/macos-print-again` and `license` `MIT`.
3. THE manifest `keywords` SHALL be a non-empty list of lower-case texts that name no driver, maker or model.
4. THE Power SHALL have no `mcp.json` and no MCP server.

### Requirement 2: The Skill file

**User Story:** As a User, I want one skill that Kiro activates for this task, so that the agent follows the right steps.

#### Acceptance Criteria

1. THE Power SHALL have exactly one skill folder, `power/skills/build-printer-installer/`, holding `SKILL.md`.
2. THE `SKILL.md` frontmatter SHALL have `name` equal to the folder name, and a `description` of at most 1024 characters that starts with a verb and contains "Use when".
3. THE `SKILL.md` body SHALL have 400 to 800 lines.
4. THE Skill folder SHALL be under 2 MB, and each file under its `scripts/` folder SHALL have fewer than 500 lines.
5. No file in the Power SHALL name a file of this repository outside `power/`: no `..` path segment, no `.kiro/`, `tests/`, `fakeprinter/` or `resurrect/site/`, and no `recipes/<id>` with the id of a maintainers' recipe. The paths the builder uses in the User's own workspace (`recipes/<id>/`, `build/dist/`), the User's own Kiro folder (`~/.kiro/`, `$HOME/.kiro/`) and macOS system paths are allowed.

### Requirement 3: The Builder_Copy

**User Story:** As a maintainer, I want the copy of the builder inside the Power to be exactly the builder, so that a User runs the same code we do.

#### Acceptance Criteria

1. THE Builder_Copy SHALL hold `resurrect/__init__.py`, `resurrect/system.py` and every `.py` file of `resurrect/builder/`, under the same relative paths, and no other file.
2. THE Copy_Command SHALL write the Builder_Copy from those source files, replacing the whole earlier copy, and SHALL print each file it writes.
3. THE repository SHALL contain an automated test that fails when any file of the Builder_Copy differs byte for byte from its source, or when a file is missing or extra.
4. WHEN a User runs `python3 -m resurrect.builder --help` with `PYTHONPATH` set to the Skill's `scripts/` folder, from a folder outside this repository, THE Builder_Copy SHALL print the builder's help and exit 0. An automated test SHALL check this from a temporary folder.
5. THE builder's help and messages SHALL name no driver, so that the Builder_Copy passes Requirement 4.

### Requirement 4: No driver-specific answers

**User Story:** As a maintainer, I want the Power to hold general knowledge only, so that it does not hand out answers for one driver.

#### Acceptance Criteria

1. THE repository SHALL contain an automated test that fails when any file in the Power contains, in any letter case, a word of the Ban_List.
2. THE Ban_List SHALL contain at least the driver names of the maintainers' recipes and the drivers planned next (`brlaser`, `splix`), their upstream owners and filters (`pdewacht`, `owl-maintain`, `github.com/openprinting`, `rastertobrlaser`, `rastertoqpdl`, `pstoqpdl`), the carps-cups words `carps` and `ondrej-zary`, maker and model names (`brother`, `samsung`, `xerox`, `fuji`, `lenovo`, `dcp-`, `hl-`, `mfc-`, `ml-`, `clp-`, `clx-`, `phaser`, `mf3110`), and driver-specific values (`jbig`, `qpdl`, `600dpi`, `CMAKE_POLICY_VERSION_MINIMUM`, the brlaser commit hash). The model prefixes match only at the start of a word, so that `html-` does not match `ml-`. The test catches only the listed strings and does not prove that the Power holds no other driver-specific answer. OpenPrinting by itself is allowed, because the Skill searches its printer database (Requirement 8.4); only its GitHub owner path is banned.
3. THE Power SHALL contain no recipe, no settings file, no lessons file, no profile and no fake printer.

### Requirement 5: What the Skill tells the agent

**User Story:** As a User who is not a printer expert, I want the agent to write and build a recipe safely, so that I get a working package and nothing on my Mac is changed without my consent.

#### Acceptance Criteria

1. THE Skill SHALL tell the agent to check the tools the builder needs before it fetches or builds anything, after the model lookup of Requirement 8, to name each missing one, and to show how to install it, without installing anything itself.
2. THE Skill SHALL tell the agent to use only open-source drivers with a licence file in their source, never a vendor's driver, and to stop and say so when the User asks for a vendor driver.
3. THE Skill SHALL tell the agent to show the source URL and ask before fetching any source, and to run no command with `sudo`; installing a package is the User's own step.
4. THE Skill SHALL describe the recipe format of the installer-builder design in full: every field, its rule, the placeholders, the two kinds of settings files, exclude rules with `printer` and `reason`, Maker_Fixes and hand-written files, with one complete example that names no real driver.
5. THE Skill SHALL tell the agent how to find, in a driver's source, the facts a recipe needs: the licence file, the build system and the commands it needs, the filter program, where the settings files come from, the models the driver lists, and models that need an optional part the build leaves out, which become exclude rules with a reason.
6. THE Skill SHALL tell the agent to pin a full 40-character commit, to write the recipe in the User's workspace as `recipes/<id>/recipe.json`, to run `check` and then `build` with the Builder_Copy from the User's workspace, and to read and explain each builder stop message.
7. THE Skill SHALL tell the agent that a build with the default identifier prefix is a development build, that a package the User shares needs their own reverse-DNS prefix, and that nothing built with the Power is published on the printagain website.
8. THE Skill SHALL tell the agent how the User can install, check and remove the package by hand, and that only the User can say what is on the paper. The agent reads Bonjour values itself, with each `dns-sd` command run in the background and stopped, and never asks the User to copy Terminal output.
9. BEFORE the first build of a recipe, THE Skill SHALL tell the agent to say to the User in plain words that building runs the driver's own build scripts on the User's Mac, under the User's account, to name the source URL and the pinned commit in the same message, and to build only after the User says yes.

### Requirement 6: The checks with splix

**User Story:** As a maintainer, I want the Power checked by making the splix recipe with it, so that the Power is shown to work and the site gets its Samsung and Xerox installer.

#### Acceptance Criteria

1. WHEN the automated tests of Requirements 1 to 4 pass, THE agent SHALL run the Early_Check: a sub-agent in an empty temporary folder, given only the Skill folder, is asked for a splix recipe, and the agent reports whether that recipe passes `check`.
2. WHEN the Early_Check is done, THE agent SHALL ask the human to run the Window_Check, and SHALL give the steps to install the Power from `power/` and the request to type.
3. THE Window_Check passes WHEN its recipe passes the builder's `check`, builds a package, and passes the maintainers' review. No maintainers' recipe exists beforehand to compare with.
4. WHEN the review is done, THE recipe SHALL be committed as `recipes/splix/recipe.json`, with every change made in the review shown to the human first.
5. IF the recipe format cannot express what splix needs, THEN the format SHALL be changed in the installer-builder spec first, and the Skill after it.
6. THE splix models that need JBIG SHALL be left out with a reason, and the splix pages SHALL carry the sentence for models with no reported print. splix is published only after the human names it.

### Requirement 7: The site texts about the Power

#### Acceptance Criteria

1. THE texts `HOME_BUILD_TEXT` and `BUILD_POWER` SHALL say that the Power is being prepared, until the human says the Power is ready. Then they SHALL say "my Kiro power", in wording the human agrees to. The human said the Power is ready; the wording is in the website requirements "Fixed texts", with POWER_LINK after BUILD_POWER.

### Requirement 8: The model name is enough

**User Story:** As a printer owner who is not technical, I want to name my printer and nothing more, so that the agent finds the driver without asking me for driver names, URLs, protocols or Terminal output.

The Window_Check of 3 December 2026 with "My printer is a Canon MF3110. On my Mac it prints blank pages. Can you make it work?" failed: the agent guessed a protocol from memory, looked at one wrong driver, and asked for USB IDs and `system_profiler` output. carps-cups serves the model, and the model is on the printagain site.

#### Acceptance Criteria

1. WHEN the User has not named a model, THE Skill SHALL tell the agent to ask "What does it say on the front of your printer?", and nothing technical.
2. THE Skill SHALL put the model lookup before the tool check, before reading any source, and before the agent names any driver, protocol or printer language; it SHALL forbid naming any of them from memory.
3. THE builder SHALL have a command `find "<model>"` that reads the printagain model list (the home page at the manifest's `homepage`, or a local site folder given with `--site`), changes nothing, and prints each served model whose name holds every model number of the question, with its driver, page, installer, the maintainers' recipe and the tested sentence; each left-out model with its reason; or `Not in the printagain model list.` It exits 0 only when a served model is found. A question without a model number stops with a line that tells the agent to ask the User.
4. WHEN `find` finds nothing, THE Skill SHALL tell the agent to search, in this order: OpenPrinting, the driver project's own model list, and a general web search; a driver counts only when its own project lists the model.
5. THE Skill SHALL tell the agent to name, with each driver, where it found the model, with the link.
6. WHEN no lookup finds the model, THE Skill SHALL tell the agent to say so plainly with the pages it read, to suggest no driver for a similar model, and to ask nothing technical.
7. THE repository SHALL contain an automated test that takes the `find` command from SKILL.md, runs it with the Builder_Copy against a site written by `resurrect.site` from a synthetic Data_File in the shape of the carps-cups build, and checks that "Canon MF3110", alone and as people write it, leads to carps-cups, and that a similar model number does not. The test failed on the Skill at commit 2ab9656.
8. A power cannot ship a hook (Kiro's power documentation lists `plugin.json`, `skills/`, `mcp.json` and `dev.kiro/` with `INSTRUCTIONS.md` and `steering/`, and no hooks). The rule therefore lives in the Skill: in its description, in the Rules, and in Step 2.
