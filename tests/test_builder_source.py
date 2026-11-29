from __future__ import annotations
# Tests for resurrect/builder/source.py with a fake resurrect.system.run and a
# patched input(). No git, no network: every command is answered by the fake.
#
# The classes after MakeArchiveTest/UnpackTest/LicenceTest use real git with
# the synthetic repository (skipped without git) and a hypothesis property
# test for the unpack check.
import contextlib
import hashlib
import io
import shutil
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from hypothesis import given, settings
from hypothesis import strategies as st

from resurrect import system
from resurrect.builder import source
from resurrect.builder.errors import Stop
from tests.synthetic_git import REPOSITORY_NAME, make_repository, synthetic_recipe

SOURCE_URL = "https://synthetic.invalid/synthetic-driver.git"
OTHER_URL = "https://synthetic.invalid/another-driver.git"
COMMIT = "0123456789abcdef0123456789abcdef01234567"
TOP = f"synthetic-{COMMIT}"


def recipe(**overrides):
    return synthetic_recipe(SOURCE_URL, COMMIT, **overrides)


def result(args, returncode=0, stdout=b"", stderr=b""):
    return system.CommandResult(
        args=tuple(args), returncode=returncode, stdout=stdout, stderr=stderr
    )


class FakeGit:
    """Stands in for resurrect.system.run and records each argument list.

    ``origin`` is what `remote get-url origin` prints. ``has_commit`` is a
    list of answers for successive `rev-parse` calls (True: found, False:
    exit status 1).
    """

    def __init__(self, origin=SOURCE_URL, has_commit=(True,), archive=b""):
        self.origin = origin
        self.has_commit = list(has_commit)
        self.archive = archive
        self.calls = []

    def __call__(self, args, timeout):
        args = list(args)
        self.calls.append(args)
        if "get-url" in args:
            return result(args, stdout=(self.origin + "\n").encode())
        if "rev-parse" in args:
            found = self.has_commit.pop(0)
            return result(args, returncode=0 if found else 1)
        if "archive" in args:
            return result(args, stdout=self.archive)
        return result(args)

    def commands(self):
        """The git subcommand of each call, for example ["clone", "rev-parse"]."""
        names = []
        for args in self.calls:
            rest = args[3:] if args[1] == "-C" else args[1:]
            names.append(rest[0])
        return names


def ensure(fake, cache, answer=None, yes=False, the_recipe=None):
    """Run ensure_commit with the fake and a patched input.

    ``answer`` is the text input() returns, or an exception it raises.
    Returns (clone path or Stop, stdout, the input mock).
    """
    if isinstance(answer, BaseException) or (
        isinstance(answer, type) and issubclass(answer, BaseException)
    ):
        ask = mock.Mock(side_effect=answer)
    else:
        ask = mock.Mock(return_value=answer)
    out = io.StringIO()
    with mock.patch("resurrect.system.run", fake), \
            mock.patch("builtins.input", ask), \
            contextlib.redirect_stdout(out):
        try:
            outcome = source.ensure_commit(the_recipe or recipe(), cache=cache, yes=yes)
        except Stop as stop:
            outcome = stop
    return outcome, out.getvalue(), ask


class TempCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="synthetic-source-test-")
        self.tmp = Path(self._tmp.name)
        self.cache = self.tmp / "cache"
        self.clone = self.cache / "synthetic"

    def tearDown(self):
        self._tmp.cleanup()

    def question(self):
        return f"Fetch {SOURCE_URL} into {self.clone}? [y/N] "


class FreshCloneTest(TempCase):
    def test_exact_question(self):
        fake = FakeGit()
        _, _, ask = ensure(fake, self.cache, answer="y")
        ask.assert_called_once_with(self.question())

    def test_yes_answers_clone(self):
        for answer in ("y", "YES", " yes ", "Y", "Yes\n"):
            with self.subTest(answer=answer):
                fake = FakeGit()
                outcome, printed, _ = ensure(fake, self.cache, answer=answer)
                self.assertEqual(outcome, self.clone)
                self.assertEqual(fake.calls[0], [
                    "git", "clone", "--no-checkout", "--", SOURCE_URL, str(self.clone)
                ])
                self.assertEqual(fake.commands(), ["clone", "rev-parse"])
                self.assertEqual(fake.calls[1], [
                    "git", "-C", str(self.clone), "rev-parse", "--verify",
                    "--quiet", f"{COMMIT}^{{commit}}",
                ])
                self.assertEqual(printed, (
                    f"$ git clone --no-checkout -- {SOURCE_URL} {self.clone}\n"
                    f"$ git -C {self.clone} rev-parse --verify --quiet "
                    f"'{COMMIT}^{{commit}}'\n"
                ))

    def test_other_answers_fetch_nothing(self):
        for answer in ("n", "", "  ", "no", "yy", "ja", EOFError()):
            with self.subTest(answer=repr(answer)):
                fake = FakeGit()
                outcome, _, _ = ensure(fake, self.cache, answer=answer)
                self.assertIsInstance(outcome, Stop)
                self.assertEqual(outcome.step, "fetch")
                self.assertEqual(outcome.message, "nothing was fetched")
                self.assertEqual(fake.calls, [])
                self.assertFalse(self.cache.exists())

    def test_end_of_input_ends_the_question_line(self):
        _, printed, _ = ensure(FakeGit(), self.cache, answer=EOFError())
        self.assertEqual(printed, "\n")

    def test_yes_option_prints_line_and_does_not_ask(self):
        fake = FakeGit()
        outcome, printed, ask = ensure(fake, self.cache, yes=True)
        self.assertEqual(outcome, self.clone)
        ask.assert_not_called()
        self.assertTrue(printed.startswith(
            f"Fetching {SOURCE_URL} into {self.clone} (--yes was given).\n"
        ))
        self.assertEqual(fake.commands(), ["clone", "rev-parse"])

    def test_commit_missing_from_fresh_clone(self):
        fake = FakeGit(has_commit=[False])
        outcome, _, _ = ensure(fake, self.cache, answer="y")
        self.assertIsInstance(outcome, Stop)
        self.assertEqual(outcome.step, "fetch")
        self.assertEqual(
            outcome.message, f"commit {COMMIT} is not in the source after fetching"
        )
        self.assertEqual(fake.commands(), ["clone", "rev-parse"])


class ExistingCloneTest(TempCase):
    def setUp(self):
        super().setUp()
        self.clone.mkdir(parents=True)

    def test_origin_mismatch_names_both_urls_and_runs_nothing_more(self):
        fake = FakeGit(origin=OTHER_URL)
        outcome, _, ask = ensure(fake, self.cache, answer="y")
        self.assertIsInstance(outcome, Stop)
        self.assertEqual(outcome.step, "fetch")
        self.assertEqual(outcome.message, (
            f"the clone {self.clone} has origin {OTHER_URL}, but the Recipe "
            f"source is {SOURCE_URL}. Remove the clone yourself or use "
            "another --cache"
        ))
        self.assertEqual(fake.calls, [
            ["git", "-C", str(self.clone), "remote", "get-url", "origin"]
        ])
        ask.assert_not_called()

    def test_commit_present_asks_nothing(self):
        fake = FakeGit()
        outcome, _, ask = ensure(fake, self.cache, answer="n")
        self.assertEqual(outcome, self.clone)
        self.assertEqual(fake.commands(), ["remote", "rev-parse"])
        ask.assert_not_called()

    def test_commit_missing_asks_then_fetches_and_checks_again(self):
        fake = FakeGit(has_commit=[False, True])
        outcome, _, ask = ensure(fake, self.cache, answer="y")
        self.assertEqual(outcome, self.clone)
        ask.assert_called_once_with(self.question())
        self.assertEqual(fake.commands(), ["remote", "rev-parse", "fetch", "rev-parse"])
        self.assertEqual(fake.calls[2], ["git", "-C", str(self.clone), "fetch", "origin"])

    def test_commit_missing_and_declined_fetches_nothing(self):
        fake = FakeGit(has_commit=[False])
        outcome, _, _ = ensure(fake, self.cache, answer="")
        self.assertIsInstance(outcome, Stop)
        self.assertEqual(outcome.message, "nothing was fetched")
        self.assertEqual(fake.commands(), ["remote", "rev-parse"])

    def test_commit_still_missing_after_fetch(self):
        fake = FakeGit(has_commit=[False, False])
        outcome, _, _ = ensure(fake, self.cache, answer="yes")
        self.assertIsInstance(outcome, Stop)
        self.assertEqual(outcome.step, "fetch")
        self.assertEqual(
            outcome.message, f"commit {COMMIT} is not in the source after fetching"
        )
        self.assertEqual(fake.commands(), ["remote", "rev-parse", "fetch", "rev-parse"])

    def test_other_rev_parse_failure_is_a_stop(self):
        def fake(args, timeout):
            if "rev-parse" in args:
                return result(args, returncode=128, stderr=b"fatal: not a git repository\n")
            return result(args, stdout=(SOURCE_URL + "\n").encode())
        outcome, _, _ = ensure(fake, self.cache, answer="y")
        self.assertIsInstance(outcome, Stop)
        self.assertEqual(outcome.step, "fetch")
        self.assertEqual(outcome.message, (
            f"git -C {self.clone} rev-parse --verify --quiet '{COMMIT}^{{commit}}' "
            "exited with status 128\n"
            "Last lines of its error output:\n"
            "fatal: not a git repository"
        ))


class DefaultCacheTest(unittest.TestCase):
    def test_default_cache_under_home_at_call_time(self):
        with mock.patch("pathlib.Path.home", return_value=Path("/synthetic-home")):
            self.assertEqual(
                source.default_cache(),
                Path("/synthetic-home/Library/Caches/resurrect-builder"),
            )


class MakeArchiveTest(TempCase):
    def test_git_archive_arguments_and_name(self):
        fake = FakeGit(archive=b"synthetic tar bytes")
        with mock.patch("resurrect.system.run", fake), \
                contextlib.redirect_stdout(io.StringIO()):
            path, digest = source.make_archive(recipe(), self.clone, self.tmp)
        self.assertEqual(fake.calls, [[
            "git", "-C", str(self.clone), "archive", "--format=tar",
            f"--prefix={TOP}/", COMMIT,
        ]])
        self.assertEqual(path, self.tmp / f"{TOP}.tar.gz")
        self.assertEqual(len(digest), 64)

    def test_empty_git_archive_output(self):
        fake = FakeGit(archive=b"")
        with mock.patch("resurrect.system.run", fake), \
                contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(Stop) as caught:
                source.make_archive(recipe(), self.clone, self.tmp)
        self.assertEqual(caught.exception.step, "archive")
        self.assertEqual(caught.exception.message, f"git archive of {COMMIT} gave no output")


def member(name, kind=tarfile.REGTYPE, linkname="", data=b""):
    info = tarfile.TarInfo(name)
    info.type = kind
    info.linkname = linkname
    info.size = len(data) if kind == tarfile.REGTYPE else 0
    # Folders need the execute bit, as git archive writes them.
    info.mode = 0o755 if kind == tarfile.DIRTYPE else 0o644
    return info, data


class UnpackTest(TempCase):
    def setUp(self):
        super().setUp()
        self.work = self.tmp / "work"
        self.work.mkdir()

    def write_archive(self, members):
        path = self.tmp / f"{TOP}.tar.gz"
        with tarfile.open(path, mode="w:gz") as tar:
            for info, data in members:
                tar.addfile(info, io.BytesIO(data) if info.isfile() else None)
        return path

    def safe_members(self):
        return [
            member(f"{TOP}/", tarfile.DIRTYPE),
            member(f"{TOP}/COPYING-synthetic", data=b"synthetic licence\n"),
            member(f"{TOP}/sub/", tarfile.DIRTYPE),
            member(f"{TOP}/sub/link", tarfile.SYMTYPE, linkname="../COPYING-synthetic"),
            member(f"{TOP}/hard", tarfile.LNKTYPE, linkname=f"{TOP}/COPYING-synthetic"),
        ]

    def test_safe_archive_unpacks(self):
        archive = self.write_archive(self.safe_members())
        src = source.unpack(recipe(), archive, self.work)
        self.assertEqual(src, self.work / "src" / TOP)
        self.assertEqual((src / "COPYING-synthetic").read_bytes(), b"synthetic licence\n")
        self.assertEqual((src / "sub" / "link").read_bytes(), b"synthetic licence\n")

    def test_unsafe_members(self):
        cases = [
            (member("/etc/synthetic", data=b"x"), "is an absolute path"),
            (member(f"{TOP}/../synthetic", data=b"x"), "has a '..' part"),
            (member("elsewhere/synthetic", data=b"x"), f"is not under {TOP}/"),
            (member(f"{TOP}/abs-link", tarfile.SYMTYPE, linkname="/etc/passwd"),
             "is a link to the absolute path /etc/passwd"),
            (member(f"{TOP}/sub/up-link", tarfile.SYMTYPE, linkname="../../outside"),
             f"is a link to ../../outside, outside {TOP}/"),
            (member(f"{TOP}/top-link", tarfile.SYMTYPE, linkname=".."),
             f"is a link to .., outside {TOP}/"),
            (member(f"{TOP}/hard", tarfile.LNKTYPE, linkname="elsewhere/file"),
             f"is a link to elsewhere/file, outside {TOP}/"),
            (member(f"{TOP}/hard-up", tarfile.LNKTYPE, linkname=f"{TOP}/../x"),
             f"is a link to {TOP}/../x, outside {TOP}/"),
            (member(f"{TOP}/device", tarfile.CHRTYPE), "is a device or a fifo"),
            (member(f"{TOP}/block", tarfile.BLKTYPE), "is a device or a fifo"),
            (member(f"{TOP}/fifo", tarfile.FIFOTYPE), "is a device or a fifo"),
            # Found by the property test: tarfile raised KeyError.
            (member(f"{TOP}/hard-missing", tarfile.LNKTYPE, linkname=f"{TOP}/missing"),
             f"is a hard link to {TOP}/missing, which is not an earlier file"),
            (member(f"{TOP}/hard-self", tarfile.LNKTYPE, linkname=f"{TOP}/hard-self"),
             "is a link to itself"),
            # Found by the property test: os.symlink failed with "Illegal
            # byte sequence", then tarfile raised RecursionError.
            (member(f"{TOP}/I\U00064947", tarfile.SYMTYPE, linkname="I\U00064947"),
             "has a name the file system may not take (U+64947)"),
            (member(f"{TOP}/ok", tarfile.SYMTYPE, linkname="I\u0378"),
             "is a link to a name the file system may not take (U+0378)"),
            (member(f"{TOP}/I\ue000", data=b"x"),
             "has a name the file system may not take (U+E000)"),
            (member(f"{TOP}/" + "a" * 256, data=b"x"),
             "has a name the file system may not take (a part longer than 255 bytes)"),
            (member(f"{TOP}/sym-self", tarfile.SYMTYPE, linkname="sym-self"),
             "is a link to itself"),
            (member(f"{TOP}/sub/sym-self", tarfile.SYMTYPE, linkname="../sub/./sym-self"),
             "is a link to itself"),
            (member(f"{TOP}/hard-dir", tarfile.LNKTYPE, linkname=f"{TOP}"),
             f"is a hard link to {TOP}, which is not an earlier file"),
            (member(f"{TOP}/COPYING-synthetic", data=b"again"), "appears twice"),
            # Found by the property test: tarfile raised RecursionError.
            (member(f"{TOP}/.", tarfile.SYMTYPE, linkname="."),
             "has a '.' or empty part"),
            (member(f"{TOP}//x", data=b"x"), "has a '.' or empty part"),
        ]
        for bad, reason in cases:
            name = bad[0].name
            with self.subTest(member=name, kind=bad[0].type):
                archive = self.write_archive(self.safe_members()[:2] + [bad])
                with self.assertRaises(Stop) as caught:
                    source.unpack(recipe(), archive, self.work)
                self.assertEqual(caught.exception.step, "archive")
                self.assertEqual(
                    caught.exception.message,
                    f"the member {name!r} of {archive.name} {reason}",
                )
                self.assertFalse((self.work / "src").exists())

    def test_path_through_a_link_cannot_write_outside(self):
        # Each link stays inside on its own, but TOP/m resolves to <work>,
        # so before the fix tarfile wrote <work>/synthetic-escaped.
        folders = [
            member(f"{TOP}/", tarfile.DIRTYPE),
            member(f"{TOP}/d/", tarfile.DIRTYPE),
            member(f"{TOP}/d/e/", tarfile.DIRTYPE),
            member(f"{TOP}/d/e/l", tarfile.SYMTYPE, linkname="../.."),
        ]
        escape = member(f"{TOP}/m", tarfile.SYMTYPE, linkname="d/e/l/../..")
        plain = member(f"{TOP}/m", tarfile.SYMTYPE, linkname="d")
        cases = [
            ([escape, member(f"{TOP}/m/synthetic-escaped", data=b"x")],
             f"'{TOP}/m'", f"is a link that runs through the link {TOP}/d/e/l"),
            ([plain, member(f"{TOP}/m/synthetic-escaped", data=b"x")],
             f"'{TOP}/m/synthetic-escaped'", f"runs through the link {TOP}/m"),
            ([plain, member(f"{TOP}/m", data=b"x")], f"'{TOP}/m'", "appears twice"),
        ]
        for extra, name, reason in cases:
            with self.subTest(reason=reason):
                archive = self.write_archive(folders + extra)
                with self.assertRaises(Stop) as caught:
                    source.unpack(recipe(), archive, self.work)
                self.assertEqual(
                    caught.exception.message,
                    f"the member {name} of {archive.name} {reason}",
                )
                self.assertEqual(sorted(p.name for p in self.work.iterdir()), [])

    def test_archive_without_top_folder(self):
        archive = self.write_archive([])
        with self.assertRaises(Stop) as caught:
            source.unpack(recipe(), archive, self.work)
        self.assertEqual(caught.exception.step, "archive")
        self.assertEqual(caught.exception.message, f"{archive.name} has no folder {TOP}/")

    def test_not_a_tar_file(self):
        archive = self.tmp / f"{TOP}.tar.gz"
        archive.write_bytes(b"synthetic, not a tar file")
        with self.assertRaises(Stop) as caught:
            source.unpack(recipe(), archive, self.work)
        self.assertEqual(caught.exception.step, "archive")
        self.assertTrue(
            caught.exception.message.startswith(f"cannot unpack {archive}: "),
            caught.exception.message,
        )


class LicenceTest(TempCase):
    def test_missing_licence_file(self):
        src = self.tmp / TOP
        src.mkdir()
        with self.assertRaises(Stop) as caught:
            source.check_licence(recipe(), src)
        self.assertEqual(caught.exception.step, "archive")
        self.assertEqual(
            caught.exception.message,
            "the licence file COPYING-synthetic is not in the source",
        )

    def test_licence_folder_is_not_a_file(self):
        src = self.tmp / TOP
        (src / "COPYING-synthetic").mkdir(parents=True)
        with self.assertRaises(Stop):
            source.check_licence(recipe(), src)

    def test_licence_file_present(self):
        src = self.tmp / TOP
        src.mkdir()
        (src / "COPYING-synthetic").write_text("synthetic licence\n")
        source.check_licence(recipe(), src)


# Tests with real git and the synthetic repository from tests/synthetic_git.py.
# Everything happens in temporary folders; the source is a file:// URL.

GIT_MISSING = shutil.which("git") is None


def git_output(*args):
    command = ["git", *args]
    done = system.run(command, timeout=60)
    if done.returncode != 0:
        raise AssertionError(f"{command} exited with status {done.returncode}")
    return done.stdout


class RecordingRun:
    """Calls the real system.run and records each argument list."""

    def __init__(self):
        self.real = system.run
        self.calls = []

    def __call__(self, args, timeout):
        self.calls.append(list(args))
        return self.real(args, timeout=timeout)


def quiet(function, *args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()):
        return function(*args, **kwargs)


@unittest.skipIf(GIT_MISSING, "git is not installed")
class RealGitTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="synthetic-source-git-")
        self.tmp = Path(self._tmp.name)
        self.url, self.commit = make_repository(self.tmp)
        self.repo = self.tmp / REPOSITORY_NAME
        self.recipe = synthetic_recipe(self.url, self.commit)
        self.cache = self.tmp / "cache"
        self.out = self.tmp / "out"
        self.out.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def test_clone_has_no_checkout(self):
        clone = quiet(source.ensure_commit, self.recipe, cache=self.cache, yes=True)
        self.assertEqual(clone, self.cache / "synthetic")
        self.assertEqual(sorted(p.name for p in clone.iterdir()), [".git"])
        # A second run finds the commit and changes nothing.
        self.assertEqual(
            quiet(source.ensure_commit, self.recipe, cache=self.cache), clone
        )
        self.assertEqual(sorted(p.name for p in clone.iterdir()), [".git"])

    def test_archive_twice_gives_same_bytes(self):
        clone = quiet(source.ensure_commit, self.recipe, cache=self.cache, yes=True)
        first, first_sha = quiet(source.make_archive, self.recipe, clone, self.out)
        first_bytes = first.read_bytes()
        other = self.tmp / "out-again"
        other.mkdir()
        second, second_sha = quiet(source.make_archive, self.recipe, clone, other)
        self.assertEqual(first.name, f"synthetic-{self.commit}.tar.gz")
        self.assertEqual(second.read_bytes(), first_bytes)
        self.assertEqual(first_sha, second_sha)
        self.assertEqual(first_sha, hashlib.sha256(first_bytes).hexdigest())

    def test_unpacked_tree_equals_commit(self):
        clone = quiet(source.ensure_commit, self.recipe, cache=self.cache, yes=True)
        archive, _ = quiet(source.make_archive, self.recipe, clone, self.out)
        work = self.tmp / "work"
        work.mkdir()
        src = source.unpack(self.recipe, archive, work)
        self.assertEqual(src, work / "src" / f"synthetic-{self.commit}")
        source.check_licence(self.recipe, src)

        names = git_output(
            "-C", str(self.repo), "ls-tree", "-r", "--name-only", "-z", self.commit
        ).decode("utf-8").split("\0")
        names = sorted(n for n in names if n)
        unpacked = sorted(
            p.relative_to(src).as_posix() for p in src.rglob("*") if not p.is_dir()
        )
        self.assertEqual(unpacked, names)
        for name in names:
            with self.subTest(path=name):
                expected = git_output(
                    "-C", str(self.repo), "show", f"{self.commit}:{name}"
                )
                self.assertEqual((src / name).read_bytes(), expected)

    def test_origin_mismatch_leaves_origin_unchanged(self):
        clone = self.cache / "synthetic"
        self.cache.mkdir()
        git_output("clone", "--quiet", "--no-checkout", "--", self.url, str(clone))
        before = git_output("-C", str(clone), "remote", "get-url", "origin")
        other_url = (self.tmp / "another-synthetic-repository").as_uri()
        recording = RecordingRun()
        with mock.patch("resurrect.system.run", recording), \
                mock.patch("builtins.input", mock.Mock(return_value="y")) as ask:
            with self.assertRaises(Stop) as caught:
                quiet(source.ensure_commit,
                      synthetic_recipe(other_url, self.commit), cache=self.cache)
        self.assertEqual(caught.exception.step, "fetch")
        self.assertIn(self.url, caught.exception.message)
        self.assertIn(other_url, caught.exception.message)
        self.assertEqual(recording.calls, [
            ["git", "-C", str(clone), "remote", "get-url", "origin"]
        ])
        ask.assert_not_called()
        self.assertEqual(
            git_output("-C", str(clone), "remote", "get-url", "origin"), before
        )

    def test_default_cache_leaves_earlier_cache_alone(self):
        home = self.tmp / "home"
        earlier = home / "Library" / "Caches" / "resurrect"
        (earlier / "brlaser").mkdir(parents=True)
        (earlier / "synthetic-earlier-work.txt").write_bytes(b"synthetic earlier work\n")
        (earlier / "brlaser" / "synthetic-file").write_bytes(b"synthetic\n")
        before = snapshot(earlier)

        recording = RecordingRun()
        with mock.patch("pathlib.Path.home", return_value=home), \
                mock.patch("resurrect.system.run", recording):
            clone = quiet(source.ensure_commit, self.recipe, cache=None, yes=True)
            quiet(source.make_archive, self.recipe, clone, self.out)

        self.assertEqual(
            clone, home / "Library" / "Caches" / "resurrect-builder" / "synthetic"
        )
        self.assertTrue((clone / ".git").is_dir())
        self.assertEqual(snapshot(earlier), before)
        self.assertTrue(recording.calls)
        for args in recording.calls:
            for arg in args:
                # Compared by path parts: resurrect-builder starts with the
                # same letters as resurrect.
                self.assertNotEqual(arg.rstrip("/"), str(earlier), args)
                self.assertFalse(arg.startswith(str(earlier) + "/"), args)


def snapshot(folder):
    """Every path under ``folder`` with its kind, mode, mtime and content."""
    entries = {}
    for path in [folder, *folder.rglob("*")]:
        info = path.lstat()
        content = path.read_bytes() if path.is_file() else None
        entries[path.relative_to(folder).as_posix()] = (
            info.st_mode, info.st_mtime_ns, content
        )
    return entries


# Property test: random tar members for the unpack check.

PROPERTY_TOP = TOP
# Most parts are plain, so whole archives often pass the check and get
# unpacked; odd parts (.., ., empty, any characters) still come up.
PLAIN_SEGMENT = st.sampled_from(["a", "b", "c", "x y", "\u00e9"])
ODD_SEGMENT = st.one_of(
    st.sampled_from(["..", ".", "", "\\", "-", PROPERTY_TOP]),
    st.text(
        alphabet=st.characters(blacklist_categories=("Cs",), blacklist_characters="/\0"),
        min_size=1, max_size=8,
    ),
)
SEGMENTS = st.one_of(PLAIN_SEGMENT, PLAIN_SEGMENT, PLAIN_SEGMENT, PLAIN_SEGMENT, ODD_SEGMENT)
ROOTS = st.one_of(
    st.just(PROPERTY_TOP), st.just(PROPERTY_TOP), st.just(PROPERTY_TOP),
    st.sampled_from(["", "/", "elsewhere", ".", ".."]),
)


@st.composite
def member_name(draw):
    root = draw(ROOTS)
    parts = draw(st.lists(SEGMENTS, max_size=5))
    name = "/".join([root, *parts]) if root != "/" else "/" + "/".join(parts)
    if draw(st.integers(0, 4)) == 0:
        name += "/"
    return name


@st.composite
def link_target(draw):
    lead = draw(st.sampled_from(["", "", "../", "/", PROPERTY_TOP + "/", PROPERTY_TOP + "/"]))
    parts = draw(st.lists(SEGMENTS, min_size=1, max_size=4))
    return lead + "/".join(parts)


MEMBER = st.tuples(
    st.sampled_from([tarfile.REGTYPE, tarfile.DIRTYPE, tarfile.SYMTYPE, tarfile.LNKTYPE]),
    member_name(),
    link_target(),
)


def outside_src(tmp, src_root):
    """Every path under ``tmp`` that is not under ``src_root``."""
    found = set()
    for path in [*tmp.rglob("*")]:
        if path == src_root or src_root in path.parents:
            continue
        found.add(path.relative_to(tmp).as_posix())
    return found


class UnpackPropertyTest(unittest.TestCase):
    """**Validates: Requirements 2.8, 2.9**"""

    @settings(max_examples=300, deadline=None)
    @given(
        with_top=st.booleans(),
        members=st.lists(MEMBER, max_size=6),
    )
    def test_unpack_stays_inside_src_or_stops(self, with_top, members):
        with tempfile.TemporaryDirectory(prefix="synthetic-unpack-") as name:
            tmp = Path(name)
            work = tmp / "work"
            work.mkdir()
            archive = tmp / f"{PROPERTY_TOP}.tar.gz"
            with tarfile.open(archive, mode="w:gz") as tar:
                if with_top:
                    info, _ = member(f"{PROPERTY_TOP}/", tarfile.DIRTYPE)
                    tar.addfile(info)
                for kind, member_path, target in members:
                    data = b"synthetic\n" if kind == tarfile.REGTYPE else b""
                    info, data = member(member_path, kind, linkname=target, data=data)
                    tar.addfile(info, io.BytesIO(data) if info.isfile() else None)
            before = outside_src(tmp, work / "src")

            try:
                src = source.unpack(recipe(), archive, work)
            except Stop as stop:
                self.assertEqual(stop.step, "archive")
            else:
                self.assertEqual(src, work / "src" / PROPERTY_TOP)
                for path in (work / "src").rglob("*"):
                    self.assertTrue(
                        path == src or src in path.parents, str(path)
                    )
            self.assertEqual(outside_src(tmp, work / "src"), before)


if __name__ == "__main__":
    unittest.main()
