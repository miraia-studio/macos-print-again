# Requirements Document

## Introduction

The website generator reads the Data_File of one or more drivers and each driver's Reports_File, and writes a static site: a Home_Page and one Model_Page per model. The site is viewed locally first, then published after the human says yes. This spec also covers the real check on paper and publishing; both are task lists the agent walks through with the human, not programs.

Binding rules are in `.kiro/steering/product.md` (model page contents, the two fixed sentences, the real check), `.kiro/steering/tech.md` (the website section) and `.kiro/steering/structure.md`. The Data_File format is fixed in `.kiro/specs/installer-builder/design.md`. This document does not repeat them.

## Glossary

- **Generator**: the command `python3 -m resurrect.site`.
- **Data_File**: `data.json` written by the installer-builder, with the Package and the Source_Archive next to it.
- **Reports_File**: `recipes/<id>/reports.json`. It holds Print_Reports, Vendor_Notes and Removal_Reports. Each Print_Report and Vendor_Note names a `model_name` from the Data_File. A Removal_Report belongs to the driver.
- **Print_Report**: the facts of one print on paper that the human confirmed: model name, date, macOS version, package SHA-256, whether macOS filled "Use" by itself or the human chose it, page counter before and after, what was on the paper, and what was removed from the Mac before the check.
- **Vendor_Note**: one sentence of fact about the vendor's own driver for one model, given by the human, with the date the human checked it.
- **Removal_Report**: the human's confirmation that the removal steps of the Model_Page worked for this driver: date, macOS version and Package SHA-256, all given by the human.
- **Shown**: a Print_Report or Removal_Report is shown when its SHA-256 equals the Package SHA-256 in the Data_File (see Requirement 1 criteria 7 and 8).
- **Home_Page**: `index.html`.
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

### Requirement 2: Pages and file names

**User Story:** As a printer owner who lands from a search, I want one page for my model at a stable address, so that the link I found keeps working.

#### Acceptance Criteria

1. WHEN the Generator runs, THE Generator SHALL write the Home_Page, one Model_Page per model listed in each Data_File, and one stylesheet.
2. THE Generator SHALL write no Model_Page for an excluded model.
3. THE Generator SHALL name each Model_Page `<slug>.html`, where the Slug of the model contains only `a`-`z`, `0`-`9` and `-`.
4. IF two models get the same Slug, whether from one driver or from two, THEN THE Generator SHALL write no file, exit with a non-zero status, and print an error naming both models and their drivers.
5. IF the Slug of a model is empty or equals `index`, THEN THE Generator SHALL write no file, exit with a non-zero status, and print an error naming that model and its driver.
6. THE Home_Page SHALL list every model grouped under its driver, each with a link to its Model_Page.
7. THE Home_Page SHALL list every excluded model under its driver, with its reason as plain text and without a link.
8. THE Home_Page SHALL show, for each driver, its name, credit, licence and source URL.
9. WHEN the Generator runs twice on the same inputs with the same arguments, THE Generator SHALL write the same set of file names, with the same bytes in each file.
10. THE Home_Page SHALL show, above the list of models, exactly these sentences: "This site is for people with an older printer and a Mac, whose pages do not print or come out blank. For each printer model listed below, you get one installer package with an existing open-source driver, step-by-step instructions, and the source code of the exact version we built. The drivers are written by their open-source authors; we only package them."

### Requirement 3: Model page contents

**User Story:** As a printer owner who never opens Terminal, I want every step on one page, so that I can install the driver, print, and remove the driver again without help.

#### Acceptance Criteria

1. THE Model_Page SHALL show the model's `use_name` from the Data_File as the exact name to expect in the "Use" field, and SHALL give numbered steps for choosing that name by hand in Printers & Scanners if macOS picked another driver.
2. THE Model_Page SHALL give numbered "Open Anyway" steps for opening an unsigned Package, naming each button and setting exactly as macOS shows it, with the names confirmed under Requirement 7 criterion 6.
3. THE Model_Page SHALL say that the Package supports macOS 13 and later and that only macOS 26 was tested.
4. WHEN a shown Print_Report exists for the model, THE Model_Page SHALL carry the sentence "Printed on paper with macOS <major version> on <date>." It SHALL use the shown Print_Report with the latest date. The major version SHALL be the part of that report's macOS version before the first dot. The date SHALL be written as the day without a leading zero, the English month name and the four-digit year, for example "22 November 2026".
5. WHEN no shown Print_Report exists for the model, THE Model_Page SHALL carry the sentence "Nobody has reported a print with this model yet. It is on the list of the driver's authors."
6. WHEN one or more Vendor_Notes exist for the model, THE Model_Page SHALL show each Vendor_Note sentence unchanged, with its check date in the format given in criterion 4.
7. THE Model_Page SHALL carry exactly these sentences: "This installer does not make the printer visible to an iPhone. It does nothing for scanning."
8. THE Model_Page SHALL show the Package and the Source_Archive. Each SHALL have a download link as given in Requirement 5 and the file name, the size in bytes and the SHA-256 from the Data_File.
9. THE Model_Page SHALL link to the upstream commit at the Data_File `driver.commit_url`, as written.
10. THE Model_Page SHALL contain no image element. Each "Open Anyway" step SHALL be a separate numbered item, so that a screenshot can be added after any step without editing the text of a step.
11. THE Model_Page SHALL credit the driver with its name, its credit and its licence identifier from the Data_File.
12. THE Model_Page SHALL have a section on removing the driver, with numbered steps that need no Terminal. The first step SHALL be to delete the printer in Printers & Scanners.
13. After the first step, THE Model_Page SHALL give one numbered step per folder that holds a path of the Data_File `installed` list, in the order in which each folder first appears in that list. Each step SHALL name the folder and the files in it that belong to the Package, and SHALL say: open the folder in Finder with Go > Go to Folder, select the files the step names, choose Move to Trash, and confirm with an administrator password.
14. THE step for the folder `/Library/Printers/PPDs/Contents/Resources/` SHALL name its files by the common prefix `Resurrect-<driver id>-` and the number of `installed` paths in that folder, and SHALL show the full list of those paths below the step.
15. THE step for the folder `/Library/Printers/Resurrect/<driver id>/` SHALL move that whole folder to the Trash, not the single files in it.
16. THE removal section SHALL show every path in the Data_File `installed` list, and SHALL name the note file `/Library/Printers/Resurrect/<driver id>/SOURCE.txt` as the file that lists the same paths.
17. WHEN the driver has no shown Removal_Report, THE Model_Page SHALL show above the removal steps exactly: "Nobody has tried these removal steps yet. They will be checked on a real Mac before we call them tested."
18. WHEN the driver has a shown Removal_Report, THE Model_Page SHALL show above the removal steps exactly: "These removal steps were tried on macOS <major version> on <date>." It SHALL use the shown Removal_Report with the latest date, with the major version and the date written as in criterion 4.

### Requirement 4: Safe, honest output

**User Story:** As a maintainer, I want every page checked for script, unescaped data and false claims, so that a page cannot run code or mislead.

#### Acceptance Criteria

1. THE Generator SHALL escape every value taken from a Data_File or Reports_File before writing it into HTML text or an HTML attribute value, replacing `&`, `<`, `>`, `"` and `'` with character references.
2. THE Generator SHALL write each model name, "Use" name, excluded-model reason, installed path and Vendor_Note sentence so that the text or attribute value a standard HTML parser reads back from the page equals the input value; a hypothesis property test SHALL check this for strings that include `&`, `<`, `>`, `"`, `'` and non-ASCII characters.
3. THE Generator SHALL write the Home_Page and every Model_Page with no `<script>` element, no attribute whose name starts with `on` in any letter case, and no attribute value that starts with `javascript:` in any letter case after leading whitespace is removed.
4. IF the text a standard HTML parser reads from the Home_Page or a Model_Page contains a Banned_Phrase, THEN THE Generator SHALL stop and name the page and the phrase.
5. THE repository SHALL contain an automated test that generates the site from test inputs and checks every generated page for each Banned_Phrase.
6. THE Generator SHALL write every page with `lang="en"` on the `<html>` element, and all text the Generator itself adds to a page SHALL be in English.
7. WHEN a page text or a Vendor_Note contains text such as "needs no driver" and no Banned_Phrase, THE Generator SHALL write the page without a stop; an automated test SHALL check this.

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
7. THE repository SHALL contain automated tests that check the exact text the Generator prints for every stop and every line named in Requirements 1 to 6, the exit status of each case, and the exact fixed sentences of Requirements 2 and 3.

### Requirement 7: The real check on paper

**User Story:** As a maintainer, I want the real check done step by step with the human, so that a report on the site is a fact the human saw.

#### Acceptance Criteria

1. THE real check SHALL follow "The real check" in product.md, and SHALL read printer status and the page counter only with `python3 -m fakeprinter.capture`, unchanged.
2. WHEN a command of the real check uses `sudo`, installs the Package, changes a print queue, or sends a page, for example `lp`, THE agent SHALL show the command for the human to run in the human's own terminal, SHALL NOT run the command itself, and SHALL work from the output the human pastes.
3. THE agent SHALL run only commands of the real check that only read, for example `python3 -m fakeprinter.capture`, `lpstat`, `lpinfo -l -m` and `shasum`, and SHALL show each one and run it only after the human says yes to that command.
4. IF the SHA-256 of the Package the human installs differs from the Package SHA-256 in the Data_File that is later published, THEN THE agent SHALL stop the real check and SHALL write no Print_Report. The agent SHALL get the installed Package's SHA-256 from a command the agent ran or from output the human pasted, shown in the session.
5. WHEN the page counter read after the job has left the queue is higher than the counter read before the job was sent, and the human has said what is on the paper, THE agent SHALL write one Print_Report. The Print_Report SHALL hold only the facts the human gave and command outputs shown in the session. It SHALL record whether macOS filled "Use" by itself or the human chose it, and SHALL list what was removed from the Mac before the check. It SHALL NOT call the Mac clean.
6. WHILE the human goes through the "Open Anyway" and "Use" windows, THE agent SHALL ask the human to compare each button and menu name with the Model_Page text. For each name the human says differs, THE agent SHALL change the Model_Page text to the name the human gave, before publishing.
7. THE agent SHALL NOT remove or change any print queue. Only the human removes queues, and only the queues the human names.
8. IF either of the two status queries made before sending does not say the printer is ready, THEN THE agent SHALL NOT send the page.
9. IF the page counter has not risen within about three minutes after the job has left the queue, or the human has not said what is on the paper, THEN THE agent SHALL write no Print_Report and SHALL tell the human in plain words that the check is not done.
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
