from __future__ import annotations
# Run the Recipe's build steps and check the Filter they built.
#
# Folders: the work folder holds src/ (the unpacked Source_Archive, so {src}
# is <work folder>/src/<id>-<commit>, see source.py) and build/, which is
# {work}: an empty build folder next to src/. The Filter is looked for at
# {work}/<filter.built>.
#
# Every command goes through errors.run, which prints it first and never
# uses a shell.
import os
import re
from pathlib import Path
from typing import List, Sequence

from resurrect.builder import errors
from resurrect.builder.errors import Stop

BUILD = "build"
FILTER_CHECK = "filter check"

ARCHITECTURES = ("arm64", "x86_64")
ALLOWED_LIBRARY_PREFIXES = ("/usr/lib/", "/System/")
MINOS = "11.0"

BUILD_FOLDER = "build"

_PLACEHOLDER = re.compile(r"\{(src|work|jobs)\}")


def make_build_folder(work_folder) -> Path:
    """Create {work}, the empty folder <work folder>/build, and return it."""
    path = Path(work_folder) / BUILD_FOLDER
    try:
        path.mkdir(parents=True, exist_ok=False)
    except OSError as exc:
        raise Stop(BUILD, f"cannot create the build folder {path}: "
                          f"{exc.strerror or exc}") from exc
    return path


def jobs() -> str:
    """The value of {jobs}: os.cpu_count(), or 1 when it is unknown."""
    return str(os.cpu_count() or 1)


def expand(step: Sequence[str], src, work) -> List[str]:
    """Replace {src}, {work} and {jobs} in each argument of one step.

    Replacement is done in one pass, so a path that itself contains a
    placeholder text is not replaced again.
    """
    values = {"src": str(src), "work": str(work), "jobs": jobs()}
    return [_PLACEHOLDER.sub(lambda m: values[m.group(1)], arg) for arg in step]


def run_steps(recipe, src, work) -> None:
    """Run each build step of the Recipe in order. Raises Stop at "build"."""
    for step in recipe.build:
        errors.run(expand(step, src, work), BUILD, timeout=errors.BUILD_STEP_TIMEOUT)


def filter_path(recipe, work) -> Path:
    """Where the built Filter must be: {work}/<filter.built>."""
    return Path(work) / recipe.filter.built


def _text(data: bytes) -> str:
    return data.decode("utf-8", errors="replace")


def check_exists(path) -> None:
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise Stop(FILTER_CHECK, f"the filter {path} was not built")


def check_archs(path) -> None:
    result = errors.run(["lipo", "-archs", str(path)], FILTER_CHECK)
    listed = _text(result.stdout).split()
    missing = [a for a in ARCHITECTURES if a not in listed]
    if missing:
        shown = " ".join(listed) if listed else "nothing"
        raise Stop(
            FILTER_CHECK,
            f"lipo -archs lists {shown} for {path}; it must list arm64 and x86_64",
        )


def libraries(otool_l_output: str) -> List[str]:
    """The library paths in `otool -L` output: each line that starts with a
    tab, up to " (compatibility"."""
    found = []
    for line in otool_l_output.splitlines():
        if not line.startswith("\t"):
            continue
        name = line[1:].split(" (compatibility", 1)[0].strip()
        if name:
            found.append(name)
    return found


def check_libraries(path, arch: str) -> None:
    result = errors.run(["otool", "-arch", arch, "-L", str(path)], FILTER_CHECK)
    for library in libraries(_text(result.stdout)):
        if not library.startswith(ALLOWED_LIBRARY_PREFIXES):
            raise Stop(
                FILTER_CHECK,
                f"the {arch} part of {path} links against {library}, which is "
                f"outside /usr/lib/ and /System/",
            )


def minos_values(load_commands: str) -> List[str]:
    """The `minos` value of each LC_BUILD_VERSION in `otool -l` output."""
    values = []
    inside = False
    for line in load_commands.splitlines():
        words = line.split()
        if line.startswith("Load command"):
            inside = False
        elif words == ["cmd", "LC_BUILD_VERSION"]:
            inside = True
        elif inside and len(words) >= 1 and words[0] == "minos":
            values.append(" ".join(words[1:]))
            inside = False
    return values


def check_minos(path, arch: str) -> None:
    result = errors.run(["otool", "-arch", arch, "-l", str(path)], FILTER_CHECK)
    values = minos_values(_text(result.stdout))
    if not values:
        raise Stop(
            FILTER_CHECK,
            f"the {arch} part of {path} has no LC_BUILD_VERSION with minos",
        )
    for value in values:
        if value != MINOS:
            raise Stop(
                FILTER_CHECK,
                f"the {arch} part of {path} has minos {value or 'without a value'}; "
                f"it must be {MINOS}",
            )


def work_folder_forms(work_folder) -> List[str]:
    """The texts under which the work folder path can appear in a file: the
    path as given, the path with links resolved (/var is a link to
    /private/var), and each of these without a leading /private."""
    forms = []
    for form in (os.path.abspath(str(work_folder)),
                 os.path.realpath(str(work_folder))):
        candidates = [form]
        if form.startswith("/private/"):
            candidates.append(form[len("/private"):])
        for candidate in candidates:
            if candidate not in forms:
                forms.append(candidate)
    return forms


def check_no_work_folder(path, work_folder) -> None:
    """Stop if the bytes of the Filter contain the work folder path, for
    example from debug information or from __FILE__."""
    data = Path(path).read_bytes()
    for form in work_folder_forms(work_folder):
        if form.encode("utf-8") in data:
            raise Stop(
                FILTER_CHECK,
                f"the filter {path} contains the work folder path {form}; "
                "build it without debug information",
            )


def check_filter(path, work_folder) -> None:
    """Every Filter check from design.md. Raises Stop at "filter check"."""
    check_exists(path)
    check_archs(path)
    for arch in ARCHITECTURES:
        check_libraries(path, arch)
    for arch in ARCHITECTURES:
        check_minos(path, arch)
    check_no_work_folder(path, work_folder)
