# Technology

## Stack

- Python 3.9+ (the version macOS provides with the Xcode Command Line Tools).
- Standard library only for all shipped code, including the Power's MCP server. No pip dependencies outside the tests.
- Tests: `.venv/bin/python -m unittest`. Tests must not need a real printer, network access, or `sudo`. The MCP server is tested by starting it and talking to it over stdio.
- Test environment: create it with `/usr/bin/python3 -m venv .venv`, then `.venv/bin/python -m pip install -r requirements-dev.txt`.
- Property-based tests: the `hypothesis` library, as a test-only dependency listed in `requirements-dev.txt`. Use it for parsing, routing and file formats, where inputs vary widely: device ID strings, PJL replies, IPP attributes, solution files. Shipped code must still run without it.
- Solution files and profiles: JSON files (the standard library has no YAML parser).

## The Power

- Format: Agent Plugins 1.0.0, as described in https://kiro.dev/docs/powers/create/ and https://agent-plugins.org/specification. A `plugin.json` manifest, `skills/<name>/SKILL.md`, and an `mcp.json`. Nothing else is a portable component.
- Every path the Power uses stays inside `power/`. The MCP server is started with a `./` relative command or a bare executable name. It gets `PLUGIN_ROOT` and `PLUGIN_DATA` from Kiro.
- The MCP server speaks JSON-RPC over stdio, written by hand.
- MCP tools are read-only. Anything that changes the machine (fetch, build, `sudo`, `lpadmin`, `lp`) is a shell command the agent shows and runs only after the person says yes.
- A Power cannot ship permission rules. Approval rules are written as instructions in the Power. The optional custom agent, kept outside the Power, adds `ask` rules for `sudo`, `lp` and `lpadmin` as extra protection.
- Reused code has one source of truth outside `power/`. A copy inside `power/` must be checked by a test that fails when the copy differs from the source.

## macOS printing commands the code and the agent use

- `lpstat`, `lpinfo`, `lpadmin`, `lp`, `cancel` – CUPS queue management.
- `ipptool` – IPP queries, including `printer-device-id`.
- `ippfind` – network printer discovery (present at `/usr/bin/ippfind`; use `-T seconds` to limit the browse time).
- A raw TCP socket to port 9100 for PJL queries (`@PJL INFO ID`, `@PJL INFO STATUS`, `@PJL INFO PAGECOUNT`).

Every external command run by our code goes through one small wrapper module so tests can replace it with a fake.

Discovery output contains identifying values: `lpinfo -v` lists a UUID and a MAC address. Pass any discovery output through the redaction code before saving it to a file. Showing it in the conversation is allowed.

## Install locations on macOS

- CUPS filters: `/usr/libexec/cups/filter/` (owner `root:wheel`, mode 755).
- PPD files: `/Library/Printers/PPDs/Contents/Resources/`.

Both need `sudo`. The agent shows the exact command and asks before running anything with `sudo`. For everything it installs, it also offers the exact command to remove it.

## Third-party drivers

- Never copy driver source code into this repository or into the Power. Fetch it at install time into a cache directory, after the person says yes, and pin the commit in the solution file.
- Credit every driver a reviewed solution uses in the README. `brlaser` is GPLv2.

## Things that are not allowed in code

- No hardcoded IP addresses, user names, or absolute paths from the developer's machine. The printer address is always an argument or a discovered value.
- MCP tools make no network calls other than to the printer.
- The agent may search the web for a driver, starting from the short list of general driver sources written in the Power. It fetches driver source only from the source URL it showed the person.
- No printer-specific answers in the Power: no driver name, model name, resolution or build option for one printer. A test checks the Power against a ban list.
