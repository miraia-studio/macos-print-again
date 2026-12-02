from __future__ import annotations

import contextlib
import io
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from hypothesis import given, strategies as st

from resurrect import system
from resurrect.builder import __main__ as main_module
from resurrect.builder import data as data_module
from resurrect.builder import package, pkgcheck, sign
from resurrect.builder.errors import Stop

# Synthetic identity names; no real certificate has them.
APP_ID = "Developer ID Application: Synthetic Person (SYNTH00000)"
PKG_ID = "Developer ID Installer: Synthetic Person (SYNTH00000)"

DISPLAY_RUNTIME = (
    "Executable=/tmp/synthetic/filter\n"
    "Identifier=filter\n"
    "Format=Mach-O universal (x86_64 arm64)\n"
    "CodeDirectory v=20500 size=900 flags=0x10000(runtime) hashes=20+7 location=embedded\n"
    "Authority=Developer ID Application: Synthetic Person (SYNTH00000)\n"
)
DISPLAY_NO_RUNTIME = DISPLAY_RUNTIME.replace("flags=0x10000(runtime)", "flags=0x0(none)")

CHECK_SIGNED = (
    "Package \"signed.pkg\":\n"
    "   Status: signed by a developer certificate issued by Apple for distribution\n"
    "   Signed with a trusted timestamp on: 2026-12-02 21:00:00 +0000\n"
    "   Certificate Chain:\n"
    "    1. Developer ID Installer: Synthetic Person (SYNTH00000)\n"
    "       Expires: 2028-01-01 00:00:00 +0000\n"
    "       SHA256 Fingerprint:\n"
    "           00 11 22 33 44 55 66 77 88 99 AA BB CC DD EE FF 00 11 22 33 44 55\n"
    "       ------------------------------------------------------------------------\n"
    "    2. Developer ID Certification Authority\n"
    "       Expires: 2031-09-17 00:00:00 +0000\n"
    "    3. Apple Root CA\n"
)


def _ok(stdout=b"", stderr=b""):
    return system.CommandResult(args=(), returncode=0, stdout=stdout, stderr=stderr)


class Recorder:
    def __init__(self, display=DISPLAY_RUNTIME, check=CHECK_SIGNED, fail=None):
        self.calls = []
        self.display = display
        self.check = check
        self.fail = fail

    def __call__(self, args, timeout, cwd=None):
        args = list(args)
        self.calls.append(args)
        if self.fail and args[:len(self.fail)] == self.fail:
            return system.CommandResult(args=tuple(args), returncode=1, stdout=b"",
                                        stderr=b"synthetic failure\n")
        if args[:2] == ["codesign", "--display"]:
            return _ok(stderr=self.display.encode())
        if args[0] == "productsign":
            Path(args[-1]).write_bytes(b"signed synthetic")
        if args[:2] == ["pkgutil", "--check-signature"]:
            return _ok(stdout=self.check.encode())
        return _ok()


class SignProgramTests(unittest.TestCase):
    def run_sign(self, recorder):
        with mock.patch("resurrect.system.run", recorder), \
                contextlib.redirect_stdout(io.StringIO()):
            sign.sign_program("/tmp/synthetic/filter", APP_ID)

    def test_commands_in_order(self):
        recorder = Recorder()
        self.run_sign(recorder)
        self.assertEqual(recorder.calls, [
            ["codesign", "--force", "--sign", APP_ID, "--options", "runtime",
             "--timestamp", "/tmp/synthetic/filter"],
            ["codesign", "--verify", "--strict", "/tmp/synthetic/filter"],
            ["codesign", "--display", "--verbose=2", "/tmp/synthetic/filter"],
        ])

    def test_no_runtime_stops(self):
        with self.assertRaises(Stop) as caught:
            self.run_sign(Recorder(display=DISPLAY_NO_RUNTIME))
        self.assertEqual(caught.exception.step, "sign")
        self.assertEqual(caught.exception.message,
                         "the signed program /tmp/synthetic/filter has no hardened runtime flag")

    def test_failing_codesign_stops_at_sign(self):
        with self.assertRaises(Stop) as caught:
            self.run_sign(Recorder(fail=["codesign", "--force"]))
        self.assertEqual(caught.exception.step, "sign")
        self.assertIn("exited with status 1", caught.exception.message)
        self.assertIn("synthetic failure", caught.exception.message)

    def test_has_runtime(self):
        self.assertTrue(sign.has_runtime(DISPLAY_RUNTIME))
        self.assertTrue(sign.has_runtime(DISPLAY_RUNTIME.replace("(runtime)", "(adhoc,runtime)")))
        self.assertFalse(sign.has_runtime(DISPLAY_NO_RUNTIME))
        self.assertFalse(sign.has_runtime("Identifier=runtime\n"))

    @given(st.text(alphabet=st.characters(blacklist_categories=("Cs",),
                                          blacklist_characters="\x00"), min_size=1))
    def test_identity_is_one_argument(self, identity):
        args = sign.codesign_args("/tmp/f", identity)
        self.assertEqual(args[3], identity)
        self.assertEqual(len(args), 8)
        args = sign.productsign_args("/tmp/a.pkg", identity, "/tmp/b.pkg")
        self.assertEqual(args[2], identity)
        self.assertEqual(len(args), 6)


class SignPackageTests(unittest.TestCase):
    def test_signed_file_replaces_package(self):
        with tempfile.TemporaryDirectory() as tmp:
            pkg = Path(tmp) / "synthetic.pkg"
            pkg.write_bytes(b"unsigned synthetic")
            recorder = Recorder()
            with mock.patch("resurrect.system.run", recorder), \
                    contextlib.redirect_stdout(io.StringIO()):
                sign.sign_package(pkg, PKG_ID, tmp)
            self.assertEqual(pkg.read_bytes(), b"signed synthetic")
            self.assertFalse((Path(tmp) / "signed.pkg").exists())
        self.assertEqual(recorder.calls, [
            ["productsign", "--sign", PKG_ID, "--timestamp", str(pkg),
             str(Path(tmp) / "signed.pkg")],
            ["pkgutil", "--check-signature", str(Path(tmp) / "signed.pkg")],
        ])

    def test_not_developer_id_stops_and_keeps_package(self):
        with tempfile.TemporaryDirectory() as tmp:
            pkg = Path(tmp) / "synthetic.pkg"
            pkg.write_bytes(b"unsigned synthetic")
            recorder = Recorder(check="Package \"signed.pkg\":\n   Status: no signature\n")
            with mock.patch("resurrect.system.run", recorder), \
                    contextlib.redirect_stdout(io.StringIO()), \
                    self.assertRaises(Stop) as caught:
                sign.sign_package(pkg, PKG_ID, tmp)
            self.assertEqual(pkg.read_bytes(), b"unsigned synthetic")
        self.assertTrue(caught.exception.message.startswith(
            "pkgutil --check-signature does not show "))
        self.assertIn("Status: no signature", caught.exception.message)

    def test_developer_id_signed(self):
        self.assertTrue(sign.developer_id_signed(CHECK_SIGNED))
        self.assertFalse(sign.developer_id_signed(
            CHECK_SIGNED.replace("Developer ID Installer:", "Apple Development:")))
        self.assertFalse(sign.developer_id_signed(
            CHECK_SIGNED.replace("for distribution", "for development")))
        self.assertFalse(sign.developer_id_signed(
            CHECK_SIGNED.replace("2. Developer ID Certification Authority",
                                 "2. Some Other Authority")))


class TitleTests(unittest.TestCase):
    SYNTH = '<installer-gui-script minSpecVersion="1"><options/></installer-gui-script>'

    def test_title_first_child(self):
        root = ET.fromstring(self.SYNTH)
        package.edit_distribution(root, title="printagain synthetic 1.0")
        self.assertEqual(root[0].tag, "title")
        self.assertEqual(root[0].text, "printagain synthetic 1.0")

    def test_no_title_when_not_given(self):
        root = ET.fromstring(self.SYNTH)
        package.edit_distribution(root)
        self.assertIsNone(root.find("title"))

    def test_existing_title_stops(self):
        root = ET.fromstring(self.SYNTH.replace("<options/>", "<title>x</title><options/>"))
        with self.assertRaises(Stop) as caught:
            package.edit_distribution(root, title="printagain synthetic 1.0")
        self.assertEqual(caught.exception.message,
                         "the distribution file already has a title element")

    def test_installer_title(self):
        recipe = SimpleNamespace(id="synthetic", package_version="2.1")
        self.assertEqual(package.installer_title(recipe), "printagain synthetic 2.1")

    def test_check_distribution_title(self):
        from tests.test_builder_pkgcheck import DISTRIBUTION
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "Distribution"
            path.write_text(DISTRIBUTION, encoding="utf-8")
            pkgcheck.check_distribution(path)
            with self.assertRaises(Stop) as caught:
                pkgcheck.check_distribution(path, "printagain synthetic 2.1")
            self.assertEqual(caught.exception.message,
                             'the Distribution has no title "printagain synthetic 2.1"')
            path.write_text(DISTRIBUTION.replace(
                "<options", "<title>printagain synthetic 2.1</title><options", 1),
                encoding="utf-8")
            pkgcheck.check_distribution(path, "printagain synthetic 2.1")


class BuildOrderTests(unittest.TestCase):
    """build_recipe calls the signing steps in the order of tech.md."""

    def run_build(self, sign_application=None, sign_installer=None):
        order = []

        def rec(name, value=None):
            def fn(*args, **kwargs):
                order.append(name)
                return value
            return fn

        result = SimpleNamespace(path=Path("/tmp/synthetic.pkg"))
        patches = [
            mock.patch.object(main_module.source, "ensure_commit", rec("fetch")),
            mock.patch.object(main_module.source, "make_archive",
                              rec("archive", (Path("/tmp/a.tar.gz"), "0" * 64))),
            mock.patch.object(main_module.source, "unpack", rec("unpack", Path("/tmp/src"))),
            mock.patch.object(main_module.source, "check_licence", rec("licence")),
            mock.patch.object(main_module.compile_module, "make_build_folder",
                              rec("build folder", Path("/tmp/work"))),
            mock.patch.object(main_module.compile_module, "run_steps", rec("build")),
            mock.patch.object(main_module.compile_module, "check_filter", rec("filter check")),
            mock.patch.object(main_module.sign, "sign_program", rec("codesign")),
            mock.patch.object(main_module.ppdfiles, "prepare_settings",
                              rec("settings", ([], []))),
            mock.patch.object(main_module.package_module, "make_package",
                              rec("package", result)),
            mock.patch.object(main_module.pkgcheck, "check_package", rec("package check", 0)),
            mock.patch.object(main_module.sign, "sign_package", rec("productsign")),
            mock.patch.object(main_module.data_module, "build_data", rec("data", {})),
            mock.patch.object(main_module.data_module, "write_data", rec("write", Path("/tmp/d"))),
            mock.patch.object(main_module.data_module, "summary_text", rec("summary", "")),
        ]
        with contextlib.ExitStack() as stack:
            for p in patches:
                stack.enter_context(p)
            build_data = main_module.data_module.build_data
            options = main_module.BuildOptions(
                cache=None, yes=True, prefix="invalid.resurrect", work_folder=Path("/tmp/w"),
                temp_out=Path("/tmp/o"), shown_out="out",
                sign_application=sign_application, sign_installer=sign_installer)
            recipe = SimpleNamespace(filter=SimpleNamespace(built="f"))
            with mock.patch.object(main_module.data_module, "build_data",
                                   mock.Mock(side_effect=build_data)) as spy:
                main_module.build_recipe(recipe, options)
                signed = spy.call_args.kwargs["signed"]
        return order, signed

    def test_unsigned_runs_no_signing(self):
        order, signed = self.run_build()
        self.assertNotIn("codesign", order)
        self.assertNotIn("productsign", order)
        self.assertFalse(signed)

    def test_signed_order(self):
        order, signed = self.run_build(APP_ID, PKG_ID)
        self.assertLess(order.index("filter check"), order.index("codesign"))
        self.assertLess(order.index("codesign"), order.index("package"))
        self.assertLess(order.index("package check"), order.index("productsign"))
        self.assertLess(order.index("productsign"), order.index("data"))
        self.assertTrue(signed)

    def test_installer_without_application_stops(self):
        with tempfile.TemporaryDirectory() as tmp, \
                contextlib.redirect_stdout(io.StringIO()), \
                mock.patch("sys.stderr", new_callable=io.StringIO) as err:
            status = main_module.main(["build", str(Path(tmp) / "recipe"),
                                       "--sign-installer", PKG_ID])
        self.assertEqual(status, 1)
        self.assertEqual(err.getvalue(),
                         "Stopped at start: --sign-installer needs --sign-application: "
                         "Apple does not notarize a package holding an unsigned program.\n")


if __name__ == "__main__":
    unittest.main()
