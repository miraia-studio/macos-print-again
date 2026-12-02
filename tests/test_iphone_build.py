from __future__ import annotations

import plistlib
import re
import tempfile
import unittest
from pathlib import Path

from resurrect.builder.errors import Stop
from resurrect.builder.package import Installed, PackageResult
from resurrect.iphone import compile as app_compile
from resurrect.iphone import package as app_package

ROOT = Path(__file__).resolve().parent.parent
SOURCES = ROOT / "iphone" / "Sources"


class CompileArgsTests(unittest.TestCase):
    def test_swiftc_args(self):
        args = app_compile.swiftc_args("x86_64", "/tmp/out")
        self.assertEqual(args[:4], ["swiftc", "-O", "-target", "x86_64-apple-macos13.0"])
        self.assertEqual(args[4:6], ["-import-objc-header", str(SOURCES / "Bridge.h")])
        self.assertEqual(args[6], "-parse-as-library")
        self.assertEqual(args[7:11], [str(SOURCES / n) for n in
                                      ("Logic.swift", "Cups.swift", "Bonjour.swift", "App.swift")])
        self.assertEqual(args[11:], ["-lcups", "-framework", "SystemConfiguration", "-o", "/tmp/out"])

    def test_every_source_is_compiled(self):
        on_disk = sorted(p.name for p in SOURCES.glob("*.swift"))
        self.assertEqual(sorted(app_compile.SOURCES), on_disk)

    def test_info_plist(self):
        info = app_compile.info_plist("invalid.resurrect", "1.0")
        self.assertEqual(info["CFBundleIdentifier"], "invalid.resurrect.iphone-sharing")
        self.assertEqual(info["LSMinimumSystemVersion"], "13.0")
        self.assertEqual(info["CFBundleExecutable"], app_compile.EXECUTABLE)
        self.assertEqual(info["CFBundlePackageType"], "APPL")
        self.assertEqual(info["CFBundleShortVersionString"], "1.0")
        plistlib.loads(plistlib.dumps(info))


class PackageTests(unittest.TestCase):
    def test_names(self):
        self.assertEqual(app_package.package_name("1.0"), "printagain-iphone-sharing-1.0.pkg")
        self.assertEqual(app_package.identifier("invalid.resurrect"),
                         "invalid.resurrect.iphone-sharing.app")
        self.assertEqual(app_package.title("1.0"), "printagain iPhone Sharing 1.0")

    def test_component_plist_edit(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "component.plist"
            path.write_bytes(plistlib.dumps([{
                "BundleIsRelocatable": True, "BundleOverwriteAction": "",
                "RootRelativeBundlePath": "Synthetic.app"}]))
            app_package.edit_component_plist(path)
            entry = plistlib.loads(path.read_bytes())[0]
        self.assertIs(entry["BundleIsRelocatable"], False)
        self.assertEqual(entry["BundleOverwriteAction"], "upgrade")
        self.assertEqual(entry["RootRelativeBundlePath"], "Synthetic.app")

    def test_empty_component_plist_stops(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "component.plist"
            path.write_bytes(plistlib.dumps([]))
            with self.assertRaises(Stop):
                app_package.edit_component_plist(path)

    def relocate(self, inner):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "app.pkg"
            folder.mkdir()
            (folder / "PackageInfo").write_text(
                f'<pkg-info install-location="/Applications">{inner}</pkg-info>', encoding="utf-8")
            app_package.check_not_relocatable(Path(tmp))

    def test_empty_relocate_passes(self):
        self.relocate("<relocate/>")

    def test_relocatable_bundle_stops(self):
        with self.assertRaises(Stop) as caught:
            self.relocate('<relocate><bundle id="synthetic"/></relocate>')
        self.assertEqual(caught.exception.message, app_package.NOT_RELOCATABLE)

    def test_installed_files_and_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            stage = Path(tmp) / "stage"
            macos = stage / "Synthetic.app" / "Contents" / "MacOS"
            macos.mkdir(parents=True)
            (macos / "synthetic").write_bytes(b"x")
            (macos / "synthetic").chmod(0o755)
            (stage / "Synthetic.app" / "Contents" / "Info.plist").write_bytes(b"x")
            (stage / "Synthetic.app" / "Contents" / "Info.plist").chmod(0o644)
            files = app_package.installed_files(stage)
            self.assertEqual([(f.path, f.mode) for f in files], [
                ("/Applications/Synthetic.app/Contents/Info.plist", "644"),
                ("/Applications/Synthetic.app/Contents/MacOS/synthetic", "755")])
            pkg = Path(tmp) / "synthetic.pkg"
            pkg.write_bytes(b"synthetic package")
            result = PackageResult(path=pkg, identifiers=[], components=[],
                                   installed=files, title="t")
            data = app_package.build_data(result, "invalid.resurrect", "1.0", True, macos="26.0")
        self.assertEqual(data["format"], 1)
        self.assertIs(data["development_build"], True)
        self.assertEqual(data["app"], {"name": "printagain iPhone Sharing", "version": "1.0",
                                       "bundle_id": "invalid.resurrect.iphone-sharing"})
        self.assertEqual(set(data["package"]), {"file", "sha256", "size", "signed",
                                                "notarized", "identifier"})
        self.assertIs(data["package"]["signed"], True)
        self.assertIs(data["package"]["notarized"], False)
        self.assertEqual(data["installed"][1], {
            "path": "/Applications/Synthetic.app/Contents/MacOS/synthetic", "mode": "755"})


class SourceRulesTests(unittest.TestCase):
    """iphone-printing Requirement 6: the app starts no program, changes no
    queue or setting, and holds no address or home path."""

    FORBIDDEN = ["Process(", "NSTask", "posix_spawn", "system(", "lpadmin", "cupsctl",
                 "cupsAdd", "cupsSetServer", "cupsSetDests", "AuthorizationCreate",
                 "sudo", "/Users/", "python", "CUPS_ADD", "IPP_OP_CUPS_ADD",
                 "IPP_OP_PAUSE", "IPP_OP_CANCEL", "cupsCancel"]

    def test_no_forbidden_text(self):
        for path in sorted((ROOT / "iphone").rglob("*")):
            if not path.is_file() or path.suffix not in (".swift", ".h"):
                continue
            text = path.read_text(encoding="utf-8")
            for word in self.FORBIDDEN:
                # A whole name, not a member such as SwiftUI's .system(...).
                pattern = r"(?<![.\w])" + re.escape(word)
                self.assertIsNone(re.search(pattern, text, re.IGNORECASE),
                                  f"{path.name}: {word}")
            self.assertIsNone(re.search(r"\b\d{1,3}(\.\d{1,3}){3}\b", text), path.name)

    def test_pattern_catches_a_call(self):
        pattern = r"(?<![.\w])" + re.escape("system(")
        self.assertIsNotNone(re.search(pattern, 'let r = system("x")'))
        self.assertIsNone(re.search(pattern, ".font(.system(.body))"))


if __name__ == "__main__":
    unittest.main()
