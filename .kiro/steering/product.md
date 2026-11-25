# Product: resurrect

## What it is

`resurrect` is an open-source command-line tool for macOS that makes an obsolete printer print again when the vendor no longer ships a working driver.

## Who it is for

A person with an old printer that modern macOS cannot use. They are not a printing expert. They can open Terminal and paste one command.

## What it does, in four steps

1. **Probe** – ask the printer what it is and which language it speaks (IEEE 1284 device ID: `MFG`, `MDL`, `CMD`).
2. **Route** – decide which path applies:
   - driverless (AirPrint / IPP Everywhere): no driver needed, say so and stop;
   - standard language (PCL, PostScript): use a generic PPD that macOS ships;
   - host-based language with a known open-source driver: use a recipe;
   - unknown: save a fingerprint bundle and stop with a clear message.
3. **Install** – follow the recipe: fetch the open-source driver, build it, install the CUPS filter and a PPD, create the print queue.
4. **Verify** – print one test page, compare the printer's page counter before and after, and ask the human what is on the paper.

## Scope for the hackathon (deadline 4 December 2026)

In scope:
- The four steps above as one CLI.
- A recipe format (one recipe per driver family, stored as data, not code).
- One recipe verified on real hardware: `brlaser` for the Brother DCP-1610W.
- A fake printer (TCP listener that answers the identity query and captures the job) so everything can be tested and demonstrated without hardware.
- One second recipe that proves the design extends beyond Brother.
- A `resurrect demo` command that starts the fake printer and runs all four steps against it, with no hardware and no `sudo`, so anyone can try the tool in one minute.
- Stretch goal: MCP server that exposes probe and route as tools Kiro can call. Build only after features 1-6 are complete and tested. Not part of the definition of done.

Out of scope:
- Linux and Windows.
- Scanning.
- Writing new printer drivers. We reuse existing open-source drivers and credit them.
- A graphical interface.

## Features, in build order

Every spec includes automated tests of the text the tool prints.

### 1. fake-printer
**Covers:** TCP listener on configurable port (default 9100) that responds to PJL queries (`@PJL INFO ID`, `@PJL INFO STATUS`, `@PJL INFO PAGECOUNT`) and captures print jobs. Command to capture profiles: with user permission, send read-only identity queries (IPP via `ipptool` and PJL via raw socket) to one real printer at a time, save both replies as a profile file for use in tests.  
**Does not cover:** IPP protocol responses (fake printer only speaks PJL). No print jobs sent to real printers. Test replay of IPP responses happens through the system wrapper.  
**Depends on:** Nothing.  
**Command to run:** `python3 -m fakeprinter --port 9100` starts the listener. `python3 -m fakeprinter.capture <address>` queries one real printer and saves profile.

### 2. probe-and-route
**Covers:** `system.py` wrapper for external commands. `probe.py` queries printer identity via IPP (`ipptool` for IEEE 1284 device ID and IPP attributes like `ipp-features-supported`, `document-format-supported`) and PJL (raw socket for `@PJL INFO ID`, `@PJL INFO STATUS`, `@PJL INFO PAGECOUNT`). Parsing device ID into `MFG`, `MDL`, `CMD`. Parsing PJL INFO ID into model name. `route.py` decision logic: driverless (check IPP attributes confirmed from the ippeveprinter profile, `fakeprinter/profiles/ippeveprinter.json`; ippeveprinter is the IPP Everywhere software reference printer that macOS ships, not hardware), standard language (query `lpinfo -m` for generic PCL or PostScript PPDs), recipe-based (match by CMD field or model name), or unknown. For unknown, always save fingerprint bundle (device ID, PJL responses, IPP attributes, `lpinfo` output) and print its path with clear next-step message.  
**Does not cover:** Recipe execution or queue creation (including generic PPD queues).  
**Depends on:** `fake-printer` (for testing without hardware, and profiles captured from real printers).  
**Command to run:** `resurrect probe <address>` prints what the printer is, which path applies, and stops. For unknown devices, saves fingerprint bundle and prints its path.

### 3. recipes-and-install
**Covers:** Recipe JSON format designed around the real `brlaser` recipe (Git source URL with pinned commit, build steps, CUPS filter install path, PPD content or generation script, match by CMD field or model name). Schema validation and loading. Built-in recipes for Generic PCL and Generic PostScript (no fetch or build step, just `lpinfo -m` lookup and `lpadmin`). `install.py` fetches driver source into cache, builds it, generates PPD, prints exact `sudo` commands for filter and PPD installation (does not run without confirmation), creates CUPS queue with `lpadmin`. The working `brlaser` recipe for Brother DCP-1610W with 600 DPI PPD fix.  
**Does not cover:** Verification that it prints.  
**Depends on:** `probe-and-route` (needs device ID and routing decision to choose recipe).  
**Command to run:** `resurrect install <address>` or `resurrect install --recipe recipes/brlaser.json <address>`. Prints commands, waits for confirmation, executes, creates queue. Works for generic PCL/PostScript and recipe-based paths.

### 4. verify
**Covers:** `verify.py` queries page counter via PJL (`@PJL INFO PAGECOUNT`), sends test page via `lp`, queries counter again, asks human what is on paper. Reports success (counter incremented, human confirms correct output), partial (counter incremented but blank or wrong output with likely cause), or failure (counter did not increment).  
**Does not cover:** Detailed blank-page root-cause analysis (just likely cause).  
**Depends on:** `probe-and-route` (for PJL queries), `recipes-and-install` (needs a working queue to test).  
**Command to run:** `resurrect verify <queue-name>` or `resurrect verify <address>` (finds queue by address). Prints counter before/after, asks for confirmation, reports result.

### 5. full-flow-and-demo
**Covers:** `cli.py` argument parsing, the four-step flow (probe → route → install → verify) as one command. Error handling (no traceback unless `--debug`). Help text (`resurrect --help`). `resurrect demo` command starts `fake-printer`, runs all four steps against localhost, no hardware, no `sudo`, stops fake printer. Plain-word messages for each step ("Probing printer at...", "Found Brother DCP-1610W, host-based, using brlaser recipe").  
**Does not cover:** Real hardware verification.  
**Depends on:** All prior features.  
**Command to run:** `resurrect <address>` does the full flow. `resurrect demo` runs against fake printer. Both print clear output and exit codes.

### 6. second-recipe
**Covers:** A second recipe for a printer family other than Brother. Try building 2-3 candidate open-source drivers on this Mac (e.g., `foo2zjs` for HP, `gutenprint`, `escpr` for Epson). Choose the one that builds from source without patches. Document in the spec what was tried and why the winner was chosen. Recipe JSON file, tests, and demo mode support.  
**Does not cover:** Verification on real hardware.  
**Depends on:** `recipes-and-install`.  
**Command to run:** `resurrect install --recipe recipes/<chosen>.json <address>` using fake printer or a real printer of that family if available. Demo mode works.

### 7. mcp-server (stretch goal)
**Covers:** MCP server that exposes `probe` (takes address, returns device identity and routing decision as structured JSON) and `route` (takes device ID, returns path) as tools Kiro can call.  
**Does not cover:** Install or verify via MCP (too complex for tool calls).  
**Depends on:** `probe-and-route`.  
**Command to run:** `resurrect mcp` starts the server. Test with MCP inspector or Kiro calling the tools.

## Product experience

This is a finished product for a non-expert, not a proof of concept.

- Every step prints one line saying what it is doing and one line saying what it found, in plain words.
- When the tool stops, it says why and what the person can do next.
- An error never shows a Python traceback unless `--debug` is given.
- A blank page is explained, not just reported: the tool says which cause is most likely.
- `resurrect --help` is enough to use the tool without reading the README.

## Honest description of the origin

The first printer was fixed in a long manual session on 22 November 2026 by installing the existing `brlaser` driver with a PPD that forces 600 DPI. Nobody reverse-engineered the Brother format in that session; `brlaser` (by Peter De Wachter, GPLv2) already supported the printer. This product automates the path that session found. Never describe it as reverse engineering.

## Definition of done

A feature is done when its automated tests pass and, for anything that touches a real printer, the human has confirmed the result.
