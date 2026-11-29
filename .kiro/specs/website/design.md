# Design Document

## Overview

```
python3 -m resurrect.site <data-file> [<data-file> ...] [--out DIR] [--recipes DIR]
                          [--release-base URL] [--debug]
```

- `--out` defaults to `build/site`.
- `--recipes` defaults to `recipes`. The Reports_File of a driver is `<recipes>/<driver id>/reports.json`. The option exists so tests can point to a temporary folder.
- `--release-base` is the Release_Base. Without it, the Package and the Source_Archive are copied into the site.

The Generator reads files and writes files. It runs no external command and opens no network connection, so it does not use `resurrect/system.py`. Binding rules are in `product.md`, `tech.md` and `structure.md`. The Data_File format is the one in `.kiro/specs/installer-builder/design.md` ("Data file"); this document does not redefine it.

The real check and publishing (Requirements 7 and 8) are agent procedures, described at the end. They are not code.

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

1. Parse the arguments (exit 2 on error). `--release-base` is checked by an argparse type function, so a bad value exits 2 before anything is read.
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
| `checks.py` | `slug(name) -> str`; `find_banned(text) -> Optional[str]`; `page_text(html) -> str`; `check_page(name, html)`; `is_https(value) -> bool` |
| `pages.py` | `home_page(drivers, links) -> str`; `model_page(driver, model, links) -> str`; `removal_steps(driver) -> list`; `STYLESHEET` |
| `script.py` | `SEARCH_SCRIPT`, the fixed text of `search.js`. A module of its own because `pages.py` is at 375 lines and the new page outline and stylesheet would take it past 500. |
| `output.py` | `check_out(out)`; `write_site(out, files, copies) -> None`; `MARK_NAME`, `MARK_TEXT`. `files` includes `search.js` with the bytes of `SEARCH_SCRIPT`. |

`Driver` is a dataclass holding the parsed Data_File (as a dict), its path, its folder, and its `Reports` once loaded. `links` maps a file name to its href (see "Release links").

## Data Models

### Data_File

Read as in the installer-builder design. Every key named there is required. The Generator also checks the values it depends on, and treats a value outside these rules like a missing field:

| Field | Rule |
|---|---|
| `format` | `1` |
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
| `models[]` | `model_name`, `manufacturer`, `use_name`, `settings_file` non-empty text; `product`, `device_id` text or `null`; `hand_written` `true` or `false` |
| `excluded[]` | `model_name`, `source_file`, `reason` non-empty text |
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
      "page_counter_before": 10,
      "page_counter_after": 11,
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
| `page_counter_before`, `page_counter_after` | integers, 0 or more, `true` and `false` not accepted; `after` greater than `before` |
| `paper` | non-empty text, the human's words |
| `removed_before` | list of non-empty texts; empty when the human says nothing was removed |
| `sentence` | non-empty text |

Each entry has exactly the keys shown for its list. A missing key, a value outside its rule, or an extra key is a stop that names the file, the list, the position and the key.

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

`privacy.check_entries(path, print_reports, vendor_notes)` runs `find_private` over every free-text field of the entries; `load_reports` calls it after the field checks, and `privacy.check_reports(driver)` calls it on `driver.reports`. The fields are: in each Print_Report, `model_name`, `paper` and each `removed_before` entry; in each Vendor_Note, `model_name` and `sentence`. Removal_Reports have no free-text field. The structured fields (dates, macOS versions, SHA-256, `use_filled_by`, counters) are not read, because each has its own format rule. The first match is a stop that names the file, the list and position of the entry, the field, and the kind; it never prints the matched text (Requirement 1.11).

### Shown reports

A Print_Report or Removal_Report is shown when its `package_sha256` equals `package.sha256` (Requirement 1.7, 1.8). For each model, the sentence uses the shown Print_Report with the latest `date`; among reports with the same date, the first in the list. The same rule picks the Removal_Report for the driver.

### Slug

`checks.slug(name)`: `name.lower()`, then `re.sub(r"[^a-z0-9]+", "-", ...)`, then `.strip("-")`. `str.lower()` may turn a non-ASCII letter into another non-ASCII letter; the substitution then removes it, so the result holds only `a`-`z`, `0`-`9` and `-` (Requirement 2.3). An empty slug or `index` is a stop (2.5). Slugs are compared over all drivers; the first clash is a stop naming both models and drivers (2.4).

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

The symbolic-link test uses `os.path.islink` (which reads `lstat` and does not follow the link), so a link is never followed and never replaced.

`output.write_site`:
1. `tempfile.mkdtemp(prefix=".<name>.partial-", dir=<parent of out>)`, so the partial folder is on the same file system as `out`. If the created partial folder is a symbolic link, stop (Requirement 5.10).
2. Write every page, `style.css`, `search.js` and the mark into it. Without a Release_Base, copy the Package and the Source_Archive of each driver with `shutil.copyfile`.
3. Run `check_out(out)` again.
4. If `out` exists, rename it to `.<name>.old-<random>` in the same parent. Rename the partial folder to `out`. If that rename fails, rename the old folder back. Then remove the old folder.
5. On any stop or exception in steps 1 to 4, remove the partial folder. `out` is then the folder it was before.

### Release links

`Release_Tag` is `<driver.id>-<package.version>`. Each driver has one GitHub Release per Release_Tag, holding exactly that driver's Package and Source_Archive.

- Without a Release_Base: the href of a file is `urllib.parse.quote(file_name, safe="")`. Pages and copies are all at the top of the site, so the same relative href works from every page (Requirement 5.2).
- With a Release_Base: `base.rstrip("/") + "/" + quote(tag, safe="") + "/" + quote(file_name, safe="")`, that is `<Release_Base>/<Release_Tag>/<file name>` with exactly one `/` between parts (Requirement 5.3). No Package or Source_Archive is copied, and the Release_Base is not contacted.
- The argparse type function accepts a value when `checks.is_https` holds and it has no query and no fragment. Otherwise argparse exits 2 with `argument --release-base: '<value>' is not an https:// URL with a host name.` (Requirement 5.4, 6.3).

### Fixed texts

In `texts.py`. Tests import these constants. Tests also hold the sentences that the requirements fix word for word as literal strings, so those cannot drift. `HOME_INTRO` is gone. `texts.py` holds every Fixed_Text of the requirements ("Fixed texts"), word for word, under the same name, and these:

```python
PRINTED = "Printed on paper with macOS {major} on {date}."
NOT_REPORTED = ("Nobody has reported a print with this model yet. "
                "It is on the list of the driver's authors.")
NOT_DONE = ("This installer adds printing only. It does not make the printer "
            "visible to an iPhone, and it does not set up scanning on a model "
            "that can scan.")
MACOS_SUPPORT = "This package supports macOS 13 and later. Only macOS 26 was tested."
REMOVAL_UNTRIED = ("Nobody has tried these removal steps yet. They will be checked "
                   "on a real Mac before we call them tested.")
REMOVAL_TRIED = "These removal steps were tried on macOS {major} on {date}."
DEVELOPMENT = "Development build. Do not publish."
VENDOR_NOTE = "{sentence} (Checked on {date}.)"
SOURCE_NOTE = "The file {path} lists the same paths."
```

Titles, labels and the site header are also constants in `texts.py`, with wording the requirements do not fix: the page titles, the size and SHA-256 labels of the technical Fold, `SITE_NAME = "resurrect"` and `SITE_LINE = "Open-source printer drivers for the Mac"` for the header bar, and the footer credit line. Labels the new outline no longer uses are removed. No Fixed_Text or label says "older" or "old printer".

`format_size(size)` writes a size in bytes, an integer 0 or more. Below 1048576 it gives `f"{ceil(size / 1024)} KB"`; from 1048576 on, the MB value rounded up to one decimal, `f"{ceil(size * 10 / 1048576) / 10:.1f} MB"`. `ceil` is `math.ceil`. 0 gives "0 KB"; 244904 gives "240 KB". It fills `{size}` in `DOWNLOAD_LINE` and gives both sizes in the technical Fold (Requirement 3.8, 3.20).

`format_date` writes `f"{d.day} {MONTHS[d.month - 1]} {d.year}"` with a fixed English `MONTHS` tuple, not the locale. `major("26.5.2")` is `"26"`.

### Step texts (not verified)

Nobody has seen these windows for a downloaded unsigned package of ours (installer lessons file, "Not yet seen"). The texts below are current best knowledge for macOS 26. They come from third-party guides for macOS 15 and later, for example [a GitHub README](https://github.com/MatrixRex/Artex-Release) and [a support article](https://primeforlife.freshdesk.com/support/solutions/articles/153000258190-macos-won-t-let-me-install-the-prime-for-life-app-because-it-can-t-verify-the-developer-how-do-i-ins). Those guides disagree on whether the password comes before or after the second "Open Anyway". Every button and menu name here is unverified until the human compares it during the real check (Requirement 7.6, 7.10). The agent then changes the constants. `texts.py` carries the comment `# Not verified on macOS 26. Confirm in the real check.` above each list.

`{file}`, `{use_name}`, `{folder}` and `{id}` are filled from the Data_File and escaped.

`INSTALL_STEPS` is a tuple of three `(step, sub-steps)` pairs. Each step and each sub-step is its own `<li>` (Requirement 3.10):

1. Open the installer.
   1. In your Downloads folder, double-click {file}. macOS says it was not opened. Click Done, not Move to Trash.
   2. Open the Apple menu, choose System Settings, click Privacy & Security, and scroll down to Security.
   3. Next to the line about "{file}", click Open Anyway. Click Open Anyway again and enter your Mac password.
   4. In the installer, click Continue, then Install. Click Close when it is done.
2. Add the printer.
   1. Turn the printer on. Connect it by USB cable, or to the same network as the Mac.
   2. Open the Apple menu, choose System Settings, click Printers & Scanners, then Add Printer, Scanner or Fax.
   3. Click your printer. The Use field should say {use_name}. Click Add.
3. Print a page from any app with File > Print.

Sub-steps are shown as a, b, c, d by the stylesheet (`list-style-type: lower-alpha`), not by an attribute.

`CHOOSE_BY_HAND_STEPS`, shown in the Fold `BY_HAND_SUMMARY` after step 2:
1. Click the Use menu and choose Select Software.
2. Type part of {use_name} into the search field.
3. Click {use_name} in the list, then click OK.
4. Click Add.

One fact is observed, with an earlier package: for the DCP-1610W, with no other settings file for it in the PPD folder, the dialog filled "Use" with a hand-written file by itself (installer lessons file). The current brlaser recipe has no hand-written file; whether the dialog picks the fork's generated file by itself is shown only by the real check. Nothing is known for other models.

### Removal steps (not verified)

Nobody has deleted these files in Finder yet. It is not known whether Finder lets a user move a file out of `/usr/libexec/cups/filter/` to the Trash; the package could write there as root (installer lessons file), which says nothing about Finder. Until a Removal_Report is shown, the page carries `REMOVAL_UNTRIED`. If a step turns out to need Terminal, Requirement 7.14 applies.

`pages.removal_steps(driver)` returns the steps as a list:

1. `REMOVE_PRINTER`: "Open the Apple menu, choose System Settings, then click Printers & Scanners. Control-click the printer and choose Delete Printer, then confirm."
2. One step per folder, in the order in which each folder first appears in `installed`. The folder of a path is `posixpath.dirname(path) + "/"`. Each folder step starts with `OPEN_FOLDER`: "Open the folder {folder} in Finder: choose Go > Go to Folder, type {folder} and press Return." and ends with `TRASH`: "Choose File > Move to Trash, and confirm with an administrator password." Between them:
   - folder `/Library/Printers/PPDs/Contents/Resources/`: `SELECT_PREFIX`: "Select the {count} files whose names start with Resurrect-{id}-. To do this, choose View > as List, click Name to sort by name, click the first of these files, then hold Shift and click the last one." `{count}` is the number of `installed` paths in this folder. The step lists no path (Requirement 3.14). A path in this folder whose file name does not start with `Resurrect-<id>-` is a stop at `pages`.
   - folder `/Library/Printers/Resurrect/<id>/`: the step opens the parent instead. `OPEN_FOLDER` names `/Library/Printers/Resurrect/`, and `SELECT_FOLDER` says "Select the folder {id}." (Requirement 3.15).
   - any other folder: `SELECT_FILES`: "Select {names}." where `{names}` is "the file a", "the files a and b", or "the files a, b and c", with the file names in `installed` order.

The path list and `SOURCE_NOTE` are not in the removal section; they are in the technical Fold (Requirement 3.16, 3.22). No step text holds a full installed path: folder steps name the folder and the file names apart.

For brlaser, `installed` is sorted by path, so the order is the settings folder, then `/Library/Printers/Resurrect/brlaser/`, then `/usr/libexec/cups/filter/`.

### Pages

Every page starts with `<!DOCTYPE html>`, `<html lang="en">`, then in `<head>`: `<meta charset="utf-8">`, the Content-Security-Policy `<meta>` of Requirement 4.8 as the next element, a viewport `<meta>`, `<title>`, `<link rel="stylesheet" href="style.css">`. The Home_Page then has `<script src="search.js" defer></script>`; Model_Pages have no script. No `<img>`, no other `<link>`, no event attribute, no inline `style` (the policy allows only `style.css`). UTF-8, `\n` line ends. Every value from a Data_File or Reports_File goes through `html.escape(value, quote=True)`, which replaces `&`, `<`, `>`, `"` and `'` (Requirement 4.1). Text the Generator adds comes only from `texts.py`.

Every page has a header bar (`SITE_NAME` linked to `index.html`, then `SITE_LINE`), a `<main>`, and a footer with one credit line per driver in `driver.id` order: name, credit, licence identifier. Every Fold is `<details>` with a `<summary>` that holds the Fold's Fixed_Text.

Classes. Values that tests read back carry a class, and the element holds the escaped value and nothing else: `model-name`, `use-name`, `reason`, `path`, `vendor-note`. Classes for layout and tests: `download` (the Package button), `brand` (one manufacturer section), `model-list` (the `<ul>` of model links), `search` (the search block).

#### Home_Page (`index.html`)

Inside `<main>`, in this order:

1. Hero: `<h1>` `HOME_HEADING`, `<p>` `HOME_PROBLEM` (Requirement 2.10); `DEVELOPMENT` when any Data_File is a development build (5.6); then the search block `<div class="search" hidden>` with `<label for="q">` `SEARCH_LABEL` and `<input id="q" type="search" placeholder="SEARCH_PLACEHOLDER" autocomplete="off">`; then `<p class="search-hint">` `SEARCH_HINT`; then `<p class="search-none" hidden>` `SEARCH_NONE` (2.11). No `<form>`: the field submits nothing.
2. One `<section class="brand">` per manufacturer, over all Data_Files, in the order of `(manufacturer.casefold(), manufacturer)`: `<h2>` `BRAND_HEADING`, then `<ul class="model-list">` with one `<li><a class="model-name" href="<slug>.html">` per served model, in `model_name` order, ties by `driver.id` (2.6). No list item carries `hidden` in the HTML (4.10).
3. When any Data_File lists an excluded model: one Fold `EXCLUDED_SUMMARY`, `{count}` the number of excluded models over all Data_Files, with one `<li>` per model: `<span class="model-name">`, `: `, `<span class="reason">`, no link (2.7). Order: `driver.id`, then the order in the Data_File.
4. `<h2>` `SOURCES_HEADING`, then per driver in `driver.id` order: name, credit, licence, a link to `driver.source` (2.8).

#### Model_Page (`<slug>.html`)

Inside `<main>`, in this order (Requirement 3.19):

1. `<nav>` with a link to `index.html` (text `SITE_NAME`) and the manufacturer as plain text; `<h1>` `MODEL_HEADING`; `DEVELOPMENT` for a development build.
2. Card "Is this for you?": `<h2>` `FOR_YOU_HEADING`, `FOR_YOU`, then `PRINTED` or `NOT_REPORTED` (3.4, 3.5), then each Vendor_Note as `VENDOR_NOTE` (3.6).
3. `<a class="download" href="<Package link>">` `DOWNLOAD_BUTTON`, then one line `DOWNLOAD_LINE` with `{size}` = `format_size(package.size)`, then `MACOS_SUPPORT` (3.3, 3.20). Only the Package gets a button.
4. Install: `INSTALL_STEPS` as one `<ol>`; each step's sub-steps as a nested `<ol>`; every step and sub-step its own `<li>` (3.2, 3.10). `WHY_BLOCKED` is a `<p>` inside step 1, before its sub-steps (3.21). Step 2 holds `{use_name}` as `<span class="use-name">` (3.1) and is followed, inside its `<li>`, by the Fold `BY_HAND_SUMMARY` with `CHOOSE_BY_HAND_STEPS`.
5. Card: `<h2>` `NOT_DONE_HEADING`, `NOT_DONE` (3.7).
6. Removal: `<h2>` `REMOVAL_HEADING`; `REMOVAL_TRIED` or `REMOVAL_UNTRIED` outside the Fold (3.17, 3.18); the Fold `REMOVAL_SUMMARY`, `{count}` the number of removal steps, with the steps as one `<ol>` (3.12 to 3.15).
7. The Fold `TECH_SUMMARY`: driver name, credit, licence identifier (3.11); the link to `driver.commit_url` (3.9); a link to the Source_Archive; for the Package and the Source_Archive the file name, the size from `format_size` and the SHA-256, with no byte count (3.8); `<h3>` `FILES_HEADING`, `{count}` the number of `installed` paths, with one `<li class="path">` per path in `installed` order; then `SOURCE_NOTE` with `/Library/Printers/Resurrect/<id>/SOURCE.txt` (3.16). This list is the only place the full paths appear, apart from the SOURCE.txt path in `SOURCE_NOTE` (3.22).

When a placeholder is filled in a Fixed_Text or step text, the value is escaped first; `{use_name}` is wrapped in `<span class="use-name">`. `{model_name}` in a heading is plain escaped text, not a `model-name` element, so the read-back of Property 1 has one element per value.

#### Search script

`script.SEARCH_SCRIPT` is a fixed text of about 30 lines, written to `search.js` byte for byte. It is never built from a Data_File or Reports_File value (Requirement 4.3). It uses no framework, starts with `"use strict"`, and uses `addEventListener`. It does not use `innerHTML`, `outerHTML`, `document.write`, `eval`, `Function(`, `fetch`, `XMLHttpRequest`, `WebSocket`, `sendBeacon`, `import`, `localStorage`, `sessionStorage` or `document.cookie`, and holds no `http:` or `https:`. It reads only the page; it stores nothing and sends nothing.

On load it removes `hidden` from the search block and sets `hidden` on the hint. On each `input` event it normalises the query and the text of each `a.model-name` in a `.model-list`: lower case, then everything except `a`-`z` and `0`-`9` removed. So "dcp1610w" and "DCP-1610W" both match "Brother DCP-1610W series". It sets `hidden` on each list item whose normalised text does not contain the normalised query, sets `hidden` on each `section.brand` with no visible item, and removes `hidden` from the `search-none` line only when the query is not empty and nothing matches. An empty query shows every item.

Without the script, or with scripts turned off, the search block stays hidden, the hint shows, and every model is listed and linked (Requirement 2.11, 4.10). The script's behaviour in a browser is not covered by an automated test, because the tests run no JavaScript; the tests check the static rules above, and the human sees the behaviour in the local view (tasks 10.4 and 12.2).

#### Look

`style.css` is the constant `STYLESHEET` in `pages.py`. It holds no URL, no `url(`, no `@import`, no `@font-face` (Requirement 4.9). Description:

- System font stack (`system-ui, -apple-system, "Helvetica Neue", Arial, sans-serif`), base size about 18px, line height about 1.5, a text column of at most about 42rem, centred.
- A header bar with the site name and `SITE_LINE`; on the Home_Page a hero area with a soft background colour.
- Cards with a light border and rounded corners for "Is this for you?" and "What this does not do".
- The download button: large (at least 48px high), solid colour with good contrast, full width on narrow screens, and a visible focus outline.
- Brand sections with the model list in two or three columns on wide screens and one on narrow screens.
- Folds with a clear summary line that looks clickable.
- Light and dark colours with `prefers-color-scheme`.
- `[hidden] { display: none !important; }`, so no rule shows a hidden element.
- No images and no external resources.

Whether the site looks finished is judged by the human in the local view (tasks 10.4 and 12.2), not by a test.

Each page is a function of its inputs only: no date, no time, no random value, no absolute path of the building Mac.

### Banned_Phrase matching

`checks.BANNED` holds the list from the requirements glossary, in lower case, each with single spaces.

`checks.find_banned(text)`: `normal = " ".join(text.split()).lower()`. `str.split()` with no argument splits on every run of Unicode whitespace. The result is the first entry of `BANNED` that is a substring of `normal`, or `None`.

`checks.page_text(html)`: an `html.parser.HTMLParser` subclass with `convert_charrefs=True` collects every `handle_data` chunk, including `<title>`, and joins them with one space. Joining with a space means a phrase split over two elements still matches, as a reader would see it. Attribute values are not page text.

A Vendor_Note is checked with `find_banned(sentence)` in step `reports` (Requirement 1.9). Every page is checked with `find_banned(page_text(html))` in step `pages` (Requirement 4.4). "needs no driver" matches no entry (Requirement 4.7).

`checks.check_page(name, html)` also parses the page and stops on an attribute whose name starts with `on` in any case, or an attribute value that starts with `javascript:` in any case after leading whitespace (Requirement 4.3). Scripts: a Model_Page stops on any `script` start tag. The Home_Page stops unless it has exactly one `script` element whose attributes are exactly `src="search.js"` and `defer` (no value), in that order, with no content between the start and end tag. Every page stops unless the first start tag after `<meta charset="utf-8">` is the Content-Security-Policy `<meta>` of Requirement 4.8, with `http-equiv` and `content` exactly as given there and no other attribute. The page code never writes anything else; the check is the safety net that tests rely on.

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system-essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

The prework combined these criteria: 1.7, 1.8, 3.4 and 3.18 use one selection function; 3.13, 3.14, 3.16 and 3.22 use one removal function and one path list; 4.1 and 4.2 are one round trip; 4.8 and 4.10 are checked on the same generated sites.

### Property 1: Escaping round trip

For any model name, "Use" name, excluded-model reason, installed path and Vendor_Note sentence, including `&`, `<`, `>`, `"`, `'` and non-ASCII characters, the text that `html.parser` reads back from the element with the matching class on the generated page equals the input value.

**Validates: Requirements 4.1, 4.2, 3.1, 3.6**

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

For any valid Data_File and any field path from the table in "Data_File", removing that field or giving it a value outside its rule makes the Generator exit 1 with a stop line naming the file and that field path. This includes `driver.commit` not being 40 lowercase hex, `driver.source` or `driver.commit_url` not being an `https://` URL with a host name, and `driver.commit_url` holding `{commit}` or lacking `driver.commit`.

**Validates: Requirements 1.3, 1.10, 1.13**

### Property 11: Reports_File checks name the entry and field

For any valid Reports_File, any entry and any key of it, removing the key, giving it a value outside its rule, or adding an unknown key makes the Generator exit 1 with a stop line naming the file, the list, the position and the key.

**Validates: Requirements 1.5, 1.13**

### Property 12: Private_Text stops and spares normal text

For any free-text report field holding a synthetic example of a kind of Private_Text (home path, IPv4, IPv6, MAC address, `.local` host name, email, UUID, serial-number-like word), the Generator exits 1 with a stop line naming the file, the entry position, the field and the kind, and not the matched text. For any model name such as "DCP-1610W" or "ML-2010" and any plain English sentence with dates and macOS versions, `find_private` returns `None`.

**Validates: Requirements 1.11, 1.12, 1.13**

### Property 13: Policy line and models without the script

For any valid set of Data_Files, every generated page parses with `html.parser`, and the first start tag after `<meta charset="utf-8">` is the Content-Security-Policy `<meta>` of Requirement 4.8. With the `<script>` element removed from the Home_Page, the page still holds one `a.model-name` per served model, with the model name as text and `<slug>.html` as `href`, and none of these items carries `hidden`.

**Validates: Requirements 4.8, 4.10, 2.6, 2.11**

### Property 14: Size text

For any integer size 0 or more, `format_size(size)` ends in " KB" when the size is below 1048576 and in " MB" from 1048576 on. A KB value is an integer; an MB value has exactly one decimal. The shown value is the smallest step at or above the true size: for KB, `n` with `(n - 1) * 1024 < size <= n * 1024` (and `n = 0` for size 0); for MB, `m` tenths with `(m - 1) * 104857.6 < size <= m * 104857.6`.

**Validates: Requirements 3.8, 3.20**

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
| `pages` | `the model "<a>" (<id>) gives the slug index, which is the home page` |
| `pages` | `the installed path <path> is in the settings folder but does not start with Resurrect-<id>-` |
| `pages` | `<page> contains the banned phrase "<phrase>"` |
| `pages` | `<page> contains a script element`, `<page> contains the event attribute <name>`, `<page> contains a javascript: link` |
| `pages` | `index.html must have exactly one script element, <script src="search.js" defer></script>` |
| `pages` | `<page> lacks the Content-Security-Policy line after <meta charset>, or it differs` |

Argument errors (exit 2, from argparse): no Data_File (`the following arguments are required: data-file`, Requirement 1.2), an unknown option, and a bad Release_Base (see "Release links").

Lines on standard output while the work goes on:

- `No reports for <id>: <path> does not exist.` (Requirement 1.4)
- `Left out a print report for <model> on <date>: its SHA-256 <sha> is not the package SHA-256.` (1.7)
- `Left out a removal report for <id> on <date>: its SHA-256 <sha> is not the package SHA-256.` (1.8)

The success summary (Requirement 6.6), pages in the order `index.html`, then model pages by slug:

```
Site written to build/site:
  index.html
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
- Files written: `index.html`, one page per served model, none for an excluded one, `style.css`, `search.js`, the mark, and the copies when local (2.1, 2.2, 5.2).
- Home_Page: `HOME_HEADING` and `HOME_PROBLEM` first in `<main>`; the search block with `hidden`, its label and placeholder; `SEARCH_HINT` shown; brand sections in order with models in order, over two drivers and manufacturers that differ only in case; the excluded-model Fold with its count, reasons and no links, and no Fold when nothing is excluded; the sources section (2.6 to 2.8, 2.10, 2.11).
- Model_Page: the parts in the order of 3.19; the literal sentences of 3.3, 3.5, 3.7, 3.17, 3.18 and 5.6; the step lists equal the constants and each step and sub-step is its own `<li>`; `WHY_BLOCKED` inside step 1; exactly one `a.download`, linked to the Package; `format_size` for 0, 1, 1024, 1025, 1048575, 1048576 and 244904 gives "0 KB", "1 KB", "1 KB", "2 KB", "1024 KB", "1.0 MB" and "240 KB", and no byte count on the page; the status sentence of 3.17 or 3.18 outside the removal Fold; the technical Fold holds the credit, the commit link equal to `driver.commit_url` as written, the Source_Archive link, both files' facts and the path list (3.1 to 3.3, 3.8 to 3.11, 3.16 to 3.22, 5.6).
- Every Fixed_Text in `texts.py` equals the literal text in the test, which is copied from the requirements (6.7).
- `STYLESHEET` and `SEARCH_SCRIPT` hold none of `http:`, `https:`, `url(`, `@import`, `@font-face`; `SEARCH_SCRIPT` starts with `"use strict"`, holds `addEventListener`, and holds none of the names banned in "Search script"; no page has an `<img>` or a `<link>` other than the stylesheet (4.3, 4.9).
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
| The agent, after showing the command and getting a yes for it | `lpstat`, `lpinfo -l -m`, `shasum -a 256`, `ls -l`, `xattr -l`, `python3 -m fakeprinter.capture <address> --output <file in a temporary folder>` |

`fakeprinter.capture` asks before it sends its PJL queries; the agent does not pass `--yes` unless the human says so. Its output goes to a temporary folder, never into `fakeprinter/profiles/`.

Order:

1. Before the build: the final identifier prefix is set (open points in `product.md`). Build without the placeholder prefix. The Data_File of that build is the one that is published.
2. The agent shows `lpstat -p -v` and runs it after a yes. The human names any queue to remove and removes it. The human says what else was removed from the Mac. The agent writes these words down for `removed_before`.
3. The human removes the earlier test package (receipts `resurrect-printers.brlaser.*`, installer lessons file) with commands the agent shows and the human runs.
4. The human downloads the Package from the local site in a browser. The agent runs `shasum -a 256` on the downloaded file after a yes and compares it with `package.sha256` (7.4). Whether a download from the local site gets the same quarantine attribute as a download from GitHub is not known; the agent may show it with `xattr -l` after a yes.
5. The human opens the Package. For each "Open Anyway" window the agent asks the human to compare the names with the page (7.6) and notes every difference.
6. The human adds the printer. The agent asks whether "Use" showed the `use_name` by itself or the human chose it, and compares the names (7.6).
7. Two status queries with `fakeprinter.capture`. Both must say ready, otherwise no page (7.8). The second gives the counter before.
8. The agent asks before any page is sent. The human runs `lp`.
9. The agent shows `lpstat -o` and runs it after a yes, until the job has left the queue. Then one more query for the counter, within about three minutes (7.9).
10. The human says what is on the paper. With a counter rise and that answer, the agent writes one Print_Report (7.5). Otherwise none, and the agent says the check is not done.
11. The human follows the removal steps of the page. The agent runs `ls -l` on each installed path after a yes (7.11), then writes a Removal_Report or names the remaining paths (7.12, 7.13).
12. The agent changes the step constants in `texts.py` to the names and wording the human gave (7.6, 7.10, 7.14), runs the tests, and regenerates the site.

Before writing any Print_Report, Vendor_Note or Removal_Report, the agent shows the human the exact text it will write and each part it leaves out, and leaves out all Private_Text (7.16). The Reports_File is committed to a public repository. The agent writes a Vendor_Note only from the human's words (7.15). It removes or changes no queue (7.7).

## Publishing (agent procedure)

Binding: Requirement 8 and the website section of `tech.md`. The `gh-pages` branch holds the generated site, so committing to it is publishing and happens only here, after the human says yes (`structure.md`); the branch is never merged into `main`. Each command below is shown in full and run only after a yes for it. A "no" stops publishing; the agent then lists the steps not done (8.3). Publishing can be run again from the start; each step is safe to run again (8.19).

All checks run before the first command that changes anything on GitHub (8.4). The GitHub-changing commands are `git push`, `gh release create`, `gh release upload` and any change to the Pages settings.

### Checks (read-only, in this order)

1. The human says to publish (8.1).
2. Per driver, with a Print_Report: the agent shows `package.sha256` and the SHA-256 of the latest Print_Report (8.5). If they differ, publishing of that driver stops before any command for it (8.6). With no Print_Report, the human must name the driver to publish without a print, for example splix when the human has no Samsung printer (8.7); those Model_Pages carry the sentence of Requirement 3.5.
3. The agent checks the working tree is clean and every Reports_File is committed. If not, publishing stops and names the files (8.8).
4. The agent runs the Generator with the final `--release-base` into a new empty folder (8.9). This one run applies the checks of Requirements 1, 4 and 5: the development-build check, the real SHA-256 of the Package and the Source_Archive, the Banned_Phrases and the Private_Text. If it exits non-zero, publishing stops and shows the Generator output. This folder is the one that is published; the Generator is not run again (8.11).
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
9. gh-pages (8.17): the agent replaces the whole content of the `gh-pages` branch with the folder of check 4 in one new commit, through `git worktree`, and pushes without force, so pages no longer generated are removed. The first time, the Pages source is set with `gh api` to branch `gh-pages`, folder `/`. The exact commands depend on the repository name, which the agent shows when they are due.
10. After all commands run (8.20): the agent downloads the Package and the Source_Archive from each Release with `curl -L -o <temporary folder>/<file> <url>`, runs `shasum -a 256`, and shows each value next to the Data_File value. If any differs, it names the file, does not call publishing done, and changes or deletes nothing on GitHub until the human says what to do (8.21).

If any publishing command fails, the agent runs no later command, shows the error output, and says which steps were done and which were not (8.18). When publishing is run again, it starts from check 1; a second run creates no second Release for a tag and changes no published file (8.19).

If the gh-pages commit is made locally but its push fails, the local commit stays. The next publish finds that local commit on the `gh-pages` branch; the agent shows the state with read-only git commands (`git status`, `git log origin/gh-pages..gh-pages`) and asks the human before pushing it.
