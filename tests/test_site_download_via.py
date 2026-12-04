"""--download-via: Download buttons link through the download counter
(worker/), which counts the model and redirects to the release file. The
worker's own tests (worker/test.mjs) run here when Node is installed."""
import shutil
import subprocess
import unittest
from pathlib import Path

from resurrect.site import checks, layout

FILE = ("https://github.com/miraia-studio/macos-print-again/releases/download/"
        "carps-cups-1.0/resurrect-carps-cups-1.0.pkg")
VIA = "https://printagain-downloads.example.workers.dev"


class ViaTests(unittest.TestCase):
    def tearDown(self) -> None:
        layout.DOWNLOAD_VIA = None

    def test_without_the_option_the_link_is_the_file(self) -> None:
        layout.DOWNLOAD_VIA = None
        self.assertEqual(layout.via(FILE, "canon-mf3110"), FILE)

    def test_with_the_option_the_link_goes_through_the_counter(self) -> None:
        layout.DOWNLOAD_VIA = VIA
        href = layout.via(FILE, "canon-mf3110")
        self.assertTrue(href.startswith(VIA + "/d/canon-mf3110?to=https%3A%2F%2Fgithub.com%2F"))
        page = layout.page("T", "W", [layout.link(href, "Download", "download")], script=False)
        checks.check_page("canon-mf3110.html", page)
        self.assertIn(f'content="{checks.CSP}"', page)

    def test_site_links_are_never_rewritten(self) -> None:
        layout.DOWNLOAD_VIA = VIA
        self.assertEqual(layout.via("resurrect-carps-cups-1.0.pkg", "canon-mf3110"),
                         "resurrect-carps-cups-1.0.pkg")


class BadgeTests(unittest.TestCase):
    def tearDown(self) -> None:
        checks.BADGE_ORIGIN = None

    def test_without_the_option_there_is_no_badge_and_the_policy_is_strict(self) -> None:
        checks.BADGE_ORIGIN = None
        self.assertEqual(layout.badge("canon-mf3110"), [])
        self.assertEqual(checks.current_csp(), checks.CSP)

    def test_badge_image_passes_the_checks_and_the_policy_adds_only_images(self) -> None:
        checks.BADGE_ORIGIN = VIA
        [html] = layout.badge("canon-mf3110")
        self.assertIn(f'src="{VIA}/badge/canon-mf3110.svg"', html)
        self.assertIn('alt="Number of downloads"', html)
        page = layout.page("T", "W", [html] + layout.badge("total"), script=False)
        checks.check_page("canon-mf3110.html", page)
        csp = checks.current_csp()
        self.assertIn(f"img-src 'self' {VIA};", csp)
        self.assertIn("script-src 'self';", csp)
        self.assertNotIn("connect-src", csp)

    def test_other_outside_images_are_still_refused(self) -> None:
        checks.BADGE_ORIGIN = VIA
        for src in (f"{VIA}/stats.svg", f"{VIA}/badge/../x.svg", "https://evil.example/badge/x.svg"):
            page = layout.page("T", "W", [f'<img src="{src}" alt="x">'], script=False)
            with self.assertRaises(Exception):
                checks.check_page("x.html", page)


@unittest.skipIf(shutil.which("node") is None, "node is not installed")
class WorkerTests(unittest.TestCase):
    def test_worker(self) -> None:
        root = Path(__file__).resolve().parent.parent
        run = subprocess.run(["node", str(root / "worker" / "test.mjs")],
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertIn("worker tests: ok", run.stdout)


if __name__ == "__main__":
    unittest.main()
