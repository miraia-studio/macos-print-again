---
inclusion: auto
name: lessons-dcp1610w
description: Facts learned from fixing the Brother DCP-1610W on macOS 15.2. Use when working on probing, routing, the brlaser recipe, PPD generation, or print verification.
---

# Lessons from the Brother DCP-1610W fix (22 November 2026)

These are observations from one printer on one machine. Treat them as test cases, not as general truths.

## What the printer is

- Device ID reported by the brlaser driver file for this series:
  `MFG:Brother;CMD:PJL,XL2HB;MDL:DCP-1600 series;CLS:PRINTER;CID:Brother Laser Type1;`
- `XL2HB` in `CMD` means a host-based printer: the computer must send a rendered bitmap in Brother's own format. The printer has no text engine.

## Dead ends that cost hours

1. **Sending PCL text or standard PCL raster.** The printer accepts the data, feeds a page, and prints nothing. No error is reported. A blank page from a host-based printer means "wrong language", not "broken printer".
2. **Believing a single status reply.** One `@PJL INFO STATUS` query returned `CODE=41213 "No Paper"` while paper was loaded. A later query returned `CODE=40000`. Query status at least twice before acting on it.
3. **Printing at 100 DPI.** The test raster was 100 DPI. The printer supports 300, 600 and 1200 only, and an unsupported resolution also gives a blank page with no error.
4. **Blaming missing CUPS filters.** This was a wrong diagnosis and was later dropped.

## What worked

- Driver: `brlaser` from https://github.com/pdewacht/brlaser, filter binary `rastertobrlaser`.
- Build on this machine needed: `cmake . -DCMAKE_POLICY_VERSION_MINIMUM=3.5 && make`.
- `sudo make install` failed with a permission error when copying to `/usr/share/cups/drv/`. Copying only the filter to `/usr/libexec/cups/filter/` and installing a PPD by hand worked.
- The PPD must contain `*cupsFilter: "application/vnd.cups-raster 0 rastertobrlaser"` and `*DefaultResolution: 600dpi`.
- Queue creation: `lpadmin -p <name> -v lpd://<printer-ip>/ -P <ppd> -E`.
- CUPS log line that confirmed the fix: `brlaser: page header: HWResolution = 600 600`.

## How success was confirmed

- `@PJL INFO PAGECOUNT` went from 190 to 193 across three jobs.
- The human read the printed text on two pages. The third job was empty and gave a blank page, as expected.

## Not yet known

- Whether the same steps work on other Brother models or other macOS versions.
- Whether USB connection behaves the same; only the network connection was tested.
