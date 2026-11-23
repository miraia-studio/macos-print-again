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

Out of scope:
- Linux and Windows.
- Scanning.
- Writing new printer drivers. We reuse existing open-source drivers and credit them.
- A graphical interface.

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
