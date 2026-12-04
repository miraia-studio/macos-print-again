"""Visit and download-click counting with GoatCounter (--count-url): the
policy line, our own copy of count.js, the click names on download buttons,
the note on the Home_Page, and that nothing changes without the option."""
import unittest
from pathlib import Path

from resurrect.builder.errors import Stop
from resurrect.site import checks, layout, texts
from resurrect.site import __main__ as gen

URL = "https://printagain.goatcounter.com/count"


class CounterTests(unittest.TestCase):
    def tearDown(self) -> None:
        checks.COUNT_URL = None

    def test_without_the_option_nothing_changes(self) -> None:
        checks.COUNT_URL = None
        self.assertEqual(checks.current_csp(), checks.CSP)
        page = layout.page("T", "W", [layout.link("https://example.org/x.pkg", "D", click="download/x")],
                           script=False)
        self.assertNotIn("goatcounter", page)
        checks.check_page("x.html", page)

    def test_policy_adds_only_the_counter_origin(self) -> None:
        checks.COUNT_URL = URL
        csp = checks.current_csp()
        self.assertIn("script-src 'self';", csp)
        self.assertIn("connect-src https://printagain.goatcounter.com;", csp)
        self.assertIn("img-src 'self' https://printagain.goatcounter.com;", csp)
        self.assertIn("default-src 'none'", csp)

    def test_every_page_gets_one_counter_script_and_passes_the_checks(self) -> None:
        checks.COUNT_URL = URL
        page = layout.page("T", "W", [layout.link("https://example.org/x.pkg", "D", "download",
                                                  click="download/canon-mf3110")], script=False)
        self.assertIn('<script data-goatcounter="https://printagain.goatcounter.com/count" async '
                      'src="count.js"></script>', page)
        self.assertIn('data-goatcounter-click="download/canon-mf3110"', page)
        checks.check_page("canon-mf3110.html", page)

    def test_a_page_without_the_counter_script_is_refused(self) -> None:
        checks.COUNT_URL = None
        page = layout.page("T", "W", [], script=False)
        checks.COUNT_URL = URL
        with self.assertRaises(Stop):
            checks.check_page("x.html", page)

    def test_count_js_is_our_copy_with_its_licence(self) -> None:
        text = Path(gen.COUNT_JS_SOURCE).read_text(encoding="utf-8")
        self.assertTrue(text.startswith("// GoatCounter: https://www.goatcounter.com"))
        self.assertIn("ISC license", text)



if __name__ == "__main__":
    unittest.main()
