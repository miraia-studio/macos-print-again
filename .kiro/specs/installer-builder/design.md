# Design Document

## Overview

`python3 -m resurrect.builder` has two subcommands:

```
python3 -m resurrect.builder check <recipe-dir> [--debug]
python3 -m resurrect.builder build <recipe-dir> [--out DIR] [--cache DIR]
                             [--identifier-prefix PREFIX] [--yes] [--keep-work] [--debug]
```

`--out` defaults to `build/dist/<id>-<package version>`. The package, settings-file and data-file rules are in `tech.md`; observed facts are in `lessons-installer-package.md`. This document fixes the formats, the module split and the order of work.

## Order of work for `build`

1. Parse the arguments. Refuse to run as root. Stop if `--out` exists.
2. Load and check the Recipe (`recipe.py`).
3. Make the work folder: `tempfile.mkdtemp(prefix="resurrect-builder-<id>-")`.
4. Fetch if needed, after the question (`source.py`).
5. Make the Source_Archive in the temporary output folder, then unpack it into `<work>/src/`. Check the licence file.
6. Run the build steps, then check the Filter (`compile.py`).
7. Prepare the Settings_Files (`ppd.py`).
8. Stage, make the components, join them (`package.py`), then inspect the result (`pkgcheck.py`).
9. Write the Data_File (`data.py`). Rename the temporary output folder to `--out`.
10. Print the summary. Remove the work folder unless `--keep-work`.

On any stop, including Ctrl-C: remove the temporary output folder, keep the work folder, print its path, exit 1.

The temporary output folder is `<parent of --out>/.<name of --out>.partial-<random>`. It is on the same file system as `--out`, so the final `os.rename` either happens completely or not at all.

## Modules

All under `resurrect/builder/`. Each file stays under 500 lines, because the power copies them (see `tech.md`). No module has the name of a standard library module, because the power may run code from inside its `scripts/` folder; a test checks this.

| File | Does |
|---|---|
| `__main__.py` | argparse, `main()`, exit status, `--debug`, Ctrl-C, the order of work above |
| `errors.py` | `Stop(step, message)`; `run(args, step)`, which prints `$ <command>` and calls `system.run` |
| `recipe.py` | load and check the Recipe; the `Recipe` dataclass; the `check` text |
| `source.py` | Cache, clone, fetch, the question, `git archive`, gzip, unpack |
| `compile.py` | build steps, `lipo`, `otool -L`, `otool -l` |
| `ppd.py` | read, exclude, rewrite and gzip Settings_Files; `ppdc`; `cupstestppd` |
| `package.py` | staging, `SOURCE.txt`, `pkgbuild`, distribution file, `productbuild` |
| `pkgcheck.py` | `pkgutil --expand`, scripts check, distribution check, `lsbom` payload check |
| `data.py` | `data.json`, SHA-256, the summary text |

`errors.run` is the only caller of `resurrect.system.run` in the builder. It prints `$ ` and `shlex.join(args)` before each command. A non-zero exit status raises `Stop` with the command, the status and the last 20 lines of stderr. Build steps time out after 30 minutes, other commands after 5 minutes.

In the power, the copy keeps the same layout under `scripts/` (`scripts/resurrect/system.py`, `scripts/resurrect/builder/`), so `python3 -m resurrect.builder` runs with `scripts/` as the working folder.

## Recipe format

`recipes/brlaser/recipe.json`:

```json
{
  "format": 1,
  "id": "brlaser",
  "name": "brlaser",
  "credit": "Peter De Wachter and the Owl-Maintain contributors",
  "source": "https://github.com/Owl-Maintain/brlaser.git",
  "commit": "edf2770c4573973d5b90ce57ec407e675348c196",
  "commit_url": "https://github.com/Owl-Maintain/brlaser/commit/{commit}",
  "package_version": "6.2.8",
  "licence": {"spdx": "GPL-2.0-or-later", "file": "COPYING"},
  "filter": {"built": "rastertobrlaser", "install_base": "rastertobrlaser-resurrect"},
  "build": [
    ["cmake", "-S", "{src}", "-B", "{work}",
     "-DCMAKE_OSX_ARCHITECTURES=arm64;x86_64",
     "-DCMAKE_OSX_DEPLOYMENT_TARGET=11.0",
     "-DCMAKE_POLICY_VERSION_MINIMUM=3.5"],
    ["make", "-C", "{work}", "-j", "{jobs}", "rastertobrlaser"]
  ],
  "ppds": {"kind": "ppdc", "drv": "brlaser.drv"},
  "exclude_rules": [
    {"kind": "model_name_in",
     "names": ["Brother Test Driver", "Brother Test Driver Duplex"],
     "reason": "..."},
    {"kind": "model_name_in",
     "names": ["Brother DocuPrint P265 dw", "Brother LJ2650DN"],
     "reason": "..."}
  ],
  "hand_written": []
}
```

At this commit, cmake writes `brlaser.drv` into the build folder and builds the target `rastertobrlaser` there (read in `CMakeLists.txt`). The `package_version` follows the version the fork gives itself in `CMakeLists.txt`.

Fields, all required:

| Field | Rule |
|---|---|
| `format` | `1` |
| `id` | lowercase letters, digits, hyphens; equals the Recipe_Folder name |
| `name`, `credit` | non-empty text |
| `source` | `https://` URL |
| `commit` | 40 lowercase hexadecimal characters |
| `commit_url` | `https://` URL containing `{commit}`; the website links to it |
| `package_version` | whole numbers separated by dots |
| `licence.spdx` | non-empty text; for brlaser it is `GPL-2.0-or-later`, confirmed from the source file headers |
| `licence.file` | relative path in `{src}` |
| `filter.built` | relative path in `{work}`; its file name is the upstream program name |
| `filter.install_base` | a file name containing `resurrect`, different from the upstream program name |
| `build` | list of lists of strings; placeholders `{src}`, `{work}`, `{jobs}` only |
| `ppds` | `{"kind": "ppdc", "drv": <path in {work}>}` or `{"kind": "files", "glob": <pattern in {src}>, "exclude_names": [<file names>]}` |
| `exclude_rules` | list; each is `{"kind": "filter_not", "program": <name>, "reason": <text>}`, `{"kind": "cups_compression_in", "values": [<int>...], "reason": <text>}` or `{"kind": "model_name_in", "names": [<text>...], "reason": <text>}` |
| `hand_written` | list of relative paths in the Recipe_Folder; may be empty |

`{src}` is the unpacked source, `{work}` is an empty build folder next to it, and `{jobs}` is `os.cpu_count()`. A `files` glob is matched with `fnmatch` on file names in one folder, without recursion.

`recipe.load` reads every `hand_written` file as bytes and keeps them in the `Recipe`. A file that is missing, is not a regular file, or cannot be read stops at `recipe` and names the path. Its content is checked later, in `ppd.py`.

The `https://` rule is checked only in `recipe.load`. Every command line path (`check` and `build`) goes through `recipe.load`. `source.py` takes a `Recipe` object and accepts any URL that `git` accepts; that is how tests use a `file://` repository (see Testing).

## Versions of our package

The installed Filter is `<install_base>-<package_version>`, for brlaser 6.2.8 `rastertobrlaser-resurrect-6.2.8`. The settings file names do not carry the version.

When a later package version is installed over an earlier one of ours:
- the settings files `Resurrect-<id>-*.ppd.gz` and the files in `/Library/Printers/Resurrect/<id>/` are replaced, because they are ours and have the same names;
- the new Filter is added beside the earlier one, and the earlier Filter stays. A queue made earlier keeps its own copy of the settings file in CUPS, which still names the earlier Filter, so it keeps printing;
- a settings file that the earlier version had and the later one does not stays on disk. The installer has no scripts, so nothing removes it.

`SOURCE.txt` lists the paths of this version and says that earlier versions of ours may have left `<install_base>-<other version>` and settings files beside them. A file without our prefix and version, such as `rastertobrlaser-resurrect`, is never one of ours.

## Settings files

`ppd.py` treats a file as bytes, splits it into lines with their line endings kept, and decodes a value as Latin-1 only to read it. A main keyword line is `*Keyword: value` or `*Keyword option/text: value`. A quoted value may span several lines; those lines are kept as they are. The lines the builder rewrites (`*cupsFilter`, `*cupsFilter2`, `*NickName`) must each be one complete line, otherwise it stops.

Read: `*ModelName`, `*Manufacturer`, `*NickName`, `*Product`, `*1284DeviceID`, every `*cupsFilter` and `*cupsFilter2` program (the last word of the quoted value), and every `cupsCompression <n>` anywhere in the file.

Order for each file:
1. Stop when `*ModelName`, `*Manufacturer` or `*NickName` is missing. This applies to Hand_Written_Files too.
2. Generated_Files only: apply the Exclude_Rules in Recipe order; the first that matches gives the reason, and the file is left out.
   - `filter_not`: matches when the file has no `*cupsFilter` or `*cupsFilter2` line, or when any of their programs differs from `program`.
   - `cups_compression_in`: matches when any `cupsCompression` value is one of `values`.
   - `model_name_in`: matches when the `*ModelName` value equals one of `names` exactly, as written in the file.
3. Every kept file: stop when it has no `*cupsFilter` or `*cupsFilter2` line, or when any program differs from the upstream program name (Requirement 4.4). A maintainer who wants such files left out adds a `filter_not` rule.
4. Rewrite: in `*cupsFilter` and `*cupsFilter2` lines the last word becomes the installed Filter name. The `*NickName` line becomes `*NickName: "<Manufacturer> <ModelName> (Resurrect)"`, without the manufacturer when `*ModelName` already starts with it followed by a space.
5. Name: `Resurrect-<id>-<model>.ppd.gz`, where `<model>` is `*ModelName` with a leading `<Manufacturer> ` removed, every run of characters other than ASCII letters and digits replaced by one `-`, leading and trailing `-` removed. Two kept files with one name is a stop.
6. Gzip with `gzip.GzipFile(filename="", mtime=0, compresslevel=9)`, then `cupstestppd -W filters` on the result.

Stop when no file is kept. The `ppdc` kind runs `ppdc -d <work>/ppdc-out <work>/<drv>` without `-I` (it found its include files that way on 28 November) and takes every `*.ppd` in `ppdc-out`. The "Use" name in the Data_File is the rewritten `*NickName` value. The brlaser Recipe has no Hand_Written_File (see the installer lessons file).

## Fetch and Source_Archive

The clone for a Recipe is `<cache>/<id>`, made with `git clone --no-checkout`. Nothing is ever checked out in the Cache, so it never gets dirty. The default Cache is `Path.home() / "Library/Caches/resurrect-builder"`, looked up at call time.

1. If `<cache>/<id>` exists: `git -C <clone> remote get-url origin` must equal `source`; otherwise stop and run nothing else in the clone.
2. `git -C <clone> rev-parse --verify --quiet <commit>^{commit}`. If it fails, ask, then `git -C <clone> fetch origin`, then check again.
3. `git -C <clone> archive --format=tar --prefix=<id>-<commit>/ <commit>`. Its stdout is gzipped as above and written as `<id>-<commit>.tar.gz`.
4. Unpack with `tarfile` into `<work>/src/`. Stop if a member path is absolute, has a `..` part, or is a link that points outside.
5. Stop if `{src}/<licence.file>` is not a file.

The question: `Fetch <source> into <cache>/<id>? [y/N] `, read with `input()`. Only `y` or `yes`, in any case and with surrounding spaces removed, counts as yes. An empty answer, any other answer, and the end of input (`EOFError`, for example when nothing is connected to standard input) count as no. With `--yes` it prints `Fetching <source> into <cache>/<id> (--yes was given).` instead.

## Filter checks

For the Filter at `{work}/<filter.built>`:
- `lipo -archs <filter>`: the words must include `arm64` and `x86_64`.
- For `a` in `arm64`, `x86_64`: `otool -arch <a> -L <filter>`. Every line that starts with a tab gives a library path, the text before ` (compatibility`. Each must start with `/usr/lib/` or `/System/`.
- For `a` in `arm64`, `x86_64`: `otool -arch <a> -l <filter>`. The `minos` line after `cmd LC_BUILD_VERSION` must be `11.0`. No `LC_BUILD_VERSION` is a stop.

## Package

Staging, under `<work>/stage/`:

| Component | Root | Install location | Files, mode |
|---|---|---|---|
| `filter` | `stage/filter` | `/usr/libexec/cups/filter` | `<install_base>-<package_version>`, 755 |
| `ppds` | `stage/ppds` | `/Library/Printers/PPDs/Contents/Resources` | `Resurrect-<id>-<model>.ppd.gz`, 644 |
| `docs` | `stage/docs` | `/Library/Printers/Resurrect/<id>` | licence file under its own name, `SOURCE.txt`, 644 |

Each root folder gets mode 755. Each component:

```
pkgbuild --root <root> --install-location <location> --identifier <prefix>.<id>.<part>
         --version <package_version> --ownership recommended --info <work>/pkginfo.xml
         <work>/components/<part>.pkg
```

`pkginfo.xml` is `<pkg-info overwrite-permissions="false"/>` (a template that `pkgbuild` kept on 28 November). Then:

```
productbuild --synthesize --package <filter.pkg> --package <ppds.pkg> --package <docs.pkg> <work>/distribution.xml
```

`package.py` parses `distribution.xml` with `xml.etree.ElementTree`, adds the minimum macOS element directly under `installer-gui-script`, writes it back, and runs:

```
productbuild --distribution <work>/distribution.xml --package-path <work>/components --version <package_version> <tmp-out>/resurrect-<id>-<version>.pkg
```

The minimum macOS element, with no `volume-check` around it:

```xml
<allowed-os-versions><os-version min="13.0"/></allowed-os-versions>
```

Both this placement and one inside `<volume-check script="true">` worked with `installer -volinfo -pkg`; the human chose this one (installer-builder task 8.3 in the installer lessons file). A distribution file that already has `allowed-os-versions` is a stop. `--version` is passed because without it the `Distribution` has no `<product version>` (task 8.2 in the lessons file).

`SOURCE.txt` is plain text:

```
Driver: brlaser
Source: https://github.com/Owl-Maintain/brlaser.git
Commit: edf2770c4573973d5b90ce57ec407e675348c196
Licence: GPL-2.0-or-later (COPYING)
Package version: 6.2.8
Source archive: brlaser-edf2770c4573973d5b90ce57ec407e675348c196.tar.gz SHA-256 <hex>
Package identifiers: <prefix>.brlaser.filter <prefix>.brlaser.ppds <prefix>.brlaser.docs

Installed files:
/usr/libexec/cups/filter/rastertobrlaser-resurrect-6.2.8
/Library/Printers/PPDs/Contents/Resources/Resurrect-brlaser-DCP-1610W-series.ppd.gz
...
/Library/Printers/Resurrect/brlaser/SOURCE.txt

Earlier versions of this package may have left /usr/libexec/cups/filter/rastertobrlaser-resurrect-<version>
and Resurrect-brlaser-*.ppd.gz files that this version does not list.
```

## Package checks

`pkgcheck.py`, on the joined Package as written in the temporary output folder:

1. `pkgutil --expand <pkg> <work>/expanded`.
2. Components: stop if any path in `expanded` is named `Scripts`, or a component `PackageInfo` has a `<scripts>` element with children. Each `PackageInfo` must have `install-location` as staged and `overwrite-permissions="false"`.
3. Distribution, the file `expanded/Distribution`, which is what `productbuild` actually wrote:
   - `options/@hostArchitectures` contains `arm64`; `options/@require-scripts` is `false`; `options/@allow-external-scripts` is absent or `false`;
   - `allowed-os-versions/os-version` directly under the root, once, with `min="13.0"`;
   - no `script` element; no `search` with `type="script"`; no `onConclusionScript` attribute;
   - the attributes that may hold a script (`script`, `enabled`, `selected`, `visible`, `active`, `enable_anywhere`, `enable_currentUserHome`, `enable_localSystem`) are absent or exactly `true` or `false`.
4. `lsbom -p fmug <component>/Bom`. Folders (mode `40…`) are skipped. Entries whose last part starts with `._` are counted and skipped. Every other entry must have uid 0, gid 0, and the mode from the staging table.
5. The set of `<install location>/<path>` must equal the staged set.
6. When the count from step 4 is not 0, print `Payload: <n> "._" entries in the Bom. They are reported, not an error (see the installer lessons file).`

## Data file

`<out>/data.json`, UTF-8, keys sorted, two-space indent:

```json
{
  "format": 1,
  "development_build": true,
  "driver": {"id": "brlaser", "name": "brlaser", "credit": "Peter De Wachter and the Owl-Maintain contributors",
             "source": "...", "commit": "...", "commit_url": "...",
             "licence": {"spdx": "GPL-2.0-or-later", "file": "COPYING"}},
  "package": {"file": "resurrect-brlaser-6.2.8.pkg", "sha256": "...", "size": 0,
              "version": "6.2.8", "identifier_prefix": "invalid.resurrect",
              "identifiers": ["invalid.resurrect.brlaser.filter", "..."]},
  "source_archive": {"file": "brlaser-<commit>.tar.gz", "sha256": "...", "size": 0},
  "installed": [{"path": "/usr/libexec/cups/filter/rastertobrlaser-resurrect-6.2.8", "mode": "755"}],
  "models": [{"model_name": "Brother DCP-1610W series", "manufacturer": "Brother",
              "use_name": "Brother DCP-1610W series (Resurrect)",
              "settings_file": "Resurrect-brlaser-DCP-1610W-series.ppd.gz",
              "product": "(DCP-1610W series)",
              "device_id": "MFG:Brother;CMD:PJL,HBP;MDL:DCP-1610W series;CLS:PRINTER;CID:Brother Laser Type1;",
              "hand_written": false}],
  "excluded": [{"model_name": "...", "source_file": "...", "reason": "..."}],
  "built_with": {"macos": "26.5.2", "builder": "1"}
}
```

`product` and `device_id` are `null` when the file has none. `macos` comes from `platform.mac_ver()`. `builder` is `resurrect.builder.__version__`. `development_build` is `true` exactly when the prefix is `invalid.resurrect`. Lists are sorted: `installed` by path, `models` by `model_name`, `excluded` by `source_file`.

## Messages and exit status

- **Exit 2**: invalid arguments. argparse prints its usage and message. `--identifier-prefix` is checked by an argparse type function (two or more dot-separated parts of `[a-z0-9-]`), so a bad prefix also exits 2, before anything else happens.
- **Exit 1**: the work stopped. One line on stderr, `Stopped at <step>: <reason>.` The step is one of `start`, `recipe`, `fetch`, `archive`, `build`, `filter check`, `settings files`, `package`, `package check`, `output`. Once the work folder exists, a second line `Work folder kept: <path>`. For an error that is not a `Stop`, `Stopped at <step>: <exception text>.` and, without `--debug`, `Run again with --debug to see the details.`
- **Exit 0**: success.

Fixed texts:
- Root: `Stopped at start: do not run the builder as root or with sudo.`
- Output exists: `Stopped at output: <dir> already exists. Choose another --out or remove it yourself.`
- Fetch declined: `Stopped at fetch: nothing was fetched.`
- Development build, after the summary: `Development build: the identifier prefix is invalid.resurrect. Do not publish this package.`
- Ctrl-C: `Stopped by Ctrl-C.`, then `Work folder kept: <path>` when it exists.

The `check` text, on stdout, exit 0:

```
Recipe brlaser is valid.
  Source: https://github.com/Owl-Maintain/brlaser.git
  Commit: edf2770c4573973d5b90ce57ec407e675348c196
  Licence: GPL-2.0-or-later (COPYING)
  Package version: 6.2.8
  Filter: rastertobrlaser, installed as rastertobrlaser-resurrect-6.2.8
  Build steps:
    1. cmake -S '{src}' -B '{work}' '-DCMAKE_OSX_ARCHITECTURES=arm64;x86_64' -DCMAKE_OSX_DEPLOYMENT_TARGET=11.0 -DCMAKE_POLICY_VERSION_MINIMUM=3.5
    2. make -C '{work}' -j '{jobs}' rastertobrlaser
  Settings files: made by ppdc from brlaser.drv
  Exclude rules:
    - model_name_in Brother Test Driver, Brother Test Driver Duplex: <reason>
    - model_name_in Brother DocuPrint P265 dw, Brother LJ2650DN: <reason>
  Hand-written settings files: none
```

For the `files` kind: `Settings files: <glob> in the source, without <names>`. Each rule: `    - <kind> <program, values or names>: <reason>`. Steps are shown with `shlex.join`, placeholders unreplaced.

The success summary, on stdout:

```
Built brlaser 6.2.8 at commit edf2770c4573973d5b90ce57ec407e675348c196.
Files in build/dist/brlaser-6.2.8:
  resurrect-brlaser-6.2.8.pkg  SHA-256 <hex>
  brlaser-<commit>.tar.gz  SHA-256 <hex>
  data.json
Models (<n>), with the name to expect in "Use":
  Brother DCP-1610W series  ->  Brother DCP-1610W series (Resurrect)
  ...
Left out (<n>):
  <model>: <reason>
```

`<n>` is counted by the program. `Left out (0):` is printed with no lines under it when nothing is excluded.

## Testing

- **Fake commands.** `system.run` is replaced with a fake that returns recorded outputs and records the argument lists. Each stop in each module has a test with the exact message (Requirement 7.5), as do the fetch question, the `--yes` line, the `._` line, the `check` text, the development-build line and the summary.
- **Local git repository.** A synthetic driver in `tests/synthetic_driver/` (a tiny C filter, a `.drv` file, a licence file) is made into a git repository in a temporary folder by a helper in `tests/synthetic_git.py`, which runs `git` through `resurrect.system.run`. Tests build a `Recipe` object directly with its `file://` URL and pass it to `source.py` and to `__main__.build_recipe`, the function the `build` command calls after `recipe.load`. The rule for real recipes is not weakened: a separate test runs `main(["build", <dir>])` on a recipe folder with a `file://` source and checks that it stops at `recipe`. Skipped without `git`.
- **Requirement 2.3**: a clone with another origin stops with both URLs named; the fake records no command after `remote get-url`, and with real `git` the origin URL is unchanged afterwards.
- **Requirement 2.6**: with `Path.home()` patched to a temporary folder holding `Library/Caches/resurrect/` with a file in it, a fetch with the default Cache leaves that folder byte for byte as it was, and no recorded command names it.
- **Requirement 5.1**: with `os.geteuid` patched to return 0, `build` exits 1 with the root message and the fake records no command.
- **Requirement 5.12**: a fake `lsbom` output with `._` entries gives the `._` line and the build continues.
- **Requirement 7.1**: unknown option, missing recipe folder argument and a bad `--identifier-prefix` exit 2; a stop exits 1; a faked successful build exits 0.
- **Requirement 7.3**: a step patched to raise `KeyboardInterrupt` gives `Stopped by Ctrl-C.`, exit 1, no `Traceback` in the output, the work folder kept and no `--out`.
- **Module names**: for each file in `resurrect/builder/` except `__init__.py` and `__main__.py`, `importlib.util.find_spec(<name>)` with the repository folders removed from `sys.path` finds nothing.
- **Requirement 3.1**: with a fake `system.run`, the recorded build steps are the Recipe steps in order, with `{src}`, `{work}` and `{jobs}` replaced, each passed as a list.
- **Requirement 5.4**: in the end-to-end package, the file name is `resurrect-<id>-<version>.pkg`, and each component `PackageInfo` and the `Distribution` carry the version.
- **Requirement 6.5**: after a faked successful build the work folder is gone; with `--keep-work` it is still there.
- **Hypothesis**: random JSON objects for the Recipe loader (loads, or one `Stop` at `recipe`); random PPD lines for `ppd.py` (lines that are not rewritten come out byte for byte; quoted values with spaces survive; the manufacturer is never doubled; file names contain only `[A-Za-z0-9-]`); random tar member names for the unpack check.
- **End to end**: the synthetic driver through `clang`, `ppdc`, `pkgbuild`, `productbuild`, `pkgutil`, `lsbom`, each skipped with the missing tool named. Checks: `--out` holds exactly the three files; `data.json` paths equal the `lsbom` payload; SHA-256 values match; a stop halfway leaves no `--out` and keeps the work folder.
- **Minimum macOS**: with `installer` present, the synthetic package built with `min="13.0"` lists the current volume in `installer -volinfo -pkg`, and one built with `min="99.0"` does not. No `sudo`, nothing installed.
- `recipes/brlaser` is checked by `check` in a test, without fetching.
