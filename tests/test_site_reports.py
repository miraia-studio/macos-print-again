from __future__ import annotations
# Example tests for resurrect/site/reports.py: the line for a missing
# Reports_File, the stops of the step "reports" with the exact reason texts
# of the website design's "Error Handling", and the lines for left-out
# reports. All inputs are synthetic (tests/site_inputs.py).
import unittest

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from resurrect.builder.errors import Stop
from resurrect.site.checks import find_banned
from resurrect.site.datafile import load_data_files
from resurrect.site.reports import LISTS, STEP, load_reports, shown
from tests.site_inputs import (
    DRIVER_ID, SiteInputs, empty_reports, synthetic_reports, write_reports,
)

OTHER_SHA = "f" * 64


class ReportsFile(unittest.TestCase):

    def setUp(self) -> None:
        self.inputs = SiteInputs()
        self.addCleanup(self.inputs.close)
        self.driver = load_data_files([self.inputs.data_file], None)[0]
        self.sha = self.driver.data["package"]["sha256"]
        self.lines = []

    def load(self):
        return load_reports(self.driver, self.inputs.recipes,
                            say=self.lines.append)

    def write(self, reports) -> str:
        return str(write_reports(self.inputs.recipes, reports))

    def assertStop(self, reason: str) -> None:
        with self.assertRaises(Stop) as caught:
            self.load()
        self.assertEqual(caught.exception.step, STEP)
        self.assertEqual(caught.exception.message, reason)
        self.assertEqual(self.lines, [])

    # Requirement 1.4

    def test_missing_file_prints_one_line_and_gives_no_reports(self) -> None:
        reports = self.load()
        path = self.inputs.recipes / DRIVER_ID / "reports.json"
        self.assertEqual(self.lines, [
            f"No reports for synthetic: {path} does not exist."])
        self.assertFalse(reports.found)
        self.assertEqual(reports.print_reports, [])
        self.assertEqual(reports.vendor_notes, [])
        self.assertEqual(reports.removal_reports, [])

    def test_valid_file_loads_without_lines(self) -> None:
        self.write(synthetic_reports(self.sha))
        reports = self.load()
        self.assertTrue(reports.found)
        self.assertEqual(len(reports.print_reports), 1)
        self.assertEqual(len(reports.vendor_notes), 1)
        self.assertEqual(len(reports.removal_reports), 1)
        self.assertEqual(self.lines, [])

    # Requirement 1.5

    def test_bad_json_stops_with_message_and_line(self) -> None:
        path = self.write('{\n"format": 1\n')
        self.assertStop(f"{path} is not valid JSON: "
                        "Expecting ',' delimiter at line 3")

    def test_missing_field_stops_naming_entry_and_field(self) -> None:
        reports = synthetic_reports(self.sha)
        del reports["removal_reports"][0]["macos"]
        path = self.write(reports)
        self.assertStop(f"{path}: the field removal_reports[0].macos "
                        "is missing or not valid")

    # Requirement 7.5: the page counter is optional; without it the report
    # says what was not checked and why.
    def without_counters(self, not_checked) -> dict:
        reports = synthetic_reports(self.sha)
        entry = reports["print_reports"][0]
        entry["page_counter_before"] = None
        entry["page_counter_after"] = None
        entry["not_checked"] = not_checked
        return reports

    def test_report_without_counters_and_with_reason_loads(self) -> None:
        self.write(self.without_counters(
            ["The page counter was not read: the printer left the network."]))
        reports = self.load()
        self.assertIsNone(reports.print_reports[0]["page_counter_after"])
        self.assertEqual(self.lines, [])

    def test_report_without_counters_and_without_reason_stops(self) -> None:
        path = self.write(self.without_counters([]))
        self.assertStop(f"{path}: the field print_reports[0].not_checked "
                        "is missing or not valid")

    def test_only_one_counter_stops_naming_the_missing_one(self) -> None:
        reports = synthetic_reports(self.sha)
        reports["print_reports"][0]["page_counter_before"] = None
        path = self.write(reports)
        self.assertStop(f"{path}: the field print_reports[0].page_counter_before "
                        "is missing or not valid")

    def test_empty_not_checked_entry_stops_with_position(self) -> None:
        path = self.write(self.without_counters(["A reason.", " "]))
        self.assertStop(f"{path}: the field print_reports[0].not_checked[1] "
                        "is missing or not valid")

    def test_unknown_field_stops_naming_entry_and_key(self) -> None:
        reports = synthetic_reports(self.sha)
        reports["vendor_notes"][0]["synthetic_extra"] = "x"
        path = self.write(reports)
        self.assertStop(f"{path}: vendor_notes[0] has the unknown field "
                        "synthetic_extra")

    # Requirement 1.6

    def test_print_report_for_excluded_model_stops(self) -> None:
        reports = synthetic_reports(self.sha)
        reports["print_reports"][0]["model_name"] = "Synthetic Excluded"
        path = self.write(reports)
        self.assertStop(f'{path}: print_reports[0] names the model '
                        '"Synthetic Excluded", which the package of '
                        'synthetic does not serve')

    def test_vendor_note_for_excluded_model_stops(self) -> None:
        reports = synthetic_reports(self.sha)
        reports["vendor_notes"][0]["model_name"] = "Synthetic Excluded"
        path = self.write(reports)
        self.assertStop(f'{path}: vendor_notes[0] names the model '
                        '"Synthetic Excluded", which the package of '
                        'synthetic does not serve')

    def test_left_out_print_report_for_excluded_model_does_not_stop(
            self) -> None:
        reports = synthetic_reports(self.sha)
        reports["print_reports"][0]["model_name"] = "Synthetic Excluded"
        reports["print_reports"][0]["package_sha256"] = OTHER_SHA
        self.write(reports)
        self.assertTrue(self.load().found)

    # Requirement 1.9

    def test_banned_phrase_in_vendor_note_stops(self) -> None:
        reports = synthetic_reports(self.sha)
        reports["vendor_notes"][0]["sentence"] = (
            "The synthetic vendor  HAS\tNo driver for this model.")
        path = self.write(reports)
        self.assertStop(f'{path}: vendor_notes[0] for "Synthetic One" '
                        'contains the banned phrase "has no driver"')

    def test_needs_no_driver_in_vendor_note_does_not_stop(self) -> None:
        reports = synthetic_reports(self.sha)
        reports["vendor_notes"][0]["sentence"] = (
            "The synthetic model needs no driver from the vendor.")
        self.write(reports)
        self.assertTrue(self.load().found)


class LeftOutReports(unittest.TestCase):

    # Requirements 1.7 and 1.8

    def setUp(self) -> None:
        self.inputs = SiteInputs()
        self.addCleanup(self.inputs.close)
        self.driver = load_data_files([self.inputs.data_file], None)[0]
        self.sha = self.driver.data["package"]["sha256"]

    def test_left_out_lines_and_shown_reports(self) -> None:
        data = synthetic_reports(self.sha)
        old_print = dict(data["print_reports"][0], date="2025-12-01",
                         package_sha256=OTHER_SHA)
        old_removal = dict(data["removal_reports"][0], date="2025-12-02",
                           package_sha256=OTHER_SHA)
        data["print_reports"].insert(0, old_print)
        data["removal_reports"].append(old_removal)
        write_reports(self.inputs.recipes, data)
        reports = load_reports(self.driver, self.inputs.recipes,
                               say=lambda line: None)
        lines = []
        result = shown(reports, self.sha, DRIVER_ID, say=lines.append)
        self.assertEqual(lines, [
            "Left out a print report for Synthetic One on 2025-12-01: "
            f"its SHA-256 {OTHER_SHA} is not the package SHA-256.",
            "Left out a removal report for synthetic on 2025-12-02: "
            f"its SHA-256 {OTHER_SHA} is not the package SHA-256.",
        ])
        self.assertEqual(result.print_reports, [data["print_reports"][1]])
        self.assertEqual(result.removal_reports,
                         [data["removal_reports"][0]])

    def test_no_lines_when_all_reports_are_shown(self) -> None:
        write_reports(self.inputs.recipes, empty_reports())
        reports = load_reports(self.driver, self.inputs.recipes,
                               say=lambda line: None)
        lines = []
        result = shown(reports, self.sha, DRIVER_ID, say=lines.append)
        self.assertEqual(lines, [])
        self.assertEqual(result.print_reports, [])
        self.assertEqual(result.removal_reports, [])


# Property 11 (module part): strategies for a valid Reports_File and for
# one change to one key of one entry.

SERVED = ("Synthetic One", "Synthetic Two")

# Plain lower-case words: no digits, so no Private_Text pattern matches,
# and texts with a Banned_Phrase are filtered out.
_safe_text = st.lists(
    st.text(alphabet="abcdefghijklmnopqrstuvwxyz", min_size=1, max_size=8),
    min_size=1, max_size=6,
).map(lambda words: "synthetic " + " ".join(words)).filter(
    lambda text: find_banned(text) is None)
_date = st.dates().map(lambda d: d.isoformat())
_macos = st.lists(st.integers(0, 99), min_size=1, max_size=3).map(
    lambda parts: ".".join(str(p) for p in parts))


@st.composite
def _print_report(draw, package_sha: str) -> dict:
    if draw(st.booleans()):
        before = draw(st.integers(0, 10 ** 6))
        after = before + draw(st.integers(1, 1000))
        not_checked = draw(st.lists(_safe_text, max_size=2))
    else:
        before = after = None
        not_checked = draw(st.lists(_safe_text, min_size=1, max_size=2))
    return {
        "model_name": draw(st.sampled_from(SERVED)),
        "date": draw(_date),
        "macos": draw(_macos),
        "package_sha256": draw(st.sampled_from((package_sha, OTHER_SHA))),
        "use_filled_by": draw(st.sampled_from(("macos", "human"))),
        "job": draw(_safe_text),
        "page_counter_before": before,
        "page_counter_after": after,
        "not_checked": not_checked,
        "paper": draw(_safe_text),
        "removed_before": draw(st.lists(_safe_text, max_size=3)),
    }


_vendor_note = st.fixed_dictionaries({
    "model_name": st.sampled_from(SERVED),
    "sentence": _safe_text,
    "checked": _date,
})


@st.composite
def _removal_report(draw, package_sha: str) -> dict:
    return {
        "date": draw(_date),
        "macos": draw(_macos),
        "package_sha256": draw(st.sampled_from((package_sha, OTHER_SHA))),
    }


@st.composite
def _valid_reports(draw, package_sha: str, nonempty: str) -> dict:
    """A valid Reports_File in which the list nonempty has an entry."""
    sizes = {name: (1 if name == nonempty else 0) for name in
             ("print_reports", "vendor_notes", "removal_reports")}
    return {
        "format": 1,
        "print_reports": draw(st.lists(_print_report(package_sha),
                                       min_size=sizes["print_reports"],
                                       max_size=3)),
        "vendor_notes": draw(st.lists(_vendor_note,
                                      min_size=sizes["vendor_notes"],
                                      max_size=3)),
        "removal_reports": draw(st.lists(_removal_report(package_sha),
                                         min_size=sizes["removal_reports"],
                                         max_size=3)),
    }


_BAD_TEXT = (None, 1, "", "   ", ["synthetic"])
_BAD_DATE = (None, 20260101, "", "2026-02-30", "2026-1-2", "2026-01-02x")
_BAD_MACOS = (None, 26, "", "26.", "v26", "26..0")
_BAD_SHA = (None, "", "a" * 63, "A" * 64, "g" * 64, "a" * 65)
# None is valid when both counters are None; bad_choices adds it when the
# other counter is an integer.
_BAD_COUNTER = (-1, True, False, 1.5, "10")
_BAD_LIST = (None, "synthetic", {}, 1)

# For each key: values outside its rule. Each value comes with the suffix
# the stop adds after the key, for values that fail inside a list.
_BAD = {
    "model_name": [(v, "") for v in _BAD_TEXT],
    "paper": [(v, "") for v in _BAD_TEXT],
    "sentence": [(v, "") for v in _BAD_TEXT],
    "date": [(v, "") for v in _BAD_DATE],
    "checked": [(v, "") for v in _BAD_DATE],
    "macos": [(v, "") for v in _BAD_MACOS],
    "package_sha256": [(v, "") for v in _BAD_SHA],
    "use_filled_by": [(v, "") for v in (None, "", "MacOS", "nobody", True)],
    "page_counter_before": [(v, "") for v in _BAD_COUNTER],
    "page_counter_after": [(v, "") for v in _BAD_COUNTER],
    "job": [(v, "") for v in _BAD_TEXT],
    "removed_before": [(v, "") for v in _BAD_LIST]
    + [([""], "[0]"), (["   "], "[0]")],
    "not_checked": [(v, "") for v in _BAD_LIST]
    + [([""], "[0]"), (["   "], "[0]")],
}


def bad_choices(entry: dict, key: str) -> list:
    """The values outside the rule of key for this entry, with suffixes."""
    choices = list(_BAD[key])
    before = entry.get("page_counter_before")
    after = entry.get("page_counter_after")
    if key == "page_counter_after" and before is not None:
        # An integer that is not greater than before, and a lone None.
        choices += [(before, ""), (None, "")]
    if key == "page_counter_before" and after is not None:
        choices.append((None, ""))
    if key == "not_checked" and before is None:
        # Without counters, an empty list says nothing about why.
        choices.append(([], ""))
    return choices

_unknown_key = st.text(alphabet="abcdefghijklmnopqrstuvwxyz_",
                       min_size=1, max_size=12)


class ReportsFileProperty(unittest.TestCase):

    def setUp(self) -> None:
        self.inputs = SiteInputs()
        self.addCleanup(self.inputs.close)
        self.driver = load_data_files([self.inputs.data_file], None)[0]
        self.sha = self.driver.data["package"]["sha256"]

    def load(self, lines: list):
        return load_reports(self.driver, self.inputs.recipes,
                            say=lines.append)

    # Feature: website, Property 11: Reports_File checks name the entry and field
    # **Validates: Requirements 1.5**
    @settings(max_examples=200, deadline=None,
              suppress_health_check=[HealthCheck.too_slow])
    @given(data=st.data())
    def test_changed_key_stops_naming_file_list_position_and_key(
            self, data) -> None:
        name = data.draw(st.sampled_from(LISTS), label="list")
        reports = data.draw(_valid_reports(self.sha, name), label="reports")
        path = write_reports(self.inputs.recipes, reports)
        lines: list = []
        self.assertTrue(self.load(lines).found)
        self.assertEqual(lines, [])

        entries = reports[name]
        i = data.draw(st.integers(0, len(entries) - 1), label="position")
        entry = entries[i]
        change = data.draw(st.sampled_from(("remove", "bad", "unknown")),
                           label="change")
        if change == "unknown":
            key = data.draw(_unknown_key.filter(lambda k: k not in entry),
                            label="unknown key")
            entry[key] = data.draw(st.one_of(st.none(), st.integers(),
                                             _safe_text), label="value")
            reason = f"{path}: {name}[{i}] has the unknown field {key}"
        else:
            key = data.draw(st.sampled_from(sorted(entry)), label="key")
            suffix = ""
            if change == "remove":
                del entry[key]
            else:
                choices = bad_choices(entry, key)
                value, suffix = data.draw(st.sampled_from(choices),
                                          label="bad value")
                entry[key] = value
            reason = (f"{path}: the field {name}[{i}].{key}{suffix} "
                      "is missing or not valid")
        write_reports(self.inputs.recipes, reports)

        with self.assertRaises(Stop) as caught:
            self.load(lines)
        self.assertEqual(caught.exception.step, STEP)
        self.assertEqual(caught.exception.message, reason)
        self.assertIn(str(path), caught.exception.message)
        self.assertIn(f"{name}[{i}]", caught.exception.message)
        self.assertIn(key, caught.exception.message)
        self.assertEqual(lines, [])


if __name__ == "__main__":
    unittest.main()
