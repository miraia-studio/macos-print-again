# Product: resurrect

## What it is

`resurrect` is an open-source project that makes obsolete printers print again on macOS when the vendor no longer ships a working driver. It reuses existing open-source drivers.

## Who it is for

Two people:

- A volunteer who owns an unsupported printer and uses Kiro. They install the resurrect Power. Kiro finds, builds, installs and checks a driver. The volunteer chooses the printer, approves installs, and says what is on the paper. The run ends with a solution file and a redacted profile, ready to send for review.
- A non-technical printer owner. They use a website with a list of reviewed solutions and an owner app that applies a reviewed solution file without an AI. This is the next feature after the Power.

## What the Power does

Kiro, guided by the Power, does these steps:

1. **Identify** – query the printer over IPP and PJL with the capture tool. Do not rely on a device ID being present.
2. **Route** – decide which path applies:
   - driverless (AirPrint / IPP Everywhere): no driver needed, say so and stop;
   - standard language (PCL, PostScript): use a generic PPD that macOS ships;
   - an open-source driver is named for the model or its language by one of the listed driver sources: use it;
   - unknown: save a fingerprint and stop with a clear message.
3. **Fetch, build and install** – show the source URL and fetch only after a yes, fetch the driver at a pinned commit, build it without `sudo`, show every `sudo` and queue command and run it only after a yes. Offer exact undo commands for everything installed.
4. **Verify** – one test page after a yes, page counter before and after, and the person's answer. Success needs both.
5. **Hand over** – write the solution file and the redacted profile, show them in full, and print where to send them. Nothing is uploaded. A maintainer reviews every submission.

## Scope for the hackathon (deadline 4 December 2026)

In scope:
- A fake printer and a capture tool (feature 1).
- The volunteer Power, with general knowledge only (feature 2).
- A solution file format: the recipe format plus the check result, exact enough for a program without an AI to apply it.
- Three checks: the Brother DCP-1610W from zero in an empty workspace; `ippeveprinter`, where the answer is "no driver needed"; an unknown printer, where the answer is to stop.
- The website and the owner app (feature 3), after the Power is done.

Out of scope:
- Linux and Windows.
- Scanning.
- Writing new printer drivers. We reuse existing open-source drivers and credit them.
- Automatic upload of submissions.

## Features, in build order

Every spec includes automated tests of the text the tool prints.

### 1. fake-printer
**Covers:** TCP listener on configurable port (default 9100) that responds to PJL queries (`@PJL INFO ID`, `@PJL INFO STATUS`, `@PJL INFO PAGECOUNT`) and captures print jobs. Command to capture profiles: with user permission, send read-only identity queries (IPP via `ipptool` and PJL via raw socket) to one real printer at a time, save both replies as a profile file for use in tests.  
**Does not cover:** IPP protocol responses (fake printer only speaks PJL). No print jobs sent to real printers. Test replay of IPP responses happens through the system wrapper.  
**Depends on:** Nothing.  
**Command to run:** `python3 -m fakeprinter --port 9100` starts the listener. `python3 -m fakeprinter.capture <address>` queries one real printer and saves profile.

### 2. volunteer-power
**Covers:** A Kiro Power in `power/` (Agent Plugins format) with general rules and a list of driver sources, a hand-written MCP server over stdio with read-only tools, the approval and undo rules, the solution file and the redacted profile. An optional custom agent, outside the Power, with `ask` rules for `sudo`, `lp` and `lpadmin`. The three checks.  
**Does not cover:** The website, the owner app, a command-line tool, driver knowledge for any single printer.  
**Depends on:** `fake-printer`.  
**How to run:** install the Power in Kiro from the local `power/` folder and ask Kiro for help with a printer.

### 3. solutions-website-and-owner-app
**Covers:** A website that lists reviewed solution files, and an owner app that applies a reviewed solution file without an AI.  
**Does not cover:** Making new solutions; that is the volunteer's job with the Power.  
**Depends on:** `volunteer-power` (the solution file format and reviewed solution files).  
**How to run:** to be decided in its spec.

## Product experience

- For the volunteer, Kiro says in plain words what each step is doing and what it found.
- When a run stops, it says why and what the person can do next.
- A blank page is explained, not just reported: the likely causes are named from general rules.
- The non-technical owner never needs Terminal knowledge beyond what the owner app asks for.

## Honest description of the origin

The first printer was fixed in a long manual session on 22 November 2026 by installing the existing `brlaser` driver with a PPD that forces 600 DPI. Nobody reverse-engineered the Brother format in that session; `brlaser` (by Peter De Wachter, GPLv2) already supported the printer. This product automates the path that session found. Never describe it as reverse engineering.

## Definition of done

A feature is done when its automated tests pass and, for anything that touches a real printer, the human has confirmed the result. For volunteer-power, the Brother check counts only if it starts from an empty workspace and ends with a page counter rise and the human's confirmation.
