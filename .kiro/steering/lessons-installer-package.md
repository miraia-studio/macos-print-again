---
inclusion: auto
name: lessons-installer-package
description: Facts about building the macOS installer package, the universal filter build, settings files, driver auto-pick, and the splix source. Use when working on the installer-builder, recipes, PPD rewriting, package checks, the real-printer check, or the splix recipe.
---

# Lessons for the installer package

Each fact is marked:

- **Observed**: seen by the human on her Mac on 28 November 2026 (macOS 26, Apple silicon), unless another date is given.
- **Source**: read in the driver's source code at the commit named.
- **Hint**: seen with another copy of the source or not checked. Do not treat it as a fact.

These come from one Mac and one printer. Treat them as test cases, not general truths.

## Package layout

- **Observed.** The test package was made with `pkgbuild`, one component per destination folder, and `productbuild` joined the three components into one package. It had no scripts.
- **Observed.** Installed files:
  - filter `rastertobrlaser-resurrect-6` in `/usr/libexec/cups/filter/`, a name of its own so it cannot replace anyone's `rastertobrlaser`;
  - settings files as `.ppd.gz` with the prefix `Resurrect-brlaser-` in `/Library/Printers/PPDs/Contents/Resources/`;
  - brlaser's `COPYING` and a source note in a new folder `/Library/Printers/Resurrect/brlaser/`. The note names the source URL, the commit and every installed path.
- **Observed.** Everything was owned by `root:wheel`, the filter with mode 755, the rest 644.
- **Observed.** Right after the install, `lpinfo -m` listed the new settings files.
- **Observed.** The receipts of that test package are `resurrect-printers.brlaser.filter`, `resurrect-printers.brlaser.ppds` and `resurrect-printers.brlaser.docs`. Its note is at `/Library/Printers/Resurrect/brlaser/SOURCE.txt`. The human removed this package, its files and receipts, before the real check (website task 13.3).
- **Observed.** In the built component, `PackageInfo` still had `overwrite-permissions="false"`, so `pkgbuild --info` with a template works.
- **Observed.** The components were built with `--ownership recommended`, and the Bom listed every entry as 0/0.
- **Observed.** `ppdc` found its include files without any `-I`.
- **Observed.** `installer -volinfo -pkg <file>` prints the volumes a package can be installed on, without installing anything.
- **Observed.** The Mac also has `/usr/libexec/cups/filter/rastertobrlaser-resurrect`, without a version, from earlier manual work. One of the human's working queues uses it. No package of ours may replace it.
- **Observed.** The distribution file that `productbuild` wrote by itself already had `hostArchitectures="x86_64,arm64"` and `require-scripts="false"`.
- **Observed (installer-builder task 8.2, synthetic package).** `productbuild --distribution <file> --package-path <folder> <out>.pkg` wrote a `Distribution` whose only versions were `version="2.1"` on the component `pkg-ref` elements, from `pkgbuild --version 2.1`. It had no `<product>` element. With `--version 2.1` added, the `Distribution` also had `<product version="2.1"/>`. `man productbuild` lists `--version product-version`. The builder passes `--version`.
- **Observed (installer-builder task 8.3, synthetic package, macOS 26.5.2, build 25F84).** Five synthetic packages were made with the builder's `package.py`, each with a different `allowed-os-versions` element added to the distribution file before `productbuild --distribution`. Nothing was installed and `sudo` was not used. For each, `installer -volinfo -pkg <file>` was run as the normal user and exited 0. Volumes listed:
  - no element (control): `/` and `/System/Volumes/Update/mnt1`;
  - `<volume-check script="true"><allowed-os-versions><os-version min="99.0"/>` …: nothing;
  - the same with `min="13.0"`: `/` and `/System/Volumes/Update/mnt1`;
  - `<allowed-os-versions><os-version min="99.0"/>` directly under `installer-gui-script`: nothing;
  - the same with `min="13.0"`: `/` and `/System/Volumes/Update/mnt1`.
  So both placements removed the volumes with `min="99.0"` and kept them with `min="13.0"`. With the `volume-check` placement, `productbuild` wrote `minSpecVersion="2"` in the `Distribution`, where the other cases had `minSpecVersion="1"`. The mounted disk images under `/Volumes/` were not listed in any case. What Installer.app shows for either placement was not seen.

## Installer windows (website task 13.5, package SHA-256 880ec2a5...d1b9)

- **Observed** (macOS 26, British English, so "Bin" where a US English Mac says "Trash"):
  - Double-click: "\"resurrect-brlaser-6.2.8.pkg\" Not Opened". Text: "Apple could not verify \"resurrect-brlaser-6.2.8.pkg\" is free of malware that may harm your Mac or compromise your privacy." Buttons: Done, Move to Bin.
  - Privacy & Security, Security: "\"resurrect-brlaser-6.2.8.pkg\" was blocked to protect your Mac." Button: Open Anyway.
  - After Open Anyway: "Open \"resurrect-brlaser-6.2.8.pkg\"?" with three buttons, top to bottom: Move to Bin, Open Anyway, Done. Move to Bin is the blue default button.
  - Then a Privacy & Security window: an administrator's Touch ID or password is required. Buttons: Use Password…, Cancel.
  - Installer: Introduction, then Installation Type: Standard Install on "Macintosh HD", 433 KB, no disk choice. After Install: "Installer is trying to install new software. Touch ID or enter your password to allow this." Last page: "The installation was successful. The software was installed." Button: Close.
  - After Close: a question whether to move the installer to the Bin. Buttons: Keep, Move to Bin.
- **Observed.** In Add Printer the printer appeared once, "Brother DCP-1610W series", Kind Bonjour. macOS filled Use with "Brother DCP-1610W series (Resurrect)" by itself; the human chose nothing. So the fork's generated file, with only `*Product: "(DCP-1610W series)"`, was enough for the pick on this Mac.
- **Known flaw, fix in the next package version.** The installer has no name. The first page says "Welcome to the  Installer" with a gap, and the last question says: Do you want to move the "" Installer to the Bin? The distribution file has no `<title>`. This package is kept as it is, because the file checked on paper is the file that is published.

## Signing and notarization (2 December 2026, development build, macOS 26.5.2)

- **Observed.** `build recipes/brlaser` with `--sign-application` and `--sign-installer` (prefix `invalid.resurrect`) signed the filter and the package. Whether a keychain window appeared during the run was not recorded.
- **Observed.** `codesign --display --verbose=2` on the installed filter from the package: `CodeDirectory v=20500 ... flags=0x10000(runtime)`, three `Authority=` lines (Developer ID Application, Developer ID Certification Authority, Apple Root CA), a `Timestamp=` line, `TeamIdentifier=` with the Team ID. `codesign --verify --strict` passed.
- **Observed.** `pkgutil --check-signature` on the signed package: `Status: signed by a developer certificate issued by Apple for distribution`, `Signed with a trusted timestamp on: ...`, and a chain numbered from 1: `1. Developer ID Installer: ...`, `2. Developer ID Certification Authority`, `3. Apple Root CA`, each followed by `Expires:` and `SHA256 Fingerprint:` lines. The builder's first check expected numbering from 0 and stopped; it was corrected to this output.
- **Observed.** `notarize` with the profile `notary`: Apple answered `Accepted` within seconds of the upload. `xcrun stapler validate`: "The validate action worked!". `spctl --assess --type install -v`: `accepted`, `source=Notarized Developer ID`. Stapling changed the SHA-256 and the size (271400 bytes after stapling); `data.json` holds the stapled values.
## Real check of the signed package 6.2.8.1 (2 December 2026, package-signing task 9)

- **Observed.** The human downloaded `resurrect-brlaser-6.2.8.1.pkg` from the draft GitHub Release in Chrome ("266 KB"). On disk: 271999 bytes, SHA-256 `51a943fcae2d1542f72bab7b4febb77e3a5e5afe754f709c9510f1d2b1ddb564`, the same as `data.json`. Extended attributes: `com.apple.macl`, `com.apple.metadata:kMDItemWhereFroms`, `com.apple.provenance`, `com.apple.quarantine` (flags `0281`, agent Chrome).
- **Observed (screenshots, macOS 26, British English).** Installer windows, title bar "Install printagain brlaser 6.2.8.1":
  - Introduction: "Welcome to the printagain brlaser 6.2.8.1 Installer", "You will be guided through the steps necessary to install this software." Buttons: Go Back (dimmed), Continue.
  - Installation Type: "Standard Install on "Macintosh HD"", "This will take 484 KB of space on your computer.", "Click Install to perform a standard installation of this software on the disk "Macintosh HD"." Buttons: Change Install Location…, Go Back, Install.
  - A sheet "Installer": "Installer is trying to install new software. Touch ID or enter your password to allow this." Buttons: Use Password…, Cancel.
  - Summary: "The installation was completed successfully." and "The installation was successful. The software was installed." Button: Close.
- **Observed.** After the install: receipts `io.github.miraia-studio.resurrect.brlaser.filter`, `.ppds`, `.docs`, version 6.2.8.1; `/usr/libexec/cups/filter/rastertobrlaser-resurrect-6.2.8.1` `root:wheel` 755, `codesign --verify --strict` passes; 101 `Resurrect-brlaser-*` settings files; the DCP-1610W file names `rastertobrlaser-resurrect-6.2.8.1`.
- **Observed. The upgrade removed the 6.2.8 filter.** Before the install, `rastertobrlaser-resurrect-6.2.8` was in `/usr/libexec/cups/filter/` (job 54 printed through it at 20:49Z). After the install it was gone; `rastertobrlaser-resurrect` without a version was still there. The 6.2.8 and 6.2.8.1 packages have the same component identifiers. The queue `<queue>` made earlier with the 6.2.8 settings file still names `rastertobrlaser-resurrect-6.2.8`, so it can no longer print, and `lpstat -p` still says idle. **Hint, not checked:** Installer removes files of the earlier receipt with the same identifier that the new payload does not list. So the version in the filter name does not keep an earlier version's filter when the identifiers are the same. No rule was changed yet; the human decides.
- **Observed (3 December 2026, after the fix).** Package 6.2.8.1 rebuilt with `filter.version` 6.2.8 (SHA-256 after stapling `d07d16e0b5e20e1cf6baac78eba563dc303281dba8028c7d5acd43ae22ffe1f1`); its settings files are byte for byte those of 6.2.8. The update was checked over 6.2.8: the published 6.2.8 (SHA-256 `89763c9d…9173`, unsigned) was installed first; its filter `rastertobrlaser-resurrect-6.2.8` then had an ad hoc signature (the human's report). Then the new 6.2.8.1 was installed. Both packages were fetched with `gh release download` and installed with `installer`, not opened from a browser download (the human's report). After that: receipt version 6.2.8.1; `/usr/libexec/cups/filter/` holds `rastertobrlaser-resurrect` and `rastertobrlaser-resurrect-6.2.8`, no `-6.2.8.1`; the filter is signed by Developer ID Application, `flags=0x10000(runtime)`, `codesign --verify --strict` passes. The old queue `<queue>` names `rastertobrlaser-resurrect-6.2.8`.
- **Observed (3 December 2026).** After the update over 6.2.8, job `<queue>-58` through the queue made with 6.2.8 completed, one sheet. The human removed the queue made with the earlier test build and added the printer again: "Use" showed "Brother DCP-1610W series (Resurrect)" (screenshot, menu open, with Auto Select, Select Software… and Other… below); the new queue names `rastertobrlaser-resurrect-6.2.8`; job `Brother_DCP_1610W_series-59` completed, one sheet. No other job between 58 and 59. The human: both printed fine, everything was ok. The printer's display before the sheets was not described, and the page counter was not read.
- **Observed.** The first print after the install went to the old queue: the print dialog offered "Brother DCP-1610W (Resurrect 6.2.8)", the queue marked "Last Used". Job `<queue>-56` stopped, nothing printed. The CUPS log: `Unable to start filter "rastertobrlaser-resurrect-6.2.8" - No such file or directory.` and `Stopping job because the scheduler could not execute a filter.` The Print Centre window showed "Stopped" for the job while the queue still said "Idle". So a person who updates from 6.2.8 and prints to the old queue gets no page.
- **Observed (the human's words).** After the double-click the Installer opened straight away: no window about a file from the internet, no "Not Opened", no Open Anyway. After Close macOS asked whether to move the installer to the Bin; the human did not note the buttons ("was normal"). On 28 November, for the unsigned package, they were Keep and Move to Bin.
- **Observed.** Add Printer listed "Brother DCP-1610W series", Kind Bonjour. macOS filled "Use" with "Brother DCP-1610W series (Resurrect)" by itself; the human chose nothing. The new queue `Brother_DCP_1610W_series` uses a `dnssd://` address, and `/etc/cups/ppd/Brother_DCP_1610W_series.ppd` names `rastertobrlaser-resurrect-6.2.8.1`.

## Folder permissions

- **Observed.** Nothing changed on the system folders. Precautions taken: each component had its destination folder as the install location, not `/`, and the component information had `overwrite-permissions="false"` (given to `pkgbuild` with `--info`).
- **Observed.** After the install, `stat` showed:
  - `/usr/libexec/cups/filter`: `drwxr-xr-x root:wheel`;
  - `/Library/Printers`: `dr-xr-xr-x root:wheel`;
  - `/Library/Printers/PPDs/Contents/Resources`: `drwxr-xr-x root:admin`.
- **Not known.** A package without these two precautions was never tried, so it is not known whether they are needed. Keep both.

## Extended attributes and `._` entries

- **Observed.** Files on this Mac carry the extended attribute `com.apple.provenance`, which cannot be removed.
- **Observed.** `pkgbuild` then adds a `._<name>` entry beside each file in the payload.
- **Observed.** `COPYFILE_DISABLE=1` on `pkgbuild` together with `xattr -c` on the staging folder did not remove the `._` entries.
- **Observed.** The Bom lists the `._` entries, each with size 0.
- **Observed.** After the install there was no `._` file on disk.
- **Observed (2 December 2026, synthetic package in a temporary folder, macOS 26.5.2).** A staged file written by the shell carried `com.apple.provenance`. `tar -xOf <component>.pkg Payload | tar -tf -` right after `pkgbuild` listed `.`, `./synthetic.txt` and `./._synthetic.txt`. After `productbuild` and the builder's repack (`xar --distribution --no-compress 'Payload$'`), `tar -xOf <joined>.pkg docs.pkg/Payload | tar -tf -` listed the same three entries. So the `._` entries come from `pkgbuild`, not from the repack. `pkgbuild` has no option like bsdtar's `--no-mac-metadata` or ditto's `--noextattr`, and `--filter` acts on paths in the root, where there is no `._` file. The rule stays: reported, not an error.

## Universal filter build (brlaser)

- **Observed.** At brlaser commit `2a49e3287c70c254e7e3ac9dabe9d6a07218c3fa`, cmake with `-DCMAKE_OSX_ARCHITECTURES="arm64;x86_64" -DCMAKE_OSX_DEPLOYMENT_TARGET=11.0 -DCMAKE_POLICY_VERSION_MINIMUM=3.5` built the filter.
- **Observed.** `lipo -archs` showed both architectures. The minimum was macOS 11.0 for both halves. The filter links only against system libraries.
- **Observed.** Each half was run on one test page, the Intel half through Rosetta with `arch -x86_64`. Both gave byte for byte the same output as the earlier arm64 build that had printed on paper.
- **Observed (29 November 2026).** At the Owl-Maintain fork commit `edf2770`, the same cmake flags and `make rastertobrlaser` built the filter. `lipo -archs` showed `x86_64 arm64`, and the builder's `otool` checks of the libraries and of `minos` 11.0 passed for both halves. The filter was not run on a test page.

## Settings files

- **Observed.** Two kinds were installed:
  - For the 34 models in brlaser's list: the files that `ppdc` makes from `brlaser.drv`, with only the program name in `*cupsFilter` and the NickName changed. None of these was tried on paper.
  - For the DCP-1610W: a small hand-written file with the settings that printed on 22 and 26 November.
- **Observed.** The hand-written DCP-1610W file:
  - Letter and A4 only;
  - `*ImageableArea` "12 12 600 780" for Letter and "12 12 583 830" for A4 (12 pt margins);
  - 300 and 600 dpi, 600 as default;
  - one bit, not a colour device;
  - `*cupsFilter: "application/vnd.cups-raster 0 <our filter>"`;
  - identity lines copied from how the vendor's file names the model: `*ModelName "Brother DCP-1610W series"`, two `*Product` lines in this order, `*Product "(Brother DCP-1610W series)"` then `*Product "(DCP-1610W series)"`, and `*1284DeviceID "MFG:Brother;MDL:DCP-1610W series"`. The first `*Product` line equals the `product` value the printer announces over Bonjour.
- **Not known.** brlaser's generated file for "DCP-1600 series" has more paper sizes and other resolutions. It was not compared line by line with the hand-written file and was never printed with.
- **Decided after the switch to the fork.** The brlaser recipe has no hand-written file any more. The fork's filter needs the fork's own settings files (see the fork section below), and two files naming the same model would make the pick unclear. In the real check macOS filled "Use" by itself (section "Installer windows"), so no `*Product` line is added.
- **Observed.** `cupstestppd -W filters` accepted the files on the building Mac, where the filter is not installed.
- **Observed.** The NickName was written in two forms that day: " (Resurrect)" appended for generated files, and "Brother DCP-1610W series, ready installer (brlaser v6, Resurrect)" for the hand-written one. The builder uses one form for all; see `tech.md`.

## How macOS picks the driver

- **Observed.** With the vendor's settings file for the DCP-1610W in the PPD folder, macOS picked the vendor's driver by itself. Nothing on screen showed it; the page printed through the wrong driver.
- **Observed.** Before the pick worked, every other settings file for this model was taken out of the PPD folder:
  - the vendor's file was moved to a backup folder in the human's home directory, where it still is;
  - two older hand-made files from 22 November were deleted;
  - a third hand-made file from 26 November was moved to the same backup folder.
  Apart from ours, no settings file for this model was in the folder.
- **Observed.** In that state the Add Printer dialog filled "Use" with our driver by itself, and the page printed.
- **Observed.** The printer's Bonjour record says `ty` "Brother DCP-1610W series", `product` "(Brother DCP-1610W series)", `usb_MFG` "Brother" and `usb_MDL` "DCP-1610W series". Our hand-written file carried the same values in `*ModelName` and `*1284DeviceID`. Its first `*Product` line, "(Brother DCP-1610W series)", equals `product`; its second, "(DCP-1610W series)", does not. The dialog picked this file. The printer sends no IPP device ID (see `lessons-dcp1610w.md`). brlaser's own list at pdewacht commit `2a49e32` calls the model "DCP-1600 series".
- **Observed.** With both our generated "DCP-1600 series" file and the hand-written "Brother DCP-1610W series" file installed, the dialog picked the hand-written file.
- **Observed.** The queue the dialog made used a dnssd address of the printer's `_pdl-datastream._tcp` service.
- **Not known.** What macOS matched on: the name (`ty` against `*ModelName`), the product (`product` against `*Product`), or the manufacturer and model pair (`usb_MFG` and `usb_MDL` against `*1284DeviceID`). Whether it also looks at `*NickName`. Anything about the other 33 brlaser models.

## Not yet seen

- The package was unsigned and opened from the disk it was built on. What macOS says about it after a download from the web has not been seen. The exact Gatekeeper messages and button names are not known yet.
- Both pages printed on 28 November were checked on paper, but nobody read the page counter.

## The real check on this printer

- **Observed (27 November).** The printer serves one connection on port 9100 at a time. While a job holds the connection, a second connection gets no reply until the first is released. The queue from the Add Printer dialog prints through that same port. Read the page counter before the job is sent and only after the job has completed, not during.
- **Observed (27 November).** One job through port 9100 took 26 seconds from its start until the page counter had risen. That is one measurement. The check waits up to about three minutes.
- **Observed.** The human's Mac is not clean: the vendor's other files are still on it and it has years of printer history. It has several queues for this printer; the one used every day and two from earlier work stay. `test1` and `test2` are from the 28 November test.

## brlaser fork (Owl-Maintain)

Source: https://github.com/Owl-Maintain/brlaser, a GitHub fork of `pdewacht/brlaser`, licence GPL-2.0-or-later, `COPYING` present. First read through the GitHub API and raw files, then built by the human on 29 November 2026 (development build).

- **Observed (29 November 2026).** The Cache held a clone with the pdewacht origin, which would stop the build (Requirement 2.3). The human renamed that clone to `brlaser-pdewacht` in the Cache, and the builder made a new clone from the fork after her yes.
- **Observed.** `ppdc` made 103 files. The builder kept 99 and left out 4: "Brother Test Driver" and "Brother Test Driver Duplex" as not printers, "Brother DocuPrint P265 dw" and "Brother LJ2650DN" for the wrong maker name. `cupstestppd -W filters` passed on all 99. The payload had 102 `._` entries, one per installed file. `data.json` lists 102 installed paths and no hand-written model.
- **Observed.** The installed DCP-1610W file is `Resurrect-brlaser-DCP-1610W-series.ppd.gz` with `*NickName: "Brother DCP-1610W series (Resurrect)"`, `*cupsFilter: "application/vnd.cups-raster 33 rastertobrlaser-resurrect-6.2.8"`, `*DefaultResolution: 600dpi`, `*DefaultbrlaserDensityAdjust: 100` and `*DefaultPageSize: A4`. The earlier hand-written file had Letter.
- **Source (in the unpacked source of that build).** All 9 files in `src/` carry "either version 2 of the License, or (at your option) any later version".

- **Source.** pdewacht's `master` is still at `2a49e32` (20 February 2023). The fork's `master` is `edf2770c4573973d5b90ce57ec407e675348c196` (27 September 2026), 39 commits ahead and 0 behind. `CMakeLists.txt` sets `BRLASER_VERSION "6.2.8"` and `project(Owl-Maintain/brlaser CXX)`, so every NickName says "using Owl-Maintain/brlaser v6.2.8".
- **Source.** `brlaser.drv.in` has 103 `ModelName` entries: 101 printers and two test entries, "Test Driver" (`br0000.ppd`) and "Test Driver Duplex" (`br0000d.ppd`). Two printers are made by other companies but sit under `Manufacturer "Brother"`: "DocuPrint P265 dw" (NickName "Fuji Xerox …", `MFG:FX`) and "LJ2650DN" (NickName "Lenovo …", `MFG:Lenovo`).
- **Source.** Commit `f04330d` (14 March 2023) added "DCP-1610W series", `PCFileName "br1610.ppd"`, `1284DeviceID "MFG:Brother;CMD:PJL,HBP;MDL:DCP-1610W series;CLS:PRINTER;CID:Brother Laser Type1;"`. It offers 600 dpi (default) and "1200x600dpi/HQ1200", and no 300 dpi.
- **Observed (local `ppdc`, file written to a temporary folder).** For that entry `ppdc` writes `*ModelName: "Brother DCP-1610W series"`, one line `*Product: "(DCP-1610W series)"`, `*Manufacturer: "Brother"`, `*DefaultbrlaserDensityAdjust: 100`. It has no `*Product` equal to the Bonjour `product` "(Brother DCP-1610W series)". For the other makers it writes `*Manufacturer: "Brother"`, `*ModelName: "Brother DocuPrint P265 dw"` and `*ModelName: "Brother LJ2650DN"`; for the test entries `*ModelName: "Brother Test Driver"` and `"Brother Test Driver Duplex"`.
- **Source.** `src/main.cc` sets `density_adjust = cupsInteger[11] - 100`, and `src/job.cc` sends `@PJL SET DENSITY=` and `@PJL SET DEVBIASADJUST=` with it on every page. The fork's settings files set `cupsInteger11` to 100 by default. A settings file without that option, like the earlier hand-written one, leaves it at 0, so the filter would send -100. Read in the code, not seen on paper.
- **Source.** The filter also sends `ESC&u<res>D`, `ESC*t<res>R` and `ESC&l0S` when not duplex, and uses `cupsInteger12` for the 1200 dpi modes. Its output differs from the pdewacht filter, so the earlier prints do not count for it.
- **Source.** On macOS, cmake now turns on its own settings-file step and stops when `ppdc` is not found. That step is the target `brlaser-ppd`; the recipe builds only `rastertobrlaser`. `brlaser.drv` is still written into the build folder. `macos-drv.cmake` adds `APICADriver` (scanning) to DCP and MFC models only in `brlaser.macos.drv`, which the recipe does not use.

## splix source (OpenPrinting)

Upstream for the maintainers' list: https://github.com/OpenPrinting/splix, licence GPL-2.0.

- **Source, commit `7a80218`.** In `src/compress.cpp`, compression `0x13` (19) and `0x15` (21) are the JBIG cases. Built with `DISABLE_JBIG`, they fail with "J-BIG compression algorithm has been disabled during the compilation". Compression `0x0D`, `0x0E` and `0x11` work without JBIG.
- **Source.** The compression value comes from the raster header (`src/document.cpp`, `header.cupsCompression`). The settings file sets it, for example `*ColorModel Gray/Grayscale: "<</cupsColorSpace 3/cupsColorOrder 0/cupsCompression 17>>setpagedevice"`.
- **Source.** The QPDL version does not decide whether JBIG is needed. `monochrome-v1.defs` uses compression 13 and `monochrome-v2.defs` uses 17. QPDL version 3 models (ML-1915, ML-2165, the HP models) use 17. The test is: a settings file needs JBIG when it sets `cupsCompression` to 19 or 21.
- **Source.** Colour models use a second filter: `filterColor.defs` declares `Filter application/vnd.cups-postscript 0 pstoqpdl`. Black and white models use `filter.defs`, which declares `rastertoqpdl`.
- **Source.** `ppd/Makefile` leaves out `clp200 clp300 clp310 clp315 clp310n clp600 clx216x clx2170 clx3160 ph6110` when `DISABLE_JBIG=1`.
- **Source.** Prebuilt `.ppd` files are in `ppd/`, with `fr` and `pt` language variants, and a stray `ml2160.ppd` in the repository root.
- **Not checked.** Whether the prebuilt `.ppd` files match the `.drv.in` sources at this commit.
- **Not checked.** The ScumCoder copy on GitLab has its last commit on 31 March 2024. The OpenPrinting repository was created on 2 April 2024 and has commits to August 2026. Whether its history was imported from the ScumCoder copy.
- **Not checked.** A splix commit says it fixes an issue in a project called `hp-laser-1008a-macos`.

## splix build hints (ScumCoder copy, not OpenPrinting)

- **Hint.** Its own Makefile did not work: with both architectures in the flags clang refused to write dependency files, and with one architecture `make` kept regenerating dependencies until stopped.
- **Hint.** Compiling the `rastertoqpdl` source files directly with `clang++` worked for arm64 and x86_64 in one go. The result linked only against system libraries plus `libcupsimage`. That was with `DISABLE_JBIG`, because macOS has no `libjbig`.
- **Hint.** The source had 84 English settings files, most black and white.
- **Not tried.** `pstoqpdl`. No splix package was built and nothing was printed.
