"""Tests for the fixed texts of the website.

The expected sentences are copied from .kiro/specs/website/requirements.md,
not from resurrect/site/texts.py.
"""

from __future__ import annotations

import datetime
import unittest
from pathlib import Path
from typing import List, Optional

from hypothesis import given, settings
from hypothesis import strategies as st

from resurrect.site import reports, texts


class FixedSentenceTests(unittest.TestCase):
    def test_home_heading_and_problem_requirement_2_10(self) -> None:
        self.assertEqual(texts.HOME_HEADING,
                         "Does your printer print blank pages from your Mac?")
        expected = (
            "macOS can pick a general driver that the printer does not "
            "understand. The pages can then come out blank, or nothing prints, "
            "and macOS shows no error. Find your printer below. For each model "
            "you get one free installer with an open-source driver, and short "
            "steps. The drivers are written by their open-source authors; we "
            "only package them.")
        self.assertEqual(texts.HOME_PROBLEM, expected)

    def test_not_reported_requirement_3_5(self) -> None:
        expected = ("Nobody has reported a print with this model yet. "
                    "It is on the list of the driver's authors.")
        self.assertEqual(texts.NOT_REPORTED, expected)

    def test_not_done_requirement_3_7(self) -> None:
        expected = ("This installer adds printing only. It does not make the "
                    "printer visible to an iPhone, and it does not set up "
                    "scanning on a model that can scan.")
        self.assertEqual(texts.NOT_DONE, expected)

    def test_removal_untried_requirement_3_17(self) -> None:
        expected = ("Nobody has tried these removal steps yet. They will be "
                    "checked on a real Mac before we call them tested.")
        self.assertEqual(texts.REMOVAL_UNTRIED, expected)

    def test_development_requirement_5_6(self) -> None:
        self.assertEqual(texts.DEVELOPMENT, "Development build. Do not publish.")

    def test_printed_format_requirement_3_4(self) -> None:
        self.assertEqual(
            texts.PRINTED.format(major="26", date="22 November 2026"),
            "Printed on paper with macOS 26 on 22 November 2026.")

    def test_removal_tried_format_requirement_3_18(self) -> None:
        self.assertEqual(
            texts.REMOVAL_TRIED.format(major="26", date="1 January 2026"),
            "These removal steps were tried on macOS 26 on 1 January 2026.")


class FormatDateTests(unittest.TestCase):
    def test_examples(self) -> None:
        cases = [
            (datetime.date(2026, 11, 22), "22 November 2026"),
            (datetime.date(2026, 1, 1), "1 January 2026"),
            (datetime.date(2026, 2, 9), "9 February 2026"),
            (datetime.date(2025, 12, 31), "31 December 2025"),
        ]
        for date, expected in cases:
            with self.subTest(date=date):
                self.assertEqual(texts.format_date(date), expected)


class MajorTests(unittest.TestCase):
    def test_examples(self) -> None:
        self.assertEqual(texts.major("26.5.2"), "26")
        self.assertEqual(texts.major("26.1"), "26")
        self.assertEqual(texts.major("26"), "26")
        self.assertEqual(texts.major("13.0"), "13")


# Property 7. The expected values are worked out here, independently of
# reports.shown and reports.latest.

_MONTHS = ("January", "February", "March", "April", "May", "June", "July",
           "August", "September", "October", "November", "December")
_SYNTHETIC_MODELS = ("Synthetic A-100", "Synthetic B-200", "Synthetic C-300")
_SYNTHETIC_ID = "synthetic"

_sha = st.text(alphabet="0123456789abcdef", min_size=64, max_size=64)
_macos = st.lists(st.integers(min_value=0, max_value=99), min_size=1,
                  max_size=3).map(lambda parts: ".".join(map(str, parts)))
_report_date = st.dates(min_value=datetime.date(2020, 1, 1),
                        max_value=datetime.date(2030, 12, 31))


def _parse_date(text: str) -> datetime.date:
    day, month, year = text.split(" ")
    return datetime.date(int(year), _MONTHS.index(month) + 1, int(day))


def _expected_latest(entries: List[dict]) -> Optional[dict]:
    if not entries:
        return None
    top = max(entry["date"] for entry in entries)
    return next(entry for entry in entries if entry["date"] == top)


def _sentence(entry: Optional[dict], filled: str, empty: str) -> str:
    if entry is None:
        return empty
    date = texts.format_date(datetime.date.fromisoformat(entry["date"]))
    return filled.format(major=entry["macos"].split(".")[0], date=date)


@st.composite
def _report_lists(draw):
    package_sha = draw(_sha)
    others = draw(st.lists(_sha.filter(lambda s: s != package_sha),
                           min_size=1, max_size=3))
    sha_choice = st.one_of(st.just(package_sha), st.sampled_from(others))

    def entry(with_model: bool) -> dict:
        item = {"date": draw(_report_date).isoformat(),
                "macos": draw(_macos),
                "package_sha256": draw(sha_choice)}
        if with_model:
            item["model_name"] = draw(st.sampled_from(_SYNTHETIC_MODELS))
        return item

    prints = [entry(True) for _ in range(draw(st.integers(0, 8)))]
    removals = [entry(False) for _ in range(draw(st.integers(0, 5)))]
    return package_sha, prints, removals


class ShownReportsPropertyTests(unittest.TestCase):
    # Feature: website, Property 7: Shown reports and their sentences
    # **Validates: Requirements 1.7, 1.8, 3.4, 3.5, 3.17, 3.18**

    @settings(max_examples=200)
    @given(_report_lists())
    def test_shown_reports_and_sentences(self, case) -> None:
        package_sha, prints, removals = case
        data = reports.Reports(
            path=Path("synthetic") / _SYNTHETIC_ID / reports.FILE_NAME,
            found=True, print_reports=prints, removal_reports=removals)
        lines: List[str] = []
        result = reports.shown(data, package_sha, _SYNTHETIC_ID,
                               say=lines.append)

        want_prints = [e for e in prints if e["package_sha256"] == package_sha]
        want_removals = [e for e in removals
                         if e["package_sha256"] == package_sha]
        self.assertEqual(result.print_reports, want_prints)
        self.assertEqual(result.removal_reports, want_removals)

        want_lines = [
            f"Left out a print report for {e['model_name']} on {e['date']}: "
            f"its SHA-256 {e['package_sha256']} is not the package SHA-256."
            for e in prints if e["package_sha256"] != package_sha
        ] + [
            f"Left out a removal report for {_SYNTHETIC_ID} on {e['date']}: "
            f"its SHA-256 {e['package_sha256']} is not the package SHA-256."
            for e in removals if e["package_sha256"] != package_sha
        ]
        self.assertEqual(lines, want_lines)

        for model in _SYNTHETIC_MODELS:
            want = _expected_latest(
                [e for e in want_prints if e["model_name"] == model])
            got = reports.latest(result.print_reports, model)
            self.assertIs(got, want)
            self.assertEqual(
                _sentence(got, texts.PRINTED, texts.NOT_REPORTED),
                _sentence(want, "Printed on paper with macOS {major} on {date}.",
                          "Nobody has reported a print with this model yet. "
                          "It is on the list of the driver's authors."))

        want = _expected_latest(want_removals)
        got = reports.latest(result.removal_reports)
        self.assertIs(got, want)
        self.assertEqual(
            _sentence(got, texts.REMOVAL_TRIED, texts.REMOVAL_UNTRIED),
            _sentence(want,
                      "These removal steps were tried on macOS {major} on {date}.",
                      "Nobody has tried these removal steps yet. They will be "
                      "checked on a real Mac before we call them tested."))

    @settings(max_examples=200)
    @given(st.dates())
    def test_format_date_round_trip(self, date: datetime.date) -> None:
        text = texts.format_date(date)
        self.assertRegex(text, r"^[1-9][0-9]? [A-Z][a-z]+ [0-9]{4}$")
        self.assertEqual(text.split(" ")[1], _MONTHS[date.month - 1])
        self.assertEqual(_parse_date(text), date)


if __name__ == "__main__":
    unittest.main()
