# The install steps chosen by package.notarized (package-signing
# Requirement 5). All inputs are synthetic.
import unittest

from resurrect.site import pages, texts
from resurrect.site.datafile import check_fields, _Invalid
from tests.site_inputs import synthetic_data
from tests.test_site_pages import LINKS, make_driver, parse


def page_for(notarized=None, signed=None):
    data = synthetic_data()
    if signed is not None:
        data["package"]["signed"] = signed
    if notarized is not None:
        data["package"]["notarized"] = notarized
    driver = make_driver(data)
    return parse(pages.model_page(driver, driver.data["models"][0], LINKS)).root


class NotarizedStepsTests(unittest.TestCase):
    def test_notarized_has_no_open_anyway(self):
        root = page_for(notarized=True, signed=True)
        text = root.text()
        self.assertNotIn("Open Anyway", text)
        self.assertNotIn("Not Opened", text)
        self.assertNotIn("Privacy & Security", text)
        self.assertEqual(root.find_all("img"), [])
        self.assertIn(" ".join(texts.WHY_OPENS.split()), text)
        self.assertIn("The installer opens.", text)
        self.assertIn("Installer is trying to install new software.", text)
        self.assertIn("Signed with my Apple Developer ID and checked by Apple.", text)
        self.assertNotIn("Not signed yet", text)

    def test_unsigned_keeps_open_anyway(self):
        for kwargs in ({}, {"notarized": False, "signed": False},
                       {"notarized": False, "signed": True}):
            with self.subTest(kwargs):
                root = page_for(**kwargs)
                text = root.text()
                self.assertIn("Open Anyway", text)
                self.assertIn("Not signed yet", text)
                self.assertEqual(len(root.find_all("img")), len(pages.SCREENSHOTS))

    def test_later_steps_are_the_same(self):
        self.assertEqual(texts.INSTALL_STEPS_NOTARIZED[1:], texts.INSTALL_STEPS[1:])
        self.assertEqual(texts.INSTALL_STEPS_NOTARIZED[0][0], texts.INSTALL_STEPS[0][0])

    def test_notarized_only_when_true(self):
        self.assertTrue(texts.notarized({"notarized": True}))
        for value in (False, None, "true", 1):
            self.assertFalse(texts.notarized({"notarized": value}))
        self.assertFalse(texts.notarized({}))


class DataFileFieldTests(unittest.TestCase):
    def test_bad_values_are_refused(self):
        for package, field in (({"signed": "yes"}, "package.signed"),
                               ({"notarized": 1}, "package.notarized"),
                               ({"signed": False, "notarized": True}, "package.notarized")):
            with self.subTest(package):
                data = synthetic_data()
                data["package"].update(package)
                with self.assertRaises(_Invalid) as caught:
                    check_fields(data)
                self.assertIn(field, str(caught.exception))

    def test_good_values_pass(self):
        data = synthetic_data()
        data["package"].update({"signed": True, "notarized": True})
        check_fields(data)


if __name__ == "__main__":
    unittest.main()
