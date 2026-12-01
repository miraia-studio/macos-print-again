"""Tests for Driver_Notes (website Requirements 1.15 and 3.27): the optional
list driver_notes in the Reports_File, its checks, and its place at the top
of the technical Fold of every Model_Page of the driver. All inputs are
synthetic.
"""
from __future__ import annotations

import unittest

from hypothesis import given, settings
from hypothesis import strategies as st

from resurrect.builder.errors import Stop
from resurrect.site import pages
from tests import site_inputs
from tests.site_inputs import SiteInputs, synthetic_reports
from tests.test_site_pages import LINKS, main_of, make_driver, parse
from resurrect.site.datafile import load_data_file
from resurrect.site.reports import load_reports

SHA = site_inputs.sha256(site_inputs.PACKAGE_BYTES)
NOTES = ["A synthetic note about how this package was built.",
         "A second synthetic note: 1.0 is this package's version."]


def with_notes(notes):
    reports = synthetic_reports(SHA)
    reports["driver_notes"] = notes
    return reports


def stop_for(reports) -> Stop:
    with SiteInputs(reports=reports) as inputs:
        driver = load_data_file(inputs.data_file)
        try:
            load_reports(driver, inputs.recipes, say=lambda line: None)
        except Stop as stop:
            return stop
    raise AssertionError("no stop")


class LoadTest(unittest.TestCase):
    def test_absent_means_none(self):
        driver = make_driver(reports=synthetic_reports(SHA))
        self.assertEqual(driver.reports.driver_notes, [])

    def test_present_in_order(self):
        driver = make_driver(reports=with_notes([{"sentence": s} for s in NOTES]))
        self.assertEqual([n["sentence"] for n in driver.reports.driver_notes], NOTES)

    def test_bad_values_stop_naming_the_entry(self):
        cases = [
            ("not a list", {"sentence": "x"}, "the field driver_notes is missing or not valid"),
            ("empty sentence", [{"sentence": " "}],
             "the field driver_notes[0].sentence is missing or not valid"),
            ("no sentence", [{}], "the field driver_notes[0].sentence is missing or not valid"),
            ("not an object", ["x"], "the field driver_notes[0] is missing or not valid"),
            ("unknown key", [{"sentence": "x", "checked": "2026-01-01"}],
             "driver_notes[0] has the unknown field checked"),
        ]
        for label, notes, tail in cases:
            with self.subTest(label):
                stop = stop_for(with_notes(notes))
                self.assertEqual(stop.step, "reports")
                self.assertTrue(stop.message.endswith(tail), stop.message)

    def test_banned_phrase_stops(self):
        stop = stop_for(with_notes([{"sentence": "The vendor has no driver for it."}]))
        self.assertTrue(stop.message.endswith(
            'driver_notes[0] contains the banned phrase "has no driver"'), stop.message)

    def test_private_text_stops_without_the_text(self):
        stop = stop_for(with_notes([{"sentence": "Built in /Users/synthuser/work."}]))
        self.assertTrue(stop.message.endswith(
            "driver_notes[0] field sentence contains a home path"), stop.message)
        self.assertNotIn("synthuser", stop.message)


class PageTest(unittest.TestCase):
    def test_top_of_the_technical_fold_each_once(self):
        driver = make_driver(reports=with_notes([{"sentence": s} for s in NOTES]))
        for model in driver.data["models"]:
            tree = parse(pages.model_page(driver, model, LINKS))
            with self.subTest(model=model["model_name"]):
                tech = main_of(tree).find("details", "tech")
                top = tech.nodes()[1:]  # after <summary>
                self.assertEqual([n.raw_text() for n in top[:2]], NOTES)
                self.assertEqual([n.attrs.get("class") for n in top[:3]],
                                 ["driver-note", "driver-note", None])
                self.assertEqual(top[2].find("a", "source-link").attrs["href"],
                                 LINKS[site_inputs.ARCHIVE_FILE])
                notes = tree.root.find_all(cls="driver-note")
                self.assertEqual(len(notes), 2)
                for note in NOTES:
                    self.assertEqual(tree.root.raw_text().count(note), 1)

    def test_no_notes_on_the_home_page_or_without_notes(self):
        driver = make_driver(reports=with_notes([{"sentence": s} for s in NOTES]))
        home = parse(pages.home_page([driver], LINKS))
        self.assertEqual(home.root.find_all(cls="driver-note"), [])
        plain = make_driver()
        page = parse(pages.model_page(plain, plain.data["models"][0], LINKS))
        self.assertEqual(page.root.find_all(cls="driver-note"), [])


_SENTENCE = st.text(alphabet=st.sampled_from("abc <>&\"' é."), min_size=1, max_size=30) \
    .filter(lambda s: s.strip())


class EscapingProperty(unittest.TestCase):
    # Feature: website, Property 16: Driver_Notes read back
    @settings(max_examples=100, deadline=None)
    @given(st.lists(_SENTENCE, min_size=1, max_size=3))
    def test_read_back_equals_the_sentence(self, sentences):
        driver = make_driver(reports=with_notes([{"sentence": s} for s in sentences]))
        tree = parse(pages.model_page(driver, driver.data["models"][0], LINKS))
        self.assertEqual([n.raw_text() for n in tree.root.find_all(cls="driver-note")],
                         sentences)


if __name__ == "__main__":
    unittest.main()
