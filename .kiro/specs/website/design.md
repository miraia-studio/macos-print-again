# Design Document

## Overview

```
python3 -m resurrect.site <data-file> [<data-file> ...] [--out DIR] [--recipes DIR]
                          [--release-base URL] [--repository URL] [--debug]
```

- `--out` defaults to `build/site`.
- `--recipes` defaults to `recipes`. The Reports_File of a driver is `<recipes>/<driver id>/reports.json`. The option exists so tests can point to a temporary folder.
- `--release-base` is the Release_Base. Without it, the Package and the Source_Archive are copied into the site.
- `--repository` is the Repository_URL shown on the Build_Page. Without it the Build_Page shows `BUILD_NO_REPO`. When `--release-base` is given, `--repository` is required (Requirement 9.4).

The Generator reads files and writes files. It runs no external command and opens no network connection, so it does not use `resurrect/system.py`. Binding rules are in `product.md`, `tech.md` and `structure.md`. The Data_File format is the one in `.kiro/specs/installer-builder/design.md` ("Data file"); this document does not redefine it.

The real check and publishing (Requirements 7 and 8) are agent procedures, described at the end. They are not code.

### Names

The site is called printagain: `SITE_NAME = "printagain"`, shown next to the mark, in every page title and as the window title of the Home_Page (Requirement 2.15). The GitHub repository is `https://github.com/miraia-studio/macos-print-again`; it is the Repository_URL for publishing and for the local run of task 10.9, so the human sees the link on the Build_Page. The link may not resolve until the repository is public.

The name inside the package stays resurrect. Do not rename: the Python package and the commands `python3 -m resurrect.site` and `python3 -m resurrect.builder`, the package file names and identifiers (`io.github.miraia-studio.resurrect`), the settings files `Resurrect-<driver>-<model>.ppd.gz`, the folder `/Library/Printers/Resurrect/`, the filter name, and the "(Resurrect)" Use name.

### Owners

The package identifier prefix is `io.github.miraia-studio.resurrect` (`product.md`); the licence holder of our own code is `marie0901`.

## Architecture

```mermaid
flowchart LR
  A[arguments] --> O1[output folder check]
  O1 --> D[Data_Files]
  D --> R[Reports_Files]
  R --> P[pages in memory]
  P --> C[page checks]
  C --> W[write partial folder]
  W --> S[swap into --out]
  S --> M[summary]
```

Order of work:

1. Parse the arguments (exit 2 on error). `--release-base` and `--repository` are each checked by an argparse type function, so a bad value exits 2 before anything is read. After parsing, if `--release-base` is given and `--repository` is not, `main` calls `parser.error`, which exits 2 with a message, before anything is read (Requirement 9.4).
2. Step `output`: check `--out` (see "Output folder").
3. Step `data file`: load and check every Data_File, then the files next to it.
4. Step `reports`: load and check every Reports_File, and choose the shown reports. Inside the load, the privacy check runs after the field checks and before the served-model and Banned_Phrase checks, because those stop texts quote the model name.
5. Step `pages`: compute slugs, render every page as text, check every page.
6. Step `output`: write the partial folder, check `--out` again, swap.
7. Print the summary, exit 0.

Every stop before step 6 happens before anything is written. A stop in step 6 removes the partial folder, so `--out` stays as it was (Requirement 1.13, 5.9).

## Components and Interfaces

All under `resurrect/site/`. Each file stays under 500 lines, like the builder modules. The Generator reuses `resurrect.builder.errors.Stop(step, message)`; it does not use `errors.run`.

| File | Does |
|---|---|
| `__init__.py` | `__version__ = "1"` |
| `__main__.py` | argparse, `main(argv) -> int`, the order of work, `--debug`, exit status |
| `datafile.py` | `load_data_files(paths, release_base) -> list[Driver]`; field checks; `check_files(driver)` for presence and SHA-256 |
| `reports.py` | `load_reports(driver, recipes_dir) -> Reports`; field checks, then the privacy check, then the served-model and Banned_Phrase checks; `shown(reports, sha256)`; the lines for left-out reports |
| `privacy.py` | `PATTERNS`; `find_private(text) -> Optional[str]`; `check_entries(path, print_reports, vendor_notes)`; `check_reports(driver)` |
| `texts.py` | every fixed sentence and step text as constants; `format_date(date) -> str`; `major(macos) -> str`; `format_size(size) -> str` |
| `checks.py` | `slug(name) -> str`; `find_banned(text) -> Optional[str]`; `page_text(html) -> str`; `check_page(name, html, files)` (also the image rule of Requirement 4.11 and the icon links of 4.12); `check_assets(stylesheet, script, icon_svg)`; `is_https(value) -> bool`; `is_repository(value) -> bool` |
| `pages.py` | `home_page(drivers, links) -> str`; `model_page(driver, model, links) -> str`; `build_page(repository) -> str`; `removal_steps(driver) -> list`; `STYLESHEET`; `SCREENSHOTS` and `screenshot_bytes(name)` (see "Images") |
| `home.py` | `home_page(drivers, links) -> str`, the Home_Page of "Home_Page"; `pages.home_page` is the same function. A module of its own so that `pages.py` stays under 500 lines. |
| `script.py` | `SEARCH_SCRIPT`, the fixed text of `search.js`. A module of its own because `pages.py` is at 375 lines and the new page outline and stylesheet would take it past 500. |
| `icon.py` | `ICON_SVG`, the fixed text of `icon.svg`; `icon_png() -> bytes`, the bytes of `icon.png` (see "Site icon") |
| `output.py` | `check_out(out)`; `write_site(out, files, copies) -> None`; `MARK_NAME`, `MARK_TEXT`. `files` includes `build-it-yourself.html`, `search.js` with the bytes of `SEARCH_SCRIPT`, `icon.svg` with `ICON_SVG` and `icon.png` with `icon_png()`. |

`Driver` is a dataclass holding the parsed Data_File (as a dict), its path, its folder, and its `Reports` once loaded. `links` maps a file name to its href (see "Release links").

## Data Models

### Data_File

Read as in the installer-builder design. Every key named there is required. The Generator also checks the values it depends on, and treats a value outside these rules like a missing field:

| Field | Rule |
|---|---|
| `format` | `2`; a Data_File of format 1 is a stop (Requirement 1.14) |
| `development_build` | `true` or `false` |
| `driver.id` | `[a-z0-9]+(-[a-z0-9]+)*`, because it is part of a path |
| `driver.name`, `driver.credit`, `driver.licence.spdx`, `driver.licence.file` | non-empty text |
| `driver.commit` | 40 lowercase hexadecimal characters (Requirement 1.10) |
| `driver.source` | an `https://` URL with a host name (Requirement 1.10) |
| `driver.commit_url` | an `https://` URL with a host name, contains no `{commit}`, and contains `driver.commit` (Requirement 1.10) |
| `package.file`, `source_archive.file` | a file name: non-empty, no `/`, does not start with `.` |
| `package.sha256`, `source_archive.sha256` | 64 lowercase hexadecimal characters |
| `package.size`, `source_archive.size` | integer, 0 or more |
| `package.version`, `package.identifier_prefix` | non-empty text |
| `package.identifiers` | list of text |
| `installed[]` | `path` starts with `/` and has no `..` part; `mode` non-empty text |
| `models[]` | `model_name`, `manufacturer`, `use_name`, `settings_file` non-empty text; `product`, `device_id` text or `null`; `hand_written` `true` or `false`; `maker_fix_reason` non-empty text or `null` (Requirement 1.14) |
| `excluded[]` | `model_name`, `source_file`, `reason` non-empty text; `printer` `true` or `false` (Requirement 1.14) |
| `built_with` | `macos`, `builder` non-empty text |

The https rule is the builder's rule: `urllib.parse.urlsplit` gives scheme `https` and a non-empty host, and the value starts with `https://` (same test as `resurrect/builder/recipe.py`). `checks.is_https` holds this one rule so both URL fields use it.

The builder writes `commit_url` with `{commit}` already replaced (`resurrect/builder/data.py`). The Generator does not replace it again; it links to `driver.commit_url` as written (Requirement 3.9) and only checks it under Requirement 1.10.

Two Data_Files with the same `driver.id` are a stop, because they would share one Reports_File.

A field is named by its path, with list positions from 0: `models[2].use_name`.

### Reports_File

`recipes/<id>/reports.json`, UTF-8 JSON. The agent writes it only from what the human said and from command output shown in the session (Requirement 7). The example below is made up to show the format. It is not a report.

```json
{
  "format": 1,
  "print_reports": [
    {
      "model_name": "Brother DCP-1610W series",
      "date": "2026-01-01",
      "macos": "26.0",
      "package_sha256": "0000000000000000000000000000000000000000000000000000000000000000",
      "use_filled_by": "macos",
      "job": "Synthetic_Queue-1",
      "page_counter_before": null,
      "page_counter_after": null,
      "not_checked": ["One plain sentence: what was not checked, and why."],
      "paper": "The words of the human about the page.",
      "removed_before": ["The words of the human about one thing removed."]
    }
  ],
  "vendor_notes": [
    {
      "model_name": "Brother DCP-1610W series",
      "sentence": "One sentence of fact given by the human.",
      "checked": "2026-01-01"
    }
  ],
  "driver_notes": [
    {"sentence": "One sentence about the whole package, given by the human."}
  ],
  "removal_reports": [
    {
      "date": "2026-01-01",
      "macos": "26.0",
      "package_sha256": "0000000000000000000000000000000000000000000000000000000000000000"
    }
  ]
}
```

Rules:

| Field | Rule |
|---|---|
| top level | exactly the keys `format`, `print_reports`, `vendor_notes`, `removal_reports`; the three lists may be empty |
| `format` | `1` |
| `model_name` | non-empty text |
| `date`, `checked` | `YYYY-MM-DD`, a real calendar date |
| `macos` | `[0-9]+(\.[0-9]+)*` |
| `package_sha256` | 64 lowercase hexadecimal characters |
| `use_filled_by` | `"macos"` (macOS filled "Use" by itself) or `"human"` (the human chose it) |
| `job` | non-empty text: the job name as `lpstat -W completed -o` shows it, for example `<queue>-<number>`. The time is left out, because a time such as `00:06:17` matches the IPv6 pattern; `date` holds the day the job completed |
| `page_counter_before`, `page_counter_after` | both `null` (not read), or both integers, 0 or more, `true` and `false` not accepted, `after` greater than `before`. When only one is `null`, the stop names that one |
| `not_checked` | list of non-empty texts, one per optional step not done (status queries, page counter), each saying why; may be empty only when the counters are integers |
| `paper` | non-empty text, the human's words |
| `removed_before` | list of non-empty texts; empty when the human says nothing was removed |
| `sentence` | non-empty text |

Each entry has exactly the keys shown for its list. A missing key, a value outside its rule, or an extra key is a stop that names the file, the list, the position and the key.

`driver_notes` is optional; when present it is a list of objects with exactly the key `sentence`, non-empty text. A Driver_Note is not tied to a Package SHA-256: it belongs to the recipe's current package, and the human removes or changes it when a later package makes it wrong. Its sentence is a free-text field for the Private_Text check and is checked for a Banned_Phrase like a Vendor_Note sentence. Stop texts follow the other lists: `<file>: the field driver_notes[<i>].sentence is missing or not valid`, `<file>: driver_notes[<i>] has the unknown field <key>`, `<file>: driver_notes[<i>] contains the banned phrase "<phrase>"`.

### Private_Text

`privacy.find_private(text)` tests the text against `privacy.PATTERNS`, a list of `(kind, regex)` in this order, and returns the kind of the first match or `None`. The patterns are heuristics; they aim to catch the common shapes without matching model names, dates, macOS versions or a SHA-256 in its own field.

| Kind | Regex (Python `re`, `IGNORECASE` where it helps) |
|---|---|
| `home path` | `(?:/Users/|/home/|~/)` |
| `IPv4 address` | `\b\d{1,3}(?:\.\d{1,3}){3}\b` |
| `MAC address` | `\b[0-9a-f]{2}(?::[0-9a-f]{2}){5}\b` |
| `IPv6 address` | `(?:\b[0-9a-f]{1,4}(?::[0-9a-f]{1,4}){2,7}\b|::[0-9a-f])` |
| `.local host name` | `\b[a-z0-9][a-z0-9-]*(?:\.[a-z0-9-]+)*\.local\b` |
| `email address` | `\b[^@\s]+@[^@\s]+\.[a-z]{2,}\b` |
| `UUID` | `\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b` |
| `serial number` | `\b(?=[0-9a-z]*[a-z])(?=[0-9a-z]*[0-9])[0-9a-z]{10,}\b` |

The serial pattern is a heuristic: a run of ten or more ASCII letters and digits with no hyphen that holds at least one letter and at least one digit. It does not match `DCP-1610W` or `ML-2010` (both carry a hyphen, which breaks the run), a date such as `2026-01-01` (hyphens, no letter), or a macOS version such as `26.0` (short, dots). A SHA-256 is 64 hex characters and would match, but a SHA-256 lives in its own structured field, which the privacy check does not read.

`privacy.check_entries(path, print_reports, vendor_notes)` runs `find_private` over every free-text field of the entries; `load_reports` calls it after the field checks, and `privacy.check_reports(driver)` calls it on `driver.reports`. The fields are: in each Print_Report, `model_name`, `job`, `paper`, and each `removed_before` and `not_checked` entry; in each Vendor_Note, `model_name` and `sentence`. Removal_Reports have no free-text field. The structured fields (dates, macOS versions, SHA-256, `use_filled_by`, counters) are not read, because each has its own format rule. The first match is a stop that names the file, the list and position of the entry, the field, and the kind; it never prints the matched text (Requirement 1.11).

### Shown reports

A Print_Report or Removal_Report is shown when its `package_sha256` equals `package.sha256` (Requirement 1.7, 1.8). For each model, the sentence uses the shown Print_Report with the latest `date`; among reports with the same date, the first in the list. The same rule picks the Removal_Report for the driver.

### Slug

`checks.slug(name)`: `name.lower()`, then `re.sub(r"[^a-z0-9]+", "-", ...)`, then `.strip("-")`. `str.lower()` may turn a non-ASCII letter into another non-ASCII letter; the substitution then removes it, so the result holds only `a`-`z`, `0`-`9` and `-` (Requirement 2.3). An empty slug or a reserved slug (`index` or `build-it-yourself`, the names of the Home_Page and the Build_Page) is a stop (2.5). `checks.RESERVED_SLUGS` holds these two names. Slugs are compared over all drivers; the first clash is a stop naming both models and drivers (2.4).

### Output folder

The mark is a file `.resurrect-site` at the top of the site, with exactly the text `MARK_TEXT`:

```
This folder was written by python3 -m resurrect.site. Each run replaces it.
```

`output.check_out(out)`:
- `out` is a symbolic link: stop (Requirement 5.10), before any change.
- `out` does not exist: fine.
- `out` exists and is not a folder: stop.
- `out` is an empty folder: fine.
- `out` is a non-empty folder whose `.resurrect-site` is a regular file with exactly `MARK_TEXT`: fine; it will be replaced.
- otherwise: stop (Requirement 5.9).

Reserved file names. A Package or Source_Archive must not be named like a file of the site itself: `index.html`, `build-it-yourself.html`, a Model_Page name, `style.css`, `search.js`, `icon.svg` or `icon.png`. No separate rule is needed: `output._check_name` (in `write_site`) raises on a repeated file name, and the copies are checked after the pages, the assets and the icons, so a clash stops in step `output` with `Stopped at output: bad or repeated site file name: '<name>'.` and exit 1, and `--out` stays as it was. With a Release_Base nothing is copied, so no clash can happen. `icon.svg` and `icon.png` join these names once they are in `files`.

The symbolic-link test uses `os.path.islink` (which reads `lstat` and does not follow the link), so a link is never followed and never replaced.

`output.write_site`:
1. `tempfile.mkdtemp(prefix=".<name>.partial-", dir=<parent of out>)`, so the partial folder is on the same file system as `out`. If the created partial folder is a symbolic link, stop (Requirement 5.10).
2. Write every page, `style.css`, `search.js`, `icon.svg`, `icon.png` and the mark into it. Without a Release_Base, copy the Package and the Source_Archive of each driver with `shutil.copyfile`.
3. Run `check_out(out)` again.
4. If `out` exists, rename it to `.<name>.old-<random>` in the same parent. Rename the partial folder to `out`. If that rename fails, rename the old folder back. Then remove the old folder.
5. On any stop or exception in steps 1 to 4, remove the partial folder. `out` is then the folder it was before.

### Release links

`Release_Tag` is `<driver.id>-<package.version>`. Each driver has one GitHub Release per Release_Tag, holding exactly that driver's Package and Source_Archive.

- Without a Release_Base: the href of a file is `urllib.parse.quote(file_name, safe="")`. Pages and copies are all at the top of the site, so the same relative href works from every page (Requirement 5.2).
- With a Release_Base: `base.rstrip("/") + "/" + quote(tag, safe="") + "/" + quote(file_name, safe="")`, that is `<Release_Base>/<Release_Tag>/<file name>` with exactly one `/` between parts (Requirement 5.3). No Package or Source_Archive is copied, and the Release_Base is not contacted.
- The argparse type function accepts a value when `checks.is_https` holds and it has no query and no fragment. Otherwise argparse exits 2 with `argument --release-base: '<value>' is not an https:// URL with a host name.` (Requirement 5.4, 6.3).

`--repository` uses the same rule. `checks.is_repository(value)` holds when `is_https(value)` holds and the value has no query and no fragment. The argparse type function accepts such a value; otherwise argparse exits 2 with `argument --repository: '<value>' is not an https:// URL with a host name.` (Requirement 9.3). After parsing, `main` checks that `--repository` is present when `--release-base` is given, and calls `parser.error("--repository is required with --release-base")` (exit 2) otherwise (Requirement 9.4). The Build_Page links to the Repository_URL as written; nothing is appended to it.

### Fixed texts

In `texts.py`. Tests import these constants. Tests also hold the sentences that the requirements fix word for word as literal strings, so those cannot drift. `HOME_INTRO` is gone. `texts.py` holds every Fixed_Text of the requirements ("Fixed texts"), word for word, under the same name, and these:

```python
PRINTED = "Printed on paper with macOS {major} on {date}."
NOT_REPORTED = ("Nobody has reported a print with this model yet. "
                "It is on the list of the driver's authors.")
NOT_DONE = ("This installer adds printing only. It does not make the printer "
            "visible to an iPhone, and it does not set up scanning on a model "
            "that can scan.")
MIN_MACOS = "13"
MACOS_SUPPORT = "This package supports macOS {macos} and later. Only macOS 26 was tested."
MACOS_SUPPORT_UNINSTALLED = ("This package supports macOS {macos} and later. It was built "
                             "and checked on macOS 26, but nobody has installed it yet.")
REMOVAL_UNTRIED = ("Nobody has tried these removal steps yet. They will be checked "
                   "on a real Mac before I call them tested.")
REMOVAL_TRIED = "These removal steps were tried on macOS {major} on {date}."
DEVELOPMENT = "Development build. Do not publish."
VENDOR_NOTE = "{sentence} (Checked on {date}.)"
SOURCE_NOTE = "The file {path} lists the same paths."
```

Titles, labels and the site header are also constants in `texts.py`, with wording the requirements do not fix: the page titles, the size and SHA-256 labels of the technical Fold, and `SITE_LINE` for the header bar. `SITE_NAME = "printagain"` is a Fixed_Text. Every `<title>` is `PAGE_TITLE = "{title} - {site}"`, with `{title}` from `HOME_TITLE`, `MODEL_TITLE` or `BUILD_TITLE` and `{site}` the `SITE_NAME` (Requirement 2.15). There is no footer credit line: the footer holds no driver credit (see "Credits below"). Labels the new outline no longer uses are removed. `MIN_MACOS` fills `{macos}` in `MACOS_SUPPORT`, `FOR_YOU` and `QUIET_FACTS`, so the three cannot differ. The Data_File holds no minimum macOS version, so this value is a constant of the Generator, the same 13.0 that the builder writes into the Package's distribution file (`tech.md`). The human decided: the constant for now, and a Data_File field from the next package version on; then the Generator reads it from there. The maintainer speaks as "I": no text constant contains "we", "our", "ours" or "us" (Requirement 4.14). No Fixed_Text or label says "older" or "old printer".

### Credits, the tested line and the source link

The drivers' credit no longer sits in a footer on every page. `FOOTER_CREDIT` is gone.

- The Home_Page shows each driver's name and credit once in the Maker section, with `DRIVER_CREDIT`, and the licence and source URL once inside the `CREDIT_FOLD` Fold under it (Requirement 2.8). `SOURCES_HEADING` and the sources block are gone.
- A Model_Page shows the driver name, credit and licence only in the technical Fold (Requirement 3.11), through `DRIVER_LINE`, `CREDIT_LINE` and `LICENCE_LINE`.

The tested line (Requirement 3.23) is a line of class `tested`, after the FOR_YOU_HEADING box and before the download button. It holds `TESTED_LABEL` in its own element, then `PRINTED` or `NOT_REPORTED`. The macOS support line `MACOS_SUPPORT` (class `macos-support`, Requirement 3.3) follows as the second quiet line, still before the button. `product.md` requires the macOS support statement on every Model_Page, so it stays visible outside any Fold. The Vendor_Notes follow, also outside the box. The sentences keep their exact wording.

The source link (Requirement 3.24) is the first item of the technical Fold: `SOURCE_LINK` followed by the Source_Archive size from `format_size`, with the same href as the Source_Archive download (local copy, or `<Release_Base>/<Release_Tag>/<file name>`). It is the only link to the Source_Archive on the page: the Source_Archive facts later in the Fold name the file as plain text (`TECH_ARCHIVE` filled with the escaped file name, no link). The technical Fold keeps the full facts of both files.

### New fixed texts

In `texts.py`, word for word as in the requirements "Fixed texts": `SITE_NAME`, `TESTED_LABEL`, `SOURCE_LINK`, `BRAND_SUMMARY`, `HOME_BUILD_HEADING`, `HOME_BUILD_TEXT`, `HOME_BUILD_LINK`, `MODEL_BUILD_LINK`, `FAMILIAR_HEADING`, `FAMILIAR_NOTE`, `BUILD_HEADING`, `BUILD_INTRO`, `BUILD_FOR_HEADING`, `BUILD_CASE_OWN`, `BUILD_CASE_NEW`, `BUILD_HOW_HEADING`, `BUILD_STEP_REPO`, `BUILD_STEP_README`, `BUILD_NO_REPO`, `BUILD_POWER`, `MAKER_FIX_LABEL`. `BUILD_OWN_MAC`, `BUILD_README`, `BUILD_ASSISTANT` and `BUILD_NOT_PUBLISHED` are gone: the short Build_Page does not use them. `BUILD_TITLE` is the Build_Page title, wording the requirements do not fix. `BUILD_LINK` and `BRAND_HEADING` are gone: nothing uses them. `KIRO_HEADING`, `KIRO_TEXT`, `KIRO_BUTTON`, `KIRO_BUTTON_MODEL` and `BUILD_KIRO` are gone too. `SEARCH_HINT` and `BUILD_HEADING` have new wording.

Kiro is named in two places on the whole site: `HOME_BUILD_TEXT` in the Build_Block of the Home_Page, and `BUILD_POWER` on the Build_Page (Requirement 9.6). No other constant in `texts.py`, no title, label or class name, and no file name of the site holds "kiro" in any letter case. Both texts say the power is being prepared; they change to "my Kiro power" only when the human says the power is ready.

### The familiar reports

`FAMILIAR_ITEMS` is a fixed tuple in `texts.py`. Each item is `(text, source, date, url)`: the text in the person's own words, the source name, the date as written, and the URL or `None`. The human checked these on 29 November 2026. Each URL passes `checks.is_https`.

| text | source | date | url |
|---|---|---|---|
| People with Brother laser printers report that printing stops with "Filter failed". | MacRumors forum | 30 June 2026 | https://forums.macrumors.com/threads/print-to-old-brother-not-working.2484775/ |
| An owner asks: "Do I have to throw away my relatively new Brother HL-1210W?" | MacPowerUsers forum | October 2026 | https://talk.macpowerusers.com/t/do-i-have-to-throw-away-my-relatively-new-brother-hl-1210w-unfortunately-it-doesnt-support-macos-27/47265 |
| A new Mac, the printer added for the first time, blank pages and no error. | my own Brother DCP-1610W | October 2026 | None |

An item with `url` `None` shows its text, source and date as plain text, with no link.

The quote "The printer software is not compatible with this device" is left out of `FAMILIAR_ITEMS`. The human gave no source or date for it. It waits for a source and a date from the human and is not invented here.

The Rosetta item is gone. `FAMILIAR_NOTE` follows the list. No text on the Home_Page claims that the installer fixes any of these reports.

`format_size(size)` writes a size in bytes, an integer 0 or more. Below 1048576 it gives `f"{ceil(size / 1024)} KB"`; from 1048576 on, the MB value rounded up to one decimal, `f"{ceil(size * 10 / 1048576) / 10:.1f} MB"`. `ceil` is `math.ceil`. 0 gives "0 KB"; 244904 gives "240 KB". It fills `{size}` in `DOWNLOAD_LINE` and gives both sizes in the technical Fold (Requirement 3.8, 3.20).

`format_date` writes `f"{d.day} {MONTHS[d.month - 1]} {d.year}"` with a fixed English `MONTHS` tuple, not the locale. `major("26.5.2")` is `"26"`.

### Step texts

The human compared these texts with macOS 26.5.2 in the real check on 29 and 30 November 2026, on a Mac set to British English (Requirement 7.6, 7.10). The windows she saw are in the installer lessons file ("Installer windows"). `CHOOSE_BY_HAND_STEPS` were not needed in that check and keep the comment `# Not verified on macOS 26. Confirm in the real check.`

`BIN_NOTE`, a `<p class="bin-note">` right before the steps: "On a Mac set to British English, Trash is called Bin." The steps say Trash everywhere.

`{file}`, `{use_name}`, `{folder}` and `{id}` are filled from the Data_File and escaped.

`INSTALL_STEPS` is a tuple of three `(step, sub-steps)` pairs. Each step and each sub-step is its own `<li>` (Requirement 3.10):

1. Open the installer.
   1. In your Downloads folder, double-click {file}. macOS says "{file}" Not Opened. Click Done, not Move to Trash.
   2. Open the Apple menu, choose System Settings, click Privacy & Security, and scroll down to Security.
   3. Next to "{file}" was blocked to protect your Mac, click Open Anyway. macOS asks: Open "{file}"? Click Open Anyway. Do not click Move to Trash, even though it is the blue button. Then use Touch ID, or click Use Password… and enter your Mac password.
   4. In the installer, click Continue, then Install. Use Touch ID or your password again. When it says the installation was successful, click Close. If macOS asks whether to move the installer to the Trash, click Keep or Move to Trash; either is fine.
2. Add the printer.
   1. Turn the printer on. Connect it by USB cable, or to the same network as the Mac.
   2. Open the Apple menu, choose System Settings, click Printers & Scanners, then Add Printer, Scanner or Fax…. Stay on the Default tab of the Add Printer window. If your printer is not in the list after a minute, turn the printer off and on, and wait about a minute.
   3. Click your printer. In the Use field, choose the driver {use_name}. macOS may fill it in by itself. Click Add.
3. Print a page from any app with File > Print, and choose the printer you just added. If nothing prints, turn the printer off and on; the waiting page prints by itself about a minute later.

Screenshots follow sub-steps 1.1, 1.2 and 1.3 (see "Images"). There is no screenshot of the Add Printer window: it shows one model's name, which would be wrong on every other Model_Page.

Sub-steps are shown as a, b, c, d by the stylesheet (`list-style-type: lower-alpha`), not by an attribute.

`CHOOSE_BY_HAND_STEPS`, shown in the Fold `BY_HAND_SUMMARY` after step 2:
1. Click the Use menu and choose Select Software.
2. Type part of {use_name} into the search field.
3. Click {use_name} in the list, then click OK.
4. Click Add.

One fact is observed, with an earlier package: for the DCP-1610W, with no other settings file for it in the PPD folder, the dialog filled "Use" with a hand-written file by itself (installer lessons file). The current brlaser recipe has no hand-written file; whether the dialog picks the fork's generated file by itself is shown only by the real check. Nothing is known for other models.

### Removal steps

The human followed these steps in Finder on macOS 26.5.2 on 30 November 2026, and every installed path was gone afterwards (Removal_Report in `recipes/brlaser/reports.json`). Finder let her move the filter out of `/usr/libexec/cups/filter/`. Until a Removal_Report is shown for a Package, its pages carry `REMOVAL_UNTRIED`. If a step turns out to need Terminal, Requirement 7.14 applies.

`pages.removal_steps(driver)` returns the steps as a list:

1. `REMOVE_PRINTER`: "Open the Apple menu, choose System Settings, then click Printers & Scanners. Click the printer, then click Remove Printer…. Click Remove Printer to confirm."
2. One step per folder, in the order in which each folder first appears in `installed`. The folder of a path is `posixpath.dirname(path) + "/"`. Each folder step starts with `OPEN_FOLDER`: "Open the folder {folder} in Finder: choose Go > Go to Folder, type {folder} and press Return." and ends with `TRASH`: "Choose File > Move to Trash. Finder asks for permission: use Touch ID, or click Use Password… and enter your password." Between them:
   - folder `/Library/Printers/PPDs/Contents/Resources/`: `SELECT_PREFIX`: "Select the {count} files whose names start with Resurrect-{id}-. To do this, choose View > as List, click Name to sort by name, click the first of these files, then hold Shift and click the last one." `{count}` is the number of `installed` paths in this folder. After `TRASH`, this step adds `COUNT_CHECK`: "Finder's question names the number of items. It must say {count}." The step lists no path (Requirement 3.14). A path in this folder whose file name does not start with `Resurrect-<id>-` is a stop at `pages`.
   - folder `/Library/Printers/Resurrect/<id>/`: the step opens the parent instead. `OPEN_FOLDER` names `/Library/Printers/Resurrect/`, and `SELECT_FOLDER` says "Select the folder {id}." (Requirement 3.15).
   - any other folder: `SELECT_FILES`: "Select {names}." where `{names}` is "the file a", "the files a and b", or "the files a, b and c", with the file names in `installed` order. For `/usr/libexec/cups/filter/` only, `FILTER_ICON` follows: "In icon view, this file has a blank icon with a question mark; the other filters have a black icon that says exec."

After the steps, inside the same Fold, `REMOVAL_LEFT`: "An empty folder /Library/Printers/Resurrect/ and the installer's records stay on the Mac. They do not affect printing."

The path list and `SOURCE_NOTE` are not in the removal section; they are in the technical Fold (Requirement 3.16, 3.22). No step text holds a full installed path: folder steps name the folder and the file names apart.

For brlaser, `installed` is sorted by path, so the order is the settings folder, then `/Library/Printers/Resurrect/brlaser/`, then `/usr/libexec/cups/filter/`.

### Pages

Every page starts with `<!DOCTYPE html>`, `<html lang="en">`, then in `<head>`: `<meta charset="utf-8">`, the Content-Security-Policy `<meta>` of Requirement 4.8 as the next element, a viewport `<meta>`, `<title>`, `<link rel="stylesheet" href="style.css">`, then the icon links `<link rel="icon" href="icon.svg" type="image/svg+xml">` and `<link rel="icon" href="icon.png" type="image/png">` (Requirement 4.12). The Home_Page then has `<script src="search.js" defer></script>`; Model_Pages and the Build_Page have no script. No `<img>` other than the screenshots of "Images" on a Model_Page (an `<img>` is allowed only under Requirement 4.11), no other `<link>`, no event attribute, no inline `style` (the policy allows only `style.css`). UTF-8, `\n` line ends. Every value from a Data_File or Reports_File goes through `html.escape(value, quote=True)`, which replaces `&`, `<`, `>`, `"` and `'` (Requirement 4.1). Text the Generator adds comes only from `texts.py`.

Links (Requirement 4.13). Every `<a>` whose `href` starts with `https://` opens in a new tab: it carries `target="_blank"` and `rel="noopener noreferrer"`. These are the familiar-section sources, the commit link, the driver source links in the Maker section, the repository link on the Build_Page, and the download button and source link when a Release_Base is given. Every link to a file of the site itself has a relative `href` and carries neither attribute: the model links, the build links, the links to `index.html`, and the download button and source link when they point to local copies. One helper in `pages.py` writes every `<a>`, so the rule sits in one place. `rel="noopener"` stops the new tab from reaching this page through `window.opener`; `noreferrer` sends no referrer to the other site.

Every page has the logo mark and header row (`SITE_NAME` linked to `index.html`, then `SITE_LINE`), a `<main>` inside the window card, and a footer. The footer holds no driver credit (Requirement 2.8 moves the drivers' credit into the Home_Page `sources` block and Requirement 3.11 into the Model_Page technical Fold). If the footer holds nothing else, it is left out. Every Fold is `<details>` with a `<summary>` that holds the Fold's Fixed_Text.

Classes. Values that tests read back carry a class, and the element holds the escaped value and nothing else: `model-name`, `use-name`, `reason`, `path`, `vendor-note`, `maker-fix`. Classes for layout and tests: `download` (the Package button), `source-link` (the Source_Archive link, first in the technical Fold), `tested` (the tested line) with `tested-label` (the label element), `macos-support` (the macOS support line), `familiar` (the familiar section), `sources` (the drivers block), `brand` (one manufacturer Fold), `model-list` (the `<ul>` of model links), `search` (the search block), `build-block` (the Build_Block), `build-link` (the plain text link to the Build_Page, in the Build_Block and on a Model_Page), `build-model` (the paragraph that holds the build link, last in the technical Fold of a Model_Page), `maker-fix-line` (the maker-fix line in the technical Fold) with `maker-fix-label` (its label element).

#### Home_Page (`index.html`)
`home.py` renders it (`pages.home_page` stays the name the rest of the code calls). Inside `<main>`, in this order (Requirement 2.17):
1. `<div class="offer">`, the First_Screen. A grid of two columns on wide screens and one below 760px.
   - `<div class="offer-text">`: `<h1>` `HOME_HEADING`; `<p>` `HOME_LEAD`; `DEVELOPMENT` when any Data_File is a development build (5.6); the search block `<div class="search" hidden>` with `<label for="q">` `SEARCH_LABEL`, `<p class="field-help" id="q-help">` `SEARCH_HELP`, and `<div class="find-row">` holding `<input id="q" type="search" placeholder="SEARCH_PLACEHOLDER" autocomplete="off" aria-describedby="q-help">` and `<button type="button" class="download find-button" id="find">` `FIND_BUTTON`; then `<p class="search-hint">` `SEARCH_HINT`, `<p class="search-none" hidden>` `SEARCH_NONE`, `<p class="result-count" id="result-count" aria-live="polite">` (empty), `<div id="results">` (empty), and `<p class="quiet-facts">` `QUIET_FACTS` with `{macos}` = `MIN_MACOS`. No `<form>`: nothing is submitted.
   - `<figure class="outcome">`, the Outcome_Picture: two `div.outcome-item`, each a `div.sheet` with `aria-hidden="true"` and a `span.sheet-caption` (`SHEET_NOW`, `SHEET_AFTER`), an arrow `span.outcome-arrow` with `aria-hidden="true"` between them, and `<figcaption>` `OUTCOME_CAPTION`. The printed sheet holds a CSS mark and empty `span.sheet-line` elements. No `<img>`.
2. `<section class="how">`: `<h2>` `HOW_HEADING`, then `<ol class="how-list">` with one `<li>` per `HOW_STEPS` entry: `<strong>` title, `<span>` text. Four cards in a row on wide screens, one column below 760px.
3. `<section class="model-lists">`: `<h2>` `MODELS_HEADING`, then one `<details class="brand">` per manufacturer, over all Data_Files, in the order of `(manufacturer.casefold(), manufacturer)`, closed: `<summary>` `BRAND_SUMMARY`, then `<ul class="model-list">` with one `<li data-download="<Package link>" data-tested="<tested line>"><a class="model-name" href="<slug>.html">` per served model, in `model_name` order, ties by `driver.id` (2.6, 2.18). `data-download` is the href of the Model_Page download button (Requirement 5); `data-tested` is the sentence of the Model_Page tested line, `PRINTED` or `NOT_REPORTED`, without `TESTED_LABEL`. No item and no Fold carries `hidden` (4.10). After the brand Folds, in the same section, the excluded-model Fold of 2.7 when there is an entry with `printer` `true`. A model with a Maker_Fix sits under its corrected maker.
4. `<section class="card good">`: `<h2>` `GOOD_HEADING`, then `<ul>` with three `<li>` (2.19). The first is made from the shown Print_Reports of all drivers: the distinct model names with a shown Print_Report, sorted, each with the major macOS version of its latest shown report. None gives `GOOD_PRINTED_NONE`; one gives `GOOD_PRINTED_ONE`; more give `GOOD_PRINTED_MANY` with `{count}` the number and `{models}` the `GOOD_PRINTED_ITEM` of each, joined with "; ". Then `GOOD_MACS` and `GOOD_ONLY_PRINTING`.
5. `<section class="maker">`: `<h2>` `MAKER_HEADING`, `<p>` `MAKER_TEXT`, then per driver in `driver.id` order a `<div class="credit">` with `<p>` `DRIVER_CREDIT` and the Fold `CREDIT_FOLD` holding `<p>` `LICENCE_LINE` and `<p>` `SOURCE_LINE` with a link to `driver.source` (2.8).
6. `<details class="familiar">`: `<summary>` `FAMILIAR_HEADING`, then one `<li>` per `FAMILIAR_ITEMS` entry with the item text and `<span class="familiar-source">` with its source and date, as a link when the item has a URL, then `<p class="familiar-note">` `FAMILIAR_NOTE` (2.12).
7. The Build_Block `<section class="card build-block">`, last: `<h2>` `HOME_BUILD_HEADING`, `<p>` `HOME_BUILD_TEXT`, `<p>` with `<a class="build-link" href="build-it-yourself.html">` `HOME_BUILD_LINK` (2.13, 9.5). No button. There is no other link to the Build_Page on the Home_Page.
#### Model_Page (`<slug>.html`)

Inside `<main>`, in this order (Requirement 3.19):

1. `<nav>` with a link to `index.html` (text `SITE_NAME`) and the manufacturer as plain text; `<h1>` `MODEL_HEADING`; `DEVELOPMENT` for a development build.
2. Card "Is this for you?": `<h2>` `FOR_YOU_HEADING`, then `FOR_YOU` (3.2 order). The card holds nothing else: the tested line and the Vendor_Notes are outside it.
3. The tested line `<p class="tested">`: `TESTED_LABEL` in its own element (`<span class="tested-label">`), then `PRINTED` or `NOT_REPORTED` (3.23, 3.4, 3.5). Then `<p class="macos-support">` `MACOS_SUPPORT` when the driver has a shown Print_Report, else `MACOS_SUPPORT_UNINSTALLED` (3.3), the second quiet line. Then each Vendor_Note as `VENDOR_NOTE` (3.6), also outside the card. The tested line and the macOS support line use the small size and the quiet colour.
4. `<a class="download" href="<Package link>">` `DOWNLOAD_BUTTON`, then one line `DOWNLOAD_LINE` with `{size}` = `format_size(package.size)` (3.20). This file line is the only line under the button. Only the Package gets a button; its href follows Requirement 5.
5. Install: `<p class="bin-note" id="install">` `BIN_NOTE` (the anchor the Result_Card's download button leads to, 2.18), then `INSTALL_STEPS` as one `<ol>`; each step's sub-steps as a nested `<ol>`; every step and sub-step its own `<li>` (3.2, 3.10). `WHY_BLOCKED` is a `<p>` inside step 1, before its sub-steps (3.21). Step 2 holds `{use_name}` as `<span class="use-name">` (3.1) and is followed, inside its `<li>`, by the Fold `BY_HAND_SUMMARY` with `CHOOSE_BY_HAND_STEPS`. Each screenshot is an `<img>` at the end of its sub-step's `<li>` (3.10).
6. Card: `<h2>` `NOT_DONE_HEADING`, `NOT_DONE` (3.7).
7. Removal: `<h2>` `REMOVAL_HEADING`; `REMOVAL_TRIED` or `REMOVAL_UNTRIED` outside the Fold (3.17, 3.18); the Fold `REMOVAL_SUMMARY`, `{count}` the number of removal steps, with the steps as one `<ol>` (3.12 to 3.15), then `<p>` `REMOVAL_LEFT`.
8. The Fold `TECH_SUMMARY`, in this order: first each Driver_Note as `<p class="driver-note">` with the escaped sentence, in file order (the human chose the top of this Fold over a place outside any Fold: the notes are for someone who reads the details); then `<p><a class="source-link" href="<Source_Archive link>">` with `SOURCE_LINK` and the Source_Archive size from `format_size` (3.24), with the href of Requirement 5; driver name, credit, licence identifier (3.11); when `maker_fix_reason` is not `null`, `<p class="maker-fix-line"><span class="maker-fix-label">` `MAKER_FIX_LABEL` `</span> <span class="maker-fix">` the escaped reason `</span></p>` (3.26); the link to `driver.commit_url` (3.9); for the Package and the Source_Archive the file name as plain text, the size from `format_size` and the SHA-256, with no byte count (3.8); `<h3>` `FILES_HEADING`, `{count}` the number of `installed` paths, with one `<li class="path">` per path in `installed` order; then `SOURCE_NOTE` with `/Library/Printers/Resurrect/<id>/SOURCE.txt` (3.16); last the plain text link `<p class="build-model"><a class="build-link" href="build-it-yourself.html">` `MODEL_BUILD_LINK` (3.25, 9.5), no button. This is the only link to the Build_Page on a Model_Page. The path list is the only place the full paths appear, apart from the SOURCE.txt path in `SOURCE_NOTE` (3.22).

When a placeholder is filled in a Fixed_Text or step text, the value is escaped first; `{use_name}` is wrapped in `<span class="use-name">`. `{model_name}` in a heading is plain escaped text, not a `model-name` element, so the read-back of Property 1 has one element per value.

#### Build_Page (`build-it-yourself.html`)

`pages.build_page(repository)` renders the Build_Page. It has the common head (same CSP, `lang="en"`), the header bar, a `<main>` and the footer, and no script. Inside `<main>`, in this order:

1. `<h1>` `BUILD_HEADING`.
2. `<p>` `BUILD_INTRO`. Its second sentence, "Everything on this site is made from public code", holds once the repository is public. The repository becomes public before publishing (task 15), so the sentence is true on the published site. In the local view before that, the repository link may not resolve.
3. `<h2>` `BUILD_FOR_HEADING`, then `<ul>` with two `<li>`: `BUILD_CASE_OWN`, then `BUILD_CASE_NEW`. The cases start in lower case and end in ";" and "." because they finish the sentence of the subheading.
4. `<h2>` `BUILD_HOW_HEADING`, then `<ol>` with two `<li>` (9.1, 9.2):
   1. When `repository` is given, `BUILD_STEP_REPO` with `{link}` = `<a href="<Repository_URL>" target="_blank" rel="noopener noreferrer">` and the escaped Repository_URL as the link text. The URL is written as given; nothing is appended. Without `repository`, `BUILD_NO_REPO` in this place.
   2. `BUILD_STEP_README`. The page does not repeat the build steps; it points to the README, so the page and the README cannot drift apart (task 14 keeps the README current). Each claim of the sentence is tied to the builder: "shows every command before it runs" is installer-builder Requirement 7.4 ("THE Builder SHALL print every external command before it runs it"); "never asks for your password" is installer-builder Requirement 5.1 (the Builder stops when it runs as root) with the stop text `ROOT_MESSAGE` = "do not run the builder as root or with sudo" in `resurrect/builder/__main__.py`. If either of these changes, this sentence changes with it.
5. `<p>` `BUILD_POWER`, one of the two places on the site that name Kiro (9.6).
6. `<p>` `POWER_LINK` with `{link}` = a link to `<Repository_URL without a trailing />/tree/main/power`, opened in a new tab and with that URL as its text; without `repository`, `BUILD_NO_REPO` in this place (9.8). The human chose this one line over install steps on the page.

The page no longer says that installers built by others are not published here. The rule itself stays in `product.md`: the site hosts only files the maintainers built.

The Build_Page is a function of `repository` only. With no `--repository` the page is the same bytes every run.

#### Search script
`script.SEARCH_SCRIPT` is a fixed text written to `search.js` byte for byte. It is built once, when `script.py` is imported, from a template and the constants `DOWNLOAD_BUTTON`, `RESULT_STEPS`, `RESULT_MANY`, `RESULT_TOO_MANY` and `SEARCH_EMPTY` of `texts.py`, each written as a JavaScript string with `json.dumps`, and the result limit 8. It is never built from a Data_File or Reports_File value (Requirement 4.3); the per-model values reach it only through the page. It uses no framework, starts with `"use strict"`, and uses `addEventListener`. It does not use `innerHTML`, `outerHTML`, `document.write`, `eval`, `Function(`, `fetch`, `XMLHttpRequest`, `WebSocket`, `sendBeacon`, `import`, `localStorage`, `sessionStorage` or `document.cookie`, and holds no `http:` or `https:`. It builds elements with `createElement` and `textContent` only. It reads only the page; it stores nothing and sends nothing.
On load it reads every `details.brand ul.model-list > li`: the text and `href` of its `a.model-name`, and its `data-download` and `data-tested`. It removes `hidden` from the search block and sets `hidden` on the hint. The query and each model name are normalised: lower case, then everything except `a`-`z` and `0`-`9` removed.
- On each `input` event, and when the button is clicked, the results are shown again. A model matches when its normalised name contains the normalised query. When exactly one model's normalised name equals the query, only that model matches.
- One match: one Result_Card `div.result-card` with `p.result-name` (the model name), `p.result-status` (the `data-tested` text), and `p.result-actions` with `a.download` `DOWNLOAD_BUTTON` to `data-download` and a plain link `RESULT_STEPS` to the Model_Page. The download button also starts the download and then takes the same tab to `<Model_Page>#install`: on its `click` event, without stopping the default action, the script calls `window.location.assign` after 500 ms. So that leaving the page does not stop the download, a download link to another host opens in a new tab (below), and one to the page's own host gets the `download` attribute, which downloads the file without leaving the page. Whether every browser keeps the download when the tab moves on is not covered by a test; the human checks it in the local view and on the published site. A link to another host than the page's own gets `target="_blank"` and `rel="noopener noreferrer"`, as the `https://` links on the pages (4.13); the script compares host names, because `search.js` may hold no `https:` (4.9).
- Several matches: `ul.match-list` with one `button.match-pick` per match, at most 8, each with the model name and no other text. Clicking one puts its name into the field and shows its Result_Card. `p.result-count` shows `RESULT_MANY`, or `RESULT_TOO_MANY` when more than 8 match.
- No match: `p.search-none` loses `hidden`.
- Empty query: no results, no count line. The button with an empty field shows `SEARCH_EMPTY` in `p.result-count`. The button always puts the cursor in the field.
The brand Folds are not changed by the search.
Without the script, or with scripts turned off, the search block stays hidden, the hint shows, the brand Folds stay closed, and every model is linked in the HTML (Requirement 2.11, 4.10). The script's behaviour in a browser is not covered by an automated test, because the tests run no JavaScript; the tests check the static rules above, the data attributes, and the strings in the script, and the human sees the behaviour in the local view.
#### Look

`style.css` is the constant `STYLESHEET`, in `style.py` and imported as `pages.STYLESHEET`. It holds no URL, no `url(`, no `@import`, no `@font-face` (Requirement 4.9). The look takes the layout, spacing, type sizes and feel of a page the human likes (a macOS window card on a light grey page), in our own colours, copying nothing one to one. Description:

- A content column about 840px wide, centred. System font stack (`-apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, sans-serif`), line height about 1.5.
- A top row outside the card: on the left the mark, followed by the site name `SITE_NAME` in bold, in the h2 size; on the right `SITE_LINE` as a muted line in the small size. No dark header bar. The sizes are those of "Font sizes" below.
- The mark: four upright bars side by side, in this order cyan `#00A3D9`, magenta `#D6247F`, yellow `#F2C200`, and the text colour (`#14181C` in light mode, `#E8EDF1` in dark mode). Drawn with CSS only (for example one element with a `linear-gradient` of four hard stops), no image. The two-stripe mark is gone.
- The content sits in one large card styled like a macOS window: card body, a thin border in the lines colour, corner radius about 12px, a shadow in the lines colour or none; a title bar about 38px high in the title-bar colour with three small circles in the lines colour on the left and the window title in grey text of the small size next to them; body padding about 28px. The window title is `SITE_NAME` on the Home_Page, the `model_name` on a Model_Page, and `BUILD_HEADING` on the Build_Page.
- Type inside the card: the sizes of "Font sizes" below; headings bold in the text colour; lists with generous spacing. Links use the accent colour and are underlined.
- The download button: large (at least 48px high), accent background with the text-on-accent colour, bold text in the body size, full width on narrow screens, and a visible focus outline. The download buttons (on a Model_Page and in a Result_Card) and `FIND_BUTTON` are the only buttons in this style. The model choices of `match-list` are plain text buttons in the accent colour.
- The First_Screen, the Outcome_Picture, the four `how-list` cards, the Result_Card and the `match-list` follow the human's approved prototype in order, texts and behaviour, built in this stylesheet's own rules: only the colours of the table, only the four font sizes, and no image. The tested line, the macOS support line and the file line under the button are small and quiet.
- The build link (`build-link`): a plain text link in the accent colour, underlined, with no background, no border and no minimum height, in the body size.
- The Build_Block: a plain card in the normal card style (`card`), like the FOR_YOU and NOT_DONE boxes, with its own heading, text and the build link. No soft accent background and no button.
- The FOR_YOU and NOT_DONE boxes: the page background with a border in the lines colour.
- Brand Folds: each summary is a clear, clickable line; the model list inside in two or three columns on wide screens and one on narrow screens.
- Folds with a clear, clickable summary line.
- The development line uses the text colour with a border in the text colour; no warning colour of its own.

Colours. These are the only colours in the stylesheet besides the mark colours `#00A3D9`, `#D6247F` and `#F2C200`. Each is written as six-digit hex; the stylesheet has no `rgb(`, `rgba(`, `hsl(` or `hsla(` and no named colour. The keywords `inherit`, `currentColor` and `transparent` are allowed, because they add no colour. Text contrast must be at least 4.5:1 for text on its background, in both modes.

| Use | Light | Dark (`prefers-color-scheme: dark`) |
|---|---|---|
| page background | `#F3F5F7` | `#0F1418` |
| cards and window | `#FFFFFF` | `#171D22` |
| text (and the fourth bar of the mark) | `#14181C` | `#E8EDF1` |
| quiet text | `#5B6670` | `#9AA6B0` |
| lines | `#D5DBE0` | `#2B343C` |
| accent (button, links) | `#0B6FA4` | `#4DB3E6` |
| text on the accent | `#FFFFFF` | `#06202E` |
| window title bar | `#E7EBEF` | `#1E252B` |

The soft accent background (`#E1F0F8`, `#13303F`) is gone with the soft-accent card; nothing else used it, so the stylesheet no longer holds it.

Test idea: the set of hex colour values in `STYLESHEET`, compared without regard to case, is exactly the set of this table plus the three mark colours, and the stylesheet holds none of `rgb(`, `rgba(`, `hsl(`, `hsla(`.
- Visible focus outlines on links, summaries and the input.
- `[hidden] { display: none !important; }`, so no rule shows a hidden element.
- Narrow screens: the card goes edge to edge with smaller padding.
- No images loaded from outside and no external resources. An `<img>` is allowed only under Requirement 4.11; the only ones are the screenshots of "Images".

Font sizes. This rule belongs to the look and has no requirement of its own. The stylesheet uses exactly four font sizes, all in `px`:

| Use | Size |
|---|---|
| `h1`, on every page | 26px |
| `h2`, on every page, and the site name in the top row | 21px |
| body: all running text, lists, install steps, cards, Fold summaries and Fold content, brand Folds and model lists, the search field, the download button, the build links, and `h3` (bold) | 17px |
| small, for quiet lines only: the tested line, the macOS support line, the file line under the download button, `QUIET_FACTS`, `SEARCH_HELP`, the Result_Card status and the count line, the sheet captions and `OUTCOME_CAPTION`, the text of the credit block, `SITE_LINE` in the top row, the window title, and the meta lines inside a Fold (the size and SHA-256 lines, the installed paths, `SOURCE_NOTE`) | 15px |

Each heading level has one size, used the same way on every page and in every block. No rule changes a heading's size. Every text not named as small is body size, for example the search hint, the breadcrumb `nav`, the familiar items with their sources, `FAMILIAR_NOTE`, the Vendor_Notes and the development line. Monospace text (`code`, `.path`) takes the size of its line. The sizes are the same on narrow screens. `font: inherit` on the input adds no size and is allowed. No `em`, `rem`, `%` or keyword sizes.

Test idea: the set of `font-size` values in `STYLESHEET` is exactly `26px`, `21px`, `17px` and `15px`, and the stylesheet has no `font:` shorthand other than `font: inherit`.

Whether the site looks finished is judged by the human in the local view (tasks 10.4 and 12.2), not by a test.

#### Images

The image rule (Requirement 4.11) keeps the policy while screenshots are shown: an `<img>` is allowed only when its `src` is a relative file name of the site (no scheme, no leading `//`, no leading `/`, no `..` segment) that names a file the site contains, and only with a non-empty `alt`. The CSP gains `img-src 'self'` (Requirement 4.8) so a site image loads and nothing else does.

Screenshots (task 13.10). The human took them in the real check on macOS 26.5.2, cropped them and checked that nothing private is in them. They are PNG files in `resurrect/site/screenshots/`, named `screenshot-<what it shows>.png`, and the Generator writes them into the top of the site under the same names, so each `src` is a plain file name. `pages.SCREENSHOTS` lists `(step, sub-step, file name, alt text)`; the alt texts are `texts.ALT_*`. Every Model_Page shows the same three:

| After sub-step | File | Alt text |
|---|---|---|
| 1.1 | `screenshot-not-opened.png` | `ALT_NOT_OPENED` |
| 1.2 | `screenshot-open-anyway-line.png` | `ALT_OPEN_ANYWAY_LINE` |
| 1.3 | `screenshot-open-anyway-question.png` | `ALT_OPEN_ANYWAY_QUESTION` |
The screenshots show a Mac set to British English (Bin) and no model name. Each `<img>` has `width` and `height` set to half the pixel size in the PNG header, because the screenshots were taken at two pixels per point; `style.css` limits images in the steps to the width of the column. The names join the `files` set of `check_page` and the reserved file names.

#### Site icon

The browser tab icon is the same four-bar mark, as two files of the site itself, in `icon.py` (Requirement 2.14). Both are 64 by 64 units with a transparent background. The bars are 12 wide and 56 high, at x = 2, 18, 34 and 50, y = 4, square corners, in the order cyan `#00A3D9`, magenta `#D6247F`, yellow `#F2C200`, text colour.

`ICON_SVG` is a fixed text, never built from data:

```
<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 64 64">
<style>.k{fill:#14181C}@media (prefers-color-scheme: dark){.k{fill:#E8EDF1}}</style>
<rect x="2" y="4" width="12" height="56" fill="#00A3D9"/>
<rect x="18" y="4" width="12" height="56" fill="#D6247F"/>
<rect x="34" y="4" width="12" height="56" fill="#F2C200"/>
<rect class="k" x="50" y="4" width="12" height="56"/>
</svg>
```

The `xmlns` value `http://www.w3.org/2000/svg` is the name of the SVG namespace, not a load. `check_assets` allows exactly the attribute `xmlns="http://www.w3.org/2000/svg"`: it removes each occurrence of that exact text and then stops on `http:` or `https:` in the rest. It also stops on `url(`, `@import`, `@font-face`, `<script` and `href` in `icon.svg`, without regard to case (Requirement 4.9).

`icon_png()` returns the PNG: the 8-byte signature, then the chunks `IHDR` (64 by 64, bit depth 8, colour type 6 RGBA, compression 0, filter 0, interlace 0), one `IDAT` and `IEND`, each with its CRC from `zlib.crc32`, packed with `struct`. Each row is filter byte 0 and then 64 RGBA pixels: the bar colours with alpha 255, the fourth bar `#14181C`, every other pixel `00000000`. The rows are compressed with `zlib.compress(data, 9)`. Standard library only; no time, no random value, so the bytes are the same on every run (Requirement 2.9).

Every page links both files (Requirement 4.12). The CSP `img-src 'self'` covers the icon. Whether Safari shows the SVG icon is not known; the human checks in her browser in the local view. `icon.svg` and `icon.png` are in the `files` set of `check_page`, like the other site files.

Each page is a function of its inputs only: no date, no time, no random value, no absolute path of the building Mac.

### Banned_Phrase matching

`checks.BANNED` holds the list from the requirements glossary, in lower case, each with single spaces.

`checks.find_banned(text)`: `normal = " ".join(text.split()).lower()`. `str.split()` with no argument splits on every run of Unicode whitespace. The result is the first entry of `BANNED` that is a substring of `normal`, or `None`.

`checks.page_text(html)`: an `html.parser.HTMLParser` subclass with `convert_charrefs=True` collects every `handle_data` chunk, including `<title>`, and joins them with one space. Joining with a space means a phrase split over two elements still matches, as a reader would see it. Attribute values are not page text.

A Vendor_Note is checked with `find_banned(sentence)` in step `reports` (Requirement 1.9). Every page is checked with `find_banned(page_text(html))` in step `pages` (Requirement 4.4). "needs no driver" matches no entry (Requirement 4.7).

`checks.check_page(name, html, files)` also parses the page and stops on an attribute whose name starts with `on` in any case, or an attribute value that starts with `javascript:` in any case after leading whitespace (Requirement 4.3). Scripts: a Model_Page and the Build_Page stop on any `script` start tag. The Home_Page stops unless it has exactly one `script` element whose attributes are exactly `src="search.js"` and `defer` (no value), in that order, with no content between the start and end tag. Every page stops unless the first start tag after `<meta charset="utf-8">` is the Content-Security-Policy `<meta>` of Requirement 4.8, with `http-equiv` and `content` exactly as given there (now including `img-src 'self'`) and no other attribute.

Images (Requirement 4.11): `check_page` stops on an `<img>` whose `alt` is missing or empty, or whose `src` has a scheme (contains `:` before any `/`), starts with `//`, starts with `/`, holds a `..` segment, or names a file not in `files`. `files` is the set of file names the Generator writes into the site (pages, `style.css`, `search.js`, and the Package and Source_Archive copies when local). The page code writes no `<img>` today; the check is the safety net for when screenshots are added (task 13).

`checks.check_assets(stylesheet, script, icon_svg)` stops when `style.css` or `search.js` holds `http:`, `https:`, `url(`, `@import` or `@font-face`, or when `search.js` holds one of the banned API names of "Search script" (`innerHTML`, `outerHTML`, `document.write`, `eval`, `Function(`, `fetch`, `XMLHttpRequest`, `WebSocket`, `sendBeacon`, `import`, `localStorage`, `sessionStorage`, `document.cookie`), or when `icon.svg` breaks the rule of "Site icon". The step `pages` runs `check_assets(STYLESHEET, SEARCH_SCRIPT, ICON_SVG)` once (Requirement 4.9).

Links (Requirement 4.13): `check_page` reads every `<a>` start tag. It stops when an `href` starting with `https://` has no `target` with the value `_blank`, or no `rel` with the value `noopener noreferrer`. It stops when a relative `href` (no scheme, no leading `//`, no leading `/`) has a `target` attribute. The page code writes these attributes through one helper; the check is the safety net that tests rely on.

`check_page` also stops unless the page holds exactly three `<link>` elements: the stylesheet link and the two icon links of Requirement 4.12, with exactly those attributes in that order (Requirement 4.9, 4.12). The page code never writes anything else; the checks are the safety net that tests rely on.

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system-essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

The prework combined these criteria: 1.7, 1.8, 3.4 and 3.18 use one selection function; 3.13, 3.14, 3.16 and 3.22 use one removal function and one path list; 4.1 and 4.2 are one round trip; 4.8 and 4.10 are checked on the same generated sites.

### Property 1: Escaping round trip

For any model name, "Use" name, excluded-model reason (of an entry with `printer` `true`), maker-fix reason, installed path and Vendor_Note sentence, including `&`, `<`, `>`, `"`, `'` and non-ASCII characters, the text that `html.parser` reads back from the element with the matching class on the generated page equals the input value.

**Validates: Requirements 4.1, 4.2, 3.1, 3.6, 3.26**

### Property 2: Only the fixed search script

For any Data_File and Reports_File values, including strings such as `<script>`, `onload=` and `javascript:`: no Model_Page has a `script` element; the Home_Page has exactly one `script` element, `<script src="search.js" defer></script>` with no content; no page has an attribute whose name starts with `on` in any case or an attribute value that starts with `javascript:` in any case after leading whitespace; and `search.js` equals `SEARCH_SCRIPT` byte for byte.

**Validates: Requirements 4.3**

### Property 3: Banned phrases are found after whitespace and case changes

For any text, `find_banned` returns an entry exactly when a reference check finds that entry: collapse each run of whitespace to one space, lower the case, search. For any entry of `BANNED` written with random letter case and random runs of whitespace between its words, embedded in any text, `find_banned` finds an entry, and a Vendor_Note or page holding it makes the Generator stop.

**Validates: Requirements 1.9, 4.4, 4.7**

### Property 4: Slug characters

For any model name, `slug(name)` contains only `a`-`z`, `0`-`9` and `-`, does not start or end with `-`, has no `--`, and `slug(slug(name)) == slug(name)`. When the slug is empty or `index`, the Generator stops and writes no file.

**Validates: Requirements 2.3, 2.5**

### Property 5: Slug clashes stop

For any two model names with the same slug, in one Data_File or in two, the Generator exits 1, the stop line names both models and their drivers, and the output folder is unchanged.

**Validates: Requirements 2.4, 1.13**

### Property 6: Determinism

For any valid set of Data_Files and Reports_Files, two runs into two empty folders give the same set of file names, with the same bytes in each file.

**Validates: Requirements 2.9**

### Property 7: Shown reports and their sentences

For any list of Print_Reports and Removal_Reports with random dates, macOS versions and SHA-256 values, the shown reports are exactly those whose SHA-256 equals the Package SHA-256, one line is printed for each other report, and the sentence is `PRINTED` (or `REMOVAL_TRIED`) filled from the shown report with the latest date, or `NOT_REPORTED` (or `REMOVAL_UNTRIED`) when none is shown. For any date, `format_date` gives day without leading zero, English month, four-digit year, and parsing it back gives the same date.

**Validates: Requirements 1.7, 1.8, 3.4, 3.5, 3.17, 3.18**

### Property 8: Removal steps by folder

For any `installed` list of absolute paths, `removal_steps` gives the printer step first, then one step per distinct folder in the order of first appearance. The settings-folder step carries the number of paths in that folder. The `/Library/Printers/Resurrect/<id>/` step selects the folder `<id>`. On the rendered Model_Page, every path of the list appears exactly once as an element with the class `path`, in the technical Fold, and no step text holds a full installed path.

**Validates: Requirements 3.12, 3.13, 3.14, 3.15, 3.16, 3.22**

### Property 9: Release links

For any accepted Release_Base, with any number of trailing `/`, any Release_Tag and any file name, the link is the base without trailing `/`, then `/`, then the quoted tag, then `/`, then the quoted file name, with exactly one `/` between parts. For any value that is not `https` with a host name, or that has a query or fragment, the type function rejects it.

**Validates: Requirements 5.3, 5.4**

### Property 10: Data_File checks name the field

For any valid Data_File and any field path from the table in "Data_File", removing that field or giving it a value outside its rule makes the Generator exit 1 with a stop line naming the file and that field path. This includes `driver.commit` not being 40 lowercase hex, `driver.source` or `driver.commit_url` not being an `https://` URL with a host name, `driver.commit_url` holding `{commit}` or lacking `driver.commit`, `format` other than 2 (including 1), a `models[i].maker_fix_reason` that is missing, empty or neither text nor `null`, and an `excluded[i].printer` that is missing or not `true` or `false` (for example `0`, `"false"` or `null`).

**Validates: Requirements 1.3, 1.10, 1.13, 1.14**

### Property 11: Reports_File checks name the entry and field

For any valid Reports_File, any entry and any key of it, removing the key, giving it a value outside its rule, or adding an unknown key makes the Generator exit 1 with a stop line naming the file, the list, the position and the key.

**Validates: Requirements 1.5, 1.13**

### Property 12: Private_Text stops and spares normal text

For any free-text report field holding a synthetic example of a kind of Private_Text (home path, IPv4, IPv6, MAC address, `.local` host name, email, UUID, serial-number-like word), the Generator exits 1 with a stop line naming the file, the entry position, the field and the kind, and not the matched text. For any model name such as "DCP-1610W" or "ML-2010" and any plain English sentence with dates and macOS versions, `find_private` returns `None`.

**Validates: Requirements 1.11, 1.12, 1.13**

### Property 13: Policy line and models without the script

For any valid set of Data_Files, every generated page parses with `html.parser`, and the first start tag after `<meta charset="utf-8">` is the Content-Security-Policy `<meta>` of Requirement 4.8. With the `<script>` element removed from the Home_Page, the page still holds one `a.model-name` per served model, with the model name as text and `<slug>.html` as `href`, inside the `details.brand` of its manufacturer. Each `details.brand` has no `open` attribute and its summary is `BRAND_SUMMARY` filled with its manufacturer and its number of served models. No brand Fold and no model item carries `hidden`, and the page shows `SEARCH_HINT`.

**Validates: Requirements 4.8, 4.10, 2.6, 2.11**

### Property 14: Size text

For any integer size 0 or more, `format_size(size)` ends in " KB" when the size is below 1048576 and in " MB" from 1048576 on. A KB value is an integer; an MB value has exactly one decimal. The shown value is the smallest step at or above the true size: for KB, `n` with `(n - 1) * 1024 < size <= n * 1024` (and `n = 0` for size 0); for MB, `m` tenths with `(m - 1) * 104857.6 < size <= m * 104857.6`.

**Validates: Requirements 3.8, 3.20**

### Property 15: The printed point names each printed model once
For any set of shown Print_Reports over the synthetic models, the first Good_To_Know point names each model that has one exactly once, as `the <model>, on macOS <major>`, names no other model, and is `GOOD_PRINTED_NONE` when there is none.
**Validates: Requirements 2.19**

### Property 16: Driver_Notes read back
For any list of Driver_Note sentences, including `&`, `<`, `>`, `"`, `'` and non-ASCII characters, the `driver-note` elements of a Model_Page read back, in order, equal the sentences.
**Validates: Requirements 1.15, 3.27, 4.2**

## Error Handling

Exit status as in the builder: 0 on success, 1 when the work stops, 2 for invalid arguments (argparse).

When the work stops, standard error gets exactly one line, `Stopped at <step>: <reason>.` Any newline in the reason is replaced by a space, so it stays one line (Requirement 6.4). With `--debug`, the traceback follows that line; without it, no traceback (6.5). An exception that is not a `Stop` gives `Stopped at <step>: <exception text>.`, with the text's whitespace collapsed. No "Run again with --debug" line follows, because 6.4 allows one line. Ctrl-C gives `Stopped by Ctrl-C.` and exit 1.

Stop reasons, by step (`<path>` is the path as given or as built from `--recipes`):

| Step | Reason |
|---|---|
| `output` | `<out> is a symbolic link. Choose another --out` |
| `output` | `<out> exists and is not a folder. Choose another --out` |
| `output` | `<out> is not empty and was not written by the site generator. Choose another --out or empty it yourself` |
| `output` | `cannot write <path>: <error>` |
| `data file` | `<path> does not exist` |
| `data file` | `<path> is not valid JSON: <message> at line <n>` |
| `data file` | `<path>: the field <field> is missing or not valid` |
| `data file` | `<path> and <path> are both for driver <id>` |
| `data file` | `<path> is a development build and cannot be published with --release-base` |
| `data file` | `<file> named in <path> is not next to it` |
| `data file` | `the SHA-256 of <folder>/<file> does not match <path>` |
| `reports` | `<path> is not valid JSON: <message> at line <n>` |
| `reports` | `<path>: the field <field> is missing or not valid` |
| `reports` | `<path>: <list>[<i>] has the unknown field <key>` |
| `reports` | `<path>: <list>[<i>] names the model "<name>", which the package of <id> does not serve` |
| `reports` | `<path>: vendor_notes[<i>] for "<name>" contains the banned phrase "<phrase>"` |
| `reports` | `<path>: <list>[<i>] field <field> contains a <kind>` (an before IPv4 address, IPv6 address and email address) |
| `pages` | `the models "<a>" (<id a>) and "<b>" (<id b>) both have the slug <slug>` |
| `pages` | `the model "<a>" (<id>) gives an empty slug` |
| `pages` | `the model "<a>" (<id>) gives the slug <slug>, which is reserved` (for `index` and `build-it-yourself`) |
| `pages` | `the installed path <path> is in the settings folder but does not start with Resurrect-<id>-` |
| `pages` | `<page> contains the banned phrase "<phrase>"` |
| `pages` | `<page> contains a script element`, `<page> contains the event attribute <name>`, `<page> contains a javascript: link` |
| `pages` | `index.html must have exactly one script element, <script src="search.js" defer></script>` |
| `pages` | `<page> lacks the Content-Security-Policy line after <meta charset>, or it differs` |
| `pages` | `<page> has an image with no alt text`, `<page> has an image whose src <src> is not a site file` |
| `pages` | `style.css loads something external: <reason>`, `search.js loads something external: <reason>`, `search.js uses the banned name <name>`, `icon.svg loads something external: <reason>`, `icon.svg uses the banned name <name>` (for `<script` and `href`) |
| `pages` | `<page> must have exactly the stylesheet link and the two icon links` |
| `pages` | `<page> has the https:// link <href> without target="_blank"`, `<page> has the https:// link <href> without rel="noopener noreferrer"`, `<page> has the site link <href> with a target` |
| `output` | `bad or repeated site file name: '<name>'` (a Package or Source_Archive named like a site file; see "Output folder") |

Argument errors (exit 2, from argparse): no Data_File (`the following arguments are required: data-file`, Requirement 1.2), an unknown option, a bad Release_Base and a bad `--repository` (see "Release links"), and `--repository is required with --release-base` when `--release-base` is given without `--repository` (Requirement 9.4).

Lines on standard output while the work goes on:

- `No reports for <id>: <path> does not exist.` (Requirement 1.4)
- `Left out a print report for <model> on <date>: its SHA-256 <sha> is not the package SHA-256.` (1.7)
- `Left out a removal report for <id> on <date>: its SHA-256 <sha> is not the package SHA-256.` (1.8)

The success summary (Requirement 6.6), pages in the order `index.html`, `build-it-yourself.html`, then model pages by slug:

```
Site written to build/site:
  index.html
  build-it-yourself.html
  brother-dcp-1610w-series.html
  ...
Download links point to copies in build/site.
```

With a Release_Base the last line is `Download links point to <base without trailing />/.`

## Testing Strategy

Tests are in `tests/test_site_*.py` and run with `.venv/bin/python -m unittest`. They need no network, no printer and no `sudo`. Inputs are built in temporary folders: a Data_File as a dict written with `resurrect.builder.data.dumps`, small byte strings as the Package and the Source_Archive with their real SHA-256, and a Reports_File. Tests call `main([...])` with `--out` and `--recipes` in the temporary folder and capture standard output and standard error.

The tests run no JavaScript. The search filtering and the look are checked by the human in the local view (tasks 10.4 and 12.2).

Property tests use `hypothesis`, one test per property above, each with `@settings(max_examples=100)` or more and a comment `# Feature: website, Property <n>: <title>`. Page text is read back with `html.parser`, never with string search on raw HTML, except for the script checks.

Example tests:

- Every stop and every printed line in "Error Handling", with exact text and exit status (Requirement 6.7, 1.13); after each stop the output folder is byte for byte as before.
- No Data_File, unknown option, bad Release_Base: exit 2, nothing read or written (1.2, 6.3).
- Missing Reports_File: one line, pages with `NOT_REPORTED` and `REMOVAL_UNTRIED` (1.4).
- A Print_Report or Vendor_Note for an excluded model stops (1.6).
- A bad `driver.commit`, a `driver.source` or `driver.commit_url` that is not https with a host, a `commit_url` holding `{commit}` or missing `driver.commit`: each stops naming the field (1.10).
- Each kind of Private_Text in a free-text field stops naming the kind and not the text; "DCP-1610W", "ML-2010" and a plain sentence with a date and a macOS version do not stop (1.11, 1.12).
- Only the given Data_Files and their Reports_Files are read: a second recipe folder with a broken `reports.json` does not stop the run (1.1).
- Files written: `index.html`, one page per served model, none for an excluded one, `style.css`, `search.js`, `icon.svg`, `icon.png`, the mark, and the copies when local (2.1, 2.2, 5.2).
- Home_Page: the sections in the order of 2.17 and "Home_Page"; `HOME_HEADING`, `HOME_LEAD`, the hidden search block with its label, help line, field, placeholder and `FIND_BUTTON`, `SEARCH_HINT` shown, and `QUIET_FACTS` with `MIN_MACOS`; the Outcome_Picture with its captions and no `<img>`; the four `HOW_STEPS`; brand Folds in order, closed, each with `BRAND_SUMMARY` and its count, models in order, each item with `data-download` equal to the Model_Page download href and `data-tested` equal to the Model_Page tested sentence; the excluded-model Fold in the models section; the Good_To_Know points for none, one and two models with shown Print_Reports; the Maker section with each driver once; the familiar Fold without the Rosetta item; the Build_Block last; no Model_Page holds `QUIET_FACTS`, and each still has "Free." in `DOWNLOAD_LINE` (2.6 to 2.8, 2.10 to 2.13, 2.17 to 2.20).
- "I" voice: no string constant in `texts.py`, and no text of the generated pages, holds "we", "our", "ours" or "us" as a word, in any letter case (4.14).
- Search_Script strings: `SEARCH_SCRIPT` holds `DOWNLOAD_BUTTON`, `RESULT_STEPS`, `RESULT_MANY`, `RESULT_TOO_MANY` and `SEARCH_EMPTY` as `json.dumps` strings, the ids `q`, `find`, `results`, `result-count`, and the attribute names `data-download` and `data-tested`, and no banned API name (2.11, 4.3).
- Excluded-model filter: with excluded entries of both `printer` values over two Data_Files, the Fold lists exactly the entries with `printer` `true`, with their reasons, and `{count}` is their number; with only `printer` `false` entries, and with no excluded entries, the Home_Page has no excluded-model Fold. The model name and reason of every `printer` `false` entry are in the page text of no generated page, read with `checks.page_text`; the test inputs make those values unique, so they cannot appear for another reason (2.7, 2.16).
- Maker-fix line: a model with a `maker_fix_reason` has one `p.maker-fix-line` inside the technical Fold, after the driver credit and before the commit link, with `MAKER_FIX_LABEL` in `span.maker-fix-label` and the reason read back from `span.maker-fix`; a model with `null` has no `maker-fix-line` anywhere on its page. A model with a Maker_Fix sits in the brand Fold of its corrected `manufacturer` (3.26, 2.6).
- Data_File format 2: `format` 1 stops naming `format`; a missing or bad `maker_fix_reason` and a missing or non-boolean `excluded[].printer` stop naming the field path, with the reason text of "Error Handling" (1.14).
- Build links: the Build_Block `section.build-block` holds `HOME_BUILD_HEADING`, `HOME_BUILD_TEXT` and one `a.build-link` to `build-it-yourself.html` with `HOME_BUILD_LINK`, and no `a.download`; each Model_Page has one `a.build-link` to `build-it-yourself.html` with `MODEL_BUILD_LINK`, as the last item of the technical Fold; no other link to `build-it-yourself.html` on any page; `texts` has no `BUILD_LINK`, `KIRO_HEADING`, `KIRO_TEXT`, `KIRO_BUTTON`, `KIRO_BUTTON_MODEL` or `BUILD_KIRO` (2.13, 3.25, 9.5).
- Kiro once: over the site generated from test inputs whose values do not contain "Kiro", the text `checks.page_text` reads from all pages together contains "Kiro", in any letter case, exactly twice: once on `index.html` inside `HOME_BUILD_TEXT` and once on `build-it-yourself.html` inside `BUILD_POWER`; no class name in any page and no file name of the site contains "kiro" in any letter case; no constant in `texts.py` other than these two contains "kiro" in any letter case (9.6, 9.7).
- Colours: the set of hex colour values in `STYLESHEET` is exactly the table of "Look" plus the three mark colours, and the stylesheet holds no `rgb(`, `rgba(`, `hsl(`, `hsla(` ("Look").
- Font sizes: the set of `font-size` values in `STYLESHEET` is exactly `26px`, `21px`, `17px` and `15px`, and the only `font:` shorthand is `font: inherit` ("Look", "Font sizes").
- Site icon: `icon.svg` equals `ICON_SVG`; `check_assets` passes on it and stops on `https:`, `http://example.invalid/`, the namespace URL outside the exact `xmlns` attribute, `url(`, `@import`, `@font-face`, `<script` and `href` added to it. `icon.png` is a valid PNG: the signature, `IHDR` with 64 by 64, bit depth 8, colour type 6, correct CRCs for every chunk, `IDAT` that `zlib.decompress` reads to 64 rows of 1 + 64 * 4 bytes, `IEND` last; the four bar colours at the bar positions and alpha 0 elsewhere; two calls give the same bytes (2.14, 2.9, 4.9).
- Head: every page has the stylesheet link and the two icon links of 4.12, and no other `<link>`; `SITE_NAME` is in the top row and in the `<title>` of every page, and is the window title of the Home_Page (4.12, 2.15).
- Model_Page: the parts in the order of 3.19; the literal sentences of 3.3, 3.5, 3.7, 3.17, 3.18 and 5.6; `p.macos-support` right after the tested line and before the download button; the step lists equal the constants and each step and sub-step is its own `<li>`; `WHY_BLOCKED` inside step 1; exactly one `a.download`, linked to the Package, followed by `DOWNLOAD_LINE` as the only line before the install steps; `format_size` for 0, 1, 1024, 1025, 1048575, 1048576 and 244904 gives "0 KB", "1 KB", "1 KB", "2 KB", "1024 KB", "1.0 MB" and "240 KB", and no byte count on the page; the status sentence of 3.17 or 3.18 outside the removal Fold; the technical Fold holds, in this order, the source link, the credit, the commit link equal to `driver.commit_url` as written, both files' facts, the path list and the build link (3.1 to 3.3, 3.8 to 3.11, 3.16 to 3.22, 3.24, 3.25, 5.6).
- Every Fixed_Text in `texts.py` equals the literal text in the test, which is copied from the requirements (6.7).
- `check_assets(STYLESHEET, SEARCH_SCRIPT, ICON_SVG)` passes; it stops on each of `http:`, `https:`, `url(`, `@import`, `@font-face` in the stylesheet or the script, and on each banned API name in the script, with the reason texts of "Error Handling". `SEARCH_SCRIPT` starts with `"use strict"` and holds `addEventListener`. No generated page has a `<link>` other than the stylesheet and the two icon links (4.3, 4.9, 4.12).
- The image rule of `check_page` (4.11): a relative site file with non-empty `alt` passes; a `src` with a scheme, a leading `//`, a leading `/`, a `..` segment, a `src` naming a file not in the site, and a missing or empty `alt` each stop with the reason of "Error Handling". The CSP line of every page holds `img-src 'self'` (4.8).
- Build_Page: `build-it-yourself.html` is written and listed in the summary; it holds `BUILD_HEADING`, `BUILD_INTRO`, the `h2` `BUILD_FOR_HEADING` with a `<ul>` of `BUILD_CASE_OWN` and `BUILD_CASE_NEW`, the `h2` `BUILD_HOW_HEADING` with an `<ol>` of two steps, `BUILD_POWER`, and the power link line (9.8), in the order of "Build_Page", and has no script; with `--repository` the first step is `BUILD_STEP_REPO` with a link to the Repository_URL whose text is the Repository_URL, without it the first step is `BUILD_NO_REPO`; the second step is `BUILD_STEP_README`; `texts` has no `BUILD_OWN_MAC`, `BUILD_README`, `BUILD_ASSISTANT` or `BUILD_NOT_PUBLISHED` (9.1, 9.2). The Home_Page and each Model_Page link to it only through the build links (9.5). The slug `build-it-yourself` is reserved: a model with that slug stops (2.5).
- `--repository`: a good https value (no query, no fragment) is accepted; a bad value exits 2 with the argparse message; `--release-base` without `--repository` exits 2 with `--repository is required with --release-base`, nothing read or written (9.3, 9.4).
- The familiar section: `FAMILIAR_HEADING`, one item per `FAMILIAR_ITEMS` entry with its text, and a link to the URL for items that have one (and plain text for the item with `url` `None`), then `FAMILIAR_NOTE`; every `FAMILIAR_ITEMS` URL passes `is_https`; the section is after the Build_Block and before the excluded-model Fold (2.12).
- The tested line: outside the FOR_YOU_HEADING box, with class `tested`, `TESTED_LABEL` in its own element, then `PRINTED` or `NOT_REPORTED`; the Vendor_Notes follow, also outside the box (3.23, 3.6). No footer holds a driver credit; the Home_Page shows each driver's credit once in the `sources` block (2.8, 3.11).
- The source link as the first item of the technical Fold: class `source-link`, `SOURCE_LINK` with the Source_Archive size from `format_size`, the same href as the Source_Archive; it is the only link to the Source_Archive on the page, and no `a.source-link` is outside the Fold (3.24, 3.8).
- External links: on a site generated with local copies and on one generated with a Release_Base and `--repository`, every `<a>` whose `href` starts with `https://` has `target="_blank"` and `rel="noopener noreferrer"`, and every `<a>` with a relative `href` has neither; `check_page` stops with the exact reasons of "Error Handling" on an `https://` link without `target`, one without `rel`, and a site link with `target` (4.13, 6.7).
- The banned-phrase test over every generated page (4.5); a page and a Vendor_Note with "needs no driver" do not stop (4.7); `lang="en"` on every page (4.6).
- Default `--out` is `build/site`, checked with the working folder set to a temporary folder (5.1).
- With a Release_Base: no copies written, links `<Release_Base>/<Release_Tag>/<file name>` as in Property 9; `socket.socket` patched to fail, to show nothing connects (5.3).
- Development build with a Release_Base stops; the development line is on the home and model pages (5.5, 5.6).
- A changed Package byte and a missing Source_Archive stop (5.7, 5.8).
- Output folder: missing, empty, marked (replaced, old files gone), unmarked non-empty (stop, unchanged), a file instead of a folder (stop) (5.9); `--out` a symbolic link and the Partial_Folder a symbolic link each stop and change nothing (5.10).
- A stop during the swap, with `os.rename` patched to fail on the second call, leaves `--out` as before and no partial folder.
- `--debug` prints the traceback after the line; without it, standard error is one line (6.4, 6.5).
- Size: each file in `resurrect/site/` is under 500 lines.

## The real check (agent procedure)

Binding: Requirement 7 and "The real check" in `product.md`. Facts about this printer are in the installer lessons file ("The real check on this printer") and `lessons-dcp1610w.md`.

Who runs what:

| Who | Commands |
|---|---|
| The human, in the human's own terminal or in Finder | anything with `sudo`, installing the Package, `pkgutil --forget`, `rm`, removing or adding a print queue, `lp` |
| The agent, after showing the command and getting a yes for it | `lpstat`, `lpinfo -l -m`, `shasum -a 256`, `ls -l`, `xattr -l`, `grep cupsFilter /etc/cups/ppd/<queue>.ppd`, `ipptool -tv -d job-id=<n> ipp://localhost/jobs/<n> /usr/share/cups/ipptool/get-job-attributes.test`, `python3 -m fakeprinter.capture <address> --output <file in a temporary folder>` |

`fakeprinter.capture` asks before it sends its PJL queries; the agent does not pass `--yes` unless the human says so. Its output goes to a temporary folder, never into `fakeprinter/profiles/`.

Order:

1. Before the build: the final identifier prefix is set (open points in `product.md`). Build without the placeholder prefix. The Data_File of that build is the one that is published.
2. The agent shows `lpstat -p -v` and runs it after a yes. The human names any queue to remove and removes it. The human says what else was removed from the Mac. The agent writes these words down for `removed_before`.
3. The human removes the earlier test package (receipts `resurrect-printers.brlaser.*`, installer lessons file) with commands the agent shows and the human runs.
4. The human downloads the Package from the local site in a browser. The agent runs `shasum -a 256` on the downloaded file after a yes and compares it with `package.sha256` (7.4). Whether a download from the local site gets the same quarantine attribute as a download from GitHub is not known; the agent may show it with `xattr -l` after a yes.
5. The human opens the Package. For each "Open Anyway" window the agent asks the human to compare the names with the page (7.6) and notes every difference.
6. The human adds the printer. The agent asks whether "Use" showed the `use_name` by itself or the human chose it, and compares the names (7.6).
7. The human looks at the printer and says it is ready (7.8). Optional, when the printer stays on the network: two status queries with `fakeprinter.capture`, both saying ready; the second gives the counter before.
8. The agent asks before any page is sent. The human sends it, with `lp` or File > Print, to the queue that uses the Package's driver.
9. The agent shows `lpstat -o` and runs it after a yes, until the job has left the queue. If the counter before was read, one more query for the counter, within about three minutes (7.9).
10. The agent reads the `*cupsFilter` lines of `/etc/cups/ppd/<queue>.ppd` and runs `lpstat -W completed -o` for every queue of that printer, each after a yes. The job must be completed on that queue, and no other job for that printer may be waiting or completed between sending and completion (7.5, 7.9).
11. The human says what is on the paper. With that answer and step 10, the agent writes one Print_Report (7.5), with `not_checked` naming each optional step not done and why. Otherwise none, and the agent says the check is not done.
12. The human follows the removal steps of the page. The agent runs `ls -l` on each installed path after a yes (7.11), then writes a Removal_Report or names the remaining paths (7.12, 7.13).
13. The agent changes the step constants in `texts.py` to the names and wording the human gave (7.6, 7.10, 7.14), runs the tests, and regenerates the site.

Before writing any Print_Report, Vendor_Note or Removal_Report, the agent shows the human the exact text it will write and each part it leaves out, and leaves out all Private_Text (7.16). The Reports_File is committed to a public repository. The agent writes a Vendor_Note only from the human's words (7.15). It removes or changes no queue (7.7).

## Publishing (agent procedure)

Binding: Requirement 8 and the website section of `tech.md`. The `gh-pages` branch holds the generated site, so committing to it is publishing and happens only here, after the human says yes (`structure.md`); the branch is never merged into `main`. Each command below is shown in full and run only after a yes for it. A "no" stops publishing; the agent then lists the steps not done (8.3). Publishing can be run again from the start; each step is safe to run again (8.19).

All checks run before the first command that changes anything on GitHub (8.4). The GitHub-changing commands are `git push`, `gh release create`, `gh release upload` and any change to the Pages settings.

### Checks (read-only, in this order)

1. The human says to publish (8.1).
2. Per driver, with a Print_Report: the agent shows `package.sha256` and the SHA-256 of the latest Print_Report (8.5). If they differ, publishing of that driver stops before any command for it (8.6). With no Print_Report, the human must name the driver to publish without a print, for example splix when the human has no Samsung printer (8.7); those Model_Pages carry the sentence of Requirement 3.5.
3. The agent checks the working tree is clean and every Reports_File is committed. If not, publishing stops and names the files (8.8).
4. The agent runs the Generator with the final `--release-base` and `--repository https://github.com/miraia-studio/macos-print-again` into a new empty folder (8.9). This one run applies the checks of Requirements 1, 4 and 5: the development-build check, the real SHA-256 of the Package and the Source_Archive, the Banned_Phrases and the Private_Text. If it exits non-zero, publishing stops and shows the Generator output. This folder is the one that is published; the Generator is not run again (8.11).
4a. Machine names (8.23): the agent runs `python3 -m resurrect.site.machinecheck <folder of check 4> <each published data.json> <each published reports.json>`. It reads the computer name, the LocalHostName and the user name at run time and looks for them, `/Users/`, private IPv4 addresses and `BRN` Bonjour names in every UTF-8 file. If it exits non-zero, publishing stops and the agent shows its output, which names file, line and kind but never the value. The `gh-pages` content is the folder of check 4, so this covers it.
5. The agent runs `gh release view <Release_Tag>` for each Release_Tag, read only, to learn whether the Release exists and which files it holds (8.10).

6. Commit emails (8.22): the human names her GitHub noreply address and the agent shows it. The agent runs `git log --all --format='%H %ae %ce'` and `git config user.email`. `--all` covers every local branch and tag, including a local `gh-pages`. `git config user.email` must be the same address because the gh-pages commit of step 9 is made after this check. If any author or committer email or the configured email differs, publishing stops; the agent shows each such commit hash with both emails, or the configured email, and rewrites no commit.

### GitHub commands (only after all checks pass)

7. `git push` of the main branch.
8. Per Release_Tag (8.12 to 8.16):
   - No Release with the tag: `gh release create <Release_Tag> <package> <source archive> --title "<name> <package version>" --notes-file <file>`, from the Data_File folder. The notes file is written in a temporary folder and shown first. The Release then holds exactly the two files (8.12).
   - A Release with the tag that holds both files: the agent downloads both and computes their SHA-256. When both equal the Data_File values, it skips creating the Release (8.13).
   - A Release with the tag that holds a file with a different SHA-256, or a file other than the two: publishing stops before any change and names the file that differs (8.14).
   - A Release with the tag that lacks one file: the agent uploads only the missing file with `gh release upload`, after a yes (8.15).
   - The agent never uses `--clobber` and never `gh release delete`; it replaces or deletes no published file (8.16).
9. gh-pages (8.17): the agent replaces the whole content of the `gh-pages` branch with the folder of check 4 in one new commit, through `git worktree`, and pushes without force, so pages no longer generated are removed. The first time, the Pages source is set with `gh api` to branch `gh-pages`, folder `/`. The repository is `miraia-studio/macos-print-again`; the agent shows the exact commands when they are due.
10. After all commands run (8.20): the agent downloads the Package and the Source_Archive from each Release with `curl -L -o <temporary folder>/<file> <url>`, runs `shasum -a 256`, and shows each value next to the Data_File value. If any differs, it names the file, does not call publishing done, and changes or deletes nothing on GitHub until the human says what to do (8.21).

If any publishing command fails, the agent runs no later command, shows the error output, and says which steps were done and which were not (8.18). When publishing is run again, it starts from check 1; a second run creates no second Release for a tag and changes no published file (8.19).

If the gh-pages commit is made locally but its push fails, the local commit stays. The next publish finds that local commit on the `gh-pages` branch; the agent shows the state with read-only git commands (`git status`, `git log origin/gh-pages..gh-pages`) and asks the human before pushing it.
