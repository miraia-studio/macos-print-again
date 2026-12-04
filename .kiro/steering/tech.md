# Technology

## Stack

- Python 3.9+ (the version macOS provides with the Xcode Command Line Tools).
- Standard library only for all shipped code: the builder, the site generator, and the copy of the builder inside the power. No pip dependencies outside the tests.
- Tests: `.venv/bin/python -m unittest`. Tests must not need a real printer, network access, or `sudo`. Tests that need a local tool (for example `clang` or `pkgbuild`) are skipped with a clear reason when it is missing.
- Test environment: `/usr/bin/python3 -m venv .venv`, then `.venv/bin/python -m pip install -r requirements-dev.txt`.
- Property-based tests: `hypothesis`, test-only, listed in `requirements-dev.txt`. Use it where inputs vary widely: recipe files, PPD lines, model names, page file names, HTML escaping.
- Recipes, reports and the data file: JSON (the standard library has no YAML parser).
- The iPhone sharing app only: Swift and SwiftUI, compiled with `swiftc` from the Command Line Tools, no Swift packages, linking only against libraries under `/usr/lib/` and `/System/` (libcups through a bridging header, `dns_sd` from the system). The Python module `resurrect.iphone` builds and packages it. The app's logic is tested by a small Swift test program that a Python `unittest` test compiles with `swiftc` and runs; it is skipped with a clear reason when `swiftc` is missing.

## External commands

Every external command run by our code goes through `resurrect/system.py`, so tests can replace it with a fake. No shell: argument lists only.

Commands the builder uses: `git`, `cmake`, `make`, `clang`, `clang++`, `ppdc`, `lipo`, `otool`, `cupstestppd`, `pkgbuild`, `productbuild`, `xar`, `pkgutil`, `lsbom`, `shasum` or the `hashlib` module.

Commands for signing and notarization: `codesign`, `productsign`, `xcrun notarytool`, `xcrun stapler`, `spctl`. `xcrun notarytool submit` sends the package to Apple: the command is shown and run only after a yes.

Commands the iPhone app build uses: `swiftc`, `lipo`, `otool`, `codesign`, `pkgbuild`, `productbuild`, `xar`, `pkgutil`, `lsbom`.

Commands used only in the real check, shown to the human first: `lpstat`, `lpinfo -l -m`, `pkgutil --forget`, `rm`, `lp`. Use `lpinfo -l -m`, not `lpinfo -m`: a driver name can contain spaces.

## Recipes

A recipe describes one open-source driver: source URL, pinned 40-character commit, licence, credit, build steps as argument lists, where the settings files come from, rules that exclude settings files, and hand-written settings files. The exact format is fixed in the installer-builder design.

- A new driver is a new recipe, not new code. If the format cannot express a driver, change the format in the installer-builder spec first.
- Driver source is cloned at build time into the cache without a checkout. The builder makes the source archive of the pinned commit with `git archive` and builds from that archive, unpacked in a work folder. Never copy driver source into this repository or into the power.
- Default cache: `$HOME/Library/Caches/resurrect-builder`, overridable with `--cache`. Never read or write `$HOME/Library/Caches/resurrect`; it holds earlier manual work.
- Ask before fetching. Show the source URL first.

## The package

- Built with `pkgbuild`, one component per destination folder, each with that folder as `--install-location` (not `/`). The component information given with `--info` has `overwrite-permissions="false"`.
- Joined with `productbuild`, starting from the distribution file that `productbuild --synthesize` writes, with a minimum of macOS 13.0 added. The builder checks that `hostArchitectures` includes `arm64` and that `require-scripts="false"`.
- No scripts of any kind. The builder checks the expanded package for scripts and fails if there are any.
- Installed files, all owned by `root:wheel`:
  - the filter in `/usr/libexec/cups/filter/`, as `<base>-<filter version>`, where the base contains `resurrect` and differs from the upstream name, mode 755. The filter version is the recipe's `filter.version`, or the package version when it has none. It names the driver build, so a package that only re-signs or repackages the same driver keeps it, and every queue made with an earlier package of that driver keeps printing: macOS removes the earlier filter on an update when the name changes (installer lessons file, 2 December 2026). A package never replaces a filter of another driver version, and never anybody else's (a file `rastertobrlaser-resurrect` without a version exists on the developer's Mac and is in use). Open: what happens to old queues when the driver version itself changes is not decided;
  - settings files in `/Library/Printers/PPDs/Contents/Resources/` as `Resurrect-<driver>-<model>.ppd.gz`, mode 644;
  - the driver's licence and `SOURCE.txt` in `/Library/Printers/Resurrect/<driver>/`, mode 644. `SOURCE.txt` names the source URL, the commit and every installed path, so a person can remove the driver by hand.
- The filter is universal (`arm64` and `x86_64`), with a deployment target (`minos`) of 11.0 for both halves, and links only against libraries under `/usr/lib/` and `/System/`.
- Package identifier: `invalid.resurrect.<driver>.<part>` for development builds only (`.invalid` is reserved and owned by nobody). The final prefix is `io.github.miraia-studio.resurrect`, from the GitHub organisation `miraia-studio` where the package is published, giving `io.github.miraia-studio.resurrect.<driver>.<part>`. It is used from the build that goes to the real check on and never changes after that build.
- Development builds may stay unsigned. A published package is signed and notarized (see "Signing and notarization").
- `._` entries in the payload are reported, not treated as an error (see the installer lessons file).

## Signing and notarization

- The maintainer signs with her own Apple Developer ID. The identity names and the notarytool keychain profile are values of command-line arguments, never constants in code, in the power, or in the builder copy:
  - `--sign-application "Developer ID Application: Mariia Maliarets (DMFDW7MX53)"` for programs;
  - `--sign-installer "Developer ID Installer: Mariia Maliarets (DMFDW7MX53)"` for packages;
  - `--keychain-profile notary` for `notarytool`.
  The maintainer's name and Team ID appear in the repository only inside these full identity names (in this file, the specs and the README). No email address, password, app-specific password, key or certificate file goes into the repository.
- Order of work, because any change to the bytes after a signature breaks it:
  1. build the program, then its checks (`lipo`, `otool`);
  2. `codesign --force --sign <application identity> --options runtime --timestamp <program>`, then `codesign --verify --strict` and a check that the hardened runtime flag is set;
  3. stage, `pkgbuild`, `productbuild`, the builder's repack with `xar`, and every package check;
  4. `productsign --sign <installer identity> --timestamp`, then `pkgutil --check-signature`. Nothing repacks the package after this step;
  5. `xcrun notarytool submit --keychain-profile <profile> --wait`, after a yes;
  6. on Accepted: `xcrun stapler staple`, `xcrun stapler validate`, `spctl --assess --type install -v`. On Invalid: `xcrun notarytool log <id>`, print Apple's messages, stop;
  7. the SHA-256 and size of the package in `data.json` are read after `stapler staple`, because stapling changes the file.
- Signing changes the bytes of the filter. A signed package therefore never has the same installed files as an unsigned one, and `--same-files-as` an unsigned package fails. The first signed package needs its own check on paper.
- Without the signing arguments the build is the same as before and the package is unsigned. `data.json` says whether the package is signed and notarized; the website chooses its install steps from that.

## Settings files (PPD)

- Generated or upstream settings files keep every line, except the program name in `*cupsFilter` and `*cupsFilter2` and the `*NickName`, and, only for models named in the recipe's `maker_fixes`, the `*Manufacturer`, `*ModelName` and `*ShortNickName`. Nothing else changes.
- `*NickName` is `<Manufacturer> <ModelName> (Resurrect)`. The manufacturer is added only when `*ModelName` does not already start with it.
- Hand-written settings files live in `recipes/<id>/ppd/` and are added beside the generated ones, never in place of them. A hand-written file carries the values the printer announces over Bonjour: `ty` in `*ModelName`, `product` in `*Product`, and `usb_MFG` and `usb_MDL` in `*1284DeviceID`. Which of these macOS matches on is not known (see the installer lessons file).
- Each settings file is checked with `cupstestppd -W filters`.
- Output is gzipped with a fixed modification time, so the same input gives the same bytes.

## The data file

The builder writes `data.json` next to the package. It holds every fact the website needs: driver, source, commit, licence, package and archive names with SHA-256, installed paths with modes, models with their "Use" name and identity lines, excluded models with reasons, and the macOS and builder versions. The exact format is fixed in the installer-builder design; the signing fields are fixed in the package-signing design. The website reads only these files: each driver's `data.json` and `recipes/<id>/reports.json`, and the iPhone app's `data.json` with its reports file (format in the iphone-printing design).

## The iPhone sharing app

- One macOS app, in its own signed and notarized package, the same for every driver. Driver packages do not contain it.
- It announces one shared CUPS queue over Bonjour with `DNSServiceRegister`, using the record that worked on 2 December 2026 (`lessons-iphone-printing.md`): `_ipps._tcp` with the subtypes `_universal` and `_print`, port 631, and that TXT record. Narrowing the TXT record is later.
- It announces nothing until the person turns it on, and the announcement ends when it is turned off or the app quits.
- It never changes a queue, `cupsd.conf`, or the Printer Sharing setting, and never uses `sudo`. When Printer Sharing is off, it shows the path in System Settings.
- It lists only queues whose `printer-make-and-model` contains "(Resurrect)".
- The service name it announces holds neither the computer name nor the user name. cupsd's own announcement adds " @ <host>" to the name; the app takes the queue's `printer-info` without that addition. When `printer-info` is empty, or contains the computer name, the LocalHostName or the user name (read at run time), the app uses `printer-make-and-model` instead. A test checks this. The TXT key `adminurl` and the address record still carry the Mac's Bonjour host name, as every Bonjour service on the network does.
- No Python, no network access other than the Bonjour announcement, no raster conversion of its own.
- Its package: one component installed in `/Applications`, owned by `root:wheel`, not relocatable (`--component-plist` with `BundleIsRelocatable` false), no scripts, a minimum of macOS 13.0, a `<title>`, the app signed with the hardened runtime, the package signed and notarized as above.
- The app is universal (`arm64` and `x86_64`) with a deployment target of 13.0.

## The website

- Static HTML and CSS. One script of our own, `search.js`, for the model search on the home page: a fixed text in the generator, never built from data, loading nothing from outside. Every page works without it, and every page carries a Content-Security-Policy that allows only files from the site itself. Every value from a data file is escaped.
- The "Download the installer" buttons go through our own download counter in `worker/` (a Cloudflare Worker, chosen by the human on 4 December 2026 to know which models people download). It counts the model and the day, stores nothing about the person, and redirects only to this repository's release files. The pages load nothing else from outside the site except the counter's small "Downloads: N" images, which show the live count without a script.
- Generated into `build/site/`. Viewed locally with `python3 -m http.server --bind 127.0.0.1 -d build/site`, so other devices on the network cannot see it.
- Published to GitHub Pages, with the package and the source archive in a GitHub Release, only after the human says so. The agent shows each `git push`, `gh` and Pages command and runs it only after a yes.
- `reports.json` holds only facts the human confirmed. The agent never writes a report the human did not give.
- Before the first publishing command, `python3 -m resurrect.site.machinecheck` runs on the generated site folder and on every `data.json` and `reports.json` that is published. It reads the computer name, the LocalHostName and the user name at run time (`scutil --get`, `id -un`) and stops publishing when any published text file holds one of them, `/Users/`, a private IPv4 address or a `BRN` Bonjour name. It names the file, the line and the kind, never the value. The editor hook does not see generated files; this check does.

## The power

- Format: Agent Plugins 1.0.0, as in the official Power Builder (`power-builder` in https://github.com/kirodotdev/powers).
- `power/plugin.json` with `$schema` `https://agent-plugins.org/schemas/1.0.0/plugin.schema.json` and only these fields: `$schema`, `name`, `version`, `description`, `author`, `homepage`, `repository`, `license`, `keywords`.
- One skill: `power/skills/<name>/SKILL.md` with frontmatter `name` (equal to the folder name) and `description` (starts with a verb, contains "Use when"). The builder copy goes in `power/skills/<name>/scripts/`.
- No MCP server.
- Size limits for code the power copies: each script under 500 lines, SKILL.md 400 to 800 lines, the skill folder under 2 MB. Builder modules must stay within these limits.
- No path outside `power/` is referenced from inside it.
- The copy in `power/` has one source of truth outside it. A test fails when the copy differs from the source.
- No driver-specific answers in the power: a test checks the power against a ban list of driver-specific words, values and model names.
- The power's skill tells the agent to ask before fetching source and before any `sudo` command, and never to use vendor drivers.

## Things that are not allowed in code

- No hardcoded IP addresses, user names, or absolute paths from the developer's machine. The printer address is always an argument or a discovered value.
- No network calls in tests.
- No `sudo` in the builder. Building and packaging run as the normal user.
- No email address, password, signing key or certificate file anywhere in the repository. In lessons files and specs, command output is written with `<host>`, `<printer>`, `<uuid>`, `<queue>` and `<user>` in place of the computer name, the printer's Bonjour name, UUIDs, queue names when they identify the machine, and the user name.

## Credits

Credit every driver a published package uses in the README. `brlaser` is by Peter De Wachter, GPL-2.0-or-later; the package is built from the maintained fork by the Owl-Maintain contributors, https://github.com/Owl-Maintain/brlaser. `splix` is by Aurélien Croc, Till Kamppeter, ValdikSS and the OpenPrinting contributors, following the driver's own AUTHORS file, licence GPL-2.0-only, upstream https://github.com/OpenPrinting/splix. `carps-cups` is by Ondrej Zary, with contributions from Andrej Zachar, Kenny Sanders, emarginato and redjoe, licence GPL-3.0-only, upstream https://github.com/ondrej-zary/carps-cups.
