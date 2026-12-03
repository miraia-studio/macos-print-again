# Implementation Plan: iphone-printing

## Overview

The order was decided by the human: signing mechanism first (package-signing tasks 3 to 6), then this app, then the checks on paper, then the site. When the iPhone part drops out of the submission is the human's decision.

Rules for every task: the rules of the installer-builder tasks apply. Swift code only in `iphone/`, Python in `resurrect/iphone/`. No task sends anything to Apple, GitHub or a printer, changes a queue or uses `sudo` without the human's yes for that command. Read-only commands run without asking. Every task ends with `.venv/bin/python -m unittest`, shown in the chat.

## Tasks

- [x] 0. Photo check with the Working_TXT (package-signing plan, task 2)
  - Done on 2 December 2026: the iPhone sent `application/pdf` for a photo; job completed; the human said it printed fine. In the lessons file.

- [x] 1. Logic.swift and its test
  - `Logic.swift` and `Tests/LogicTests.swift` as in design.md; `tests/test_iphone_logic.py`. The Working_TXT test uses the record of the lessons file with synthetic values.
  - _Requirements: 1.1, 3.1 to 3.4, 4.1 to 4.3, 5.2, Fixed texts_

- [x] 2. The app (demo on 2 December with the checkbox: seen on the iPhone, gone after off and after quit; the button that replaced the checkbox has not been seen by the human yet)
  - `Cups.swift`, `Bonjour.swift`, `App.swift`, `Bridge.h`; `Info.plist` written by `resurrect/iphone/compile.py`; `resurrect/iphone` `build`; `tests/test_iphone_build.py`.
  - Demo with the human: she opens the app from `build/`, turns it on; `dns-sd -B _ipps._tcp,_universal local.` lists the name; the iPhone lists it; after off and after quit the iPhone does not (the human says).
  - _Requirements: 1 to 6, 7.1_

- [x] 3. The App_Package (1.0, notarized, SHA-256 3f22abc3…b2f8)
  - `resurrect/iphone` `package` with the signing arguments; checks; `data.json`; `notarize` after a yes. Tests with a fake `system.run`.
  - _Requirements: 7.2 to 7.4_

- [x] 4. Real check of the App_Package (3 December: job 60 from the iPhone, user mobile)
  - As in Requirement 8, after the signed brlaser check (package-signing task 9).
  - _Requirements: 8.1 to 8.5_

- [x] 5. The iPhone page of the site (code and tests; the install steps and the Printer Sharing path are corrected after task 4)
  - Download, steps, WARNING_ON, what the app does not do, one sentence of fact from `iphone/reports.json`; the model pages say printing from an iPhone was tried only with the Brother DCP-1610W; the site reads the app's `data.json`. Tests for texts, escaping, CSP and links.
