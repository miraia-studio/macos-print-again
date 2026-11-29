from __future__ import annotations
# Fetch the driver source into the Cache and make the Source_Archive.
#
# The clone for a Recipe is <cache>/<id>, made with `git clone --no-checkout`.
# Nothing is ever checked out in the Cache. The only commands that change it
# are `git clone` and `git fetch`, and each runs only after the person says
# yes or `--yes` is given.
#
# This module takes a Recipe object and accepts any URL git accepts. The
# https:// rule for real recipes is checked in recipe.load.
#
# {src} is <work>/src/<id>-<commit>: the archive is unpacked into <work>/src/
# and every member sits under the prefix folder <id>-<commit>/.
import hashlib
import os
import posixpath
import tarfile
import unicodedata
from pathlib import Path, PurePosixPath
from typing import Dict, List, Optional, Set, Tuple

from resurrect.builder import errors
from resurrect.builder.errors import Stop
from resurrect.builder.ppd import gzip_bytes

FETCH = "fetch"
ARCHIVE = "archive"

# Clone and fetch go over the network and may be slow; they get the build
# step limit. Every other git command gets the normal limit.
NETWORK_TIMEOUT = errors.BUILD_STEP_TIMEOUT


def default_cache() -> Path:
    """The default Cache, looked up at call time so tests can patch home."""
    return Path.home() / "Library" / "Caches" / "resurrect-builder"


def _agreed(source: str, clone: Path, yes: bool) -> bool:
    if yes:
        print(f"Fetching {source} into {clone} (--yes was given).", flush=True)
        return True
    try:
        answer = input(f"Fetch {source} into {clone}? [y/N] ")
    except EOFError:
        print(flush=True)
        return False
    return answer.strip().lower() in ("y", "yes")


def _ask(source: str, clone: Path, yes: bool) -> None:
    if not _agreed(source, clone, yes):
        raise Stop(FETCH, "nothing was fetched")


def _has_commit(clone: Path, commit: str) -> bool:
    # rev-parse --verify --quiet exits 1 when the commit is not there, which
    # is an answer, not a stop. errors.run raises Stop for any non-zero
    # status, so that one case is caught here.
    try:
        errors.run(
            ["git", "-C", str(clone), "rev-parse", "--verify", "--quiet",
             f"{commit}^{{commit}}"],
            FETCH,
        )
    except Stop as exc:
        if exc.message.split("\n", 1)[0].endswith(" exited with status 1"):
            return False
        raise
    return True


def ensure_commit(recipe, cache: Optional[Path] = None, yes: bool = False) -> Path:
    """Make sure <cache>/<id> holds the pinned commit; return the clone path.

    Clones or fetches only after the question (or with ``yes``). Raises
    Stop at "fetch".
    """
    cache_dir = Path(cache) if cache is not None else default_cache()
    clone = cache_dir / recipe.id

    if clone.exists():
        result = errors.run(
            ["git", "-C", str(clone), "remote", "get-url", "origin"], FETCH
        )
        origin = result.stdout.decode("utf-8", "replace").strip()
        if origin != recipe.source:
            raise Stop(
                FETCH,
                f"the clone {clone} has origin {origin}, but the Recipe "
                f"source is {recipe.source}. Remove the clone yourself or "
                f"use another --cache",
            )
    else:
        _ask(recipe.source, clone, yes)
        cache_dir.mkdir(parents=True, exist_ok=True)
        errors.run(
            ["git", "clone", "--no-checkout", "--", recipe.source, str(clone)],
            FETCH, timeout=NETWORK_TIMEOUT,
        )
        # A fetch right after a clone brings nothing new, so a commit missing
        # from a fresh clone is a stop.
        if not _has_commit(clone, recipe.commit):
            raise Stop(FETCH, _missing(recipe.commit))
        return clone

    if _has_commit(clone, recipe.commit):
        return clone
    _ask(recipe.source, clone, yes)
    _fetch(clone, recipe.commit)
    return clone


def _fetch(clone: Path, commit: str) -> None:
    errors.run(
        ["git", "-C", str(clone), "fetch", "origin"],
        FETCH, timeout=NETWORK_TIMEOUT,
    )
    if not _has_commit(clone, commit):
        raise Stop(FETCH, _missing(commit))


def _missing(commit: str) -> str:
    return f"commit {commit} is not in the source after fetching"


def archive_name(recipe) -> str:
    return f"{recipe.id}-{recipe.commit}.tar.gz"


def make_archive(recipe, clone: Path, out_dir: Path) -> Tuple[Path, str]:
    """Write <out_dir>/<id>-<commit>.tar.gz from `git archive` of the pinned
    commit, gzipped with a fixed time. Returns the path and its SHA-256."""
    prefix = f"{recipe.id}-{recipe.commit}/"
    result = errors.run(
        ["git", "-C", str(clone), "archive", "--format=tar",
         f"--prefix={prefix}", recipe.commit],
        ARCHIVE,
    )
    if not result.stdout:
        raise Stop(ARCHIVE, f"git archive of {recipe.commit} gave no output")
    data = gzip_bytes(result.stdout)
    path = Path(out_dir) / archive_name(recipe)
    try:
        path.write_bytes(data)
    except OSError as exc:
        raise Stop(ARCHIVE, f"cannot write {path}: {exc.strerror or exc}") from exc
    return path, hashlib.sha256(data).hexdigest()


# Each name part may hold at most this many bytes (NAME_MAX on macOS).
NAME_MAX = 255
# Unassigned, private-use and surrogate code points. macOS refuses
# unassigned ones with "Illegal byte sequence"; when os.symlink fails that
# way, Python 3.9's tarfile copies the link target instead, and for a link
# to itself it recurses without end. Private-use ones are refused too, to
# be safe. Surrogates are what tarfile makes of bytes that are not UTF-8.
_BAD_CATEGORIES = ("Cn", "Co", "Cs")


def _bad_name(text: str) -> Optional[str]:
    """Why the file system may not take ``text`` as a path, or None."""
    for char in text:
        if char == "\0" or unicodedata.category(char) in _BAD_CATEGORIES:
            return f"U+{ord(char):04X}"
    try:
        parts = os.fsencode(text).split(b"/")
    except UnicodeError:
        return "a character that cannot be encoded"
    if any(len(part) > NAME_MAX for part in parts):
        return f"a part longer than {NAME_MAX} bytes"
    return None


def _points_to_itself(member: tarfile.TarInfo) -> bool:
    """A symbolic link resolved from its own folder, or a hard link from the
    archive root, that names the member itself."""
    if member.issym():
        folder = posixpath.dirname(member.name.rstrip("/"))
        target = posixpath.join(folder, member.linkname)
    elif member.islnk():
        target = member.linkname
    else:
        return False
    return posixpath.normpath(target) == posixpath.normpath(member.name)


def _unsafe(member: tarfile.TarInfo, top: str) -> Optional[str]:
    """Why a tar member must not be unpacked, or None when it is safe."""
    name = member.name
    bad = _bad_name(name)
    if bad is not None:
        return f"has a name the file system may not take ({bad})"
    if member.issym() or member.islnk():
        bad = _bad_name(member.linkname)
        if bad is not None:
            return f"is a link to a name the file system may not take ({bad})"
    path = PurePosixPath(name)
    if name.startswith("/") or path.is_absolute():
        return "is an absolute path"
    if ".." in path.parts:
        return "has a '..' part"
    if not path.parts or path.parts[0] != top:
        return f"is not under {top}/"
    if member.isdev() or member.isfifo():
        return "is a device or a fifo"
    if not (member.isfile() or member.isdir() or member.issym() or member.islnk()):
        return "is not a file, folder or link"
    if member.issym() or member.islnk():
        target = PurePosixPath(member.linkname)
        if member.linkname.startswith("/") or target.is_absolute():
            return f"is a link to the absolute path {member.linkname}"
        # A symbolic link is resolved from its own folder, a hard link from
        # the archive root.
        if member.islnk() and (not target.parts or target.parts[0] != top):
            return f"is a link to {member.linkname}, outside {top}/"
        base = list(path.parent.parts) if member.issym() else []
        depth = 0
        for part in base + list(target.parts):
            if part == "..":
                depth -= 1
            elif part not in ("", "."):
                depth += 1
            if depth < 1:
                return f"is a link to {member.linkname}, outside {top}/"
    return None


def _prefixes(name: str) -> List[str]:
    """The folders above ``name``, for "a/b/c": ["a", "a/b"]."""
    parts = name.split("/")
    return ["/".join(parts[:i]) for i in range(1, len(parts))]


def _through_link(start: List[str], linkname: str, links: Set[str]) -> Optional[str]:
    """The first link a link target passes through on its way, or None.

    The target is followed part by part from ``start`` without collapsing
    "..", because "l/.." leaves from where the link l points, not from
    the folder l sits in.
    """
    stack = list(start)
    parts = [p for p in linkname.split("/") if p not in ("", ".")]
    for index, part in enumerate(parts):
        if part == "..":
            if stack:
                stack.pop()
            continue
        stack.append(part)
        here = "/".join(stack)
        if here in links and index < len(parts) - 1:
            return here
    return None


def _unsafe_together(
    member: tarfile.TarInfo, seen: Dict[str, tarfile.TarInfo], links: Set[str],
    top: str,
) -> Optional[str]:
    """Why a member is unsafe next to the others, or None.

    ``seen`` holds the earlier members by normalised name, ``links`` the
    normalised names of every symbolic link in the archive. Each link
    stays inside on its own (see _unsafe), but a path that runs through a
    link can still end outside, and Python 3.9's tarfile writes through
    links and fails with KeyError or RecursionError on a hard link to a
    member that is not an earlier file.
    """
    raw_parts = member.name.rstrip("/").split("/")
    if "." in raw_parts or "" in raw_parts:
        # PurePosixPath drops these parts, so _unsafe does not see them.
        return "has a '.' or empty part"
    if _points_to_itself(member):
        return "is a link to itself"
    name = posixpath.normpath(member.name)
    if name == top and not member.isdir():
        return f"is {top} but not a folder"
    for folder in _prefixes(name):
        if folder in links:
            return f"runs through the link {folder}"
    earlier = seen.get(name)
    if earlier is not None and not (earlier.isdir() and member.isdir()):
        return "appears twice"
    if member.issym():
        folder = _through_link(name.split("/")[:-1], member.linkname, links)
        if folder is not None:
            return f"is a link that runs through the link {folder}"
    if member.islnk():
        folder = _through_link([], member.linkname, links)
        if folder is not None:
            return f"is a link that runs through the link {folder}"
        target = posixpath.normpath(member.linkname)
        found = seen.get(target)
        if found is None or not found.isfile():
            return f"is a hard link to {member.linkname}, which is not an earlier file"
    return None


def unpack(recipe, archive: Path, work: Path) -> Path:
    """Unpack the Source_Archive into <work>/src/ and return {src}, which is
    <work>/src/<id>-<commit>. Raises Stop at "archive" for an unsafe member."""
    top = f"{recipe.id}-{recipe.commit}"
    dest = Path(work) / "src"
    try:
        with tarfile.open(archive, mode="r:gz") as tar:
            members = tar.getmembers()
            # Names with "." or empty parts are stopped on their own; leaving
            # them out here gives that member's reason, not another's.
            links = {
                m.name.rstrip("/") for m in members
                if m.issym() and not set(m.name.rstrip("/").split("/")) & {".", ""}
            }
            seen: Dict[str, tarfile.TarInfo] = {}
            for member in members:
                reason = _unsafe(member, top)
                if reason is None:
                    reason = _unsafe_together(member, seen, links, top)
                seen[posixpath.normpath(member.name)] = member
                if reason is not None:
                    raise Stop(
                        ARCHIVE,
                        f"the member {member.name!r} of {Path(archive).name} {reason}",
                    )
            dest.mkdir(parents=True, exist_ok=False)
            if hasattr(tarfile, "data_filter"):
                # Newer Pythons check again with their own filter.
                tar.extractall(dest, members=members, filter="data")
            else:
                tar.extractall(dest, members=members)
    except (tarfile.TarError, OSError) as exc:
        raise Stop(ARCHIVE, f"cannot unpack {archive}: {exc}") from exc
    src = dest / top
    if not src.is_dir():
        raise Stop(ARCHIVE, f"{Path(archive).name} has no folder {top}/")
    return src


def check_licence(recipe, src: Path) -> None:
    """Stop when the licence file the Recipe names is not a file in {src}."""
    path = Path(src) / recipe.licence.file
    if not path.is_file():
        raise Stop(
            ARCHIVE,
            f"the licence file {recipe.licence.file} is not in the source",
        )
