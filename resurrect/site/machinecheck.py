"""The check before publishing: no name of this Mac in the published files.

python3 -m resurrect.site.machinecheck <path> [<path> ...]

Each path is a file or a folder (read recursively). The computer name, the
LocalHostName and the user name are read at run time with
`scutil --get ComputerName`, `scutil --get LocalHostName` and `id -un`, so
no such value is written in this file. A finding names the file, the line
and the kind, never the value.

Files that are not UTF-8 text (the package, the source archive, PNG images)
are listed as not read; the builder checks the package itself.

Exit status: 0 when nothing is found, 1 when something is found or a name
cannot be read, 2 for invalid arguments.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Iterable, List, Optional, Pattern, Sequence, Tuple

from resurrect import system

PROG = "python3 -m resurrect.site.machinecheck"
TIMEOUT = 30

NAME_COMMANDS = (
    ("computer name", ["scutil", "--get", "ComputerName"]),
    ("LocalHostName", ["scutil", "--get", "LocalHostName"]),
    ("user name", ["id", "-un"]),
)

PATTERNS: List[Tuple[str, Pattern[str]]] = [
    ("home path", re.compile(r"/Users/")),
    ("private IPv4 address", re.compile(
        r"(?<![0-9.])(?:10(?:\.\d{1,3}){3}|192\.168(?:\.\d{1,3}){2}"
        r"|172\.(?:1[6-9]|2\d|3[01])(?:\.\d{1,3}){2})(?![0-9])")),
    ("printer Bonjour name", re.compile(r"(?<![A-Za-z0-9])BRN[0-9A-Fa-f]{6,}")),
]

FOUND = "{path}:{line}: {kind}"
NOT_READ = "Not read (not UTF-8 text): {path}"
CLEAN = "No machine names found in {count} files."
STOPPED = "Found {count}. Do not publish until they are removed."
NAME_FAILED = "Cannot read the {kind}: {command} failed. Do not publish."


class NameError_(Exception):
    """A name of this Mac could not be read."""


def machine_names() -> List[Tuple[str, str]]:
    """(kind, value) for each name of this Mac, read now."""
    names = []
    for kind, args in NAME_COMMANDS:
        command = " ".join(args)
        try:
            result = system.run(args, timeout=TIMEOUT)
        except system.CommandError as exc:
            raise NameError_(NAME_FAILED.format(kind=kind, command=command)) from exc
        value = result.stdout.decode("utf-8", errors="replace").strip()
        if result.returncode != 0 or not value:
            raise NameError_(NAME_FAILED.format(kind=kind, command=command))
        names.append((kind, value))
    return names


def name_pattern(value: str) -> Pattern[str]:
    """The value as a literal, any letter case, not inside a longer word."""
    return re.compile(r"(?<![A-Za-z0-9])" + re.escape(value) + r"(?![A-Za-z0-9])",
                      re.IGNORECASE)


def find_in_text(text: str, names: Sequence[Tuple[str, str]]) -> List[Tuple[int, str]]:
    """(line number, kind) for every finding, in line order, one per kind
    and line."""
    patterns = [(kind, name_pattern(value)) for kind, value in names] + PATTERNS
    found = []
    for number, line in enumerate(text.splitlines(), start=1):
        for kind, pattern in patterns:
            if pattern.search(line):
                found.append((number, kind))
    return found


def files_under(paths: Iterable[Path]) -> List[Path]:
    result = []
    for path in paths:
        if path.is_dir():
            result.extend(sorted(p for p in path.rglob("*") if p.is_file()))
        else:
            result.append(path)
    return result


def check(paths: Sequence[Path], names: Sequence[Tuple[str, str]],
          out=None) -> int:
    """Print findings and return their count."""
    out = out if out is not None else sys.stdout
    count = 0
    files = files_under(paths)
    for path in files:
        try:
            text = path.read_bytes().decode("utf-8")
        except UnicodeDecodeError:
            print(NOT_READ.format(path=path), file=out)
            continue
        for line, kind in find_in_text(text, names):
            print(FOUND.format(path=path, line=line, kind=kind), file=out)
            count += 1
    if count:
        print(STOPPED.format(count=count), file=out)
    else:
        print(CLEAN.format(count=len(files)), file=out)
    return count


def _existing(value: str) -> Path:
    path = Path(value)
    if not path.exists():
        raise argparse.ArgumentTypeError(f"{value} does not exist")
    return path


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog=PROG,
        description="Stop publishing when a published file holds a name of this Mac.")
    parser.add_argument("paths", nargs="+", type=_existing, metavar="path")
    options = parser.parse_args(argv)
    try:
        names = machine_names()
    except NameError_ as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 1 if check(options.paths, names) else 0


if __name__ == "__main__":
    sys.exit(main())
