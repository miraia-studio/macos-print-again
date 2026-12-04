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
