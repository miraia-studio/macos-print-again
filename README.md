# printagain

printagain helps people whose printer prints blank pages, or nothing at all, from a Mac. For each printer model it offers one free installer with an existing open-source driver, built for Apple silicon and Intel Macs, and short steps to install it. It is for printer owners who never open Terminal; they only need the website. The installer is not signed yet, and only macOS 26 was tested.

The website: https://miraia-studio.github.io/macos-print-again/

This repository holds the code that builds the installers and the website. Inside the code and the packages, the project is called resurrect.

It does not write new drivers and never uses a vendor's driver.

## The installer builder

The builder takes a recipe for one open-source driver, in `recipes/<id>/recipe.json`, and builds one installer package for it.

It needs Python 3.9 or later and the commands it runs: `git`, `cmake`, `make`, `clang`, `clang++`, `ppdc`, `lipo`, `otool`, `cupstestppd`, `pkgbuild`, `productbuild`, `pkgutil` and `lsbom`.

### Check a recipe

```
python3 -m resurrect.builder check recipes/brlaser
```

This reads the recipe and its hand-written settings files and prints what it found. It runs no other command and uses no network. Add `--debug` to see a traceback when the check stops.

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

Run `python3 -m resurrect.builder build --help` for the full list of options.

### Build an installer for another driver

A new driver is a new recipe, not new code. Write `recipes/<id>/recipe.json` for it. The format is described under "Recipe format" in `.kiro/specs/installer-builder/design.md`. Then run `check` and `build` as above.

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
- The pages are static HTML and CSS. One script of our own, `search.js`, filters the model list on the home page. Nothing is loaded from outside the site, and every page works without the script.

To view the site, run `python3 -m http.server --bind 127.0.0.1 -d build/site` and open http://127.0.0.1:8000/. With `--bind 127.0.0.1`, other devices on the network cannot see it.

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

The tests need no printer, no network and no `sudo`. Tests that need a local tool such as `clang` or `pkgbuild` are skipped with a reason when the tool is missing.

## The .kiro folder

This project was built with Kiro, which reads the folder `.kiro`:

- `.kiro/specs/`: one folder per feature, each with `requirements.md`, `design.md` and `tasks.md`. `installer-builder` and `website` are the current features. `fake-printer` is finished test tooling. `volunteer-power` is an earlier direction, kept for history.
- `.kiro/steering/`: the rules Kiro follows in this project.
  - `product.md`: what the product is and its rules.
  - `tech.md`: the technology, package and website rules.
  - `structure.md`: the repository layout.
  - `working-rules.md`: how the work is done, for example evidence before claims and asking before acting on the real machine.
  - `lessons-dcp1610w.md` and `lessons-installer-package.md`: facts learned from the real printer and from building the package.
- `.kiro/hooks/`: two hooks.
  - `run-tests-after-task` runs the whole test suite after a spec task is marked done, and reopens the task if a test fails.
  - `flag-stray-markdown` asks whether to delete a new Markdown file created outside `.kiro`, other than the README.

## Credits

- `brlaser` by Peter De Wachter, licence GPL-2.0-or-later, https://github.com/pdewacht/brlaser. The brlaser package is built from the maintained fork by the Owl-Maintain contributors, https://github.com/Owl-Maintain/brlaser.
- `splix` by Aurélien Croc, Till Kamppeter, ValdikSS and the OpenPrinting contributors, licence GPL-2.0-only, https://github.com/OpenPrinting/splix.
- `carps-cups` by Ondrej Zary, with contributions from Andrej Zachar, Kenny Sanders, emarginato and redjoe, licence GPL-3.0-only, https://github.com/ondrej-zary/carps-cups.

## Licence

Our own code is under the MIT licence, copyright marie0901. See `LICENSE`. The drivers keep their own licences, listed under Credits.
