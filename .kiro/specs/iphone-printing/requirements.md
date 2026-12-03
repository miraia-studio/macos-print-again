# Requirements Document

## Introduction

A person prints from an iPhone on an old printer through the queue that already prints from the Mac. The Mac shares the queue (Printer Sharing, turned on by the person), and the Sharing_App announces it to iPhones while the person has it turned on. cupsd receives the job and converts it with our driver; the app converts nothing.

The rules are in `.kiro/steering/tech.md` ("The iPhone sharing app") and `product.md` (the exception). The facts behind the announcement are in `.kiro/steering/lessons-iphone-printing.md`: on 2 December 2026 the iPhone sent PDF for a document and for a photo, and both printed. This document does not repeat them.

## Glossary

- **Sharing_App**: the macOS app `printagain iPhone Sharing.app`.
- **Resurrect_Queue**: a local CUPS queue whose `printer-make-and-model` contains "(Resurrect)".
- **Announcement**: one Bonjour registration of a Resurrect_Queue made by the Sharing_App.
- **Working_TXT**: the TXT record of 2 December 2026 in the lessons file, with `rp`, `ty`, `adminurl` and `UUID` filled from the queue.
- **Service_Name**: the instance name of the Announcement, the name the iPhone shows.
- **App_Package**: the signed package that installs the Sharing_App.

## Requirements

### Requirement 1: Show the queues

**User Story:** As a person, I want to see which of my printers can be shared, so that I pick the one that already prints from my Mac.

#### Acceptance Criteria

1. THE Sharing_App SHALL list only Resurrect_Queues, by Service_Name.
2. WHEN no Resurrect_Queue exists, THE Sharing_App SHALL show NO_QUEUE and no switch.
3. FOR each listed queue, THE Sharing_App SHALL show whether `printer-is-shared` is true.
4. WHEN a queue is not shared, THE Sharing_App SHALL show SHARING_OFF with the path in System Settings, and SHALL not let the person turn the Announcement on for it.
5. THE Sharing_App SHALL read the queues again when its window becomes active, so a change made in System Settings shows without a restart.

### Requirement 2: Announce only while turned on

**User Story:** As a person, I want my printer visible to my iPhone only while I want it, because anyone on the network can then print.

#### Acceptance Criteria

1. WHEN the Sharing_App starts, THE Sharing_App SHALL announce nothing.
2. WHEN the person turns a shared queue on, THE Sharing_App SHALL register `_ipps._tcp` with the subtypes `_universal` and `_print`, port 631, the Service_Name and the Working_TXT, with `DNSServiceRegister`.
3. AT most one Announcement SHALL exist at a time; turning another queue on SHALL end the first.
4. WHEN the person turns it off, or the Sharing_App quits, THE Sharing_App SHALL end the Announcement with `DNSServiceRefDeallocate`.
5. WHILE an Announcement exists, THE Sharing_App SHALL show WARNING_ON.
6. IF the registration fails, THEN THE Sharing_App SHALL show REGISTER_FAILED with the error number and SHALL show the switch as off.

### Requirement 3: The Service_Name

**User Story:** As a person, I want the name on the iPhone to be the printer's, not my computer's or my own.

#### Acceptance Criteria

1. THE Service_Name SHALL be the queue's `printer-info` without a trailing ` @ <anything>`.
2. IF that is empty, or contains the computer name, the LocalHostName or the user name (any letter case), THEN THE Service_Name SHALL be the queue's `printer-make-and-model`.
3. THE Service_Name SHALL be cut to at most 63 bytes of UTF-8 without splitting a character.
4. A test SHALL check criteria 1 to 3 with synthetic names, including a `printer-info` that ends in ` @ <host>`, one that holds the user name in another letter case, and one longer than 63 bytes.

### Requirement 4: The Working_TXT

#### Acceptance Criteria

1. THE Working_TXT SHALL hold exactly these keys in this order: `rp=printers/<queue name>`, `ty=<printer-make-and-model>`, `adminurl=https://<LocalHostName>.local.:631/printers/<queue name>`, `note=`, `pdl=application/pdf,image/jpeg,image/pwg-raster,image/urf`, `Color=F`, `Duplex=F`, `UUID=<printer-uuid without urn:uuid:>`, `TLS=1.2`, `URF=CP1,IS1-4-5-19,MT1-2-3-4-5-6,RS600,V1.4,W8`, `txtvers=1`, `qtotal=1`.
2. IF `printer-uuid` does not start with `urn:uuid:`, or any key and value is longer than 255 bytes, THEN THE Sharing_App SHALL not announce and SHALL show TXT_FAILED.
3. A test SHALL check that the Working_TXT for a synthetic queue equals the record in the lessons file with the placeholders filled, byte for byte, as `DNSServiceRegister` receives it (length-prefixed entries).

### Requirement 5: Recent jobs

**User Story:** As a person, I want to see that my job went through, so that I know whether to look at the printer.

#### Acceptance Criteria

1. WHILE an Announcement exists, THE Sharing_App SHALL show the last five jobs of that queue with job number, state (waiting, printing, done, stopped, cancelled, aborted) and the time, read with `cupsGetJobs2` every five seconds.
2. THE Sharing_App SHALL not show job names or document names.
3. THE Sharing_App SHALL show JOB_DONE_NOTE under the list: a finished job means the printer took it, and only the paper shows that it printed.

### Requirement 6: What the app never does

1. THE Sharing_App SHALL never change a queue, `cupsd.conf` or the Printer Sharing setting, never ask for an administrator password, and never start another program.
2. THE Sharing_App SHALL link only against libraries under `/usr/lib/` and `/System/`, and SHALL hold no Python.
3. THE Sharing_App SHALL be universal (`arm64`, `x86_64`) with `minos` 13.0 for both halves.

### Requirement 7: Build and package

1. `python3 -m resurrect.iphone build --out <dir>` SHALL compile the app with `swiftc` for both architectures, join them with `lipo`, write the bundle and `Info.plist`, and check it with `lipo -archs` and `otool` as the builder checks a filter.
2. WITH `--sign-application` and `--sign-installer`, it SHALL sign the app with the hardened runtime, make the App_Package as in `tech.md`, check it (no scripts, one component at `/Applications`, owner 0:0, `BundleIsRelocatable` false, minimum 13.0, `<title>`), sign it, and write `data.json`.
3. THE builder's `notarize` command SHALL notarize the App_Package unchanged.
4. `data.json` SHALL hold `format` 1, `app` (`name`, `version`, `bundle_id`), `package` (`file`, `sha256`, `size`, `signed`, `notarized`), `installed` (path and mode), and `built_with` (`macos`, builder version).

### Requirement 8: The real check

1. The human downloads the notarized App_Package from a draft GitHub Release; THE agent runs `xattr -l` and `shasum -a 256` on it and compares with `data.json`.
2. THE agent records each window macOS shows from the double-click to the end of the installer, and the first start of the Sharing_App.
3. The human turns on Printer Sharing and the app, says the printer is ready, and prints one sheet from the iPhone. The print counts when `lpstat` shows the job completed on that queue, user `mobile`, with no other job for the printer between, and the human says what is on the paper.
4. AFTER the human turns the app off, the human says whether the iPhone still lists the printer.
5. Facts go to `lessons-iphone-printing.md`; `iphone/reports.json` only from the human's words.

### Requirement 9: The iPhone page of the site

1. WHEN `python3 -m resurrect.site` is given `--iphone <app data.json>`, THE Generator SHALL write `iphone.html` with the download of the App_Package (a local copy, or `<release base>/iphone-sharing-<version>/<file>`), the steps, the warning that anyone on the network can print without a password, what the app does not do, the SHA-256, and one fact sentence from `iphone/reports.json` for that package's SHA-256, or the sentence that nobody has reported a print through this version yet.
2. THE Home_Page SHALL link to `iphone.html`, and each Model_Page SHALL say that the installer does not by itself make the printer visible to an iPhone, that a separate app does, tried only with the Brother DCP-1610W, with a link; both only when `iphone.html` is written.
3. WITH `--release-base`, a development build of the app SHALL stop the Generator.
4. The texts are in `resurrect/site/iphonepage.py`. The steps for installing the app and the Printer Sharing path were not yet seen for the App_Package; they are corrected from the real check of Requirement 8.

## Fixed texts

- NO_QUEUE: `No printer here uses a printagain driver yet. Install the driver for your printer first.`
- SHARING_OFF: `Printer Sharing is off for this printer. Turn it on in System Settings → Printers & Scanners → click the printer → Share this printer on the network.` The path the human used in the real check of 3 December 2026; the text wraps in the window instead of being cut off.
- WARNING_ON: `While this is on, anyone on this network can print on this printer without a password.`
- REGISTER_FAILED: `The printer could not be announced (error {code}).`
- TXT_FAILED: `This printer's details cannot be announced.`
- HOW_TO, above the queues: `To print from your iPhone, click Show to iPhone. Keep this window open while you print. Closing it stops the sharing.` Added after the first check, where the human found the checkbox hard to find and expected the window to close.
- SHOW_BUTTON / STOP_BUTTON, the one button per shared queue, instead of a checkbox: `Show to iPhone` / `Stop showing`. While on, SHOWING_NOW: `Your iPhone can see this printer now.`
- JOB_DONE_NOTE: `"Done" means the printer took the job. Look at the paper to see that it printed.`
