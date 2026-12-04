# printagain

printagain helps people whose printer prints blank pages, or nothing at all, from a Mac. For each printer model it offers one free installer with an existing open-source driver, built for Apple silicon and Intel Macs, and short steps to install it. It is for printer owners who never open Terminal; they only need the website. The brlaser installer (Brother) is signed with my Apple Developer ID and notarized by Apple, so macOS opens it straight away after a download. The splix and carps-cups installers are not signed yet. Only macOS 26 was tested, and only on an Apple silicon Mac: nobody has run the installers on an Intel Mac yet.

A separate small app, printagain iPhone Sharing, lets an iPhone print to the same printer through the Mac while the app is open. It was tried only with the Brother DCP-1610W.

The website: https://printagain.miraia.studio/

This repository holds the code that builds the installers and the website. Inside the code and the packages, the project is called resurrect.

It does not write new drivers and never uses a vendor's driver.

## The installer builder

The builder takes a recipe for one open-source driver, in `recipes/<id>/recipe.json`, and builds one installer package for it.

It needs Python 3.9 or later and the commands it runs: `git`, `cmake`, `make`, `clang`, `clang++`, `ppdc`, `lipo`, `otool`, `cupstestppd`, `pkgbuild`, `productbuild`, `xar`, `pkgutil` and `lsbom`. Signing also uses `codesign`, `productsign`, `xcrun notarytool`, `xcrun stapler` and `spctl`.

### Check a recipe

```
python3 -m resurrect.builder check recipes/brlaser
```

This reads the recipe and its hand-written settings files and prints what it found. It runs no other command and uses no network. Add `--debug` to see a traceback when the check stops.

### Find a model

```
python3 -m resurrect.builder find "Canon MF3110"
```

This looks a printer model up in the model list on the printagain website and changes nothing. It matches the model number, so "mf-3110" and "MF 3110" find the same model. For a model with an installer it prints the driver, the model page, the installer and the recipe, and exits 0. For a model the installers leave out it prints the reason. `--site DIR` reads a site folder generated on this Mac instead.

### Build a package

```
python3 -m resurrect.builder build recipes/brlaser
```

This fetches the driver source at the pinned commit, builds the filter, prepares the settings files, makes the package and checks it.

- Before it fetches anything, it prints the source URL and asks. It fetches only after you answer yes. `--yes` skips the question.
- It never needs `sudo`. It stops if it runs as root. It installs nothing on the machine.
- It writes three files into the `--out` folder: the package `resurrect-<id>-<version>.pkg`, the source archive `<id>-<commit>.tar.gz`, and `data.json`. The folder must not exist yet. The default is `build/dist/<id>-<version>`.
- Git clones are kept in `--cache`. The default is `~/Library/Caches/resurrect-builder`.
- `--identifier-prefix` sets the start of the package identifiers. The default, `invalid.resurrect`, makes a development build. A development build must not be published. The builder says so at the end of the build.
- `--keep-work` keeps the work folder after a successful build. When a build stops, the work folder is always kept and its path is printed.
- `--debug` prints a traceback when the build stops.

- `--sign-application IDENTITY` signs the filter with the hardened runtime after its checks. `--sign-installer IDENTITY` signs the finished package after every package check; it needs `--sign-application`. Without them the package is unsigned, as before. `data.json` says whether the package is signed and notarized.

Run `python3 -m resurrect.builder build --help` for the full list of options.

### Sign and notarize

The published packages are signed by the maintainer:

```
python3 -m resurrect.builder build recipes/brlaser --identifier-prefix io.github.miraia-studio.resurrect \
  --sign-application "Developer ID Application: Mariia Maliarets (DMFDW7MX53)" \
  --sign-installer "Developer ID Installer: Mariia Maliarets (DMFDW7MX53)"
python3 -m resurrect.builder notarize build/dist/<id>-<version> --keychain-profile notary
```

`notarize` sends the package to Apple, so it shows the command and asks first. When Apple accepts it, it staples the ticket, checks it with `stapler validate` and `spctl`, and writes the new SHA-256 and size into `data.json`. When Apple does not accept it, it prints Apple's issues and changes nothing. The only credential it takes is the name of a `notarytool` keychain profile.

Use your own Developer ID identities and profile to sign your own builds.

### Updates and the filter name

The filter is installed as `<install base>-<filter version>`. The filter version is the recipe's optional `filter.version`, or else the package version. A print queue names the filter in full, and macOS removes the earlier filter when a package with the same identifiers is installed over it. So a package that only rebuilds or re-signs the same driver keeps the filter name: brlaser 6.2.8.1 installs `rastertobrlaser-resurrect-6.2.8`, and queues made with 6.2.8 keep printing after the update. That was checked on paper on 3 December 2026.

### Build an installer for another driver

A new driver is a new recipe, not new code. Write `recipes/<id>/recipe.json` for it. The format is described under "Recipe format" in `.kiro/specs/installer-builder/design.md`. Then run `check` and `build` as above.

## The Kiro power

`power/` is a Kiro power, `printagain-builder`, with one skill. It builds an installer for an old printer from an open-source driver, on the person's own Mac. The person only needs to name their printer. It carries a copy of the builder and no recipes.

To install it: in Kiro, open the Powers panel, choose Add Custom Power, then Import power from a folder, and choose the `power/` folder of this repository.

When you name a printer, it:

- looks the model up first: in the printagain model list with `find`, then at OpenPrinting, then in the driver project's own model list, then with a general web search. It says where it found the driver;
- never guesses a driver from memory, and asks nothing technical;
- asks before every download of driver source and before the build;
- never uses `sudo`; installing the package is the person's own step;
- publishes nothing on the printagain website.

On 3 December 2026, in a clean Kiro window with only the power installed, the sentence "My printer is a Canon MF3110. On my Mac it prints blank pages. Can you make it work?" led to the carps-cups driver and the MF3110 page in 38 seconds, with no technical question. Nobody has printed with that model yet.

## The website generator

The website is called printagain. The name inside the package stays resurrect.

```
python3 -m resurrect.site build/dist/<id>-<version>/data.json
```

- It reads only the `data.json` files you give it, the package and the source archive next to each one to check their SHA-256, and, for each driver, `recipes/<id>/reports.json`. If that file does not exist, it prints one line and goes on.
- It writes the site into `--out`, by default `build/site`. That folder must be missing, empty, or written by an earlier run, which leaves the file `.resurrect-site`. The whole folder is replaced.
- Without `--release-base`, it copies the package and the source archive into the site and links to the copies.
- `--release-base URL` links to the files in GitHub Releases, as `<URL>/<id>-<version>/<file>`, and copies nothing. It refuses a development build.
- `--repository URL` is the link on the build-it-yourself page. It is required with `--release-base`.
- `--recipes DIR` changes where it looks for `reports.json`. The default is `recipes`. `--debug` prints a traceback when it stops.
- `--site-url URL` is the https:// address the site is served at. It adds `sitemap.xml` and `robots.txt`, and, for a custom domain at its root such as https://printagain.miraia.studio/, a `CNAME` file, so GitHub Pages keeps the domain after the site folder is replaced. Every page also carries a short `<meta name="description">` for search engines.
- `--download-via URL` sends every "Download the installer" button through the download counter in `worker/`, a Cloudflare Worker at URL: `URL/d/<model>?to=<release file>` adds one to the count of that model and that day and redirects to the file in the GitHub release. It stores no IP address and nothing about the person, redirects only to this repository's release files, keeps search engine bots out and does not count obvious bots. `URL/stats?key=...` shows the counts to the maintainer. The pages themselves still load nothing from outside the site. The worker's tests: `node worker/test.mjs`.
- `--download-badges` (with `--download-via`) shows the live count under every Download button and the total on the home page, as a small image the counter draws (`URL/badge/<model>.svg`, `URL/badge/total.svg`). No script: the policy line only allows images from the counter's address as well. The numbers change without publishing the site again.
- `--downloads FILE` shows how often each installer was downloaded: one line under the download button and a total on the home page. The file comes from `python3 -m resurrect.site.downloads fetch --repo miraia-studio/macos-print-again --out build/downloads.json`, which reads GitHub's own count of release downloads. A visitor's browser never asks GitHub. The workflow `.github/workflows/downloads.yml` rewrites the numbers in the published site (`python3 -m resurrect.site.downloads update`) and publishes the change. It runs only by hand until the Kiroween 2026 judging ends on 29 January 2027; then its daily schedule can be switched back on.
- For a notarized package (`data.json` says so), the install steps say that the installer opens straight away. They were written from the windows macOS showed after a real download. An unsigned package keeps the "Open Anyway" steps.
- `--iphone <app data.json>` also writes `iphone.html`, the page for the iPhone app, and links to it from the home page and every model page. Its one fact sentence comes from `iphone/reports.json` (`--iphone-reports` to change it).
- The pages are static HTML and CSS. One script of our own, `search.js`, filters the model list on the home page. Nothing is loaded from outside the site, and every page works without the script.

To view the site, run `python3 -m http.server --bind 127.0.0.1 -d build/site` and open http://127.0.0.1:8000/. With `--bind 127.0.0.1`, other devices on the network cannot see it.

Before publishing, this check stops when a published text file holds a name of the Mac it runs on:

```
python3 -m resurrect.site.machinecheck build/site build/dist/<id>-<version>/data.json recipes/<id>/reports.json
```

It reads the computer name, the LocalHostName and the user name when it runs, and also looks for `/Users/`, private IPv4 addresses and printer Bonjour names starting with `BRN`. It prints the file, the line and the kind, never the value.

## The iPhone sharing app

An iPhone cannot see a printer that has no AirPrint. The Mac can share the queue that already prints through our driver, but on macOS 26 the iPhone did not see cupsd's own announcement. printagain iPhone Sharing announces that shared queue to iPhones with the Bonjour record that worked on 2 December 2026, only while the person keeps the app open and has clicked Show to iPhone. cupsd receives the job, and the Mac prints it with the installed driver. The app converts nothing.

- It lists only queues whose driver name contains "(Resurrect)".
- It never changes a queue, `cupsd.conf` or the Printer Sharing setting, and never asks for an administrator password. The person turns on sharing in System Settings → Printers & Scanners → the printer → Share this printer on the network; the app shows that path.
- While it is on, anyone on the local network can print on the printer without a password. The app says so in red.
- The name it announces is the queue's description without the computer name or the user name.
- It shows the last jobs of the queue. "Done" means the printer took the job; only the paper shows that it printed.
- It is Swift and SwiftUI in `iphone/Sources/`, compiled with `swiftc` from the Command Line Tools, universal, for macOS 13 and later. No Python, no Swift packages.

Build and package it:

```
python3 -m resurrect.iphone build
python3 -m resurrect.iphone package --identifier-prefix io.github.miraia-studio.resurrect \
  --sign-application "Developer ID Application: Mariia Maliarets (DMFDW7MX53)" \
  --sign-installer "Developer ID Installer: Mariia Maliarets (DMFDW7MX53)"
python3 -m resurrect.builder notarize build/iphone/package-1.0 --keychain-profile notary
```

The package installs only the app in `/Applications`, has no scripts, and is not relocatable. On 3 December 2026 an iPhone printed one sheet through the signed and notarized app on the Brother DCP-1610W. The published build differs from that one only in the wording of the Printer Sharing line in its window.

## Tests

Set up the test environment once:

```
/usr/bin/python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
```

Run the tests:

```
.venv/bin/python -m unittest
```

The tests need no printer, no network and no `sudo`. Tests that need a local tool such as `clang`, `pkgbuild` or `swiftc` are skipped with a reason when the tool is missing. The app's logic is tested by a small Swift program in `iphone/Tests/`, which a Python test compiles and runs.

## The .kiro folder

This project was built with Kiro, which reads the folder `.kiro`:

- `.kiro/specs/`: one folder per feature, each with `requirements.md`, `design.md` and `tasks.md`. `installer-builder`, `website`, `power`, `package-signing` and `iphone-printing` are the current features. `fake-printer` is finished test tooling. `volunteer-power` is an earlier direction, kept for history.
- `.kiro/steering/`: the rules Kiro follows in this project.
  - `product.md`: what the product is and its rules.
  - `tech.md`: the technology, package and website rules.
  - `structure.md`: the repository layout.
  - `working-rules.md`: how the work is done, for example evidence before claims and asking before acting on the real machine.
  - `lessons-dcp1610w.md`, `lessons-installer-package.md` and `lessons-iphone-printing.md`: facts learned from the real printer, from building, signing and updating the package, and from printing from an iPhone.
- `.kiro/hooks/`: three hooks.
  - `run-tests-after-task` runs the whole test suite after a spec task is marked done, and reopens the task if a test fails.
  - `flag-stray-markdown` asks whether to delete a new Markdown file created outside `.kiro`, other than the README.
  - `privacy-check` looks at every saved or created file for email addresses, passwords, keys, this Mac's names, home paths, private IP addresses and printer Bonjour names, and proposes placeholders. The editor hook does not see generated files; `machinecheck` checks those before publishing.

## Credits

- `brlaser` by Peter De Wachter, licence GPL-2.0-or-later, https://github.com/pdewacht/brlaser. The brlaser package is built from the maintained fork by the Owl-Maintain contributors, https://github.com/Owl-Maintain/brlaser.
- `splix` by Aurélien Croc, Till Kamppeter, ValdikSS and the OpenPrinting contributors, licence GPL-2.0-only, https://github.com/OpenPrinting/splix.
- `carps-cups` by Ondrej Zary, with contributions from Andrej Zachar, Kenny Sanders, emarginato and redjoe, licence GPL-3.0-only, https://github.com/ondrej-zary/carps-cups.

## Licence

Our own code is under the MIT licence, copyright marie0901. See `LICENSE`. The drivers keep their own licences, listed under Credits.
