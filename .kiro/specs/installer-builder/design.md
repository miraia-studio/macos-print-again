# Design Document

## Overview

`python3 -m resurrect.builder` has two subcommands:

```
python3 -m resurrect.builder check <recipe-dir> [--debug]
python3 -m resurrect.builder build <recipe-dir> [--out DIR] [--cache DIR]
                             [--identifier-prefix PREFIX] [--yes] [--keep-work] [--debug]
```

`notarize` is fixed in the package-signing design, and `find` (a model lookup on the printagain site) in the power design. `--out` defaults to `build/dist/<id>-<package version>`. The package, settings-file and data-file rules are in `tech.md`; observed facts are in `lessons-installer-package.md`. This document fixes the formats, the module split and the order of work.

## Architecture

Order of work for `build`:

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

## Components and Interfaces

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

## Data Models

The formats are in the sections from "Recipe format" to "Data file" below.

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
     "-DCMAKE_POLICY_VERSION_MINIMUM=3.5",
     "-DCMAKE_BUILD_TYPE=Release",
     "-DCMAKE_CXX_FLAGS_RELEASE=-O2"],
    ["make", "-C", "{work}", "-j", "{jobs}", "rastertobrlaser"]
  ],
  "ppds": {"kind": "ppdc", "drv": "brlaser.drv"},
  "exclude_rules": [
    {"kind": "model_name_in",
     "names": ["Brother Test Driver", "Brother Test Driver Duplex"],
     "printer": false,
     "reason": "Not a printer. The driver has this entry for trying printers that are not on its list."}
  ],
  "maker_fixes": [
    {"source_file": "fxp265d.ppd", "manufacturer": "Fuji Xerox",
     "model_name": "Fuji Xerox DocuPrint P265 dw",
     "reason": "The driver lists this printer under Brother. Its own name and maker are in the driver's NickName and device ID."},
    {"source_file": "lnj2650d.ppd", "manufacturer": "Lenovo",
     "model_name": "Lenovo LJ2650DN",
     "reason": "The driver lists this printer under Brother. Its own name and maker are in the driver's NickName and device ID."}
  ],
  "hand_written": []
}
```

This is the planned Recipe; task 13.4 writes it. The recipe in the repository before that task has a second `model_name_in` rule that leaves out "Brother DocuPrint P265 dw" and "Brother LJ2650DN", and no `printer` fields.

Why the two Maker_Fixes. In `brlaser.drv.in` at this commit, every model sits under `Manufacturer "Brother"`, so `ppdc` writes `*Manufacturer: "Brother"` and `*ModelName: "Brother DocuPrint P265 dw"` and `"Brother LJ2650DN"`. The driver's own NickName and device ID name the real makers: `fxp265d.ppd` has NickName "Fuji Xerox DocuPrint P265 dw, $USING" and `1284DeviceID` "MFG:FX;CMD:PJL,PCL,PCLXL,URF;MDL:DocuPrint P265 dw;CLS:PRINTER;CID:FX Laser Type1;URF:...;"; `lnj2650d.ppd` has NickName "Lenovo LJ2650DN, $USING" and `1284DeviceID` "MFG:Lenovo;CMD:PJL,PCL,PCLXL;MDL:LJ2650DN;CLS:PRINTER;". The device IDs are already right and stay as they are.

Why `-DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_FLAGS_RELEASE=-O2`. At this commit, `CMakeLists.txt` defaults to `RelWithDebInfo` when no build type is given, which compiles with `-O2 -g`. The `-g` debug information puts the paths of the work folder (the source folder and the object files under `CMakeFiles/`) into the Filter. `Release` with its flags set to `-O2` keeps the optimisation level and drops `-g`. `CMakeLists.txt` removes `-DNDEBUG` from every build type, so assertions stay on as before. The flag is set in the build step, not by stripping the Filter afterwards, because stripping changes the file after the linker's ad-hoc signature of the arm64 part and breaks it.

At this commit, cmake writes `brlaser.drv` into the build folder and builds the target `rastertobrlaser` there (read in `CMakeLists.txt`). The `package_version` follows the version the fork gives itself in `CMakeLists.txt`.

Fields, all required except `maker_fixes`:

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
| `filter.version` | optional; whole numbers separated by dots, equal to `package_version` or a leading part of it |
| `build` | list of lists of strings; placeholders `{src}`, `{work}`, `{jobs}` only |
| `ppds` | `{"kind": "ppdc", "drv": <path in {work}, or a non-empty list of such paths>}` or `{"kind": "files", "glob": <pattern in {src}>, "exclude_names": [<file names>]}` |
| `exclude_rules` | list; each is `{"kind": "filter_not", "program": <name>, ...}`, `{"kind": "cups_compression_in", "values": [<int>...], ...}` or `{"kind": "model_name_in", "names": [<text>...], ...}`, where `...` is `"printer": <true or false>, "reason": <text>`, both required |
| `maker_fixes` | optional list, may be empty; each is exactly `{"source_file": <file name>, "manufacturer": <text>, "model_name": <text>, "reason": <text>}` |
| `hand_written` | list of relative paths in the Recipe_Folder; may be empty |

Rules for a Maker_Fix, checked in `recipe.load`:
- `source_file` is a file name: non-empty, no `/`. Two Maker_Fixes with one `source_file` are a stop.
- `manufacturer` and `model_name` are non-empty printable ASCII without `"`, because each is written into a quoted PPD string.
- `model_name` starts with `manufacturer` followed by a space.
- `model_name` is at most 31 characters, because it is also written as `*ShortNickName`, whose PPD limit is 31. "Fuji Xerox DocuPrint P265 dw" has 28, "Lenovo LJ2650DN" 15.
- `reason` is non-empty text.

Stop texts, in the style of the other recipe stops (positions from 1):
- `<recipe>: field "maker_fixes[<i>].model_name" must start with the manufacturer "<manufacturer>" and a space`
- `<recipe>: field "maker_fixes[<i>].model_name" must be at most 31 characters (the PPD limit for ShortNickName)`
- `<recipe>: field "maker_fixes[<i>].source_file" names <file>, like maker_fixes[<j>]`
- `<recipe>: field "maker_fixes[<i>].<field>" must be printable ASCII without '"'`
- `<recipe>: field "exclude_rules[<i>].printer" must be true or false`

Whether a `source_file` is among the Generated_Files is known only after `ppdc` or the glob, so `ppd.py` checks it (see "Settings files").

The Recipe `format` stays `1`. Only the Data_File `format` changes, to `2`.

`{src}` is the unpacked source, `{work}` is an empty build folder next to it, and `{jobs}` is `os.cpu_count()`. A `files` glob is matched with `fnmatch` on file names in one folder, without recursion.

`recipe.load` reads every `hand_written` file as bytes and keeps them in the `Recipe`. A file that is missing, is not a regular file, or cannot be read stops at `recipe` and names the path. Its content is checked later, in `ppd.py`.

The `https://` rule is checked only in `recipe.load`. Every command line path (`check` and `build`) goes through `recipe.load`. `source.py` takes a `Recipe` object and accepts any URL that `git` accepts; that is how tests use a `file://` repository (see Testing Strategy).

## Versions of our package

The installed Filter is `<install_base>-<filter version>`. The filter version is the optional `filter.version`, which must equal the package version or a leading part of it (`6.2.8` for package `6.2.8.1`), and is the package version when the field is absent. For brlaser 6.2.8 and 6.2.8.1 it is `rastertobrlaser-resurrect-6.2.8`. The settings file names do not carry the version.

Why: on 2 December 2026 package 6.2.8.1 installed its filter as `...-6.2.8.1` with the same component identifiers as 6.2.8, and the update removed `...-6.2.8`; a queue made with 6.2.8 then stopped every job (installer lessons file). A package that rebuilds or re-signs the same driver keeps the filter name.

When a later package version is installed over an earlier one of ours:
- the settings files `Resurrect-<id>-*.ppd.gz` and the files in `/Library/Printers/Resurrect/<id>/` are replaced, because they are ours and have the same names;
- the new Filter is added beside the earlier one, and the earlier Filter stays. A queue made earlier keeps its own copy of the settings file in CUPS, which still names the earlier Filter, so it keeps printing;
- a settings file that the earlier version had and the later one does not stays on disk. The installer has no scripts, so nothing removes it.

`SOURCE.txt` lists the paths of this version, says that earlier versions of ours may have left settings files beside them, and says that a queue made with an earlier version keeps printing only while the installed filter is the one it names. A file without our prefix and version, such as `rastertobrlaser-resurrect`, is never one of ours.

## Settings files

`ppd.py` treats a file as bytes, splits it into lines with their line endings kept, and decodes a value as Latin-1 only to read it. A main keyword line is `*Keyword: value` or `*Keyword option/text: value`. A quoted value may span several lines; those lines are kept as they are. The lines the builder rewrites (`*cupsFilter`, `*cupsFilter2`, `*NickName`, and `*Manufacturer`, `*ModelName` and `*ShortNickName` in a file with a Maker_Fix) must each be one complete line, otherwise it stops.

Read: `*ModelName`, `*Manufacturer`, `*NickName`, `*Product`, `*1284DeviceID`, every `*cupsFilter` and `*cupsFilter2` program (the last word of the quoted value), and every `cupsCompression <n>` anywhere in the file.

Order for each file:
1. Stop when `*ModelName`, `*Manufacturer` or `*NickName` is missing. This applies to Hand_Written_Files too.
2. Generated_Files only: apply the Exclude_Rules in Recipe order; the first that matches gives the reason, and the file is left out.
   - `filter_not`: matches when the file has no `*cupsFilter` or `*cupsFilter2` line, or when any of their programs differs from `program`.
   - `cups_compression_in`: matches when any `cupsCompression` value is one of `values`.
   - `model_name_in`: matches when the `*ModelName` value equals one of `names` exactly, as written in the file.
3. Maker_Fixes (Requirement 4.13): for each Maker_Fix in Recipe order, stop when no Generated_File has its `source_file` name, with `maker_fixes[<i>]: <file> is not a settings file made from the driver source`, and stop when that file was left out in step 2, with `maker_fixes[<i>]: <file> is left out by exclude_rules[<j>]`. A Hand_Written_File with that name does not count.
4. Every kept file: stop when it has no `*cupsFilter` or `*cupsFilter2` line, or when any program differs from the upstream program name (Requirement 4.4). A maintainer who wants such files left out adds a `filter_not` rule.
5. Rewrite: for a file with a Maker_Fix, the `*Manufacturer` line becomes `*Manufacturer: "<manufacturer>"` the `*ModelName` line becomes `*ModelName: "<model_name>"` and the `*ShortNickName` line becomes `*ShortNickName: "<model_name>"`, each with the line ending kept (Requirement 4.12). A file with a Maker_Fix and no `*ShortNickName` line gets none added. From here on, the file's manufacturer and model name are these new values. In `*cupsFilter` and `*cupsFilter2` lines the last word becomes the installed Filter name. The `*NickName` line becomes `*NickName: "<Manufacturer> <ModelName> (Resurrect)"`, without the manufacturer when `*ModelName` already starts with it followed by a space. Every other line, including `*1284DeviceID` and `*Product`, stays byte for byte.
6. Name: `Resurrect-<id>-<model>.ppd.gz`, where `<model>` is `*ModelName` with a leading `<Manufacturer> ` removed, every run of characters other than ASCII letters and digits replaced by one `-`, leading and trailing `-` removed. Two kept files with one name is a stop.
7. Gzip with `gzip.GzipFile(filename="", mtime=0, compresslevel=9)`, then `cupstestppd -W filters` on the result.

For the two brlaser Maker_Fixes, steps 5 and 6 give:

| Source file | `*Manufacturer` | `*ModelName` and `*ShortNickName` | `*NickName` ("Use") | `*Product` (unchanged) | Settings file |
|---|---|---|---|---|---|
| `fxp265d.ppd` | `Fuji Xerox` | `Fuji Xerox DocuPrint P265 dw` | `Fuji Xerox DocuPrint P265 dw (Resurrect)` | `(DocuPrint P265 dw)` | `Resurrect-brlaser-DocuPrint-P265-dw.ppd.gz` |
| `lnj2650d.ppd` | `Lenovo` | `Lenovo LJ2650DN` | `Lenovo LJ2650DN (Resurrect)` | `(LJ2650DN)` | `Resurrect-brlaser-LJ2650DN.ppd.gz` |

The naming rule is unchanged; applied to the new model name it removes the new manufacturer, so the file names are the ones the old values would have given. These values are worked out from the rules, not yet seen in a build.

Why `*ShortNickName` changes and `*Product` does not. In the current brlaser package, the expanded file `Resurrect-brlaser-DCP-1510-series.ppd.gz` holds `*Product: "(DCP-1510 series)"`, `*ModelName: "Brother DCP-1510 series"` and `*ShortNickName: "Brother DCP-1510 series"`. So `ppdc` writes `*ShortNickName` equal to the `*ModelName`, with the "Brother" prefix, and `*Product` as `(<model name without the maker>)`. Without the rewrite, the two fixed files would still say "Brother" in `*ShortNickName`. Their `*Product` holds no maker, so it is already right. The two `*Product` values in the table follow that pattern; they are worked out, not seen in a file.

Stop when no file is kept. The `ppdc` kind runs `ppdc -d <work>/ppdc-out <work>/<drv>` without `-I` (it found its include files that way on 28 November) and takes every `*.ppd` in `ppdc-out`.

`drv` may also be a list of paths (Requirement 4.14), for a driver whose settings files come from several `.drv` files. One path, written as text or as a list of one, works exactly as above, with the folder `ppdc-out`. With two or more, entry `<n>` (from 1) runs `ppdc -d <work>/ppdc-out-<n> <work>/<drv n>`, in list order, and the files of all entries are taken in that order, each entry's files sorted by name. Rules, checked in `recipe.load`: the list is not empty, each entry follows the path rules, and no entry appears twice. Stop texts: `<recipe>: field "ppds.drv" must be a path or a non-empty list of paths`, `<recipe>: field "ppds.drv[<i>]" names <path>, like ppds.drv[<j>]`, and, in `ppdfiles.py`, `<file> is made by both <drv j> and <drv i>`. A Maker_Fix `source_file` and an excluded entry's `source_file` stay plain file names, which the stop on a shared name keeps unique. The `brlaser` Recipe keeps its text form, so the file that built the published package stays as it is. The "Use" name in the Data_File is the rewritten `*NickName` value. The brlaser Recipe has no Hand_Written_File (see the installer lessons file).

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
- Last, the Filter's bytes are read (no command) and searched for the work folder path in each of its forms: the path as given, the path with links resolved (`/var` is a link to `/private/var`), and each of these without a leading `/private`. A match stops with `the filter <filter> contains the work folder path <form>; build it without debug information`.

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

Maker names changed in these settings files:
Resurrect-brlaser-DocuPrint-P265-dw.ppd.gz: *Manufacturer "Fuji Xerox", *ModelName "Fuji Xerox DocuPrint P265 dw". <reason>
Resurrect-brlaser-LJ2650DN.ppd.gz: *Manufacturer "Lenovo", *ModelName "Lenovo LJ2650DN". <reason>

Earlier versions of this package may have left /usr/libexec/cups/filter/rastertobrlaser-resurrect-<version>
and Resurrect-brlaser-*.ppd.gz files that this version does not list.
```

The "Maker names changed" block, with the blank line before it, is written only when the Recipe has a Maker_Fix. Its lines are in settings file name order; `<reason>` is the Maker_Fix `reason`.

## Package checks

`pkgcheck.py`, on the joined Package as written in the temporary output folder:

1. `pkgutil --expand <pkg> <work>/expanded`. Then (Requirement 5.13): in `<work>/expanded`, `xar --distribution --no-compress 'Payload$' -cf <work>/repacked.pkg Distribution <every other entry, sorted>`, which keeps only name, type, mode and data in the table of contents and stores each Payload as it is, `application/octet-stream`, like `productbuild` (without `--no-compress` xar gzips the Payload a second time and `pkgutil --payload-files` fails with "cpio read error: bad file format"), and `os.replace` onto `<pkg>`. `productbuild` writes the builder's user, group, uid and gid for each component's Bom and Payload into that compressed table, which no check of the expanded package sees; the published brlaser 6.2.8 and splix 2.0.2 packages had them. `xar --dump-toc=- -f <pkg>` must hold no `user`, `group`, `uid` or `gid` element, and neither the account name (`getpass.getuser()`), the host name (`socket.gethostname()` and its first part), `/Users/` nor `/private/var/`, compared without case; names under 3 characters are not searched. `pkgutil --expand <pkg> <work>/expanded-final` must give the same files with the same bytes as `<work>/expanded`. Every `Payload` entry of the table must have the encoding `application/octet-stream`, and `pkgutil --payload-files <pkg>` must succeed. The later steps read `<work>/expanded`. With `--same-files-as <earlier.pkg>`, after these checks: `pkgutil --expand-full` of both into `<work>/earlier-full` and `<work>/final-full`, then every file under each `<component>/Payload/` compared by path, mode and bytes; the first difference stops. The Data_File then holds `package.same_files_as`: [the SHA-256 of `<earlier.pkg>`]. `errors.run` takes `cwd` for the `xar` step and prints it as `$ (cd <folder> && <command>)`.
2. Components: stop if any path in `expanded` is named `Scripts`, or a component `PackageInfo` has a `<scripts>` element with children. Each `PackageInfo` must have `install-location` as staged and `overwrite-permissions="false"`.
3. Distribution, the file `expanded/Distribution`, which is what `productbuild` actually wrote:
   - `options/@hostArchitectures` contains `arm64`; `options/@require-scripts` is `false`; `options/@allow-external-scripts` is absent or `false`;
   - `allowed-os-versions/os-version` directly under the root, once, with `min="13.0"`;
   - no `script` element; no `search` with `type="script"`; no `onConclusionScript` attribute;
   - the attributes that may hold a script (`script`, `enabled`, `selected`, `visible`, `active`, `enable_anywhere`, `enable_currentUserHome`, `enable_localSystem`) are absent or exactly `true` or `false`.
4. `lsbom -p fmug <component>/Bom`. Folders (mode `40…`) are skipped. Entries whose last part starts with `._` are counted and skipped. Every other entry must have uid 0, gid 0, and the mode from the staging table.
5. The set of `<install location>/<path>` must equal the staged set.
6. When the count from step 4 is not 0, print `Payload: <n> "._" entries in the Bom. pkgbuild adds them for extended attributes of the staged files, each of size 0. They are reported, not an error.`

## Data file

`<out>/data.json`, UTF-8, keys sorted, two-space indent:

```json
{
  "format": 2,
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
              "hand_written": false, "maker_fix_reason": null},
             {"model_name": "Lenovo LJ2650DN", "manufacturer": "Lenovo",
              "use_name": "Lenovo LJ2650DN (Resurrect)",
              "settings_file": "Resurrect-brlaser-LJ2650DN.ppd.gz",
              "product": "...",
              "device_id": "MFG:Lenovo;CMD:PJL,PCL,PCLXL;MDL:LJ2650DN;CLS:PRINTER;",
              "hand_written": false,
              "maker_fix_reason": "The driver lists this printer under Brother. Its own name and maker are in the driver's NickName and device ID."}],
  "excluded": [{"model_name": "Brother Test Driver", "source_file": "br0000.ppd",
                "reason": "...", "printer": false}],
  "built_with": {"macos": "26.5.2", "builder": "1"}
}
```

Format 2 differs from format 1 only in two fields: `models[].maker_fix_reason` (the Maker_Fix `reason`, or `null`) and `excluded[].printer` (the `printer` flag of the Exclude_Rule that matched). For a model with a Maker_Fix, `model_name`, `manufacturer` and `use_name` are the rewritten values; `product` and `device_id` are read from the file as before. An excluded entry's `model_name` is the `*ModelName` as written in the source file. `product` and `device_id` are `null` when the file has none. `macos` comes from `platform.mac_ver()`. `builder` is `resurrect.builder.__version__`. `development_build` is `true` exactly when the prefix is `invalid.resurrect`. Lists are sorted: `installed` by path, `models` by `model_name`, `excluded` by `source_file`.

## Error Handling

Messages and exit status:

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
    1. cmake -S '{src}' -B '{work}' '-DCMAKE_OSX_ARCHITECTURES=arm64;x86_64' -DCMAKE_OSX_DEPLOYMENT_TARGET=11.0 -DCMAKE_POLICY_VERSION_MINIMUM=3.5 -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_FLAGS_RELEASE=-O2
    2. make -C '{work}' -j '{jobs}' rastertobrlaser
  Settings files: made by ppdc from brlaser.drv
  Exclude rules:
    - model_name_in Brother Test Driver, Brother Test Driver Duplex (not a printer): <reason>
  Maker fixes:
    - fxp265d.ppd: Fuji Xerox, Fuji Xerox DocuPrint P265 dw: <reason>
    - lnj2650d.ppd: Lenovo, Lenovo LJ2650DN: <reason>
  Hand-written settings files: none
```

For a `drv` list of two or more: `Settings files: made by ppdc from <drv 1>, <drv 2>, ...`. For the `files` kind: `Settings files: <glob> in the source, without <names>`. Each rule: `    - <kind> <program, values or names> (printer): <reason>` or `... (not a printer): <reason>`. Each Maker_Fix: `    - <source_file>: <manufacturer>, <model_name>: <reason>`. Without Maker_Fixes the line is `  Maker fixes: none`. Steps are shown with `shlex.join`, placeholders unreplaced.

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

## Testing Strategy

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
- **Requirement 3.7**: with fake tool outputs, a Filter whose bytes hold the work folder path, or its form with links resolved, stops with the exact text after all five commands; other temporary paths pass. With real `clang`, the synthetic filter built with `-g` stops at `filter check`. The brlaser Recipe's cmake step has `-DCMAKE_BUILD_TYPE=Release` and `-DCMAKE_CXX_FLAGS_RELEASE=-O2`, and no step has `-g`.
- **Requirement 5.4**: in the end-to-end package, the file name is `resurrect-<id>-<version>.pkg`, and each component `PackageInfo` and the `Distribution` carry the version.
- **Requirement 6.5**: after a faked successful build the work folder is gone; with `--keep-work` it is still there.
- **Hypothesis**: random JSON objects for the Recipe loader (loads, or one `Stop` at `recipe`); random PPD lines for `ppd.py` (lines that are not rewritten come out byte for byte; quoted values with spaces survive; the manufacturer is never doubled; file names contain only `[A-Za-z0-9-]`); random tar member names for the unpack check.
- **Maker_Fix property** (hypothesis, at least 100 examples): for any synthetic Generated_File and any Maker_Fix for it (manufacturer and model name of printable ASCII without `"`, the model name starting with the manufacturer and a space), the rewritten file has the same number of lines as the original, and the lines that differ are only `*Manufacturer`, `*ModelName`, `*ShortNickName`, `*NickName`, `*cupsFilter` and `*cupsFilter2` lines. The `*Manufacturer` line carries the Maker_Fix `manufacturer`, the `*ModelName` and `*ShortNickName` lines carry the Maker_Fix `model_name`, the `*Product` lines are unchanged, and the `*NickName` value is `<model_name> (Resurrect)` (Requirements 4.6, 4.12).
- **Maker_Fix examples**: the `fxp265d.ppd` and `lnj2650d.ppd` rows of the table in "Settings files" on synthetic files with the `ppdc` lines quoted there, `*ShortNickName` rewritten, `*1284DeviceID` and `*Product` unchanged; a `model_name` of 31 characters loads and one of 32 stops; a Maker_Fix for a file not among the Generated_Files, for an excluded file, and for a name only a Hand_Written_File has, each with its exact stop; each recipe stop of a Maker_Fix and of a missing or non-boolean `printer`, with its exact text (Requirements 1.10, 1.11, 4.13, 7.5).
- **Data_File format 2**: `format` is 2; a model with a Maker_Fix has its `maker_fix_reason`, every other model `null`; each excluded entry has the `printer` flag of its rule; `SOURCE.txt` holds the "Maker names changed" block only when there is a Maker_Fix; the `check` text lists the `printer` flags and the Maker_Fixes (Requirements 1.7, 5.6, 6.12).
- **End to end**: the synthetic driver through `clang`, `ppdc`, `pkgbuild`, `productbuild`, `pkgutil`, `lsbom`, each skipped with the missing tool named. Checks: `--out` holds exactly the three files; `data.json` paths equal the `lsbom` payload; SHA-256 values match; a stop halfway leaves no `--out` and keeps the work folder.
- **Minimum macOS**: with `installer` present, the synthetic package built with `min="13.0"` lists the current volume in `installer -volinfo -pkg`, and one built with `min="99.0"` does not. No `sudo`, nothing installed.
- `recipes/brlaser` is checked by `check` in a test, without fetching.
