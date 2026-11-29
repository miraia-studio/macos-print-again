from __future__ import annotations
# Example tests for resurrect/site/datafile.py: each stop of the step
# "data file" with the exact reason text of the website design's
# "Error Handling", and the property test for Property 10 (module part).
# All inputs are synthetic (tests/site_inputs.py).
import re
import tempfile
import unittest
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

from resurrect.builder.data import dumps
from resurrect.builder.errors import Stop
from resurrect.site.datafile import STEP, check_files, load_data_files
from tests.site_inputs import (
    ARCHIVE_FILE, COMMIT, DRIVER_ID, PACKAGE_BYTES, PACKAGE_FILE,
    SiteInputs, synthetic_data, write_data_file,
)

RELEASE_BASE = "https://example.invalid/synthetic/releases/download"


def _field_reason(path, field: str) -> str:
    return f"{path}: the field {field} is missing or not valid"


class DataFileStops(unittest.TestCase):

    def assertStop(self, reason: str, call, *args) -> None:
        with self.assertRaises(Stop) as caught:
            call(*args)
        self.assertEqual(caught.exception.step, STEP)
        self.assertEqual(caught.exception.message, reason)

    def _load_with(self, change) -> SiteInputs:
        """SiteInputs with a synthetic Data_File after change(data)."""
        data = synthetic_data()
        change(data)
        return SiteInputs(data)

    def assertFieldStop(self, field: str, change) -> None:
        with self._load_with(change) as inputs:
            self.assertStop(_field_reason(inputs.data_file, field),
                            load_data_files, [inputs.data_file], None)

    # A valid file loads.

    def test_valid_file_loads(self):
        with SiteInputs() as inputs:
            drivers = load_data_files([inputs.data_file], None)
            self.assertEqual(len(drivers), 1)
            self.assertEqual(drivers[0].id, DRIVER_ID)
            self.assertEqual(drivers[0].path, inputs.data_file)
            self.assertEqual(drivers[0].folder, inputs.data_file.parent)
            check_files(drivers[0])

    # Reading.

    def test_missing_file(self):
        with SiteInputs() as inputs:
            path = inputs.root / "nowhere" / "data.json"
            self.assertStop(f"{path} does not exist",
                            load_data_files, [path], None)

    def test_bad_json(self):
        with SiteInputs() as inputs:
            inputs.data_file.write_bytes(b'{\n  "format": 2,\n  oops\n}\n')
            self.assertStop(
                f"{inputs.data_file} is not valid JSON: Expecting property "
                "name enclosed in double quotes at line 3",
                load_data_files, [inputs.data_file], None)

    # driver.commit (Requirement 1.10).

    def test_commit_bad_values(self):
        for value in (COMMIT[:39], COMMIT + "0", COMMIT.upper(),
                      "g" * 40, "", 123, None):
            with self.subTest(value=value):
                self.assertFieldStop(
                    "driver.commit",
                    lambda d, v=value: d["driver"].__setitem__("commit", v))

    def test_commit_missing(self):
        self.assertFieldStop("driver.commit",
                             lambda d: d["driver"].pop("commit"))

    # driver.source (Requirement 1.10).

    def test_source_not_https_with_host(self):
        for value in ("http://example.invalid/synthetic/driver.git",
                      "https:///synthetic/driver.git", "https://",
                      "git@example.invalid:synthetic/driver.git",
                      " https://example.invalid/synthetic", "", 1):
            with self.subTest(value=value):
                self.assertFieldStop(
                    "driver.source",
                    lambda d, v=value: d["driver"].__setitem__("source", v))

    # driver.commit_url (Requirement 1.10).

    def test_commit_url_not_https_with_host(self):
        for value in (f"http://example.invalid/synthetic/commit/{COMMIT}",
                      f"https:///synthetic/commit/{COMMIT}",
                      f"ftp://example.invalid/{COMMIT}"):
            with self.subTest(value=value):
                self.assertFieldStop(
                    "driver.commit_url",
                    lambda d, v=value: d["driver"].__setitem__("commit_url", v))

    def test_commit_url_with_placeholder(self):
        for value in ("https://example.invalid/synthetic/commit/{commit}",
                      f"https://example.invalid/{{commit}}/{COMMIT}"):
            with self.subTest(value=value):
                self.assertFieldStop(
                    "driver.commit_url",
                    lambda d, v=value: d["driver"].__setitem__("commit_url", v))

    def test_commit_url_without_commit(self):
        other = "f" * 40
        for value in (f"https://example.invalid/synthetic/commit/{other}",
                      f"https://example.invalid/synthetic/commit/{COMMIT[:12]}"):
            with self.subTest(value=value):
                self.assertFieldStop(
                    "driver.commit_url",
                    lambda d, v=value: d["driver"].__setitem__("commit_url", v))

    # Data_File format 2 (Requirement 1.14).

    def test_format_1_stops(self):
        self.assertFieldStop("format", lambda d: d.__setitem__("format", 1))

    def test_format_missing(self):
        self.assertFieldStop("format", lambda d: d.pop("format"))

    def test_maker_fix_reason_text_loads(self):
        data = synthetic_data()
        data["models"][1]["maker_fix_reason"] = "a synthetic maker fix"
        with SiteInputs(data) as inputs:
            self.assertEqual(len(load_data_files([inputs.data_file], None)), 1)

    def test_maker_fix_reason_bad_values(self):
        for value in ("", 0, True, [], {}):
            for index in (0, 1):
                with self.subTest(value=value, index=index):
                    self.assertFieldStop(
                        f"models[{index}].maker_fix_reason",
                        lambda d, v=value, i=index:
                            d["models"][i].__setitem__("maker_fix_reason", v))

    def test_maker_fix_reason_missing(self):
        for index in (0, 1):
            with self.subTest(index=index):
                self.assertFieldStop(
                    f"models[{index}].maker_fix_reason",
                    lambda d, i=index: d["models"][i].pop("maker_fix_reason"))

    def test_printer_bad_values(self):
        for value in (0, 1, "false", "true", None, []):
            for index in (0, 1):
                with self.subTest(value=value, index=index):
                    self.assertFieldStop(
                        f"excluded[{index}].printer",
                        lambda d, v=value, i=index:
                            d["excluded"][i].__setitem__("printer", v))

    def test_printer_missing(self):
        for index in (0, 1):
            with self.subTest(index=index):
                self.assertFieldStop(
                    f"excluded[{index}].printer",
                    lambda d, i=index: d["excluded"][i].pop("printer"))

    # Two files, one driver id.

    def test_same_driver_id_twice(self):
        with SiteInputs() as inputs:
            second = write_data_file(inputs.root / "second")
            self.assertStop(
                f"{inputs.data_file} and {second} are both for driver "
                f"{DRIVER_ID}",
                load_data_files, [inputs.data_file, second], None)

    # Development build with a Release_Base (Requirement 5.5).

    def test_development_build_with_release_base(self):
        with SiteInputs(synthetic_data(development_build=True)) as inputs:
            self.assertStop(
                f"{inputs.data_file} is a development build and cannot be "
                "published with --release-base",
                load_data_files, [inputs.data_file], RELEASE_BASE)

    def test_development_build_without_release_base_loads(self):
        with SiteInputs(synthetic_data(development_build=True)) as inputs:
            self.assertEqual(len(load_data_files([inputs.data_file], None)), 1)

    def test_final_build_with_release_base_loads(self):
        with SiteInputs(synthetic_data(development_build=False)) as inputs:
            self.assertEqual(
                len(load_data_files([inputs.data_file], RELEASE_BASE)), 1)

    # Files next to the Data_File (Requirements 5.7, 5.8).

    def test_changed_package_byte(self):
        with SiteInputs() as inputs:
            package = inputs.data_file.parent / PACKAGE_FILE
            changed = bytearray(PACKAGE_BYTES)
            changed[0] ^= 0x01
            package.write_bytes(bytes(changed))
            driver = load_data_files([inputs.data_file], None)[0]
            self.assertStop(
                f"the SHA-256 of {package} does not match {inputs.data_file}",
                check_files, driver)

    def test_missing_source_archive(self):
        with SiteInputs() as inputs:
            (inputs.data_file.parent / ARCHIVE_FILE).unlink()
            driver = load_data_files([inputs.data_file], None)[0]
            self.assertStop(
                f"{ARCHIVE_FILE} named in {inputs.data_file} is not next to it",
                check_files, driver)


# Property 10, module part: every field of the design's Data_File table,
# removed or given a value outside its rule, stops load_data_files with a
# message that names the file and the field path. Exit status 1 and the
# printed stop line are tested with main() in tests/test_site_main.py.

_HEX = "0123456789abcdef"
_texts = st.text(alphabet=st.characters(blacklist_categories=("Cs",)),
                 min_size=1, max_size=20).filter(lambda s: s.strip() != "")
_ids = st.from_regex(r"[a-z0-9]{1,8}(-[a-z0-9]{1,8}){0,2}", fullmatch=True)
_hosts = st.from_regex(r"[a-z]{1,10}(\.[a-z]{2,5}){0,2}", fullmatch=True)
_url_paths = st.from_regex(r"(/[a-zA-Z0-9_.-]{1,8}){0,3}", fullmatch=True)
_file_names = st.from_regex(r"[a-zA-Z0-9_-][a-zA-Z0-9_.-]{0,20}",
                            fullmatch=True)
_paths = st.from_regex(r"(/[a-zA-Z0-9_-][a-zA-Z0-9_. -]{0,10}){1,4}/?",
                       fullmatch=True).filter(
                           lambda p: ".." not in p.split("/"))


@st.composite
def _valid_data(draw) -> dict:
    """A valid synthetic Data_File with varied values, built on
    synthetic_data(). Every list has at least one entry, so each list
    element path in _CASES exists."""
    data = synthetic_data(development_build=draw(st.booleans()))
    driver = data["driver"]
    commit = draw(st.text(alphabet=_HEX, min_size=40, max_size=40))
    driver.update({
        "id": draw(_ids), "name": draw(_texts), "credit": draw(_texts),
        "source": "https://" + draw(_hosts) + draw(_url_paths),
        "commit": commit,
        "commit_url": ("https://" + draw(_hosts) + draw(_url_paths)
                       + "/commit/" + commit),
        "licence": {"spdx": draw(_texts), "file": draw(_texts)},
    })
    for key in ("package", "source_archive"):
        data[key].update({
            "file": draw(_file_names),
            "sha256": draw(st.text(alphabet=_HEX, min_size=64, max_size=64)),
            "size": draw(st.integers(min_value=0, max_value=2 ** 40)),
        })
    data["package"].update({
        "version": draw(_texts), "identifier_prefix": draw(_texts),
        "identifiers": draw(st.lists(st.text(max_size=20),
                                     min_size=1, max_size=4)),
    })
    data["installed"] = draw(st.lists(
        st.fixed_dictionaries({"path": _paths, "mode": _texts}),
        min_size=1, max_size=4))
    data["models"] = draw(st.lists(st.fixed_dictionaries({
        "model_name": _texts, "manufacturer": _texts, "use_name": _texts,
        "settings_file": _texts,
        "product": st.one_of(st.none(), st.text(max_size=20)),
        "device_id": st.one_of(st.none(), st.text(max_size=20)),
        "hand_written": st.booleans(),
        "maker_fix_reason": st.one_of(st.none(), _texts),
    }), min_size=1, max_size=4))
    data["excluded"] = draw(st.lists(st.fixed_dictionaries({
        "model_name": _texts, "source_file": _texts, "reason": _texts,
        "printer": st.booleans(),
    }), min_size=1, max_size=3))
    data["built_with"] = {"macos": draw(_texts), "builder": draw(_texts)}
    return data


# Bad values for each rule. A callable takes the Data_File and returns the
# bad values that depend on it (driver.commit_url).
_BAD_TEXT = ["", 0, None, [], {}, True]
_BAD_BOOL = [0, 1, "true", None, []]
_BAD_OBJECT = ["x", [], None, 1]
_BAD_LIST = ["x", {}, None, 1]
_BAD_FILE = ["", "a/b", "/abs", ".hidden", 1, None]
_BAD_SHA = ["", "0" * 63, "0" * 65, "A" * 64, "g" * 64, 1, None]
_BAD_SIZE = [-1, 1.5, "1", True, None]
_BAD_TEXT_OR_NULL = [0, True, [], {}]
_BAD_REASON_OR_NULL = ["", 0, True, [], {}]


def _bad_commit_url(data: dict) -> list:
    commit = data["driver"]["commit"]
    other = "f" * 40 if commit != "f" * 40 else "e" * 40
    return [f"http://example.invalid/commit/{commit}",
            f"https:///commit/{commit}",
            f"https://example.invalid/{{commit}}/{commit}",
            f"https://example.invalid/commit/{other}",
            f"https://example.invalid/commit/{commit[:12]}", "", 1, None]


# (field path, bad values). "[i]" is replaced by a drawn position.
_CASES = [
    ("format", [1, 0, 3, "2", 2.0, True, None]),
    ("development_build", _BAD_BOOL),
    ("driver", _BAD_OBJECT),
    ("driver.id", ["", "A", "a_b", "-a", "a-", "a--b", "a/b", "a b", 1, None]),
    ("driver.name", _BAD_TEXT),
    ("driver.credit", _BAD_TEXT),
    ("driver.source", ["http://example.invalid/x.git", "https:///x.git",
                       "https://", "git@example.invalid:x.git",
                       " https://example.invalid/x", "", 1, None]),
    ("driver.commit", ["0" * 39, "0" * 41, "A" * 40, "g" * 40, "", 1, None]),
    ("driver.commit_url", _bad_commit_url),
    ("driver.licence", _BAD_OBJECT),
    ("driver.licence.spdx", _BAD_TEXT),
    ("driver.licence.file", _BAD_TEXT),
    ("package", _BAD_OBJECT),
    ("package.file", _BAD_FILE),
    ("package.sha256", _BAD_SHA),
    ("package.size", _BAD_SIZE),
    ("package.version", _BAD_TEXT),
    ("package.identifier_prefix", _BAD_TEXT),
    ("package.identifiers", _BAD_LIST),
    ("package.identifiers[i]", [1, None, [], {}, True]),
    ("source_archive", _BAD_OBJECT),
    ("source_archive.file", _BAD_FILE),
    ("source_archive.sha256", _BAD_SHA),
    ("source_archive.size", _BAD_SIZE),
    ("installed", _BAD_LIST),
    ("installed[i]", _BAD_OBJECT),
    ("installed[i].path", ["", "relative/path", "/a/../b", "/..", "..",
                           1, None]),
    ("installed[i].mode", _BAD_TEXT),
    ("models", _BAD_LIST),
    ("models[i]", _BAD_OBJECT),
    ("models[i].model_name", _BAD_TEXT),
    ("models[i].manufacturer", _BAD_TEXT),
    ("models[i].use_name", _BAD_TEXT),
    ("models[i].settings_file", _BAD_TEXT),
    ("models[i].product", _BAD_TEXT_OR_NULL),
    ("models[i].device_id", _BAD_TEXT_OR_NULL),
    ("models[i].hand_written", _BAD_BOOL),
    ("models[i].maker_fix_reason", _BAD_REASON_OR_NULL),
    ("excluded", _BAD_LIST),
    ("excluded[i]", _BAD_OBJECT),
    ("excluded[i].model_name", _BAD_TEXT),
    ("excluded[i].source_file", _BAD_TEXT),
    ("excluded[i].reason", _BAD_TEXT),
    ("excluded[i].printer", _BAD_BOOL + ["false"]),
    ("built_with", _BAD_OBJECT),
    ("built_with.macos", _BAD_TEXT),
    ("built_with.builder", _BAD_TEXT),
]

_PART = re.compile(r"([a-z_0-9]+)(?:\[(\d+)\])?")


def _keys(field: str) -> list:
    """The dict keys and list positions of a field path, in order."""
    keys: list = []
    for part in field.split("."):
        found = _PART.fullmatch(part)
        keys.append(found.group(1))
        if found.group(2) is not None:
            keys.append(int(found.group(2)))
    return keys


@st.composite
def _broken(draw):
    """(field path, Data_File with that field removed or made bad)."""
    data = draw(_valid_data())
    field, bad = draw(st.sampled_from(_CASES))
    if "[i]" in field:
        name, rest = field.split("[i]", 1)
        container = data[name.split(".")[0]]
        if name == "package.identifiers":
            container = data["package"]["identifiers"]
        position = draw(st.integers(min_value=0, max_value=len(container) - 1))
        field = f"{name}[{position}]{rest}"
    keys = _keys(field)
    parent = data
    for key in keys[:-1]:
        parent = parent[key]
    last = keys[-1]
    values = bad(data) if callable(bad) else bad
    # A list element cannot be removed without moving the others, so list
    # elements are only given bad values.
    remove = not isinstance(last, int) and draw(st.booleans())
    if remove:
        del parent[last]
    else:
        parent[last] = draw(st.sampled_from(values))
    return field, data


class DataFileFieldProperty(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls._temp = tempfile.TemporaryDirectory(prefix="synthetic-datafile-")
        cls.path = Path(cls._temp.name) / "data.json"

    @classmethod
    def tearDownClass(cls):
        cls._temp.cleanup()

    def test_valid_drawn_file_loads(self):
        # The drawn files are valid before a field is broken.
        @given(_valid_data())
        @settings(max_examples=100, deadline=None)
        def check(data):
            self.path.write_bytes(dumps(data).encode("utf-8"))
            self.assertEqual(len(load_data_files([self.path], None)), 1)
        check()

    # Feature: website, Property 10: Data_File checks name the field
    @given(_broken())
    @settings(max_examples=300, deadline=None)
    def test_broken_field_names_file_and_field(self, case):
        """**Validates: Requirements 1.3, 1.10, 1.14**"""
        field, data = case
        self.path.write_bytes(dumps(data).encode("utf-8"))
        with self.assertRaises(Stop) as caught:
            load_data_files([self.path], None)
        self.assertEqual(caught.exception.step, STEP)
        self.assertEqual(caught.exception.message,
                         _field_reason(self.path, field))


if __name__ == "__main__":
    unittest.main()
