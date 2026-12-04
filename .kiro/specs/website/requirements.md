# Requirements Document

## Introduction

The website generator reads the Data_File of one or more drivers and each driver's Reports_File, and writes a static site: a Home_Page and one Model_Page per model. The site is called printagain (SITE_NAME). The name inside the package stays resurrect. The site is viewed locally first, then published after the human says yes. This spec also covers the real check on paper and publishing; both are task lists the agent walks through with the human, not programs.

Binding rules are in `.kiro/steering/product.md` (model page contents, the two fixed sentences, the real check), `.kiro/steering/tech.md` (the website section) and `.kiro/steering/structure.md`. The Data_File format is fixed in `.kiro/specs/installer-builder/design.md`. This document does not repeat them.

## Glossary

- **Generator**: the command `python3 -m resurrect.site`.
- **Data_File**: `data.json` written by the installer-builder, with the Package and the Source_Archive next to it.
- **Reports_File**: `recipes/<id>/reports.json`. It holds Print_Reports, Vendor_Notes and Removal_Reports. Each Print_Report and Vendor_Note names a `model_name` from the Data_File. A Removal_Report belongs to the driver.
- **Print_Report**: the facts of one print on paper that the human confirmed: model name, date, macOS version, package SHA-256, whether macOS filled "Use" by itself or the human chose it, the completed print job, the page counter before and after when it was read, what was not checked and why, what was on the paper, and what was removed from the Mac before the check.
- **Driver_Note**: one sentence about the driver's package as a whole, given by the human word for word, in the optional list `driver_notes` of the Reports_File, for example how it was built or what it leaves out.
- **Vendor_Note**: one sentence of fact about the vendor's own driver for one model, given by the human, with the date the human checked it.
- **Removal_Report**: the human's confirmation that the removal steps of the Model_Page worked for this driver: date, macOS version and Package SHA-256, all given by the human.
- **Shown**: a Print_Report or Removal_Report is shown when its SHA-256 equals the Package SHA-256 in the Data_File (see Requirement 1 criteria 7 and 8).
- **Home_Page**: `index.html`.
- **Build_Page**: `build-it-yourself.html`, a page about building an installer from a recipe on one's own Mac.
- **Repository_URL**: the URL given with `--repository`, an `https://` URL with a host name, no query and no fragment, for example `https://github.com/<owner>/<repo>`. For publishing and for the local run of task 10.9, the Repository_URL is `https://github.com/miraia-studio/macos-print-again`.
- **Site_Icon**: the two files `icon.svg` and `icon.png` at the top of the site, both showing the four-bar mark of the design.
- **Build_Block**: the plain card on the Home_Page that points to the Build_Page, with HOME_BUILD_HEADING, HOME_BUILD_TEXT and a text link with HOME_BUILD_LINK.
- **First_Screen**: the top of the Home_Page: the headline, the lead text, the search block and the quiet line in one column, the Outcome_Picture in the other.
- **Outcome_Picture**: a picture drawn with HTML and CSS only, of a blank sheet and a printed sheet, with captions.
- **Result_Card**: the card the Search_Script shows under the search field for one model: its name, its tested line, the download button and a link to its Model_Page.
- **Good_To_Know**: the Home_Page section headed GOOD_HEADING, with three points.
- **Search_Script**: `search.js`, the only script of the site. Its text is the fixed constant `SEARCH_SCRIPT` of the Generator.
- **Fold**: a `<details>` element with a `<summary>` line. Its content is hidden until the visitor opens it.
- **Fixed_Text**: one of the constants listed under "Fixed texts" at the end of this document, word for word. Placeholders in braces are filled from the Data_File, except `{link}` in BUILD_STEP_REPO, which is filled from the Repository_URL; `{count}` is the number of items in the list the text heads.
- **Model_Page**: `<slug>.html` at the top level of the site, one per model in the Data_File.
- **Slug**: `model_name` in lowercase, each run of characters other than ASCII letters and digits replaced by one `-`, leading and trailing `-` removed.
- **Release_Base**: the URL given with `--release-base`, an `https://` URL with a host name, for example `https://github.com/<owner>/<repo>/releases/download`.
- **Release_Tag**: `<driver id>-<package version>`, from the Data_File `driver.id` and `package.version`. Each driver has one GitHub Release per Release_Tag, holding exactly that driver's Package and Source_Archive.
- **Partial_Folder**: the folder beside `--out` into which the Generator writes the site before the site replaces `--out`.
- **Private_Text**: text of one of these kinds: a home path (`/Users/`, `/home/` or `~/`), an IPv4 address, an IPv6 address, a MAC address, a host name ending in `.local`, an email address, a UUID, or a word that looks like a serial number. The exact patterns are in the design.
- **Banned_Phrase**: one entry of this fixed list, kept in the tests and the Generator: "no working driver", "offers no driver", "does not offer a driver", "doesn't offer a driver", "has no driver", "no driver exists", "no driver is available", "reverse engineer", "reverse-engineer". A text contains a Banned_Phrase when, after each run of whitespace in the text is collapsed to one space, the entry occurs in the text without regard to case.

## Requirements

### Requirement 1: Inputs

**User Story:** As a maintainer, I want the Generator to read only the builder's facts and the human's reports, so that the site never states anything nobody confirmed.

#### Acceptance Criteria

1. THE Generator SHALL read only the Data_Files given on the command line and, for each Data_File, the Reports_File `recipes/<driver id>/reports.json`, where the driver id is the one in that Data_File.
2. IF no Data_File is given on the command line, THEN THE Generator SHALL stop and say that a Data_File is required.
3. IF a Data_File does not exist, is not valid JSON, or lacks a field the installer-builder design defines, THEN THE Generator SHALL stop and name the file and, where one applies, the field.
4. IF the Reports_File does not exist, THEN THE Generator SHALL treat the driver as having no Print_Reports, no Vendor_Notes and no Removal_Reports, and SHALL print one line naming the driver and the missing path.
5. IF the Reports_File is not valid JSON, or a Print_Report, Vendor_Note or Removal_Report lacks a field, THEN THE Generator SHALL stop and name the file, the entry by its position in its list, and the field.
6. IF a Print_Report whose SHA-256 equals the Package SHA-256, or any Vendor_Note, has a `model_name` that does not exactly match the name of a model the Data_File lists as served by the package, THEN THE Generator SHALL stop and name the model. Excluded models do not count as served.
7. IF a Print_Report has a SHA-256 different from the Package SHA-256 in the Data_File, THEN THE Generator SHALL leave the Print_Report out of the pages and SHALL print one line naming its model, date and SHA-256.
8. IF a Removal_Report has a SHA-256 different from the Package SHA-256 in the Data_File, THEN THE Generator SHALL leave the Removal_Report out of the pages and SHALL print one line naming its driver, date and SHA-256.
9. IF a Vendor_Note contains a Banned_Phrase, THEN THE Generator SHALL stop and name the model and the phrase.
10. IF a Data_File `driver.commit` is not 40 lowercase hexadecimal characters, or `driver.source` or `driver.commit_url` is not an `https://` URL with a host name, or `driver.commit_url` contains `{commit}`, or does not contain `driver.commit`, THEN THE Generator SHALL stop and name the file and the field.
11. IF any text field of a Print_Report, Vendor_Note or Removal_Report contains Private_Text, THEN THE Generator SHALL stop and name the file, the entry by its position in its list, the field and the kind of Private_Text, without printing the matched text.
12. THE repository SHALL contain an automated test that checks that each kind of Private_Text stops the Generator, and that model names such as "DCP-1610W" and plain sentences do not count as Private_Text.
13. IF the Generator stops under any criterion of this requirement, THEN THE Generator SHALL exit with a non-zero status and SHALL leave the output folder unchanged.
14. IF a Data_File has a `format` other than 2, a model whose `maker_fix_reason` is neither non-empty text nor `null`, or an excluded entry whose `printer` is not `true` or `false`, THEN THE Generator SHALL stop and name the file and the field.

15. THE Reports_File MAY hold the list `driver_notes`; each entry SHALL be exactly {"sentence": <non-empty text>}. THE Generator SHALL apply the checks of criteria 5, 9 and 11 to each Driver_Note as to a Vendor_Note sentence: a missing or bad field or an unknown key stops naming the entry, a Banned_Phrase stops, and Private_Text stops naming the kind. The agent SHALL write a Driver_Note only from the human's own words.
16. WHEN the Data_File `package` holds `same_files_as`, a list of SHA-256 values, THE Generator SHALL treat a Print_Report or Removal_Report whose `package_sha256` is in that list as shown, like one on the Package itself. The builder writes the list only after it checked that the installed files are byte for byte the same (installer-builder `--same-files-as`). The wording of the tested line does not change: it names no package.
### Requirement 2: Pages and file names

**User Story:** As a printer owner who lands from a search, I want one page for my model at a stable address, so that the link I found keeps working.

#### Acceptance Criteria

1. WHEN the Generator runs, THE Generator SHALL write the Home_Page, the Build_Page `build-it-yourself.html`, one Model_Page per model listed in each Data_File, one stylesheet, the Search_Script `search.js`, and the Site_Icon files `icon.svg` and `icon.png`.
2. THE Generator SHALL write no Model_Page for an excluded model.
3. THE Generator SHALL name each Model_Page `<slug>.html`, where the Slug of the model contains only `a`-`z`, `0`-`9` and `-`.
4. IF two models get the same Slug, whether from one driver or from two, THEN THE Generator SHALL write no file, exit with a non-zero status, and print an error naming both models and their drivers.
5. IF the Slug of a model is empty or equals a reserved slug (`index` or `build-it-yourself`), THEN THE Generator SHALL write no file, exit with a non-zero status, and print an error naming that model and its driver.
6. THE Home_Page SHALL list, in the section headed MODELS_HEADING, every served model of every Data_File in one Fold per `models[].manufacturer`, with the class `brand` and the summary BRAND_SUMMARY, where `{count}` is the number of served models of that manufacturer. Each brand Fold SHALL be closed in the HTML (no `open` attribute). The brand Folds SHALL be in alphabetical order of the manufacturer, case ignored, and the models in each Fold in `model_name` order, each linked to its Model_Page.
7. WHEN at least one Data_File lists an excluded entry with `printer` `true`, THE Home_Page SHALL list every excluded entry with `printer` `true` in one Fold with the summary EXCLUDED_SUMMARY, below the brand Folds in the same section, each as `<model_name>: <reason>` without a link, where `{count}` is the number of such entries. WHEN no Data_File lists such an entry, THE Home_Page SHALL have no excluded-model Fold.
8. THE Home_Page SHALL show a section headed MAKER_HEADING with MAKER_TEXT, then for each driver DRIVER_CREDIT with the driver's name and credit, followed by a Fold with the summary CREDIT_FOLD that holds the licence and a link to the source URL. Each driver's name, credit, licence and source URL SHALL be shown once.
9. WHEN the Generator runs twice on the same inputs with the same arguments, THE Generator SHALL write the same set of file names, with the same bytes in each file.
10. THE Home_Page SHALL show, as the first content of `<main>`, the First_Screen: two columns on a wide screen and one on a narrow screen. The first column holds HOME_HEADING as the main heading, HOME_LEAD, the search block of criterion 11, and under it QUIET_FACTS as one small quiet line. The second column holds the Outcome_Picture, drawn with HTML and CSS only: a blank sheet captioned SHEET_NOW, a printed sheet captioned SHEET_AFTER, and OUTCOME_CAPTION. Model_Pages keep "Free." in DOWNLOAD_LINE.
11. THE Home_Page SHALL have a search block with the label SEARCH_LABEL, the help line SEARCH_HELP, a search field with the placeholder SEARCH_PLACEHOLDER, and beside it a button with the text FIND_BUTTON in the style of the download button. Without the Search_Script, the search block SHALL stay hidden, the page SHALL show SEARCH_HINT, the brand Folds SHALL stay closed, and every served model SHALL be linked in the HTML. With the Search_Script, as described in the design: the hint is hidden and the block shown; one match, or a model chosen from the list, shows one Result_Card; several matches show a plain list of model names to choose from and RESULT_MANY or RESULT_TOO_MANY; no match shows SEARCH_NONE; the button with an empty field puts the cursor in the field and shows SEARCH_EMPTY.
12. THE Home_Page SHALL show, after the Good_To_Know section and the Maker section, a Fold with the class `familiar` and the summary FAMILIAR_HEADING, holding one item per entry of the fixed list FAMILIAR_ITEMS of the design, each item showing the item's text and its source and date, as a link to the item's URL when it has one, followed by FAMILIAR_NOTE. Each FAMILIAR_ITEMS URL SHALL pass `is_https`.
13. THE Home_Page SHALL show, last in `<main>`, the Build_Block: a plain card with the class `build-block` that holds HOME_BUILD_HEADING as its heading, HOME_BUILD_TEXT, and a plain text link to `build-it-yourself.html` with the class `build-link` and the text HOME_BUILD_LINK. The Build_Block SHALL hold no button.
14. THE Generator SHALL write `icon.svg` and `icon.png` with the four-bar mark of the design, and `icon.png` SHALL be a valid PNG image of 64 by 64 pixels.
15. THE Generator SHALL show SITE_NAME next to the mark in the top row of every page, in the `<title>` of every page, and as the window title of the Home_Page.
16. THE Generator SHALL write the model name and the reason of an excluded entry with `printer` `false` on no page.
17. THE Home_Page SHALL show its sections in this order: the First_Screen; a section headed HOW_HEADING with the four numbered cards of HOW_STEPS; the section of criterion 6 headed MODELS_HEADING; a section headed GOOD_HEADING with three points; the Maker section of criterion 8; the Fold of criterion 12; the Build_Block of criterion 13.
18. THE Result_Card SHALL show the model name, the model's tested line, one download button with the text DOWNLOAD_BUTTON that links to the Package as on the Model_Page, and a plain link RESULT_STEPS to the Model_Page. A click on the download button SHALL start the download and then take the same tab to that model's Model_Page at its install steps, so that the visitor sees the Open Anyway steps. Each Model_Page SHALL give its install steps the anchor `install`. The tested line SHALL be the sentence of Requirement 3.23 for that model, from the shown Print_Reports. The Generator SHALL write these values for each served model into its item in the brand Fold, so that the Search_Script reads them from the page.
19. THE first point of the Good_To_Know section SHALL come from the shown Print_Reports of all drivers: GOOD_PRINTED_NONE when no model has one, GOOD_PRINTED_ONE when one model has, and GOOD_PRINTED_MANY otherwise. The other two points SHALL be GOOD_MACS and GOOD_ONLY_PRINTING.
20. THE `{macos}` of QUIET_FACTS SHALL come from the same value as the macOS version of MACOS_SUPPORT and FOR_YOU, `MIN_MACOS` of the design.

### Requirement 3: Model page contents

**User Story:** As a printer owner who never opens Terminal, I want every step on one page, so that I can install the driver, print, and remove the driver again without help.

#### Acceptance Criteria

1. THE Model_Page SHALL show the model's `use_name` from the Data_File in the add-printer step as the exact name to expect in the "Use" field, and SHALL give numbered steps for choosing that name by hand in Printers & Scanners, in a Fold with the summary BY_HAND_SUMMARY.
2. THE Model_Page SHALL give the install steps `INSTALL_STEPS` of the design as three numbered steps (open the installer, add the printer, print), with the "Open Anyway" sub-steps naming each button and setting exactly as macOS shows it, with the names confirmed under Requirement 7 criterion 6.
3. THE Model_Page SHALL say, in one line with the class `macos-support`, MACOS_SUPPORT WHEN its driver has at least one shown Print_Report, and MACOS_SUPPORT_UNINSTALLED otherwise.
4. WHEN a shown Print_Report exists for the model, THE Model_Page SHALL carry the sentence "Printed on paper with macOS <major version> on <date>." It SHALL use the shown Print_Report with the latest date. The major version SHALL be the part of that report's macOS version before the first dot. The date SHALL be written as the day without a leading zero, the English month name and the four-digit year, for example "22 November 2026".
5. WHEN no shown Print_Report exists for the model, THE Model_Page SHALL carry the sentence "Nobody has reported a print with this model yet. It is on the list of the driver's authors."
6. WHEN one or more Vendor_Notes exist for the model, THE Model_Page SHALL show each Vendor_Note sentence unchanged, with its check date in the format given in criterion 4, after the tested line of criterion 23 and the macOS support line of criterion 3, and outside the FOR_YOU_HEADING box.
7. THE Model_Page SHALL carry exactly these sentences: "This installer adds printing only. It does not make the printer visible to an iPhone, and it does not set up scanning on a model that can scan."
8. THE Model_Page SHALL show in the technical Fold, for the Package and for the Source_Archive, the file name, the size given by `format_size` of criterion 20, and the SHA-256 from the Data_File. The download link for the Source_Archive in the technical Fold is the source link of criterion 24. THE Model_Page SHALL show no byte count.
9. THE Model_Page SHALL link to the upstream commit at the Data_File `driver.commit_url`, as written.
10. THE Model_Page SHALL contain an image element only as allowed by Requirement 4 criterion 11. Each install step and each sub-step SHALL be a separate `<li>`, so that a screenshot can be added after any step without editing the text of a step. Each screenshot of the design SHALL follow the sub-step it shows, inside that sub-step's `<li>`.
11. THE Model_Page SHALL credit the driver with its name, its credit and its licence identifier from the Data_File, only inside the technical Fold of criterion 19.
12. THE Model_Page SHALL have a section headed REMOVAL_HEADING on removing the driver, with numbered steps that need no Terminal, in a Fold with the summary REMOVAL_SUMMARY. The first step SHALL be to delete the printer in Printers & Scanners.
13. After the first step, THE Model_Page SHALL give one numbered step per folder that holds a path of the Data_File `installed` list, in the order in which each folder first appears in that list. Each step SHALL name the folder and the files in it that belong to the Package, and SHALL say: open the folder in Finder with Go > Go to Folder, select the files the step names, choose Move to Trash, and confirm with an administrator password.
14. THE step for the folder `/Library/Printers/PPDs/Contents/Resources/` SHALL name its files only by the common prefix `Resurrect-<driver id>-` and the number of `installed` paths in that folder, and SHALL list none of those paths.
15. THE step for the folder `/Library/Printers/Resurrect/<driver id>/` SHALL move that whole folder to the Trash, not the single files in it.
16. THE Model_Page SHALL show every path in the Data_File `installed` list in the technical Fold under FILES_HEADING, followed by a line that names the note file `/Library/Printers/Resurrect/<driver id>/SOURCE.txt` as the file that lists the same paths.
17. WHEN the driver has no shown Removal_Report, THE Model_Page SHALL show under the removal heading, outside the Fold, exactly: "Nobody has tried these removal steps yet. They will be checked on a real Mac before I call them tested."
18. WHEN the driver has a shown Removal_Report, THE Model_Page SHALL show under the removal heading, outside the Fold, exactly: "These removal steps were tried on macOS <major version> on <date>." It SHALL use the shown Removal_Report with the latest date, with the major version and the date written as in criterion 4.
19. THE Model_Page SHALL show its parts in this order: (1) a link to the Home_Page, the model's manufacturer, the heading MODEL_HEADING, and the line of Requirement 5 criterion 6 for a development build; (2) a box headed FOR_YOU_HEADING with FOR_YOU; (3) the tested line of criterion 23, then the macOS support line of criterion 3, then the Vendor_Notes of criterion 6, all outside the box; (4) the download button and the file line of criterion 20; (5) the install steps of criterion 2; (6) a box headed NOT_DONE_HEADING with the sentences of criterion 7; (7) the removal section of criteria 12 to 18; (8) one Fold with the summary TECH_SUMMARY that holds, in this order, the source link of criterion 24, the driver credit of criterion 11, the maker-fix line of criterion 26 when the model has one, the commit link of criterion 9, the facts of criterion 8, the path list of criterion 16, and last the build link of criterion 25.
20. THE Model_Page SHALL have exactly one download button: a link to the Package as given in Requirement 5, with the class `download` and the text DOWNLOAD_BUTTON, followed by DOWNLOAD_LINE as the only line under the button, where `{size}` is the Package size written by `format_size` as given in the design. The sizes in the technical Fold of criterion 8 use the same `format_size`.
21. THE Model_Page SHALL show WHY_BLOCKED in the install step that opens the installer. WHEN the Data_File has `package.notarized` `true` (package-signing), THE Model_Page SHALL instead show WHY_OPENS there, SHALL use OPEN_STEP_NOTARIZED as the first install step, DOWNLOAD_LINE_NOTARIZED under the download button, and no screenshot of the blocked package; the other steps stay.
22. THE Model_Page SHALL show each path of the Data_File `installed` list exactly once as page text with the class `path`; the only other place a full installed path appears in the page text SHALL be the line of criterion 16 that names `SOURCE.txt`.
23. THE Model_Page SHALL show, after the FOR_YOU_HEADING box and before the download button, a line with the class `tested` that holds the label TESTED_LABEL in its own element, followed by the sentence of criterion 4 or criterion 5.
24. THE Model_Page SHALL show, as the first item of the technical Fold of criterion 19, a link to the Source_Archive with the class `source-link` and the text SOURCE_LINK followed by the Source_Archive size written by `format_size`, using the same href rule as the download button of Requirement 5.
25. THE Model_Page SHALL show, as the last item of the technical Fold of criterion 19, one plain text link to `build-it-yourself.html` with the class `build-link` and the text MODEL_BUILD_LINK. The link SHALL have the plain link style of the design's "Look", with no button style.
26. WHEN a model's `maker_fix_reason` is not `null`, THE Model_Page SHALL show in the technical Fold one line with the class `maker-fix-line` that holds MAKER_FIX_LABEL in its own element, followed by the `maker_fix_reason` in an element with the class `maker-fix`. WHEN it is `null`, THE Model_Page SHALL have no such line.

27. THE Model_Page SHALL show each Driver_Note of its driver once, in file order, as one line of the class `driver-note` at the top of the TECH_SUMMARY Fold, before the source link, and nowhere else on the page. A driver without Driver_Notes shows none.
### Requirement 4: Safe, honest output

**User Story:** As a maintainer, I want every page checked for script, unescaped data and false claims, so that a page cannot run code or mislead.

#### Acceptance Criteria

1. THE Generator SHALL escape every value taken from a Data_File or Reports_File before writing it into HTML text or an HTML attribute value, replacing `&`, `<`, `>`, `"` and `'` with character references.
2. THE Generator SHALL write each model name, "Use" name, excluded-model reason, maker-fix reason, installed path and Vendor_Note sentence so that the text or attribute value a standard HTML parser reads back from the page equals the input value; a hypothesis property test SHALL check this for strings that include `&`, `<`, `>`, `"`, `'` and non-ASCII characters.
3. THE Generator SHALL write every page with no attribute whose name starts with `on` in any letter case and no attribute value that starts with `javascript:` in any letter case after leading whitespace is removed. Model_Pages and the Build_Page SHALL have no `<script>` element. The Home_Page SHALL have exactly one `<script>` element, `<script src="search.js" defer></script>`, empty and with no other attribute. The Search_Script SHALL be a fixed text of the Generator, built from no Data_File or Reports_File value, and SHALL load nothing. An `<img>` element is allowed only under criterion 11.
4. IF the text a standard HTML parser reads from the Home_Page or a Model_Page contains a Banned_Phrase, THEN THE Generator SHALL stop and name the page and the phrase.
5. THE repository SHALL contain an automated test that generates the site from test inputs and checks every generated page for each Banned_Phrase.
6. THE Generator SHALL write every page with `lang="en"` on the `<html>` element, and all text the Generator itself adds to a page SHALL be in English.
7. WHEN a page text or a Vendor_Note contains text such as "needs no driver" and no Banned_Phrase, THE Generator SHALL write the page without a stop; an automated test SHALL check this.
8. THE Generator SHALL write on every page, as the first element after `<meta charset="utf-8">`, exactly `<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'self'; script-src 'self'; img-src 'self'; form-action 'none'; base-uri 'none'">`.
9. THE Generator SHALL write pages, `style.css` and `search.js` that load nothing from outside the site: no `http:` or `https:` URL, `url(`, `@import` or `@font-face` in `style.css` or `search.js`, no banned API name of the design in `search.js`, no `<link>` element other than `<link rel="stylesheet" href="style.css">` and the two icon links of criterion 12, and no `<img>` element that breaks criterion 11. In `icon.svg`: no `http:` or `https:` other than the exact attribute `xmlns="http://www.w3.org/2000/svg"`, no `url(`, `@import`, `@font-face`, `<script` or `href`. IF `style.css`, `search.js` or `icon.svg` breaks this rule, THEN THE Generator SHALL stop and name the file and the reason.
10. THE Home_Page SHALL hold every served model and its link to the Model_Page in its HTML, inside the closed brand Folds, so that the page text a standard HTML parser reads with the `<script>` element removed lists and links every served model; an automated test SHALL check this.
11. THE Generator SHALL write an `<img>` element only when its `src` is a relative file name of the site (no scheme, no leading `//`, no leading `/`, and no `..` segment) that names a file the site contains, and only with a non-empty `alt` attribute. IF a page would hold an `<img>` that breaks this rule, THEN THE Generator SHALL stop and name the page and the reason.
12. THE Generator SHALL write on every page, in `<head>` after the stylesheet link, exactly `<link rel="icon" href="icon.svg" type="image/svg+xml">` and then `<link rel="icon" href="icon.png" type="image/png">`.
13. THE Generator SHALL write every `<a>` element whose `href` starts with `https://` with `target="_blank"` and `rel="noopener noreferrer"`. These links are the source links of the familiar section, the commit link, the driver source links in the sources block, the repository link on the Build_Page, and the Package and Source_Archive links when a Release_Base is given. THE Generator SHALL write every `<a>` element whose `href` is a relative file name of the site (a Model_Page, the Build_Page, the Home_Page, or a local copy of a Package or Source_Archive) with neither a `target` nor a `rel` attribute. IF a page would hold an `https://` link that lacks `target="_blank"` or `rel="noopener noreferrer"`, or a relative link with a `target` attribute, THEN THE Generator SHALL stop and name the page and the link.
14. THE maintainer SHALL speak as "I" on every page: no Fixed_Text or label SHALL contain the words "we", "our", "ours" or "us" in any letter case; an automated test SHALL check every text constant.

### Requirement 5: Local view and download links

**User Story:** As a maintainer, I want to view the full site locally before anything is public, so that I check it in a browser first.

#### Acceptance Criteria

1. THE Generator SHALL write the site into `build/site/` unless `--out` names another folder.
2. WHERE no Release_Base is given, THE Generator SHALL copy the Package and the Source_Archive of each Data_File into the site folder, byte for byte, and SHALL link to the copies with relative links that resolve from the Home_Page and from every Model_Page.
3. WHERE a Release_Base is given, THE Generator SHALL link each Package and Source_Archive as `<Release_Base>/<Release_Tag>/<file name>` with exactly one `/` between parts, SHALL copy no Package or Source_Archive into the site folder, and SHALL not contact the Release_Base.
4. IF the Release_Base is not an `https://` URL with a host name, THEN THE Generator SHALL exit with a non-zero status and a message that names the given value, before writing anything.
5. IF a Release_Base is given and any Data_File has `development_build` set to `true`, THEN THE Generator SHALL exit with a non-zero status and a message that names the Data_File, before writing anything.
6. IF a Data_File has `development_build` set to `true`, THEN THE Generator SHALL show the line "Development build. Do not publish." on the Home_Page and on each Model_Page of that driver.
7. IF the SHA-256 of a Package or Source_Archive next to the Data_File differs from the value in the Data_File, THEN THE Generator SHALL exit with a non-zero status and a message that names the file, before writing anything.
8. IF the Package or the Source_Archive named in a Data_File is not next to the Data_File, THEN THE Generator SHALL exit with a non-zero status and a message that names the missing file, before writing anything.
9. IF the output folder exists, is not empty, and holds no mark left by an earlier run of the Generator, THEN THE Generator SHALL exit with a non-zero status and a message that names the folder, and SHALL leave the folder unchanged.
10. IF `--out` or the Partial_Folder is a symbolic link, THEN THE Generator SHALL exit with a non-zero status and a message that names the path, and SHALL change nothing at that path or at `--out`.

### Requirement 6: Messages and exit status

**User Story:** As a maintainer, I want short, plain messages, so that I know what was written or what failed without reading a traceback.

#### Acceptance Criteria

1. WHEN the Generator finishes without a stop, THE Generator SHALL exit with status 0.
2. IF the work stops, including by an unexpected Python exception, THEN THE Generator SHALL exit with status 1.
3. IF the command-line arguments are invalid, THEN THE Generator SHALL exit with status 2 before reading any data file or writing any file.
4. IF the work stops, THEN THE Generator SHALL print to standard error exactly one line that names the step that stopped and the reason.
5. IF the work stops and `--debug` is given, THEN THE Generator SHALL print the Python traceback to standard error after that line. Without `--debug`, THE Generator SHALL print no traceback.
6. WHEN the Generator succeeds, THE Generator SHALL print to standard output the output folder, one line for each page written, and one line that says whether the download links point to local copies or to the Release_Base.
7. THE repository SHALL contain automated tests that check the exact text the Generator prints for every stop and every line named in Requirements 1 to 6, the exit status of each case, and the exact fixed sentences of Requirements 2 and 3, including every Fixed_Text.

### Requirement 7: The real check on paper

**User Story:** As a maintainer, I want the real check done step by step with the human, so that a report on the site is a fact the human saw.

#### Acceptance Criteria

1. THE real check SHALL follow "The real check" in product.md. WHEN it reads printer status or the page counter, it SHALL do so only with `python3 -m fakeprinter.capture`, unchanged.
2. WHEN a command of the real check uses `sudo`, installs the Package, changes a print queue, or sends a page, for example `lp`, THE agent SHALL show the command for the human to run in the human's own terminal, SHALL NOT run the command itself, and SHALL work from the output the human pastes.
3. THE agent SHALL run only commands of the real check that only read, for example `python3 -m fakeprinter.capture`, `lpstat`, `lpinfo -l -m`, `shasum` and reading the `*cupsFilter` lines of a queue's settings file in `/etc/cups/ppd/`, and SHALL show each one and run it only after the human says yes to that command.
4. IF the SHA-256 of the Package the human installs differs from the Package SHA-256 in the Data_File that is later published, THEN THE agent SHALL stop the real check and SHALL write no Print_Report. The agent SHALL get the installed Package's SHA-256 from a command the agent ran or from output the human pasted, shown in the session.
5. WHEN `lpstat` shows the job completed on a queue whose settings file in `/etc/cups/ppd/` names the Package's Filter in `*cupsFilter` or `*cupsFilter2`, with no other job for that printer waiting or completed between sending and completion, and the human has said what is on the paper, THE agent SHALL write one Print_Report. It SHALL record the job as `lpstat` shows it. WHEN the status queries or the page counter were not done, the Print_Report SHALL say so and why, in plain words. The Print_Report SHALL hold only the facts the human gave and command outputs shown in the session. It SHALL record whether macOS filled "Use" by itself or the human chose it, and SHALL list what was removed from the Mac before the check. It SHALL NOT call the Mac clean.
6. WHILE the human goes through the "Open Anyway" and "Use" windows, THE agent SHALL ask the human to compare each button and menu name with the Model_Page text. For each name the human says differs, THE agent SHALL change the Model_Page text to the name the human gave, before publishing.
7. THE agent SHALL NOT remove or change any print queue. Only the human removes queues, and only the queues the human names.
8. IF the human does not say the printer is ready, or a status query made before sending does not say it is ready, THEN THE agent SHALL NOT ask the human to send the page.
9. IF the job is not shown completed on such a queue, another job for that printer was waiting or completed in between, the page counter was read and has not risen within about three minutes after the job has left the queue, or the human has not said what is on the paper, THEN THE agent SHALL write no Print_Report and SHALL tell the human in plain words that the check is not done.
10. WHEN the print is done, THE agent SHALL ask the human to follow the removal steps of the Model_Page, and SHALL change the Model_Page text to what the human saw, before publishing.
11. WHEN the human says the removal steps are done, THE agent SHALL check that each installed path is gone with a read-only command such as `ls`, under criterion 3.
12. WHEN the check of criterion 11 shows every installed path gone, THE agent SHALL write one Removal_Report into the Reports_File only from what the human said in the session, with the date and macOS version the human gives and the Package SHA-256 shown in the session under criterion 4.
13. IF the check of criterion 11 shows any installed path still present, THEN THE agent SHALL write no Removal_Report and SHALL tell the human which paths remain.
14. IF a removal step turns out to need Terminal, THEN THE agent SHALL tell the human, and SHALL change the step text only with wording the human agrees to.
15. THE agent SHALL write a Vendor_Note into the Reports_File only from what the human said in the session, with the check date the human gives, and SHALL NOT write a Vendor_Note from its own research or a web search.
16. WHEN the agent writes the human's words into a Print_Report, Vendor_Note or Removal_Report, THE agent SHALL leave out all Private_Text, and SHALL show the human the exact text it will write and each part it left out, before writing. The Reports_File is committed to a public repository.

### Requirement 8: Publishing

**User Story:** As a maintainer, I want publishing done only after I say yes, so that nothing becomes public by accident.

#### Acceptance Criteria

1. THE agent SHALL start publishing only after the human says to publish.
2. WHEN a `git push`, `gh` or Pages command is due, THE agent SHALL show the full command and run it only after the human answers yes to that command.
3. IF the human does not answer yes to a shown command, THEN THE agent SHALL not run that command, SHALL run no later publishing command, and SHALL tell the human which steps were not done.
4. THE agent SHALL pass the checks of criteria 1, 5 to 10 and 22, in that order, before the first command that changes anything on GitHub. These commands are `git push`, `gh release create`, `gh release upload` and any change to the Pages settings.
5. WHEN publishing of a driver starts and the driver's Reports_File has at least one Print_Report, THE agent SHALL show the Package SHA-256 in the Data_File and the SHA-256 of the Print_Report with the latest date.
6. IF those two SHA-256 values differ, THEN THE agent SHALL stop publishing that driver before running any command for the driver, and SHALL say that the published Package must be the one checked on paper, with no rebuild in between.
7. IF the driver's Reports_File has no Print_Report, THEN THE agent SHALL publish that driver only after the human says by name to publish that driver without a print, for example splix when the human has no Samsung printer. The driver's Model_Pages carry the sentence of Requirement 3 criterion 5.
8. IF the working tree has uncommitted changes, or a Reports_File is not committed, THEN THE agent SHALL stop publishing and name the files.
9. THE agent SHALL run the Generator with the final `--release-base` into a new empty folder. IF the Generator exits with a non-zero status, THEN THE agent SHALL stop publishing and show the Generator output. This run applies the checks of Requirements 1, 4 and 5, including the development build, the SHA-256 of the files, the Banned_Phrases and the Private_Text.
10. THE agent SHALL run the read-only command `gh release view <Release_Tag>` for each Release_Tag, to learn whether the Release exists and which files it holds.
11. THE agent SHALL publish the folder written under criterion 9, without running the Generator again.
12. IF no Release with the Release_Tag exists, THEN THE agent SHALL create it with exactly the Package and the Source_Archive of that driver.
13. IF a Release with the Release_Tag exists and holds both files, THEN THE agent SHALL download both files and compute their SHA-256. WHEN both values equal those in the Data_File, THE agent SHALL skip creating the Release.
14. IF a Release with the Release_Tag exists and holds a file with a SHA-256 different from the Data_File, or a file other than the Package and the Source_Archive, THEN THE agent SHALL stop publishing before any change and tell the human which file differs.
15. IF a Release with the Release_Tag exists and lacks the Package or the Source_Archive, THEN THE agent SHALL upload only the missing file, after the human says yes under criterion 2.
16. THE agent SHALL use each Release_Tag for one Package and one Source_Archive only. THE agent SHALL replace or delete no file in a published Release, and SHALL use neither `--clobber` nor `gh release delete`.
17. WHEN the site is published, THE agent SHALL replace the whole content of the `gh-pages` branch with the folder of criterion 9 in one new commit, so that pages no longer generated are removed from the branch, and SHALL push that commit without force.
18. IF any publishing command fails, THEN THE agent SHALL run no later command, SHALL show the error output, and SHALL say which steps were done and which were not.
19. WHEN publishing starts again after a stop or a failure, THE agent SHALL start from criterion 1. Each step SHALL be safe to run again: a second run SHALL create no second Release for a Release_Tag and SHALL change no published file.
20. WHEN all publishing commands have run, THE agent SHALL download the Package and the Source_Archive from each GitHub Release, compute their SHA-256, and show each value next to the value in the Data_File.
21. IF a downloaded SHA-256 differs from the Data_File, THEN THE agent SHALL tell the human which file differs, SHALL not describe publishing as done, and SHALL change or delete nothing on GitHub until the human says what to do.
22. Before the first `git push`, THE agent SHALL ask the human for her GitHub noreply address, show it, and run the read-only commands `git log --all --format='%H %ae %ce'` and `git config user.email`. IF any commit has an author or committer email other than that address, or `git config user.email` is not that address, THEN THE agent SHALL stop publishing, show the hash and both emails of each such commit or the configured email, and change no commit.
23. Before the first `git push`, THE agent SHALL run `python3 -m resurrect.site.machinecheck` on the generated site folder and on every published `data.json` and `reports.json`. IF it exits non-zero, THEN THE agent SHALL stop publishing and show its output. The check reads the computer name, the LocalHostName and the user name at run time, and names file, line and kind, never the value.

### Requirement 9: The build-it-yourself page and the repository link

**User Story:** As a person whose printer is not on this site, or who wants the installer built on my own Mac, I want a page that tells me how to build it myself, so that I can make an installer from an open-source driver.

#### Acceptance Criteria

1. THE Generator SHALL write the Build_Page `build-it-yourself.html` with, in this order: BUILD_HEADING as its heading; BUILD_INTRO; the subheading BUILD_FOR_HEADING; a bullet list of BUILD_CASE_OWN and BUILD_CASE_NEW; the subheading BUILD_HOW_HEADING; a numbered list of the repository step of criterion 2 and BUILD_STEP_README; the power sentence BUILD_POWER; and the power link line of criterion 8.
2. WHERE `--repository` is given, THE Build_Page SHALL show as the first numbered step BUILD_STEP_REPO, with `{link}` a link to the Repository_URL that has the Repository_URL as its text. WHERE `--repository` is not given, THE Build_Page SHALL show BUILD_NO_REPO as the first numbered step.
3. IF the value of `--repository` is not an `https://` URL with a host name, or has a query or a fragment, THEN THE Generator SHALL exit with status 2 and a message that names the given value, before reading any Data_File or writing any file.
4. IF a Release_Base is given and `--repository` is not given, THEN THE Generator SHALL exit with status 2 and a message that says `--repository` is required with `--release-base`, before reading any Data_File or writing any file.
5. THE Generator SHALL link to the Build_Page from the Build_Block of the Home_Page with the text HOME_BUILD_LINK (Requirement 2 criterion 13) and from each Model_Page with the text MODEL_BUILD_LINK (Requirement 3 criterion 25), and from no other place.
6. THE Generator SHALL name Kiro in page text in two places only: HOME_BUILD_TEXT in the Build_Block of the Home_Page, and BUILD_POWER on the Build_Page. The human said the power is ready, so both say "my Kiro power". No page title, heading, button, link text, other Fixed_Text or label SHALL contain "Kiro" in any letter case, and no class name or file name of the site SHALL contain "kiro" in any letter case.
7. THE repository SHALL contain an automated test that generates the site from test inputs whose values do not contain "Kiro" and checks that the text a standard HTML parser reads from all generated pages together contains "Kiro", in any letter case, exactly twice: once on `index.html`, in HOME_BUILD_TEXT, and once on `build-it-yourself.html`, in BUILD_POWER.
8. WHERE `--repository` is given, THE Build_Page SHALL show after BUILD_POWER one line POWER_LINK, with `{link}` a link to `<Repository_URL>/tree/main/power` that has that URL as its text, where a trailing `/` of the Repository_URL is removed first. WHERE `--repository` is not given, that line SHALL be BUILD_NO_REPO.

### Requirement 10: Search engines and the custom domain

**User Story:** As a person whose printer prints blank pages, I want a search engine to find the page for my model, so that I reach the installer from a search.

#### Acceptance Criteria

1. Every page SHALL have a `<meta name="description">` after `<title>`: HOME_DESCRIPTION on the Home_Page, MODEL_DESCRIPTION with the model name on a Model_Page, BUILD_DESCRIPTION on the Build_Page, IPHONE_DESCRIPTION on the iPhone page.
2. WHEN `--site-url URL` is given, THE Generator SHALL check that URL is an https:// URL with a host name and no query or fragment, and add a trailing slash.
3. WHEN `--site-url` is given, THE Generator SHALL write `sitemap.xml` with one `<loc>` per page (the Home_Page as the bare URL) and `robots.txt` that allows everything and names the sitemap.
4. WHEN the URL is a custom domain at its root (not *.github.io), THE Generator SHALL also write `CNAME` with the host name, so that replacing the site folder keeps the GitHub Pages domain.

### Requirement 11: Download counts

**User Story:** As the maintainer, I want to see on the site how often each installer was downloaded, so that I know whether people find and use it.

#### Acceptance Criteria

1. WHEN `--downloads FILE` is given, THE Generator SHALL read a JSON object of file name to a whole number of at least 0, and stop when it is anything else.
2. WHEN `--downloads` is given, every Model_Page SHALL show MODEL_DOWNLOADS under the download line, and the Home_Page SHALL show HOME_DOWNLOADS under the quiet facts with the sum over every driver package; WHEN it is not given, neither line appears.
3. Each number SHALL sit in `<span class="downloads" data-files="...">N</span>`, where data-files names the package files it adds up, so that a published page can be updated without the data files.
4. `python3 -m resurrect.site.downloads update SITE --repo OWNER/NAME` SHALL rewrite only those numbers, from GitHub's release download counts, and change no other byte.
5. No page SHALL load anything from GitHub in the visitor's browser; the numbers are written into the pages.
6. A workflow SHALL run the update on the gh-pages branch and publish only when a number changed. While the hackathon judging runs it starts only by hand; afterwards it runs daily.

### Requirement 12: Counting downloads per model

**User Story:** As the maintainer, I want to know exactly how often the installer is downloaded for each model, so that I see which printers people bring back.

#### Acceptance Criteria

1. WHEN `--download-via URL` is given (https://), every "Download the installer" button SHALL link to `URL/d/<slug>?to=<release file URL>` (`iphone-sharing` on the iPhone page); every other link and the policy line stay as they are.
2. THE counter (worker/) SHALL redirect with 302 only to files under `https://github.com/miraia-studio/macos-print-again/releases/download/<tag>/<file>`, and answer 404 to anything else.
3. THE counter SHALL count a GET with a browser user agent under `<slug>` and `<slug>|<YYYY-MM-DD>`, and store nothing else: no IP address, no user agent.
4. THE counter SHALL not count HEAD requests, requests without a user agent or with an obvious bot user agent, and SHALL answer `/robots.txt` with `Disallow: /`.
5. `/stats?key=<STATS_KEY>` SHALL return every count as JSON; without the right key it answers 404.
6. WHEN `--download-via` is not given, every button links straight to the release file.
7. WHEN `--download-badges` is also given, every Model_Page and the iPhone page SHALL show `<img src="URL/badge/<slug>.svg" alt="Number of downloads">` under the download line, and the Home_Page `URL/badge/total.svg` under the quiet facts; the policy line SHALL then allow images from the counter's origin and nothing else more, and Requirement 4.11 SHALL accept exactly those image addresses.
8. THE counter SHALL answer `/badge/<slug>.svg` and `/badge/total.svg` with an SVG "Downloads: N" in the site's quiet colour; a badge request counts nothing.

## Fixed texts

Each line below is one Fixed_Text, word for word.

- SITE_NAME: "printagain"
- HOME_HEADING: "Does your printer print blank pages from your Mac?"
- HOME_LEAD: "Often the printer itself is fine. The Mac is using a general driver that the printer does not understand. Type your model, and you get a driver made for it."
- SEARCH_LABEL: "Your printer model"
- SEARCH_HELP: "The model name is usually on the front of the printer, for example DCP-1610W."
- SEARCH_PLACEHOLDER: "For example 1610"
- FIND_BUTTON: "Find my printer"
- SEARCH_HINT: "Find your printer's brand in the list further down and open it to see its models."
- SEARCH_NONE: "No model matches. Try only the number, for example 1610."
- SEARCH_EMPTY: "Type the model name first, for example 1610."
- RESULT_MANY: "{count} printers match. Choose yours:"
- RESULT_TOO_MANY: "{count} printers match. The first {limit} are shown. Type more of the model name, or choose yours:"
- RESULT_STEPS: "Steps for this model"
- QUIET_FACTS: "Free · No account · macOS {macos} or later · Printing only"
- SHEET_NOW: "Now"
- SHEET_AFTER: "After"
- OUTCOME_CAPTION: "The same printer and the same page: first with the general driver, then with a driver made for the printer."
- HOW_HEADING: "How it works"
- HOW_STEPS: "Type your printer model" / "Your printer appears under the field."; "Download the installer" / "One file. It goes to your Downloads folder."; "Open the installer" / "Some installers are signed by Apple and open straight away. Others are not signed yet, so the Mac first refuses to open them. The steps for your model say which, and show each click."; "Add the printer and print" / "In System Settings, choose the new driver for your printer. The steps for your model show where."
- MODELS_HEADING: "Every printer on the list"
- GOOD_HEADING: "Good to know"
- GOOD_PRINTED_NONE: "Nobody has reported a print with these installers yet. Every model here is on the list of its driver's authors."
- GOOD_PRINTED_ONE: "So far one model has printed with these installers: the {model}, on macOS {major}. The other models are on their driver authors' lists, but nobody has reported a print for them yet."
- GOOD_PRINTED_MANY: "So far {count} models have printed with these installers: {models}. The other models are on the driver authors' lists, but nobody has reported a print with these installers for them yet."
- GOOD_PRINTED_ITEM: "the {model}, on macOS {major}"
- GOOD_MACS: "The installers are built for Macs with Apple chips and for Intel Macs. So far only one of them has been installed, on one Mac."
- GOOD_ONLY_PRINTING: "It adds printing only. It does not set up scanning, or printing from an iPhone."
- MAKER_HEADING: "Who makes this"
- MAKER_TEXT: "I made this site after my own Brother printer printed blank pages on a new Mac. It is not a business. The drivers are written by their open-source authors; I only put them into an installer. All the code is public."
- DRIVER_CREDIT: "Driver: {name}, by {credit}."
- CREDIT_FOLD: "Licence and source code"
- BRAND_SUMMARY: "{manufacturer} ({count})"
- EXCLUDED_SUMMARY: "Models the drivers list but these installers do not serve ({count})"
- MACOS_SUPPORT_UNINSTALLED: "This package supports macOS {macos} and later. It was built and checked on macOS 26, but nobody has installed it yet."
- MODEL_HEADING: "{model_name} on a Mac"
- FOR_YOU_HEADING: "Is this for you?"
- FOR_YOU: "Yes, if you have a {model_name} and a Mac with macOS {macos} or later, and your pages come out blank or nothing prints." `{macos}` is `MIN_MACOS` of the design, 13.
- DOWNLOAD_BUTTON: "Download the installer"
- DOWNLOAD_LINE: "{file}, {size}. Free. Not signed yet, so step 1 takes a few more clicks."
- WHY_BLOCKED: "macOS opens an installer without asking only when it is signed with a certificate from Apple and checked by Apple. This installer is not signed yet. These steps tell macOS that you want to open it anyway."
- DOWNLOAD_LINE_NOTARIZED: "{file}, {size}. Free. Signed with my Apple Developer ID and checked by Apple."
- WHY_OPENS: "This installer is signed with my Apple Developer ID and checked by Apple, so macOS opens it without asking you to allow it first."
- OPEN_STEP_NOTARIZED: "Open the installer." with the sub-steps "In your Downloads folder, double-click {file}. The installer opens.", "Click Continue. On the page Standard Install on "Macintosh HD", click Install.", "macOS says: Installer is trying to install new software. Use Touch ID, or click Use Password… and enter your Mac password." and "When it says The installation was successful, click Close. If macOS asks whether to move the installer to the Trash, either answer is fine." Written from the windows of 2 December 2026 (installer lessons file).
- NOT_DONE_HEADING: "What this does not do"
- NOT_DONE: "This installer adds printing only. It does not make the printer visible to an iPhone, and it does not set up scanning on a model that can scan."
- REMOVAL_HEADING: "Remove the driver again"
- REMOVAL_SUMMARY: "Show the {count} removal steps"
- TECH_SUMMARY: "Technical details: driver, licence, checksums and installed files"
- FILES_HEADING: "Files the installer places ({count})"
- BY_HAND_SUMMARY: "If the Use field says something else"
- TESTED_LABEL: "How far this model is tested:"
- SOURCE_LINK: "Source code of this exact version"
- MAKER_FIX_LABEL: "Maker and model name changed by me:"
- HOME_BUILD_HEADING: "Build the installer yourself"
- HOME_BUILD_TEXT: "You can build the installer yourself on your own Mac: by hand, or with my Kiro power."
- HOME_BUILD_LINK: "How to build it yourself"
- MODEL_BUILD_LINK: "Build this installer yourself on your own Mac"
- FAMILIAR_HEADING: "What other people report"
- FAMILIAR_NOTE: "The first two are reports found on forums; the last one is mine. I cannot say whether this installer fixes each of them."
- BUILD_HEADING: "Build the installer yourself"
- BUILD_INTRO: "You can build the same installer on your own Mac. Everything on this site is made from public code."
- BUILD_FOR_HEADING: "This is for you if"
- BUILD_CASE_OWN: "your printer is here, but you want a package built on your own Mac;"
- BUILD_CASE_NEW: "your printer is not here, but an open-source driver supports it."
- BUILD_HOW_HEADING: "How"
- BUILD_STEP_REPO: "Open the repository: {link}"
- BUILD_STEP_README: "Follow the README. The build shows every command before it runs and never asks for your password."
- BUILD_NO_REPO: "The link to the source repository is added when the site is published."
- BUILD_POWER: "My Kiro power helps you write a recipe for another open-source driver and build its installer on your own Mac."
- POWER_LINK: "The power is in the repository: {link}"
