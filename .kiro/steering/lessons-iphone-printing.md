---
inclusion: auto
name: lessons-iphone-printing
description: Facts about printing from an iPhone through a shared CUPS queue and a Bonjour announcement on macOS 26. Use when working on the iPhone sharing app, its TXT record, its package, the iPhone page of the site, or the real check from an iPhone.
---

# Lessons for printing from an iPhone

Each fact is marked:

- **Observed**: seen by the human on her Mac and iPhone on the date given.
- **Hint**: read in documentation or source, or seen elsewhere. Do not treat it as a fact.

Command output is written with `<host>`, `<printer>`, `<uuid>`, `<queue>` and `<user>`. These come from one Mac, one iPhone and one printer. Treat them as test cases, not general truths.

## Shared queue and announcement (2 December 2026)

Mac: macOS 26.5.2 (25F84), CUPS 2.3.4. Printer: Brother DCP-1610W on the network, queue device `lpd://<printer address>/`. The Mac is not clean: the vendor's driver, older filters and a second queue for the same printer remain.

- **Observed.** The queue `<queue>` was made with `lpadmin` and the installed file `Resurrect-brlaser-DCP-1610W-series.ppd.gz`, filter `rastertobrlaser-resurrect-6.2.8`. Description "Brother DCP-1610W (Resurrect 6.2.8)". It was not made through Printers & Scanners, so this says nothing about which driver macOS picks there.
- **Observed.** The human turned on Printer Sharing in System Settings for this queue only. cupsd then announced `_ipp._tcp` and `_ipps._tcp`, subtype `_print`, no `_universal`, no `URF`, `pdl=application/octet-stream,application/pdf,image/jpeg,image/png,image/pwg-raster`. Its TXT also had `priority`, `product`, `Copies`, `printer-state`, `printer-type`.
- **Observed.** With only that announcement the iPhone showed "No AirPrint Printers Found". The cupsd log at debug level showed no connection from the iPhone.
- **Observed.** The queue has `image/urf` in `document-format-supported` and no `urf-supported` attribute.
- **Observed.** The iPhone did not see these announcements either, each made by the human with `dns-sd -R` on port 631 with the TXT of cupsd: `_ipp._tcp,_universal` without `URF`; `_ipp._tcp,_universal` with `URF`; `_ipps._tcp,_universal` with `URF`. No connection from the iPhone in the log.
- **Observed.** The iPhone saw the queue with this announcement, made by the human with `dns-sd -R`: service `_ipps._tcp` with the subtypes `_universal` and `_print`, port 631, TXT:

  ```
  rp=printers/<queue>
  ty=Brother DCP-1610W series (Resurrect)
  adminurl=https://<host>:631/printers/<queue>
  note=
  pdl=application/pdf,image/jpeg,image/pwg-raster,image/urf
  Color=F
  Duplex=F
  UUID=<uuid>
  TLS=1.2
  URF=CP1,IS1-4-5-19,MT1-2-3-4-5-6,RS600,V1.4,W8
  txtvers=1
  qtotal=1
  ```

  `<uuid>` is the queue's `printer-uuid` without `urn:uuid:`. `<host>` is the Mac's Bonjour host name. Compared with the cupsd TXT, this one had `image/urf` in `pdl`, had `note=`, `Color=F`, `Duplex=F` and the subtype `_print`, and had no `application/octet-stream`, `image/png`, `priority`, `product`, `Copies`, `printer-state` or `printer-type`.
- **Observed.** The iPhone printed one PDF page through this queue: Validate-Job, Create-Job, Send-Document, all over `ipps://`. `document-format` and `document-format-supplied` were `application/pdf`. Job `<queue>-53`, user `<user>`, completed, one sheet. No other job for this printer between the state taken before and this job. Path in the log: `cgpdftoraster` (600 dpi, A4), `rastertobrlaser-resurrect-6.2.8`, `lpd`, no errors.
- **Observed.** The human on the paper: the same one-page document, complete, no shift, no cut edges, no bands, one sheet.
- **Observed.** The iPhone was on the same Wi-Fi without VPN. The Mac's firewall was on, cupsd allowed. Safari on the iPhone opened `http://<host>.local:631/` ("Web interface is disabled").

## A photo (2 December 2026, evening)

- **Observed.** Same queue and the same TXT as above, announced by the human with `dns-sd -R` under the name "Brother DCP-1610W (Resurrect)", without the computer name. The iPhone showed the printer under that name.
- **Observed.** The human printed a photo from Photos: open the photo, Share, Print, "Brother DCP-1610W (Resurrect)", Print. Job `<queue>-54`, user `<user>`, 66560 bytes, created 20:49:07Z, completed 20:49:12Z. `document-format-supplied` and `document-format` were `application/pdf`; `job-impressions-completed` 1, `job-media-sheets-completed` 1, `job-state-reasons` `processing-to-stop-point`. No other job between job 53 and job 54.
- **Observed.** The human on the paper: "надрукувало ок" (it printed fine).
- So for a PDF document and a photo the iPhone sent PDF, and no raster reached the queue. What it sends for other apps or settings was not seen.

## The sharing app, development build (2 December 2026, late evening)

- **Observed.** The unsigned app from `python3 -m resurrect.iphone build` (prefix `invalid.resurrect`) listed one queue, "Brother DCP-1610W (Resurrect 6.2.8)", with the switch. Turning it on made macOS ask: "Allow "printagain iPhone Sharing" to find devices on local networks?", with the text from `NSLocalNetworkUsageDescription` and the buttons Don't Allow and Allow. The human chose Allow.
- **Observed.** While on, `dns-sd -B _ipps._tcp,_universal local.` listed the instance "Brother DCP-1610W (Resurrect 6.2.8)", without the computer name, on two interfaces. `dns-sd -L` showed `<host>.local.:631` and a TXT record equal to the record of 2 December, key for key.
- **Observed.** The iPhone listed the printer under that name. After the human turned the switch off, the iPhone no longer listed it. After the human closed the window (the app quit), it did not come back, and `dns-sd -B` from the Mac listed nothing. So turning off and quitting both end the announcement on this Mac.
- **Observed.** The human found it hard to guess that the checkbox "Visible to iPhone" was the thing to turn on, and expected the window to close after Allow.
- No sheet was printed through the app in this check.

## Real check of the app package 1.0 (3 December 2026)

- **Observed.** The human downloaded `printagain-iphone-sharing-1.0.pkg` from the draft GitHub Release in Chrome ("128 KB", Save As into Downloads) and opened it. Screenshots: Installer, title "Install printagain iPhone Sharing 1.0"; "Welcome to the printagain iPhone Sharing 1.0 Installer"; Standard Install on "Macintosh HD", "This will take 426 KB…", buttons Change Install Location…, Go Back, Install; the sheet "Installer is trying to install new software. Touch ID or enter your password to allow this." with Use Password… and Cancel; "The installation was successful." with Close. No window about a file from the internet was shown in the screenshots.
- **Observed.** After the install: receipt `io.github.miraia-studio.resurrect.iphone-sharing.app` version 1.0, location Applications; the app is `root:wheel`; `codesign --verify --strict --deep` passes; `spctl --assess --type execute`: accepted, source=Notarized Developer ID; `diff -r` of the installed app against the app in the notarized package (SHA-256 `3f22abc3…b2f8`) found no difference. The downloaded file itself was no longer in Downloads, so its SHA-256 and quarantine attribute were not read.
- **Observed.** The human turned on sharing in System Settings > Printers & Scanners > the printer > "Share this printer on the network" (the same window has "Open Sharing Settings…"), for `Brother_DCP_1610W_series` only; `printer-is-shared` true for it and false for the old queue. The app's own text names System Settings > General > Sharing > Printer Sharing, which was not seen in this check.
- **Observed.** The app listed both Resurrect queues: the old one with the Printer Sharing text, the new one with the button Show to iPhone. On the first click macOS asked "Allow "printagain iPhone Sharing" to find devices on local networks?" (Don't Allow, Allow). After that the window showed "Your iPhone can see this printer now.", Stop showing, the red warning and the job list.
- **Observed.** The iPhone printed: job `Brother_DCP_1610W_series-60`, user `<user>`, `application/pdf`, created 08:14:55Z, completed 08:15:08Z, one sheet; the app showed "Job 60: printing, 9:14". No other job between 59 and 60. The human: "надрукував з телефона" (it printed from the phone), and later: the printer was ready and the sheet came out fine. The page counter was not read.

- **Observed (3 December 2026, later).** On the human's request the app's Printer Sharing line was changed to wrap and to name System Settings → Printers & Scanners → click the printer → Share this printer on the network. The package was built and notarized again (Accepted, SHA-256 after stapling `51079c2e6c1eb345f548129fce64caa932c6569484c64e6e8513ce784f49e0a7`). The human decided it is not checked on paper again; the print of job 60 was made with the earlier build `3f22abc3…b2f8`.

## Not known

- Which TXT field or subtype made the difference: several changed at once. Narrowing it is later.
- Whether `_ipp._tcp` with the working TXT would have been enough: not tried.
- Whether the iPhone sent its requests chunked: the CUPS log does not record `Transfer-Encoding`.
- How to make cupsd on macOS 26 announce `_universal`, `URF` and `image/urf` itself.
- Whether the iPhone ever sends Apple Raster or PWG Raster to this queue, for example from other apps.
- The page counter and status queries were not read for the 2 December print.
- **Hint.** `pkgbuild --root` with an `.app` makes the bundle relocatable unless `--component-plist` sets `BundleIsRelocatable` to false. Not checked on this Mac.
