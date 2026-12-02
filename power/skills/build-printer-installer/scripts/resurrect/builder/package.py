from __future__ import annotations
# Stage the installed files, make one component per destination folder with
# pkgbuild, and join them with productbuild.
#
# Folders: everything here lives in the work folder root (the folder that
# holds src/ and build/, see compile.py), not in {work}, so staging never
# mixes with the build output:
#   <work folder>/stage/filter, stage/ppds, stage/docs   the component roots
#   <work folder>/pkginfo.xml                            given to pkgbuild --info
#   <work folder>/components/<part>.pkg                  the components
#   <work folder>/distribution.xml                       from productbuild --synthesize
# The joined Package is written into the output folder given by the caller
# (the temporary output folder, see design.md).
#
# Every command goes through errors.run. Every problem raises
# Stop("package", ...). Nothing here uses sudo or installs anything.
import os
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import List, Optional, Sequence

from resurrect.builder import errors
from resurrect.builder.errors import Stop

STEP = "package"

FILTER_LOCATION = "/usr/libexec/cups/filter"
PPDS_LOCATION = "/Library/Printers/PPDs/Contents/Resources"
DOCS_LOCATION_BASE = "/Library/Printers/Resurrect"

FOLDER_MODE = 0o755
FILTER_MODE = 0o755
FILE_MODE = 0o644

PARTS = ("filter", "ppds", "docs")
SOURCE_NOTE = "SOURCE.txt"
PKGINFO = '<pkg-info overwrite-permissions="false"/>\n'

# The oldest macOS the Package installs on (product.md).
MINIMUM_MACOS = "13.0"


@dataclass
class Installed:
    """One installed file: its absolute path and its mode as octal text."""

    path: str
    mode: str  # "755" or "644"


@dataclass
class Component:
    part: str  # "filter", "ppds" or "docs"
    identifier: str
    root: Path
    location: str
    files: List[Installed]


@dataclass
class PackageResult:
    path: Path  # the joined Package
    identifiers: List[str]  # filter, ppds, docs, in that order
    components: List[Component]
    installed: List[Installed]  # every installed file, sorted by path
    title: str = ""  # the Distribution <title>; empty means not checked


def package_name(recipe) -> str:
    return f"resurrect-{recipe.id}-{recipe.package_version}.pkg"


def docs_location(recipe) -> str:
    return f"{DOCS_LOCATION_BASE}/{recipe.id}"


def identifiers(recipe, prefix: str) -> List[str]:
    return [f"{prefix}.{recipe.id}.{part}" for part in PARTS]


def licence_name(recipe) -> str:
    """The licence file is installed under its own file name."""
    return PurePosixPath(recipe.licence.file).name


def _describe(exc: OSError) -> str:
    return str(exc.strerror or exc)


def _make_folder(path: Path) -> None:
    try:
        path.mkdir(parents=True, exist_ok=False)
        os.chmod(path, FOLDER_MODE)
    except OSError as exc:
        raise Stop(STEP, f"cannot create the folder {path}: {_describe(exc)}") from exc


def _write(path: Path, data: bytes, mode: int) -> None:
    try:
        path.write_bytes(data)
        os.chmod(path, mode)
    except OSError as exc:
        raise Stop(STEP, f"cannot write {path}: {_describe(exc)}") from exc


def _read(path: Path) -> bytes:
    if path.is_symlink() or not path.is_file():
        raise Stop(STEP, f"{path} is not a regular file")
    try:
        return path.read_bytes()
    except OSError as exc:
        raise Stop(STEP, f"cannot read {path}: {_describe(exc)}") from exc


def _mode_text(mode: int) -> str:
    return format(mode, "o")


def installed_paths(recipe, prepared: Sequence) -> List[Component]:
    """The three components with their files, before anything is written.
    Roots are filled in by stage(). Files inside each component are sorted."""
    filter_files = [Installed(f"{FILTER_LOCATION}/{recipe.installed_filter}",
                              _mode_text(FILTER_MODE))]
    ppd_files = [Installed(f"{PPDS_LOCATION}/{name}", _mode_text(FILE_MODE))
                 for name in sorted(p.file_name for p in prepared)]
    docs = docs_location(recipe)
    doc_files = [Installed(f"{docs}/{name}", _mode_text(FILE_MODE))
                 for name in sorted([licence_name(recipe), SOURCE_NOTE])]
    return [
        Component("filter", "", Path(), FILTER_LOCATION, filter_files),
        Component("ppds", "", Path(), PPDS_LOCATION, ppd_files),
        Component("docs", "", Path(), docs, doc_files),
    ]


def source_text(recipe, archive_name: str, archive_sha256: str,
                ids: Sequence[str], components: Sequence[Component],
                prepared: Sequence = ()) -> str:
    """The text of SOURCE.txt, in the layout of design.md. Installed files
    are listed by component (filter, settings files, documents), each
    component sorted. The "Maker names changed" block lists each prepared
    file with a Maker_Fix, in file name order, and is left out when there
    is none."""
    lines = [
        f"Driver: {recipe.id}",
        f"Source: {recipe.source}",
        f"Commit: {recipe.commit}",
        f"Licence: {recipe.licence.spdx} ({recipe.licence.file})",
        f"Package version: {recipe.package_version}",
        f"Source archive: {archive_name} SHA-256 {archive_sha256}",
        "Package identifiers: " + " ".join(ids),
        "",
        "Installed files:",
    ]
    for component in components:
        lines.extend(f.path for f in component.files)
    fixed = sorted((p for p in prepared if p.maker_fix_reason is not None),
                   key=lambda p: p.file_name)
    if fixed:
        lines += ["", "Maker names changed in these settings files:"]
        lines += [f'{p.file_name}: *Manufacturer "{p.manufacturer}", '
                  f'*ModelName "{p.model_name}". {p.maker_fix_reason}'
                  for p in fixed]
    lines += [
        "",
        "Earlier versions of this package may have left "
        f"Resurrect-{recipe.id}-*.ppd.gz files that this version does not list.",
        "A print queue made with an earlier version keeps printing only while "
        f"{FILTER_LOCATION}/{recipe.installed_filter} is the filter it names.",
    ]
    return "\n".join(lines) + "\n"


def stage(recipe, filter_path, prepared: Sequence, src, archive_name: str,
          archive_sha256: str, prefix: str, work_folder) -> List[Component]:
    """Write the three component roots under <work folder>/stage/ with the
    modes from tech.md. Returns the components with their identifiers."""
    if licence_name(recipe) == SOURCE_NOTE:
        raise Stop(STEP, f"the licence file {recipe.licence.file} has the name "
                         f"{SOURCE_NOTE}, which the builder writes itself")
    components = installed_paths(recipe, prepared)
    ids = identifiers(recipe, prefix)
    stage_root = Path(work_folder) / "stage"
    _make_folder(stage_root)
    for component, identifier in zip(components, ids):
        component.identifier = identifier
        component.root = stage_root / component.part
        _make_folder(component.root)

    filter_root, ppds_root, docs_root = (c.root for c in components)
    _write(filter_root / recipe.installed_filter, _read(Path(filter_path)), FILTER_MODE)
    for item in prepared:
        _write(ppds_root / item.file_name, item.gz, FILE_MODE)
    _write(docs_root / licence_name(recipe),
           _read(Path(src) / recipe.licence.file), FILE_MODE)
    note = source_text(recipe, archive_name, archive_sha256, ids, components,
                       prepared)
    _write(docs_root / SOURCE_NOTE, note.encode("utf-8"), FILE_MODE)
    return components


def pkgbuild_args(component: Component, version: str, pkginfo: Path,
                  output: Path) -> List[str]:
    return [
        "pkgbuild",
        "--root", str(component.root),
        "--install-location", component.location,
        "--identifier", component.identifier,
        "--version", version,
        "--ownership", "recommended",
        "--info", str(pkginfo),
        str(output),
    ]


def synthesize_args(component_pkgs: Sequence[Path], distribution: Path) -> List[str]:
    args = ["productbuild", "--synthesize"]
    for pkg in component_pkgs:
        args += ["--package", str(pkg)]
    return args + [str(distribution)]


def productbuild_args(distribution: Path, components_folder: Path,
                      version: str, output: Path) -> List[str]:
    # Without --version the joined Package has no <product version> in its
    # Distribution, only the component versions on the pkg-ref elements
    # (see the installer lessons file).
    return [
        "productbuild",
        "--distribution", str(distribution),
        "--package-path", str(components_folder),
        "--version", version,
        str(output),
    ]


def installer_title(recipe) -> str:
    """The name Installer shows: "Welcome to the <title> Installer"."""
    return f"printagain {recipe.id} {recipe.package_version}"


def edit_distribution(root: ET.Element, minimum: Optional[str] = None,
                      title: Optional[str] = None) -> None:
    """Add the minimum macOS element directly under installer-gui-script:
    <allowed-os-versions><os-version min="13.0"/></allowed-os-versions>.

    The placement was chosen after the check in the installer lessons file
    (task 8.3). `minimum` defaults to MINIMUM_MACOS, read at call time; tests
    pass another value. A distribution file that already has the element is
    a stop: productbuild --synthesize does not write one, so it would mean
    the file is not what the builder expects.
    """
    if minimum is None:
        minimum = MINIMUM_MACOS
    if root.tag != "installer-gui-script":
        raise Stop(STEP, f"the distribution file has the root element <{root.tag}>, "
                         "not <installer-gui-script>")
    if root.find(".//allowed-os-versions") is not None:
        raise Stop(STEP, "the distribution file already has an "
                         "allowed-os-versions element")
    if title is not None and root.find(".//title") is not None:
        raise Stop(STEP, "the distribution file already has a title element")
    allowed = ET.SubElement(root, "allowed-os-versions")
    ET.SubElement(allowed, "os-version", {"min": minimum})
    if title is not None:
        element = ET.Element("title")
        element.text = title
        root.insert(0, element)


def rewrite_distribution(path: Path, minimum: Optional[str] = None,
                         title: Optional[str] = None) -> None:
    """Parse the distribution file, apply edit_distribution, write it back."""
    try:
        tree = ET.parse(path)
    except (ET.ParseError, OSError) as exc:
        raise Stop(STEP, f"cannot read the distribution file {path}: {exc}") from exc
    edit_distribution(tree.getroot(), minimum, title)
    try:
        tree.write(path, encoding="utf-8", xml_declaration=True)
    except OSError as exc:
        raise Stop(STEP, f"cannot write {path}: {_describe(exc)}") from exc


def make_package(recipe, filter_path, prepared: Sequence, src,
                 archive_name: str, archive_sha256: str, prefix: str,
                 work_folder, out_dir) -> PackageResult:
    """Stage, make the three components, join them into
    <out_dir>/resurrect-<id>-<version>.pkg. Raises Stop at "package"."""
    work_folder = Path(work_folder)
    components = stage(recipe, filter_path, prepared, src, archive_name,
                       archive_sha256, prefix, work_folder)

    pkginfo = work_folder / "pkginfo.xml"
    _write(pkginfo, PKGINFO.encode("utf-8"), FILE_MODE)
    components_folder = work_folder / "components"
    _make_folder(components_folder)

    component_pkgs = []
    for component in components:
        output = components_folder / f"{component.part}.pkg"
        errors.run(pkgbuild_args(component, recipe.package_version, pkginfo, output),
                   STEP)
        component_pkgs.append(output)

    distribution = work_folder / "distribution.xml"
    errors.run(synthesize_args(component_pkgs, distribution), STEP)
    if not distribution.is_file():
        raise Stop(STEP, f"productbuild --synthesize did not write {distribution}")
    title = installer_title(recipe)
    rewrite_distribution(distribution, title=title)

    package = Path(out_dir) / package_name(recipe)
    errors.run(productbuild_args(distribution, components_folder,
                                 recipe.package_version, package), STEP)
    if not package.is_file():
        raise Stop(STEP, f"productbuild did not write {package}")

    installed = sorted((f for c in components for f in c.files), key=lambda f: f.path)
    return PackageResult(
        path=package,
        identifiers=[c.identifier for c in components],
        components=components,
        installed=installed,
        title=title,
    )
