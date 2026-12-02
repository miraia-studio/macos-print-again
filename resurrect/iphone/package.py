from __future__ import annotations
# Package the signed app: one component in /Applications, not relocatable,
# no scripts, a minimum of macOS 13.0 and a title; the builder's repack and
# checks; productsign; data.json (iphone-printing design, "Build").
import os
import plistlib
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import List, Optional

from resurrect.builder import data as data_module
from resurrect.builder import errors
from resurrect.builder import package as driver_package
from resurrect.builder import pkgcheck, sign
from resurrect.builder.errors import Stop
from resurrect.builder.package import Component, Installed, PackageResult
from resurrect.iphone import __version__, compile as app_compile

STEP = "app package"
LOCATION = "/Applications"
FORMAT = 1
NOT_RELOCATABLE = "the component is relocatable; BundleIsRelocatable must be false"


def package_name(version: str) -> str:
    return f"printagain-iphone-sharing-{version}.pkg"


def identifier(prefix: str) -> str:
    return f"{prefix}.iphone-sharing.app"


def title(version: str) -> str:
    return f"{app_compile.APP_NAME} {version}"


def installed_files(stage: Path) -> List[Installed]:
    """Every file under the staged /Applications root, with its mode."""
    files = []
    for path in sorted(stage.rglob("*")):
        if path.is_file() and not path.is_symlink():
            mode = format(path.stat().st_mode & 0o777, "o")
            files.append(Installed(f"{LOCATION}/{path.relative_to(stage).as_posix()}", mode))
    return files


def edit_component_plist(path: Path) -> None:
    """BundleIsRelocatable false and BundleOverwriteAction upgrade for every
    bundle that pkgbuild --analyze listed."""
    try:
        entries = plistlib.loads(path.read_bytes())
    except (OSError, plistlib.InvalidFileException, ValueError) as exc:
        raise Stop(STEP, f"cannot read the component plist {path}: {exc}") from exc
    if not isinstance(entries, list) or not entries:
        raise Stop(STEP, f"the component plist {path} lists no bundle")
    for entry in entries:
        entry["BundleIsRelocatable"] = False
        entry["BundleOverwriteAction"] = "upgrade"
    path.write_bytes(plistlib.dumps(entries))


def check_not_relocatable(expanded: Path) -> None:
    """A relocatable bundle is listed as a <bundle> inside <relocate>; an
    empty <relocate/> means none is."""
    for info in expanded.glob("*/PackageInfo"):
        try:
            root = ET.parse(info).getroot()
        except (ET.ParseError, OSError) as exc:
            raise Stop(STEP, f"cannot read {info}: {exc}") from exc
        if any(len(element) for element in root.iter("relocate")):
            raise Stop(STEP, NOT_RELOCATABLE)


def make_package(app: Path, prefix: str, version: str, work_folder, out_dir,
                 sign_installer: Optional[str]) -> PackageResult:
    work_folder = Path(work_folder)
    stage = work_folder / "stage"
    stage.mkdir()
    os.chmod(stage, 0o755)
    shutil.copytree(app, stage / app.name, symlinks=True)

    plist = work_folder / "component.plist"
    errors.run(["pkgbuild", "--analyze", "--root", str(stage), str(plist)], STEP)
    edit_component_plist(plist)
    pkginfo = work_folder / "pkginfo.xml"
    pkginfo.write_text(driver_package.PKGINFO, encoding="utf-8")
    components = work_folder / "components"
    components.mkdir()
    component_pkg = components / "app.pkg"
    errors.run(["pkgbuild", "--root", str(stage), "--component-plist", str(plist),
                "--install-location", LOCATION, "--identifier", identifier(prefix),
                "--version", version, "--ownership", "recommended",
                "--info", str(pkginfo), str(component_pkg)], STEP)

    distribution = work_folder / "distribution.xml"
    errors.run(driver_package.synthesize_args([component_pkg], distribution), STEP)
    driver_package.rewrite_distribution(distribution, title=title(version))
    package = Path(out_dir) / package_name(version)
    errors.run(driver_package.productbuild_args(distribution, components, version, package),
               STEP)

    files = installed_files(stage)
    result = PackageResult(
        path=package, identifiers=[identifier(prefix)],
        components=[Component("app", identifier(prefix), stage, LOCATION, files)],
        installed=files, title=title(version))
    pkgcheck.check_package(result, work_folder)
    check_not_relocatable(work_folder / "expanded")
    if sign_installer is not None:
        sign.sign_package(package, sign_installer, work_folder)
    return result


def build_data(result: PackageResult, prefix: str, version: str, signed: bool,
               macos: Optional[str] = None) -> dict:
    package = data_module.file_facts(result.path)
    package.update({"signed": signed, "notarized": False, "identifier": identifier(prefix)})
    return {
        "format": FORMAT,
        "development_build": data_module.development_build(prefix),
        "app": {"name": app_compile.APP_NAME, "version": version,
                "bundle_id": app_compile.bundle_id(prefix)},
        "package": package,
        "installed": [{"path": f.path, "mode": f.mode} for f in result.installed],
        "built_with": {"macos": macos if macos is not None else data_module.macos_version(),
                       "builder": __version__},
    }


def write_data(data: dict, out_dir) -> Path:
    path = Path(out_dir) / data_module.DATA_FILE
    path.write_bytes(data_module.dumps(data).encode("utf-8"))
    return path


def summary(data: dict, out_dir) -> str:
    package = data["package"]
    lines = [f"Built {data['app']['name']} {data['app']['version']}.",
             f"Files in {out_dir}:",
             f"  {package['file']}  SHA-256 {package['sha256']}",
             f"  {data_module.DATA_FILE}",
             "Signed." if package["signed"] else "Not signed."]
    return "\n".join(lines) + "\n"
