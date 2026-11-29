from __future__ import annotations
# Tests for the link rule of Requirement 4.13 (website design, "Links" in
# the page rules and in the page check, "Error Handling" and the Testing
# Strategy item "External links").
#
# Two sites are written by main(): one with local copies of a synthetic
# development build, and one with a Release_Base and --repository from a
# synthetic Data_File that is not a development build. socket.socket is
# patched to fail, so no test reaches the network. No printer, no sudo.
import contextlib
import io
import os
import unittest
from html.parser import HTMLParser
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from unittest import mock

from resurrect.builder.errors import Stop
from resurrect.site import checks
from resurrect.site.__main__ import main
from tests.site_inputs import SiteInputs, synthetic_data

BASE = "https://example.invalid/synthetic/releases/download/"
REPOSITORY = "https://example.invalid/synthetic/repository"
EXTERNAL_HREF = "https://example.invalid/synthetic/elsewhere"
NEW_TAB = ("_blank", "noopener noreferrer")

Attrs = Dict[str, Optional[str]]


class _Anchors(HTMLParser):
    """The attributes of every <a> start tag of a page."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.anchors: List[Attrs] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag == "a":
            self.anchors.append(dict(attrs))

    def handle_startendtag(self, tag: str, attrs) -> None:
        self.handle_starttag(tag, attrs)


def anchors(html: str) -> List[Attrs]:
    reader = _Anchors()
    reader.feed(html)
    reader.close()
    return reader.anchors


def is_relative(href: str) -> bool:
    """The design's relative href: no scheme (a : before any /), no
    leading // and no leading /."""
    colon, slash = href.find(":"), href.find("/")
    has_scheme = colon != -1 and (slash == -1 or colon < slash)
    return not has_scheme and not href.startswith("/")


def write_site(inputs: SiteInputs, extra: List[str]) -> Tuple[int, str]:
    """main() over the inputs with socket.socket failing; the exit code and
    standard error."""
    args = [str(inputs.data_file), "--out", str(inputs.out),
            "--recipes", str(inputs.recipes)] + extra
    stdout, stderr = io.StringIO(), io.StringIO()
    with mock.patch("socket.socket", side_effect=OSError(
            "synthetic: no network in tests")) as sock, \
            contextlib.redirect_stdout(stdout), \
            contextlib.redirect_stderr(stderr):
        code = main(args)
    sock.assert_not_called()
    return code, stderr.getvalue()


class SiteLinksTest(unittest.TestCase):
    """Every <a> on every page of both sites follows the link rule."""

    def check_site(self, data: dict, extra: List[str]) -> None:
        with SiteInputs(data=data) as inputs:
            self.assertEqual(write_site(inputs, extra), (0, ""))
            pages = sorted(p for p in os.listdir(inputs.out)
                           if p.endswith(".html"))
            self.assertIn("index.html", pages)
            external = relative = 0
            for name in pages:
                html = (Path(inputs.out) / name).read_text(encoding="utf-8")
                for attrs in anchors(html):
                    href = attrs.get("href") or ""
                    with self.subTest(page=name, href=href):
                        if href.startswith("https://"):
                            external += 1
                            self.assertEqual(
                                (attrs.get("target"), attrs.get("rel")),
                                NEW_TAB)
                        elif is_relative(href):
                            relative += 1
                            self.assertNotIn("target", attrs)
                            self.assertNotIn("rel", attrs)
                        else:
                            self.fail(f"{name}: href {href!r} is neither "
                                      "https:// nor relative")
            self.assertGreaterEqual(external, 1)
            self.assertGreaterEqual(relative, 1)

    def test_site_with_local_copies(self) -> None:
        self.check_site(synthetic_data(development_build=True), [])

    def test_site_with_release_base_and_repository(self) -> None:
        self.check_site(synthetic_data(development_build=False),
                        ["--release-base", BASE, "--repository", REPOSITORY])


class CheckPageLinkTest(unittest.TestCase):
    """check_page stops at step pages with the exact reasons of "Error
    Handling" on a page that breaks the link rule."""

    @classmethod
    def setUpClass(cls) -> None:
        with SiteInputs() as inputs:
            code, err = write_site(inputs, [])
            if (code, err) != (0, ""):
                raise AssertionError(f"main failed: {code} {err}")
            cls.files = sorted(os.listdir(inputs.out))
            cls.home = (Path(inputs.out) / "index.html").read_text(
                encoding="utf-8")

    def with_anchor(self, anchor: str) -> str:
        self.assertEqual(self.home.count("</main>"), 1)
        return self.home.replace("</main>", anchor + "</main>")

    def assert_stop(self, anchor: str, reason: str) -> None:
        with self.assertRaises(Stop) as caught:
            checks.check_page("index.html", self.with_anchor(anchor),
                              self.files)
        self.assertEqual((caught.exception.step, caught.exception.message),
                         ("pages", reason))

    def test_generated_page_passes(self) -> None:
        checks.check_page("index.html", self.home, self.files)
        checks.check_page("index.html", self.with_anchor(
            f'<a href="{EXTERNAL_HREF}" target="_blank" '
            'rel="noopener noreferrer">x</a>'), self.files)

    def test_https_link_without_target(self) -> None:
        self.assert_stop(
            f'<a href="{EXTERNAL_HREF}" rel="noopener noreferrer">x</a>',
            f'index.html has the https:// link {EXTERNAL_HREF} without '
            'target="_blank"')

    def test_https_link_without_rel(self) -> None:
        self.assert_stop(
            f'<a href="{EXTERNAL_HREF}" target="_blank">x</a>',
            f'index.html has the https:// link {EXTERNAL_HREF} without '
            'rel="noopener noreferrer"')

    def test_https_link_with_a_different_rel(self) -> None:
        self.assert_stop(
            f'<a href="{EXTERNAL_HREF}" target="_blank" rel="noopener">x</a>',
            f'index.html has the https:// link {EXTERNAL_HREF} without '
            'rel="noopener noreferrer"')

    def test_site_link_with_target(self) -> None:
        self.assert_stop(
            '<a href="synthetic-one.html" target="_blank">x</a>',
            "index.html has the site link synthetic-one.html with a target")


if __name__ == "__main__":
    unittest.main()
