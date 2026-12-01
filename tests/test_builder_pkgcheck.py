from __future__ import annotations
# Tests for resurrect/builder/pkgcheck.py.
#
# The fake tests build a synthetic expanded Package (PackageInfo and
# Distribution as pkgbuild and productbuild write them) when the fake
# system.run sees `pkgutil --expand`, and return recorded `lsbom -p fmug`
# text for each Bom. RealPackageCheckTest makes a synthetic Package with the
# real tools and checks it. Nothing is installed, no sudo, no network.
import contextlib
import io
import shlex
import tempfile
import unittest
from pathlib import Path
from typing import Callable, Dict, Optional
from unittest import mock

from resurrect import system
from resurrect.builder import package, pkgcheck
from resurrect.builder.errors import Stop
from tests import test_builder_package as pkgtests

VERSION = pkgtests.VERSION
FILTER_NAME = pkgtests.FILTER_NAME
PREFIX = "invalid.resurrect.synthetic"
FILTER_ID = f"{PREFIX}.filter"
PPDS_ID = f"{PREFIX}.ppds"
DOCS_ID = f"{PREFIX}.docs"
FILTER_PATH = f"/usr/libexec/cups/filter/{FILTER_NAME}"
PPD_ONE = "Resurrect-synthetic-SyntheticModel-One.ppd.gz"
PPD_TWO = "Resurrect-synthetic-SyntheticModel-Two.ppd.gz"
PPDS = "/Library/Printers/PPDs/Contents/Resources"
DOCS = "/Library/Printers/Resurrect/synthetic"

LOCATIONS = {
    "filter": "/usr/libexec/cups/filter",
    "ppds": PPDS,
    "docs": DOCS,
}

PACKAGE_INFO = (
    '<?xml version="1.0" encoding="utf-8"?>\n'
    '<pkg-info overwrite-permissions="false" format-version="2" '
    'identifier="{identifier}" version="2.1" install-location="{location}" '
    'auth="root">\n'
    '    <payload numberOfFiles="2" installKBytes="1"/>\n'
    '    <bundle-version/>\n'
    '    <upgrade-bundle/>\n'
    '    <update-bundle/>\n'
    '    <atomic-update-bundle/>\n'
    '    <strict-identifier/>\n'
    '    <relocate/>\n'
    '</pkg-info>\n'
)

DISTRIBUTION = (
    '<?xml version="1.0" encoding="utf-8"?>\n'
    '<installer-gui-script minSpecVersion="1">\n'
    f'    <pkg-ref id="{FILTER_ID}"/>\n'
    f'    <pkg-ref id="{PPDS_ID}"/>\n'
    f'    <pkg-ref id="{DOCS_ID}"/>\n'
    '    <options customize="never" require-scripts="false" '
    'hostArchitectures="x86_64,arm64"/>\n'
    '    <choices-outline>\n'
    '        <line choice="default">\n'
    f'            <line choice="{FILTER_ID}"/>\n'
    f'            <line choice="{PPDS_ID}"/>\n'
    f'            <line choice="{DOCS_ID}"/>\n'
    '        </line>\n'
    '    </choices-outline>\n'
    '    <choice id="default"/>\n'
    f'    <choice id="{FILTER_ID}" visible="false">\n'
    f'        <pkg-ref id="{FILTER_ID}"/>\n'
    '    </choice>\n'
    f'    <choice id="{PPDS_ID}" visible="false">\n'
    f'        <pkg-ref id="{PPDS_ID}"/>\n'
    '    </choice>\n'
    f'    <choice id="{DOCS_ID}" visible="false">\n'
    f'        <pkg-ref id="{DOCS_ID}"/>\n'
    '    </choice>\n'
    f'    <pkg-ref id="{FILTER_ID}" version="2.1" onConclusion="none">#filter.pkg</pkg-ref>\n'
    f'    <pkg-ref id="{PPDS_ID}" version="2.1" onConclusion="none">#ppds.pkg</pkg-ref>\n'
    f'    <pkg-ref id="{DOCS_ID}" version="2.1" onConclusion="none">#docs.pkg</pkg-ref>\n'
    '    <allowed-os-versions>\n'
    '        <os-version min="13.0"/>\n'
    '    </allowed-os-versions>\n'
    '    <product version="2.1"/>\n'
    '</installer-gui-script>\n'
)

MINIMUM = ('    <allowed-os-versions>\n'
           '        <os-version min="13.0"/>\n'
           '    </allowed-os-versions>\n')
OPTIONS = ('<options customize="never" require-scripts="false" '
           'hostArchitectures="x86_64,arm64"/>')
END = '</installer-gui-script>\n'

# Recorded `lsbom -p fmug` text, in the form the real tool prints.
BOMS = {
    "filter": f".\t40755\t0\t0\n./{FILTER_NAME}\t100755\t0\t0\n",
    "ppds": (f".\t40755\t0\t0\n./{PPD_ONE}\t100644\t0\t0\n"
             f"./{PPD_TWO}\t100644\t0\t0\n"),
    "docs": (".\t40755\t0\t0\n./COPYING-synthetic\t100644\t0\t0\n"
             "./SOURCE.txt\t100644\t0\t0\n"),
}

DOT_LINE = ('Payload: {n} "._" entries in the Bom. pkgbuild adds them for '
            'extended attributes of the staged files, each of size 0. They are '
            'reported, not an error.')


def package_result(path: Path) -> package.PackageResult:
    components = package.installed_paths(pkgtests.recipe(), pkgtests.PREPARED)
    for component in components:
        component.identifier = f"{PREFIX}.{component.part}"
    installed = sorted((f for c in components for f in c.files), key=lambda f: f.path)
    return package.PackageResult(path=path, identifiers=[c.identifier for c in components],
                                 components=components, installed=installed)


# A table of contents as xar --distribution writes it: name, type, mode
# and data only. Synthetic.
CLEAN_TOC = """<?xml version="1.0" encoding="UTF-8"?>
<xar><toc><creation-time>2026-01-01T00:00:00</creation-time>
<file id="1"><name>Distribution</name><type>file</type><mode>0644</mode></file>
<file id="2"><name>filter.pkg</name><type>directory</type><mode>0755</mode>
<file id="3"><name>Payload</name><type>file</type><mode>0644</mode>
<data><encoding style="application/octet-stream"/></data></file></file>
</toc></xar>"""


class FakeTools:
    """Stands in for system.run. `pkgutil --expand` writes the synthetic
    expanded folder; `lsbom -p fmug <bom>` returns the recorded text for the
    component the Bom is in."""

    def __init__(self, distribution: str = DISTRIBUTION,
                 infos: Optional[Dict[str, str]] = None,
                 boms: Optional[Dict[str, str]] = None,
                 extra: Optional[Callable[[Path], None]] = None):
        self.distribution = distribution
        self.infos = {part: PACKAGE_INFO.format(identifier=f"{PREFIX}.{part}",
                                                location=location)
                      for part, location in LOCATIONS.items()}
        self.infos.update(infos or {})
        self.boms = dict(BOMS)
        self.boms.update(boms or {})
        self.extra = extra
        self.toc = CLEAN_TOC
        self.calls = []

    def __call__(self, args, timeout, cwd=None):
        args = list(args)
        self.calls.append(args)
        stdout = b""
        if args[:5] == ["xar", "--distribution", "--no-compress", "Payload$", "-cf"]:
            Path(args[5]).write_bytes(b"synthetic repacked package")
        elif args[:2] == ["pkgutil", "--payload-files"]:
            stdout = b"./synthetic-file\n"
        elif args[:2] == ["xar", "--dump-toc=-"]:
            stdout = self.toc.encode("utf-8")
        elif args[:2] == ["pkgutil", "--expand"]:
            expanded = Path(args[3])
            expanded.mkdir()
            for part, text in self.infos.items():
                if text is None:
                    continue
                folder = expanded / f"{part}.pkg"
                folder.mkdir()
                (folder / "PackageInfo").write_text(text, encoding="utf-8")
                (folder / "Bom").write_bytes(b"synthetic bom")
                (folder / "Payload").write_bytes(b"synthetic payload")
            (expanded / "Distribution").write_text(self.distribution, encoding="utf-8")
            if self.extra is not None:
                self.extra(expanded)
        elif args[:3] == ["lsbom", "-p", "fmug"]:
            part = Path(args[3]).parent.name[:-len(".pkg")]
            stdout = self.boms[part].encode("utf-8")
        else:
            raise AssertionError(f"unexpected command {args}")
        return system.CommandResult(args=tuple(args), returncode=0,
                                    stdout=stdout, stderr=b"")


class CheckTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="synthetic-pkgcheck-")
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name).resolve()
        self.work = self.tmp / "work"
        self.work.mkdir()
        self.expanded = self.work / "expanded"
        self.pkg = self.tmp / "resurrect-synthetic-2.1.pkg"
        self.pkg.write_bytes(b"synthetic package")

    def check(self, fake: FakeTools):
        out = io.StringIO()
        with mock.patch("resurrect.system.run", fake), contextlib.redirect_stdout(out):
            try:
                outcome = pkgcheck.check_package(package_result(self.pkg), self.work)
            except Stop as stop:
                outcome = stop
        return outcome, out.getvalue()

    def stops(self, fake: FakeTools, message: str):
        outcome, _ = self.check(fake)
        self.assertIsInstance(outcome, Stop)
        self.assertEqual(outcome.step, "package check")
        self.assertEqual(outcome.message, message)

    def info(self, part):
        return self.expanded / f"{part}.pkg" / "PackageInfo"



class TocTest(CheckTest):
    """The table of contents of the finished package (Requirement 5.13)."""
    def test_repacked_with_xar_distribution_then_checked(self):
        fake = FakeTools()
        outcome, printed = self.check(fake)
        self.assertEqual(outcome, 0)
        xar = [c for c in fake.calls if c[0] == "xar"]
        self.assertEqual(xar[0], ["xar", "--distribution", "--no-compress", "Payload$", "-cf", str(self.work / "repacked.pkg"),
                                  "Distribution", "docs.pkg", "filter.pkg", "ppds.pkg"])
        self.assertEqual(xar[1], ["xar", "--dump-toc=-", "-f", str(self.pkg)])
        self.assertEqual(self.pkg.read_bytes(), b"synthetic repacked package")
        self.assertIn(f"$ (cd {self.expanded} && xar --distribution", printed)
        self.assertTrue((self.work / "expanded-final").is_dir())

    def test_owner_entries_stop(self):
        for tag in ("user", "group", "uid", "gid"):
            with self.subTest(tag=tag):
                fake = FakeTools()
                fake.toc = CLEAN_TOC.replace("<mode>0755</mode>",
                                             f"<mode>0755</mode><{tag}>x</{tag}>")
                outcome, _ = self.check(fake)
                self.assertIsInstance(outcome, Stop)
                self.assertEqual(outcome.message,
                                 f"the table of contents of {self.pkg} has a <{tag}> "
                                 "entry; the package must not record who built it")
                self.setUp()

    def test_account_or_host_name_stops(self):
        toc = CLEAN_TOC.replace("Distribution</name>", "Distribution-synthuser-host</name>")
        with mock.patch("resurrect.system.run", lambda args, timeout: system.CommandResult(
                tuple(args), 0, toc.encode(), b"")), contextlib.redirect_stdout(io.StringIO()):
            for names in (["synthuser"], ["synthuser-host"]):
                with self.assertRaises(Stop) as caught:
                    pkgcheck.check_toc(self.pkg, names)
                self.assertIn("contains the account name, the host name or a home path",
                              caught.exception.message)
            pkgcheck.check_toc(self.pkg, ["someoneelse"])

    def test_payload_stored_with_gzip_stops(self):
        fake = FakeTools()
        fake.toc = CLEAN_TOC.replace("application/octet-stream", "application/x-gzip")
        outcome, _ = self.check(fake)
        self.assertIsInstance(outcome, Stop)
        self.assertEqual(outcome.message, f"a Payload in {self.pkg} is stored as "
                                          "application/x-gzip, not application/octet-stream")

    def test_payload_files_must_succeed(self):
        class Failing(FakeTools):
            def __call__(self, args, timeout, cwd=None):
                if list(args[:2]) == ["pkgutil", "--payload-files"]:
                    return system.CommandResult(tuple(args), 1, b"",
                                                b"cpio read error: bad file format\n")
                return super().__call__(args, timeout, cwd)
        outcome, _ = self.check(Failing())
        self.assertIsInstance(outcome, Stop)
        self.assertIn("pkgutil --payload-files", outcome.message)
        self.assertIn("cpio read error", outcome.message)

    def test_same_files_compares_every_installed_file(self):
        def tree(root, files):
            for rel, data in files.items():
                path = root / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
        def fake_for(old_files, new_files):
            def run(args, timeout):
                tree(Path(args[3]), old_files if args[3].endswith("earlier-full") else new_files)
                return system.CommandResult(tuple(args), 0, b"", b"")
            return run
        same = {"filter.pkg/Payload/f": b"filter", "filter.pkg/Bom": b"a"}
        cases = [({"filter.pkg/Bom": b"b", **{k: v for k, v in same.items() if k != "filter.pkg/Bom"}}, None),
                 ({"filter.pkg/Payload/f": b"other"}, "first filter.pkg/f"),
                 ({"filter.pkg/Payload/f": b"filter", "filter.pkg/Payload/g": b"x"}, "first filter.pkg/g")]
        for i, (new, stop) in enumerate(cases):
            work = self.tmp / f"same{i}"
            work.mkdir()
            with self.subTest(i=i), mock.patch("resurrect.system.run", fake_for(same, new)), \
                    contextlib.redirect_stdout(io.StringIO()):
                if stop is None:
                    pkgcheck.same_files(self.pkg, self.pkg, work)
                else:
                    with self.assertRaises(Stop) as caught:
                        pkgcheck.same_files(self.pkg, self.pkg, work)
                    self.assertTrue(caught.exception.message.endswith(stop))

    def test_changed_contents_stop(self):
        a, b = self.tmp / "a", self.tmp / "b"
        for folder, data in ((a, b"one"), (b, b"two")):
            (folder / "x.pkg").mkdir(parents=True)
            (folder / "x.pkg" / "Payload").write_bytes(data)
        with self.assertRaises(Stop):
            pkgcheck.check_same_tree(a, b)
        pkgcheck.check_same_tree(a, a)

class GoodPackageTest(CheckTest):
    def test_good_package_passes_without_the_dot_underscore_line(self):
        fake = FakeTools()
        outcome, printed = self.check(fake)
        self.assertEqual(outcome, 0)
        e = self.expanded
        self.assertEqual(fake.calls, [
            ["pkgutil", "--expand", str(self.pkg), str(e)],
            ["xar", "--distribution", "--no-compress", "Payload$", "-cf", str(self.work / "repacked.pkg"),
             "Distribution", "docs.pkg", "filter.pkg", "ppds.pkg"],
            ["xar", "--dump-toc=-", "-f", str(self.pkg)],
            ["pkgutil", "--payload-files", str(self.pkg)],
            ["pkgutil", "--expand", str(self.pkg), str(self.work / "expanded-final")],
            ["lsbom", "-p", "fmug", str(e / "filter.pkg" / "Bom")],
            ["lsbom", "-p", "fmug", str(e / "ppds.pkg" / "Bom")],
            ["lsbom", "-p", "fmug", str(e / "docs.pkg" / "Bom")],
        ])
        shown = ["$ " + " ".join(c) for c in fake.calls]
        shown[1] = f"$ (cd {e} && {shlex.join(fake.calls[1])})"
        self.assertEqual(printed.splitlines(), shown)
        self.assertNotIn("Payload:", printed)

    def test_empty_scripts_element_passes(self):
        info = PACKAGE_INFO.format(identifier=FILTER_ID, location=LOCATIONS["filter"])
        info = info.replace("<relocate/>", "<relocate/>\n    <scripts/>")
        outcome, _ = self.check(FakeTools(infos={"filter": info}))
        self.assertEqual(outcome, 0)

    def test_expanded_already_exists(self):
        self.expanded.mkdir()
        fake = FakeTools()
        self.stops(fake, f"{self.expanded} already exists")
        self.assertEqual(fake.calls, [])


class ComponentTest(CheckTest):
    def test_scripts_entry(self):
        def add(expanded):
            (expanded / "ppds.pkg" / "Scripts").mkdir()
        self.stops(FakeTools(extra=add),
                   f"the Package contains a Scripts entry: {self.expanded}/ppds.pkg/Scripts")

    def test_scripts_element_with_children(self):
        info = PACKAGE_INFO.format(identifier=FILTER_ID, location=LOCATIONS["filter"])
        info = info.replace("<relocate/>", '<relocate/>\n    <scripts>\n'
                            '        <postinstall file="./postinstall"/>\n    </scripts>')
        self.stops(FakeTools(infos={"filter": info}),
                   f"{self.info('filter')} has a <scripts> element with children")

    def test_wrong_install_location(self):
        info = PACKAGE_INFO.format(identifier=DOCS_ID, location="/")
        self.stops(FakeTools(infos={"docs": info}),
                   f"{self.info('docs')} has install-location '/', "
                   f"expected '{DOCS}'")

    def test_overwrite_permissions_not_false(self):
        info = PACKAGE_INFO.format(identifier=PPDS_ID, location=PPDS).replace(
            'overwrite-permissions="false"', 'overwrite-permissions="true"')
        self.stops(FakeTools(infos={"ppds": info}),
                   f"{self.info('ppds')} has overwrite-permissions 'true', "
                   'expected "false"')

    def test_overwrite_permissions_absent(self):
        info = PACKAGE_INFO.format(identifier=PPDS_ID, location=PPDS).replace(
            'overwrite-permissions="false" ', '')
        self.stops(FakeTools(infos={"ppds": info}),
                   f"{self.info('ppds')} has overwrite-permissions None, "
                   'expected "false"')

    def test_missing_component(self):
        self.stops(FakeTools(infos={"docs": None}),
                   f"the Package has no component {DOCS_ID}")

    def test_extra_component(self):
        extra = PACKAGE_INFO.format(identifier=f"{PREFIX}.extra", location="/")
        self.stops(FakeTools(infos={"extra": extra}),
                   f"the Package has an unexpected component {PREFIX}.extra")


class DistributionTest(CheckTest):
    def distribution_stops(self, text: str, message: str):
        self.assertNotEqual(text, DISTRIBUTION, "the case did not change the file")
        self.stops(FakeTools(distribution=text), message)

    def test_script_element(self):
        self.distribution_stops(
            DISTRIBUTION.replace(END, "    <script>function synthetic() "
                                      "{ return true; }</script>\n" + END),
            "Distribution has a script element")

    def test_search_of_type_script(self):
        self.distribution_stops(
            DISTRIBUTION.replace(END, '    <search type="script" id="synthetic"/>\n' + END),
            'Distribution has a search element of type "script"')

    def test_allow_external_scripts_true(self):
        self.distribution_stops(
            DISTRIBUTION.replace(OPTIONS, OPTIONS.replace(
                "/>", ' allow-external-scripts="true"/>')),
            "Distribution options/@allow-external-scripts is 'true', not \"false\"")

    def test_allow_external_scripts_false_passes(self):
        text = DISTRIBUTION.replace(OPTIONS, OPTIONS.replace(
            "/>", ' allow-external-scripts="false"/>'))
        outcome, _ = self.check(FakeTools(distribution=text))
        self.assertEqual(outcome, 0)

    def test_selected_holding_a_script(self):
        self.distribution_stops(
            DISTRIBUTION.replace('<choice id="default"/>',
                                 '<choice id="default" selected="choices.x.selected"/>'),
            "Distribution <choice> has selected='choices.x.selected', "
            'which is not "true" or "false"')

    def test_arm64_missing(self):
        self.distribution_stops(
            DISTRIBUTION.replace('hostArchitectures="x86_64,arm64"',
                                 'hostArchitectures="x86_64"'),
            "Distribution options/@hostArchitectures is 'x86_64', without arm64")

    def test_host_architectures_absent(self):
        self.distribution_stops(
            DISTRIBUTION.replace(' hostArchitectures="x86_64,arm64"', ''),
            "Distribution options/@hostArchitectures is None, without arm64")

    def test_require_scripts_not_false(self):
        self.distribution_stops(
            DISTRIBUTION.replace('require-scripts="false"', 'require-scripts="true"'),
            "Distribution options/@require-scripts is 'true', not \"false\"")

    def test_no_options_element(self):
        self.distribution_stops(
            DISTRIBUTION.replace("    " + OPTIONS + "\n", ""),
            "Distribution has no options element")

    def test_on_conclusion_script(self):
        self.distribution_stops(
            DISTRIBUTION.replace('onConclusion="none">#docs.pkg',
                                 'onConclusion="none" onConclusionScript="synthetic.sh">'
                                 '#docs.pkg'),
            "Distribution has an onConclusionScript attribute on <pkg-ref>")

    def test_minimum_missing(self):
        self.distribution_stops(
            DISTRIBUTION.replace(MINIMUM, ""),
            "Distribution has 0 allowed-os-versions elements, 0 directly under the "
            "root; expected one, directly under the root")

    def test_minimum_twice(self):
        self.distribution_stops(
            DISTRIBUTION.replace(MINIMUM, MINIMUM + MINIMUM),
            "Distribution has 2 allowed-os-versions elements, 2 directly under the "
            "root; expected one, directly under the root")

    def test_minimum_not_directly_under_the_root(self):
        nested = ('    <volume-check script="false">\n' + MINIMUM
                  + '    </volume-check>\n')
        self.distribution_stops(
            DISTRIBUTION.replace(MINIMUM, nested),
            "Distribution has 1 allowed-os-versions elements, 0 directly under the "
            "root; expected one, directly under the root")

    def test_wrong_minimum_value(self):
        self.distribution_stops(
            DISTRIBUTION.replace('min="13.0"', 'min="12.0"'),
            "Distribution allowed-os-versions has os-version min values ['12.0'], "
            "expected ['13.0']")

    def test_two_os_versions(self):
        self.distribution_stops(
            DISTRIBUTION.replace('<os-version min="13.0"/>',
                                 '<os-version min="13.0"/><os-version min="14.0"/>'),
            "Distribution allowed-os-versions has os-version min values "
            "['13.0', '14.0'], expected ['13.0']")


class BomTest(CheckTest):
    def test_wrong_owner_uid(self):
        bom = f".\t40755\t0\t0\n./{FILTER_NAME}\t100755\t501\t0\n"
        self.stops(FakeTools(boms={"filter": bom}),
                   f"{FILTER_PATH} is owned by 501/0 in the Package, not 0/0")

    def test_wrong_owner_gid(self):
        bom = (".\t40755\t0\t0\n./COPYING-synthetic\t100644\t0\t0\n"
               "./SOURCE.txt\t100644\t0\t20\n")
        self.stops(FakeTools(boms={"docs": bom}),
                   f"{DOCS}/SOURCE.txt is owned by 0/20 in the Package, not 0/0")

    def test_wrong_mode(self):
        bom = f".\t40755\t0\t0\n./{FILTER_NAME}\t100644\t0\t0\n"
        self.stops(FakeTools(boms={"filter": bom}),
                   f"{FILTER_PATH} has mode 644 in the Package, expected 755")

    def test_not_a_regular_file(self):
        bom = f".\t40755\t0\t0\n./{FILTER_NAME}\t120755\t0\t0\n"
        self.stops(FakeTools(boms={"filter": bom}),
                   f"{FILTER_PATH} is not a regular file in the Package (mode 120755)")

    def test_missing_and_extra_paths_both_listed(self):
        bom = (f".\t40755\t0\t0\n./{PPD_ONE}\t100644\t0\t0\n"
               "./Resurrect-synthetic-SyntheticModel-Three.ppd.gz\t100644\t0\t0\n")
        self.stops(FakeTools(boms={"ppds": bom}),
                   "the payload differs from the staged files\n"
                   "Missing from the payload:\n"
                   f"  {PPDS}/{PPD_TWO}\n"
                   "Extra in the payload:\n"
                   f"  {PPDS}/Resurrect-synthetic-SyntheticModel-Three.ppd.gz")

    def test_unreadable_lsbom_line(self):
        bom = f".\t40755\t0\t0\n./{FILTER_NAME} 100755 0 0\n"
        self.stops(FakeTools(boms={"filter": bom}),
                   f"cannot read the lsbom line './{FILTER_NAME} 100755 0 0' of "
                   f"{self.expanded}/filter.pkg/Bom")

    def test_dot_underscore_entries_give_the_line_and_no_stop(self):
        boms = {
            "filter": (f".\t40755\t0\t0\n./._{FILTER_NAME}\t100755\t0\t0\n"
                       f"./{FILTER_NAME}\t100755\t0\t0\n"),
            "docs": (".\t40755\t0\t0\n./._SOURCE.txt\t100644\t501\t20\n"
                     "./COPYING-synthetic\t100644\t0\t0\n./SOURCE.txt\t100644\t0\t0\n"),
        }
        outcome, printed = self.check(FakeTools(boms=boms))
        self.assertEqual(outcome, 2)
        lines = printed.splitlines()
        self.assertEqual(lines[-1], DOT_LINE.format(n=2))
        self.assertEqual(sum(1 for line in lines if line.startswith("Payload:")), 1)


@unittest.skipIf(pkgtests.missing_tool() is not None,
                 f"needs {pkgtests.missing_tool()}, which is not installed")
class RealPackageCheckTest(pkgtests.Folders):
    """The real pkgbuild, productbuild, pkgutil and lsbom on the synthetic
    driver. Nothing is installed."""

    def test_synthetic_package_passes(self):
        self.filter.unlink()
        pkgtests.build_synthetic_filter(self.filter)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            result = package.make_package(
                pkgtests.recipe(), self.filter, pkgtests.PREPARED, self.src,
                pkgtests.ARCHIVE, pkgtests.ARCHIVE_SHA, pkgtests.PREFIX,
                self.work, self.out)
            count = pkgcheck.check_package(result, self.work)
        self.assertIsInstance(count, int)
        self.assertTrue((self.work / "expanded" / "Distribution").is_file())
        # Requirement 5.13, with the real productbuild and xar.
        toc = system.run(["xar", "--dump-toc=-", "-f", str(result.path)], timeout=60).stdout
        for tag in (b"<user>", b"<group>", b"<uid>", b"<gid>"):
            self.assertNotIn(tag, toc)
        listed = system.run(["pkgutil", "--payload-files", str(result.path)], timeout=60)
        self.assertEqual(listed.returncode, 0, listed.stderr)
        self.assertTrue(listed.stdout.strip())
        with contextlib.redirect_stdout(io.StringIO()):
            pkgcheck.same_files(result.path, result.path, self.work)
        lines = out.getvalue().splitlines()
        if count:
            self.assertEqual(lines[-1], DOT_LINE.format(n=count))
        else:
            self.assertNotIn("Payload:", out.getvalue())


if __name__ == "__main__":
    unittest.main()
