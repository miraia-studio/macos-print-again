# Technology

## Stack

- Python 3.9+ (the version macOS provides with the Xcode Command Line Tools).
- Standard library only for the CLI. No pip dependencies in the core tool.
- Tests: `.venv/bin/python -m unittest`. Tests must not need a real printer, network access, or `sudo`.
- Test environment: create it with `/usr/bin/python3 -m venv .venv`, then `.venv/bin/python -m pip install -r requirements-dev.txt`.
- Property-based tests: the `hypothesis` library, as a test-only dependency listed in `requirements-dev.txt`. Use it for parsing and routing, where inputs vary widely: device ID strings, PJL replies, recipe files. The tool itself must still run without it.
- Recipes: JSON files (the standard library has no YAML parser).

## macOS printing commands the tool wraps

- `lpstat`, `lpinfo`, `lpadmin`, `lp`, `cancel` – CUPS queue management.
- `ipptool` – IPP queries, including `printer-device-id`.
- A raw TCP socket to port 9100 for PJL queries (`@PJL INFO ID`, `@PJL INFO STATUS`, `@PJL INFO PAGECOUNT`).

Every external command goes through one small wrapper module so tests can replace it with a fake.

## Install locations on macOS

- CUPS filters: `/usr/libexec/cups/filter/` (owner `root:wheel`, mode 755).
- PPD files: `/Library/Printers/PPDs/Contents/Resources/`.

Both need `sudo`. The tool prints the exact command and asks before running anything with `sudo`.

## Third-party drivers

- Never copy driver source code into this repository. Fetch it at install time into a cache directory and pin the commit in the recipe.
- `brlaser` is GPLv2. Credit it in the README.

## Things that are not allowed in code

- No hardcoded IP addresses, user names, or absolute paths from the developer's machine. The printer address is always an argument or a discovered value.
- No network calls other than to the printer and to the driver source named in the recipe.
