from __future__ import annotations
# Tests for resurrect/site/output.py: when --out may be replaced, how the
# site is swapped in, and that every stop leaves --out as it was.
# All inputs are synthetic and live in temporary folders.
import errno
import os
import stat
import tempfile
import unittest
from unittest import mock

from resurrect.builder.errors import Stop
from resurrect.site import output
from resurrect.site.output import MARK_NAME, MARK_TEXT, check_out, write_site

MARK_LINE = ("This folder was written by python3 -m resurrect.site. "
             "Each run replaces it.\n")
SYNTHETIC_PAGE = "<p>synthetic page \u00fc</p>\n<p>line two</p>\n"


def snapshot(path: str) -> object:
    """Everything at ``path`` without following links: kind, bytes, mode."""
    info = os.lstat(path)
    if stat.S_ISLNK(info.st_mode):
        return ("link", os.readlink(path))
    if stat.S_ISDIR(info.st_mode):
        return ("dir", stat.S_IMODE(info.st_mode),
                {name: snapshot(os.path.join(path, name))
                 for name in sorted(os.listdir(path))})
    with open(path, "rb") as handle:
        return ("file", stat.S_IMODE(info.st_mode), handle.read())


def make_marked(folder: str, extra: dict) -> None:
    os.makedirs(folder)
    with open(os.path.join(folder, MARK_NAME), "w", encoding="utf-8",
              newline="\n") as handle:
        handle.write(MARK_TEXT)
    for name, data in extra.items():
        with open(os.path.join(folder, name), "wb") as handle:
            handle.write(data)


class OutputTestCase(unittest.TestCase):
    def setUp(self) -> None:
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.tmp = os.path.realpath(holder.name)
        self.parent = os.path.join(self.tmp, "parent")
        os.makedirs(self.parent)
        self.out = os.path.join(self.parent, "site")
        self.source = os.path.join(self.tmp, "synthetic-package.pkg")
        with open(self.source, "wb") as handle:
            handle.write(b"synthetic package \x00\xff bytes")

    def write(self) -> None:
        write_site(self.out, {"index.html": SYNTHETIC_PAGE,
                              "style.css": "body { margin: 0; }\n",
                              "logo.bin": b"\x00\r\n\xff"},
                   [(self.source, "synthetic-package.pkg")])

    def assert_stop(self, raised: Stop, reason: str) -> None:
        self.assertEqual(raised.step, "output")
        self.assertEqual(raised.message, reason)

    def assert_new_site(self) -> None:
        self.assertEqual(sorted(os.listdir(self.out)),
                         sorted([MARK_NAME, "index.html", "style.css",
                                 "logo.bin", "synthetic-package.pkg"]))
        self.assertEqual(os.listdir(self.parent), ["site"])


class MarkTests(OutputTestCase):
    def test_mark_text_is_the_design_sentence(self) -> None:
        self.assertEqual(MARK_NAME, ".resurrect-site")
        self.assertEqual(MARK_TEXT, MARK_LINE)

    def test_written_mark_holds_exactly_mark_text(self) -> None:
        self.write()
        with open(os.path.join(self.out, MARK_NAME), "rb") as handle:
            self.assertEqual(handle.read(), MARK_LINE.encode("utf-8"))

    def test_text_is_utf8_with_lf_and_bytes_and_copies_are_exact(self) -> None:
        self.write()
        with open(os.path.join(self.out, "index.html"), "rb") as handle:
            data = handle.read()
        self.assertEqual(data, SYNTHETIC_PAGE.encode("utf-8"))
        self.assertNotIn(b"\r", data)
        with open(os.path.join(self.out, "logo.bin"), "rb") as handle:
            self.assertEqual(handle.read(), b"\x00\r\n\xff")
        with open(os.path.join(self.out, "synthetic-package.pkg"),
                  "rb") as handle:
            self.assertEqual(handle.read(),
                             b"synthetic package \x00\xff bytes")


class AcceptedOutTests(OutputTestCase):
    def test_missing_out_is_created(self) -> None:
        check_out(self.out)
        self.write()
        self.assert_new_site()

    def test_empty_out_is_filled(self) -> None:
        os.makedirs(self.out)
        check_out(self.out)
        self.write()
        self.assert_new_site()

    def test_marked_out_is_replaced_and_old_files_are_gone(self) -> None:
        make_marked(self.out, {"old-page.html": b"synthetic old page",
                               "index.html": b"synthetic old index"})
        os.makedirs(os.path.join(self.out, "old-folder"))
        check_out(self.out)
        self.write()
        self.assert_new_site()
        with open(os.path.join(self.out, "index.html"), "rb") as handle:
            self.assertEqual(handle.read(), SYNTHETIC_PAGE.encode("utf-8"))


class StoppedOutTests(OutputTestCase):
    def assert_unchanged_stop(self, path: str, reason: str) -> None:
        before_out = snapshot(path)
        before_parent = snapshot(self.parent)
        with self.assertRaises(Stop) as caught:
            check_out(path)
        self.assert_stop(caught.exception, reason)
        with self.assertRaises(Stop) as caught:
            write_site(path, {"index.html": SYNTHETIC_PAGE},
                       [(self.source, "synthetic-package.pkg")])
        self.assert_stop(caught.exception, reason)
        self.assertEqual(snapshot(path), before_out)
        self.assertEqual(snapshot(self.parent), before_parent)

    def test_unmarked_non_empty_out_stops_unchanged(self) -> None:
        os.makedirs(self.out)
        with open(os.path.join(self.out, "notes.txt"), "wb") as handle:
            handle.write(b"synthetic notes of somebody else")
        self.assert_unchanged_stop(
            self.out,
            f"{self.out} is not empty and was not written by the site "
            "generator. Choose another --out or empty it yourself")

    def test_mark_with_other_text_counts_as_unmarked(self) -> None:
        os.makedirs(self.out)
        with open(os.path.join(self.out, MARK_NAME), "wb") as handle:
            handle.write(b"synthetic other text\n")
        self.assert_unchanged_stop(
            self.out,
            f"{self.out} is not empty and was not written by the site "
            "generator. Choose another --out or empty it yourself")

    def test_file_instead_of_folder_stops_unchanged(self) -> None:
        with open(self.out, "wb") as handle:
            handle.write(b"synthetic file where the site should go")
        self.assert_unchanged_stop(
            self.out,
            f"{self.out} exists and is not a folder. Choose another --out")

    def test_out_symbolic_link_stops_and_changes_nothing(self) -> None:
        target = os.path.join(self.tmp, "link-target")
        # A marked target would be replaceable if the link were followed.
        make_marked(target, {"index.html": b"synthetic target page"})
        os.symlink(target, self.out)
        before_target = snapshot(target)
        self.assert_unchanged_stop(
            self.out,
            f"{self.out} is a symbolic link. Choose another --out")
        self.assertEqual(os.readlink(self.out), target)
        self.assertEqual(snapshot(target), before_target)


class PartialAndSwapTests(OutputTestCase):
    def setUp(self) -> None:
        super().setUp()
        make_marked(self.out, {"index.html": b"synthetic earlier index"})

    def test_partial_folder_symbolic_link_stops_and_changes_nothing(
            self) -> None:
        target = os.path.join(self.tmp, "partial-target")
        os.makedirs(target)
        with open(os.path.join(target, "keep.txt"), "wb") as handle:
            handle.write(b"synthetic file at the link target")
        link = os.path.join(self.parent, ".site.partial-synthetic")

        def fake_mkdtemp(prefix: str = "", dir: str = "") -> str:
            self.assertEqual(prefix, ".site.partial-")
            self.assertEqual(dir, self.parent)
            os.symlink(target, link)
            return link

        before_out = snapshot(self.out)
        before_target = snapshot(target)
        with mock.patch.object(output.tempfile, "mkdtemp", fake_mkdtemp):
            with self.assertRaises(Stop) as caught:
                self.write()
        self.assert_stop(caught.exception,
                         f"{link} is a symbolic link. Choose another --out")
        self.assertEqual(os.readlink(link), target)
        self.assertEqual(snapshot(target), before_target)
        self.assertEqual(snapshot(self.out), before_out)
        self.assertEqual(sorted(os.listdir(self.parent)),
                         [".site.partial-synthetic", "site"])

    def test_second_rename_failing_leaves_out_as_before(self) -> None:
        real_rename = os.rename
        calls = []

        def flaky_rename(src: str, dst: str) -> None:
            calls.append((src, dst))
            if len(calls) == 2:
                raise OSError(errno.EIO, "synthetic rename failure")
            real_rename(src, dst)

        before_out = snapshot(self.out)
        with mock.patch.object(output.os, "rename", flaky_rename):
            with self.assertRaises(Stop) as caught:
                self.write()
        self.assert_stop(caught.exception,
                         f"cannot write {self.out}: synthetic rename failure")
        self.assertEqual(calls[1][1], self.out)
        self.assertEqual(snapshot(self.out), before_out)
        self.assertEqual(os.listdir(self.parent), ["site"])


if __name__ == "__main__":
    unittest.main()
