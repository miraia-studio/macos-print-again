# resurrect

`resurrect` makes old printers print on macOS. It packages existing open-source drivers, built for Apple silicon and Intel, as macOS installer packages. It does not write new drivers and never uses a vendor's driver.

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

## Credits

- `brlaser` by Peter De Wachter, licence GPL-2.0-or-later, https://github.com/pdewacht/brlaser. The brlaser package is built from the maintained fork by the Owl-Maintain contributors, https://github.com/Owl-Maintain/brlaser.

## Licence

The licence of our own code is not chosen yet. The drivers keep their own licences, listed under Credits.
