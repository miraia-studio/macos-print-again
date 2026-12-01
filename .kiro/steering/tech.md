# Technology

## Stack

- Python 3.9+ (the version macOS provides with the Xcode Command Line Tools).
- Standard library only for all shipped code: the builder, the site generator, and the copy of the builder inside the power. No pip dependencies outside the tests.
- Tests: `.venv/bin/python -m unittest`. Tests must not need a real printer, network access, or `sudo`. Tests that need a local tool (for example `clang` or `pkgbuild`) are skipped with a clear reason when it is missing.
- Test environment: `/usr/bin/python3 -m venv .venv`, then `.venv/bin/python -m pip install -r requirements-dev.txt`.
- Property-based tests: `hypothesis`, test-only, listed in `requirements-dev.txt`. Use it where inputs vary widely: recipe files, PPD lines, model names, page file names, HTML escaping.
- Recipes, reports and the data file: JSON (the standard library has no YAML parser).

## External commands

Every external command run by our code goes through `resurrect/system.py`, so tests can replace it with a fake. No shell: argument lists only.

Commands the builder uses: `git`, `cmake`, `make`, `clang`, `clang++`, `ppdc`, `lipo`, `otool`, `cupstestppd`, `pkgbuild`, `productbuild`, `xar`, `pkgutil`, `lsbom`, `shasum` or the `hashlib` module.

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
  - the filter in `/usr/libexec/cups/filter/`, as `<base>-<package version>`, where the base contains `resurrect` and differs from the upstream name, mode 755. The version in the name means a package never replaces a filter of another version, ours or anybody's (a file `rastertobrlaser-resurrect` without a version exists on the developer's Mac and is in use);
  - settings files in `/Library/Printers/PPDs/Contents/Resources/` as `Resurrect-<driver>-<model>.ppd.gz`, mode 644;
  - the driver's licence and `SOURCE.txt` in `/Library/Printers/Resurrect/<driver>/`, mode 644. `SOURCE.txt` names the source URL, the commit and every installed path, so a person can remove the driver by hand.
- The filter is universal (`arm64` and `x86_64`), with a deployment target (`minos`) of 11.0 for both halves, and links only against libraries under `/usr/lib/` and `/System/`.
- Package identifier: `invalid.resurrect.<driver>.<part>` for development builds only (`.invalid` is reserved and owned by nobody). The final prefix is `io.github.miraia-studio.resurrect`, from the GitHub organisation `miraia-studio` where the package is published, giving `io.github.miraia-studio.resurrect.<driver>.<part>`. It is used from the build that goes to the real check on and never changes after that build.
- The package is unsigned for now. Signing is later.
- `._` entries in the payload are reported, not treated as an error (see the installer lessons file).

## Settings files (PPD)

- Generated or upstream settings files keep every line, except the program name in `*cupsFilter` and `*cupsFilter2` and the `*NickName`, and, only for models named in the recipe's `maker_fixes`, the `*Manufacturer`, `*ModelName` and `*ShortNickName`. Nothing else changes.
- `*NickName` is `<Manufacturer> <ModelName> (Resurrect)`. The manufacturer is added only when `*ModelName` does not already start with it.
- Hand-written settings files live in `recipes/<id>/ppd/` and are added beside the generated ones, never in place of them. A hand-written file carries the values the printer announces over Bonjour: `ty` in `*ModelName`, `product` in `*Product`, and `usb_MFG` and `usb_MDL` in `*1284DeviceID`. Which of these macOS matches on is not known (see the installer lessons file).
- Each settings file is checked with `cupstestppd -W filters`.
- Output is gzipped with a fixed modification time, so the same input gives the same bytes.

## The data file

The builder writes `data.json` next to the package. It holds every fact the website needs: driver, source, commit, licence, package and archive names with SHA-256, installed paths with modes, models with their "Use" name and identity lines, excluded models with reasons, and the macOS and builder versions. The exact format is fixed in the installer-builder design. The website reads only this file and `recipes/<id>/reports.json`.

## The website

- Static HTML and CSS. One script of our own, `search.js`, for the model search on the home page: a fixed text in the generator, never built from data, loading nothing from outside. Every page works without it, and every page carries a Content-Security-Policy that allows only files from the site itself. Every value from a data file is escaped.
- Generated into `build/site/`. Viewed locally with `python3 -m http.server --bind 127.0.0.1 -d build/site`, so other devices on the network cannot see it.
- Published to GitHub Pages, with the package and the source archive in a GitHub Release, only after the human says so. The agent shows each `git push`, `gh` and Pages command and runs it only after a yes.
- `reports.json` holds only facts the human confirmed. The agent never writes a report the human did not give.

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

## Credits

Credit every driver a published package uses in the README. `brlaser` is by Peter De Wachter, GPL-2.0-or-later; the package is built from the maintained fork by the Owl-Maintain contributors, https://github.com/Owl-Maintain/brlaser. `splix` is by Aurélien Croc, Till Kamppeter, ValdikSS and the OpenPrinting contributors, following the driver's own AUTHORS file, licence GPL-2.0-only, upstream https://github.com/OpenPrinting/splix. `carps-cups` is by Ondrej Zary, with contributions from Andrej Zachar, Kenny Sanders, emarginato and redjoe, licence GPL-3.0-only, upstream https://github.com/ondrej-zary/carps-cups.
