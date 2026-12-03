# Implementation Plan: power

## Overview

Tasks 1 to 5 are code and text. They cover the help text, the Copy_Command and the Builder_Copy, the manifest, the content checks, and `SKILL.md`. Task 6 is a checkpoint with a commit. Tasks 7 to 11 are agent procedures with the human: the Early_Check, the Window_Check, the review and `recipes/splix`, the splix site package, and the site texts.

Where a run stops:
- A run of several tasks in one go ends after task 6. The agent then reports and waits.
- Tasks 7 to 11 are never part of such a run. The human starts each one. The agent does it one step at a time: it shows the step, waits for her answer, and only then goes on.

Rules for every task:
- Every new module and test module starts with `from __future__ import annotations`. Python 3.9, standard library only outside `tests/`, `hypothesis` only in `tests/`.
- Tests need no printer, no network, no `sudo`. Synthetic inputs live under `tests/` or in temporary folders.
- Property tests use `@settings(max_examples=100)` or more and carry the comment `# Feature: power, Property <n>: <title>`.
- After any change to `resurrect/__init__.py`, `resurrect/system.py` or `resurrect/builder/`, run `python3 -m resurrect.power_copy` in the same task.
- Every code task ends with a test run: `.venv/bin/python -m unittest -v` for the new test module, then the whole suite. The commands and their output are shown in the chat. A task is not complete while any test fails or was not run.
- Only tasks 6.1, 7.3 and 9.4 commit, and only after the whole suite passes. Nothing is pushed. No task creates documentation, status or summary files.

## Tasks

- [x] 1. Help text
  - [x] 1.1 In `resurrect/builder/__main__.py`, lines 137 and 142, change `e.g. recipes/brlaser` to `e.g. recipes/<id>`. Run the whole suite.
    - _Requirements: 3.5_

- [x] 2. Copy_Command and Builder_Copy
  - [x] 2.1 Implement `resurrect/power_copy.py` as in design.md: `sources`, `COPY_ROOT`, `write_copy`, `differences`, `main`, and the target check before `rmtree`.
    - _Requirements: 3.1, 3.2_
  - [x] 2.2 Example tests in `tests/test_power_copy.py`, on synthetic trees in a temporary folder: one printed line per file, an old extra file removed, a wrong target refused with nothing removed, and each kind of difference line. Run the tests.
    - _Requirements: 3.2, 3.3_
  - [x] 2.3 Property test in `tests/test_power_copy.py`.
    - **Property 2: Copy is exact**
    - **Validates: Requirements 3.1, 3.3**
  - [x] 2.4 Run `python3 -m resurrect.power_copy` and show its output. Add the tests for this step: `differences(ROOT, ROOT / COPY_ROOT)` on the real Power is empty, with a failure message that names the Copy_Command; and `--help` from a temporary folder with `PYTHONPATH` set to the copy exits 0. Run the tests and check that no `__pycache__` appeared under `power/`.
    - _Requirements: 3.1, 3.3, 3.4_

- [x] 3. Manifest
  - [x] 3.1 Write `power/plugin.json` as in design.md.
    - _Requirements: 1.1 to 1.3_
  - [x] 3.2 Tests in `tests/test_power_manifest.py`: key set, values, keywords, and no `mcp.json`. Run the tests.
    - _Requirements: 1.1 to 1.4_

- [x] 4. Content checks
  - [x] 4.1 Tests in `tests/test_power_content.py`: `BAN_LIST`, `MODEL_PREFIXES`, `find_banned`, the check over every file in `power/`, the path rule, the forbidden file kinds, and the builder's `--help` passing `find_banned`. Run the tests.
    - _Requirements: 2.5, 3.5, 4.1 to 4.3_
  - [x] 4.2 Property test in `tests/test_power_content.py`. Run the tests.
    - **Property 1: Ban matching at word start**
    - **Validates: Requirements 4.1, 4.2**

- [x] 5. SKILL.md
  - [x] 5.1 Write `power/skills/build-printer-installer/SKILL.md` as in design.md: the frontmatter, the sections in order, every fixed sentence, and the complete example. The text names no driver, maker or model, and does not repeat facts about any real driver.
    - _Requirements: 2.1 to 2.3, 5.1 to 5.9_
  - [x] 5.2 Tests in `tests/test_power_skill.py`: one skill folder, the frontmatter, the line count, the sizes, the fixed sentences, the recipe field names, the stop steps, and the example passing `recipe.load` and `check`. Run the tests, then the whole suite.
    - _Requirements: 2.1 to 2.4, 5.1 to 5.9_

- [x] 6. Checkpoint
  - [x] 6.1 Run the whole suite and show the output. Show `git status --short` and the list of files under `power/`. Commit with the message `Power: manifest, skill, builder copy and tests`. Do not push. Report, and ask the human to read `SKILL.md` before task 7.

- [x] 7. Early_Check
  - [x] 7.1 Ask the fetch question from design.md and wait for the answer. Make the temporary folder, copy the Skill, and invoke the sub-agent with the prompt from design.md.
    - _Requirements: 6.1_
  - [x] 7.2 Run `check` on the sub-agent's recipe with this repository's builder and show the output. Report the result, how the scripts path was found, and where the Skill left the sub-agent without an answer. Say that the isolation was by instruction only.
    - _Requirements: 6.1_
  - [x] 7.3 Propose each Skill change with its diff. Make a change only after the human's yes. Then run the tests and commit.
    - _Requirements: 5, 6.1_

- [x] 8. Window_Check
  - [x] 8.1 Give the human the steps and the request text from design.md. Wait until she reports back.
    - _Requirements: 6.2_
  - [x] 8.2 Run `check` on her recipe and read her `data.json`. Report against Requirement 6.3, including whether her agent found the builder by itself.
    - _Requirements: 6.3_

- [x] 9. Review and `recipes/splix`
  - [x] 9.1 Compare her recipe with the splix source at the pinned commit and with the lessons file. List each finding.
    - _Requirements: 6.3, 6.6_
  - [x] 9.2 If splix needs something the recipe format cannot express, stop here. Write the change into the installer-builder spec and show it to the human before any code. Then change the builder, the copy, and the Skill.
    - _Requirements: 6.5_
    - Done before the Window_Check, on the human's word: installer-builder task 15 (a list of `.drv` files).
  - [x] 9.3 Show every change the human decided on, then write `recipes/splix/recipe.json` and any `ppd/` files. Add `tests/test_recipe_splix.py` in the style of `tests/test_recipe_brlaser.py`. Run the tests.
    - _Requirements: 6.4, 6.6_
  - [x] 9.4 Commit with the message `recipes/splix from the Window_Check, after review`. Do not push.
    - _Requirements: 6.4_

- [x] 10. splix site package
  - [x] 10.1 Only when the human names splix for publishing: build with the final prefix and generate the site pages. Each splix page carries the sentence for models with no reported print. Every `git push`, `gh` and Pages command is shown to the human, and she runs it herself.
    - _Requirements: 6.6_
    - Done on 1 December 2026, as the human reported it. The human named splix for publishing and ran the build with `--identifier-prefix io.github.miraia-studio.resurrect` into `build/dist/splix-2.0.2-release`. The agent's read-only checks passed: package SHA-256 c1afa29b…1049 and source archive 15a13628…a0e as printed by the build; 84 models and 16 left out; a universal filter with minos 11.0 that links only to libraries in `/usr/lib/`; no install scripts; a minimum of macOS 13.0; no private paths. The agent regenerated `build/site` and `build/publish/site` from the unchanged brlaser `data.json` and the splix one. The human then ran the publishing commands herself, in one reviewed script, in the order shown: `git push` of main, `gh release create splix-2.0.2` with the two files and target 4c516c3, and the `gh-pages` commit and push. She reports: both splix files downloaded from the live `samsung-ml-2010.html` match `data.json`; the live pages are identical to `build/publish/site`; the tag `splix-2.0.2` points at 4c516c3; the brlaser release is unchanged; all commits on main and gh-pages have the noreply address. Nothing was printed and nobody has installed the splix package; every splix page carries the sentence for a model with no reported print.
    - The splix package file was replaced on 1 December 2026; see website tasks.md, task 15.

- [x] 11. Site texts
  - [x] 11.1 Only when the human says the Power is ready: propose new wording for `HOME_BUILD_TEXT` and `BUILD_POWER` with "my Kiro power", and change them only after her yes. Update the site tests. Run the whole suite.
    - _Requirements: 7.1_
- [x] 12. The model name is enough
  - [x] 12.1 `find` in the builder, the copy, Step 2 of the Skill and its Rules, the ban list, `tests/test_power_lookup.py`. Run the whole suite.
    - _Requirements: 8.1 to 8.8, 4.2, 5.1, 5.8_
  - [x] 12.2 The human updates the installed Power and types the same sentence in a clean window. She reports what the agent did.
    - _Requirements: 8_
    - Done on 3 December 2026, as the human reported it: the agent ran `find`, found carps-cups and the MF3110 page, said nobody has printed with that model yet, and asked only whether she wanted the website installer or a build on her Mac. 38 seconds, no technical question.
