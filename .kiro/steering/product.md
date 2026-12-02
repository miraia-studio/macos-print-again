# Product: resurrect

## What it is

`resurrect` makes old printers print on macOS with an existing open-source driver, built for Apple silicon and Intel and installed by one package. The maintainers build one macOS installer package per driver and publish it on a website, with one page per printer model.

Do not say the vendor offers no working driver. For the Brother DCP-1610W that is false. Brother's recommended download, the "Full Software Package", holds no printer driver. The real printer driver is further down the same page. It is from January 2022 and built for Intel only. Details are in the DCP-1610W lessons file.

## Who it is for

One person: a non-technical owner of an old printer who has a new Mac and connects the printer for the first time. Printing fails without an error: macOS picked a generic driver, pages come out blank, and the vendor's recommended download holds no printer driver. The real printer driver may be further down the download page, older and built for Intel only. This person never opens Terminal.

Their path:

1. They search for "<model> does not print on Mac" and land on the page for their model.
2. They download one installer package and open it.
3. They add the printer in Printers & Scanners. macOS picks the installed driver by itself.
4. They print.

## Rules of the product

- Only the maintainers build and publish installers. The website never hosts a file that somebody else built. Other people can only ask for a model and, later, rate.
- Drivers come only from a short list of open-source projects that the maintainers keep. We never redistribute a vendor's own driver.
- A driver package has no scripts. It only places files: one filter program under a name of its own, printer settings files (PPD), and the driver's licence with a note that names the source, the commit and every installed path. Exact package rules are in `tech.md`.
- One exception, decided by the human on 2 December 2026: the iPhone sharing app. The iPhone sharing app is the one package that installs a program a person runs. It does nothing until the person opens it and turns it on. While it is on, it announces one shared print queue on the local network, and anyone on that network can print to it without a password. It never changes a queue or the Printer Sharing setting. Quitting it ends the announcement. Its package also has no scripts and only places the app. The person turns on Printer Sharing themselves in System Settings; the app shows where.
- Published packages are signed with the maintainer's Developer ID and notarized by Apple, so a person opens the downloaded package without "Open Anyway".
- The installer never touches files it did not install, including a vendor's settings file.
- No status labels or badges per model. Each model page carries one plain sentence of fact:
  - a model printed on paper by a maintainer: "Printed on paper with macOS 26 on <date>.";
  - every other model: "Nobody has reported a print with this model yet. It is on the list of the driver's authors."
  Star ratings replace this sentence later.
- Every model page shows:
  - the exact name to expect in the "Use" field, and how to choose it by hand if macOS picked something else;
  - the install steps with the exact window texts and button names that macOS showed for the notarized package after a download from the internet (package-signing spec). No "Open Anyway" steps for a notarized package;
  - the source archive of the pinned commit, hosted next to the installer, and a link to the upstream commit;
  - that the package supports macOS 13 and later and, for a driver with a print report, that only macOS 26 was tested; a driver with no print report says instead: "This package supports macOS 13 and later. It was built and checked on macOS 26, but nobody has installed it yet.";
  - what the installer does not do: it adds printing only, it does not by itself make the printer visible to an iPhone (the iPhone page explains the separate app, tried only with the Brother DCP-1610W), and it does not set up scanning on a model that can scan.
- macOS support: 13 and later. Only macOS 26 is tested.

## What this repository builds, in build order

Each feature has a spec in `.kiro/specs/<feature>/`. Every spec includes automated tests of the text the tool prints.

### 1. installer-builder

A program that takes a recipe for one open-source driver (source URL, pinned commit, licence, how to build, models) and produces one installer package for all models the driver lists that the package can serve, plus a source archive and a data file with the facts a web page needs. First recipe: brlaser. Run as `python3 -m resurrect.builder`.

### 2. website

Static pages generated from the builder's data file and the recipe's reports: one page per model with the download and the steps. Built to a local folder first and viewed in a browser. Published to GitHub Pages, with the package and the source archive in a GitHub Release, only when the human says so. Run as `python3 -m resurrect.site`.

### 3. power

A Kiro power with one skill that packages the builder, so a Kiro user can build an installer for another open-source driver on their own Mac. The power ships no recipes. Nothing another user builds goes onto the website.

The power comes first, and the splix recipe is made with it:

1. Early check: a sub-agent in an empty temporary folder, with only the skill, is asked for a splix recipe.
2. The human opens a new Kiro window on an empty folder with only the power installed and asks it for a splix recipe.
3. That recipe must pass the builder's `check`, build, and pass the maintainers' review. There is no maintainers' recipe to compare with beforehand.
4. After the review, the recipe becomes `recipes/splix`, and the builder makes the site's Samsung and Xerox installer from it, like brlaser.

splix models that need JBIG are listed as not served, with the reason. Nothing is printed: the maintainers have no Samsung or Xerox printer, so the splix pages carry the "Nobody has reported a print" sentence, and splix is published only on the human's word by name, after the package is built and checked.

### 4. package-signing

Signing and notarizing the published packages with the maintainer's Developer ID, the `notarize` command of the builder, and the install steps on the site rewritten from what macOS showed for the notarized package after a real download. Spec in `.kiro/specs/package-signing/`.

### 5. iphone-printing

A small Swift app, in its own signed package, that announces one shared CUPS queue to iPhones while the person has it turned on. The iPhone prints into the same queue that already prints from the Mac; cupsd converts the document with our driver. No Python, no raster conversion of our own. A real sheet counts as for the driver: `lpstat` shows the completed job and the human says what is on the paper. Reading the page counter from the app is later. Spec in `.kiro/specs/iphone-printing/`.

### Earlier work

- `fake-printer` is finished test tooling. Its spec and code do not change. Its capture tool (`python3 -m fakeprinter.capture`) is used unchanged when the real check reads printer status and the page counter.
- `volunteer-power` is superseded by this direction. Its requirements file is kept for history.

## Scope until 4 December 2026

In:
- The builder with the brlaser recipe, checked on the real Brother DCP-1610W. The human installs the package and says what is on the paper.
- The website, generated locally, then published.
- The power, checked with splix.
- Signing and notarizing the brlaser package, with a new check on paper of the signed file.
- Printing from an iPhone through the sharing app. The human decides when it drops out of the submission; the agent sets no such limit.

Minimum for a submission: the builder, the real check, the local site and publishing. The hackathon needs a public GitHub repository with an open-source licence and a working URL. The splix recipe and the power are not part of the minimum and do not wait for the real check or publishing.

Later: star ratings with login, a "request my model" button, reading the page counter in the iPhone app, a narrower TXT record for the iPhone announcement, building splix with JBIG.

Out: Linux and Windows, scanning, writing new drivers, vendor drivers, publishing installers built by anyone other than the maintainers.

## The real check

- The human's existing print queues stay. Only queues the human names may be removed, and the human removes them.
- The check must be one an owner of the printer can really do. A printer that drops off the network, and a page counter nobody reads from the menu, must not block it.
- Before a page is sent, the human looks at the printer and says it is ready.
- A print counts when both are true: the human says what is on the paper, and `lpstat` shows the job completed on the queue that uses the package's driver, with no other job for that printer waiting or completed in between.
- Optional: two status queries before the page is sent, both saying ready, and the page counter read before the job is sent and again only after the job has left the queue, waiting up to about three minutes for the rise. When either is not done, the report says so plainly and says why.
- Record whether macOS filled "Use" with our driver by itself or the human chose it by hand.
- The package checked on paper is the very file that is published: same SHA-256, no rebuild in between. Decided by the human: a print also counts for a later package whose installed files the builder found byte for byte the same (`--same-files-as`); the data file then names the checked package's SHA-256.
- The developer's Mac is not a clean Mac: vendor files and years of printer history remain. The report lists what was removed before the check and never calls the state clean.

## Open points, decided by the human

Decided:
- The licence for our own code is MIT, copyright holder `marie0901`.
- The final package identifier prefix is `io.github.miraia-studio.resurrect`, matching the GitHub organisation `miraia-studio` where the package is published.
- The GitHub repository is `miraia-studio/macos-print-again`, owned by the organisation `miraia-studio`. The website is called printagain; the name inside the package stays resurrect.
- The power is `printagain-builder`, with one skill `build-printer-installer`. `plugin.json`: author `marie0901`, homepage https://miraia-studio.github.io/macos-print-again/, repository https://github.com/miraia-studio/macos-print-again, licence MIT. The builder copy inside it is made by a copy command, and a test fails when it differs.
- The site names Kiro in two places: the home page build block and `BUILD_POWER` on the Build_Page. The human said the power is ready: both say "my Kiro power", and the Build_Page links to the power folder in the repository.

## Honest description of the origin

The first printer was fixed in a long manual session on 22 November 2026 by installing the existing `brlaser` driver with a PPD that forces 600 DPI. Nobody reverse-engineered the Brother format; `brlaser` (by Peter De Wachter, GPL-2.0-or-later) already supported the printer. This product packages existing open-source drivers. Never describe it as reverse engineering.

## Definition of done

A feature is done when its automated tests pass and, for anything that touches a real printer, the human has confirmed the result. For the installer-builder, the real check counts only with the completed job shown by `lpstat` and the human's confirmation, on the same file that is published.
