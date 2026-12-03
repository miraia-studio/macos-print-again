# Implementation Plan: package-signing

## Overview

Mechanism first (tasks 2 to 5), then the iPhone app in its own spec, then the signed brlaser package and the real checks, then the site. The order was decided by the human.

Rules for every task: the rules of the installer-builder tasks apply. No task sends anything to Apple, to GitHub or to a printer, or uses `sudo`, without the human's yes for that command. Every task ends with `.venv/bin/python -m unittest`, shown in the chat.

## Tasks

- [x] 1. Steering, this spec and the hook text
  - `tech.md`, `product.md`, `structure.md`, `lessons-iphone-printing.md`; the text of the privacy hook for the Agent Hooks panel; a read-only scan of the repository with the hook's rules, reported to the human.

- [x] 2. `._` entries, at most one hour (result: they come from `pkgbuild`; rule kept; installer lessons file)
  - Count `._` entries in each component Payload right after `pkgbuild` and in the same component after `pkgcheck.repack`, on a synthetic package under a temporary folder.
  - If they appear at the repack, fix the repack, add a test, and change the `._` rule in `tech.md` and the installer-builder spec. If they are already there after `pkgbuild`, record the counts in the installer lessons file and keep the rule.

- [x] 3. Sign the filter
  - `sign.py` `sign_program`, `has_runtime`; `--sign-application` in `build`. Tests as in design.md.
  - Demo after a yes: a development build with `--sign-application`; `codesign -dv` shows the Authority lines.
  - _Requirements: 1.1 to 1.4_

- [x] 4. The title
  - `edit_distribution` and the `pkgcheck` check. Tests.
  - _Requirements: 2.1 to 2.3_

- [x] 5. Sign the package
  - `sign_package`, `developer_id_signed`, `--sign-installer`, the stop without `--sign-application`, `signed` and `notarized` in `data.json`. Tests.
  - Demo after a yes: a development build signed with both identities; `pkgutil --check-signature` output recorded in the installer lessons file.
  - _Requirements: 3.1 to 3.5_

- [x] 6. notarize
  - `notarize.py` and the subcommand. Tests as in design.md.
  - Demo after a yes: the development package of task 5 sent to Apple; status, `stapler validate` and `spctl` output recorded.
  - _Requirements: 4.1 to 4.7_

- [x] 7. The iPhone app (spec `iphone-printing`, tasks 1 to 4, all done there)

- [x] 8. The signed brlaser package (6.2.8.1, notarized, SHA-256 51a943fc…b564)
  - A new package version in `recipes/brlaser/recipe.json`; `build` with `--identifier-prefix io.github.miraia-studio.resurrect` and both identities; then `notarize`. The human runs or approves each command.

- [x] 9. Real check of the signed package (d07d16e0…f1f1: jobs 58 old queue and 59 new queue, 3 December)
  - As in Requirement 6. Facts go to the installer lessons file; `reports.json` only from the human's words.
  - _Requirements: 6.1 to 6.5_

- [x] 10. Site and power
  - `INSTALL_STEPS_NOTARIZED` from task 9, the switch by `package.notarized`, `product.md` where it describes the model page. SKILL.md: a general section on signing with one's own Developer ID, no names; the copy command; the maintainer's name and Team ID added to the power's ban list. Tests.
  - _Requirements: 5.1 to 5.3_
