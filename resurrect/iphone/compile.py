from __future__ import annotations
# Compile the app with swiftc for both architectures, join the halves with
# lipo, write the bundle, and check the program like the builder checks a
# filter, with a minimum of macOS 13.0 (iphone-printing design, "Build").
#
# Every command goes through resurrect.builder.errors.run. Problems raise
# Stop("app build", ...).
import os
import plistlib
import shutil
from pathlib import Path
from typing import List

from resurrect.builder import compile as filter_checks
from resurrect.builder import errors
from resurrect.builder.errors import Stop

STEP = "app build"
ROOT = Path(__file__).resolve().parents[2]
SOURCES_DIR = ROOT / "iphone" / "Sources"
SOURCES = ("Logic.swift", "Cups.swift", "Bonjour.swift", "App.swift")
HEADER = "Bridge.h"

APP_NAME = "printagain iPhone Sharing"
BUNDLE = APP_NAME + ".app"
EXECUTABLE = "printagain-iphone-sharing"
MINOS = "13.0"
ARCHITECTURES = filter_checks.ARCHITECTURES
LOCAL_NETWORK_TEXT = ("While you turn it on, printagain iPhone Sharing announces your "
                      "shared printer to iPhones on this network.")


def bundle_id(prefix: str) -> str:
    return f"{prefix}.iphone-sharing"


def swiftc_args(arch: str, out, sources_dir: Path = SOURCES_DIR) -> List[str]:
    return (["swiftc", "-O", "-target", f"{arch}-apple-macos{MINOS}",
             "-import-objc-header", str(sources_dir / HEADER), "-parse-as-library"]
            + [str(sources_dir / name) for name in SOURCES]
            + ["-lcups", "-framework", "SystemConfiguration", "-o", str(out)])


def info_plist(prefix: str, version: str) -> dict:
    return {
        "CFBundleDevelopmentRegion": "en",
        "CFBundleExecutable": EXECUTABLE,
        "CFBundleIdentifier": bundle_id(prefix),
        "CFBundleInfoDictionaryVersion": "6.0",
        "CFBundleName": APP_NAME,
        "CFBundleDisplayName": APP_NAME,
        "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": version,
        "CFBundleVersion": version,
        "LSMinimumSystemVersion": MINOS,
        "NSHighResolutionCapable": True,
        "NSPrincipalClass": "NSApplication",
        "NSLocalNetworkUsageDescription": LOCAL_NETWORK_TEXT,
        "NSBonjourServices": ["_ipps._tcp"],
    }


def check_program(path: Path, work_folder: Path) -> None:
    """Both architectures, libraries only under /usr/lib/ and /System/,
    minos 13.0 in both halves, and no home or work folder path inside."""
    filter_checks.check_exists(path)
    result = errors.run(["lipo", "-archs", str(path)], STEP)
    listed = result.stdout.decode("utf-8", errors="replace").split()
    if sorted(listed) != sorted(ARCHITECTURES):
        raise Stop(STEP, f"lipo -archs lists {' '.join(listed) or 'nothing'} for {path}; "
                         "it must list arm64 and x86_64")
    for arch in ARCHITECTURES:
        out = errors.run(["otool", "-arch", arch, "-L", str(path)], STEP).stdout
        for library in filter_checks.libraries(out.decode("utf-8", errors="replace")):
            if not library.startswith(filter_checks.ALLOWED_LIBRARY_PREFIXES):
                raise Stop(STEP, f"the {arch} part of {path} links against {library}, "
                                 "which is outside /usr/lib/ and /System/")
        out = errors.run(["otool", "-arch", arch, "-l", str(path)], STEP).stdout
        values = filter_checks.minos_values(out.decode("utf-8", errors="replace"))
        if values != [MINOS]:
            raise Stop(STEP, f"the {arch} part of {path} has minos {values}; it must be {MINOS}")
    data = path.read_bytes()
    forms = filter_checks.work_folder_forms(work_folder) + ["/Users/", str(ROOT)]
    for form in forms:
        if form.encode("utf-8") in data:
            raise Stop(STEP, f"the program {path} contains the path {form}")


def build_app(prefix: str, version: str, work_folder, out_dir) -> Path:
    """Compile, join, check and write <out_dir>/<BUNDLE>. Returns its path."""
    work_folder = Path(work_folder)
    halves = []
    for arch in ARCHITECTURES:
        half = work_folder / f"app-{arch}"
        errors.run(swiftc_args(arch, half), STEP, timeout=errors.BUILD_STEP_TIMEOUT)
        halves.append(str(half))
    program = work_folder / EXECUTABLE
    errors.run(["lipo", "-create", "-output", str(program)] + halves, STEP)
    check_program(program, work_folder)

    bundle = Path(out_dir) / BUNDLE
    if os.path.lexists(bundle):
        raise Stop(STEP, f"{bundle} already exists")
    macos = bundle / "Contents" / "MacOS"
    macos.mkdir(parents=True)
    for folder in (bundle, bundle / "Contents", macos):
        os.chmod(folder, 0o755)
    target = macos / EXECUTABLE
    shutil.copyfile(program, target)
    os.chmod(target, 0o755)
    plist = bundle / "Contents" / "Info.plist"
    plist.write_bytes(plistlib.dumps(info_plist(prefix, version), sort_keys=True))
    os.chmod(plist, 0o644)
    pkginfo = bundle / "Contents" / "PkgInfo"
    pkginfo.write_bytes(b"APPL????")
    os.chmod(pkginfo, 0o644)
    return bundle
