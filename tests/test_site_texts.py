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
    def test_home_heading_and_lead_requirement_2_10(self) -> None:
        self.assertEqual(texts.HOME_HEADING,
                         "Does your printer print blank pages from your Mac?")
        expected = (
            "Often the printer itself is fine. The Mac is using a general driver "
            "that the printer does not understand. Type your model, and you get "
            "a driver made for it.")
        self.assertEqual(texts.HOME_LEAD, expected)

    def test_how_steps_requirement_2_17(self) -> None:
        self.assertEqual(texts.HOW_STEPS, (
            ("Type your printer model", "Your printer appears under the field."),
            ("Download the installer", "One file. It goes to your Downloads folder."),
            ("Open the installer",
             "Some installers are signed by Apple and open straight away. Others "
             "are not signed yet, so the Mac first refuses to open them. The steps "
             "for your model say which, and show each click."),
            ("Add the printer and print",
             "In System Settings, choose the new driver for your printer. The "
             "steps for your model show where.")))

    def test_quiet_facts_and_macos_support(self) -> None:
        self.assertEqual(texts.MIN_MACOS, "13")
        self.assertEqual(texts.QUIET_FACTS.format(macos=texts.MIN_MACOS),
                         "Free \u00b7 No account \u00b7 macOS 13 or later \u00b7 Printing only")
        self.assertEqual(texts.MACOS_SUPPORT.format(macos=texts.MIN_MACOS),
                         "This package supports macOS 13 and later. Only macOS 26 was tested.")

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
                    "checked on a real Mac before I call them tested.")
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


# Each line of requirements.md "Fixed texts", copied word for word from there.
_REQUIRED_FIXED_TEXTS = {
    "SITE_NAME": "printagain",
    "HOME_HEADING": "Does your printer print blank pages from your Mac?",
    "HOME_LEAD": "Often the printer itself is fine. The Mac is using a general driver that the printer does not understand. Type your model, and you get a driver made for it.",
    "SEARCH_LABEL": "Your printer model",
    "SEARCH_HELP": "The model name is usually on the front of the printer, for example DCP-1610W.",
    "SEARCH_PLACEHOLDER": "For example 1610",
    "FIND_BUTTON": "Find my printer",
    "SEARCH_HINT": "Find your printer's brand in the list further down and open it to see its models.",
    "SEARCH_NONE": "No model matches. Try only the number, for example 1610.",
    "SEARCH_EMPTY": "Type the model name first, for example 1610.",
    "RESULT_MANY": "{count} printers match. Choose yours:",
    "RESULT_TOO_MANY": "{count} printers match. The first {limit} are shown. Type more of the model name, or choose yours:",
    "RESULT_STEPS": "Steps for this model",
    "QUIET_FACTS": "Free · No account · macOS {macos} or later · Printing only",
    "SHEET_NOW": "Now",
    "SHEET_AFTER": "After",
    "OUTCOME_CAPTION": "The same printer and the same page: first with the general driver, then with a driver made for the printer.",
    "HOW_HEADING": "How it works",
    "MODELS_HEADING": "Every printer on the list",
    "GOOD_HEADING": "Good to know",
    "GOOD_PRINTED_NONE": "Nobody has reported a print with these installers yet. Every model here is on the list of its driver's authors.",
    "GOOD_PRINTED_ONE": "So far one model has printed with these installers: the {model}, on macOS {major}. The other models are on their driver authors' lists, but nobody has reported a print for them yet.",
    "GOOD_PRINTED_MANY": "So far {count} models have printed with these installers: {models}. The other models are on the driver authors' lists, but nobody has reported a print with these installers for them yet.",
    "GOOD_PRINTED_ITEM": "the {model}, on macOS {major}",
    "GOOD_MACS": "The installers are built for Macs with Apple chips and for Intel Macs. So far only one of them has been installed, on one Mac.",
    "GOOD_ONLY_PRINTING": "It adds printing only. It does not set up scanning, or printing from an iPhone.",
    "MAKER_HEADING": "Who makes this",
    "MAKER_TEXT": "I made this site after my own Brother printer printed blank pages on a new Mac. It is not a business. The drivers are written by their open-source authors; I only put them into an installer. All the code is public.",
    "DRIVER_CREDIT": "Driver: {name}, by {credit}.",
    "CREDIT_FOLD": "Licence and source code",
    "BRAND_SUMMARY": "{manufacturer} ({count})",
    "EXCLUDED_SUMMARY": "Models the drivers list but these installers do not serve ({count})",
    "MACOS_SUPPORT_UNINSTALLED": "This package supports macOS {macos} and later. It was built and checked on macOS 26, but nobody has installed it yet.",
    "MODEL_HEADING": "{model_name} on a Mac",
    "FOR_YOU_HEADING": "Is this for you?",
    "FOR_YOU": "Yes, if you have a {model_name} and a Mac with macOS {macos} or later, and your pages come out blank or nothing prints.",
    "DOWNLOAD_BUTTON": "Download the installer",
    "DOWNLOAD_LINE": "{file}, {size}. Free. Not signed yet, so step 1 takes a few more clicks.",
    "WHY_BLOCKED": "macOS opens an installer without asking only when it is signed with a certificate from Apple and checked by Apple. This installer is not signed yet. These steps tell macOS that you want to open it anyway.",
    "NOT_DONE_HEADING": "What this does not do",
    "NOT_DONE": "This installer adds printing only. It does not make the printer visible to an iPhone, and it does not set up scanning on a model that can scan.",
    "REMOVAL_HEADING": "Remove the driver again",
    "REMOVAL_SUMMARY": "Show the {count} removal steps",
    "TECH_SUMMARY": "Technical details: driver, licence, checksums and installed files",
    "FILES_HEADING": "Files the installer places ({count})",
    "BY_HAND_SUMMARY": "If the Use field says something else",
    "TESTED_LABEL": "How far this model is tested:",
    "SOURCE_LINK": "Source code of this exact version",
    "MAKER_FIX_LABEL": "Maker and model name changed by me:",
    "HOME_BUILD_HEADING": "Build the installer yourself",
    "HOME_BUILD_TEXT": "You can build the installer yourself on your own Mac: by hand, or with my Kiro power.",
    "HOME_BUILD_LINK": "How to build it yourself",
    "MODEL_BUILD_LINK": "Build this installer yourself on your own Mac",
    "FAMILIAR_HEADING": "What other people report",
    "FAMILIAR_NOTE": "The first two are reports found on forums; the last one is mine. I cannot say whether this installer fixes each of them.",
    "BUILD_HEADING": "Build the installer yourself",
    "BUILD_INTRO": "You can build the same installer on your own Mac. Everything on this site is made from public code.",
    "BUILD_FOR_HEADING": "This is for you if",
    "BUILD_CASE_OWN": "your printer is here, but you want a package built on your own Mac;",
    "BUILD_CASE_NEW": "your printer is not here, but an open-source driver supports it.",
    "BUILD_HOW_HEADING": "How",
    "BUILD_STEP_REPO": "Open the repository: {link}",
    "BUILD_STEP_README": "Follow the README. The build shows every command before it runs and never asks for your password.",
    "BUILD_NO_REPO": "The link to the source repository is added when the site is published.",
    "BUILD_POWER": "My Kiro power helps you write a recipe for another open-source driver and build its installer on your own Mac.",
    "POWER_LINK": "The power is in the repository: {link}",
}


class RequiredFixedTextTests(unittest.TestCase):
    """Requirements 3.7 and 6.7: every Fixed_Text equals its constant."""

    def test_each_fixed_text_equals_its_constant(self) -> None:
        for name, expected in _REQUIRED_FIXED_TEXTS.items():
            with self.subTest(name=name):
                self.assertTrue(hasattr(texts, name), f"texts has no {name}")
                self.assertEqual(getattr(texts, name), expected)


class FormatSizeTests(unittest.TestCase):
    """Requirements 3.8 and 3.20."""

    def test_examples(self) -> None:
        cases = [
            (0, "0 KB"),
            (1, "1 KB"),
            (1024, "1 KB"),
            (1025, "2 KB"),
            (1048575, "1024 KB"),
            (1048576, "1.0 MB"),
            (244904, "240 KB"),
            (248462, "243 KB"),
        ]
        for size, expected in cases:
            with self.subTest(size=size):
                self.assertEqual(texts.format_size(size), expected)


class FormatSizePropertyTests(unittest.TestCase):
    # Feature: website, Property 14: Size text
    # **Validates: Requirements 3.8, 3.20**

    @settings(max_examples=300)
    @given(st.one_of(st.integers(min_value=0, max_value=4 * 1048576),
                     st.integers(min_value=0, max_value=10 ** 12)))
    def test_size_text(self, size: int) -> None:
        text = texts.format_size(size)
        if size < 1048576:
            self.assertRegex(text, r"^(0|[1-9][0-9]*) KB$")
            n = int(text[:-len(" KB")])
            if size == 0:
                self.assertEqual(n, 0)
            else:
                self.assertTrue((n - 1) * 1024 < size <= n * 1024,
                                f"{size} gave {text}")
        else:
            self.assertRegex(text, r"^[1-9][0-9]*\.[0-9] MB$")
            whole, tenth = text[:-len(" MB")].split(".")
            m = int(whole) * 10 + int(tenth)
            # (m - 1) * 104857.6 < size <= m * 104857.6, times ten in integers.
            self.assertTrue((m - 1) * 1048576 < size * 10 <= m * 1048576,
                            f"{size} gave {text}")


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
                      "checked on a real Mac before I call them tested."))

    @settings(max_examples=200)
    @given(st.dates())
    def test_format_date_round_trip(self, date: datetime.date) -> None:
        text = texts.format_date(date)
        self.assertRegex(text, r"^[1-9][0-9]? [A-Z][a-z]+ [0-9]{4}$")
        self.assertEqual(text.split(" ")[1], _MONTHS[date.month - 1])
        self.assertEqual(_parse_date(text), date)


if __name__ == "__main__":
    unittest.main()
