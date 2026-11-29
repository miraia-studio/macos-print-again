---
inclusion: auto
name: lessons-dcp1610w
description: Facts learned from fixing the Brother DCP-1610W on macOS 26 (Tahoe). Use when working on probing, routing, the brlaser recipe, PPD generation, or print verification.
---

# Lessons from the Brother DCP-1610W fix (22 November 2026)

These are observations from one printer on one machine. Treat them as test cases, not as general truths.

## What the printer is

- Device ID in the pdewacht brlaser driver file at commit `2a49e32`, which has only a "DCP-1600 series" entry:
  `MFG:Brother;CMD:PJL,XL2HB;MDL:DCP-1600 series;CLS:PRINTER;CID:Brother Laser Type1;`
  The Owl-Maintain fork has its own "DCP-1610W series" entry; see the installer lessons file.
- `XL2HB` in `CMD` means a host-based printer: the computer must send a rendered bitmap in Brother's own format. The printer has no text engine.

## What the printer says about itself (captured 25 November 2026)

Source: `fakeprinter/profiles/brother-dcp-1610w.json`, captured from the real printer over the network. Read that file for the exact bytes.

- **IPP path.** No reply on `/ipp/print` (ipptool reports "No request sent."). The printer answers on `/ipp`.
- **IPP version.** On `/ipp`, version 2.0 gets `server-error-version-not-supported`. Version 1.1 gets `successful-ok`, but the reply itself is IPP 1.0 (`ipp-version-supported = 1.0`), so ipptool marks the test as failed with "Bad version 1.0 in response" and exits with status 1.
- **No device ID over IPP.** The reply has no `printer-device-id` attribute, so `MFG`, `MDL` and `CMD` are not available this way. The device ID in the section above comes from the brlaser driver file, not from the printer.
- **What IPP does give.** `printer-make-and-model = Brother DCP-1610W series` and `document-format-supported = application/vnd.brother-hbp`. These two are what routing can use for this printer.
- **PJL INFO ID.** `"Brother DCP-1610W series:8C5-G02:Ver.Z"`.
- **PJL INFO STATUS, asked twice.** Both times `CODE=40000`, `DISPLAY="Sleep"`, `ONLINE=TRUE`.
- **PJL INFO PAGECOUNT.** The reply has the form `PAGECOUNT=195`.

## What was verified on 26 November 2026 (real printer, macOS 26.5.2, Apple M4)

These facts correct earlier assumptions. Each one was observed, not inferred.

- **The vendor still offers a working driver.** Brother's download page for this model and macOS 26 has two items. "Full Software Package" 1.0.0 (29 September 2026) is listed first and recommended; its files were inspected and it holds a setup assistant, a scan tool and a USB bridge, and no printer driver. "Printer Driver" 1.5.0 (21 January 2022), further down under "Drivers", holds the real driver. The 22 November session never tried it.
- **The vendor driver prints.** Installed by the person, added as a new queue at `lpd://<address>/`, it printed a one-page test: page counter 195 to 196, text and frame on the paper. Its filter is built for Intel only and ran through Rosetta without errors. It rendered at 300 dpi.
- **The open-source driver prints too.** `brlaser` built from source for Apple silicon, installed under its own file names next to the existing files, printed the same test page at 600 dpi, and printed from an ordinary application's File > Print.
- **What the owner actually suffered.** In October the recommended package was installed. It added no printer driver, macOS used its generic PCL driver, and applications printed blank pages with no error. Printing worked only from the vendor's own app.
- **A driver name can contain spaces.** macOS lists the vendor driver as `Library/Printers/PPDs/Contents/Resources/Brother DCP-1610W series CUPS.gz`. `lpinfo -m` prints "name description" on one line, so the name cannot be split at the first space. `lpinfo -l -m` prints the name on its own line; use that.
- **A not-ready printer makes every driver look broken.** With the cover not fully closed the printer answered `CODE=40021`, `DISPLAY="Cover is Open"`, `ONLINE=FALSE`, twice. It accepted two jobs and printed nothing; the counter stayed at 195. Closing the cover was not enough: it kept answering the same until it was switched off and on. Never send a test page to a printer that says twice it is not ready.
- **Words matter for a non-expert.** "Pages printed 195 → 195" was read as "195 pages will be printed". The number is the printer's lifetime page counter and must be labelled so.

## Real check of the published package (29 and 30 November 2026, macOS 26)

- **Observed. The printer leaves the network.** Its Wi-Fi light was on, but Add Printer showed an empty list, and the capture tool got "Host is down" on the address the older queues use. After the human turned the printer off and on, it appeared in the list about a minute later.
- **Observed. Off and on brings a waiting job out.** A job sent while the printer was offline waited in the queue. After the printer was turned off and on, the page printed by itself about a minute later, without pressing Print again.
- **Observed. Chrome's short printer list.** In Chrome's print dialog the short list showed only the older queue "Brother DCP-1610W". The new printer was under "See more". A first try went to the older queue by mistake; the human cancelled it before it printed.

## Dead ends that cost hours

1. **Sending PCL text or standard PCL raster.** The printer accepts the data, feeds a page, and prints nothing. No error is reported. A blank page from a host-based printer means "wrong language", not "broken printer".
2. **Believing a single status reply.** One `@PJL INFO STATUS` query returned `CODE=41213 "No Paper"` while paper was loaded. A later query returned `CODE=40000`. Query status at least twice before acting on it.
3. **Printing at 100 DPI.** The test raster was 100 DPI. The printer supports 300, 600 and 1200 only, and an unsupported resolution also gives a blank page with no error.
4. **Blaming missing CUPS filters.** This was a wrong diagnosis and was later dropped.

## What worked

- Driver: `brlaser` from https://github.com/pdewacht/brlaser, filter binary `rastertobrlaser`. The recipe now uses the Owl-Maintain fork, whose filter sends different data; these prints do not count for it.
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
