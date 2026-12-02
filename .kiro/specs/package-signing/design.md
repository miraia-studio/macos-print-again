# Design Document

## Overview

Two new arguments of `build`, one new command `notarize`, one new element in the distribution file, two new fields in `data.json`, and one switch in the site's install steps. The order of work is in `tech.md` ("Signing and notarization").

```mermaid
flowchart LR
  A[filter check] --> B[sign: codesign] --> C[stage, pkgbuild, productbuild, repack, checks] --> D[sign: productsign, pkgutil --check-signature] --> E[data.json, rename to --out]
  E --> F[notarize: ask, notarytool --wait] --> G[staple, validate, spctl] --> H[data.json rewritten]
```

## Modules

- `resurrect/builder/sign.py` (new): `sign_program(path, identity, step)`, `sign_package(path, identity, work_folder)`, `has_runtime(display_text)`, `developer_id_signed(check_text)`. Step name `sign`. Every command through `errors.run`.
- `resurrect/builder/notarize.py` (new): `notarize(out_folder, profile, ask=input)` and the text constants. Step name `notarize`.
- `resurrect/builder/__main__.py`: the two arguments, the `notarize` subcommand, the call of `sign_program` after `check_filter` and of `sign_package` after `check_package` (and after `same_files`).
- `resurrect/builder/package.py`: `edit_distribution` adds `<title>`.
- `resurrect/builder/pkgcheck.py`: checks the `<title>`.
- `resurrect/builder/data.py`: `signed` and `notarized` in `package`.
- `resurrect/site/`: `texts.INSTALL_STEPS_NOTARIZED`, chosen in `pages.py` by `package.notarized`; `datafile.py` reads the two fields as optional booleans.

The power copy of the builder is updated by the copy command; the copy holds no identity name.

## Signing the filter

```
codesign --force --sign <identity> --options runtime --timestamp <work>/<filter>
codesign --verify --strict <work>/<filter>
codesign --display --verbose=2 <work>/<filter>
```

`codesign --display` writes to standard error. `has_runtime` holds when a line of that output starts with `CodeDirectory` and contains `flags=` with `runtime` in the parenthesised list, for example `flags=0x10000(runtime)`. Stop text: `the signed filter has no hardened runtime flag`.

The filter is signed in place in the build folder, after `check_filter`, so the Filter_Check runs on the unsigned bytes and the signature covers the checked code. `codesign` may open a keychain window the first time; the agent says so before the first signed build.

## The title

`edit_distribution(root, minimum, title)` appends `<title>printagain <id> <version></title>` as the first child of `installer-gui-script`. A distribution file that already has `title` is a stop: `the distribution file already has a title element`. `pkgcheck` stops with `the Distribution has no title "<text>"` when the expanded file has no `title` with that text.

## Signing the package

`sign_package` runs after `check_package` and `same_files`:

```
productsign --sign <identity> --timestamp <package> <work folder>/signed.pkg
pkgutil --check-signature <work folder>/signed.pkg
```

then `os.replace(signed, package)`. `developer_id_signed` holds when the `pkgutil` output has a line `Status: signed by a developer certificate issued by Apple for distribution` and a certificate line starting with `1. Developer ID Certification Authority`. These two lines are the format `pkgutil` is documented to print; task 6 records the real output in the lessons file and corrects the check if it differs.

`--sign-installer` without `--sign-application` stops at `start` with `--sign-installer needs --sign-application: Apple does not notarize a package holding an unsigned program`.

## Data_File

`package.signed`: `true` when `--sign-installer` was given. `package.notarized`: `false` after `build`. Both are new keys; `format` stays 2, and the site reads them as optional (missing means `false`).

## notarize

```
python3 -m resurrect.builder notarize <out-folder> --keychain-profile <profile> [--debug]
```

1. Read `<out-folder>/data.json`. Stop unless `package.file` exists next to it with `package.sha256`, and `package.signed` is `true`. Stop if `package.notarized` is already `true`: `<file> is already notarized`.
2. Print `Next: xcrun notarytool submit ...`, then `This sends the package to Apple.`, then ask `Send it? [y/N] `. Only `y` or `yes` (any case, surrounding spaces ignored) is yes; empty, other answers and end of input are no: stop with `nothing was sent`.
3. `xcrun notarytool submit <package> --keychain-profile <profile> --wait --output-format json`, timeout 60 minutes. Parse the JSON; `id` and `status` are required. Print `Apple's answer: <status> (submission <id>).` A missing key or bad JSON is a stop that prints the first 20 lines of the output.
4. `Accepted`: `xcrun stapler staple <package>`, `xcrun stapler validate <package>`, `spctl --assess --type install -v <package>`. Then `data.json` gets `package.notarized` `true`, `package.sha256` and `package.size` from the stapled file, written with `data.dumps` into a temporary file in the same folder and moved over `data.json`. Print `Notarized: <file> SHA-256 <sha256>`.
5. Other status: `xcrun notarytool log <id> --keychain-profile <profile>`. Print `Apple did not accept the package (status <status>).` and each issue as `  <path>: <message>` from the log JSON `issues` list. Exit 1, `data.json` unchanged.

The profile name is printed as given. No other credential is read, written or printed. Output of `notarytool` is printed only in the stop texts above; the submission JSON holds no email address in the documented format, and a test checks that the printed text contains no `@`.

## Site

`INSTALL_STEPS_NOTARIZED` replaces the first install step only; "Add the printer" and the later steps stay. Its sub-steps are written in task 14 from the windows recorded in task 12 and are not guessed before. `pages.py` takes `SCREENSHOTS` only for the unsigned steps. The screenshots of the blocked package stay in `resurrect/site/screenshots/` while an unsigned package is still published; they are removed when none is.

## Tests

- `tests/test_builder_sign.py`: argument lists and order with a fake `system.run`; the identity as one argument (hypothesis: names with spaces, parentheses, quotes); `has_runtime` on recorded display texts; `developer_id_signed`; no command without the arguments; the `--sign-installer` stop.
- `tests/test_builder_package.py`, `tests/test_builder_pkgcheck.py`: the title added, already present, missing in the check.
- `tests/test_builder_notarize.py`: Accepted, Invalid with a log, refusal, end of input, wrong SHA-256, unsigned, already notarized, bad JSON, the rewritten `data.json`, no `@` in the output.
- `tests/test_site_*`: notarized and unsigned steps chosen by the field.
