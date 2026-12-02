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
import getpass
import os
import socket
import stat
import xml.etree.ElementTree as ET
from pathlib import Path, PurePosixPath
from typing import Dict, List, Optional, Set, Tuple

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


def expand(package: Path, work_folder: Path, name: str = "expanded") -> Path:
    """Step 1: pkgutil --expand <pkg> <work folder>/<name>."""
    expanded = Path(work_folder) / name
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


def check_distribution(path: Path, title: Optional[str] = None) -> None:
    """Step 3: the Distribution as productbuild wrote it. With ``title``,
    it must also hold exactly one <title> with that text."""
    root = _parse(path)
    name = path.name

    if title is not None:
        titles = list(root.iter("title"))
        if len(titles) != 1 or (titles[0].text or "") != title:
            raise Stop(STEP, f'the {name} has no title "{title}"')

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


# The table of contents of the joined package. productbuild writes the
# builder's account (user, group, uid, gid) for each component's Bom and
# Payload there; it is compressed, so no check of the expanded package sees
# it. The package is joined again with xar --distribution, which keeps only
# name, type, mode and data. --no-compress 'Payload$' stores each Payload
# as it is (application/octet-stream), as productbuild does; without it xar
# gzips it a second time and pkgutil --payload-files cannot read it.
TOC_OWNER_TAGS = ("user", "group", "uid", "gid")
REPACKED = "repacked.pkg"
PAYLOAD_ENCODING = "application/octet-stream"


def repack(package: Path, expanded: Path, work_folder: Path) -> None:
    """Join the expanded package again without owner fields and put it in
    place of ``package``: Distribution first, then every other entry."""
    names = ["Distribution"] + sorted(p.name for p in expanded.iterdir()
                                      if p.name != "Distribution")
    out = Path(work_folder) / REPACKED
    if os.path.lexists(out):
        raise Stop(STEP, f"{out} already exists")
    errors.run(["xar", "--distribution", "--no-compress", "Payload$", "-cf", str(out)]
               + names, STEP, cwd=expanded)
    if not out.is_file():
        raise Stop(STEP, f"xar did not write {out}")
    try:
        os.replace(out, package)
    except OSError as exc:
        raise Stop(STEP, f"cannot replace {package}: {exc.strerror or exc}") from exc


def _private_names() -> List[str]:
    names = []
    try:
        names.append(getpass.getuser())
    except Exception:  # no account name to look for
        pass
    host = socket.gethostname()
    names += [host, host.split(".")[0]]
    return [n for n in names if len(n) >= 3]


def check_toc(package: Path, names: Optional[List[str]] = None) -> None:
    """Stop when the package's table of contents has an owner entry, or
    holds the account name, the host name or a home path."""
    toc = errors.run(["xar", "--dump-toc=-", "-f", str(package)], STEP).stdout
    text = toc.decode("utf-8", errors="replace")
    try:
        root = ET.fromstring(toc)
    except ET.ParseError as exc:
        raise Stop(STEP, f"the table of contents of {package} is not XML: {exc}") from exc
    for entry in root.iter("file"):
        if entry.findtext("name") == "Payload":
            encoding = entry.find("data/encoding")
            style = encoding.get("style") if encoding is not None else None
            if style != PAYLOAD_ENCODING:
                raise Stop(STEP, f"a Payload in {package} is stored as {style}, "
                                 f"not {PAYLOAD_ENCODING}")
    for element in root.iter():
        if element.tag in TOC_OWNER_TAGS:
            raise Stop(STEP, f"the table of contents of {package} has a <{element.tag}> "
                             "entry; the package must not record who built it")
    for name in (_private_names() if names is None else names) + ["/Users/", "/private/var/"]:
        if name.lower() in text.lower():
            raise Stop(STEP, f"the table of contents of {package} contains "
                             "the account name, the host name or a home path")


def check_same_tree(first: Path, second: Path) -> None:
    """The repacked package must expand to exactly the same files."""
    def files(root: Path) -> Dict[str, bytes]:
        return {p.relative_to(root).as_posix(): p.read_bytes()
                for p in sorted(root.rglob("*")) if p.is_file()}
    if files(first) != files(second):
        raise Stop(STEP, f"{second} differs from {first}: joining the package "
                         "again changed its contents")


def _payload_files(root: Path) -> Dict[str, Tuple[int, bytes]]:
    """Every file under each component's Payload folder of a
    pkgutil --expand-full tree, as path -> (mode, bytes)."""
    found = {}
    for payload in sorted(root.glob("*/Payload")):
        for path in sorted(payload.rglob("*")):
            if path.is_file() and not path.is_symlink():
                rel = f"{payload.parent.name}/{path.relative_to(payload).as_posix()}"
                found[rel] = (stat.S_IMODE(path.stat().st_mode), path.read_bytes())
    return found


def same_files(earlier: Path, package: Path, work_folder: Path) -> None:
    """Stop unless every installed file of ``package`` has the same bytes
    and mode as in the ``earlier`` package, and no file is missing or extra
    (installer-builder Requirement 6.14)."""
    trees = []
    for pkg, name in ((earlier, "earlier-full"), (package, "final-full")):
        tree = Path(work_folder) / name
        if os.path.lexists(tree):
            raise Stop(STEP, f"{tree} already exists")
        errors.run(["pkgutil", "--expand-full", str(pkg), str(tree)], STEP)
        trees.append(_payload_files(tree))
    old, new = trees
    if not new:
        raise Stop(STEP, f"pkgutil --expand-full of {package} gave no installed files")
    differ = sorted(set(old) ^ set(new)) or sorted(k for k in new if new[k] != old[k])
    if differ:
        raise Stop(STEP, f"the installed files differ from {earlier}, "
                         f"first {differ[0]}")


def check_package(result, work_folder) -> int:
    """Run every check on result.path (a package.PackageResult). Prints the
    "._" line when there are such entries and returns their count. Raises
    Stop("package check", ...) on the first problem."""
    expanded = expand(result.path, Path(work_folder))
    repack(result.path, expanded, Path(work_folder))
    check_toc(result.path)
    errors.run(["pkgutil", "--payload-files", str(result.path)], STEP)
    check_same_tree(expanded, expand(result.path, Path(work_folder), "expanded-final"))
    check_no_scripts_entry(expanded)
    folders = check_components(expanded, result)
    check_distribution(expanded / "Distribution", getattr(result, "title", None) or None)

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
