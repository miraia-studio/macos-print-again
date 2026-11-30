from __future__ import annotations
# Settings files, command part: collect the Generated_Files (by ppdc or from
# the source), add the Hand_Written_Files, and check each gzipped file with
# cupstestppd. The pure part (read, decide, prepare) is in ppd.py.
#
# Folders: {src} is the unpacked source, {work} the build folder (see
# compile.py). ppdc writes into {work}/ppdc-out. The gzipped files are
# written into {work}/settings-check for cupstestppd.
#
# Every command goes through errors.run. Every problem raises
# Stop("settings files", ...).
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath
from typing import List, Tuple

from resurrect.builder import errors, ppd
from resurrect.builder.errors import Stop

STEP = ppd.STEP
PPDC_OUT = "ppdc-out"
CHECK_FOLDER = "settings-check"


def _read_bytes(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except OSError as exc:
        raise Stop(STEP, f"cannot read {path}: {exc.strerror or exc}") from exc


def _make_folder(path: Path) -> None:
    try:
        path.mkdir(parents=True, exist_ok=False)
    except OSError as exc:
        raise Stop(STEP, f"cannot create the folder {path}: "
                         f"{exc.strerror or exc}") from exc


def _regular(path: Path) -> bool:
    return not path.is_symlink() and path.is_file()


def from_ppdc(drv: str, work, out_name: str = PPDC_OUT) -> List[Tuple[str, bytes]]:
    """Run ``ppdc -d {work}/<out_name> {work}/<drv>`` (without -I) and return
    every *.ppd it wrote, sorted by file name, as (file name, bytes)."""
    work = Path(work)
    out = work / out_name
    if out.exists() or out.is_symlink():
        raise Stop(STEP, f"{out} already exists before ppdc runs")
    drv_path = work / drv
    if not _regular(drv_path):
        raise Stop(STEP, f"the ppdc source {drv_path} was not built")
    errors.run(["ppdc", "-d", str(out), str(drv_path)], STEP)
    if not out.is_dir():
        raise Stop(STEP, f"ppdc did not create {out}")
    names = sorted(p.name for p in out.iterdir()
                   if p.name.endswith(".ppd") and _regular(p))
    if not names:
        raise Stop(STEP, f"ppdc wrote no .ppd file into {out}")
    return [(name, _read_bytes(out / name)) for name in names]


def from_ppdc_list(drvs: List[str], work) -> List[Tuple[str, bytes]]:
    """One entry: from_ppdc into ppdc-out. Several: entry n into ppdc-out-<n>,
    in list order. A file name made by two entries is a stop."""
    if len(drvs) == 1:
        return from_ppdc(drvs[0], work)
    result: List[Tuple[str, bytes]] = []
    made_by = {}
    for n, drv in enumerate(drvs, start=1):
        for name, data in from_ppdc(drv, work, f"{PPDC_OUT}-{n}"):
            if name in made_by:
                raise Stop(STEP, f"{name} is made by both {made_by[name]} and {drv}")
            made_by[name] = drv
            result.append((name, data))
    return result


def from_files(glob: str, exclude_names: List[str], src) -> List[Tuple[str, bytes]]:
    """The regular files in one folder of {src} whose names match the name
    part of ``glob``, without ``exclude_names``, sorted. No recursion. Each
    is returned as (path relative to {src}, bytes)."""
    pure = PurePosixPath(glob)
    folder_part, pattern = pure.parent, pure.name
    folder = Path(src) / folder_part
    if not folder.is_dir() or folder.is_symlink():
        raise Stop(STEP, f"the folder {folder_part} of ppds.glob {glob} "
                         "is not in the source")
    names = sorted(
        p.name for p in folder.iterdir()
        if fnmatchcase(p.name, pattern) and p.name not in exclude_names
        and _regular(p)
    )
    if not names:
        raise Stop(STEP, f"ppds.glob {glob} matches no file in the source")
    result = []
    for name in names:
        shown = name if str(folder_part) == "." else f"{folder_part}/{name}"
        result.append((shown, _read_bytes(folder / name)))
    return result


def generated(recipe, src, work) -> List[Tuple[str, bytes]]:
    """The Generated_Files of the Recipe, as (name for messages, bytes)."""
    if recipe.ppds.kind == "ppdc":
        return from_ppdc_list(recipe.ppds.drv, work)
    if recipe.ppds.kind == "files":
        return from_files(recipe.ppds.glob, recipe.ppds.exclude_names, src)
    raise ValueError(f"unknown ppds kind: {recipe.ppds.kind}")


def collect(recipe, src, work) -> List[ppd.SettingsFile]:
    """Read every Generated_File, then every Hand_Written_File beside them.
    A Hand_Written_File is named by its path in the Recipe_Folder."""
    files = [ppd.read(name, data) for name, data in generated(recipe, src, work)]
    for item in recipe.hand_written:
        files.append(ppd.read(item.path, item.data, hand_written=True))
    return files


def check_gzipped(prepared: List[ppd.Prepared], work) -> None:
    """Write each gzipped file into {work}/settings-check and run
    ``cupstestppd -W filters`` on it. Stops with its output on failure."""
    folder = Path(work) / CHECK_FOLDER
    _make_folder(folder)
    for item in prepared:
        path = folder / item.file_name
        try:
            path.write_bytes(item.gz)
        except OSError as exc:
            raise Stop(STEP, f"cannot write {path}: {exc.strerror or exc}") from exc
        errors.run(["cupstestppd", "-W", "filters", str(path)], STEP,
                   show_stdout=True)


def prepare_settings(recipe, src, work) -> Tuple[List[ppd.Prepared], List[ppd.Excluded]]:
    """Collect, read, decide, rewrite, name, gzip and check every
    Settings_File. Returns the prepared files and the excluded models.
    Raises Stop at "settings files"."""
    files = collect(recipe, src, work)
    decision = ppd.decide(files, recipe.exclude_rules, recipe.upstream_program,
                          recipe.maker_fixes)
    prepared = ppd.prepare(decision.kept, recipe.id, recipe.installed_filter)
    check_gzipped(prepared, work)
    return prepared, decision.excluded
