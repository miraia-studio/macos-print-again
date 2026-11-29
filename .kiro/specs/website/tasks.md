# Implementation Plan: website

## Overview

The code tasks follow the module list in design.md. Each task adds one module and its tests: the Data_File, then the Reports_File and the privacy check, the fixed texts, slugs, pages, page checks, the output folder, and the command line last. Task 11 generates the local site from the real brlaser build. Tasks 12 and 14 are agent procedures with the human, not code: the real check on paper and publishing. Task 13 adds the LICENSE file and the README section.

Where a run stops:
- A run of all tasks, or of several tasks in one go, ends after task 11.1 and goes no further. The agent then reports and waits.
- Tasks 11.2, 12, 13 and 14 are never part of such a run. The human starts each of them herself, and the agent does them one step at a time with her: it shows the step, waits for her answer, and only then goes on to the next step.

Rules for every task:
- Every new module and test module starts with `from __future__ import annotations`. Forms such as `str | None` appear only in annotations. No `match` statements. Python 3.9.
- `resurrect/site/` uses the standard library only and runs no external command. `hypothesis` is imported only in `tests/`.
- Each file in `resurrect/site/` stays under 500 lines. A task that would pass that limit splits the module and says so.
- Tests need no printer, no network, no `sudo`. Synthetic inputs live under `tests/` and say "synthetic" in their names or content.
- Property tests are required, like every other test. They use `@settings(max_examples=100)` or more and carry the comment `# Feature: website, Property <n>: <title>`.
- No task commits, pushes or publishes unless the human says so. No task creates documentation, status or summary files.
- Every code task ends with a test run: `.venv/bin/python -m unittest -v` for the new test module, then the whole suite. The commands and their output are shown in the chat. A task is not complete while any test fails or was not run.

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

- [ ] 10. Checkpoint
  - Run `.venv/bin/python -m unittest` and show the output. Ensure all tests pass, ask the user if questions arise.

- [ ] 11. The local site from the real brlaser build (11.1 is the last task a run of several tasks may do)
  - [x] 11.1 The agent runs `/usr/bin/python3 -m resurrect.site build/dist/brlaser-6.2.8/data.json` from the repository folder and shows the command and its output. That build is a development build, so every page carries "Development build. Do not publish." If `recipes/brlaser/reports.json` does not exist, the "No reports" line is expected. If the Generator stops, the agent reports the stop and does not change a check to make it pass. If `build/site` holds files the Generator did not write, the agent tells the human and removes nothing.
    - _Requirements: 1.4, 5.1, 5.2, 5.6, 6.6_
  - [ ] 11.2 Only when the human starts it, one step at a time. The agent gives the human the command `python3 -m http.server -d build/site` and does not start it. The human runs it in her own terminal, opens the site in a browser, and says what she sees. The agent reports what she said and changes nothing without her word.

- [ ] 12. The real check on paper (agent procedure with the human)
  - Never part of a run of several tasks. The human starts it, and each sub-task and each step in it is done one at a time, after her answer to the step before.
  - Binding: Requirement 7, "The real check" in `product.md`, and "The real check (agent procedure)" in design.md.
  - Every command is shown in full first. The human runs anything with `sudo`, the install, `pkgutil --forget`, `rm`, every queue change and `lp`, in her own terminal or in Finder. The agent runs only read commands (`lpstat`, `lpinfo -l -m`, `shasum -a 256`, `ls -l`, `xattr -l`, `python3 -m fakeprinter.capture`), each after a yes for that command. Nothing is sent to the printer without asking first.
  - [ ] 12.1 Before the build: the agent checks that `product.md` holds the licence of our own code (MIT) and the final identifier prefix `io.github.marie0901.resurrect`. If either is missing, it reminds the human and stops. It does not build with the placeholder prefix. The repository name is not needed for this build.
  - [ ] 12.2 The agent shows the build command with `--identifier-prefix io.github.marie0901.resurrect` and a new `--out`. The human runs it and answers the fetch question herself. The agent then runs the Generator on that Data_File into `build/site` and shows the output. This Data_File and Package are the ones that are published, with no rebuild in between.
    - _Requirements: 7.4_
  - [ ] 12.3 The agent shows `lpstat -p -v` and runs it after a yes. The human names and removes any queue she wants removed, and removes the earlier test package with commands the agent shows. The agent writes down the human's words about what was removed, for `removed_before`. The agent removes or changes no queue.
    - _Requirements: 7.2, 7.3, 7.7_
  - [ ] 12.4 The human downloads the Package from the local site. The agent runs `shasum -a 256` on the downloaded file after a yes and compares it with `package.sha256`. If they differ, the check stops and no Print_Report is written.
    - _Requirements: 7.4_
  - [ ] 12.5 The human opens the Package and adds the printer. For each "Open Anyway" and "Use" window, the agent asks her to compare each button and menu name with the Model_Page and notes every difference. The agent asks whether macOS filled "Use" by itself or she chose it.
    - _Requirements: 7.5, 7.6_
  - [ ] 12.6 Two status queries with `python3 -m fakeprinter.capture`, output in a temporary folder, without `--yes` unless the human says so. Both must say ready; otherwise no page is sent. The second gives the page counter before. The agent asks before any page is sent, and the human runs `lp`. The agent runs `lpstat -o` after a yes until the job has left the queue, then one more query for the counter, within about three minutes.
    - _Requirements: 7.1, 7.8, 7.9_
  - [ ] 12.7 The human says what is on the paper. With a counter rise and her answer, the agent shows the exact Print_Report text it will write and each part it leaves out as Private_Text, then writes it to `recipes/brlaser/reports.json` after her yes. Without both, it writes nothing and says in plain words that the check is not done. A Vendor_Note is written only from her words, with the date she gives.
    - _Requirements: 7.5, 7.9, 7.15, 7.16_
  - [ ] 12.8 The human follows the removal steps of the Model_Page. The agent runs `ls -l` on each installed path after a yes. If every path is gone, it shows and then writes one Removal_Report from her words. Otherwise it writes none and names the paths that remain. If a step needs Terminal, the agent tells her and changes the step only with wording she agrees to.
    - _Requirements: 7.10 to 7.14, 7.16_
  - [ ] 12.9 The agent changes the constants in `texts.py` to the names and wording the human gave, runs `.venv/bin/python -m unittest` and shows the output, and regenerates the site. The Package is not rebuilt.
    - _Requirements: 7.6, 7.10, 7.14_

- [ ] 13. LICENSE, README and checkpoint
  - Never part of a run of several tasks. The human starts it; the agent shows each file before it writes it.
  - [ ] 13.1 Write `LICENSE` in the repository root: the MIT licence text, `Copyright (c) 2026 marie0901`. It covers our own code only; the drivers keep their own licences.
  - [ ] 13.2 Update the README: replace "The licence of our own code is not chosen yet" with the MIT licence and a pointer to `LICENSE`; add a section on the website generator, `python3 -m resurrect.site` with its options, and viewing the site with `python3 -m http.server -d build/site`. No other README change.
  - [ ] 13.3 Run `.venv/bin/python -m unittest` and show the output. Ensure all tests pass, ask the user if questions arise.

- [ ] 14. Publishing (agent procedure, only after the human says to publish)
  - Never part of a run of several tasks. Each sub-task and each command is done one at a time, after her answer to the step before. The repository name must come from the human before 14.1.
  - Binding: Requirement 8, the website section of `tech.md`, and "Publishing (agent procedure)" in design.md.
  - Nothing in this task starts until the human says to publish. Every `git push`, `gh` and Pages command is shown in full and run only after a yes for that command. A "no" stops publishing, and the agent lists the steps not done. A failed command stops publishing, and the agent shows the error and says which steps were done.
  - [ ] 14.1 Read-only checks, in the design's order: the SHA-256 of the latest Print_Report against `package.sha256` (or the human names a driver to publish without a print); a clean working tree with every Reports_File committed (committing needs the human's word); the Generator with the final `--release-base` into a new empty folder; `gh release view <Release_Tag>` for each Release_Tag; every author and committer email in `git log --all` and `git config user.email` equal to the GitHub noreply address the human names, else stop and show the commits that differ.
    - _Requirements: 8.1, 8.4 to 8.10, 8.22_
  - [ ] 14.2 GitHub commands, only after all checks pass: `git push` of the main branch; per Release_Tag, create, skip, stop or upload only the missing file as in the design, never `--clobber` and never `gh release delete`; replace the whole `gh-pages` content with the folder from 14.1 in one new commit and push without force; set the Pages source the first time.
    - _Requirements: 8.2, 8.3, 8.11 to 8.19_
  - [ ] 14.3 The agent downloads the Package and the Source_Archive from each Release, runs `shasum -a 256`, and shows each value next to the Data_File value. If any differs, it names the file, does not call publishing done, and changes nothing on GitHub until the human says what to do.
    - _Requirements: 8.20, 8.21_

## Notes

- Property tests are required; each one checks a property of design.md.
- A run of several tasks ends after 11.1. Tasks 11.2, 12, 13 and 14 need the human and are done one step at a time: the agent shows each command or file and waits for her answer.
- The dependency graph below lists only the tasks a run may do, up to 11.1. The later tasks go in the order of this file.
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
    { "id": 12, "tasks": ["11.1"] }
  ]
}
```
