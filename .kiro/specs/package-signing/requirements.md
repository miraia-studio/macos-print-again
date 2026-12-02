# Requirements Document

## Introduction

A person downloads a package from the site and opens it without "Open Anyway". The Builder signs the filter and the package with the maintainer's Developer ID, and a new command notarizes a finished output folder. The site's install steps are rewritten from what macOS showed for the notarized package after a real download.

The rules for signing, the order of work and the identity names are in `.kiro/steering/tech.md` ("Signing and notarization"). The package rules are in the installer-builder spec. This document does not repeat them.

## Glossary

- **Builder**: `python3 -m resurrect.builder`.
- **Application_Identity**, **Installer_Identity**: the values of `--sign-application` and `--sign-installer`, names of signing identities in the keychain.
- **Profile**: the value of `--keychain-profile`, a keychain profile of `notarytool`.
- **Output_Folder**: a folder the Builder wrote with `build`, holding a Package and `data.json`.
- **Signed_Package**: a Package signed with `productsign`.
- **Notarized_Package**: a Signed_Package that Apple accepted and that carries a stapled ticket.

## Requirements

### Requirement 1: Sign the Filter

**User Story:** As a maintainer, I want the filter signed with the hardened runtime, so that Apple can notarize the package that holds it.

#### Acceptance Criteria

1. WHEN `build` is given `--sign-application <name>`, THE Builder SHALL run `codesign --force --sign <name> --options runtime --timestamp <filter>` after the filter checks and before staging, with `<name>` as one argument.
2. AFTER signing, THE Builder SHALL run `codesign --verify --strict <filter>` and `codesign --display --verbose=2 <filter>`, and SHALL stop IF the display output does not show the runtime flag.
3. IF a `codesign` command fails, THEN THE Builder SHALL stop at the step `sign` with the command, the exit status and the last lines of its error output.
4. WHEN `--sign-application` is not given, THE Builder SHALL run no `codesign` command and SHALL build the same package as before.

### Requirement 2: Name the installer

**User Story:** As a person installing, I want the installer to say what it installs, instead of "Welcome to the  Installer".

#### Acceptance Criteria

1. THE Builder SHALL add a `<title>` element to the distribution file with the text `printagain <id> <package version>`.
2. IF the distribution file already has a `<title>`, THEN THE Builder SHALL stop.
3. THE package check SHALL stop IF the expanded `Distribution` has no `<title>` with that text.

### Requirement 3: Sign the Package

**User Story:** As a maintainer, I want the package signed after every check, so that the signature covers the very bytes that were checked.

#### Acceptance Criteria

1. WHEN `build` is given `--sign-installer <name>`, THE Builder SHALL run `productsign --sign <name> --timestamp <unsigned> <signed>` after the repack and every package check, and SHALL replace the Package with the signed file.
2. AFTER signing, THE Builder SHALL run `pkgutil --check-signature <package>` and SHALL stop IF its output does not say the package is signed by a Developer ID certificate.
3. AFTER `productsign`, THE Builder SHALL not repack, expand into the Package's place or otherwise change the Package.
4. THE Data_File SHALL have `package.signed` (`true` or `false`) and `package.notarized` (`false` after `build`). The SHA-256 and size SHALL be those of the Package as written.
5. IF `--sign-installer` is given without `--sign-application`, THEN THE Builder SHALL stop before fetching, because Apple does not notarize a package holding an unsigned program.

### Requirement 4: Notarize an Output_Folder

**User Story:** As a maintainer, I want one command that notarizes and staples a finished package, so that the published file opens without a block.

#### Acceptance Criteria

1. WHEN `notarize <out-folder> --keychain-profile <profile>` is run, THE Builder SHALL read `data.json`, SHALL find the Package it names next to it with the SHA-256 it names, and SHALL stop IF the Package is missing, differs, or `package.signed` is not `true`.
2. BEFORE sending, THE Builder SHALL print `Next: ` with the `notarytool` command and the sentence `This sends the package to Apple.` and SHALL ask `Send it? [y/N] `; only `y` or `yes` is yes. Otherwise it SHALL send nothing and exit with status 1.
3. THE Builder SHALL run `xcrun notarytool submit <package> --keychain-profile <profile> --wait --output-format json` and read the `id` and `status` from its output.
4. WHEN the status is `Accepted`, THE Builder SHALL run `xcrun stapler staple <package>`, `xcrun stapler validate <package>` and `spctl --assess --type install -v <package>`, SHALL stop IF any of them fails, and SHALL then rewrite `data.json` with `package.notarized` `true` and the new SHA-256 and size.
5. WHEN the status is not `Accepted`, THE Builder SHALL run `xcrun notarytool log <id> --keychain-profile <profile>`, SHALL print the issues from its output, SHALL not change `data.json`, and SHALL exit with status 1.
6. THE command SHALL work on any Output_Folder whose `data.json` has a `package` object with `file`, `sha256`, `size` and `signed`, so that the iPhone app's package uses the same code.
7. THE Builder SHALL never print or store an email address or a password, and SHALL take no credential other than the Profile name.

### Requirement 5: Install steps on the site

**User Story:** As a person on a model page, I want the steps to match what my Mac shows for the notarized package.

#### Acceptance Criteria

1. WHEN `package.notarized` is `true`, THE Generator SHALL show the notarized install steps, written from the windows recorded in the real check of Requirement 6, and SHALL show no "Open Anyway" step and no screenshot of the blocked package.
2. WHEN `package.notarized` is missing or `false`, THE Generator SHALL keep the current "Open Anyway" steps.
3. THE notarized steps SHALL name each window text and button word for word as recorded, and SHALL say that the steps were seen on macOS 26.

### Requirement 6: Real check of the signed package

**User Story:** As a maintainer, I want the published signed file checked on paper after a real download, so that the steps and the print report are true for that file.

#### Acceptance Criteria

1. THE agent SHALL show `gh release create --draft ...` and run it only after a yes; the human downloads the Package from the draft in a browser.
2. AFTER a yes, THE agent SHALL run `xattr -l` and `shasum -a 256` on the downloaded file and compare the SHA-256 with `data.json`; a difference stops the check.
3. THE agent SHALL record every window macOS shows from the double-click to the end of the installer, with its text and buttons, as the human reads them.
4. THE human SHALL add the printer and say whether "Use" was filled by itself; THE human SHALL say the printer is ready before one sheet is sent; the print counts as in `product.md` ("The real check").
5. THE agent SHALL record the facts in `lessons-installer-package.md` with placeholders for machine names and SHALL write `reports.json` only from the human's words.
