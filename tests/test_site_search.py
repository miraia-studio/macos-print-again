"""Search-engine files and page descriptions: --site-url writes sitemap.xml,
robots.txt and, for a custom domain at its root, CNAME; every page carries a
<meta name="description">."""
import argparse
import unittest

from resurrect.site import __main__ as gen
from resurrect.site import layout, texts


class SiteUrlTests(unittest.TestCase):
    def test_adds_slash_and_needs_https(self) -> None:
        self.assertEqual(gen.site_url("https://printagain.miraia.studio"),
                         "https://printagain.miraia.studio/")
        for bad in ("http://printagain.miraia.studio/", "printagain.miraia.studio",
                    "https://printagain.miraia.studio/?a=1"):
            with self.assertRaises(argparse.ArgumentTypeError):
                gen.site_url(bad)

    def test_custom_domain_gets_cname_sitemap_and_robots(self) -> None:
        files = gen.search_files("https://printagain.miraia.studio/",
                                 ["index.html", "brother-dcp-1610w-series.html"])
        self.assertEqual(files["CNAME"], "printagain.miraia.studio\n")
        self.assertIn("<loc>https://printagain.miraia.studio/</loc>", files["sitemap.xml"])
        self.assertIn("<loc>https://printagain.miraia.studio/brother-dcp-1610w-series.html</loc>",
                      files["sitemap.xml"])
        self.assertIn("Sitemap: https://printagain.miraia.studio/sitemap.xml",
                      files["robots.txt"])

    def test_github_io_or_sub_path_gets_no_cname(self) -> None:
        for url in ("https://miraia-studio.github.io/macos-print-again/",
                    "https://example.org/printagain/"):
            self.assertNotIn("CNAME", gen.search_files(url, ["index.html"]))


class DescriptionTests(unittest.TestCase):
    def test_page_writes_the_description_after_the_title(self) -> None:
        html = layout.page("T", "W", [], script=False,
                           description_html=layout.fill(texts.HOME_DESCRIPTION))
        head = html.split("</head>")[0]
        self.assertIn('<meta name="description" content="Does your printer print blank pages', head)
        self.assertLess(head.index("<title>"), head.index('name="description"'))

    def test_model_description_names_the_model(self) -> None:
        text = layout.fill(texts.MODEL_DESCRIPTION, model_name=layout.e("Brother DCP-1610W series"))
        self.assertTrue(text.startswith("Does your Brother DCP-1610W series print blank pages"))


if __name__ == "__main__":
    unittest.main()
