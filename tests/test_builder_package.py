from __future__ import annotations
# Tests for resurrect/builder/package.py.
#
# MakePackageTest uses a fake system.run that writes the files pkgbuild and
# productbuild would write. RealPackageTest runs the real pkgbuild,
# productbuild and pkgutil --expand on a synthetic driver in a temporary
# folder. Nothing is installed, no sudo, no network.
import contextlib
import io
import os
import shutil
import stat
import tempfile
import unittest
import xml.etree.ElementTree as ET
from dataclasses import replace
from pathlib import Path
from unittest import mock

from resurrect import system
from resurrect.builder import package
from resurrect.builder.errors import Stop
from resurrect.builder.ppd import Prepared
from resurrect.builder.recipe import Licence
from tests.synthetic_git import DRIVER_DIR, synthetic_recipe

COMMIT = "0123456789abcdef0123456789abcdef01234567"
VERSION = "2.1"
PREFIX = "invalid.resurrect"
ARCHIVE = f"synthetic-{COMMIT}.tar.gz"
ARCHIVE_SHA = "ab" * 32
FILTER_NAME = f"synthetic-filter-resurrect-{VERSION}"

SYNTHESIZED = (
    '<?xml version="1.0" encoding="utf-8"?>\n'
    '<installer-gui-script minSpecVersion="1">\n'
    '    <options customize="never" require-scripts="false" '
    'hostArchitectures="x86_64,arm64"/>\n'
    '</installer-gui-script>\n'
)


def prepared(name, model):
    return Prepared(
        source=f"{model}.ppd", hand_written=False, file_name=name,
        use_name=f"Synthetic {model} (Resurrect)", model_name=f"Synthetic {model}",
        manufacturer="Synthetic", product=None, device_id=None,
        data=b"*PPD-Adobe: \"4.3\"\n", gz=f"synthetic gz {model}".encode())


PREPARED = [
    prepared("Resurrect-synthetic-SyntheticModel-Two.ppd.gz", "SyntheticModel Two"),
    prepared("Resurrect-synthetic-SyntheticModel-One.ppd.gz", "SyntheticModel One"),
]


def recipe(**overrides):
    overrides.setdefault("package_version", VERSION)
    return synthetic_recipe("file:///synthetic", COMMIT, **overrides)


class FakePackager:
    """Stands in for system.run: records calls and writes the output files."""

    def __init__(self):
        self.calls = []
        self.distribution_seen = None  # the file as productbuild --distribution got it

    def __call__(self, args, timeout):
        args = list(args)
        self.calls.append(args)
        if args[:2] == ["productbuild", "--distribution"]:
            self.distribution_seen = Path(args[2]).read_text(encoding="utf-8")
        output = Path(args[-1])
        if args[:2] == ["productbuild", "--synthesize"]:
            output.write_text(SYNTHESIZED, encoding="utf-8")
        else:
            output.write_bytes(b"synthetic package")
        return system.CommandResult(args=tuple(args), returncode=0,
                                    stdout=b"", stderr=b"")


class Folders(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="synthetic-package-")
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name).resolve()
        self.src = self.tmp / "work" / "src" / "synthetic"
        self.src.mkdir(parents=True)
        (self.src / "COPYING-synthetic").write_bytes(b"synthetic licence text\n")
        self.filter = self.tmp / "work" / "build" / "synthetic-filter"
        self.filter.parent.mkdir()
        self.filter.write_bytes(b"synthetic filter binary")
        self.work = self.tmp / "work"
        self.out = self.tmp / "out"
        self.out.mkdir()


class MakePackageTest(Folders):
    def setUp(self):
        super().setUp()
        old = os.umask(0o077)
        self.addCleanup(os.umask, old)

    def make(self, r=None, files=PREPARED):
        fake = FakePackager()
        with mock.patch("resurrect.system.run", fake), \
                contextlib.redirect_stdout(io.StringIO()):
            try:
                result = package.make_package(
                    r or recipe(), self.filter, files, self.src, ARCHIVE,
                    ARCHIVE_SHA, PREFIX, self.work, self.out)
            except Stop as stop:
                result = stop
        return result, fake

    def mode(self, path):
        return stat.S_IMODE(os.stat(path).st_mode)

    def test_staged_files_and_modes(self):
        result, _ = self.make()
        self.assertNotIsInstance(result, Stop)
        stage = self.work / "stage"
        expected = {
            "filter": {FILTER_NAME: 0o755},
            "ppds": {"Resurrect-synthetic-SyntheticModel-One.ppd.gz": 0o644,
                     "Resurrect-synthetic-SyntheticModel-Two.ppd.gz": 0o644},
            "docs": {"COPYING-synthetic": 0o644, "SOURCE.txt": 0o644},
        }
        self.assertEqual(sorted(p.name for p in stage.iterdir()),
                         ["docs", "filter", "ppds"])
        self.assertEqual(self.mode(stage), 0o755)
        for part, files in expected.items():
            root = stage / part
            self.assertEqual(self.mode(root), 0o755, part)
            found = {p.name: self.mode(p) for p in root.iterdir()}
            self.assertEqual(found, files, part)
        self.assertEqual((stage / "filter" / FILTER_NAME).read_bytes(),
                         b"synthetic filter binary")
        self.assertEqual((stage / "ppds" / PREPARED[0].file_name).read_bytes(),
                         PREPARED[0].gz)
        self.assertEqual((stage / "docs" / "COPYING-synthetic").read_bytes(),
                         b"synthetic licence text\n")
        self.assertEqual((self.work / "pkginfo.xml").read_text(),
                         '<pkg-info overwrite-permissions="false"/>\n')

    def test_source_text(self):
        self.make()
        text = (self.work / "stage" / "docs" / "SOURCE.txt").read_text(encoding="utf-8")
        self.assertEqual(text, (
            "Driver: synthetic\n"
            "Source: file:///synthetic\n"
            f"Commit: {COMMIT}\n"
            "Licence: synthetic-licence (COPYING-synthetic)\n"
            "Package version: 2.1\n"
            f"Source archive: {ARCHIVE} SHA-256 {ARCHIVE_SHA}\n"
            "Package identifiers: invalid.resurrect.synthetic.filter "
            "invalid.resurrect.synthetic.ppds invalid.resurrect.synthetic.docs\n"
            "\n"
            "Installed files:\n"
            f"/usr/libexec/cups/filter/{FILTER_NAME}\n"
            "/Library/Printers/PPDs/Contents/Resources/"
            "Resurrect-synthetic-SyntheticModel-One.ppd.gz\n"
            "/Library/Printers/PPDs/Contents/Resources/"
            "Resurrect-synthetic-SyntheticModel-Two.ppd.gz\n"
            "/Library/Printers/Resurrect/synthetic/COPYING-synthetic\n"
            "/Library/Printers/Resurrect/synthetic/SOURCE.txt\n"
            "\n"
            "Earlier versions of this package may have left "
            "Resurrect-synthetic-*.ppd.gz files that this version does not list.\n"
            "A print queue made with an earlier version keeps printing only while "
            f"/usr/libexec/cups/filter/{FILTER_NAME} is the filter it names.\n"
        ))

    def test_source_text_with_maker_fixes(self):  # 5.6
        reason = "synthetic: the driver lists these under another maker"
        fixed = [
            replace(prepared("Resurrect-synthetic-Zed.ppd.gz", "Zed"),
                    manufacturer="Other Maker", model_name="Other Maker Zed",
                    maker_fix_reason=reason),
            PREPARED[0],
            replace(prepared("Resurrect-synthetic-Alpha.ppd.gz", "Alpha"),
                    manufacturer="Third", model_name="Third Alpha",
                    maker_fix_reason=reason + " too"),
        ]
        self.make(files=fixed)
        text = (self.work / "stage" / "docs" / "SOURCE.txt").read_text(encoding="utf-8")
        self.assertIn(
            "/Library/Printers/Resurrect/synthetic/SOURCE.txt\n"
            "\n"
            "Maker names changed in these settings files:\n"
            'Resurrect-synthetic-Alpha.ppd.gz: *Manufacturer "Third", '
            f'*ModelName "Third Alpha". {reason} too\n'
            'Resurrect-synthetic-Zed.ppd.gz: *Manufacturer "Other Maker", '
            f'*ModelName "Other Maker Zed". {reason}\n'
            "\n"
            "Earlier versions of this package may have left ", text)
        self.assertEqual(text.count("Maker names changed"), 1)

    def test_source_text_without_maker_fixes_has_no_block(self):  # 5.6
        self.make()
        text = (self.work / "stage" / "docs" / "SOURCE.txt").read_text(encoding="utf-8")
        self.assertNotIn("Maker names changed", text)

    def test_command_argument_lists(self):
        result, fake = self.make()
        w = str(self.work)
        locations = {
            "filter": "/usr/libexec/cups/filter",
            "ppds": "/Library/Printers/PPDs/Contents/Resources",
            "docs": "/Library/Printers/Resurrect/synthetic",
        }
        expected = [
            ["pkgbuild", "--root", f"{w}/stage/{part}",
             "--install-location", location,
             "--identifier", f"invalid.resurrect.synthetic.{part}",
             "--version", VERSION, "--ownership", "recommended",
             "--info", f"{w}/pkginfo.xml", f"{w}/components/{part}.pkg"]
            for part, location in locations.items()
        ]
        expected.append(["productbuild", "--synthesize",
                         "--package", f"{w}/components/filter.pkg",
                         "--package", f"{w}/components/ppds.pkg",
                         "--package", f"{w}/components/docs.pkg",
                         f"{w}/distribution.xml"])
        expected.append(["productbuild", "--distribution", f"{w}/distribution.xml",
                         "--package-path", f"{w}/components", "--version", VERSION,
                         f"{self.out}/resurrect-synthetic-2.1.pkg"])
        self.assertEqual(fake.calls, expected)
        self.assertEqual(result.path, self.out / "resurrect-synthetic-2.1.pkg")
        self.assertEqual(result.identifiers, [
            "invalid.resurrect.synthetic.filter", "invalid.resurrect.synthetic.ppds",
            "invalid.resurrect.synthetic.docs"])

    def test_distribution_given_to_productbuild_has_the_minimum(self):
        result, fake = self.make()
        self.assertNotIsInstance(result, Stop)
        root = ET.fromstring(fake.distribution_seen)
        allowed = root.findall("allowed-os-versions")
        self.assertEqual(len(allowed), 1)
        self.assertEqual([(v.tag, v.attrib) for v in allowed[0]],
                         [("os-version", {"min": "13.0"})])

    def test_commands_are_printed(self):
        fake = FakePackager()
        out = io.StringIO()
        with mock.patch("resurrect.system.run", fake), contextlib.redirect_stdout(out):
            package.make_package(recipe(), self.filter, PREPARED, self.src, ARCHIVE,
                                 ARCHIVE_SHA, PREFIX, self.work, self.out)
        lines = out.getvalue().splitlines()
        self.assertEqual(len(lines), 5)
        self.assertTrue(all(line.startswith("$ ") for line in lines))

    def test_installed_list(self):
        result, _ = self.make()
        self.assertEqual([(f.path, f.mode) for f in result.installed], [
            ("/Library/Printers/PPDs/Contents/Resources/"
             "Resurrect-synthetic-SyntheticModel-One.ppd.gz", "644"),
            ("/Library/Printers/PPDs/Contents/Resources/"
             "Resurrect-synthetic-SyntheticModel-Two.ppd.gz", "644"),
            ("/Library/Printers/Resurrect/synthetic/COPYING-synthetic", "644"),
            ("/Library/Printers/Resurrect/synthetic/SOURCE.txt", "644"),
            (f"/usr/libexec/cups/filter/{FILTER_NAME}", "755"),
        ])

    def test_licence_named_source_txt_stops(self):
        (self.src / "docs").mkdir()
        (self.src / "docs" / "SOURCE.txt").write_bytes(b"synthetic\n")
        r = recipe(licence=Licence(spdx="synthetic-licence", file="docs/SOURCE.txt"))
        result, fake = self.make(r)
        self.assertIsInstance(result, Stop)
        self.assertEqual(result.step, "package")
        self.assertEqual(result.message,
                         "the licence file docs/SOURCE.txt has the name SOURCE.txt, "
                         "which the builder writes itself")
        self.assertEqual(fake.calls, [])
        self.assertFalse((self.work / "stage").exists())

    def test_failing_pkgbuild_stops_at_package(self):
        def failing(args, timeout):
            return system.CommandResult(args=tuple(args), returncode=1,
                                        stdout=b"", stderr=b"pkgbuild: synthetic error\n")
        with mock.patch("resurrect.system.run", failing), \
                contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(Stop) as caught:
                package.make_package(recipe(), self.filter, PREPARED, self.src,
                                     ARCHIVE, ARCHIVE_SHA, PREFIX, self.work, self.out)
        self.assertEqual(caught.exception.step, "package")
        self.assertTrue(caught.exception.message.startswith("pkgbuild --root "))
        self.assertTrue(caught.exception.message.endswith(
            "exited with status 1\nLast lines of its error output:\n"
            "pkgbuild: synthetic error"))


class EditDistributionTest(unittest.TestCase):
    def edited(self, text=SYNTHESIZED, minimum=None):
        root = ET.fromstring(text)
        package.edit_distribution(root, minimum)
        return root

    def test_element_once_directly_under_the_root(self):
        root = self.edited()
        self.assertEqual(package.MINIMUM_MACOS, "13.0")
        self.assertEqual(len(root.findall(".//allowed-os-versions")), 1)
        allowed = root.findall("allowed-os-versions")
        self.assertEqual(len(allowed), 1)
        self.assertEqual(allowed[0].attrib, {})
        self.assertEqual([(v.tag, v.attrib) for v in allowed[0]],
                         [("os-version", {"min": "13.0"})])
        self.assertIsNone(root.find("volume-check"))

    def test_nothing_else_changed(self):
        original = ET.fromstring(SYNTHESIZED)
        root = self.edited()
        self.assertEqual(root.attrib, original.attrib)
        others = [child for child in root if child.tag != "allowed-os-versions"]
        self.assertEqual([(c.tag, c.attrib) for c in others],
                         [(c.tag, c.attrib) for c in original])
        self.assertEqual(root.get("minSpecVersion"), "1")

    def test_other_minimum_for_tests(self):
        root = self.edited(minimum="99.0")
        self.assertEqual(root.find("allowed-os-versions/os-version").get("min"), "99.0")

    def test_existing_element_stops(self):
        text = SYNTHESIZED.replace(
            "</installer-gui-script>",
            '<allowed-os-versions><os-version min="10.9"/></allowed-os-versions>'
            "</installer-gui-script>")
        with self.assertRaises(Stop) as caught:
            self.edited(text)
        self.assertEqual(caught.exception.step, "package")
        self.assertEqual(caught.exception.message,
                         "the distribution file already has an "
                         "allowed-os-versions element")

    def test_other_root_stops(self):
        with self.assertRaises(Stop) as caught:
            self.edited('<synthetic-root/>')
        self.assertEqual(caught.exception.message,
                         "the distribution file has the root element "
                         "<synthetic-root>, not <installer-gui-script>")


INTEGRATION_TOOLS = ("clang", "pkgbuild", "productbuild", "pkgutil", "lsbom")


def missing_tool(tools=INTEGRATION_TOOLS):
    for tool in tools:
        if shutil.which(tool) is None:
            return tool
    return None


def build_synthetic_filter(path: Path) -> None:
    result = system.run(
        ["clang", "-arch", "arm64", "-arch", "x86_64",
         "-mmacosx-version-min=11.0", "-o", str(path),
         str(DRIVER_DIR / "synthetic-filter.c")], timeout=120)
    if result.returncode != 0:
        raise AssertionError(result.stderr.decode("utf-8", "replace"))


@unittest.skipIf(missing_tool() is not None,
                 f"needs {missing_tool()}, which is not installed")
class RealPackageTest(Folders):
    """The real pkgbuild and productbuild on a synthetic driver, then
    pkgutil --expand and lsbom on the result. Nothing is installed."""

    def setUp(self):
        super().setUp()
        self.filter.unlink()
        build_synthetic_filter(self.filter)
        with contextlib.redirect_stdout(io.StringIO()):
            self.result = package.make_package(
                recipe(), self.filter, PREPARED, self.src, ARCHIVE, ARCHIVE_SHA,
                PREFIX, self.work, self.out)
        self.expanded = self.tmp / "expanded"
        result = system.run(["pkgutil", "--expand", str(self.result.path),
                             str(self.expanded)], timeout=120)
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", "replace"))

    def test_file_name_carries_the_version(self):
        self.assertEqual(self.result.path, self.out / "resurrect-synthetic-2.1.pkg")
        self.assertTrue(self.result.path.is_file())

    def test_installed_filter_carries_the_version(self):
        filter_path = f"/usr/libexec/cups/filter/{FILTER_NAME}"
        self.assertTrue(filter_path.endswith("-" + VERSION))
        self.assertIn(filter_path, [f.path for f in self.result.installed])
        result = system.run(["lsbom", "-s", "-f",
                             str(self.expanded / "filter.pkg" / "Bom")], timeout=60)
        self.assertEqual(result.returncode, 0)
        entries = [line for line in result.stdout.decode().splitlines()
                   if not Path(line).name.startswith("._")]
        self.assertEqual(entries, [f"./{FILTER_NAME}"])

    def test_every_component_carries_the_version(self):
        for part in package.PARTS:
            info = ET.parse(self.expanded / f"{part}.pkg" / "PackageInfo").getroot()
            self.assertEqual(info.get("version"), VERSION, part)
            self.assertEqual(info.get("identifier"),
                             f"invalid.resurrect.synthetic.{part}", part)

    def test_distribution_carries_the_version(self):
        root = ET.parse(self.expanded / "Distribution").getroot()
        products = root.findall("product")
        self.assertEqual([p.get("version") for p in products], [VERSION])
        versions = {ref.get("id"): ref.get("version")
                    for ref in root.findall("pkg-ref") if ref.get("version")}
        self.assertEqual(versions, {
            f"invalid.resurrect.synthetic.{part}": VERSION for part in package.PARTS})

    def test_distribution_carries_the_minimum(self):
        root = ET.parse(self.expanded / "Distribution").getroot()
        versions = [v.get("min") for v in root.findall("allowed-os-versions/os-version")]
        self.assertEqual(versions, ["13.0"])


MINIMUM_TOOLS = ("clang", "pkgbuild", "productbuild", "installer")


@unittest.skipIf(missing_tool(MINIMUM_TOOLS) is not None,
                 f"needs {missing_tool(MINIMUM_TOOLS)}, which is not installed")
class RealMinimumTest(Folders):
    """The real installer -volinfo on synthetic packages. Only -volinfo is
    used: it lists the volumes a package can go on and installs nothing.
    No -target, no sudo."""

    def setUp(self):
        super().setUp()
        self.filter.unlink()
        build_synthetic_filter(self.filter)

    def volumes(self, minimum):
        work = self.tmp / f"work-{minimum}"
        out = self.tmp / f"out-{minimum}"
        work.mkdir()
        out.mkdir()
        with mock.patch.object(package, "MINIMUM_MACOS", minimum), \
                contextlib.redirect_stdout(io.StringIO()):
            result = package.make_package(
                recipe(), self.filter, PREPARED, self.src, ARCHIVE, ARCHIVE_SHA,
                PREFIX, work, out)
        run = system.run(["installer", "-volinfo", "-pkg", str(result.path)],
                         timeout=120)
        self.assertEqual(run.returncode, 0, run.stderr.decode("utf-8", "replace"))
        return [line.strip() for line in run.stdout.decode("utf-8", "replace").splitlines()]

    def test_minimum_13_lists_the_current_volume(self):
        self.assertIn("/", self.volumes("13.0"))

    def test_minimum_99_does_not_list_the_current_volume(self):
        self.assertNotIn("/", self.volumes("99.0"))


if __name__ == "__main__":
    unittest.main()
