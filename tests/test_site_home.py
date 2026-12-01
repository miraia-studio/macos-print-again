"""Tests for the Home_Page after the approved prototype (website task 16):
Requirements 2.6 to 2.8, 2.10 to 2.13, 2.17 to 2.20, 4.3, 4.14.

The expected sentences are copied from .kiro/specs/website/requirements.md.
The search script's behaviour in a browser is not tested here: the tests
run no JavaScript. They check the page it reads and the strings it holds.
"""
from __future__ import annotations

import copy
import json
import re
import unittest

from hypothesis import given, settings
from hypothesis import strategies as st

from resurrect.site import home, pages, script, texts
from tests import site_inputs
from tests.site_inputs import PACKAGE_FILE, synthetic_data, synthetic_reports
from tests.test_site_pages import (LINKS, collapse, main_of, make_driver,
                                   other_driver_data, parse)

SHA = site_inputs.sha256(site_inputs.PACKAGE_BYTES)


def released_reports() -> dict:
    return synthetic_reports(SHA)


class HomeOrderTest(unittest.TestCase):
    """Requirement 2.17: the sections in order, the Build_Block last."""

    def test_sections_in_order(self):
        tree = parse(pages.home_page([make_driver(), make_driver(other_driver_data())],
                                     LINKS))
        top = [(n.tag, n.attrs.get("class")) for n in main_of(tree).nodes()]
        self.assertEqual(top, [
            ("div", "offer"), ("section", "how"), ("section", "model-lists"),
            ("section", "card good"), ("section", "maker"),
            ("details", "familiar"), ("section", "card build-block")])


class FirstScreenTest(unittest.TestCase):
    """Requirements 2.10, 2.11, 2.20."""

    def setUp(self):
        self.tree = parse(pages.home_page([make_driver()], LINKS))
        self.main = main_of(self.tree)
        self.offer = self.main.find("div", "offer")

    def test_two_columns(self):
        self.assertEqual([(n.tag, n.attrs.get("class")) for n in self.offer.nodes()],
                         [("div", "offer-text"), ("figure", "outcome")])

    def test_text_column(self):
        text = self.offer.find("div", "offer-text")
        nodes = text.nodes()
        self.assertEqual(nodes[0].tag, "h1")
        self.assertEqual(nodes[0].text(),
                         "Does your printer print blank pages from your Mac?")
        self.assertEqual(nodes[1].text(), collapse(
            "Often the printer itself is fine. The Mac is using a general driver "
            "that the printer does not understand. Type your model, and you get "
            "a driver made for it."))
        self.assertEqual(self.main.find_all("h1"), [nodes[0]])
        classes = [n.attrs.get("class") for n in nodes]
        self.assertEqual(classes[-6:], ["search", "search-hint", "search-none",
                                        "result-count", None, "quiet-facts"])
        quiet = text.find("p", "quiet-facts")
        self.assertEqual(quiet.text(),
                         "Free \u00b7 No account \u00b7 macOS 13 or later \u00b7 Printing only")
        self.assertIs(quiet, nodes[-1])

    def test_search_block(self):
        search = self.offer.find("div", "search")
        self.assertIn("hidden", search.attrs)
        label = search.find("label")
        self.assertEqual((label.text(), label.attrs.get("for")), ("Your printer model", "q"))
        self.assertEqual(search.find("p", "field-help").text(),
                         "The model name is usually on the front of the printer, "
                         "for example DCP-1610W.")
        field = search.find("input")
        self.assertEqual({k: field.attrs.get(k) for k in ("id", "type", "placeholder")},
                         {"id": "q", "type": "search", "placeholder": "For example 1610"})
        self.assertEqual(field.attrs.get("aria-describedby"), "q-help")
        button = search.find("button")
        self.assertEqual(button.text(), "Find my printer")
        self.assertEqual((button.attrs.get("type"), button.attrs.get("id")),
                         ("button", "find"))
        self.assertIn("download", button.attrs.get("class").split())
        self.assertEqual(self.tree.root.find_all("form"), [])

    def test_without_the_script(self):
        hint = self.offer.find("p", "search-hint")
        self.assertNotIn("hidden", hint.attrs)
        self.assertEqual(hint.text(), "Find your printer's brand in the list further "
                                      "down and open it to see its models.")
        none = self.offer.find("p", "search-none")
        self.assertIn("hidden", none.attrs)
        self.assertEqual(none.text(), "No model matches. Try only the number, for "
                                      "example 1610.")
        self.assertEqual(self.offer.find("p", "result-count").text(), "")
        for fold in self.main.find_all("details", "brand"):
            self.assertNotIn("open", fold.attrs)
            self.assertNotIn("hidden", fold.attrs)

    def test_outcome_picture(self):
        figure = self.offer.find("figure", "outcome")
        self.assertEqual([c.text() for c in figure.find_all("span", "sheet-caption")],
                         ["Now", "After"])
        self.assertEqual(figure.find("figcaption").text(),
                         "The same printer and the same page: first with the "
                         "general driver, then with a driver made for the printer.")
        for sheet in figure.find_all("div", "sheet"):
            self.assertEqual(sheet.attrs.get("aria-hidden"), "true")
        self.assertEqual(self.tree.root.find_all("img"), [])

    def test_development_line_in_first_column(self):
        text = self.offer.find("div", "offer-text")
        self.assertEqual(text.nodes()[2].attrs.get("class"), "development")


class HowTest(unittest.TestCase):
    def test_four_cards(self):
        how = main_of(parse(pages.home_page([make_driver()], LINKS))).find("section", "how")
        self.assertEqual(how.find("h2").text(), "How it works")
        items = how.find("ol", "how-list").nodes()
        self.assertEqual([(i.find("strong").text(), i.find("span").text()) for i in items],
                         [(collapse(a), collapse(b)) for a, b in texts.HOW_STEPS])
        self.assertEqual(len(items), 4)


class ModelItemDataTest(unittest.TestCase):
    """Requirement 2.18: each model item carries the Result_Card values."""

    def test_download_and_tested_as_on_the_model_page(self):
        driver = make_driver(reports=released_reports())
        links = {PACKAGE_FILE: "https://example.invalid/r/" + PACKAGE_FILE,
                 site_inputs.ARCHIVE_FILE: site_inputs.ARCHIVE_FILE}
        main = main_of(parse(pages.home_page([driver], links)))
        section = main.find("section", "model-lists")
        self.assertEqual(section.find("h2").text(), "Every printer on the list")
        items = section.find("details", "brand").find("ul", "model-list").nodes()
        self.assertTrue(items)
        for item in items:
            name = item.find("a", "model-name").raw_text()
            model = next(m for m in driver.data["models"] if m["model_name"] == name)
            page = parse(pages.model_page(driver, model, links))
            with self.subTest(name=name):
                button = page.root.find("a", "download")
                self.assertEqual(item.attrs["data-download"], button.attrs["href"])
                tested = page.root.find("p", "tested").text()
                self.assertEqual(f"{texts.TESTED_LABEL} {item.attrs['data-tested']}",
                                 tested)
        values = {i.find("a", "model-name").raw_text(): i.attrs["data-tested"]
                  for i in items}
        self.assertEqual(values["Synthetic One"],
                         "Printed on paper with macOS 26 on 2 January 2026.")
        self.assertEqual(values["Synthetic Two"],
                         "Nobody has reported a print with this model yet. "
                         "It is on the list of the driver's authors.")

    def test_excluded_fold_inside_the_models_section(self):
        main = main_of(parse(pages.home_page([make_driver()], LINKS)))
        section = main.find("section", "model-lists")
        self.assertEqual(len(section.find_all("details", "excluded")), 1)
        self.assertEqual(section.nodes()[-1].attrs.get("class"), "excluded")


class GoodToKnowTest(unittest.TestCase):
    """Requirement 2.19."""

    def points(self, drivers):
        good = main_of(parse(pages.home_page(drivers, LINKS))).find("section", "card good")
        self.assertEqual(good.find("h2").text(), "Good to know")
        return [li.text() for li in good.find("ul").nodes()]

    def test_no_print_report(self):
        points = self.points([make_driver()])
        self.assertEqual(points, [
            "Nobody has reported a print with these installers yet. Every model "
            "here is on the list of its driver's authors.",
            "The installers are built for Macs with Apple chips and for Intel Macs. "
            "So far only one of them has been installed, on one Mac.",
            "It adds printing only. It does not set up scanning, or printing from "
            "an iPhone."])

    def test_one_model_printed(self):
        points = self.points([make_driver(reports=released_reports())])
        self.assertEqual(points[0],
                         "So far one model has printed with these installers: the "
                         "Synthetic One, on macOS 26. The other models are on their "
                         "driver authors' lists, but nobody has reported a print "
                         "for them yet.")

    def test_two_models_printed(self):
        reports = released_reports()
        second = copy.deepcopy(reports["print_reports"][0])
        second["model_name"] = "Synthetic Two"
        second["macos"] = "27.1"
        reports["print_reports"].append(second)
        points = self.points([make_driver(reports=reports)])
        self.assertEqual(points[0],
                         "So far 2 models have printed with these installers: the "
                         "Synthetic One, on macOS 26; the Synthetic Two, on macOS 27. "
                         "The other models are on the driver authors' lists, but "
                         "nobody has reported a print with these installers for "
                         "them yet.")

    def test_report_for_another_package_does_not_count(self):
        points = self.points([make_driver(reports=synthetic_reports("0" * 64))])
        self.assertTrue(points[0].startswith("Nobody has reported a print"))


class SameFilesTest(unittest.TestCase):
    """Website Requirement 1.16: a report on an earlier package whose
    installed files are the same counts; any other SHA-256 does not."""

    def test_report_on_an_earlier_package_with_the_same_files(self):
        old = "1" * 64
        for same, printed in (([old], True), (["2" * 64], False), (None, False)):
            data = synthetic_data()
            if same is not None:
                data["package"]["same_files_as"] = same
            driver = make_driver(data, reports=synthetic_reports(old))
            page = parse(pages.model_page(driver, driver.data["models"][0], LINKS))
            with self.subTest(same=same):
                self.assertEqual(page.root.find("p", "tested").text().endswith(
                    "Printed on paper with macOS 26 on 2 January 2026."), printed)

    def test_bad_same_files_as_stops(self):
        from resurrect.builder.errors import Stop
        data = synthetic_data()
        data["package"]["same_files_as"] = ["not a checksum"]
        with self.assertRaises(Stop) as caught:
            make_driver(data)
        self.assertIn("package.same_files_as[0]", caught.exception.message)


class MakerAndFamiliarTest(unittest.TestCase):
    """Requirements 2.8, 2.12."""

    def setUp(self):
        self.main = main_of(parse(pages.home_page([make_driver()], LINKS)))

    def test_maker_text(self):
        maker = self.main.find("section", "maker")
        self.assertEqual(maker.find("h2").text(), "Who makes this")
        self.assertEqual(maker.nodes()[1].text(), collapse(
            "I made this site after my own Brother printer printed blank pages on "
            "a new Mac. It is not a business. The drivers are written by their "
            "open-source authors; I only put them into an installer. All the "
            "code is public."))
        credit = maker.find("div", "credit")
        self.assertEqual(credit.nodes()[0].text(),
                         "Driver: synthetic driver, by Synthetic Author.")
        self.assertNotIn("open", credit.find("details").attrs)

    def test_familiar_fold_without_rosetta(self):
        fold = self.main.find("details", "familiar")
        self.assertNotIn("open", fold.attrs)
        self.assertEqual(fold.find("summary").text(), "What other people report")
        self.assertEqual(len(fold.find("ul").nodes()), 3)
        self.assertNotIn("Rosetta", fold.raw_text())
        self.assertEqual(fold.find("p", "familiar-note").text(),
                         "The first two are reports found on forums; the last one "
                         "is mine. I cannot say whether this installer fixes each "
                         "of them.")
        last = fold.find("ul").nodes()[-1]
        self.assertEqual(last.find_all("a"), [])
        self.assertIn("my own Brother DCP-1610W, October 2026", last.text())


_WORDS = re.compile(r"\b(we|our|ours|us)\b", re.IGNORECASE)


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, (tuple, list)):
        for item in value:
            yield from _strings(item)


class FirstPersonTest(unittest.TestCase):
    """Requirement 4.14: the maintainer speaks as "I"."""

    def test_no_constant_says_we(self):
        for name in dir(texts):
            if name.isupper():
                for text in _strings(getattr(texts, name)):
                    with self.subTest(name=name):
                        self.assertIsNone(_WORDS.search(text), text)

    def test_no_page_says_we(self):
        driver = make_driver(reports=released_reports())
        all_pages = [pages.home_page([driver], LINKS), pages.build_page(None)]
        all_pages += [pages.model_page(driver, m, LINKS) for m in driver.data["models"]]
        for page in all_pages:
            self.assertIsNone(_WORDS.search(parse(page).root.text()))

    def test_why_blocked(self):
        self.assertEqual(texts.WHY_BLOCKED,
                         "macOS opens an installer without asking only when it is "
                         "signed with a certificate from Apple and checked by Apple. "
                         "This installer is not signed yet. These steps tell macOS "
                         "that you want to open it anyway.")

    def test_macos_support_by_print_report(self):
        # Requirement 3.3: with a shown Print_Report, MACOS_SUPPORT; without,
        # MACOS_SUPPORT_UNINSTALLED, on every Model_Page of that driver.
        cases = ((released_reports(),
                  "This package supports macOS 13 and later. Only macOS 26 was tested."),
                 (None, "This package supports macOS 13 and later. It was built and "
                        "checked on macOS 26, but nobody has installed it yet."))
        for reports, expected in cases:
            driver = make_driver(reports=reports)
            for model in driver.data["models"]:
                page = parse(pages.model_page(driver, model, LINKS))
                self.assertEqual(page.root.find("p", "macos-support").text(), expected)

    def test_kiro_texts_say_i(self):
        self.assertEqual(texts.HOME_BUILD_TEXT,
                         "You can build the installer yourself on your own Mac: by "
                         "hand, or with my Kiro power.")
        self.assertEqual(texts.BUILD_POWER,
                         "My Kiro power helps you write a recipe for another "
                         "open-source driver and build its installer on your own Mac.")


class ScriptStringsTest(unittest.TestCase):
    """Requirements 2.11, 4.3: what the script reads and the texts it shows."""

    def test_texts_as_json_strings(self):
        for text in (texts.DOWNLOAD_BUTTON, texts.RESULT_STEPS, texts.RESULT_MANY,
                     texts.RESULT_TOO_MANY, texts.SEARCH_EMPTY):
            self.assertIn(json.dumps(text), script.SEARCH_SCRIPT)
        self.assertNotIn("@", script.SEARCH_SCRIPT)

    def test_page_names_it_reads(self):
        for name in ('"q"', '"find"', '"results"', '"result-count"',
                     '"data-download"', '"data-tested"', "div.search",
                     "p.search-hint", "p.search-none", "a.model-name",
                     "details.brand ul.model-list > li"):
            self.assertIn(name, script.SEARCH_SCRIPT)
        self.assertIn("var limit = 8;", script.SEARCH_SCRIPT)
        for banned in ("innerHTML", "outerHTML", "http:", "https:", "eval",
                       "fetch", "localStorage", "document.write"):
            self.assertNotIn(banned, script.SEARCH_SCRIPT)

    def test_download_leads_to_the_steps(self):
        # Requirement 2.18: after the click, the same tab goes to the
        # Model_Page at #install; a same-host link downloads in place.
        self.assertEqual((script.STEPS_ANCHOR, script.STEPS_DELAY_MS), ("install", 500))
        self.assertIn('window.location.assign(model.page + "#install");',
                      script.SEARCH_SCRIPT)
        self.assertIn("}, 500);", script.SEARCH_SCRIPT)
        self.assertIn('download.setAttribute("download", "");', script.SEARCH_SCRIPT)
        self.assertIn('download.addEventListener("click", function () {',
                      script.SEARCH_SCRIPT)
        # "Steps for this model" still links to the page without the anchor.
        self.assertIn('actions.appendChild(anchor("", ' + json.dumps(texts.RESULT_STEPS)
                      + ", model.page));", script.SEARCH_SCRIPT)
        self.assertNotIn("preventDefault", script.SEARCH_SCRIPT)

    def test_every_model_page_has_the_install_anchor(self):
        driver = make_driver()
        for model in driver.data["models"]:
            page = parse(pages.model_page(driver, model, LINKS))
            with self.subTest(model=model["model_name"]):
                found = [n for n in page.root.find_all() if n.attrs.get("id") == "install"]
                self.assertEqual(len(found), 1)
                self.assertEqual((found[0].tag, found[0].attrs.get("class")),
                                 ("p", "bin-note"))
                top = main_of(page).nodes()
                self.assertIs(top[top.index(found[0]) + 1], main_of(page).find("ol", "steps"))

    def test_result_texts(self):
        self.assertEqual(texts.RESULT_MANY.format(count=3),
                         "3 printers match. Choose yours:")
        self.assertEqual(texts.RESULT_TOO_MANY.format(count=12, limit=8),
                         "12 printers match. The first 8 are shown. Type more of "
                         "the model name, or choose yours:")
        self.assertEqual(texts.SEARCH_EMPTY,
                         "Type the model name first, for example 1610.")
        self.assertEqual(texts.RESULT_STEPS, "Steps for this model")


_MODEL = st.sampled_from(["Synthetic One", "Synthetic Two"])
_MACOS = st.sampled_from(["26.0", "26.5.2", "27.1"])


class PrintedPointProperty(unittest.TestCase):
    """Requirement 2.19, over any set of shown Print_Reports."""

    # Feature: website, Property 15: The printed point names each printed model once
    @settings(max_examples=100, deadline=None)
    @given(st.lists(st.tuples(_MODEL, _MACOS, st.dates().map(str)), max_size=4))
    def test_each_printed_model_named_once(self, drawn):
        reports = released_reports()
        template = reports["print_reports"][0]
        reports["print_reports"] = []
        for model, macos, date in drawn:
            entry = copy.deepcopy(template)
            entry.update(model_name=model, macos=macos, date=date)
            reports["print_reports"].append(entry)
        driver = make_driver(reports=reports)
        text = collapse(parse("<p>" + home.printed_point([driver]) + "</p>").root.text())
        names = sorted({m for m, _v, _d in drawn})
        if not names:
            self.assertTrue(text.startswith("Nobody has reported a print"))
        for name in ("Synthetic One", "Synthetic Two"):
            self.assertEqual(text.count(f"the {name}, on macOS "),
                             1 if name in names else 0, text)


if __name__ == "__main__":
    unittest.main()
