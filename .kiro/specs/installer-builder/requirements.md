# Requirements Document

## Introduction

The installer-builder takes a Recipe for one open-source printer driver and produces three files: an installer Package for every model the driver lists that the Package can serve, the Source_Archive of the pinned commit, and the Data_File the website reads. The first Recipe is brlaser.

The package rules, the settings-file rules, the cache and the identifier rule are in `.kiro/steering/tech.md`. Observed facts behind them are in `.kiro/steering/lessons-installer-package.md` and `lessons-dcp1610w.md`. This document does not repeat them; it states what the Builder does and what a test checks.

The Builder never uses `sudo`, never installs anything on the machine, and never sends anything to a printer. The real check on paper is part of the website spec.

## Glossary

- **Builder**: the command `python3 -m resurrect.builder`.
- **Recipe**: `recipes/<id>/recipe.json`, with the Recipe_Folder that holds it.
- **Recipe_Folder**: `recipes/<id>/`, holding the Recipe, `ppd/` with Hand_Written_Files, and `reports.json`.
- **Cache**: the folder that holds git clones, default `$HOME/Library/Caches/resurrect-builder`, or the folder given with `--cache`.
- **Source_Archive**: `<id>-<commit>.tar.gz`, made with `git archive` from the pinned commit.
- **Filter**: the CUPS filter program the Recipe builds.
- **Settings_File**: a PPD file. A Generated_File comes from the driver source, by `ppdc` or as a file in the source. A Hand_Written_File comes from `recipes/<id>/ppd/`.
- **Exclude_Rule**: a rule in the Recipe that leaves a Settings_File out of the Package, with a reason and the flag `printer`: `true` when the left-out entry is a real printer, `false` when it is not a printer (for example a test entry).
- **Maker_Fix**: an entry of the Recipe's optional list `maker_fixes`. It names one Generated_File by its source file name and gives the `*Manufacturer` and `*ModelName` values the Builder writes into it, with a reason.
- **Package**: the `.pkg` file the Builder writes.
- **Data_File**: `data.json`, written next to the Package.
- **Placeholder_Identifier**: the identifier prefix `invalid.resurrect`.

## Requirements

### Requirement 1: Check a Recipe

**User Story:** As a maintainer, I want a Recipe checked before any work starts, so that a mistake is reported in one line instead of halfway through a build.

#### Acceptance Criteria

1. WHEN `check <recipe-dir>` is run, THE Builder SHALL load the Recipe and the Hand_Written_Files without running any external command and without network access.
2. IF the Recipe is not valid JSON, has an unknown or missing field, or a field of the wrong type, THEN THE Builder SHALL print one line that names the file and the field, and SHALL exit with status 1.
3. IF the commit is not 40 lowercase hexadecimal characters, THEN THE Builder SHALL reject the Recipe.
4. IF any path in the Recipe is absolute or contains a `..` part, THEN THE Builder SHALL reject the Recipe.
5. IF the Filter install base name does not contain `resurrect`, or equals the file name of the Filter as built, THEN THE Builder SHALL reject the Recipe.
6. IF a build step is not a list of strings, or uses a placeholder other than `{src}`, `{work}` and `{jobs}`, THEN THE Builder SHALL reject the Recipe.
7. WHEN the Recipe is valid, THE Builder SHALL print the id, source URL, commit, licence, Filter install name, each build step, where the Settings_Files come from, each Exclude_Rule with its reason and its `printer` flag, each Maker_Fix with its source file, manufacturer and model name, and each Hand_Written_File, and SHALL exit with status 0.
8. IF the package version in the Recipe is not one or more whole numbers separated by dots (for example `6` or `6.1`), THEN THE Builder SHALL reject the Recipe.
9. THE repository SHALL contain `recipes/brlaser/recipe.json` with the source `https://github.com/Owl-Maintain/brlaser.git` at commit `edf2770c4573973d5b90ce57ec407e675348c196`, package version `6.2.8.1` (the signed package; `6.2.8` was the unsigned one), no Hand_Written_File, one Exclude_Rule with `printer` `false` that leaves out the two test entries, and two Maker_Fixes for the two printers the driver lists under the maker name Brother although another company makes them (`fxp265d.ppd` as Fuji Xerox, `lnj2650d.ppd` as Lenovo; see design.md), and `check recipes/brlaser` SHALL exit with status 0.
10. IF an Exclude_Rule has no `printer` field, or its `printer` is not `true` or `false`, THEN THE Builder SHALL reject the Recipe.
11. IF a Maker_Fix lacks a field, has an unknown field, has a `model_name` that does not start with its `manufacturer` followed by a space, has a `model_name` longer than 31 characters (the PPD limit for `*ShortNickName`), or names the same source file as another Maker_Fix, THEN THE Builder SHALL reject the Recipe and name the Maker_Fix and the field.
12. IF `filter.version` is present and is not whole numbers separated by dots, or is neither the package version nor a leading part of it, THEN THE Builder SHALL reject the Recipe.

### Requirement 2: Fetch the source and make the Source_Archive

**User Story:** As a maintainer, I want the source fetched at the pinned commit only after I agree, and archived exactly as built, so that the published source matches the published binary.

#### Acceptance Criteria

1. WHEN the source is not yet in the Cache, THE Builder SHALL print the source URL and SHALL clone it only after the person answers yes, or when `--yes` is given.
2. IF the person does not answer yes, including an empty answer and the end of input, THEN THE Builder SHALL fetch nothing and SHALL exit with status 1.
3. IF a clone in the Cache has an origin URL different from the Recipe source, THEN THE Builder SHALL stop and name both URLs, and SHALL not change the clone.
4. IF the pinned commit is not in the clone, THEN THE Builder SHALL fetch from the origin, after the same question as in criterion 1.
5. IF the pinned commit is still not in the clone after fetching, THEN THE Builder SHALL stop and name the commit.
6. THE Builder SHALL never delete or change files in the Cache other than by `git clone` and `git fetch`, and SHALL never read or write `$HOME/Library/Caches/resurrect`.
7. THE Builder SHALL make the Source_Archive with `git archive` of the pinned commit, with the prefix `<id>-<commit>/`, and SHALL record its SHA-256.
8. WHEN the Source_Archive is made twice from the same commit, THE Builder SHALL produce the same bytes.
9. THE Builder SHALL build from a new folder into which the Source_Archive was unpacked, so the built files come only from the archived source.
10. IF the licence file the Recipe names is not in the unpacked source, THEN THE Builder SHALL stop and name the file.

### Requirement 3: Build the Filter and check it

**User Story:** As a maintainer, I want the Filter built for both processor types and checked, so that the Package runs on every Mac that macOS 13 supports.

#### Acceptance Criteria

1. THE Builder SHALL run each build step through `resurrect/system.py`, with the placeholders replaced, in the order given, without a shell.
2. IF a build step exits with a status other than 0, THEN THE Builder SHALL stop and print the step, its exit status and the last 20 lines of its error output.
3. IF the built Filter does not exist at the path the Recipe names, THEN THE Builder SHALL stop and name the path.
4. IF `lipo -archs` does not list both `arm64` and `x86_64`, THEN THE Builder SHALL stop and print what it listed.
5. IF `otool -L`, run for each architecture, lists a library outside `/usr/lib/` and `/System/`, THEN THE Builder SHALL stop and name the architecture and the library.
6. IF the `minos` that `otool -l` reports is not 11.0 for each architecture, THEN THE Builder SHALL stop and name the architecture and the value.
7. IF the bytes of the built Filter contain the path of the work folder, THEN THE Builder SHALL stop and name the path it found, so that no path from the maintainer's Mac is published.

### Requirement 4: Prepare the Settings_Files

**User Story:** As a maintainer, I want each Settings_File changed only where it must be, and every model left out given a reason, so that the Package serves only models it can print for.

#### Acceptance Criteria

1. THE Builder SHALL take the Generated_Files the Recipe names and add every Hand_Written_File beside them.
2. THE Builder SHALL read from each Settings_File the `*ModelName`, `*Manufacturer`, `*NickName`, `*Product`, `*1284DeviceID`, `*cupsFilter` and `*cupsFilter2` values and every `cupsCompression` value.
3. WHEN a Generated_File matches an Exclude_Rule, THE Builder SHALL leave it out of the Package and SHALL record its `*ModelName`, its file name, the reason of the rule and the rule's `printer` flag. Exclude_Rules do not apply to Hand_Written_Files.
4. AFTER the Exclude_Rules, IF a kept Settings_File has no `*cupsFilter` or `*cupsFilter2` line, or has one naming a program other than the Filter as built, THEN THE Builder SHALL stop and name the file and the program, or say that it has no filter line.
5. THE Builder SHALL replace the program name in each `*cupsFilter` and `*cupsFilter2` line with the installed Filter name, and SHALL replace the `*NickName` value as `tech.md` describes.
6. THE Builder SHALL keep every other line of a Settings_File byte for byte, including its line endings and its encoding. The only other lines it changes are those of criterion 12.
7. THE Builder SHALL name each kept Settings_File `Resurrect-<id>-<model>.ppd.gz`, where `<model>` is made from `*ModelName` and contains only ASCII letters, digits and hyphens.
8. IF two kept Settings_Files get the same file name, THEN THE Builder SHALL stop and name both source files.
9. THE Builder SHALL gzip each kept Settings_File with a fixed modification time and no file name, so the same input gives the same bytes.
10. IF `cupstestppd -W filters` fails on a kept Settings_File, THEN THE Builder SHALL stop and print its output.
11. IF no Settings_File is kept, THEN THE Builder SHALL stop.
12. WHEN a kept Generated_File has the source file name of a Maker_Fix, THE Builder SHALL replace its `*Manufacturer` value with the Maker_Fix `manufacturer` and its `*ModelName` and `*ShortNickName` values with the Maker_Fix `model_name`, before the `*NickName` and the file name of criteria 5 and 7 are made, so that the "Use" name is `<model_name> (Resurrect)`.
13. IF a Maker_Fix names a source file that is not among the Generated_Files, or a Generated_File that an Exclude_Rule leaves out, THEN THE Builder SHALL stop and name the source file.
14. WHEN the Recipe names more than one `.drv` file for `ppdc`, THE Builder SHALL run `ppdc` on each in the order given, each into a folder of its own, and SHALL take the `.ppd` files of all of them. IF two `.drv` files make a `.ppd` file with the same file name, THEN THE Builder SHALL stop and name the file and both `.drv` files.

### Requirement 5: Make and inspect the Package

**User Story:** As a maintainer, I want the Package checked after it is made, so that what is published is exactly the files we meant to install and nothing runs during the install.

#### Acceptance Criteria

1. IF the Builder runs as the root user, THEN THE Builder SHALL stop before doing anything else.
2. THE Builder SHALL make three components, one each for the Filter, the Settings_Files and the documents, following the package rules in `tech.md`, with the identifiers `<prefix>.<id>.filter`, `<prefix>.<id>.ppds` and `<prefix>.<id>.docs`. The prefix comes from `--identifier-prefix` and is the Placeholder_Identifier when not given.
3. IF the identifier prefix is not two or more parts of lowercase letters, digits and hyphens separated by dots, THEN THE Builder SHALL stop before fetching or building.
4. THE Builder SHALL give the package version from the Recipe to every component and to the joined Package, and SHALL name the Package `resurrect-<id>-<package version>.pkg`.
5. THE Builder SHALL install the Filter as `<install base name>-<filter version>`, where the filter version is the Recipe's optional `filter.version` or else the package version, so that a Package never replaces a Filter of another driver version or anybody's, and a Package of the same driver keeps the name that earlier queues use.
6. THE Builder SHALL write `SOURCE.txt` with the source URL, the commit, the licence, the package version, the Source_Archive name and SHA-256, the Package identifiers, every installed path, and, for each Maker_Fix, the installed settings file name, the new manufacturer and model name, and the reason.
7. THE Package SHALL declare a minimum of macOS 13.0.
8. IF the distribution file in the expanded Package does not list `arm64` in `hostArchitectures`, does not have `require-scripts="false"`, does not declare the minimum of macOS 13.0, or carries a script (a `script` element, a search of type `script`, external scripts allowed, or an attribute that may hold a script with a value other than `true` or `false`), THEN THE Builder SHALL stop.
9. IF the expanded Package contains a `Scripts` entry or any install script in any component, THEN THE Builder SHALL stop.
10. IF the files in the Package payload, not counting `._` entries and folders, differ from the expected installed paths, THEN THE Builder SHALL stop and print the paths that are missing and the paths that are extra.
11. IF a payload file is not owned by user 0 and group 0, or its mode differs from the one in `tech.md`, THEN THE Builder SHALL stop and name the file.
12. WHEN the payload contains `._` entries, THE Builder SHALL print how many there are and SHALL continue.
13. THE Builder SHALL join the finished Package again so that its table of contents (`xar --dump-toc`) records no owner of any entry, SHALL check that it expands to exactly the same files as before, and SHALL stop IF the table of contents holds a `user`, `group`, `uid` or `gid` entry, the account name of the person who builds, the host name, or a home path. The installed files SHALL stay byte for byte the same. The Payload of each component SHALL stay stored as `application/octet-stream`, as `productbuild` writes it, and `pkgutil --payload-files` on the finished Package SHALL succeed; otherwise THE Builder SHALL stop.

### Requirement 6: The build command and the Data_File

**User Story:** As a maintainer, I want one command that writes the Package, the Source_Archive and the Data_File, so that the website and the real check work from the same files.

#### Acceptance Criteria

1. WHEN `build <recipe-dir> --out <dir>` is run, THE Builder SHALL do the work of Requirements 1 to 5 and SHALL produce `<dir>` holding exactly the Package, the Source_Archive and the Data_File.
2. IF `<dir>` already exists, THEN THE Builder SHALL stop before fetching or building and SHALL not change it.
3. THE Builder SHALL write the three files into a new temporary folder beside `<dir>`, and SHALL give that folder the name `<dir>` only after every check in Requirements 2 to 5 has passed, so that `<dir>` holds either the complete set or does not exist.
4. WHEN the work stops, THE Builder SHALL remove the temporary output folder, SHALL keep the work folder (the unpacked source and the build files), and SHALL print the path of the work folder.
5. WHEN the build succeeds, THE Builder SHALL remove the work folder, unless `--keep-work` is given.
6. THE Data_File SHALL hold a format version and every fact listed under "The data file" in `tech.md`, including the package version, the identifier prefix and the field `development_build`.
7. THE field `development_build` SHALL be `true` when the identifier prefix is the Placeholder_Identifier and `false` otherwise, so that a program can refuse to publish a development build.
8. THE installed paths in the Data_File SHALL be the same as the payload paths checked in Requirement 5, criterion 10.
9. THE SHA-256 values in the Data_File SHALL be those of the Package and the Source_Archive as written in `<dir>`.
10. WHEN the build succeeds, THE Builder SHALL print the files written with their SHA-256, each kept model with its "Use" name, and each excluded model with its reason.
11. WHILE the identifier prefix is the Placeholder_Identifier, THE Builder SHALL print that this is a development build that must not be published.
12. THE Data_File SHALL have `format` 2, SHALL give each model entry the field `maker_fix_reason` (the reason of its Maker_Fix, or `null` when it has none), and SHALL give each excluded entry the field `printer` (the `printer` flag of the Exclude_Rule that left it out).

13. WHEN `build` is given `--same-files-as <pkg>`, THE Builder SHALL expand both packages fully and SHALL stop unless every installed file of the new Package has the same bytes and mode as in `<pkg>`, with no file missing or extra; THEN it SHALL write the SHA-256 of `<pkg>` as `package.same_files_as` (a list) into the Data_File. A `<pkg>` that is not a file stops at `start`.
### Requirement 7: Messages and exit status

**User Story:** As a maintainer, I want short, plain messages, so that I know what failed without reading a traceback.

#### Acceptance Criteria

1. THE Builder SHALL exit with status 0 on success, 1 when the work stops, and 2 for invalid arguments.
2. WHEN the work stops, THE Builder SHALL print one line that says which step stopped and why, and SHALL print a Python traceback only when `--debug` is given.
3. WHEN the person presses Ctrl-C, THE Builder SHALL print one line and exit with status 1, without a traceback.
4. THE Builder SHALL print every external command before it runs it.
5. THE repository SHALL contain automated tests that check the exact text the Builder prints for every stop named in Requirements 1 to 6, for the question before fetching, and for the summary after a successful build.
