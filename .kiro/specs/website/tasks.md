# Implementation Plan: website

## Overview

Tasks 1 to 9 are the base, already built and committed: one module and its tests each, the Data_File, the Reports_File and the privacy check, the fixed texts, slugs, pages, page checks, the output folder, and the command line. Task 10 changes the pages to the new outline, the search script and the policy line, generates the local site, and gives it to the human for a first look. Task 10.6 adds the third look (colours, mark and icons, the name printagain, folded brands, the Kiro buttons) before that look. Task 10.7 replaces those Kiro buttons with plain build links, so that Kiro is named once on the site. Task 10.8 reads Data_File format 2 (Maker_Fixes and the `printer` flag of the installer-builder). Task 10.10 makes the Build_Page short, sets one body font size, and leaves only the file line under the download button. Task 10.11 makes every external link open in a new tab. Task 10.9 regenerates the local site from the human's new development build. Task 11 adds the tests for the new pages. Task 12 is a checkpoint and a second look. Tasks 13 and 15 are agent procedures with the human, not code: the real check on paper and publishing. Task 14 adds the LICENSE file and the README section.

Where a run stops:
- A run of several tasks in one go ends after task 10.11. A later run, started after 10.4 is done, ends after task 12.1. The agent then reports and waits.
- Task 10.9 starts only after the human says that her development build of installer-builder task 13.6 is done. It is not part of a run of several tasks.
- Tasks 10.4, 12.2, 13, 14 and 15 are never part of such a run. The human starts each of them herself, and the agent does them one step at a time with her: it shows the step, waits for her answer, and only then goes on to the next step.

Rules for every task:
- Every new module and test module starts with `from __future__ import annotations`. Forms such as `str | None` appear only in annotations. No `match` statements. Python 3.9.
- `resurrect/site/` uses the standard library only and runs no external command. `hypothesis` is imported only in `tests/`.
- Each file in `resurrect/site/` stays under 500 lines. A task that would pass that limit splits the module and says so.
- Tests need no printer, no network, no `sudo`. Synthetic inputs live under `tests/` and say "synthetic" in their names or content.
- Property tests are required, like every other test. They use `@settings(max_examples=100)` or more and carry the comment `# Feature: website, Property <n>: <title>`.
- No task commits, pushes or publishes unless the human says so. No task creates documentation, status or summary files.
- Every code task ends with a test run: `.venv/bin/python -m unittest -v` for the new test module, then the whole suite. The commands and their output are shown in the chat. A task is not complete while any test fails or was not run.
- A task that changes page output updates the existing tests it breaks in the same task, so the whole suite passes at its end.

## Tasks

- [x] 1. Package skeleton and test inputs
  - [x] 1.1 Create `resurrect/site/__init__.py` with `__version__ = "1"`, and `resurrect/site/checks.py` with `is_https(value)` (the builder's rule), `BANNED` and `find_banned(text)` as in design.md. Create `tests/site_inputs.py`: a synthetic Data_File as a dict, written with `resurrect.builder.data.dumps`, small synthetic byte strings as the Package and the Source_Archive with their real SHA-256, and a writer for a Reports_File, all in a temporary folder.
    - _Requirements: 1.9, 1.10, 4.4_
  - [x] 1.2 Tests in `tests/test_site_checks.py`: `is_https` accepts and rejects; `find_banned` on each entry and on "needs no driver"; each file in `resurrect/site/` is under 500 lines. Run the tests.
    - _Requirements: 1.10, 4.7_

- [x] 2. Reading the Data_File
  - [x] 2.1 Implement `resurrect/site/datafile.py`: `Driver`, `load_data_files(paths, release_base)` with every rule of the design's Data_File table, field paths such as `models[2].use_name`, two files for one driver id, a development build with a Release_Base, and `check_files(driver)` for presence and SHA-256. Each stop is `Stop("data file", ...)` with the reason text from "Error Handling".
    - _Requirements: 1.1, 1.3, 1.10, 5.5, 5.7, 5.8_
  - [x] 2.2 Example tests in `tests/test_site_datafile.py`: missing file, bad JSON, each bad `driver.commit`, `driver.source` and `driver.commit_url` case, same driver id twice, development build with a Release_Base, a changed Package byte, a missing Source_Archive, with exact reason texts. Run the tests.
    - _Requirements: 1.3, 1.10, 5.5, 5.7, 5.8, 6.7_
  - [x] 2.3 Property test in `tests/test_site_datafile.py`, at module level, because `main` does not exist yet: for any valid Data_File and any field path from the design's table, removing the field or giving it a value outside its rule makes `load_data_files` raise `Stop` with the step `data file` and a message that names the file and that field path. Exit status 1 and the printed stop line are tested in 9.6.
    - **Property 10: Data_File checks name the field** (module part)
    - **Validates: Requirements 1.3, 1.10**

- [x] 3. Reading the Reports_File and the privacy check
  - [x] 3.1 Implement `resurrect/site/reports.py`: `load_reports(driver, recipes_dir)` with the design's field rules, unknown keys, the line for a missing file, a model not served by the package (excluded models do not count), the banned phrase in a Vendor_Note, `shown(reports, sha256)` and the lines for left-out reports.
    - _Requirements: 1.1, 1.4 to 1.9_
  - [x] 3.2 Implement `resurrect/site/privacy.py`: `PATTERNS` in the design's order, `find_private(text)`, and `check_reports(driver)` over the free-text fields only. The stop names file, list, position, field and kind, never the matched text.
    - _Requirements: 1.11_
  - [x] 3.3 Example tests in `tests/test_site_reports.py` and `tests/test_site_privacy.py`: missing Reports_File line, bad JSON, a report for an excluded model, a banned phrase in a Vendor_Note, the left-out lines, each kind of Private_Text stopping without the matched text, and "DCP-1610W", "ML-2010" and a plain sentence with a date and a macOS version passing. Run the tests.
    - _Requirements: 1.4 to 1.9, 1.11, 1.12, 6.7_
  - [x] 3.4 Property test in `tests/test_site_reports.py`, at module level: for any valid Reports_File, any entry and any key, removing the key, giving it a value outside its rule, or adding an unknown key makes `load_reports` raise `Stop` with the step `reports` and a message that names the file, the list, the position and the key. Exit status 1 and the printed stop line are tested in 9.6.
    - **Property 11: Reports_File checks name the entry and field** (module part)
    - **Validates: Requirements 1.5**
  - [x] 3.5 Property test in `tests/test_site_privacy.py`, at module level: for any free-text field holding a synthetic example of each kind of Private_Text, `check_reports` raises `Stop` with the step `reports` and a message that names the file, the entry position, the field and the kind, and does not contain the matched text. For model names such as "DCP-1610W" or "ML-2010" and plain sentences with dates and macOS versions, `find_private` returns `None`. Exit status 1 and the printed stop line are tested in 9.6.
    - **Property 12: Private_Text stops and spares normal text** (module part)
    - **Validates: Requirements 1.11, 1.12**

- [x] 4. Fixed texts
  - [x] 4.1 Implement `resurrect/site/texts.py`: every constant in design.md ("Fixed texts", "Step texts", "Removal steps"), `MONTHS`, `format_date`, `major`, and the comment `# Not verified on macOS 26. Confirm in the real check.` above each step list.
    - _Requirements: 2.10, 3.2 to 3.7, 3.12, 3.17, 3.18, 5.6_
  - [x] 4.2 Tests in `tests/test_site_texts.py`: the sentences fixed in Requirements 2.10, 3.5, 3.7, 3.17 and 5.6 as literal strings equal the constants; `format_date` and `major` examples. Run the tests.
    - _Requirements: 2.10, 3.4, 3.5, 3.7, 3.17, 3.18, 5.6, 6.7_
  - [x] 4.3 Property test in `tests/test_site_texts.py`, using `reports.shown` and the constants.
    - **Property 7: Shown reports and their sentences**
    - **Validates: Requirements 1.7, 1.8, 3.4, 3.5, 3.17, 3.18**

- [x] 5. Slugs
  - [x] 5.1 Add to `checks.py`: `slug(name)` and `check_slugs(drivers)` with the stops for an empty slug, `index`, and a clash over all drivers.
    - _Requirements: 2.3 to 2.5_
  - [x] 5.2 Property test in `tests/test_site_checks.py`. Run the tests.
    - **Property 4: Slug characters**
    - **Validates: Requirements 2.3, 2.5**

- [x] 6. Pages
  - [x] 6.1 Implement `removal_steps(driver)` in `resurrect/site/pages.py` as in "Removal steps": the printer step, one step per folder in order of first appearance, the settings-folder step with its count and the stop for a wrong prefix, the `/Library/Printers/Resurrect/<id>/` step, the file-name lists.
    - _Requirements: 3.12 to 3.16_
  - [x] 6.2 Add `home_page(drivers, links)`, `model_page(driver, model, links)` and `STYLESHEET` as in "Pages": sections in the design's order, every value through `html.escape(value, quote=True)`, the classes `model-name`, `use-name`, `reason`, `path`, `vendor-note`, no `<img>`, `lang="en"`.
    - _Requirements: 2.6 to 2.8, 2.10, 3.1 to 3.11, 3.16 to 3.18, 4.1, 4.6, 5.6_
  - [x] 6.3 Example tests in `tests/test_site_pages.py`, reading pages back with `html.parser`: home page groups, links and excluded models; each model page section; each step its own `<li>`; no `<img>`; the commit link as written; the removal section for a brlaser-like `installed` list; the development line. Run the tests.
    - _Requirements: 2.6 to 2.8, 3.1 to 3.18, 4.6, 5.6_
  - [x] 6.4 Property test in `tests/test_site_pages.py`.
    - **Property 1: Escaping round trip**
    - **Validates: Requirements 4.1, 4.2, 3.1, 3.6**
  - [x] 6.5 Property test in `tests/test_site_pages.py`.
    - **Property 8: Removal steps by folder**
    - **Validates: Requirements 3.12, 3.13, 3.14, 3.15, 3.16**

- [x] 7. Page checks
  - [x] 7.1 Add to `checks.py`: `page_text(html)` and `check_page(name, html)`, which stops on a banned phrase in the page text, a `script` start tag, an `on` attribute in any case, and a `javascript:` value after leading whitespace.
    - _Requirements: 4.3, 4.4_
  - [x] 7.2 Example tests in `tests/test_site_checks.py`: each stop of `check_page` with its exact reason; a phrase split over two elements is found; a page with "needs no driver" passes. Run the tests.
    - _Requirements: 4.3, 4.4, 4.7, 6.7_
  - [x] 7.3 Property test in `tests/test_site_checks.py`, over pages from `pages.py` with hostile values.
    - **Property 2: No script on any page**
    - **Validates: Requirements 4.3**
  - [x] 7.4 Property test in `tests/test_site_checks.py`.
    - **Property 3: Banned phrases are found after whitespace and case changes**
    - **Validates: Requirements 1.9, 4.4, 4.7**

- [x] 8. Output folder and swap
  - [x] 8.1 Implement `resurrect/site/output.py`: `MARK_NAME`, `MARK_TEXT`, `check_out(out)` and `write_site(out, files, copies)` as in "Output folder", with the partial folder in the same parent, the second `check_out`, the rename swap and its rollback, and removal of the partial folder on any stop.
    - _Requirements: 1.13, 5.1, 5.2, 5.9, 5.10_
  - [x] 8.2 Tests in `tests/test_site_output.py`: missing, empty, marked (replaced, old files gone), unmarked non-empty (stop, unchanged), a file instead of a folder; `--out` a symbolic link and the partial folder a symbolic link each stop and change nothing; `os.rename` failing on the second call leaves `--out` as before and no partial folder. Run the tests.
    - _Requirements: 1.13, 5.9, 5.10, 6.7_

- [x] 9. The command line and messages
  - [x] 9.1 Implement `resurrect/site/__main__.py`: argparse with `--out`, `--recipes`, `--release-base` (type function as in "Release links") and `--debug`; the links map; the order of work in design.md; `Stopped at <step>: <reason>.` on one line; the traceback only with `--debug`; `Stopped by Ctrl-C.`; exit 0, 1 and 2; the success summary.
    - _Requirements: 1.1, 1.2, 1.13, 2.1, 2.2, 2.9, 5.1 to 5.4, 6.1 to 6.6_
  - [x] 9.2 Tests in `tests/test_site_main.py` calling `main([...])` with `--out` and `--recipes` in a temporary folder: every stop and printed line in "Error Handling" with exact text and exit status, and the output folder byte for byte unchanged after each stop; no Data_File, unknown option and bad Release_Base exit 2 with nothing read or written; only the given Data_Files are read (a broken `reports.json` in another recipe folder does not stop); the files written; default `--out` with the working folder set to a temporary folder; with a Release_Base no copies and `socket.socket` patched to fail; the banned-phrase check over every generated page; `--debug` and no `--debug`; Ctrl-C. Run the tests.
    - _Requirements: 1.1, 1.2, 1.13, 2.1, 2.2, 4.5, 5.1 to 5.6, 6.1 to 6.7_
  - [x] 9.3 Property test in `tests/test_site_main.py`.
    - **Property 5: Slug clashes stop**
    - **Validates: Requirements 2.4, 1.13**
  - [x] 9.4 Property test in `tests/test_site_main.py`.
    - **Property 6: Determinism**
    - **Validates: Requirements 2.9**
  - [x] 9.5 Property test in `tests/test_site_main.py`.
    - **Property 9: Release links**
    - **Validates: Requirements 5.3, 5.4**
  - [x] 9.6 Property test in `tests/test_site_main.py`, the command-line part of Properties 10, 11 and 12: for cases drawn as in 2.3, 3.4 and 3.5, written to a temporary folder, `main([...])` exits 1 and prints exactly one line on standard error, `Stopped at <step>: <message>.`, where step and message are those of the module's `Stop`. For Private_Text the line does not contain the matched text. Run the tests.
    - **Property 10, Property 11, Property 12** (command-line part)
    - **Validates: Requirements 1.13, 6.4**

- [x] 10. The new pages, first look (a run of several tasks ends after 10.11)
  - [x] 10.1 `texts.py`: the new Fixed_Texts, NOT_DONE reworded, SITE_NAME, SITE_LINE, the labels, INSTALL_STEPS with the comment `# Not verified on macOS 26. Confirm in the real check.`, and `format_size`. Remove HOME_INTRO, OPEN_ANYWAY_STEPS and ADD_PRINTER_STEPS. Update the existing tests in `tests/test_site_texts.py` that these changes break. No new property tests. Run the tests.
    - _Requirements: Fixed texts, 2.10, 3.2, 3.7, 3.20_
  - [x] 10.2 `pages.py`, the new `script.py` with `SEARCH_SCRIPT`, the new `STYLESHEET` as in the design's "Look", the common head with the CSP line, and the Home_Page and Model_Page outlines. `check_page` with the new script and CSP rules. `output.py` and `__main__.py` write `search.js`. Update the existing tests in `tests/test_site_pages.py`, `tests/test_site_checks.py`, `tests/test_site_main.py` and `tests/test_site_output.py` that the new outline breaks, keeping each test's purpose. Write no new tests here. Run the whole suite.
    - _Requirements: 2.1, 2.6 to 2.8, 2.10, 2.11, 3.1 to 3.22, 4.1 to 4.3, 4.6, 4.8, 4.9_
  - [x] 10.3 The agent runs `/usr/bin/python3 -m resurrect.site build/dist/brlaser-6.2.8/data.json` from the repository folder and shows the command and its output. If the Generator stops, the agent reports the stop and changes no check. If `build/site` holds files the Generator did not write, the agent tells the human and removes nothing.
    - _Requirements: 1.4, 5.1, 5.2, 5.6, 6.6_
  - [x] 10.5 Implement the changes of the second look: the new Look (`style.py` STYLESHEET: the window card, the CSS logo mark, the accent colour), the tested line outside the FOR_YOU box with the Vendor_Notes, the credits (no footer credit, the Home_Page sources block, credit only in the Model_Page technical Fold), the source link next to the download button, the image rule and the new CSP line with `img-src 'self'`, `check_assets`, `--repository`, the Build_Page `build-it-yourself.html` and the BUILD_LINK from the Home_Page and each Model_Page, the familiar section with FAMILIAR_ITEMS and FAMILIAR_NOTE, and the reserved slug `build-it-yourself`. Add the new Fixed_Texts to `texts.py`. Update the existing tests in `tests/test_site_*.py` that these changes break, keeping each test's purpose; write no new tests here. Run the whole suite. Then regenerate the local site as in 10.3.
    - _Requirements: 2.1, 2.5, 2.8, 2.12, 2.13, 3.6, 3.11, 3.19, 3.23, 3.24, 3.25, 4.3, 4.8, 4.9, 4.11, 9.1, 9.2, 9.3, 9.4, 9.5_
  - [x] 10.6 Implement the third look: the exact colours, the four-bar mark, `icon.svg` and `icon.png` with the icon links, the asset check for `icon.svg`, SITE_NAME printagain, the folded brands and the search that opens them, the Kiro block and the model-page Kiro button, the Build_Page text, and removal of BUILD_LINK. Update the existing tests these changes break; write no new tests. Run the whole suite. Then regenerate the local site as in 10.3 with `--repository https://github.com/miraia-studio/macos-print-again`. The repository link may not resolve until the repository is public; the agent says so when it shows the output.
    - _Requirements: 2.1, 2.6, 2.9, 2.11, 2.12, 2.13, 2.14, 2.15, 3.19, 3.25, 4.9, 4.10, 4.12, 9.1, 9.5_
  - [x] 10.7 Name Kiro once: the Build_Block on the Home_Page, the plain build link on the Model_Page, the new Build_Page texts, removal of the Kiro texts and classes. Update the existing tests these changes break; write no new tests. Run the whole suite. Then regenerate the local site as in 10.6, with `--repository https://github.com/miraia-studio/macos-print-again`.
    - In `texts.py`: add HOME_BUILD_HEADING, HOME_BUILD_TEXT, HOME_BUILD_LINK, MODEL_BUILD_LINK, BUILD_OWN_MAC and BUILD_ASSISTANT; give BUILD_HEADING and BUILD_POWER their new wording; remove KIRO_HEADING, KIRO_TEXT, KIRO_BUTTON, KIRO_BUTTON_MODEL and BUILD_KIRO.
    - In `pages.py`: the Build_Block `section.card.build-block` with an `a.build-link`, the Model_Page `p.build-model` with an `a.build-link`, and the Build_Page order of the design.
    - In `style.py`: remove `.kiro`, `.kiro-button`, `.kiro-outline`, `.kiro-model` and the soft accent colour; add the plain `build-link` style of the design's "Look".
    - _Requirements: 2.12, 2.13, 3.19, 3.25, 9.1, 9.5, 9.6; Fixed texts_
  - [x] 10.8 Read data format 2: `maker_fix_reason`, `excluded[].printer`, the excluded fold with printers only, the maker-fix line in the technical fold. Update the existing tests and test inputs (`tests/site_inputs.py`) these changes break; write no new tests. Run the whole suite.
    - In `datafile.py`: `format` 2 only, and the field rules of the design's Data_File table for `models[].maker_fix_reason` and `excluded[].printer`.
    - In `texts.py`: MAKER_FIX_LABEL. In `pages.py`: the excluded Fold with `printer` `true` entries only and no Fold without them; the `maker-fix-line` in the technical Fold.
    - After this task the Generator stops on `build/dist/brlaser-6.2.8/data.json`, which is format 1. The local site is regenerated in 10.9.
    - _Requirements: 1.3, 1.14, 2.7, 2.16, 3.19, 3.26, 4.1, 4.2; Fixed texts_
  - [x] 10.10 The short Build_Page, the one-body-size rule in the stylesheet, and the Model_Page download area with only the file line. Update the existing tests these changes break; write no new tests. Run the whole suite.
    - In `texts.py`: add BUILD_INTRO, BUILD_FOR_HEADING, BUILD_HOW_HEADING, BUILD_STEP_REPO and BUILD_STEP_README; give BUILD_CASE_OWN and BUILD_CASE_NEW their new wording; remove BUILD_OWN_MAC, BUILD_README, BUILD_ASSISTANT and BUILD_NOT_PUBLISHED.
    - In `pages.py`: `build_page` in the order of the design's "Build_Page", with the repository step or BUILD_NO_REPO as the first `<li>` of the `<ol>`; on the Model_Page, `p.macos-support` right after the tested line, only DOWNLOAD_LINE under the button, and the technical Fold starting with the `a.source-link` and ending with the `p.build-model`; the Source_Archive file name in the Fold as plain text.
    - In `style.py`: only the four font sizes of the design's "Font sizes"; remove the heading-size rules inside blocks (such as `.sources h2`), the narrow-screen size changes and the size rules of `.lead`, `ul`, `.steps`, `.brand > summary` and `.download`.
    - _Requirements: 3.3, 3.6, 3.8, 3.19, 3.20, 3.24, 3.25, 9.1, 9.2, 9.5; Fixed texts; design "Look"_
  - [x] 10.11 External links open in a new tab: `target="_blank"` and `rel="noopener noreferrer"` on every `https://` link, none on site links, and the page check for it. Update the existing tests these changes break; write no new tests. Run the whole suite.
    - In `pages.py`: one helper that writes every `<a>`, as in the design's "Pages" (Links).
    - In `checks.py`: the link rule of `check_page`, with the reason texts of "Error Handling".
    - _Requirements: 2.8, 2.12, 3.9, 3.20, 3.24, 4.13, 5.3, 9.2_
  - [x] 10.9 After the human's development build with the updated recipe (installer-builder task 13.6), regenerate the local site as in 10.6 with `--repository https://github.com/miraia-studio/macos-print-again`, from the Data_File of that build, `build/dist/brlaser-6.2.8-format2/data.json`. If the Generator stops, the agent reports the stop and changes no check.
    - _Requirements: 1.4, 5.1, 5.2, 5.6, 6.6, 9.2_
  - [x] 10.4 Only when the human starts it. The agent gives the human `python3 -m http.server -d build/site` and the two addresses to open, `http://localhost:8000/` and `http://localhost:8000/brother-dcp-1610w-series.html`, and does not start the server. The human says what she sees, on a wide window and a narrow one, with and without the search. The agent changes text, layout or colours only with her word, shows each change, reruns the suite and 10.9, and asks again. 10.4 is done only when she says the look is right.

- [x] 11. Tests for the new pages (starts only after 10.4 is done)
  - [x] 11.1 Tests in `tests/test_site_texts.py`: each Fixed_Text as a literal string equals its constant; `format_size` examples (0, 1, 1024, 1025, 1048575, 1048576, and the brlaser package size 244904 bytes, which gives "240 KB"); the property for `format_size`. Run the tests.
    - **Property 14: Size text**
    - **Validates: Requirements 3.7, 3.8, 3.20, 6.7**
  - [x] 11.2 Home_Page example tests in `tests/test_site_pages.py`: heading and problem first; the search block has `hidden` and SEARCH_HINT is shown in the HTML; the order brand Folds, Build_Block, familiar section, excluded Fold, sources last; the excluded Fold with its count; the development line once. The brand Folds themselves are tested in 11.19. Run the tests.
    - _Requirements: 2.7, 2.8, 2.10, 2.11, 2.12, 2.13, 5.6_
  - [x] 11.3 Model_Page example tests in `tests/test_site_pages.py`: the order of parts of 3.19; FOR_YOU; `p.macos-support` with MACOS_SUPPORT right after the tested line and before the button; one download button with class `download`, followed by DOWNLOAD_LINE as the only line before the install steps; the technical Fold starts with the `a.source-link` and ends with the `a.build-link`; INSTALL_STEPS with each sub-step its own `<li>`; WHY_BLOCKED; the by-hand Fold; NOT_DONE; the removal heading with its sentence outside the Fold and the steps inside it; the settings step with its count and no path list; the technical Fold with sizes from `format_size` and SHA-256, and no byte counts; each installed path once as a `path` element. Run the tests.
    - _Requirements: 3.1, 3.2, 3.3, 3.7, 3.8, 3.10, 3.12 to 3.14, 3.16 to 3.22, 3.24, 3.25_
  - [x] 11.4 `check_page` example tests in `tests/test_site_checks.py`: a script on a Model_Page; zero, two, or a changed script element on the Home_Page; a missing or changed CSP line; `http:`, `https:`, `url(`, `@import` or `@font-face` in the stylesheet or the script; the banned API names in the script. Exact reason texts. Run the tests.
    - _Requirements: 4.3, 4.8, 4.9, 6.7_
  - [x] 11.5 Property test in `tests/test_site_checks.py`, Property 2 as updated. Run the tests.
    - **Property 2: Only the fixed search script**
    - **Validates: Requirements 4.3**
  - [x] 11.6 Property test in `tests/test_site_pages.py`, Property 8 as updated. Run the tests.
    - **Property 8: Removal steps by folder**
    - **Validates: Requirements 3.12, 3.13, 3.14, 3.15, 3.16, 3.22**
  - [x] 11.7 Property test in `tests/test_site_main.py`, Property 13 as updated: the models sit in closed brand Folds with their counts. Run the tests.
    - **Property 13: Policy line and models without the script**
    - **Validates: Requirements 4.8, 4.10, 2.6, 2.11**
  - [x] 11.8 Property test in `tests/test_site_pages.py`, Property 1 as updated, with the maker-fix reason among the values. Run the tests.
    - **Property 1: Escaping round trip**
    - **Validates: Requirements 4.1, 4.2, 3.1, 3.6, 3.26**
  - [x] 11.9 Property test in `tests/test_site_texts.py` for `format_size`, if 11.1 did not already write it. Run the tests.
    - **Property 14: Size text**
    - **Validates: Requirements 3.8, 3.20**
  - [x] 11.10 Tests in `tests/test_site_main.py`: `search.js` is written and equals `SEARCH_SCRIPT` byte for byte. The design's success summary lists pages only, so the test checks that `search.js` is not listed there. Property 6 (Determinism) still covers `search.js`. Run the tests.
    - **Property 6: Determinism**
    - **Validates: Requirements 2.1, 2.9, 4.3**
  - [x] 11.11 Build_Page and familiar section in `tests/test_site_pages.py`: `build_page` holds, in the design's order, BUILD_HEADING, BUILD_INTRO, the `h2` BUILD_FOR_HEADING with a `<ul>` of BUILD_CASE_OWN and BUILD_CASE_NEW, the `h2` BUILD_HOW_HEADING with an `<ol>` of two steps, and BUILD_POWER, and has no script; with a Repository_URL the first step is BUILD_STEP_REPO with a link whose href and text are the Repository_URL, without one the first step is BUILD_NO_REPO; the second step is BUILD_STEP_README; `texts` has no BUILD_OWN_MAC, BUILD_README, BUILD_ASSISTANT or BUILD_NOT_PUBLISHED; the familiar section is after the Build_Block and before the excluded Fold, with FAMILIAR_HEADING, one item per FAMILIAR_ITEMS entry, a link for items with a URL and plain text for the item with none, then FAMILIAR_NOTE; every FAMILIAR_ITEMS URL passes `is_https`. Run the tests.
    - _Requirements: 2.12, 9.1, 9.2_
  - [x] 11.12 `--repository` and the Build_Page in `tests/test_site_main.py`: `build-it-yourself.html` is written and listed in the summary; a good `--repository` value is accepted; a bad value exits 2 with the argparse message, nothing read or written; `--release-base` without `--repository` exits 2 with `--repository is required with --release-base`; a model whose slug is `build-it-yourself` stops. Run the tests.
    - _Requirements: 2.1, 2.5, 9.3, 9.4_
  - [x] 11.13 Tested line, credits and source link in `tests/test_site_pages.py`: the tested line has class `tested`, holds TESTED_LABEL in its own element and then the sentence of 3.4 or 3.5, and sits outside the FOR_YOU box; the Vendor_Notes follow it, outside the box; no footer holds a driver credit; the Home_Page `sources` block shows each driver's name, credit, licence and source once; the Vendor_Notes come after the `p.macos-support` line; the source link has class `source-link`, text SOURCE_LINK and the Source_Archive size from `format_size`, with the Source_Archive href, is the first item of the technical Fold, and is the only link to the Source_Archive on the page. Run the tests.
    - _Requirements: 2.8, 3.3, 3.6, 3.8, 3.11, 3.23, 3.24_
  - [x] 11.14 Image rule, CSP and asset check in `tests/test_site_checks.py`: the CSP line holds `img-src 'self'`; `check_page` accepts an `<img>` with a relative site file and a non-empty `alt`, and stops on a `src` with a scheme, a leading `//`, a leading `/`, a `..` segment, a file not in the site, and on a missing or empty `alt`, each with its exact reason; `check_assets` stops on `http:`, `https:`, `url(`, `@import`, `@font-face` in the stylesheet or the script and on each banned API name in the script, each with its exact reason. The `icon.svg` part of `check_assets` is tested in 11.16. Run the tests.
    - _Requirements: 4.8, 4.9, 4.11, 6.7_
  - [x] 11.15 Colours in the new `tests/test_site_style.py`: the set of hex colour values in `STYLESHEET`, compared without regard to case, is exactly the colour table of the design's "Look" plus `#00A3D9`, `#D6247F` and `#F2C200`; the stylesheet holds none of `rgb(`, `rgba(`, `hsl(`, `hsla(`. Run the tests.
    - _Requirements: 4.9; design "Look"_
  - [x] 11.16 `icon.svg` in the new `tests/test_site_icon.py`: the written `icon.svg` equals `ICON_SVG` byte for byte; it holds the four bars in the design's order and colours and the dark-mode rule for the fourth bar; `check_assets` passes on it and stops, with its exact reason, on `https:`, `http://example.invalid/`, the namespace URL outside the exact `xmlns` attribute, `url(`, `@import`, `@font-face`, `<script` and `href` added to it. Run the tests.
    - _Requirements: 2.1, 2.14, 4.9, 6.7_
  - [x] 11.17 `icon.png` in the new `tests/test_site_icon_png.py`: parse the bytes with `struct`: the PNG signature, then `IHDR` (64 by 64, bit depth 8, colour type 6, compression 0, filter 0, interlace 0), `IDAT`, and `IEND` last; the CRC of every chunk equals `zlib.crc32` of its type and data; `zlib.decompress` of the `IDAT` data gives 64 rows of one filter byte 0 and 64 RGBA pixels; the bar pixels have the design's colours with alpha 255 and every other pixel has alpha 0; two calls of `icon_png()` and two runs of `main` give the same bytes. Run the tests.
    - _Requirements: 2.1, 2.9, 2.14_
  - [x] 11.18 Icon links in the new `tests/test_site_head.py`: every generated page (Home_Page, Build_Page, each Model_Page) holds, after the stylesheet link, exactly `<link rel="icon" href="icon.svg" type="image/svg+xml">` and `<link rel="icon" href="icon.png" type="image/png">`, and no other `<link>`; `check_page` stops with its exact reason on a page with a missing icon link or an extra `<link>`. Run the tests.
    - _Requirements: 4.9, 4.12, 6.7_
  - [x] 11.19 Brand folds in the new `tests/test_site_brands.py`, with the `<script>` element removed: one `details.brand` per manufacturer, in alphabetical order with case ignored, over two drivers; no `open` attribute; each summary is BRAND_SUMMARY with the manufacturer and its count of served models; the models inside in `model_name` order; every served model linked once as `a.model-name` to `<slug>.html`; no `hidden` on a Fold or an item. Run the tests.
    - _Requirements: 2.6, 2.11, 4.10_
  - [x] 11.20 Build_Block, build link and Kiro once, in the new `tests/test_site_build.py`: on the Home_Page the `section.build-block` comes after the last brand Fold and before the familiar section, and holds HOME_BUILD_HEADING, HOME_BUILD_TEXT and one `a.build-link` to `build-it-yourself.html` with HOME_BUILD_LINK, and no `a.download`; on each Model_Page one `a.build-link` to `build-it-yourself.html` with MODEL_BUILD_LINK is the last item of the technical Fold. Kiro once: over the site generated by `main` from test inputs whose values do not contain "Kiro", the text `checks.page_text` reads from all pages together contains "Kiro", in any letter case, exactly once, on `build-it-yourself.html`, inside BUILD_POWER; no class name in any page and no file name of the site contains "kiro" in any letter case; no constant in `texts` other than BUILD_POWER contains "kiro" in any letter case. Run the tests.
    - _Requirements: 2.13, 3.19, 3.25, 9.5, 9.6, 9.7_
  - [x] 11.21 SITE_NAME in `tests/test_site_head.py`: SITE_NAME is "printagain"; it is in the top row and in the `<title>` of every page, and is the window title of the Home_Page. Run the tests.
    - _Requirements: 2.15_
  - [x] 11.22 Old texts gone, in `tests/test_site_build.py`: `texts` has no `BUILD_LINK`, `KIRO_HEADING`, `KIRO_TEXT`, `KIRO_BUTTON`, `KIRO_BUTTON_MODEL` or `BUILD_KIRO`; no link to `build-it-yourself.html` sits outside the technical Fold of a Model_Page; the only links to `build-it-yourself.html` are the `a.build-link` of the Build_Block and the `a.build-link` at the end of the technical Fold of each Model_Page. Run the tests.
    - _Requirements: 3.19, 3.25, 9.5_
  - [x] 11.23 Excluded-model filter in the new `tests/test_site_excluded.py`, as in the design's "Excluded-model filter" test: the Fold lists only entries with `printer` `true`, with their reasons and count; no Fold with only `printer` `false` entries or with none; the model name and reason of each `printer` `false` entry are on no generated page. Run the tests.
    - _Requirements: 2.7, 2.16_
  - [x] 11.24 Maker-fix line in the new `tests/test_site_maker.py`, as in the design's "Maker-fix line" test: one `p.maker-fix-line` in the technical Fold after the driver credit and before the commit link, MAKER_FIX_LABEL in `span.maker-fix-label`, the reason read back from `span.maker-fix`; no line for a model with `null`; the model in the brand Fold of its corrected manufacturer. MAKER_FIX_LABEL as a literal string equals its constant. Run the tests.
    - _Requirements: 2.6, 3.19, 3.26, 6.7_
  - [x] 11.25 Data_File format 2 in `tests/test_site_datafile.py`: `format` 1 stops naming `format`; a missing, empty or non-text `maker_fix_reason` and a missing or non-boolean `excluded[].printer` each stop naming the field path, with the exact reason text. Extend the Property 10 generator of 2.3 with these fields. Run the tests.
    - **Property 10: Data_File checks name the field**
    - **Validates: Requirements 1.3, 1.14**
  - [x] 11.26 Font sizes in `tests/test_site_style.py`: the set of `font-size` values in `STYLESHEET` is exactly `26px`, `21px`, `17px` and `15px`, and the only `font:` shorthand is `font: inherit`. Run the tests.
    - _Requirements: design "Look", "Font sizes"_
  - [x] 11.27 External links in the new `tests/test_site_links.py`, as in the design's "External links" test: over a site generated by `main` with local copies, and one generated with a Release_Base and `--repository`, every `<a>` whose `href` starts with `https://` has `target="_blank"` and `rel="noopener noreferrer"`, and every `<a>` with a relative `href` has neither; `check_page` stops, with its exact reason, on an `https://` link without `target`, one without `rel`, and a site link with `target`. Run the tests.
    - _Requirements: 4.13, 6.7_

- [x] 12. Checkpoint and second look
  - [x] 12.1 Run `.venv/bin/python -m unittest` and show the output, then regenerate the local site as in 10.9. A run of several tasks ends here.
    - _Requirements: 5.1, 6.6_
  - [x] 12.2 Only when the human starts it: she looks at the site again as in 10.4.

- [x] 13. The real check on paper (agent procedure with the human)
  - Never part of a run of several tasks. The human starts it, and each sub-task and each step in it is done one at a time, after her answer to the step before.
  - Binding: Requirement 7, "The real check" in `product.md`, and "The real check (agent procedure)" in design.md.
  - Every command is shown in full first. The human runs anything with `sudo`, the install, `pkgutil --forget`, `rm`, every queue change and `lp`, in her own terminal or in Finder. The agent runs only read commands (`lpstat`, `lpinfo -l -m`, `shasum -a 256`, `ls -l`, `xattr -l`, `grep cupsFilter /etc/cups/ppd/<queue>.ppd`, `ipptool` with `get-job-attributes.test` on `ipp://localhost/jobs/<n>`, `python3 -m fakeprinter.capture`), each after a yes for that command. Nothing is sent to the printer without asking first.
  - [x] 13.1 Before the build: the agent checks that `product.md` holds the licence of our own code (MIT) and the final identifier prefix `io.github.miraia-studio.resurrect`. If either is missing, it reminds the human and stops. It does not build with the placeholder prefix. The repository name is not needed for this build.
  - [x] 13.2 The agent shows the build command with `--identifier-prefix io.github.miraia-studio.resurrect` and a new `--out`. The human runs it and answers the fetch question herself. The agent then runs the Generator on that Data_File into `build/site` and shows the output. This Data_File and Package are the ones that are published, with no rebuild in between.
    - _Requirements: 7.4_
  - [x] 13.3 The agent shows `lpstat -p -v` and runs it after a yes. The human names and removes any queue she wants removed, and removes the earlier test package with commands the agent shows. The agent writes down the human's words about what was removed, for `removed_before`. The agent removes or changes no queue.
    - _Requirements: 7.2, 7.3, 7.7_
  - [x] 13.4 The human downloads the Package from the local site. The agent runs `shasum -a 256` on the downloaded file after a yes and compares it with `package.sha256`. If they differ, the check stops and no Print_Report is written.
    - _Requirements: 7.4_
  - [x] 13.5 The human opens the Package and adds the printer. For each "Open Anyway" and "Use" window, the agent asks her to compare each button and menu name with INSTALL_STEPS on the Model_Page and notes every difference. The agent asks whether macOS filled "Use" by itself or she chose it.
    - _Requirements: 7.5, 7.6_
  - [x] 13.6 The human looks at the printer and says it is ready; otherwise no page is sent. Optional, when the printer stays on the network: two status queries with `python3 -m fakeprinter.capture`, output in a temporary folder, without `--yes` unless the human says so, both saying ready, the second giving the page counter before. The agent asks before any page is sent, and the human sends it. The agent runs `lpstat -o` after a yes until the job has left the queue, then, if the counter before was read, one more query for the counter, within about three minutes. The agent reads the `*cupsFilter` lines of the queue's settings file and runs `lpstat -W completed -o` for the printer's queues, each after a yes.
    - _Requirements: 7.1, 7.8, 7.9_
  - [x] 13.7 The human says what is on the paper. With the completed job of 13.6 and her answer, the agent shows the exact Print_Report text it will write and each part it leaves out as Private_Text, then writes it to `recipes/brlaser/reports.json` after her yes. `not_checked` names each optional step not done and why. Without both, it writes nothing and says in plain words that the check is not done. A Vendor_Note is written only from her words, with the date she gives.
    - _Requirements: 7.5, 7.9, 7.15, 7.16_
  - [x] 13.8 The human follows the removal steps of the Model_Page. The agent runs `ls -l` on each installed path after a yes. If every path is gone, it shows and then writes one Removal_Report from her words. Otherwise it writes none and names the paths that remain. If a step needs Terminal, the agent tells her and changes the step only with wording she agrees to.
    - _Requirements: 7.10 to 7.14, 7.16_
  - [x] 13.9 The agent changes the constants in `texts.py` to the names and wording the human gave, runs `.venv/bin/python -m unittest` and shows the output, and regenerates the site. The Package is not rebuilt.
    - _Requirements: 7.6, 7.10, 7.14_
  - [x] 13.10 The screenshots. The human takes screenshots of the "Open Anyway" and "Add Printer" windows during the check. With the human, the agent decides where the image files live in the site and how an install step names its image, and changes `structure.md` to say so, with the human's approval. The agent adds each `<img>` with a non-empty `alt` and a site-relative `src` that names a file the site contains (Requirement 4.11), reruns the suite and regenerates the site. No image is added until the files and the naming are decided here.
    - _Requirements: 3.10, 4.11, 7.6_

- [x] 14. LICENSE, README and checkpoint
  - Never part of a run of several tasks. The human starts it; the agent shows each file before it writes it.
  - [x] 14.1 Write `LICENSE` in the repository root: the MIT licence text, `Copyright (c) 2026 marie0901`. It covers our own code only; the drivers keep their own licences.
  - [x] 14.2 Update the README: replace "The licence of our own code is not chosen yet" with the MIT licence and a pointer to `LICENSE`; add a section on the website generator, `python3 -m resurrect.site` with its options (including `--repository`), the one script `search.js` for the model search on the home page, and viewing the site with `python3 -m http.server -d build/site`. Ensure the README documents building an installer from a recipe yourself, so that the Build_Page `build-it-yourself.html` can point to it; the builder's `check` and `build` sections already cover this, so add only what is missing. No other README change.
  - [x] 14.3 Run `.venv/bin/python -m unittest` and show the output. Ensure all tests pass, ask the user if questions arise.

- [x] 15. Publishing (agent procedure, only after the human says to publish)
  - Never part of a run of several tasks. Each sub-task and each command is done one at a time, after her answer to the step before. The repository is `miraia-studio/macos-print-again` (product.md); the Repository_URL is `https://github.com/miraia-studio/macos-print-again`. Before 15.1 the agent reminds the human of "Owners" in design.md: the owner, the organisation `miraia-studio`, differs from the licence holder `marie0901`.
  - Binding: Requirement 8, the website section of `tech.md`, and "Publishing (agent procedure)" in design.md.
  - Nothing in this task starts until the human says to publish. Every `git push`, `gh` and Pages command is shown in full and run only after a yes for that command. A "no" stops publishing, and the agent lists the steps not done. A failed command stops publishing, and the agent shows the error and says which steps were done.
  - [x] 15.1 Read-only checks, in the design's order: the SHA-256 of the latest Print_Report against `package.sha256` (or the human names a driver to publish without a print); a clean working tree with every Reports_File committed (committing needs the human's word); the Generator with the final `--release-base` and `--repository https://github.com/miraia-studio/macos-print-again` into a new empty folder; `gh release view <Release_Tag>` for each Release_Tag; every author and committer email in `git log --all` and `git config user.email` equal to the GitHub noreply address the human names, else stop and show the commits that differ.
    - _Requirements: 8.1, 8.4 to 8.10, 8.22, 9.2, 9.4_
  - [x] 15.2 GitHub commands, only after all checks pass: `git push` of the main branch; per Release_Tag, create, skip, stop or upload only the missing file as in the design, never `--clobber` and never `gh release delete`; replace the whole `gh-pages` content with the folder from 15.1 in one new commit and push without force; set the Pages source the first time.
    - _Requirements: 8.2, 8.3, 8.11 to 8.19_
  - [x] 15.3 The agent downloads the Package and the Source_Archive from each Release, runs `shasum -a 256`, and shows each value next to the Data_File value. If any differs, it names the file, does not call publishing done, and changes nothing on GitHub until the human says what to do.
    - _Requirements: 8.20, 8.21_
  - Done on 30 November 2026, as the human reported it. The agent ran the read-only checks of 15.1 except `gh release view`, which needs the repository: the Print_Report SHA-256 equals `package.sha256` (880ec2a5…d1b9), the tree was clean, the Generator wrote `build/publish/site` with the final `--release-base`, and all 38 commits and `git config user.email` had the noreply address. The human then ran the commands of 15.2 herself, in one reviewed script, in the order shown: the repository made with `gh repo create`, `git push` of main, `gh release create brlaser-6.2.8` with the two files, the `gh-pages` commit through `git worktree` and its push without force. The Pages call answered HTTP 409 "GitHub Pages is already enabled": GitHub had turned Pages on when `gh-pages` arrived. For 15.3 the human downloaded both files from the links on the live model page; their SHA-256 values match the Data_File (880ec2a5…d1b9 and 14ee4fd2…8a5d). She reports the live pages identical to `build/publish/site`, Pages built from `gh-pages`, folder `/`, the tag `brlaser-6.2.8` at commit c29637a, and the noreply address on every commit of main and gh-pages. Site: https://miraia-studio.github.io/macos-print-again/
  - Replaced on 1 December 2026, as the human reported it: the published brlaser 6.2.8 (880ec2a5…d1b9) and splix 2.0.2 (c1afa29b…1049) packages recorded the builder's account name, group staff and uid 501 in their xar table of contents, which productbuild writes and no check of the expanded package saw. The human removed both files from their releases. The builder now joins the package again without owner fields and checks the table (installer-builder Requirement 5.13). The new files, built with `--same-files-as` the first ones, are brlaser 89763c9d…9173 and splix a4b47305…d24a; the builder, an independent check and the agent each found every installed file the same in path, mode and bytes, and the source archives unchanged. The human installed the new brlaser package with Installer on 1 December 2026; it installed normally and the installed filter has the same SHA-256 as the one in the package. Her print report on the first file counts for the new one (website Requirement 1.16).
  - Published on 1 December 2026, as the human reported it, with main at cce9e09: the brlaser-6.2.8 and splix-2.0.2 releases hold the new package files and notes, carps-cups-1.0 is a new release on that commit, and the site is updated. The packages downloaded from the live brother-dcp-1610w-series.html, samsung-ml-2010.html and canon-mf3110.html have the SHA-256 values 89763c9d…9173, a4b47305…d24a and c326638e…bff7; their tables of contents have no owner entries, and pkgutil --payload-files works on each. The power link on the build page opens.

- [x] 16. The home page after the approved prototype
  - [x] 16.1 In `texts.py`: the new and changed Fixed_Texts of the requirements, `MIN_MACOS` in `MACOS_SUPPORT`, `FOR_YOU` and `QUIET_FACTS`, `FAMILIAR_ITEMS` without the Rosetta item, and "I" for the maintainer everywhere. Remove `HOME_FREE`, `HOME_PROBLEM`, `SOURCES_HEADING` and the `.free` and `.sources` styles.
    - _Requirements: 2.10, 2.12, 2.20, 4.14, 9.6_
  - [x] 16.2 New `resurrect/site/home.py` with the Home_Page of design.md "Home_Page"; `pages.home_page` points to it. New styles in `style.py` within the colour and font-size rules. New `SEARCH_SCRIPT` as in "Search script".
    - _Requirements: 2.6 to 2.8, 2.10 to 2.13, 2.17 to 2.19, 4.3_
  - [x] 16.3 Tests in a new `tests/test_site_home.py` for the points of "Testing Strategy" on the Home_Page, the "I" voice and the script strings; replace the old Home_Page tests in the other test modules. Run the whole suite.
    - _Requirements: 2.6 to 2.8, 2.10 to 2.13, 2.17 to 2.20, 4.3, 4.14, 6.7_
  - [x] 16.4 Regenerate `build/site` and `build/publish/site` from `build/dist/brlaser-6.2.8-release/data.json`, the second with the Release_Base and Repository_URL of task 15. Show both runs. Commit; do not push.
    - _Requirements: 2.9_

## Notes

- Property tests are required; each one checks a property of design.md.
- A run of several tasks ends after 10.11. A later run, started after 10.4 is done, ends after 12.1. Tasks 10.4, 12.2, 13, 14 and 15 need the human and are done one step at a time: the agent shows each command or file and waits for her answer. Task 10.9 waits for the human's development build.
- The dependency graph below lists only the tasks a run may do. Tasks 1 to 9 are done. Waves 12 to 20 are the run that ends after 10.11. Waves 21 to 27 start only after 10.4 is done. Tasks that share a test file are in different waves. Tasks 10.9, 10.4, 12.2 and 13 to 15 are not in the graph and go in the order of this file.
- `fakeprinter/` and its spec do not change. The power and the splix recipe are not part of this spec.

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1"] },
    { "id": 1, "tasks": ["1.2", "2.1", "4.1"] },
    { "id": 2, "tasks": ["2.2", "3.1", "3.2", "4.2", "5.1"] },
    { "id": 3, "tasks": ["2.3", "3.3", "4.3", "5.2", "6.1"] },
    { "id": 4, "tasks": ["3.4", "3.5", "6.2", "7.1", "8.1"] },
    { "id": 5, "tasks": ["6.3", "7.2", "8.2"] },
    { "id": 6, "tasks": ["6.4", "7.3", "9.1"] },
    { "id": 7, "tasks": ["6.5", "7.4", "9.2"] },
    { "id": 8, "tasks": ["9.3"] },
    { "id": 9, "tasks": ["9.4"] },
    { "id": 10, "tasks": ["9.5"] },
    { "id": 11, "tasks": ["9.6"] },
    { "id": 12, "tasks": ["10.1"] },
    { "id": 13, "tasks": ["10.2"] },
    { "id": 14, "tasks": ["10.3"] },
    { "id": 15, "tasks": ["10.5"] },
    { "id": 16, "tasks": ["10.6"] },
    { "id": 17, "tasks": ["10.7"] },
    { "id": 18, "tasks": ["10.8"] },
    { "id": 19, "tasks": ["10.10"] },
    { "id": 20, "tasks": ["10.11"] },
    { "id": 21, "tasks": ["11.1", "11.2", "11.4", "11.7", "11.15", "11.16", "11.17", "11.18", "11.19", "11.20", "11.23", "11.24", "11.25", "11.27"] },
    { "id": 22, "tasks": ["11.3", "11.5", "11.9", "11.10", "11.21", "11.22", "11.26"] },
    { "id": 23, "tasks": ["11.6", "11.12", "11.14"] },
    { "id": 24, "tasks": ["11.8"] },
    { "id": 25, "tasks": ["11.11"] },
    { "id": 26, "tasks": ["11.13"] },
    { "id": 27, "tasks": ["12.1"] }
  ]
}
```
