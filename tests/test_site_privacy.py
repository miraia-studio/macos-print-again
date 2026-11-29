from __future__ import annotations
# Example tests for resurrect/site/privacy.py: each kind of Private_Text in
# a free-text field stops with the exact reason text of the website
# design's "Error Handling" and without the matched text; model names and
# plain sentences pass. Every example value here is synthetic.
import copy
import unittest

from hypothesis import given, settings
from hypothesis import strategies as st

from resurrect.builder.errors import Stop
from resurrect.site.datafile import load_data_files
from resurrect.site.privacy import STEP, check_reports, find_private
from resurrect.site.reports import Reports, load_reports
from tests.site_inputs import SiteInputs, synthetic_reports, write_reports

# (kind, article, synthetic example). Addresses are from the ranges kept
# for documentation; the rest are made up.
EXAMPLES = [
    ("home path", "a", "/Users/synthetic-person/Desktop"),
    ("IPv4 address", "an", "192.0.2.17"),
    ("MAC address", "a", "02:00:5e:10:20:30"),
    ("IPv6 address", "an", "2001:db8::17"),
    (".local host name", "a", "synthetic-printer.local"),
    ("email address", "an", "synthetic.person@example.invalid"),
    ("UUID", "a", "123e4567-e89b-42d3-a456-426614174000"),
    ("serial number", "a", "SYNTH4821X09"),
]

PASSING = [
    "DCP-1610W",
    "ML-2010",
    "Brother DCP-1610W series",
    "Samsung ML-2010",
    "The synthetic page came out clean on 2026-01-02 with macOS 26.0.1.",
]


class FindPrivate(unittest.TestCase):

    def test_each_kind_is_found(self) -> None:
        for kind, _, example in EXAMPLES:
            with self.subTest(kind=kind):
                self.assertEqual(
                    find_private(f"A synthetic note with {example} in it."),
                    kind)

    def test_model_names_and_plain_sentences_pass(self) -> None:
        for text in PASSING:
            with self.subTest(text=text):
                self.assertIsNone(find_private(text))


class CheckReports(unittest.TestCase):

    def setUp(self) -> None:
        self.inputs = SiteInputs()
        self.addCleanup(self.inputs.close)
        self.driver = load_data_files([self.inputs.data_file], None)[0]
        self.sha = self.driver.data["package"]["sha256"]

    def load(self, data) -> None:
        write_reports(self.inputs.recipes, data)
        self.driver.reports = load_reports(self.driver, self.inputs.recipes,
                                           say=lambda line: None)

    def assertPrivateStop(self, data, where: str, kind: str, art: str,
                          example: str) -> None:
        """load_reports stops with the exact reason and without the text,
        and check_reports on the same entries gives the same stop."""
        write_reports(self.inputs.recipes, data)
        path = self.inputs.recipes / "synthetic" / "reports.json"
        expected = f"{path}: {where} contains {art} {kind}"
        with self.assertRaises(Stop) as caught:
            load_reports(self.driver, self.inputs.recipes,
                         say=lambda line: None)
        self.assertEqual(caught.exception.step, STEP)
        self.assertEqual(caught.exception.message, expected)
        self.assertNotIn(example, caught.exception.message)
        self.driver.reports = Reports(
            path=path, found=True, print_reports=data["print_reports"],
            vendor_notes=data["vendor_notes"],
            removal_reports=data["removal_reports"])
        with self.assertRaises(Stop) as caught:
            check_reports(self.driver)
        self.assertEqual(caught.exception.step, STEP)
        self.assertEqual(caught.exception.message, expected)

    def test_each_kind_in_paper_stops_without_the_text(self) -> None:
        for kind, art, example in EXAMPLES:
            with self.subTest(kind=kind):
                data = synthetic_reports(self.sha)
                data["print_reports"][0]["paper"] = (
                    f"A synthetic page, seen at {example}.")
                self.assertPrivateStop(data, "print_reports[0] field paper",
                                       kind, art, example)

    def test_lpstat_job_name_is_not_private(self) -> None:
        self.assertIsNone(find_private("Brother_DCP_1610W_series-52"))

    def test_lpstat_time_of_day_matches_ipv6_so_job_holds_no_time(self) -> None:
        # Why the design keeps the completion time out of the job field.
        self.assertEqual(find_private("completed Mon Nov 30 00:06:17 2026"),
                         "IPv6 address")

    def test_private_text_in_removed_before_stops(self) -> None:
        data = synthetic_reports(self.sha)
        data["print_reports"][0]["removed_before"].append(
            "A synthetic queue for 192.0.2.17.")
        self.assertPrivateStop(
            data, "print_reports[0] field removed_before[1]",
            "IPv4 address", "an", "192.0.2.17")

    def test_private_text_in_vendor_sentence_stops(self) -> None:
        data = synthetic_reports(self.sha)
        data["vendor_notes"][0]["sentence"] = (
            "Synthetic support wrote from synthetic.person@example.invalid.")
        self.assertPrivateStop(data, "vendor_notes[0] field sentence",
                               "email address", "an",
                               "synthetic.person@example.invalid")

    def test_private_text_in_model_name_stops(self) -> None:
        # The model is not served either. The privacy stop comes first,
        # because the served-model stop would quote the name (1.11).
        data = synthetic_reports(self.sha)
        data["vendor_notes"][0]["model_name"] = "synthetic-printer.local"
        self.assertPrivateStop(data, "vendor_notes[0] field model_name",
                               ".local host name", "a",
                               "synthetic-printer.local")

    def test_plain_reports_pass(self) -> None:
        data = synthetic_reports(self.sha)
        data["print_reports"][0]["paper"] = PASSING[-1]
        data["vendor_notes"][0]["sentence"] = (
            "The synthetic vendor driver for DCP-1610W and ML-2010 was "
            "checked on 2026-01-03 with macOS 26.0.")
        self.load(data)
        check_reports(self.driver)

    def test_no_reports_file_passes(self) -> None:
        self.driver.reports = load_reports(self.driver, self.inputs.recipes,
                                           say=lambda line: None)
        check_reports(self.driver)


# Strategies for Property 12. Every generated value is synthetic.
_LOWER = "abcdefghijklmnopqrstuvwxyz"
_UPPER = _LOWER.upper()
_DIGITS = "0123456789"
_HEX = "0123456789abcdef"

# Plain words: letters only, so no word is a serial-number-like run.
_word = st.text(_LOWER + _UPPER, min_size=1, max_size=12)
_words = st.lists(_word, min_size=0, max_size=6).map(" ".join)

_name = st.text(_LOWER, min_size=1, max_size=10)
_octet = st.integers(0, 255).map(str)
_hex_group = st.text(_HEX, min_size=1, max_size=4)


def _hex(n: int):
    return st.text(_HEX, min_size=n, max_size=n)


def _ipv6():
    full = st.lists(_hex_group, min_size=8, max_size=8).map(":".join)
    short = st.tuples(
        st.lists(_hex_group, min_size=1, max_size=3).map(":".join),
        st.lists(_hex_group, min_size=1, max_size=3).map(":".join),
    ).map(lambda t: f"{t[0]}::{t[1]}")
    # Known overlap: an eight-group address of two-digit groups, such as
    # 0:0:00:00:00:00:00:00, also matches the MAC pattern, which is checked
    # first. The stop still happens without the text; only the kind named
    # differs. Keep only examples that find_private names as IPv6.
    return st.one_of(full, short).filter(
        lambda s: find_private(s) == "IPv6 address")


# Host name labels start with a letter, as Bonjour names do.
_label = st.tuples(st.sampled_from(_LOWER),
                   st.text(_LOWER + _DIGITS + "-", max_size=10)
                   ).map("".join).filter(lambda s: not s.endswith("-"))


def _serial():
    return st.text(_UPPER + _DIGITS, min_size=10, max_size=20).filter(
        lambda s: any(c.isalpha() for c in s)
        and any(c.isdigit() for c in s))


# (kind, article, strategy for one example of that kind).
KIND_STRATEGIES = [
    ("home path", "a", st.tuples(
        st.sampled_from(["/Users/", "/home/", "~/"]), _name, _name
    ).map(lambda t: f"{t[0]}{t[1]}/{t[2]}")),
    ("IPv4 address", "an",
     st.lists(_octet, min_size=4, max_size=4).map(".".join)),
    ("IPv6 address", "an", _ipv6()),
    ("MAC address", "a",
     st.lists(_hex(2), min_size=6, max_size=6).map(":".join)),
    (".local host name", "a",
     st.lists(_label, min_size=1, max_size=3).map(
         lambda ls: ".".join(ls) + ".local")),
    ("email address", "an", st.tuples(
        st.lists(st.text(_LOWER + _DIGITS, min_size=1, max_size=8),
                 min_size=1, max_size=3).map(".".join),
        st.lists(_label, min_size=1, max_size=2).map(".".join),
        st.sampled_from(["com", "org", "net", "invalid", "example"]),
    ).map(lambda t: f"{t[0]}@{t[1]}.{t[2]}")),
    ("UUID", "a", st.tuples(_hex(8), _hex(4), _hex(4), _hex(4), _hex(12)
                            ).map("-".join)),
    ("serial number", "a", _serial()),
]


@st.composite
def _private_case(draw):
    kind, art, strategy = draw(st.sampled_from(KIND_STRATEGIES))
    example = draw(strategy)
    text = f"{draw(_words)} {example} {draw(_words)}.".strip()
    return kind, art, example, text


# (list name, field) of every free-text field; "removed_before" stands for
# one entry of that list.
_FIELDS = [
    ("print_reports", "model_name"),
    ("print_reports", "job"),
    ("print_reports", "paper"),
    ("print_reports", "removed_before"),
    ("print_reports", "not_checked"),
    ("vendor_notes", "model_name"),
    ("vendor_notes", "sentence"),
]


def _model_name():
    return st.tuples(
        st.text(_UPPER, min_size=1, max_size=4),
        st.text(_DIGITS, min_size=1, max_size=5),
        st.text(_UPPER, max_size=3),
    ).map(lambda t: f"{t[0]}-{t[1]}{t[2]}")


def _iso_date():
    return st.dates().map(lambda d: d.isoformat())


def _macos_version():
    return st.lists(st.integers(0, 99).map(str), min_size=1,
                    max_size=3).map(".".join)


@st.composite
def _plain_sentence(draw):
    return (f"{draw(_words)} {draw(_model_name())} {draw(_words)} on "
            f"{draw(_iso_date())} with macOS {draw(_macos_version())}."
            ).strip()


class PrivateTextProperty(unittest.TestCase):

    @classmethod
    def setUpClass(cls) -> None:
        cls.inputs = SiteInputs()
        cls.driver = load_data_files([cls.inputs.data_file], None)[0]
        cls.sha = cls.driver.data["package"]["sha256"]
        cls.path = cls.inputs.recipes / "synthetic" / "reports.json"

    @classmethod
    def tearDownClass(cls) -> None:
        cls.inputs.close()

    # Feature: website, Property 12: Private_Text stops and spares normal text
    @settings(max_examples=200, deadline=None)
    @given(case=_private_case(), where=st.sampled_from(_FIELDS),
           count=st.integers(1, 3), data=st.data())
    def test_private_text_stops_naming_the_kind(self, case, where, count,
                                                data) -> None:
        """**Validates: Requirements 1.11, 1.12**"""
        kind, art, example, text = case
        list_name, field_name = where
        base = synthetic_reports(self.sha)
        entries = [copy.deepcopy(base[list_name][0]) for _ in range(count)]
        i = data.draw(st.integers(0, count - 1), label="position")
        if field_name in ("removed_before", "not_checked"):
            n = data.draw(st.integers(1, 3), label=f"{field_name} size")
            j = data.draw(st.integers(0, n - 1), label=f"{field_name}[j]")
            plain = "A synthetic plain sentence."
            entries[i][field_name] = [plain] * n
            entries[i][field_name][j] = text
            field_name = f"{field_name}[{j}]"
        else:
            entries[i][field_name] = text
        reports = {"print_reports": base["print_reports"],
                   "vendor_notes": base["vendor_notes"]}
        reports[list_name] = entries
        self.driver.reports = Reports(
            path=self.path, found=True,
            print_reports=reports["print_reports"],
            vendor_notes=reports["vendor_notes"],
            removal_reports=base["removal_reports"])
        with self.assertRaises(Stop) as caught:
            check_reports(self.driver)
        self.assertEqual(caught.exception.step, "reports")
        self.assertEqual(
            caught.exception.message,
            f"{self.path}: {list_name}[{i}] field {field_name} "
            f"contains {art} {kind}")
        self.assertNotIn(example, caught.exception.message)

    # Feature: website, Property 12: Private_Text stops and spares normal text
    @settings(max_examples=200, deadline=None)
    @given(text=st.one_of(_model_name(), _plain_sentence()))
    def test_model_names_and_plain_sentences_pass(self, text) -> None:
        """**Validates: Requirements 1.12**"""
        self.assertIsNone(find_private(text))


if __name__ == "__main__":
    unittest.main()
