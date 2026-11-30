# Implementation Plan: installer-builder

## Overview

The work follows the module list in design.md, pure code first. `recipe.py` and `ppd.py` need no external commands. The synthetic driver comes before the first task that needs real tools. `source.py`, `compile.py`, `package.py` and `pkgcheck.py` each wrap one group of commands. `__main__.py` joins them last. Tasks 11, 12.3 and 13.6 are the only ones that may fetch real driver source, and the human runs them.

Rules for every task:
- Every new module and test module starts with `from __future__ import annotations`. Forms such as `str | None` appear only in annotations. No `match` statements. Python 3.9.
- `resurrect/` uses the standard library only. `hypothesis` is imported only in `tests/`.
- Each file in `resurrect/builder/` stays under 500 lines. A task that would pass that limit splits the module and says so.
- Tests need no printer, no network, no `sudo`. A test that needs a tool (`git`, `clang`, `ppdc`, `cupstestppd`, `pkgbuild`, `productbuild`, `pkgutil`, `lsbom`, `installer`) is skipped with the tool named when it is missing.
- Synthetic inputs live under `tests/` and say "synthetic" in their names or content.
- No task runs `sudo`, installs a package, changes a print queue, or sends anything to a printer.
- No task fetches anything from the network. Only the human's runs in tasks 11, 12.3 and 13.6 may, after the human answers the builder's question.
- No commit, push or publishing unless the human says so.
- No task creates documentation, status or summary files. Only task 10 changes the README.
- Every task ends with a test run: `.venv/bin/python -m unittest -v` for the new test module, then the whole suite. The commands and their output are shown in the chat. A task is not complete while any test fails or was not run.

## Tasks

- [x] 1. Package skeleton and the command wrapper
  - [x] 1.1 Create `resurrect/builder/__init__.py` with `__version__ = "1"`, and `resurrect/builder/errors.py` with `Stop(step, message)` and `run(args, step, timeout)` as in design.md: prints `$ ` and `shlex.join(args)`, calls `resurrect.system.run`, raises `Stop` with the command, exit status and last 20 lines of stderr on a non-zero status or a `CommandError`.
    - _Requirements: 3.1, 7.4_
  - [x] 1.2 Tests in `tests/test_builder_errors.py`: the printed command line, the `Stop` text for a non-zero status and for a missing program, with a fake `system.run`. Add the module-name test (every file in `resurrect/builder/` except `__init__.py` and `__main__.py`), which covers every later module too.
    - _Requirements: 7.4, 7.5_
  - [x] 1.3 Run the tests.

- [x] 2. The Recipe and `check`
  - [x] 2.1 Implement `load(recipe_dir)` in `resurrect/builder/recipe.py`: returns a `Recipe` dataclass or raises `Stop("recipe", ...)` with the file and field named. Every rule in the design's field table, unknown and missing fields, `..` and absolute paths, placeholders, the install base rule, the package version rule. It reads each `hand_written` file as bytes; a missing, non-regular or unreadable file stops at `recipe` with the path named.
    - _Requirements: 1.1 to 1.8_
  - [x] 2.2 Implement `check_text(recipe)` with the exact `check` text from design.md, and the `check` subcommand in `resurrect/builder/__main__.py` (argparse, exit 0, 1 and 2, `--debug`).
    - _Requirements: 1.7, 7.1, 7.2_
  - [x] 2.3 Tests in `tests/test_builder_recipe.py`: one test per rejection with its exact message, including a missing hand-written file; the `check` text for a synthetic recipe with the `files` kind and two rules; exit statuses 0, 1, 2. Property test with hypothesis: random JSON objects either load or raise one `Stop` at `recipe`, never another exception.
    - _Requirements: 1.1 to 1.8, 7.1, 7.5_
  - [x] 2.4 Write `recipes/brlaser/recipe.json` as in design.md, with `licence.spdx` `GPL-2.0` from `tech.md`. It is confirmed from the source in task 11, after the human's fetch. No source is read from the web in this task.
  - [x] 2.5 Write `recipes/brlaser/ppd/Brother-DCP-1610W-series.ppd` from the facts in the installer lessons file only: Letter and A4, the two `*ImageableArea` values, 300 and 600 dpi with 600 as default, one bit, not a colour device, `*cupsFilter: "application/vnd.cups-raster 0 rastertobrlaser"`, the identity lines, `*Manufacturer: "Brother"` and a `*NickName` line. Add the other keywords `cupstestppd` requires; their values are ours, and none of them claims a fact about the printer that the lessons file does not hold. Do not copy any file from the human's Mac. Run `cupstestppd -W filters` on it and show the output. Whether the file is right is shown only by the real check on paper.
    - _Requirements: 1.9_
  - [x] 2.6 Test that `check recipes/brlaser` exits 0, that the hand-written file carries the identity lines from the lessons file, and, with `cupstestppd` present, that `cupstestppd -W filters` passes on it. Run the tests.
    - _Requirements: 1.9_

- [x] 3. Settings files, pure part
  - [x] 3.1 In `resurrect/builder/ppd.py`, reading: split into lines with endings kept, the keywords and `*cupsFilter`/`*cupsFilter2` programs, every `cupsCompression` value, the stop for missing `*ModelName`, `*Manufacturer` or `*NickName`, the stop for a rewritten line that is not one complete line.
    - _Requirements: 4.2, 4.6_
  - [x] 3.2 Deciding: the Exclude_Rules for Generated_Files only, in Recipe order, then the stop for a kept file with no filter line or another program, then the no-file-kept stop.
    - _Requirements: 4.3, 4.4, 4.11_
  - [x] 3.3 Writing: the rewrite of `*cupsFilter`, `*cupsFilter2` and `*NickName`, the file name, the duplicate-name stop, gzip with a fixed time.
    - _Requirements: 4.5, 4.7, 4.8, 4.9_
  - [x] 3.4 Example tests in `tests/test_builder_ppd.py` on synthetic files: brlaser-like and splix-like filter lines, a file with no filter line (excluded by `filter_not`, stop without a rule), a hand-written file not touched by the rules, `cupsCompression 19` excluded, CRLF line endings kept, the exact stop messages.
    - _Requirements: 4.3, 4.4, 4.6, 4.8, 4.11, 7.5_
  - [x] 3.5 Property tests with hypothesis: lines that are not rewritten come out byte for byte; a NickName or ModelName with spaces and Latin-1 characters survives; the manufacturer is never doubled; file names contain only `[A-Za-z0-9-]`; gzip of the same input gives the same bytes. Run the tests.
    - _Requirements: 4.5, 4.6, 4.7, 4.9_

- [x] 4. The synthetic driver for tests
  - [x] 4.1 Create `tests/synthetic_driver/`:
    - `synthetic-filter.c`: a CUPS-style filter that copies standard input to standard output and uses only the C library, so it links only against `/usr/lib/`;
    - `synthetic.drv`: a `ppdc` source with two models, `SyntheticModel One` and `SyntheticModel Two`, `Manufacturer "Synthetic"`, and `Filter application/vnd.cups-raster 0 synthetic-filter`;
    - `COPYING-synthetic`: one line saying it is a synthetic licence file for tests;
    - `build-steps.json`: the build steps a test Recipe uses (`clang -arch arm64 -arch x86_64 -mmacosx-version-min=11.0 -o {work}/synthetic-filter {src}/synthetic-filter.c`).
  - [x] 4.2 Create `tests/synthetic_git.py` with `make_repository(tmp)`, which copies `tests/synthetic_driver/` into a new folder, runs `git init`, `git add` and `git -c user.name=synthetic -c user.email=synthetic@invalid commit` through `resurrect.system.run`, and returns the `file://` URL and the commit. And `synthetic_recipe(url, commit, ...)`, which builds a `Recipe` object directly.
  - [x] 4.3 Tests in `tests/test_synthetic_driver.py`: the repository is made, the commit is 40 hexadecimal characters, `clang` builds the filter from the files. Skipped without `git` or `clang`. Run the tests.

- [x] 5. Fetch and Source_Archive
  - [x] 5.1 Implement `resurrect/builder/source.py` as in design.md: default Cache looked up at call time, origin check, commit check, the question with the answer rules (only `y` or `yes` is yes; empty, other, and end of input are no) and the `--yes` line, `git fetch`, `git archive` gzipped with a fixed time, safe unpack, licence file check.
    - _Requirements: 2.1 to 2.10_
  - [x] 5.2 Tests in `tests/test_builder_source.py` with a fake `system.run` and a patched `input`: the exact question and messages, the answers `y`, `YES`, `n`, empty and `EOFError`, the origin mismatch with no further command (2.3), commit missing after fetch, unsafe tar members, missing licence file.
    - _Requirements: 2.1 to 2.5, 2.10, 7.5_
  - [x] 5.3 Tests with the synthetic repository from task 4: clone with `--no-checkout`, an archive made twice gives the same bytes, the unpacked tree equals the commit, the origin URL is unchanged after a mismatch, and the folder `Library/Caches/resurrect/` under a patched `Path.home()` is unchanged (2.6). Property test with hypothesis on random tar member names for the unpack check. Run the tests.
    - _Requirements: 2.3, 2.6 to 2.9_

- [x] 6. Build steps and Filter checks
  - [x] 6.1 Implement `resurrect/builder/compile.py`: placeholders, build steps in order, missing Filter, `lipo -archs`, `otool -arch <a> -L` and `otool -arch <a> -l` for both architectures.
    - _Requirements: 3.1 to 3.6_
  - [x] 6.2 Tests in `tests/test_builder_compile.py` with recorded outputs: the recorded steps are the Recipe steps in order with placeholders replaced (3.1); one architecture only; a library under `/opt/`; a disallowed library only in the `x86_64` half; `minos 12.0` in one half; no `LC_BUILD_VERSION`; exact messages.
    - _Requirements: 3.1 to 3.6, 7.5_
  - [x] 6.3 Integration test: build the synthetic filter with its steps and run the checks with the real `system.run`. Run the tests.
    - _Requirements: 3.4 to 3.6_

- [x] 7. Settings files, command part
  - [x] 7.1 Add to `ppd.py`: the `ppdc` kind (`ppdc -d <work>/ppdc-out <work>/<drv>`), the `files` kind, and `cupstestppd -W filters` on each gzipped file.
    - _Requirements: 4.1, 4.10_
  - [x] 7.2 Tests: fake output for a failing `cupstestppd`; an integration test running real `ppdc` and `cupstestppd` on `synthetic.drv`. Run the tests.
    - _Requirements: 4.10, 7.5_

- [x] 8. Making the Package
  - [x] 8.1 Implement `resurrect/builder/package.py` without the minimum macOS element: staging with modes, `SOURCE.txt` in the layout of design.md, `pkginfo.xml`, `pkgbuild` per component with the version, `productbuild --synthesize`, `productbuild --distribution`, the Package file name.
    - _Requirements: 5.2, 5.4 to 5.6_
  - [x] 8.2 Tests in `tests/test_builder_package.py`: the staged files and modes, the `SOURCE.txt` text, the `pkgbuild` and `productbuild` argument lists. Integration test with the synthetic driver: the installed Filter name carries the version (5.5); the file name, each component `PackageInfo` and the `Distribution` carry the version (5.4). If the version is missing from the `Distribution`, find out whether `productbuild` needs `--version`, fix it, and record what was found in `lessons-installer-package.md`. Run the tests.
    - _Requirements: 5.4, 5.5, 7.5_
  - [x] 8.3 Find where the minimum macOS element must sit, with the code from 8.1 and a synthetic package. Build it twice with `min="99.0"`: once with `allowed-os-versions` inside `<volume-check script="true">`, once directly under `installer-gui-script`. Run `installer -volinfo -pkg <file>` on each, without `sudo`, and show the output. The placement that removes the current volume from the list is the one that works. Record the commands and the result in `lessons-installer-package.md` as observed.
    - If neither placement works, or `installer -volinfo` cannot run without `sudo`, do not try anything that installs. Leave the element out as design.md describes, remove Requirement 5.7 and the minimum part of 5.8, and tell the human. Then skip 8.4.
    - _Requirements: 5.7_
  - [x] 8.4 Add the element in the placement found in 8.3. Tests: the edited distribution file; with `installer` present, `min="13.0"` lists the current volume and `min="99.0"` does not. Run the tests.
    - _Requirements: 5.7, 7.5_

- [x] 9. Checking the Package
  - [x] 9.1 Implement `resurrect/builder/pkgcheck.py` as in design.md: expand, component scripts, `PackageInfo` attributes, every distribution check (the minimum only if 8.4 was done), `lsbom` owners and modes, the payload set, the `._` line.
    - _Requirements: 5.8 to 5.12_
  - [x] 9.2 Tests in `tests/test_builder_pkgcheck.py` with synthetic expanded folders and fake `lsbom` output: a `Scripts` entry, a `<scripts>` element, each distribution case (a `script` element, a `type="script"` search, `allow-external-scripts="true"`, `selected="choices.x.selected"`, `arm64` missing, and the minimum missing if 8.4 was done), a wrong owner, a wrong mode, a missing and an extra path, `._` entries giving the line and no stop (5.12). Run the tests.
    - _Requirements: 5.8 to 5.12, 7.5_

- [x] 10. The build command and the Data_File
  - [x] 10.1 Implement `resurrect/builder/data.py`: the Data_File as in design.md, SHA-256 and sizes, `development_build`, the summary text.
    - _Requirements: 6.6, 6.7, 6.9, 6.10_
  - [x] 10.2 Implement `build_recipe(recipe, options)` in `__main__.py`: the order of work in design.md, calling the modules from tasks 3 to 9.
    - _Requirements: 6.1, 6.8_
  - [x] 10.3 Implement the `build` subcommand around it: root check, `--identifier-prefix` as an argparse type, `--out` default and exists check, work folder, temporary output folder and rename, removal and keeping on stop and success, `--keep-work`, Ctrl-C, the development-build line.
    - _Requirements: 5.1, 5.3, 6.2 to 6.5, 6.11, 7.1 to 7.3_
  - [x] 10.4 Tests in `tests/test_builder_main.py` with fake commands: root (5.1), bad prefix exit 2, `--out` exists, a stop halfway leaves no `--out` and keeps the work folder, the work folder removed after success and kept with `--keep-work` (6.5), Ctrl-C (7.3), `development_build` true and false, the exact summary and development-build texts, `main(["build", ...])` on a `file://` recipe stops at `recipe`.
    - _Requirements: 5.1, 5.3, 6.2 to 6.7, 6.10, 6.11, 7.1 to 7.3, 7.5_
  - [x] 10.5 End-to-end test with the synthetic driver and the real tools: `--out` holds exactly the three files, `data.json` paths equal the `lsbom` payload, SHA-256 values match the files. Property test with hypothesis: the Data_File written and read back is equal. Run the whole suite.
    - _Requirements: 6.1, 6.3, 6.6, 6.8, 6.9_
  - [x] 10.6 Add to the README the credit for brlaser (Peter De Wachter, licence as in the Recipe), how to run `check` and `build`, and that the licence of our own code is not chosen yet.

- [x] 11. The first real build (the human runs it)
  - [x] 11.1 The agent shows the human the command and what it will do, and runs nothing itself. The human runs it in her own terminal, from the repository folder:
    ```
    /usr/bin/python3 -m resurrect.builder build recipes/brlaser --keep-work
    ```
    The builder prints `Fetch https://github.com/pdewacht/brlaser.git into <home>/Library/Caches/resurrect-builder/brlaser? [y/N] ` and the human answers it herself. No `--yes`. With no answer (end of input) or any answer other than `y` or `yes`, it fetches nothing and exits 1.
  - [x] 11.2 What the human should see, from the lessons file and the design (the counts are expectations, not results):
    - the cmake, make, `lipo`, `otool`, `ppdc`, `cupstestppd`, `pkgbuild`, `productbuild`, `pkgutil` and `lsbom` commands, each printed before it runs;
    - in the summary, 35 models: the 34 that `ppdc` makes from `brlaser.drv`, among them "DCP-1600 series", and the hand-written "Brother DCP-1610W series", shown as "Brother DCP-1610W series (Resurrect)";
    - `Left out (0):`, because the brlaser Recipe has no exclusion rules;
    - the filter `/usr/libexec/cups/filter/rastertobrlaser-resurrect-6` in the installed files;
    - possibly the `._` line;
    - the development-build line, and `"development_build": true` in `build/dist/brlaser-6/data.json`.
    The human pastes the output into the chat. If any count or name differs, the agent reports the difference and does not change the expectation to match.
  - [x] 11.3 Confirm the licence: in the kept work folder, read the licence statements in the brlaser source files and show them. If they say something other than `GPL-2.0` (for example "or later"), change `licence.spdx` and the README credit, and tell the human that the next development build carries the corrected value. That build needs another `--out`, or the human removes `build/dist/brlaser-6` herself. Do not install the package. If a check failed, report it; do not change a check to make it pass.

- [x] 12. Switch brlaser to the Owl-Maintain fork
  - [x] 12.1 Add the Exclude_Rule kind `model_name_in` to `recipe.py` and `ppd.py`, with tests in `tests/test_builder_recipe.py` and `tests/test_builder_ppd.py`.
    - _Requirements: 1.2, 1.7, 4.3_
  - [x] 12.2 Change `recipes/brlaser/recipe.json` to the fork at `edf2770c4573973d5b90ce57ec407e675348c196`, package version `6.2.8`, no Hand_Written_File, and rules for the two test entries and the two models under the wrong maker name. Update `tests/test_recipe_brlaser.py`, the credits and the lessons files.
    - _Requirements: 1.9_
  - [x] 12.3 The human builds from the fork herself. The Cache still holds a clone with the pdewacht origin, which stops the build (Requirement 2.3); the human moves it aside or gives another `--cache`.

- [x] 13. Maker_Fixes, the `printer` flag and Data_File format 2
  - [x] 13.1 In `recipe.py`: the optional `maker_fixes` list and the required `printer` flag on every Exclude_Rule, with the rules and stop texts of design.md ("Recipe format"), and the `check` text with the `printer` flags and the Maker_Fixes. `recipe.py` is at 427 lines; if it would pass 500, split it and say so. Update the existing tests in `tests/test_builder_recipe.py` and the synthetic recipes these changes break. Tests: each new stop with its exact text, and the `check` text with a Maker_Fix and both `printer` values. Run the tests.
    - _Requirements: 1.2, 1.7, 1.10, 1.11, 7.5_
  - [x] 13.2 In `ppd.py`: the Maker_Fix check (step 3 of "Settings files") and the `*Manufacturer`, `*ModelName` and `*ShortNickName` rewrite (step 5), with the `printer` flag kept on each `Excluded` entry. Example tests in `tests/test_builder_ppd.py` as in design.md "Maker_Fix examples". Run the tests.
    - _Requirements: 4.3, 4.6, 4.12, 4.13, 7.5_
  - [x] 13.3 Property test in `tests/test_builder_ppd.py`: for any Maker_Fix, the rewritten settings file differs from the original only in the `*Manufacturer`, `*ModelName`, `*ShortNickName`, `*NickName` and `*cupsFilter`/`*cupsFilter2` lines, as in design.md "Maker_Fix property". Run the tests.
    - _Requirements: 4.6, 4.12_
  - [x] 13.4 In `data.py`: `format` 2, `maker_fix_reason` and `excluded[].printer`. In `package.py`: the "Maker names changed" block of `SOURCE.txt`. Update the existing tests in `tests/test_builder_main.py`, `tests/test_builder_package.py` and the other test modules these changes break. Tests as in design.md "Data_File format 2". Run the whole suite.
    - _Requirements: 5.6, 6.6, 6.12_
  - [x] 13.5 Change `recipes/brlaser/recipe.json` as planned in design.md: remove the `model_name_in` rule for "Brother DocuPrint P265 dw" and "Brother LJ2650DN"; give the Test Driver rule `"printer": false`; add the two `maker_fixes` entries for `fxp265d.ppd` (Fuji Xerox) and `lnj2650d.ppd` (Lenovo), each with the reason "The driver lists this printer under Brother. Its own name and maker are in the driver's NickName and device ID." Update `tests/test_recipe_brlaser.py`. Show `/usr/bin/python3 -m resurrect.builder check recipes/brlaser` and its output. Run the whole suite.
    - _Requirements: 1.9_
  - [x] 13.6 The development build (the human runs it). The agent shows the command and what it will do, and runs nothing itself:
    ```
    /usr/bin/python3 -m resurrect.builder build recipes/brlaser --out build/dist/brlaser-6.2.8-format2 --keep-work
    ```
    A new `--out` is needed because `build/dist/brlaser-6.2.8` exists. The pinned commit is already in the Cache, so the builder may not ask the fetch question. If it asks, the human answers it herself; no `--yes`. The human pastes the output. Expected, from design.md (not results): "Left out (2):" with the two test entries; "Fuji Xerox DocuPrint P265 dw  ->  Fuji Xerox DocuPrint P265 dw (Resurrect)" and "Lenovo LJ2650DN  ->  Lenovo LJ2650DN (Resurrect)" among the models; the development-build line. If anything differs, the agent reports the difference and does not change the expectation to match.
  - [x] 13.7 Read-only checks after 13.6, each shown before it runs: `check recipes/brlaser`; in `build/dist/brlaser-6.2.8-format2/data.json`, `format`, the two models' entries and the `excluded` list; in the kept work folder, the two staged files `stage/ppds/Resurrect-brlaser-DocuPrint-P265-dw.ppd.gz` and `stage/ppds/Resurrect-brlaser-LJ2650DN.ppd.gz`, read with Python's `gzip` module without writing anything. The agent reports, for each of the two files, the `*Manufacturer`, `*ModelName`, `*ShortNickName`, `*NickName`, `*Product` and `*1284DeviceID` lines as read. The expected `*Product` values, "(DocuPrint P265 dw)" and "(LJ2650DN)", are worked out from the pattern, not seen; report what the files hold. Do not install the package. If a check failed in the build, report it; do not change a check to make it pass.
    - _Requirements: 4.12, 6.12_

- [x] 14. A Filter without paths from the build machine
  - [x] 14.1 In `recipes/brlaser/recipe.json`, add `-DCMAKE_BUILD_TYPE=Release` and `-DCMAKE_CXX_FLAGS_RELEASE=-O2` to the cmake step, as in design.md. Do not strip the Filter afterwards.
    - _Requirements: 3.7_
  - [x] 14.2 In `compile.py`, add the work folder check as the last Filter check, with the tests listed for Requirement 3.7 in design.md. Run the whole suite.
    - _Requirements: 3.7_
- [x] 15. Several `.drv` files for `ppdc`
  - [x] 15.1 In `recipe.py`, accept `ppds.drv` as a path or a non-empty list of paths with no entry twice, kept as a list in `PpdSource.drv`, with the stop texts of design.md. Move `check_text` and its helpers into `resurrect/builder/checktext.py`, so that `recipe.py` stays under 500 lines, and give the list form its `check` line. Tests in `tests/test_builder_recipe.py`, including a property test over lists of paths. Run the tests.
    - _Requirements: 1.2, 1.4, 4.14_
  - [x] 15.2 In `ppdfiles.py`, run `ppdc` once per entry as in design.md, and stop on a file name made by two entries. Tests with the fake `ppdc` and, when `ppdc` is installed, the real one on two synthetic `.drv` files. Run the whole suite, then `python3 -m resurrect.power_copy`.
    - _Requirements: 4.1, 4.14_

## Notes
- Decided by the human: from the next package version on, the Data_File holds the minimum macOS version of the Package, so the website reads it from there instead of its `MIN_MACOS` constant. This needs a Data_File format change in design.md first.

- The build that goes to the real check is not part of this spec. Its identifier prefix and the licence are decided in `product.md`.
- `fakeprinter/` and its spec do not change.

## Task Dependency Graph

Tasks 1 to 12 are done. Tasks 13.6 and 13.7 need the human and are not in the graph; they go in the order of this file, after 13.5.

```json
{
  "waves": [
    { "id": 0, "tasks": ["13.1"] },
    { "id": 1, "tasks": ["13.2"] },
    { "id": 2, "tasks": ["13.3"] },
    { "id": 3, "tasks": ["13.4"] },
    { "id": 4, "tasks": ["13.5"] }
  ]
}
```
