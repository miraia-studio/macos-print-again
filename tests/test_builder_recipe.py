from __future__ import annotations

# Tests for resurrect/builder/recipe.py and the check command.
# Every recipe here is synthetic and lives in a temporary folder.

import contextlib
import copy
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from typing import Any, Callable, Optional

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from resurrect.builder import checktext, recipe
from resurrect.builder.__main__ import main
from resurrect.builder.errors import Stop

SYNTHETIC_PPD = b'*PPD-Adobe: "4.3"\n*ModelName: "Synthetic One"\n'


def synthetic_raw() -> dict:
    """A valid synthetic Recipe, as the JSON object in recipe.json."""
    return {
        "format": 1,
        "id": "synthetic",
        "name": "synthetic driver",
        "credit": "Synthetic Author",
        "source": "https://example.invalid/synthetic.git",
        "commit": "0123456789abcdef0123456789abcdef01234567",
        "commit_url": "https://example.invalid/synthetic/commit/{commit}",
        "package_version": "6",
        "licence": {"spdx": "GPL-2.0", "file": "COPYING-synthetic"},
        "filter": {"built": "synthetic-filter", "install_base": "synthetic-filter-resurrect"},
        "build": [["clang", "-o", "{work}/synthetic-filter", "{src}/synthetic-filter.c"]],
        "ppds": {"kind": "ppdc", "drv": "synthetic.drv"},
        "exclude_rules": [],
        "hand_written": ["ppd/Synthetic-One.ppd"],
    }


def write_folder(root: Path, raw: Any = None, name: str = "synthetic",
                 text: Optional[str] = None) -> Path:
    """Make <root>/<name>/ with recipe.json and ppd/Synthetic-One.ppd."""
    folder = root / name
    (folder / "ppd").mkdir(parents=True, exist_ok=True)
    (folder / "ppd" / "Synthetic-One.ppd").write_bytes(SYNTHETIC_PPD)
    if text is None:
        text = json.dumps(synthetic_raw() if raw is None else raw)
    (folder / "recipe.json").write_text(text, encoding="utf-8")
    return folder


def run_main(argv):
    """Run main() and return (exit status, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            status = main(argv)
        except SystemExit as exc:
            status = exc.code
    return status, out.getvalue(), err.getvalue()


class _TempCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="synthetic-recipe-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def stop_for(self, change: Callable[[dict], None]) -> tuple:
        """Load a synthetic Recipe after change(raw); return (Stop, recipe.json path)."""
        raw = synthetic_raw()
        change(raw)
        folder = write_folder(self.root, raw)
        with self.assertRaises(Stop) as caught:
            recipe.load(folder)
        self.assertEqual(caught.exception.step, "recipe")
        return caught.exception, folder / "recipe.json"

    def check_cases(self, cases):
        """cases: (label, change, field, problem). The message is exact."""
        for label, change, name, problem in cases:
            with self.subTest(label):
                stop, path = self.stop_for(change)
                self.assertEqual(stop.message, f'{path}: field "{name}" {problem}')


def setter(*keys_and_value):
    """setter("licence", "file", v) sets raw["licence"]["file"] = v."""
    *keys, value = keys_and_value

    def change(raw):
        target = raw
        for key in keys[:-1]:
            target = target[key]
        target[keys[-1]] = copy.deepcopy(value)
    return change


def deleter(*keys):
    def change(raw):
        target = raw
        for key in keys[:-1]:
            target = target[key]
        del target[keys[-1]]
    return change


class FileLevelTest(_TempCase):
    def test_valid_recipe_loads(self):
        loaded = recipe.load(write_folder(self.root))
        self.assertEqual(loaded.id, "synthetic")
        self.assertEqual(loaded.installed_filter, "synthetic-filter-resurrect-6")
        self.assertEqual(loaded.upstream_program, "synthetic-filter")
        self.assertEqual([h.path for h in loaded.hand_written], ["ppd/Synthetic-One.ppd"])
        self.assertEqual(loaded.hand_written[0].data, SYNTHETIC_PPD)

    def test_not_a_folder(self):
        folder = self.root / "missing-synthetic"
        with self.assertRaises(Stop) as caught:
            recipe.load(folder)
        self.assertEqual(caught.exception.message, f"{folder}: not a folder")

    def test_recipe_file_not_found(self):
        folder = self.root / "synthetic"
        folder.mkdir()
        with self.assertRaises(Stop) as caught:
            recipe.load(folder)
        self.assertEqual(caught.exception.message, f"{folder / 'recipe.json'}: file not found")

    def test_not_valid_json(self):
        folder = write_folder(self.root, text="{")
        with self.assertRaises(Stop) as caught:
            recipe.load(folder)
        self.assertEqual(
            caught.exception.message,
            f"{folder / 'recipe.json'}: not valid JSON: Expecting property name "
            "enclosed in double quotes at line 1 column 2",
        )

    def test_top_level_not_an_object(self):
        folder = write_folder(self.root, raw=[1, 2])
        with self.assertRaises(Stop) as caught:
            recipe.load(folder)
        self.assertEqual(
            caught.exception.message,
            f"{folder / 'recipe.json'}: the top level must be a JSON object",
        )

    def test_unknown_and_missing_fields(self):
        self.check_cases([
            ("unknown", setter("colour", "red"), "colour", "is not a known field"),
            ("missing", deleter("credit"), "credit", "is missing"),
            ("missing nested", deleter("licence", "file"), "licence.file", "is missing"),
            ("unknown nested", setter("filter", "mode", "755"), "filter.mode",
             "is not a known field"),
        ])


class ScalarFieldTest(_TempCase):
    def test_format(self):
        self.check_cases([
            ("2", setter("format", 2), "format", "must be 1"),
            ("true", setter("format", True), "format", "must be 1"),
            ("text", setter("format", "1"), "format", "must be 1"),
        ])

    def test_id(self):
        self.check_cases([
            ("upper case", setter("id", "Synthetic"), "id",
             "must hold only lowercase letters, digits and hyphens"),
            ("underscore", setter("id", "synthetic_1"), "id",
             "must hold only lowercase letters, digits and hyphens"),
            ("not folder name", setter("id", "other-synthetic"), "id",
             "is other-synthetic but the recipe folder is named synthetic"),
            ("not text", setter("id", 7), "id", "must be text"),
        ])

    def test_name_and_credit(self):
        self.check_cases([
            ("name not text", setter("name", 5), "name", "must be text"),
            ("name empty", setter("name", "  "), "name", "must not be empty"),
            ("credit empty", setter("credit", ""), "credit", "must not be empty"),
        ])

    def test_source_must_be_https(self):
        self.check_cases([
            ("http", setter("source", "http://example.invalid/s.git"), "source",
             "must be an https:// URL: http://example.invalid/s.git"),
            ("file", setter("source", "file:///tmp/synthetic"), "source",
             "must be an https:// URL: file:///tmp/synthetic"),
            ("no host", setter("source", "https://"), "source",
             "must be an https:// URL: https://"),
            ("newline shown as escape", setter("source", "http://a\nb"), "source",
             "must be an https:// URL: http://a\\nb"),
        ])

    def test_commit(self):
        problem = "must be 40 lowercase hexadecimal characters"
        self.check_cases([
            ("upper case", setter("commit", "0123456789ABCDEF0123456789abcdef01234567"),
             "commit", problem),
            ("short", setter("commit", "0123456789abcdef"), "commit", problem),
            ("41", setter("commit", "0" * 41), "commit", problem),
            ("not hex", setter("commit", "g" * 40), "commit", problem),
        ])

    def test_commit_url(self):
        self.check_cases([
            ("no placeholder", setter("commit_url", "https://example.invalid/c"),
             "commit_url", "must contain {commit}"),
            ("http", setter("commit_url", "http://example.invalid/{commit}"),
             "commit_url", "must be an https:// URL: http://example.invalid/{commit}"),
        ])

    def test_package_version(self):
        cases = []
        for bad in ("6a", "6.", ".6", "6..1", "v6", "6 1"):
            cases.append((bad, setter("package_version", bad), "package_version",
                          "must be whole numbers separated by dots, like 6 or 6.1, "
                          f"not {bad}"))
        cases.append(("number", setter("package_version", 6), "package_version",
                      "must be text"))
        self.check_cases(cases)

    def test_package_version_accepted(self):
        for good in ("6", "6.1", "10.0.2"):
            with self.subTest(good):
                raw = synthetic_raw()
                raw["package_version"] = good
                self.assertEqual(recipe.load(write_folder(self.root, raw)).package_version, good)

    def test_filter_version(self):  # installer-builder 1.12, 5.5
        def with_versions(package_version, filter_version):
            def change(raw):
                raw["package_version"] = package_version
                raw["filter"]["version"] = filter_version
            return change
        part = "must be the package version {p} or a leading part of it, not {f}"
        self.check_cases([
            ("not a version", with_versions("2.1", "2.x"), "filter.version",
             "must be whole numbers separated by dots, not 2.x"),
            ("not a part", with_versions("2.1.1", "2.2"), "filter.version",
             part.format(p="2.1.1", f="2.2")),
            ("prefix of a number", with_versions("2.11", "2.1"), "filter.version",
             part.format(p="2.11", f="2.1")),
            ("longer", with_versions("2.1", "2.1.1"), "filter.version",
             part.format(p="2.1", f="2.1.1")),
        ])

    def test_filter_version_names_the_filter(self):
        raw = synthetic_raw()
        base = raw["filter"]["install_base"]
        raw["package_version"] = "2.1.1"
        self.assertEqual(recipe.load(write_folder(self.root, raw)).installed_filter,
                         f"{base}-2.1.1")
        raw["filter"]["version"] = "2.1"
        folder = Path(self.root) / "second"
        folder.mkdir()
        self.assertEqual(recipe.load(write_folder(folder, raw)).installed_filter,
                         f"{base}-2.1")


class PathFieldTest(_TempCase):
    def test_licence(self):
        self.check_cases([
            ("not object", setter("licence", "GPL-2.0"), "licence", "must be a JSON object"),
            ("spdx empty", setter("licence", "spdx", ""), "licence.spdx", "must not be empty"),
            ("absolute", setter("licence", "file", "/COPYING"), "licence.file",
             "must be a relative path, not /COPYING"),
            ("dot dot", setter("licence", "file", "doc/../../COPYING"), "licence.file",
             "must not contain a .. part: doc/../../COPYING"),
        ])

    def test_filter(self):
        self.check_cases([
            ("built absolute", setter("filter", "built", "/usr/bin/synthetic"),
             "filter.built", "must be a relative path, not /usr/bin/synthetic"),
            ("built dot dot", setter("filter", "built", "../synthetic-filter"),
             "filter.built", "must not contain a .. part: ../synthetic-filter"),
            ("no resurrect", setter("filter", "install_base", "synthetic-filter-new"),
             "filter.install_base", "must contain resurrect: synthetic-filter-new"),
            ("folder in name", setter("filter", "install_base", "x/synthetic-resurrect"),
             "filter.install_base",
             "must be a file name without folders: x/synthetic-resurrect"),
        ])

    def test_install_base_equals_upstream_name(self):
        def change(raw):
            raw["filter"] = {"built": "out/synthetic-resurrect",
                             "install_base": "synthetic-resurrect"}
        stop, path = self.stop_for(change)
        self.assertEqual(
            stop.message,
            f'{path}: field "filter.install_base" must differ from the upstream '
            "program name synthetic-resurrect",
        )


class BuildFieldTest(_TempCase):
    def test_build_steps(self):
        list_problem = "must be a non-empty list of strings"
        self.check_cases([
            ("not list", setter("build", "make"), "build", "must be a list"),
            ("empty", setter("build", []), "build", "must hold at least one step"),
            ("step not list", setter("build", [["make"], "make"]), "build[2]", list_problem),
            ("empty step", setter("build", [[]]), "build[1]", list_problem),
            ("number in step", setter("build", [["make", "-j", 4]]), "build[1]", list_problem),
            ("unknown placeholder", setter("build", [["make"], ["cp", "{out}/x"]]),
             "build[2]",
             "uses a placeholder other than {src}, {work} and {jobs}: {out}/x"),
            ("lone brace", setter("build", [["echo", "{src"]]), "build[1]",
             "uses a placeholder other than {src}, {work} and {jobs}: {src"),
        ])

    def test_known_placeholders_accepted(self):
        raw = synthetic_raw()
        raw["build"] = [["make", "-C", "{work}", "-j", "{jobs}", "SRC={src}"]]
        self.assertEqual(recipe.load(write_folder(self.root, raw)).build, raw["build"])


class PpdsFieldTest(_TempCase):
    def test_ppds(self):
        files = {"kind": "files", "glob": "ppd/*.ppd", "exclude_names": []}
        self.check_cases([
            ("not object", setter("ppds", ["ppdc"]), "ppds", "must be a JSON object"),
            ("bad kind", setter("ppds", {"kind": "zip"}), "ppds.kind",
             "must be ppdc or files"),
            ("no kind", setter("ppds", {"drv": "x.drv"}), "ppds.kind",
             "must be ppdc or files"),
            ("missing drv", setter("ppds", {"kind": "ppdc"}), "ppds.drv", "is missing"),
            ("glob for ppdc", setter("ppds", {"kind": "ppdc", "drv": "a.drv", "glob": "*"}),
             "ppds.glob", "is not a known field"),
            ("drv dot dot", setter("ppds", "drv", "../a.drv"), "ppds.drv",
             "must not contain a .. part: ../a.drv"),
            ("glob absolute", setter("ppds", dict(files, glob="/ppd/*.ppd")), "ppds.glob",
             "must be a relative path, not /ppd/*.ppd"),
            ("exclude_names not list", setter("ppds", dict(files, exclude_names="a.ppd")),
             "ppds.exclude_names", "must be a list"),
            ("exclude_names folder", setter("ppds", dict(files, exclude_names=["a.ppd", "d/b.ppd"])),
             "ppds.exclude_names[2]", "must be a file name without folders: d/b.ppd"),
        ])


class ExcludeRulesFieldTest(_TempCase):
    def test_rules(self):
        good = {"kind": "filter_not", "program": "synthetic-filter", "printer": True,
                "reason": "synthetic"}
        comp = {"kind": "cups_compression_in", "values": [19], "printer": True,
                "reason": "synthetic"}
        model = {"kind": "model_name_in", "names": ["Synthetic One"], "printer": False,
                 "reason": "synthetic"}
        values_problem = "must be a non-empty list of whole numbers"
        names_problem = "must be a non-empty list of model names"
        self.check_cases([
            ("not list", setter("exclude_rules", {}), "exclude_rules", "must be a list"),
            ("not object", setter("exclude_rules", [good, "x"]), "exclude_rules[2]",
             "must be a JSON object"),
            ("bad kind", setter("exclude_rules", [{"kind": "model"}]), "exclude_rules[1].kind",
             "must be filter_not, cups_compression_in or model_name_in"),
            ("missing reason", setter("exclude_rules", [{"kind": "filter_not", "program": "p",
                                                         "printer": True}]),
             "exclude_rules[1].reason", "is missing"),
            ("empty reason", setter("exclude_rules", [dict(good, reason=" ")]),
             "exclude_rules[1].reason", "must not be empty"),
            ("program folder", setter("exclude_rules", [dict(good, program="bin/p")]),
             "exclude_rules[1].program", "must be a file name without folders: bin/p"),
            ("values for filter_not", setter("exclude_rules", [dict(good, values=[1])]),
             "exclude_rules[1].values", "is not a known field"),
            ("values not list", setter("exclude_rules", [good, dict(comp, values=19)]),
             "exclude_rules[2].values", "must be a list"),
            ("values empty", setter("exclude_rules", [dict(comp, values=[])]),
             "exclude_rules[1].values", values_problem),
            ("values text", setter("exclude_rules", [dict(comp, values=["19"])]),
             "exclude_rules[1].values", values_problem),
            ("values bool", setter("exclude_rules", [dict(comp, values=[True])]),
             "exclude_rules[1].values", values_problem),
            ("values float", setter("exclude_rules", [dict(comp, values=[1.5])]),
             "exclude_rules[1].values", values_problem),
            ("names missing", setter("exclude_rules", [{"kind": "model_name_in", "reason": "r"}]),
             "exclude_rules[1].names", "is missing"),
            ("names not list", setter("exclude_rules", [good, dict(model, names="x")]),
             "exclude_rules[2].names", "must be a list"),
            ("names empty", setter("exclude_rules", [dict(model, names=[])]),
             "exclude_rules[1].names", names_problem),
            ("names number", setter("exclude_rules", [dict(model, names=[1])]),
             "exclude_rules[1].names", names_problem),
            ("names blank", setter("exclude_rules", [dict(model, names=["a", " "])]),
             "exclude_rules[1].names", names_problem),
            ("program for model_name_in", setter("exclude_rules", [dict(model, program="p")]),
             "exclude_rules[1].program", "is not a known field"),
        ])

    def test_model_name_in_loaded(self):
        raw = synthetic_raw()
        raw["exclude_rules"] = [{"kind": "model_name_in",
                                 "names": ["Synthetic One", "Synthetic Two"],
                                 "printer": False,
                                 "reason": "synthetic: not a printer"}]
        loaded = recipe.load(write_folder(self.root, raw))
        rule = loaded.exclude_rules[0]
        self.assertEqual((rule.kind, rule.names, rule.printer, rule.reason),
                         ("model_name_in", ["Synthetic One", "Synthetic Two"], False,
                          "synthetic: not a printer"))
        self.assertIn(
            "  Exclude rules:\n"
            "    - model_name_in Synthetic One, Synthetic Two (not a printer): "
            "synthetic: not a printer\n",
            checktext.check_text(loaded))


    def test_printer_flag(self):
        # Requirement 1.10: every Exclude_Rule needs printer, true or false.
        model = {"kind": "model_name_in", "names": ["Synthetic One"], "reason": "synthetic"}
        problem = "must be true or false"
        self.check_cases([
            ("printer missing", setter("exclude_rules", [model]),
             "exclude_rules[1].printer", "is missing"),
            ("printer missing in second", setter("exclude_rules", [
                dict(model, printer=True), dict(model)]),
             "exclude_rules[2].printer", "is missing"),
            ("printer text", setter("exclude_rules", [dict(model, printer="false")]),
             "exclude_rules[1].printer", problem),
            ("printer number", setter("exclude_rules", [dict(model, printer=0)]),
             "exclude_rules[1].printer", problem),
            ("printer null", setter("exclude_rules", [dict(model, printer=None)]),
             "exclude_rules[1].printer", problem),
        ])

    def test_printer_flag_loaded(self):
        raw = synthetic_raw()
        raw["exclude_rules"] = [
            {"kind": "filter_not", "program": "p", "printer": True, "reason": "synthetic"},
            {"kind": "cups_compression_in", "values": [19], "printer": False,
             "reason": "synthetic"},
        ]
        loaded = recipe.load(write_folder(self.root, raw))
        self.assertEqual([r.printer for r in loaded.exclude_rules], [True, False])


def maker_fix(**changes) -> dict:
    fix = {"source_file": "synthetic-one.ppd", "manufacturer": "Synthetic Maker",
           "model_name": "Synthetic Maker One", "reason": "synthetic: wrong maker"}
    fix.update(changes)
    return fix


class MakerFixFieldTest(_TempCase):
    """Requirement 1.11 and the Maker_Fix rules of design.md."""

    def test_optional_and_empty(self):
        raw = synthetic_raw()
        self.assertEqual(recipe.load(write_folder(self.root, raw)).maker_fixes, [])
        raw["maker_fixes"] = []
        self.assertEqual(recipe.load(write_folder(self.root, raw)).maker_fixes, [])

    def test_loaded(self):
        raw = synthetic_raw()
        raw["maker_fixes"] = [maker_fix(), maker_fix(source_file="synthetic-two.ppd",
                                                     manufacturer="Other",
                                                     model_name="Other Two")]
        fixes = recipe.load(write_folder(self.root, raw)).maker_fixes
        self.assertEqual(
            [(f.source_file, f.manufacturer, f.model_name, f.reason) for f in fixes],
            [("synthetic-one.ppd", "Synthetic Maker", "Synthetic Maker One",
              "synthetic: wrong maker"),
             ("synthetic-two.ppd", "Other", "Other Two", "synthetic: wrong maker")])

    def test_stops(self):
        ascii_problem = "must be printable ASCII without '\"'"
        no_reason = maker_fix()
        del no_reason["reason"]
        self.check_cases([
            ("not list", setter("maker_fixes", {}), "maker_fixes", "must be a list"),
            ("not object", setter("maker_fixes", [maker_fix(), "x"]), "maker_fixes[2]",
             "must be a JSON object"),
            ("missing field", setter("maker_fixes", [no_reason]),
             "maker_fixes[1].reason", "is missing"),
            ("unknown field", setter("maker_fixes", [maker_fix(product="(One)")]),
             "maker_fixes[1].product", "is not a known field"),
            ("source_file folder", setter("maker_fixes", [maker_fix(source_file="d/a.ppd")]),
             "maker_fixes[1].source_file", "must be a file name without folders: d/a.ppd"),
            ("source_file empty", setter("maker_fixes", [maker_fix(source_file="")]),
             "maker_fixes[1].source_file", "must not be empty"),
            ("manufacturer quote", setter("maker_fixes", [maker_fix(
                manufacturer='Syn"thetic', model_name='Syn"thetic One')]),
             "maker_fixes[1].manufacturer", ascii_problem),
            ("model_name not ASCII", setter("maker_fixes", [maker_fix(
                model_name="Synthetic Maker \u00e9")]),
             "maker_fixes[1].model_name", ascii_problem),
            ("model_name tab", setter("maker_fixes", [maker_fix(
                model_name="Synthetic Maker\tOne")]),
             "maker_fixes[1].model_name", ascii_problem),
            ("model_name not text", setter("maker_fixes", [maker_fix(model_name=1)]),
             "maker_fixes[1].model_name", "must be text"),
            ("no manufacturer prefix", setter("maker_fixes", [maker_fix(
                model_name="Other One")]),
             "maker_fixes[1].model_name",
             'must start with the manufacturer "Synthetic Maker" and a space'),
            ("prefix without space", setter("maker_fixes", [maker_fix(
                model_name="Synthetic MakerOne")]),
             "maker_fixes[1].model_name",
             'must start with the manufacturer "Synthetic Maker" and a space'),
            ("only manufacturer", setter("maker_fixes", [maker_fix(
                model_name="Synthetic Maker")]),
             "maker_fixes[1].model_name",
             'must start with the manufacturer "Synthetic Maker" and a space'),
            ("32 characters", setter("maker_fixes", [maker_fix(
                model_name="Synthetic Maker " + "x" * 16)]),
             "maker_fixes[1].model_name",
             "must be at most 31 characters (the PPD limit for ShortNickName)"),
            ("reason empty", setter("maker_fixes", [maker_fix(reason=" ")]),
             "maker_fixes[1].reason", "must not be empty"),
            ("duplicate source file", setter("maker_fixes", [
                maker_fix(), maker_fix(source_file="b.ppd"), maker_fix()]),
             "maker_fixes[3].source_file", "names synthetic-one.ppd, like maker_fixes[1]"),
        ])

    def test_31_characters_accepted(self):
        name = "Synthetic Maker " + "x" * 15
        self.assertEqual(len(name), 31)
        raw = synthetic_raw()
        raw["maker_fixes"] = [maker_fix(model_name=name)]
        loaded = recipe.load(write_folder(self.root, raw))
        self.assertEqual(loaded.maker_fixes[0].model_name, name)


class HandWrittenFieldTest(_TempCase):
    def test_paths(self):
        self.check_cases([
            ("not list", setter("hand_written", "ppd/Synthetic-One.ppd"), "hand_written",
             "must be a list"),
            ("absolute", setter("hand_written", ["ppd/Synthetic-One.ppd", "/etc/x.ppd"]),
             "hand_written[2]", "must be a relative path, not /etc/x.ppd"),
            ("dot dot", setter("hand_written", ["../x.ppd"]), "hand_written[1]",
             "must not contain a .. part: ../x.ppd"),
            ("not text", setter("hand_written", [3]), "hand_written[1]", "must be text"),
        ])

    def test_missing_file(self):
        stop, path = self.stop_for(setter("hand_written", ["ppd/Synthetic-One.ppd",
                                                           "ppd/Synthetic-Missing.ppd"]))
        folder = path.parent
        self.assertEqual(
            stop.message,
            f'{path}: field "hand_written[2]" names a file that does not exist: '
            f"{folder / 'ppd' / 'Synthetic-Missing.ppd'}",
        )

    def test_folder_is_not_a_regular_file(self):
        stop, path = self.stop_for(setter("hand_written", ["ppd"]))
        self.assertEqual(
            stop.message,
            f'{path}: field "hand_written[1]" is not a regular file: {path.parent / "ppd"}',
        )

    def test_name_too_long_stops_instead_of_crashing(self):
        long_name = "a" * 300
        stop, path = self.stop_for(setter("hand_written", [long_name]))
        self.assertEqual(
            stop.message,
            f'{path}: field "hand_written[1]" cannot be read: '
            f"{path.parent / long_name}: File name too long",
        )

    def test_link_outside_the_folder(self):
        outside = self.root / "outside-synthetic.ppd"
        outside.write_bytes(SYNTHETIC_PPD)
        raw = synthetic_raw()
        raw["hand_written"] = ["ppd/link.ppd"]
        folder = write_folder(self.root, raw)
        os.symlink(outside, folder / "ppd" / "link.ppd")
        with self.assertRaises(Stop) as caught:
            recipe.load(folder)
        self.assertEqual(
            caught.exception.message,
            f'{folder / "recipe.json"}: field "hand_written[1]" points outside the '
            f"recipe folder: {folder / 'ppd' / 'link.ppd'}",
        )


class CheckTextTest(_TempCase):
    def test_files_kind_with_two_rules(self):
        raw = synthetic_raw()
        raw["ppds"] = {"kind": "files", "glob": "ppd/*.ppd",
                       "exclude_names": ["Synthetic-Fax.ppd", "Synthetic-Generic.ppd"]}
        raw["exclude_rules"] = [
            {"kind": "filter_not", "program": "synthetic-filter", "printer": False,
             "reason": "synthetic: another filter is not built"},
            {"kind": "cups_compression_in", "values": [19, 20], "printer": True,
             "reason": "synthetic: needs a library that is not built"},
        ]
        raw["build"] = [
            ["make", "-C", "{work}", "-j", "{jobs}", "synthetic-filter"],
            ["clang", "-o", "{work}/synthetic filter", "{src}/synthetic-filter.c"],
        ]
        raw["hand_written"] = ["ppd/Synthetic-One.ppd", "ppd/Synthetic-Two.ppd"]
        folder = write_folder(self.root, raw)
        (folder / "ppd" / "Synthetic-Two.ppd").write_bytes(SYNTHETIC_PPD)
        expected = (
            "Recipe synthetic is valid.\n"
            "  Source: https://example.invalid/synthetic.git\n"
            "  Commit: 0123456789abcdef0123456789abcdef01234567\n"
            "  Licence: GPL-2.0 (COPYING-synthetic)\n"
            "  Package version: 6\n"
            "  Filter: synthetic-filter, installed as synthetic-filter-resurrect-6\n"
            "  Build steps:\n"
            "    1. make -C '{work}' -j '{jobs}' synthetic-filter\n"
            "    2. clang -o '{work}/synthetic filter' '{src}/synthetic-filter.c'\n"
            "  Settings files: ppd/*.ppd in the source, without Synthetic-Fax.ppd, "
            "Synthetic-Generic.ppd\n"
            "  Exclude rules:\n"
            "    - filter_not synthetic-filter (not a printer): "
            "synthetic: another filter is not built\n"
            "    - cups_compression_in 19, 20 (printer): "
            "synthetic: needs a library that is not built\n"
            "  Maker fixes: none\n"
            "  Hand-written settings files: ppd/Synthetic-One.ppd, ppd/Synthetic-Two.ppd\n"
        )
        self.assertEqual(checktext.check_text(recipe.load(folder)), expected)

    def test_ppdc_kind_with_maker_fixes_and_both_printer_values(self):
        raw = synthetic_raw()
        raw["exclude_rules"] = [
            {"kind": "model_name_in", "names": ["Synthetic Test", "Synthetic Test Duplex"],
             "printer": False, "reason": "synthetic: not a printer"},
            {"kind": "model_name_in", "names": ["Synthetic Three"],
             "printer": True, "reason": "synthetic: a printer left out"},
        ]
        raw["maker_fixes"] = [
            maker_fix(),
            maker_fix(source_file="synthetic-two.ppd", manufacturer="Other",
                      model_name="Other Two", reason="synthetic: listed under Synthetic"),
        ]
        raw["hand_written"] = []
        text = checktext.check_text(recipe.load(write_folder(self.root, raw)))
        self.assertTrue(text.endswith(
            "  Settings files: made by ppdc from synthetic.drv\n"
            "  Exclude rules:\n"
            "    - model_name_in Synthetic Test, Synthetic Test Duplex (not a printer): "
            "synthetic: not a printer\n"
            "    - model_name_in Synthetic Three (printer): synthetic: a printer left out\n"
            "  Maker fixes:\n"
            "    - synthetic-one.ppd: Synthetic Maker, Synthetic Maker One: "
            "synthetic: wrong maker\n"
            "    - synthetic-two.ppd: Other, Other Two: synthetic: listed under Synthetic\n"
            "  Hand-written settings files: none\n"
        ), text)

    def test_files_kind_without_exclude_names(self):
        raw = synthetic_raw()
        raw["ppds"] = {"kind": "files", "glob": "*.ppd", "exclude_names": []}
        text = checktext.check_text(recipe.load(write_folder(self.root, raw)))
        self.assertIn("\n  Settings files: *.ppd in the source\n", text)

    def test_ppdc_kind_no_rules_no_hand_written(self):
        raw = synthetic_raw()
        raw["hand_written"] = []
        text = checktext.check_text(recipe.load(write_folder(self.root, raw)))
        self.assertTrue(text.endswith(
            "  Settings files: made by ppdc from synthetic.drv\n"
            "  Exclude rules: none\n"
            "  Maker fixes: none\n"
            "  Hand-written settings files: none\n"
        ))


class ExitStatusTest(_TempCase):
    def test_valid_recipe_exits_0(self):
        folder = write_folder(self.root)
        status, out, err = run_main(["check", str(folder)])
        self.assertEqual(status, 0)
        self.assertEqual(out, checktext.check_text(recipe.load(folder)))
        self.assertEqual(err, "")

    def test_invalid_recipe_exits_1_with_one_line(self):
        raw = synthetic_raw()
        del raw["credit"]
        folder = write_folder(self.root, raw)
        status, out, err = run_main(["check", str(folder)])
        self.assertEqual(status, 1)
        self.assertEqual(out, "")
        self.assertEqual(
            err, f'Stopped at recipe: {folder / "recipe.json"}: field "credit" is missing.\n'
        )

    def test_debug_prints_traceback(self):
        folder = self.root / "missing-synthetic"
        status, _, err = run_main(["check", str(folder), "--debug"])
        self.assertEqual(status, 1)
        self.assertIn("Traceback", err)
        self.assertTrue(err.endswith(f"Stopped at recipe: {folder}: not a folder.\n"))

    def test_no_traceback_without_debug(self):
        status, _, err = run_main(["check", str(self.root / "missing-synthetic")])
        self.assertEqual(status, 1)
        self.assertNotIn("Traceback", err)

    def test_invalid_arguments_exit_2(self):
        folder = str(write_folder(self.root))
        for argv in ([], ["check"], ["frobnicate", folder], ["check", folder, "--bogus"]):
            with self.subTest(argv=argv):
                status, out, err = run_main(argv)
                self.assertEqual(status, 2)
                self.assertIn("usage:", err)


# Random JSON values, kept small so each example writes one small file.
json_values = st.recursive(
    st.none() | st.booleans() | st.integers() | st.floats(allow_nan=False)
    | st.text(max_size=20),
    lambda children: st.lists(children, max_size=4)
    | st.dictionaries(st.text(max_size=10), children, max_size=4),
    max_leaves=12,
)

# Values that look like the real ones, so loading gets past the early fields.
field_values = st.one_of(
    json_values,
    st.sampled_from([
        "", " ", "/abs", "../up", "a/../b", "ppd", "ppd/Synthetic-One.ppd",
        "{src}", "{out}", "x\x00y", "a" * 300, "https://", "https://x/{commit}",
        "synthetic", "resurrect", "6.1", "\ud800", "a\nb", "x/" + "a" * 2000,
    ]),
)

# Awkward relative paths for the fields that name files.
path_values = st.sampled_from([
    "a" * 300, "x/" + "a" * 2000, "\ud800", "x\x00y", "ppd", "ppd/", ".", "ppd/./Synthetic-One.ppd",
    "line\nbreak", "ppd/Synthetic-One.ppd/x",
]) | st.text(max_size=40)


@st.composite
def recipe_objects(draw):
    """Either a random JSON object or a valid Recipe with random changes."""
    if draw(st.booleans()):
        return draw(st.dictionaries(
            st.sampled_from(recipe.FIELDS + recipe.OPTIONAL_FIELDS) | st.text(max_size=10),
            json_values, max_size=16))
    raw = synthetic_raw()
    if draw(st.booleans()):
        raw["hand_written"] = draw(st.lists(path_values, min_size=1, max_size=2))
        return raw
    for _ in range(draw(st.integers(min_value=1, max_value=3))):
        key = draw(st.sampled_from(recipe.FIELDS + recipe.OPTIONAL_FIELDS))
        value = raw.get(key)
        if key not in raw:
            raw[key] = draw(field_values)
        elif isinstance(value, dict) and value and draw(st.booleans()):
            sub = draw(st.sampled_from(sorted(value)))
            value[sub] = draw(field_values)
        elif isinstance(value, list) and value and draw(st.booleans()):
            value.append(draw(field_values))
        elif draw(st.booleans()):
            del raw[key]
        else:
            raw[key] = draw(field_values)
    return raw


class LoadPropertyTest(unittest.TestCase):
    """**Validates: Requirements 1.1 to 1.8, 1.10, 1.11**"""

    @settings(max_examples=300, deadline=None,
              suppress_health_check=[HealthCheck.too_slow])
    @given(recipe_objects())
    def test_load_or_one_stop_at_recipe(self, raw):
        with tempfile.TemporaryDirectory(prefix="synthetic-recipe-") as tmp:
            folder = write_folder(Path(tmp), raw)
            try:
                loaded = recipe.load(folder)
            except Stop as stop:
                self.assertEqual(stop.step, "recipe")
                self.assertTrue(stop.message.startswith(str(folder)))
                self.assertNotIn("\n", stop.message)
                return
            self.assertIsInstance(loaded, recipe.Recipe)
            checktext.check_text(loaded)


class DrvListTest(_TempCase):
    """Requirement 4.14: ppds.drv as one path or a list of paths."""
    def test_text_and_list_of_one_load_the_same(self):
        text = recipe.load(write_folder(self.root))
        raw = synthetic_raw()
        raw["ppds"] = {"kind": "ppdc", "drv": ["synthetic.drv"]}
        listed = recipe.load(write_folder(self.root, raw))
        self.assertEqual(text.ppds.drv, ["synthetic.drv"])
        self.assertEqual(listed.ppds.drv, ["synthetic.drv"])
        self.assertIn("  Settings files: made by ppdc from synthetic.drv\n", checktext.check_text(listed))

    def test_several_paths_in_order_and_check_line(self):
        raw = synthetic_raw()
        raw["ppds"] = {"kind": "ppdc", "drv": ["b/two.drv", "a/one.drv"]}
        loaded = recipe.load(write_folder(self.root, raw))
        self.assertEqual(loaded.ppds.drv, ["b/two.drv", "a/one.drv"])
        self.assertIn("  Settings files: made by ppdc from b/two.drv, a/one.drv\n",
                      checktext.check_text(loaded))

    def test_bad_drv_values(self):
        self.check_cases([
            ("empty list", setter("ppds", "drv", []), "ppds.drv",
             "must be a path or a non-empty list of paths"),
            ("number", setter("ppds", "drv", 3), "ppds.drv",
             "must be a path or a non-empty list of paths"),
            ("entry not text", setter("ppds", "drv", ["a.drv", 3]), "ppds.drv[2]", "must be text"),
            ("entry dot dot", setter("ppds", "drv", ["a.drv", "../b.drv"]), "ppds.drv[2]",
             "must not contain a .. part: ../b.drv"),
            ("entry absolute", setter("ppds", "drv", ["/a.drv"]), "ppds.drv[1]",
             "must be a relative path, not /a.drv"),
            ("twice", setter("ppds", "drv", ["a.drv", "b.drv", "a.drv"]), "ppds.drv[3]",
             "names a.drv, like ppds.drv[1]"),
        ])


_DRV_PATH = st.from_regex(r"[a-z]{1,4}(/[a-z]{1,4}){0,2}\.drv", fullmatch=True)


class DrvListPropertyTest(unittest.TestCase):
    """**Validates: Requirement 4.14**"""
    @settings(max_examples=100, deadline=None,
              suppress_health_check=[HealthCheck.too_slow])
    @given(st.lists(_DRV_PATH, min_size=1, max_size=6))
    def test_list_loads_in_order_or_stops_at_the_first_repeat(self, paths):
        raw = synthetic_raw()
        raw["ppds"] = {"kind": "ppdc", "drv": paths}
        with tempfile.TemporaryDirectory(prefix="synthetic-recipe-") as tmp:
            folder = write_folder(Path(tmp), raw)
            repeats = [i for i, p in enumerate(paths) if p in paths[:i]]
            if not repeats:
                self.assertEqual(recipe.load(folder).ppds.drv, paths)
                return
            i = repeats[0]
            with self.assertRaises(Stop) as caught:
                recipe.load(folder)
            self.assertEqual(
                caught.exception.message,
                f'{folder / "recipe.json"}: field "ppds.drv[{i + 1}]" names {paths[i]}, '
                f'like ppds.drv[{paths.index(paths[i]) + 1}]')


if __name__ == "__main__":
    unittest.main()
