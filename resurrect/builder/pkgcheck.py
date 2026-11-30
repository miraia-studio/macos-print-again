from __future__ import annotations
# Inspect the joined Package after productbuild wrote it (design.md,
# "Package checks"):
#   1. pkgutil --expand into <work folder>/expanded;
#   2. no Scripts entry, no <scripts> in a PackageInfo, install-location and
#      overwrite-permissions="false" in each PackageInfo;
#   3. the Distribution that productbuild actually wrote: architectures,
#      require-scripts, the minimum macOS, nothing that can hold a script;
#   4. lsbom -p fmug on each component Bom: owners and modes;
#   5. the payload paths equal the staged paths;
#   6. the "._" line.
#
# Every command goes through errors.run. Every problem raises
# Stop("package check", ...). Nothing here installs anything or uses sudo.
import os
import stat
import xml.etree.ElementTree as ET
from pathlib import Path, PurePosixPath
from typing import Dict, List, Set, Tuple

from resurrect.builder import errors
from resurrect.builder.errors import Stop
from resurrect.builder.package import MINIMUM_MACOS

STEP = "package check"

# Attributes of a Distribution that may hold JavaScript. Only the literal
# values below are allowed.
SCRIPT_ATTRIBUTES = (
    "script", "enabled", "selected", "visible", "active",
    "enable_anywhere", "enable_currentUserHome", "enable_localSystem",
)
LITERAL_VALUES = ("true", "false")

# The facts behind this line are in the installer lessons file, which the
# power does not ship, so the line itself names none of it.
DOT_UNDERSCORE_LINE = ('Payload: {n} "._" entries in the Bom. pkgbuild adds them '
                       'for extended attributes of the staged files, each of '
                       'size 0. They are reported, not an error.')


def expand(package: Path, work_folder: Path) -> Path:
    """Step 1: pkgutil --expand <pkg> <work folder>/expanded."""
    expanded = Path(work_folder) / "expanded"
    if os.path.lexists(expanded):
        raise Stop(STEP, f"{expanded} already exists")
    errors.run(["pkgutil", "--expand", str(package), str(expanded)], STEP)
    if not expanded.is_dir():
        raise Stop(STEP, f"pkgutil --expand did not write {expanded}")
    return expanded


def _parse(path: Path) -> ET.Element:
    try:
        return ET.parse(path).getroot()
    except (ET.ParseError, OSError) as exc:
        raise Stop(STEP, f"cannot read {path}: {exc}") from exc


def check_no_scripts_entry(expanded: Path) -> None:
    """Step 2, first part: no path in the expanded Package is named Scripts."""
    for folder, dirs, files in os.walk(expanded):
        for name in sorted(dirs + files):
            if name == "Scripts":
                raise Stop(STEP, f"the Package contains a Scripts entry: "
                                 f"{Path(folder) / name}")


def find_components(expanded: Path) -> Dict[str, Path]:
    """The component folders of the expanded Package, by identifier."""
    found: Dict[str, Path] = {}
    for entry in sorted(expanded.iterdir()):
        info_path = entry / "PackageInfo"
        if not entry.is_dir() or not info_path.is_file():
            continue
        identifier = _parse(info_path).get("identifier")
        if not identifier:
            raise Stop(STEP, f"{info_path} has no identifier attribute")
        if identifier in found:
            raise Stop(STEP, f"two components have the identifier {identifier}: "
                             f"{found[identifier]} and {entry}")
        found[identifier] = entry
    return found


def check_package_info(info_path: Path, location: str) -> None:
    """Step 2, second part: one component PackageInfo."""
    info = _parse(info_path)
    for scripts in info.iter("scripts"):
        if len(scripts):
            raise Stop(STEP, f"{info_path} has a <scripts> element with children")
    actual = info.get("install-location")
    if actual != location:
        raise Stop(STEP, f"{info_path} has install-location {actual!r}, "
                         f"expected {location!r}")
    overwrite = info.get("overwrite-permissions")
    if overwrite != "false":
        raise Stop(STEP, f'{info_path} has overwrite-permissions {overwrite!r}, '
                         'expected "false"')


def check_components(expanded: Path, result) -> Dict[str, Path]:
    """Match the expanded components to the staged ones by identifier and
    check each PackageInfo. Returns the folders by identifier."""
    found = find_components(expanded)
    staged = [c.identifier for c in result.components]
    missing = [i for i in staged if i not in found]
    extra = sorted(i for i in found if i not in staged)
    if missing:
        raise Stop(STEP, "the Package has no component " + ", ".join(missing))
    if extra:
        raise Stop(STEP, "the Package has an unexpected component " + ", ".join(extra))
    for component in result.components:
        check_package_info(found[component.identifier] / "PackageInfo",
                           component.location)
    return found


def check_distribution(path: Path) -> None:
    """Step 3: the Distribution as productbuild wrote it."""
    root = _parse(path)
    name = path.name

    options = root.findall("options")
    if not options:
        raise Stop(STEP, f"{name} has no options element")
    for element in options:
        archs = [a.strip() for a in (element.get("hostArchitectures") or "").split(",")]
        if "arm64" not in archs:
            raise Stop(STEP, f"{name} options/@hostArchitectures is "
                             f"{element.get('hostArchitectures')!r}, without arm64")
        if element.get("require-scripts") != "false":
            raise Stop(STEP, f"{name} options/@require-scripts is "
                             f"{element.get('require-scripts')!r}, not \"false\"")
        external = element.get("allow-external-scripts")
        if external is not None and external != "false":
            raise Stop(STEP, f"{name} options/@allow-external-scripts is "
                             f"{external!r}, not \"false\"")

    direct = root.findall("allowed-os-versions")
    anywhere = list(root.iter("allowed-os-versions"))
    if len(direct) != 1 or len(anywhere) != 1:
        raise Stop(STEP, f"{name} has {len(anywhere)} allowed-os-versions elements, "
                         f"{len(direct)} directly under the root; expected one, "
                         "directly under the root")
    versions = direct[0].findall("os-version")
    mins = [v.get("min") for v in versions]
    if mins != [MINIMUM_MACOS] or len(direct[0]) != 1:
        raise Stop(STEP, f"{name} allowed-os-versions has os-version min values "
                         f"{mins}, expected [{MINIMUM_MACOS!r}]")

    for element in root.iter():
        if element.tag == "script":
            raise Stop(STEP, f"{name} has a script element")
        if element.tag == "search" and element.get("type") == "script":
            raise Stop(STEP, f'{name} has a search element of type "script"')
        if "onConclusionScript" in element.attrib:
            raise Stop(STEP, f"{name} has an onConclusionScript attribute on "
                             f"<{element.tag}>")
        for attribute in SCRIPT_ATTRIBUTES:
            value = element.get(attribute)
            if value is not None and value not in LITERAL_VALUES:
                raise Stop(STEP, f"{name} <{element.tag}> has {attribute}={value!r}, "
                                 'which is not "true" or "false"')


def parse_bom_listing(text: str, bom: Path) -> List[Tuple[str, str, str, str]]:
    """The lines of `lsbom -p fmug`: path, octal mode, uid, gid, by tabs."""
    entries = []
    for line in text.splitlines():
        if not line:
            continue
        fields = line.split("\t")
        if len(fields) != 4:
            raise Stop(STEP, f"cannot read the lsbom line {line!r} of {bom}")
        entries.append((fields[0], fields[1], fields[2], fields[3]))
    return entries


def _payload_path(location: str, entry: str) -> str:
    relative = entry[2:] if entry.startswith("./") else entry.lstrip("/")
    return location.rstrip("/") + "/" + relative


def check_bom(bom: Path, location: str, modes: Dict[str, str]) -> Tuple[Set[str], int]:
    """Step 4 for one component: lsbom -p fmug <Bom>. Returns the installed
    paths (folders and "._" entries left out) and the count of "._" entries."""
    if not bom.is_file():
        raise Stop(STEP, f"the component has no Bom: {bom}")
    listing = errors.run(["lsbom", "-p", "fmug", str(bom)], STEP)
    text = listing.stdout.decode("utf-8", errors="replace")
    paths: Set[str] = set()
    dot_underscore = 0
    for entry, mode_text, uid, gid in parse_bom_listing(text, bom):
        try:
            mode = int(mode_text, 8)
        except ValueError:
            raise Stop(STEP, f"cannot read the mode {mode_text!r} of {entry} "
                             f"in {bom}") from None
        if stat.S_ISDIR(mode):
            continue
        if PurePosixPath(entry).name.startswith("._"):
            dot_underscore += 1
            continue
        path = _payload_path(location, entry)
        if uid != "0" or gid != "0":
            raise Stop(STEP, f"{path} is owned by {uid}/{gid} in the Package, "
                             "not 0/0")
        expected = modes.get(path)
        if expected is not None:
            if not stat.S_ISREG(mode):
                raise Stop(STEP, f"{path} is not a regular file in the Package "
                                 f"(mode {mode_text})")
            if format(stat.S_IMODE(mode), "o") != expected:
                raise Stop(STEP, f"{path} has mode {format(stat.S_IMODE(mode), 'o')} "
                                 f"in the Package, expected {expected}")
        paths.add(path)
    return paths, dot_underscore


def check_payload_set(actual: Set[str], expected: Set[str]) -> None:
    """Step 5: the payload paths equal the staged paths."""
    missing = sorted(expected - actual)
    extra = sorted(actual - expected)
    if missing or extra:
        lines = ["the payload differs from the staged files"]
        if missing:
            lines.append("Missing from the payload:")
            lines.extend("  " + p for p in missing)
        if extra:
            lines.append("Extra in the payload:")
            lines.extend("  " + p for p in extra)
        raise Stop(STEP, "\n".join(lines))


def check_package(result, work_folder) -> int:
    """Run every check on result.path (a package.PackageResult). Prints the
    "._" line when there are such entries and returns their count. Raises
    Stop("package check", ...) on the first problem."""
    expanded = expand(result.path, Path(work_folder))
    check_no_scripts_entry(expanded)
    folders = check_components(expanded, result)
    check_distribution(expanded / "Distribution")

    modes = {f.path: f.mode for f in result.installed}
    actual: Set[str] = set()
    dot_underscore = 0
    for component in result.components:
        paths, count = check_bom(folders[component.identifier] / "Bom",
                                 component.location, modes)
        actual |= paths
        dot_underscore += count
    check_payload_set(actual, set(modes))

    if dot_underscore:
        print(DOT_UNDERSCORE_LINE.format(n=dot_underscore), flush=True)
    return dot_underscore
