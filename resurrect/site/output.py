from __future__ import annotations
# Writing the site folder for the website generator.
#
# check_out() decides whether --out may be replaced. write_site() writes the
# whole site into a partial folder next to --out, checks --out again, and
# swaps the partial folder in with two renames. On any stop or exception
# before the swap is done, the partial folder is removed and --out stays as
# it was. See "Output folder" in the website design.
#
# Every problem raises Stop("output", ...) with the reason text of the
# design's "Error Handling". Nothing here runs an external command.
import os
import secrets
import shutil
import tempfile
from typing import Iterable, Mapping, Tuple, Union

from resurrect.builder.errors import Stop

STEP = "output"
MARK_NAME = ".resurrect-site"
MARK_TEXT = ("This folder was written by python3 -m resurrect.site. "
             "Each run replaces it.\n")


def _cannot_write(path: object, exc: OSError) -> Stop:
    return Stop(STEP, f"cannot write {path}: {exc.strerror or exc}")


def _is_marked(out: str) -> bool:
    mark = os.path.join(out, MARK_NAME)
    if os.path.islink(mark) or not os.path.isfile(mark):
        return False
    with open(mark, "rb") as handle:
        return handle.read() == MARK_TEXT.encode("utf-8")


def check_out(out: Union[str, os.PathLike]) -> None:
    """Stop unless ``out`` is missing, empty, or a marked site folder.

    The symbolic-link test comes first and does not follow the link.
    """
    shown = str(out)
    if os.path.islink(out):
        raise Stop(STEP, f"{shown} is a symbolic link. Choose another --out")
    if not os.path.lexists(out):
        return
    if not os.path.isdir(out):
        raise Stop(STEP, f"{shown} exists and is not a folder. "
                         "Choose another --out")
    try:
        if not os.listdir(out):
            return
        if _is_marked(os.fspath(out)):
            return
    except OSError as exc:
        raise _cannot_write(shown, exc) from exc
    raise Stop(STEP, f"{shown} is not empty and was not written by the site "
                     "generator. Choose another --out or empty it yourself")


def _check_name(name: str, seen: set) -> None:
    # File names come from our own code; a bad one is a programming error.
    if (not name or "/" in name or os.sep in name or name.startswith(".")
            or name in seen):
        raise ValueError(f"bad or repeated site file name: {name!r}")
    seen.add(name)


def _fill(partial: str, files: Mapping[str, Union[str, bytes]],
          copies: Iterable[Tuple[Union[str, os.PathLike], str]]) -> None:
    seen: set = set()
    for name, content in files.items():
        _check_name(name, seen)
        path = os.path.join(partial, name)
        try:
            if isinstance(content, bytes):
                with open(path, "wb") as handle:
                    handle.write(content)
            else:
                with open(path, "w", encoding="utf-8", newline="\n") as handle:
                    handle.write(content)
        except OSError as exc:
            raise _cannot_write(path, exc) from exc
    mark = os.path.join(partial, MARK_NAME)
    try:
        with open(mark, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(MARK_TEXT)
    except OSError as exc:
        raise _cannot_write(mark, exc) from exc
    for source, name in copies:
        _check_name(name, seen)
        path = os.path.join(partial, name)
        try:
            shutil.copyfile(source, path)
        except OSError as exc:
            raise _cannot_write(path, exc) from exc


def _old_name(parent: str, name: str) -> str:
    while True:
        old = os.path.join(parent, f".{name}.old-{secrets.token_hex(8)}")
        if not os.path.lexists(old):
            return old


def _swap(partial: str, out: str, shown: str) -> None:
    """Put ``partial`` at ``out``; on failure ``out`` is as before."""
    parent, name = os.path.split(out)
    old = None
    if os.path.lexists(out):
        old = _old_name(parent, name)
        try:
            os.rename(out, old)
        except OSError as exc:
            raise _cannot_write(shown, exc) from exc
    try:
        os.rename(partial, out)
    except OSError as exc:
        if old is not None:
            try:
                os.rename(old, out)
            except OSError:
                pass
        raise _cannot_write(shown, exc) from exc
    if old is not None:
        try:
            shutil.rmtree(old)
        except OSError as exc:
            # The new site is in place; only the old copy is left behind.
            raise _cannot_write(old, exc) from exc


def write_site(out: Union[str, os.PathLike],
               files: Mapping[str, Union[str, bytes]],
               copies: Iterable[Tuple[Union[str, os.PathLike], str]]) -> None:
    """Write the site into a partial folder and swap it in at ``out``.

    ``files`` maps a file name at the top of the site to its content: text
    is written as UTF-8 with the line ends it has (pages use "\\n"), bytes
    are written as they are. ``style.css``, ``search.js``, ``icon.svg``
    and ``icon.png`` (bytes) are among these files.
    ``copies`` lists (source path, file name) pairs; each source is copied
    byte for byte with shutil.copyfile. The mark is added by this function.
    A missing parent folder of ``out`` is created with os.makedirs.
    """
    shown = str(out)
    check_out(out)
    full = os.path.abspath(os.fspath(out))
    parent, name = os.path.split(full)
    try:
        os.makedirs(parent, exist_ok=True)
        partial = tempfile.mkdtemp(prefix=f".{name}.partial-", dir=parent)
    except OSError as exc:
        raise _cannot_write(parent, exc) from exc
    if os.path.islink(partial):
        # Change nothing at a link: it is not removed and not written to.
        raise Stop(STEP, f"{partial} is a symbolic link. Choose another --out")
    swapped = False
    try:
        _fill(partial, files, copies)
        check_out(out)
        _swap(partial, full, shown)
        swapped = True
    finally:
        if not swapped and not os.path.islink(partial) \
                and os.path.isdir(partial):
            shutil.rmtree(partial, ignore_errors=True)
