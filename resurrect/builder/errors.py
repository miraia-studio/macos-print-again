from __future__ import annotations

# The builder's stop exception and its only way to run external commands.
#
# run() calls resurrect.system.run through the module attribute, so tests can
# replace it with unittest.mock.patch("resurrect.system.run", fake_run).

import shlex
from typing import Sequence

from resurrect import system

# Build steps may take long; every other command gets 5 minutes.
BUILD_STEP_TIMEOUT = 30 * 60
COMMAND_TIMEOUT = 5 * 60

STDERR_LINES = 20


class Stop(Exception):
    """The work stopped at ``step`` for the reason in ``message``."""

    def __init__(self, step: str, message: str) -> None:
        super().__init__(step, message)
        self.step = step
        self.message = message

    def __str__(self) -> str:
        return self.message


def _last_lines(data: bytes, count: int = STDERR_LINES) -> list:
    text = data.decode("utf-8", errors="replace")
    lines = text.splitlines()
    return lines[-count:]


def run(
    args: Sequence[str], step: str, timeout: float = COMMAND_TIMEOUT,
    show_stdout: bool = False, cwd=None,
) -> system.CommandResult:
    """Print the command, run it, and return its result.

    Raises Stop at ``step`` when the command cannot be started, does not
    finish in time, or exits with a status other than 0. For a non-zero
    status the message holds the command, the status and the last 20 lines
    of its error output. With ``show_stdout`` it also holds the whole
    standard output, for commands such as cupstestppd that report there.
    """
    arg_list = [str(a) for a in args]
    command = shlex.join(arg_list)
    print("$ " + command if cwd is None else f"$ (cd {shlex.quote(str(cwd))} && {command})", flush=True)
    try:
        if cwd is None:
            result = system.run(arg_list, timeout=timeout)
        else:
            result = system.run(arg_list, timeout=timeout, cwd=str(cwd))
    except system.CommandError as exc:
        raise Stop(step, f"{command} could not run: {exc}") from exc
    if result.returncode != 0:
        message = f"{command} exited with status {result.returncode}"
        if show_stdout:
            output = result.stdout.decode("utf-8", errors="replace").splitlines()
            if output:
                message += "\nIts output:\n" + "\n".join(output)
        tail = _last_lines(result.stderr)
        if tail:
            message += "\nLast lines of its error output:\n" + "\n".join(tail)
        raise Stop(step, message)
    return result
