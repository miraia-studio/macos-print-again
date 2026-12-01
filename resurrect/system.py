from __future__ import annotations

# The only module that starts external commands.
#
# Other modules call system.run(...) through the module attribute, so tests
# can replace it with unittest.mock.patch("resurrect.system.run", fake_run).

import subprocess
from dataclasses import dataclass
from typing import Optional, Sequence


@dataclass(frozen=True)
class CommandResult:
    args: tuple          # the argument list that was run
    returncode: int
    stdout: bytes
    stderr: bytes


class CommandError(Exception):
    """The command could not be started or did not finish in time."""


def run(args: Sequence[str], timeout: float, cwd: Optional[str] = None) -> CommandResult:
    """Run one external command without a shell and capture its output.

    A non-zero exit status is returned in the result, not raised.
    Raises CommandError when the program is not found or does not finish
    within ``timeout`` seconds.
    """
    arg_list = list(args)
    name = arg_list[0] if arg_list else ""
    try:
        completed = subprocess.run(
            arg_list, capture_output=True, timeout=timeout, check=False, cwd=cwd
        )
    except FileNotFoundError as exc:
        raise CommandError(f"{name} was not found") from exc
    except subprocess.TimeoutExpired as exc:
        raise CommandError(
            f"{name} did not finish within {timeout} seconds"
        ) from exc
    return CommandResult(
        args=tuple(arg_list),
        returncode=completed.returncode,
        stdout=completed.stdout,
        stderr=completed.stderr,
    )
