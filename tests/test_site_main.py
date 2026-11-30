from __future__ import annotations
# Tests for resurrect/site/__main__.py: the command line, every stop line
# and printed line of "Error Handling" in the website design, the exit
# status, the files written and the success summary.
#
# Each test calls main([...]) with --out and --recipes in a temporary
# folder and captures standard output and standard error. All inputs are
# synthetic (tests/site_inputs.py). No network, no printer, no sudo.
import argparse
import contextlib
import copy
import errno
import io
import os
import stat
import tempfile
import unittest
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, List, Optional, Tuple
from unittest import mock
from urllib.parse import quote, unquote

from hypothesis import HealthCheck, assume, given, settings
from hypothesis import strategies as st

from resurrect.builder.data import dumps
from resurrect.builder.errors import Stop
from resurrect.site import __main__ as site_main
from resurrect.site.pages import SCREENSHOTS

SCREENSHOT_FILES = [name for _step, _sub, name, _alt in SCREENSHOTS]
from resurrect.site import checks, datafile, pages, privacy, texts
from resurrect.site import reports as reports_module
from resurrect.site.__main__ import main
from resurrect.site.output import MARK_NAME, MARK_TEXT
from resurrect.site.reports import LISTS as REPORT_LISTS
from resurrect.site.script import SEARCH_SCRIPT
from tests.test_site_datafile import _broken
from tests.test_site_privacy import _FIELDS as _PRIVATE_FIELDS
from tests.test_site_privacy import _private_case
from tests.test_site_reports import bad_choices as bad_report_choices
from tests.test_site_reports import _safe_text, _unknown_key, _valid_reports
from tests.site_inputs import (ARCHIVE_BYTES, ARCHIVE_FILE, DRIVER_ID,
                               PACKAGE_BYTES, PACKAGE_FILE, SETTINGS_FOLDER,
                               SiteInputs, synthetic_data, synthetic_reports,
                               write_data_file, write_reports)

# The Banned_Phrase list of the requirements glossary, held here as
# literal text so it cannot drift from the requirements.
BANNED_PHRASES = (
    "no working driver",
    "offers no driver",
    "does not offer a driver",
    "doesn't offer a driver",
    "has no driver",
    "no driver exists",
    "no driver is available",
    "reverse engineer",
    "reverse-engineer",
)
OTHER_SHA = "f" * 64
BASE = "https://example.invalid/synthetic/releases/download/"
BASE_SHOWN = "https://example.invalid/synthetic/releases/download"
TAG = f"{DRIVER_ID}-1.0"
MODEL_PAGES = ["synthetic-one.html", "synthetic-two.html"]
BUILD_PAGE = "build-it-yourself.html"
# --release-base needs --repository (Requirement 9.4).
REPOSITORY = "https://example.invalid/synthetic/repository"


def snapshot(path) -> Any:
    """Everything at path without following links: kind, mode, bytes."""
    path = os.fspath(path)
    info = os.lstat(path)
    if stat.S_ISLNK(info.st_mode):
        return ("link", os.readlink(path))
    if stat.S_ISDIR(info.st_mode):
        return ("dir", stat.S_IMODE(info.st_mode),
                {name: snapshot(os.path.join(path, name))
                 for name in sorted(os.listdir(path))})
    with open(path, "rb") as handle:
        return ("file", stat.S_IMODE(info.st_mode), handle.read())


def run(args: List[str]) -> Tuple[int, str, str]:
    """main(args) with standard output and standard error captured. An
    argparse exit (SystemExit) gives its code."""
    stdout, stderr = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        try:
            code = main(args)
        except SystemExit as exc:
            code = exc.code
    return code, stdout.getvalue(), stderr.getvalue()


class _Links(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.hrefs: List[str] = []

    def handle_starttag(self, tag, attrs) -> None:
        if tag == "a":
            for name, value in attrs:
                if name == "href" and value is not None:
                    self.hrefs.append(value)


def hrefs(html: str) -> List[str]:
    reader = _Links()
    reader.feed(html)
    reader.close()
    return reader.hrefs


class MainTestCase(unittest.TestCase):
    """A synthetic Data_File, a recipes folder and a marked --out folder
    with content of an earlier run."""

    data: Optional[dict] = None
    reports: Any = None

    def setUp(self) -> None:
        self.inputs = SiteInputs(data=self.data, reports=self.reports)
        self.addCleanup(self.inputs.close)
        self.root = Path(os.path.realpath(self.inputs.root))
        self.data_file = self.root / "dist" / "data.json"
        self.recipes = self.root / "recipes"
        self.out = self.root / "site"
        self.reports_path = self.recipes / DRIVER_ID / "reports.json"

    def make_marked_out(self) -> None:
        self.out.mkdir()
        (self.out / MARK_NAME).write_bytes(MARK_TEXT.encode("utf-8"))
        (self.out / "old-page.html").write_bytes(b"<p>synthetic old page</p>\n")
        (self.out / "old").mkdir()
        (self.out / "old" / "note.txt").write_bytes(b"synthetic old note\n")

    def args(self, *extra: str, data_files: Optional[List[str]] = None
             ) -> List[str]:
        files = data_files if data_files is not None else [str(self.data_file)]
        return files + ["--out", str(self.out),
                        "--recipes", str(self.recipes)] + list(extra)

    def write_data(self, data: dict, package_bytes: bytes = PACKAGE_BYTES,
                   archive_bytes: bytes = ARCHIVE_BYTES) -> None:
        write_data_file(self.root / "dist", data, package_bytes, archive_bytes)

    def write_reports(self, reports: Any) -> None:
        write_reports(self.recipes, reports)

    def assert_stop(self, args: List[str], line: str) -> Tuple[str, str]:
        """Run with a marked --out; exit 1, exactly the given line on
        standard error, and --out and its parent byte for byte unchanged."""
        if not os.path.lexists(self.out):
            self.make_marked_out()
        before = snapshot(self.out)
        parent_before = sorted(os.listdir(self.root))
        code, out, err = run(args)
        self.assertEqual(code, 1, err)
        self.assertEqual(err, line + "\n")
        self.assertEqual(snapshot(self.out), before)
        self.assertEqual(sorted(os.listdir(self.root)), parent_before)
        return out, err

    def page(self, name: str) -> str:
        return (self.out / name).read_text(encoding="utf-8")


class OutputStopTest(MainTestCase):
    def test_out_is_a_symbolic_link(self) -> None:
        target = self.root / "elsewhere"
        target.mkdir()
        (target / "keep.txt").write_bytes(b"synthetic keep\n")
        os.symlink(target, self.out)
        target_before = snapshot(target)
        self.assert_stop(self.args(),
                         f"Stopped at output: {self.out} is a symbolic link. "
                         "Choose another --out.")
        self.assertEqual(snapshot(target), target_before)

    def test_out_is_a_file(self) -> None:
        self.out.write_bytes(b"synthetic file\n")
        self.assert_stop(self.args(),
                         f"Stopped at output: {self.out} exists and is not a "
                         "folder. Choose another --out.")

    def test_out_not_empty_and_not_marked(self) -> None:
        self.out.mkdir()
        (self.out / "mine.txt").write_bytes(b"synthetic file of the human\n")
        self.assert_stop(self.args(),
                         f"Stopped at output: {self.out} is not empty and was "
                         "not written by the site generator. Choose another "
                         "--out or empty it yourself.")

    def test_rename_fails_during_swap(self) -> None:
        real_rename = os.rename
        calls = []

        def rename(src, dst):
            calls.append((src, dst))
            if len(calls) == 2:
                raise OSError(errno.EACCES, "Permission denied")
            return real_rename(src, dst)

        self.make_marked_out()
        with mock.patch("os.rename", side_effect=rename):
            self.assert_stop(self.args(),
                             f"Stopped at output: cannot write {self.out}: "
                             "Permission denied.")

    def test_partial_folder_is_a_symbolic_link(self) -> None:
        target = self.root / "partial-target"
        target.mkdir()
        link = self.root / ".site.partial-synthetic"

        def mkdtemp(prefix=None, dir=None):
            os.symlink(target, link)
            return str(link)

        self.make_marked_out()
        before = snapshot(self.out)
        with mock.patch("resurrect.site.output.tempfile.mkdtemp",
                        side_effect=mkdtemp):
            code, _, err = run(self.args())
        self.assertEqual(code, 1)
        self.assertEqual(err, f"Stopped at output: {link} is a symbolic link. "
                              "Choose another --out.\n")
        self.assertEqual(snapshot(self.out), before)
        self.assertEqual(os.listdir(target), [])


class DataFileStopTest(MainTestCase):
    def test_missing(self) -> None:
        missing = self.root / "nowhere" / "data.json"
        self.assert_stop(self.args(data_files=[str(missing)]),
                         f"Stopped at data file: {missing} does not exist.")

    def test_not_json(self) -> None:
        self.data_file.write_bytes(b"not json\n")
        self.assert_stop(self.args(),
                         f"Stopped at data file: {self.data_file} is not valid "
                         "JSON: Expecting value at line 1.")

    def test_field_missing(self) -> None:
        data = synthetic_data()
        del data["driver"]["commit"]
        self.write_data(data)
        self.assert_stop(self.args(),
                         f"Stopped at data file: {self.data_file}: the field "
                         "driver.commit is missing or not valid.")

    def test_same_driver_twice(self) -> None:
        second = write_data_file(self.root / "dist2")
        self.assert_stop(self.args(data_files=[str(self.data_file), str(second)]),
                         f"Stopped at data file: {self.data_file} and {second} "
                         f"are both for driver {DRIVER_ID}.")

    def test_development_build_with_release_base(self) -> None:
        self.assert_stop(self.args("--release-base", BASE,
                                   "--repository", REPOSITORY),
                         f"Stopped at data file: {self.data_file} is a "
                         "development build and cannot be published with "
                         "--release-base.")

    def test_archive_not_next_to_it(self) -> None:
        (self.root / "dist" / ARCHIVE_FILE).unlink()
        self.assert_stop(self.args(),
                         f"Stopped at data file: {ARCHIVE_FILE} named in "
                         f"{self.data_file} is not next to it.")

    def test_package_sha256_differs(self) -> None:
        (self.root / "dist" / PACKAGE_FILE).write_bytes(PACKAGE_BYTES + b"x")
        self.assert_stop(self.args(),
                         "Stopped at data file: the SHA-256 of "
                         f"{self.root / 'dist' / PACKAGE_FILE} does not match "
                         f"{self.data_file}.")


class ReportsStopTest(MainTestCase):
    def good(self) -> dict:
        return synthetic_reports(self.inputs.data["package"]["sha256"])

    def test_not_json(self) -> None:
        self.write_reports("not json\n")
        self.assert_stop(self.args(),
                         f"Stopped at reports: {self.reports_path} is not valid "
                         "JSON: Expecting value at line 1.")

    def test_field_missing(self) -> None:
        reports = self.good()
        del reports["print_reports"][0]["date"]
        self.write_reports(reports)
        self.assert_stop(self.args(),
                         f"Stopped at reports: {self.reports_path}: the field "
                         "print_reports[0].date is missing or not valid.")

    def test_unknown_field(self) -> None:
        reports = self.good()
        reports["vendor_notes"][0]["extra"] = "synthetic"
        self.write_reports(reports)
        self.assert_stop(self.args(),
                         f"Stopped at reports: {self.reports_path}: "
                         "vendor_notes[0] has the unknown field extra.")

    def test_model_not_served(self) -> None:
        reports = self.good()
        reports["print_reports"][0]["model_name"] = "Synthetic Excluded"
        self.write_reports(reports)
        self.assert_stop(self.args(),
                         f"Stopped at reports: {self.reports_path}: "
                         'print_reports[0] names the model "Synthetic Excluded", '
                         f"which the package of {DRIVER_ID} does not serve.")

    def test_banned_phrase_in_vendor_note(self) -> None:
        reports = self.good()
        reports["vendor_notes"][0]["sentence"] = "The vendor has  no\ndriver."
        self.write_reports(reports)
        self.assert_stop(self.args(),
                         f"Stopped at reports: {self.reports_path}: "
                         'vendor_notes[0] for "Synthetic One" contains the '
                         'banned phrase "has no driver".')

    def test_private_text_an(self) -> None:
        reports = self.good()
        reports["print_reports"][0]["paper"] = "Printed from 192.0.2.10 fine."
        self.write_reports(reports)
        _, err = self.assert_stop(
            self.args(),
            f"Stopped at reports: {self.reports_path}: print_reports[0] field "
            "paper contains an IPv4 address.")
        self.assertNotIn("192.0.2.10", err)

    def test_private_text_a(self) -> None:
        reports = self.good()
        reports["print_reports"][0]["removed_before"] = ["Queue ABCDE12345"]
        self.write_reports(reports)
        _, err = self.assert_stop(
            self.args(),
            f"Stopped at reports: {self.reports_path}: print_reports[0] field "
            "removed_before[0] contains a serial number.")
        self.assertNotIn("ABCDE12345", err)


class PagesStopTest(MainTestCase):
    def with_models(self, *names: str) -> None:
        data = synthetic_data()
        for model, name in zip(data["models"], names):
            model["model_name"] = name
        self.write_data(data)

    def test_slug_clash(self) -> None:
        self.with_models("Synthetic One", "SYNTHETIC one")
        self.assert_stop(self.args(),
                         'Stopped at pages: the models "Synthetic One" '
                         f'({DRIVER_ID}) and "SYNTHETIC one" ({DRIVER_ID}) both '
                         "have the slug synthetic-one.")

    def test_empty_slug(self) -> None:
        self.with_models("Synthetic One", "***")
        self.assert_stop(self.args(),
                         f'Stopped at pages: the model "***" ({DRIVER_ID}) '
                         "gives an empty slug.")

    def test_slug_index(self) -> None:
        self.with_models("Index", "Synthetic Two")
        self.assert_stop(self.args(),
                         f'Stopped at pages: the model "Index" ({DRIVER_ID}) '
                         "gives the slug index, which is reserved.")

    def test_slug_build_it_yourself(self) -> None:
        # The Build_Page name is reserved too (Requirement 2.5).
        self.with_models("Synthetic One", "Build It Yourself")
        self.assert_stop(self.args(),
                         'Stopped at pages: the model "Build It Yourself" '
                         f"({DRIVER_ID}) gives the slug build-it-yourself, "
                         "which is reserved.")

    def test_settings_file_without_prefix(self) -> None:
        data = synthetic_data()
        path = f"{SETTINGS_FOLDER}Other-Synthetic.ppd.gz"
        data["installed"].insert(0, {"path": path, "mode": "644"})
        self.write_data(data)
        self.assert_stop(self.args(),
                         f"Stopped at pages: the installed path {path} is in "
                         "the settings folder but does not start with "
                         f"Resurrect-{DRIVER_ID}-.")

    def test_banned_phrase_in_driver_credit(self) -> None:
        data = synthetic_data()
        data["driver"]["credit"] = "A synthetic author whose vendor has no driver"
        self.write_data(data)
        self.assert_stop(self.args(),
                         "Stopped at pages: index.html contains the banned "
                         'phrase "has no driver".')

    def home_returns(self, html: str, line: str) -> None:
        with mock.patch("resurrect.site.pages.home_page", return_value=html):
            self.assert_stop(self.args(), line)

    def test_script_element(self) -> None:
        self.home_returns('<html lang="en"><script></script></html>',
                          "Stopped at pages: index.html must have exactly one "
                          'script element, <script src="search.js" '
                          "defer></script>.")

    def test_event_attribute(self) -> None:
        self.home_returns('<html lang="en"><p onClick="x">synthetic</p></html>',
                          "Stopped at pages: index.html contains the event "
                          "attribute onclick.")

    def test_javascript_link(self) -> None:
        self.home_returns('<html lang="en"><a href=" JavaScript:x">s</a></html>',
                          "Stopped at pages: index.html contains a "
                          "javascript: link.")


OTHER_ID = "synthetic-other"
# Slugs of the models whose names the property does not draw.
FIXED_NAMES = ("Synthetic Fixed First", "Synthetic Fixed Second")


def other_driver_data() -> dict:
    """A second synthetic Data_File for the driver OTHER_ID, with its own
    Package, Source_Archive, installed paths and settings files."""
    data = synthetic_data()
    data["driver"]["id"] = OTHER_ID
    data["package"]["file"] = PACKAGE_FILE.replace(DRIVER_ID, OTHER_ID)
    data["package"]["identifiers"] = [
        value.replace(f".{DRIVER_ID}.", f".{OTHER_ID}.")
        for value in data["package"]["identifiers"]]
    data["source_archive"]["file"] = ARCHIVE_FILE.replace(DRIVER_ID, OTHER_ID)
    for entry in data["installed"]:
        entry["path"] = entry["path"].replace(f"Resurrect-{DRIVER_ID}-",
                                              f"Resurrect-{OTHER_ID}-")
        entry["path"] = entry["path"].replace(f"/Resurrect/{DRIVER_ID}/",
                                              f"/Resurrect/{OTHER_ID}/")
    for model in data["models"]:
        model["settings_file"] = model["settings_file"].replace(
            f"Resurrect-{DRIVER_ID}-", f"Resurrect-{OTHER_ID}-")
    return data


_TOKENS = st.lists(st.text(alphabet="abcdefghijklmnopqrstuvwxyz0123456789",
                           min_size=1, max_size=6),
                   min_size=1, max_size=4)
_SEPARATORS = st.text(alphabet=" -_/.()+,", min_size=1, max_size=3)
_EDGES = st.text(alphabet=" -_/.()+,", min_size=0, max_size=2)


@st.composite
def _spelling(draw, tokens: List[str]) -> str:
    """One model name whose slug is "-".join(tokens): each letter in any
    case, any run of separators between tokens and at the edges."""
    parts = [draw(_EDGES)]
    for i, token in enumerate(tokens):
        if i:
            parts.append(draw(_SEPARATORS))
        parts.append("".join(
            c.upper() if c.isalpha() and draw(st.booleans()) else c
            for c in token))
    parts.append(draw(_EDGES))
    return "".join(parts)


@st.composite
def clashing_names(draw) -> Tuple[str, str, str]:
    """Two different model names with the same slug, and that slug. The
    slug is not empty, not reserved and not the slug of a fixed name;
    neither name holds Private_Text or a Banned_Phrase."""
    tokens = draw(_TOKENS)
    value = "-".join(tokens)
    assume(value != "" and value not in checks.RESERVED_SLUGS)
    assume(value not in {checks.slug(n) for n in FIXED_NAMES})
    first = draw(_spelling(tokens))
    second = draw(_spelling(tokens))
    assume(first != second)
    for name in (first, second):
        assume(name.strip() != "")
        assume(privacy.find_private(name) is None)
        assume(checks.find_banned(name) is None)
    return first, second, value


class SlugClashPropertyTest(unittest.TestCase):
    # Feature: website, Property 5: Slug clashes stop
    # **Validates: Requirements 2.4, 1.13**
    @settings(max_examples=100, deadline=None)
    @given(names=clashing_names(), two_drivers=st.booleans(),
           position=st.sampled_from([0, 1]))
    def test_slug_clash_stops(self, names: Tuple[str, str, str],
                              two_drivers: bool, position: int) -> None:
        first, second, value = names
        self.assertEqual(checks.slug(first), value)
        self.assertEqual(checks.slug(second), value)
        with tempfile.TemporaryDirectory(prefix="synthetic-site-") as temp:
            root = Path(os.path.realpath(temp))
            data = synthetic_data()
            data["models"][0]["model_name"] = first
            if two_drivers:
                data["models"][1]["model_name"] = FIXED_NAMES[0]
                other = other_driver_data()
                other["models"][1 - position]["model_name"] = FIXED_NAMES[1]
                other["models"][position]["model_name"] = second
                files = [write_data_file(root / "dist", data),
                         write_data_file(root / "dist-other", other)]
                second_id = OTHER_ID
            else:
                data["models"][1]["model_name"] = second
                files = [write_data_file(root / "dist", data)]
                second_id = DRIVER_ID
            recipes = root / "recipes"
            recipes.mkdir()
            out = root / "site"
            out.mkdir()
            (out / MARK_NAME).write_bytes(MARK_TEXT.encode("utf-8"))
            (out / "old-page.html").write_bytes(b"<p>synthetic old page</p>\n")
            (out / "old").mkdir()
            (out / "old" / "note.txt").write_bytes(b"synthetic old note\n")
            before = snapshot(out)
            parent_before = sorted(os.listdir(root))

            code, _, err = run([str(f) for f in files]
                               + ["--out", str(out), "--recipes", str(recipes)])

            self.assertEqual(code, 1, err)
            self.assertEqual(
                err,
                f'Stopped at pages: the models "{first}" ({DRIVER_ID}) and '
                f'"{second}" ({second_id}) both have the slug {value}.\n')
            self.assertEqual(snapshot(out), before)
            self.assertEqual(sorted(os.listdir(root)), parent_before)


# Text drawn for Property 6. No "v", so no Banned_Phrase can appear (each
# holds "driver" or "reverse"); no digit, "/", "~", ".", ":" or "@", so no
# Private_Text kind can match except by a rare all-hex UUID, which assume()
# removes. HTML special characters and a non-ASCII letter are included.
_SAFE_ALPHABET = ("abcdefghijklmnopqrstuwxyzABCDEFGHIJKLMNOPQRSTUWXYZ"
                  " &<>'\"(),-\u00e9")
_SAFE_TEXT = st.text(alphabet=_SAFE_ALPHABET, min_size=1, max_size=24).filter(
    lambda t: t.strip() != "" and privacy.find_private(t) is None
    and checks.find_banned(t) is None)
_DATES = st.dates(min_value=date(2000, 1, 1),
                  max_value=date(2099, 12, 31)).map(date.isoformat)
_MACOS = st.lists(st.integers(min_value=0, max_value=99), min_size=1,
                  max_size=3).map(lambda parts: ".".join(map(str, parts)))
_RELEASE_BASES = st.sampled_from([
    BASE, BASE_SHOWN, "https://example.invalid/synthetic/other/download/x"])


@st.composite
def _reports_for(draw, model_names: List[str], sha: str) -> Optional[dict]:
    """None (no Reports_File) or a valid Reports_File for these models,
    with each report shown or left out by its SHA-256."""
    if draw(st.booleans()):
        return None
    shas = st.sampled_from([sha, OTHER_SHA])
    models = st.sampled_from(model_names)

    @st.composite
    def print_report(d) -> dict:
        if d(st.booleans()):
            before = d(st.integers(min_value=0, max_value=10 ** 6))
            after = before + d(st.integers(min_value=1, max_value=50))
            not_checked = d(st.lists(_SAFE_TEXT, max_size=2))
        else:
            before = after = None
            not_checked = d(st.lists(_SAFE_TEXT, min_size=1, max_size=2))
        return {
            "model_name": d(models),
            "date": d(_DATES),
            "macos": d(_MACOS),
            "package_sha256": d(shas),
            "use_filled_by": d(st.sampled_from(["macos", "human"])),
            "job": d(_SAFE_TEXT),
            "page_counter_before": before,
            "page_counter_after": after,
            "not_checked": not_checked,
            "paper": d(_SAFE_TEXT),
            "removed_before": d(st.lists(_SAFE_TEXT, max_size=2)),
        }

    vendor_note = st.fixed_dictionaries({
        "model_name": models, "sentence": _SAFE_TEXT, "checked": _DATES})
    removal_report = st.fixed_dictionaries({
        "date": _DATES, "macos": _MACOS, "package_sha256": shas})
    return {
        "format": 1,
        "print_reports": draw(st.lists(print_report(), max_size=3)),
        "vendor_notes": draw(st.lists(vendor_note, max_size=2)),
        "removal_reports": draw(st.lists(removal_report, max_size=2)),
    }


@st.composite
def determinism_inputs(draw) -> Tuple[List[dict], List[Optional[dict]],
                                      Optional[str]]:
    """Valid Data_Files (one or two drivers), their Reports_Files or None,
    and a Release_Base or None. With a Release_Base every Data_File is not
    a development build."""
    release_base = draw(st.one_of(st.none(), _RELEASE_BASES))
    datas = [synthetic_data()]
    if draw(st.booleans()):
        datas.append(other_driver_data())
    slugs = set()
    for data in datas:
        if release_base is not None:
            data["development_build"] = False
        else:
            data["development_build"] = draw(st.booleans())
        for model in data["models"]:
            name = draw(_SAFE_TEXT)
            value = checks.slug(name)
            assume(value != "" and value not in checks.RESERVED_SLUGS
                   and value not in slugs)
            slugs.add(value)
            model["model_name"] = name
            model["use_name"] = draw(_SAFE_TEXT)
    reports = [draw(_reports_for([m["model_name"] for m in data["models"]],
                                 data["package"]["sha256"]))
               for data in datas]
    return datas, reports, release_base


def tree(path: Path) -> dict:
    """Every file under path, by relative name, with its bytes."""
    found = {}
    for folder, _, names in os.walk(path):
        for name in names:
            full = Path(folder) / name
            found[str(full.relative_to(path))] = full.read_bytes()
    return found


class DeterminismPropertyTest(unittest.TestCase):
    # Feature: website, Property 6: Determinism
    # **Validates: Requirements 2.9**
    @settings(max_examples=100, deadline=None)
    @given(inputs=determinism_inputs())
    def test_same_inputs_give_same_files(
            self, inputs: Tuple[List[dict], List[Optional[dict]],
                                Optional[str]]) -> None:
        datas, reports, release_base = inputs
        with tempfile.TemporaryDirectory(prefix="synthetic-site-a-") as a, \
                tempfile.TemporaryDirectory(prefix="synthetic-site-b-") as b:
            roots = [Path(os.path.realpath(a)), Path(os.path.realpath(b))]
            # Two runs from the inputs in the first folder, one run from
            # the same inputs in the second folder (another absolute path).
            outs = []
            for root, runs in zip(roots, (2, 1)):
                files = [write_data_file(root / f"dist-{i}", data)
                         for i, data in enumerate(datas)]
                recipes = root / "recipes"
                recipes.mkdir()
                for data, entry in zip(datas, reports):
                    if entry is not None:
                        write_reports(recipes, entry, data["driver"]["id"])
                for n in range(runs):
                    out = root / f"site-{n}"
                    out.mkdir()
                    args = [str(f) for f in files] + [
                        "--out", str(out), "--recipes", str(recipes)]
                    if release_base is not None:
                        args += ["--release-base", release_base,
                                 "--repository", REPOSITORY]
                    code, _, err = run(args)
                    self.assertEqual((code, err), (0, ""))
                    outs.append(out)

            first = tree(outs[0])
            self.assertEqual(first[MARK_NAME], MARK_TEXT.encode("utf-8"))
            self.assertIn("index.html", first)
            for data in datas:
                copied = {data["package"]["file"],
                          data["source_archive"]["file"]}
                if release_base is None:
                    self.assertTrue(copied <= set(first))
                else:
                    self.assertFalse(copied & set(first))
            for out in outs[1:]:
                self.assertEqual(tree(out), first)
            for root in roots:
                for name, content in first.items():
                    self.assertNotIn(str(root).encode("utf-8"), content, name)


class ArgumentTest(MainTestCase):
    """Exit 2 from argparse before anything is read or written."""

    def assert_exit_2(self, args: List[str], last_line: str) -> None:
        with mock.patch.object(datafile, "load_data_files") as load, \
                mock.patch.object(Path, "read_bytes") as read_bytes, \
                mock.patch("resurrect.site.output.check_out") as check_out, \
                mock.patch("resurrect.site.output.write_site") as write_site:
            code, out, err = run(args)
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertEqual(err.splitlines()[-1], last_line)
        for spy in (load, read_bytes, check_out, write_site):
            spy.assert_not_called()
        self.assertFalse(os.path.lexists(self.out))
        self.assertEqual(sorted(os.listdir(self.root)),
                         ["dist", "recipes"])

    def test_no_data_file(self) -> None:
        self.assert_exit_2(["--out", str(self.out), "--recipes", str(self.recipes)],
                           "python3 -m resurrect.site: error: the following "
                           "arguments are required: data-file")

    def test_unknown_option(self) -> None:
        self.assert_exit_2(self.args("--bogus"),
                           "python3 -m resurrect.site: error: unrecognized "
                           "arguments: --bogus")

    def test_bad_release_base(self) -> None:
        self.assert_exit_2(self.args("--release-base", "http://example.invalid/x"),
                           "python3 -m resurrect.site: error: argument "
                           "--release-base: 'http://example.invalid/x' is not "
                           "an https:// URL with a host name.")

    def test_bad_repository(self) -> None:
        # Requirement 9.3: http, no host, a query, a fragment, not a URL.
        for value in ("http://example.invalid/synthetic",
                      "https:///synthetic",
                      "https://example.invalid/synthetic?tab=readme",
                      "https://example.invalid/synthetic#readme",
                      "synthetic repository"):
            with self.subTest(value=value):
                self.assert_exit_2(
                    self.args("--repository", value),
                    "python3 -m resurrect.site: error: argument "
                    f"--repository: '{value}' is not an https:// URL with "
                    "a host name.")

    def test_release_base_without_repository(self) -> None:
        # Requirement 9.4.
        self.assert_exit_2(self.args("--release-base", BASE),
                           "python3 -m resurrect.site: error: --repository "
                           "is required with --release-base")


class SuccessTest(MainTestCase):
    def test_files_and_summary_without_reports(self) -> None:
        code, out, err = run(self.args())
        self.assertEqual(err, "")
        self.assertEqual(code, 0)
        self.assertEqual(out, "".join(line + "\n" for line in [
            f"No reports for {DRIVER_ID}: {self.reports_path} does not exist.",
            f"Site written to {self.out}:",
            "  index.html",
            f"  {BUILD_PAGE}",
            "  synthetic-one.html",
            "  synthetic-two.html",
            f"Download links point to copies in {self.out}.",
        ]))
        self.assertEqual(sorted(os.listdir(self.out)), sorted([
            MARK_NAME, "index.html", BUILD_PAGE, "style.css", "search.js",
            "icon.svg", "icon.png", PACKAGE_FILE, ARCHIVE_FILE, *SCREENSHOT_FILES,
        ] + MODEL_PAGES))
        self.assertEqual((self.out / MARK_NAME).read_bytes(),
                         MARK_TEXT.encode("utf-8"))
        self.assertEqual((self.out / "style.css").read_text(encoding="utf-8"),
                         pages.STYLESHEET)
        self.assertEqual((self.out / PACKAGE_FILE).read_bytes(), PACKAGE_BYTES)
        self.assertEqual((self.out / ARCHIVE_FILE).read_bytes(), ARCHIVE_BYTES)
        for name in MODEL_PAGES:
            text = checks.page_text(self.page(name))
            self.assertIn(texts.NOT_REPORTED, text)
            self.assertIn(texts.REMOVAL_UNTRIED, text)
        # The relative links to the copies resolve from every page.
        for name in ["index.html"] + MODEL_PAGES:
            for href in hrefs(self.page(name)):
                if href in (PACKAGE_FILE, ARCHIVE_FILE):
                    self.assertTrue((self.out / href).is_file())
        for name in MODEL_PAGES:
            links = hrefs(self.page(name))
            self.assertIn(PACKAGE_FILE, links)
            self.assertIn(ARCHIVE_FILE, links)

    def test_marked_out_is_replaced(self) -> None:
        self.make_marked_out()
        code, _, err = run(self.args())
        self.assertEqual((code, err), (0, ""))
        self.assertFalse((self.out / "old-page.html").exists())
        self.assertFalse((self.out / "old").exists())
        self.assertEqual(sorted(os.listdir(self.root)),
                         ["dist", "recipes", "site"])

    def test_left_out_reports(self) -> None:
        sha = self.inputs.data["package"]["sha256"]
        reports = synthetic_reports(sha)
        reports["print_reports"][0]["package_sha256"] = OTHER_SHA
        reports["removal_reports"][0]["package_sha256"] = OTHER_SHA
        self.write_reports(reports)
        code, out, err = run(self.args())
        self.assertEqual((code, err), (0, ""))
        lines = out.splitlines()
        self.assertEqual(lines[:2], [
            "Left out a print report for Synthetic One on 2026-01-02: its "
            f"SHA-256 {OTHER_SHA} is not the package SHA-256.",
            f"Left out a removal report for {DRIVER_ID} on 2026-01-04: its "
            f"SHA-256 {OTHER_SHA} is not the package SHA-256.",
        ])
        self.assertEqual(lines[2], f"Site written to {self.out}:")
        text = checks.page_text(self.page("synthetic-one.html"))
        self.assertIn(texts.NOT_REPORTED, text)
        self.assertIn(texts.REMOVAL_UNTRIED, text)

    def test_only_given_files_are_read(self) -> None:
        self.write_reports(synthetic_reports(self.inputs.data["package"]["sha256"]))
        write_reports(self.recipes, "not json, synthetic\n", driver_id="other")
        broken_dist = self.root / "dist-other"
        broken_dist.mkdir()
        (broken_dist / "data.json").write_bytes(b"not json, synthetic\n")
        read = []
        real = Path.read_bytes

        def read_bytes(path):
            read.append(Path(path))
            return real(path)

        with mock.patch.object(Path, "read_bytes", autospec=True,
                               side_effect=read_bytes):
            code, out, err = run(self.args())
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(read, [self.data_file, self.reports_path])
        self.assertNotIn("No reports", out)

    def test_default_out(self) -> None:
        work = self.root / "work"
        work.mkdir()
        here = os.getcwd()
        os.chdir(work)
        try:
            code, out, err = run([str(self.data_file),
                                  "--recipes", str(self.recipes)])
        finally:
            os.chdir(here)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Site written to build/site:\n", out)
        self.assertTrue(out.endswith(
            "Download links point to copies in build/site.\n"))
        self.assertTrue((work / "build" / "site" / "index.html").is_file())
        self.assertEqual(sorted(os.listdir(work)), ["build"])

    def test_development_line_on_every_page(self) -> None:
        code, _, _ = run(self.args())
        self.assertEqual(code, 0)
        for name in ["index.html"] + MODEL_PAGES:
            self.assertIn(texts.DEVELOPMENT, checks.page_text(self.page(name)))
        self.assertEqual(texts.DEVELOPMENT, "Development build. Do not publish.")


class ReleaseBaseTest(MainTestCase):
    data = synthetic_data(development_build=False)

    def test_links_and_no_copies(self) -> None:
        with mock.patch("socket.socket",
                        side_effect=OSError("synthetic: no network in tests")) \
                as sock:
            code, out, err = run(self.args("--release-base", BASE,
                                           "--repository", REPOSITORY))
        self.assertEqual((code, err), (0, ""))
        sock.assert_not_called()
        self.assertTrue(out.endswith(
            f"Download links point to {BASE_SHOWN}/.\n"))
        self.assertEqual(sorted(os.listdir(self.out)), sorted(
            [MARK_NAME, "index.html", BUILD_PAGE, "style.css", "search.js",
             "icon.svg", "icon.png", *SCREENSHOT_FILES]
            + MODEL_PAGES))
        for name in MODEL_PAGES:
            links = hrefs(self.page(name))
            self.assertIn(f"{BASE_SHOWN}/{TAG}/{PACKAGE_FILE}", links)
            self.assertIn(f"{BASE_SHOWN}/{TAG}/{ARCHIVE_FILE}", links)
            self.assertNotIn(PACKAGE_FILE, links)
            self.assertNotIn(texts.DEVELOPMENT,
                             checks.page_text(self.page(name)))


BAD_BASE_LINE = ("python3 -m resurrect.site: error: argument --release-base: "
                 "'{value}' is not an https:// URL with a host name.")
_LABEL = st.text(alphabet="abcdefghijklmnopqrstuvwxyz0123456789", min_size=1,
                 max_size=8)
_HOST = st.lists(_LABEL, min_size=1, max_size=3).map(".".join)
_PORT = st.one_of(st.just(""), st.integers(min_value=1, max_value=65535).map(
    lambda n: f":{n}"))
# Path characters of RFC 3986 without "?" and "#", "/" included, so a path
# may hold empty segments.
_PATH = st.text(alphabet="abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
                         "0123456789-._~!$&'()*+,;=:@%/", max_size=20)
_ANY_TEXT = st.text(max_size=20)


@st.composite
def accepted_base(draw) -> Tuple[str, str]:
    """An accepted Release_Base with any number of trailing / and the same
    base without them."""
    stem = "https://" + draw(_HOST) + draw(_PORT)
    path = draw(_PATH).rstrip("/")
    if path:
        stem += "/" + path
    return stem + "/" * draw(st.integers(min_value=0, max_value=4)), stem


@st.composite
def rejected_base(draw) -> str:
    """A value that is not https with a host name, or has a query or a
    fragment."""
    stem, _ = draw(accepted_base())
    kind = draw(st.sampled_from(["scheme", "no host", "query", "fragment",
                                 "text"]))
    if kind == "scheme":
        scheme = draw(st.sampled_from(["http", "ftp", "file", "HTTPS", "Https",
                                       "javascript", "httpss", ""]))
        sep = draw(st.sampled_from(["://", ":/", ":"]))
        return scheme + sep + stem[len("https://"):]
    if kind == "no host":
        return "https://" + draw(st.sampled_from(["", ":443", "@"])) + \
            draw(st.one_of(st.just(""), _PATH.map(lambda p: "/" + p)))
    if kind == "query":
        return stem + "?" + draw(_ANY_TEXT)
    if kind == "fragment":
        return stem + "#" + draw(_ANY_TEXT)
    return draw(st.text(max_size=30).filter(
        lambda v: not v.startswith("https://")))


def expected_link(stem: str, tag: str, file_name: str) -> str:
    return stem + "/" + quote(tag, safe="") + "/" + quote(file_name, safe="")


# File names and versions for the main-based part: no "v", so no
# Banned_Phrase; characters that quote() must escape are included. File
# names hold no "/" and do not start with "."; a version may hold "/".
_NAME_ALPHABET = ("abcdefghijklmnopqrstuwxyzABCDEFGHIJKLMNOPQRSTUWXYZ0123456789"
                  " -_+.%&#?=~!@,;'()\u00e9")
# A file name is never one the Generator writes itself: index.html,
# style.css, search.js, icon.svg, icon.png, the mark, or any page. Every name
# ending in ".html" is left out, which covers every <slug>.html. Compared
# case-insensitively.
_SITE_NAMES = {"index.html", "style.css", "search.js", "icon.svg", "icon.png",
               MARK_NAME}
_FILE_NAME = st.text(alphabet=_NAME_ALPHABET, min_size=1, max_size=30).filter(
    lambda n: not n.startswith(".") and n.strip() != ""
    and n.lower() not in _SITE_NAMES and not n.lower().endswith(".html")
    # data.json is the Data_File in the same folder; writing it would overwrite it.
    and n.lower() != "data.json")
_VERSION = st.text(alphabet=_NAME_ALPHABET + "/", min_size=1,
                   max_size=12).filter(lambda v: v.strip() != "")


class ReleaseLinkPropertyTest(MainTestCase):
    # Feature: website, Property 9: Release links
    # **Validates: Requirements 5.3, 5.4**

    @settings(max_examples=200, deadline=None)
    @given(base=accepted_base(), driver_id=st.from_regex(
        r"[a-z0-9]+(-[a-z0-9]+)*", fullmatch=True), version=_ANY_TEXT,
        file_name=_ANY_TEXT)
    def test_file_link(self, base: Tuple[str, str], driver_id: str,
                       version: str, file_name: str) -> None:
        value, stem = base
        self.assertEqual(site_main.release_base(value), value)
        data = synthetic_data()
        data["driver"]["id"] = driver_id
        data["package"]["version"] = version
        driver = datafile.Driver(data=data, path=Path("data.json"),
                                 folder=Path("."))
        tag = site_main.release_tag(driver)
        self.assertEqual(tag, f"{driver_id}-{version}")
        link = site_main.file_link(file_name, value, tag)
        self.assertEqual(link, expected_link(stem, tag, file_name))
        # Exactly one / between the base and the tag and between the tag
        # and the file name.
        rest = link[len(stem):]
        self.assertTrue(rest.startswith("/"))
        parts = rest[1:].split("/")
        self.assertEqual(len(parts), 2)
        self.assertEqual([unquote(p) for p in parts], [tag, file_name])
        # Without a Release_Base the link is the quoted file name.
        self.assertEqual(site_main.file_link(file_name, None, tag),
                         quote(file_name, safe=""))

    @settings(max_examples=100, deadline=None)
    @given(base=accepted_base(), version=_VERSION,
           names=st.tuples(_FILE_NAME, _FILE_NAME).filter(
               lambda t: t[0].lower() != t[1].lower()))
    def test_href_on_model_page(self, base: Tuple[str, str], version: str,
                                names: Tuple[str, str]) -> None:
        value, stem = base
        package_file, archive_file = names
        data = synthetic_data(development_build=False)
        data["package"]["version"] = version
        data["package"]["file"] = package_file
        data["source_archive"]["file"] = archive_file
        tag = f"{DRIVER_ID}-{version}"
        with tempfile.TemporaryDirectory(prefix="synthetic-site-") as temp:
            root = Path(os.path.realpath(temp))
            data_file = write_data_file(root / "dist", data)
            recipes = root / "recipes"
            recipes.mkdir()
            out = root / "site"
            with mock.patch("socket.socket", side_effect=OSError(
                    "synthetic: no network in tests")) as sock:
                code, _, err = run([str(data_file), "--out", str(out),
                                    "--recipes", str(recipes),
                                    f"--release-base={value}",
                                    "--repository", REPOSITORY])
            self.assertEqual((code, err), (0, ""))
            sock.assert_not_called()
            self.assertFalse({package_file, archive_file}
                             & set(os.listdir(out)))
            for name in MODEL_PAGES:
                links = hrefs((out / name).read_text(encoding="utf-8"))
                self.assertIn(expected_link(stem, tag, package_file), links)
                self.assertIn(expected_link(stem, tag, archive_file), links)

    @settings(max_examples=200, deadline=None)
    @given(value=rejected_base())
    def test_rejected(self, value: str) -> None:
        message = (f"'{value}' is not an https:// URL with a host name.")
        with self.assertRaises(argparse.ArgumentTypeError) as caught:
            site_main.release_base(value)
        self.assertEqual(str(caught.exception), message)
        # The --release-base=value form, so a value that starts with "-"
        # is not read as an option.
        with mock.patch.object(datafile, "load_data_files") as load, \
                mock.patch.object(Path, "read_bytes") as read_bytes, \
                mock.patch("resurrect.site.output.check_out") as check_out, \
                mock.patch("resurrect.site.output.write_site") as write_site, \
                mock.patch("socket.socket", side_effect=OSError(
                    "synthetic: no network in tests")) as sock:
            code, out, err = run(self.args(f"--release-base={value}"))
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertTrue(err.endswith(BAD_BASE_LINE.format(value=value) + "\n"),
                        err)
        for spy in (load, read_bytes, check_out, write_site, sock):
            spy.assert_not_called()
        self.assertFalse(os.path.lexists(self.out))
        self.assertEqual(sorted(os.listdir(self.root)), ["dist", "recipes"])


class BannedPhraseTest(MainTestCase):
    """Requirement 4.5: every generated page is checked for each
    Banned_Phrase."""

    def test_no_banned_phrase_on_any_page(self) -> None:
        self.write_reports(synthetic_reports(self.inputs.data["package"]["sha256"]))
        code, _, err = run(self.args())
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(tuple(checks.BANNED), BANNED_PHRASES)
        names = sorted(n for n in os.listdir(self.out) if n.endswith(".html"))
        self.assertEqual(names, sorted(["index.html", BUILD_PAGE] + MODEL_PAGES))
        for name in names:
            text = checks.page_text(self.page(name))
            normal = " ".join(text.split()).lower()
            self.assertIsNone(checks.find_banned(text), name)
            for phrase in BANNED_PHRASES:
                self.assertNotIn(phrase, normal, name)


class FailureTest(MainTestCase):
    def missing_args(self, *extra: str) -> List[str]:
        return self.args(*extra, data_files=[str(self.root / "none.json")])

    def test_debug_prints_traceback_after_line(self) -> None:
        self.make_marked_out()
        code, _, err = run(self.missing_args("--debug"))
        self.assertEqual(code, 1)
        lines = err.splitlines()
        self.assertEqual(lines[0], f"Stopped at data file: "
                                   f"{self.root / 'none.json'} does not exist.")
        self.assertEqual(lines[1], "Traceback (most recent call last):")
        self.assertIn("Stop", lines[-1])

    def test_no_traceback_without_debug(self) -> None:
        code, _, err = run(self.missing_args())
        self.assertEqual(code, 1)
        self.assertEqual(len(err.splitlines()), 1)
        self.assertNotIn("Traceback", err)

    def test_ctrl_c(self) -> None:
        with mock.patch.object(datafile, "load_data_files",
                               side_effect=KeyboardInterrupt):
            self.assert_stop(self.args(), "Stopped by Ctrl-C.")

    def test_unexpected_exception(self) -> None:
        with mock.patch.object(pages, "model_page",
                               side_effect=RuntimeError("synthetic\n  failure")):
            self.assert_stop(self.args(), "Stopped at pages: synthetic failure.")

    def test_unexpected_exception_with_debug(self) -> None:
        self.make_marked_out()
        before = snapshot(self.out)
        with mock.patch.object(pages, "model_page",
                               side_effect=RuntimeError("synthetic failure")):
            code, _, err = run(self.args("--debug"))
        self.assertEqual(code, 1)
        lines = err.splitlines()
        self.assertEqual(lines[0], "Stopped at pages: synthetic failure.")
        self.assertEqual(lines[1], "Traceback (most recent call last):")
        self.assertEqual(lines[-1], "RuntimeError: synthetic failure")
        self.assertEqual(snapshot(self.out), before)


# Properties 10, 11 and 12, command-line part. The cases are drawn with the
# strategies of the module parts (tests/test_site_datafile.py,
# tests/test_site_reports.py, tests/test_site_privacy.py). The expected
# Stop comes from the module function on the same case; main() must exit 1
# with exactly that Stop as one line on standard error.


@st.composite
def _changed_reports(draw, package_sha: str) -> dict:
    """A valid Reports_File with one key of one entry removed, given a
    value outside its rule, or one unknown key added, as in Property 11
    (module part)."""
    name = draw(st.sampled_from(REPORT_LISTS), label="list")
    reports = draw(_valid_reports(package_sha, name), label="reports")
    entries = reports[name]
    i = draw(st.integers(0, len(entries) - 1), label="position")
    entry = entries[i]
    change = draw(st.sampled_from(("remove", "bad", "unknown")),
                  label="change")
    if change == "unknown":
        key = draw(_unknown_key.filter(lambda k: k not in entry),
                   label="unknown key")
        entry[key] = draw(st.one_of(st.none(), st.integers(), _safe_text),
                          label="value")
    else:
        key = draw(st.sampled_from(sorted(entry)), label="key")
        if change == "remove":
            del entry[key]
        else:
            choices = [value for value, _ in bad_report_choices(entry, key)]
            entry[key] = draw(st.sampled_from(choices), label="bad value")
    return reports


class CommandLineStopPropertyTest(unittest.TestCase):
    """main() on a broken Data_File, a broken Reports_File or a
    Reports_File with Private_Text, with a marked --out folder."""

    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory(prefix="synthetic-site-")
        self.addCleanup(self._temp.cleanup)

    def folder(self) -> Path:
        """A fresh folder for one example, with recipes/ and a marked
        site/ holding content of an earlier run."""
        root = Path(tempfile.mkdtemp(dir=os.path.realpath(self._temp.name)))
        (root / "recipes").mkdir()
        out = root / "site"
        out.mkdir()
        (out / MARK_NAME).write_bytes(MARK_TEXT.encode("utf-8"))
        (out / "old-page.html").write_bytes(b"<p>synthetic old page</p>\n")
        (out / "old").mkdir()
        (out / "old" / "note.txt").write_bytes(b"synthetic old note\n")
        return root

    def assert_main_stops(self, root: Path, data_file: str, expected: Stop,
                          printed: List[str]) -> str:
        """main() exits 1, standard error is exactly the line of the
        expected Stop, standard output holds only the lines printed before
        the stop, and --out and its parent are unchanged."""
        out = root / "site"
        before = snapshot(out)
        parent_before = sorted(os.listdir(root))
        code, stdout, stderr = run([data_file, "--out", str(out),
                                    "--recipes", str(root / "recipes")])
        self.assertEqual(code, 1, stderr)
        self.assertEqual(
            stderr, f"Stopped at {expected.step}: {expected.message}.\n")
        self.assertEqual(stdout, "".join(line + "\n" for line in printed))
        self.assertEqual(snapshot(out), before)
        self.assertEqual(sorted(os.listdir(root)), parent_before)
        return stderr

    # Feature: website, Property 10: Data_File checks name the field
    # **Validates: Requirements 1.3, 1.10, 1.13, 6.4**
    @settings(max_examples=200, deadline=None)
    @given(case=_broken())
    def test_broken_data_file(self, case: Tuple[str, dict]) -> None:
        field, data = case
        root = self.folder()
        (root / "dist").mkdir()
        data_file = root / "dist" / "data.json"
        data_file.write_bytes(dumps(data).encode("utf-8"))
        with self.assertRaises(Stop) as caught:
            datafile.load_data_files([str(data_file)], None)
        expected = caught.exception
        self.assertEqual(expected.step, "data file")
        self.assertIn(f"the field {field} ", expected.message)
        self.assert_main_stops(root, str(data_file), expected, [])

    # Feature: website, Property 11: Reports_File checks name the entry and field
    # **Validates: Requirements 1.5, 1.13, 6.4**
    @settings(max_examples=200, deadline=None,
              suppress_health_check=[HealthCheck.too_slow])
    @given(data=st.data())
    def test_broken_reports_file(self, data) -> None:
        root = self.folder()
        data_file = write_data_file(root / "dist")
        driver = datafile.load_data_files([str(data_file)], None)[0]
        reports = data.draw(_changed_reports(driver.data["package"]["sha256"]),
                            label="changed reports")
        write_reports(root / "recipes", reports)
        printed: List[str] = []
        with self.assertRaises(Stop) as caught:
            reports_module.load_reports(driver, root / "recipes",
                                        say=printed.append)
        expected = caught.exception
        self.assertEqual(expected.step, "reports")
        self.assert_main_stops(root, str(data_file), expected, printed)

    # Feature: website, Property 12: Private_Text stops and spares normal text
    # **Validates: Requirements 1.11, 1.13, 6.4**
    @settings(max_examples=200, deadline=None)
    @given(case=_private_case(), where=st.sampled_from(_PRIVATE_FIELDS),
           count=st.integers(1, 3), data=st.data())
    def test_private_text(self, case, where, count, data) -> None:
        kind, art, example, text = case
        assume(checks.find_banned(text) is None)
        list_name, field_name = where
        root = self.folder()
        data_file = write_data_file(root / "dist")
        driver = datafile.load_data_files([str(data_file)], None)[0]
        base = synthetic_reports(driver.data["package"]["sha256"])
        entries = [copy.deepcopy(base[list_name][0]) for _ in range(count)]
        i = data.draw(st.integers(0, count - 1), label="position")
        if field_name in ("removed_before", "not_checked"):
            n = data.draw(st.integers(1, 3), label=f"{field_name} size")
            j = data.draw(st.integers(0, n - 1), label=f"{field_name}[j]")
            plain = "A synthetic plain sentence."
            entries[i][field_name] = [plain] * n
            entries[i][field_name][j] = text
        else:
            entries[i][field_name] = text
        base[list_name] = entries
        path = write_reports(root / "recipes", base)
        # The expected Stop: the privacy check on these entries, as in
        # Property 12 (module part).
        driver.reports = reports_module.Reports(
            path=path, found=True, print_reports=base["print_reports"],
            vendor_notes=base["vendor_notes"],
            removal_reports=base["removal_reports"])
        with self.assertRaises(Stop) as caught:
            privacy.check_reports(driver)
        expected = caught.exception
        self.assertEqual(expected.step, "reports")
        self.assertIn(f"contains {art} {kind}", expected.message)
        stderr = self.assert_main_stops(root, str(data_file), expected, [])
        self.assertNotIn(example, stderr)


# The policy line of Requirement 4.8, held here as literal text so it
# cannot drift from the requirements.
POLICY_ATTRS = [
    ("http-equiv", "Content-Security-Policy"),
    ("content", "default-src 'none'; style-src 'self'; script-src 'self'; "
                "img-src 'self'; form-action 'none'; base-uri 'none'"),
]
SCRIPT_ELEMENT = '<script src="search.js" defer></script>'


class _Home(HTMLParser):
    """Start tags in order, the brand Folds with their summary text and
    model links, model links outside any brand Fold, hidden tags inside a
    brand Fold, and the search hint paragraphs."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.starts: List[Tuple[str, list]] = []
        self.brands: List[dict] = []
        self.outside: List[Tuple[str, str]] = []
        self.hints: List[Tuple[list, str]] = []
        self._depth = 0          # <details> nesting inside the current brand
        self._brand: Optional[dict] = None
        self._summary = False
        self._link: Optional[List[str]] = None
        self._hint: Optional[List[str]] = None

    def handle_starttag(self, tag, attrs) -> None:
        self.starts.append((tag, attrs))
        found = dict(attrs)
        classes = (found.get("class") or "").split()
        if self._brand is not None:
            if "hidden" in found:
                self._brand["hidden"].append(tag)
            if tag == "details":
                self._depth += 1
        elif tag == "details" and "brand" in classes:
            self._brand = {"attrs": attrs, "summary": "", "links": [],
                           "hidden": []}
            self._depth = 1
            self.brands.append(self._brand)
        if tag == "summary" and self._brand is not None and self._depth == 1:
            self._summary = True
        if tag == "a" and "model-name" in classes:
            self._link = [found.get("href") or "", ""]
        if tag == "p" and "search-hint" in classes:
            self._hint = [attrs, ""]

    def handle_endtag(self, tag) -> None:
        if tag == "summary":
            self._summary = False
        if tag == "a" and self._link is not None:
            pair = (self._link[0], self._link[1])
            if self._brand is not None:
                self._brand["links"].append(pair)
            else:
                self.outside.append(pair)
            self._link = None
        if tag == "p" and self._hint is not None:
            self.hints.append((self._hint[0], self._hint[1]))
            self._hint = None
        if tag == "details" and self._brand is not None:
            self._depth -= 1
            if self._depth == 0:
                self._brand = None

    def handle_data(self, data) -> None:
        if self._summary and self._brand is not None:
            self._brand["summary"] += data
        if self._link is not None:
            self._link[1] += data
        if self._hint is not None:
            self._hint[1] += data


def parse_page(html: str) -> _Home:
    reader = _Home()
    reader.feed(html)
    reader.close()
    return reader


_MODEL_COUNTS = st.integers(min_value=1, max_value=3)


@st.composite
def brand_inputs(draw) -> List[dict]:
    """Valid Data_Files (one or two drivers), each with one to three served
    models. Manufacturers come from a small pool, which may hold two names
    that differ only in case; model names have unique slugs that are not
    empty and not reserved. No value holds Private_Text or a
    Banned_Phrase (see _SAFE_TEXT)."""
    pool = draw(st.lists(_SAFE_TEXT, min_size=1, max_size=3, unique=True))
    if draw(st.booleans()) and pool[0].swapcase() not in pool:
        pool.append(pool[0].swapcase())
    datas = [synthetic_data()]
    if draw(st.booleans()):
        datas.append(other_driver_data())
    slugs = set()
    for data in datas:
        templates = data["models"]
        models = []
        for i in range(draw(_MODEL_COUNTS)):
            model = copy.deepcopy(templates[i % len(templates)])
            name = draw(_SAFE_TEXT)
            value = checks.slug(name)
            assume(value != "" and value not in checks.RESERVED_SLUGS
                   and value not in slugs)
            slugs.add(value)
            model["model_name"] = name
            model["manufacturer"] = draw(st.sampled_from(pool))
            model["use_name"] = draw(_SAFE_TEXT)
            models.append(model)
        data["models"] = models
    return datas


class PolicyAndModelsPropertyTest(unittest.TestCase):
    # Feature: website, Property 13: Policy line and models without the script
    # **Validates: Requirements 4.8, 4.10, 2.6, 2.11**
    @settings(max_examples=100, deadline=None,
              suppress_health_check=[HealthCheck.too_slow])
    @given(datas=brand_inputs())
    def test_policy_line_and_models_without_script(
            self, datas: List[dict]) -> None:
        with tempfile.TemporaryDirectory(prefix="synthetic-site-") as temp:
            root = Path(os.path.realpath(temp))
            files = [write_data_file(root / f"dist-{i}", data)
                     for i, data in enumerate(datas)]
            recipes = root / "recipes"
            recipes.mkdir()
            out = root / "site"
            code, _, err = run([str(f) for f in files]
                               + ["--out", str(out), "--recipes", str(recipes)])
            self.assertEqual((code, err), (0, ""))
            names = sorted(p.name for p in out.iterdir()
                           if p.name.endswith(".html"))
            self.assertIn("index.html", names)

            # Every page parses, and the policy line follows <meta charset>.
            for name in names:
                starts = parse_page(
                    (out / name).read_text(encoding="utf-8")).starts
                charset = starts.index(("meta", [("charset", "utf-8")]))
                self.assertEqual(starts[charset + 1], ("meta", POLICY_ATTRS),
                                 name)

            home = (out / "index.html").read_text(encoding="utf-8")
            self.assertEqual(home.count(SCRIPT_ELEMENT), 1)
            page = parse_page(home.replace(SCRIPT_ELEMENT, ""))
            self.assertFalse([t for t, _ in page.starts if t == "script"])

            groups: dict = {}
            for data in datas:
                for model in data["models"]:
                    groups.setdefault(model["manufacturer"], []).append(
                        model["model_name"])
            order = sorted(groups, key=lambda m: (m.casefold(), m))
            self.assertEqual(
                [b["summary"] for b in page.brands],
                [texts.BRAND_SUMMARY.format(manufacturer=m,
                                            count=len(groups[m]))
                 for m in order])
            for brand, manufacturer in zip(page.brands, order):
                self.assertNotIn("open", dict(brand["attrs"]))
                self.assertNotIn("hidden", dict(brand["attrs"]))
                self.assertEqual(brand["hidden"], [])
                self.assertEqual(
                    sorted(brand["links"]),
                    sorted((checks.slug(n) + ".html", n)
                           for n in groups[manufacturer]))
            # Each served model is linked once, inside its brand Fold only.
            self.assertEqual(page.outside, [])
            every = [link for b in page.brands for link in b["links"]]
            self.assertEqual(len(every), len(set(every)))
            self.assertEqual(len(every), sum(len(v) for v in groups.values()))

            self.assertEqual(len(page.hints), 1)
            hint_attrs, hint_text = page.hints[0]
            self.assertNotIn("hidden", dict(hint_attrs))
            self.assertEqual(hint_text, texts.SEARCH_HINT)


# Files of the site that are not pages. The success summary of the
# design's "Error Handling" lists pages only, so none of these is named.
ASSET_NAMES = ("search.js", "style.css", "icon.svg", "icon.png")


class SearchScriptFileTest(MainTestCase):
    """search.js is SEARCH_SCRIPT byte for byte and is not in the success
    summary (Requirements 2.1, 4.3; design "Error Handling")."""

    def assert_summary(self, out: str, last_line: str) -> None:
        lines = out.splitlines()
        start = lines.index(f"Site written to {self.out}:")
        self.assertEqual(lines[start:], [
            f"Site written to {self.out}:",
            "  index.html",
            f"  {BUILD_PAGE}",
            "  synthetic-one.html",
            "  synthetic-two.html",
            last_line,
        ])
        for name in ASSET_NAMES:
            self.assertNotIn(name, out)

    def test_written_and_not_listed(self) -> None:
        code, out, err = run(self.args())
        self.assertEqual((code, err), (0, ""))
        self.assertEqual((self.out / "search.js").read_bytes(),
                         SEARCH_SCRIPT.encode("utf-8"))
        self.assert_summary(out,
                            f"Download links point to copies in {self.out}.")

    def test_written_and_not_listed_with_release_base(self) -> None:
        data = synthetic_data(development_build=False)
        self.write_data(data)
        code, out, err = run(self.args("--release-base", BASE,
                                       "--repository", REPOSITORY))
        self.assertEqual((code, err), (0, ""))
        self.assertEqual((self.out / "search.js").read_bytes(),
                         SEARCH_SCRIPT.encode("utf-8"))
        self.assert_summary(out, f"Download links point to {BASE_SHOWN}/.")


class _Anchors(HTMLParser):
    """Each <a> as (href, text)."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.anchors: List[Tuple[Optional[str], str]] = []
        self._href: Optional[str] = None
        self._text: List[str] = []
        self._inside = False

    def handle_starttag(self, tag, attrs) -> None:
        if tag == "a":
            self._inside = True
            self._href = dict(attrs).get("href")
            self._text = []

    def handle_data(self, data) -> None:
        if self._inside:
            self._text.append(data)

    def handle_endtag(self, tag) -> None:
        if tag == "a" and self._inside:
            self.anchors.append((self._href, "".join(self._text)))
            self._inside = False


def anchors(html: str) -> List[Tuple[Optional[str], str]]:
    reader = _Anchors()
    reader.feed(html)
    reader.close()
    return reader.anchors


class RepositoryLinkTest(MainTestCase):
    """--repository through main: the Repository_URL on the Build_Page, or
    BUILD_NO_REPO without it (Requirements 9.2, 9.3)."""

    def test_good_repository_is_linked(self) -> None:
        code, _, err = run(self.args("--repository", REPOSITORY))
        self.assertEqual((code, err), (0, ""))
        html = self.page(BUILD_PAGE)
        self.assertIn((REPOSITORY, REPOSITORY), anchors(html))
        # Whitespace collapsed, as a browser shows it.
        text = " ".join(checks.page_text(html).split())
        self.assertIn(texts.BUILD_STEP_REPO.format(link=REPOSITORY), text)
        self.assertNotIn(texts.BUILD_NO_REPO, text)

    def test_without_repository(self) -> None:
        code, _, err = run(self.args())
        self.assertEqual((code, err), (0, ""))
        html = self.page(BUILD_PAGE)
        text = " ".join(checks.page_text(html).split())
        self.assertIn(texts.BUILD_NO_REPO, text)
        self.assertNotIn("Open the repository:", text)
        self.assertEqual([h for h, _ in anchors(html)
                          if h is not None and h.startswith("https://")], [])


if __name__ == "__main__":
    unittest.main()
