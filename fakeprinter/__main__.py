from __future__ import annotations

# The Fake_Printer command line:
#
#   python3 -m fakeprinter [--port N] [--profile PATH] [--debug]
#
# Loads and checks the Profile before binding, so no profile error happens
# after listening starts (6.3). Messages and exit statuses follow the
# "Fake_Printer messages" table in design.md.

import argparse
import errno
import signal
import sys
import threading
import traceback
from pathlib import Path
from typing import Sequence

from fakeprinter.profile import ProfileError, default_profile_path, load
from fakeprinter.server import FakePrinter

DEFAULT_PORT = 9100
STOPPED = "Fake printer stopped."
RUN_AGAIN = "Run again with --debug to see the details."


class _Terminated(Exception):
    """Raised by the SIGTERM handler to leave serve_forever."""


def _port(value: str) -> int:
    """argparse type for --port: an integer from 0 to 65535. 0 lets the system choose."""
    try:
        number = int(value, 10)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"the port must be a whole number from 0 to 65535: {value!r}"
        ) from None
    if not 0 <= number <= 65535:
        raise argparse.ArgumentTypeError(
            f"the port must be from 0 to 65535: {value!r}"
        )
    return number


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python3 -m fakeprinter",
        description=(
            "Listen on a TCP port, answer PJL INFO queries with the replies "
            "stored in a profile, and record every print job. Only localhost "
            "can connect."
        ),
    )
    parser.add_argument(
        "--port",
        type=_port,
        default=DEFAULT_PORT,
        metavar="N",
        help=f"TCP port to listen on; 0 lets the system choose (default {DEFAULT_PORT})",
    )
    parser.add_argument(
        "--profile",
        type=Path,
        default=None,
        metavar="PATH",
        help="profile to replay (default: fakeprinter/profiles/brother-dcp-1610w.json)",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="show a Python traceback when an error happens",
    )
    return parser


def _print_job(number: int, size: int) -> None:
    print(f"Stored print job {number} ({size} bytes).", flush=True)


def _on_sigterm(signum, frame) -> None:
    raise _Terminated()


def _run(args: argparse.Namespace) -> int:
    default = args.profile is None
    path = default_profile_path().resolve() if default else args.profile

    try:
        profile = load(path)
    except ProfileError as exc:
        print(exc, file=sys.stderr)
        if default and isinstance(exc.__cause__, FileNotFoundError):
            print("The default profile is made by capturing the real printer:",
                  file=sys.stderr)
            print(f"  python3 -m fakeprinter.capture <address> --output {path}",
                  file=sys.stderr)
            print("Use --profile <path> to load another profile.", file=sys.stderr)
        return 1

    fake = FakePrinter(profile, port=args.port, on_job=_print_job)
    fake.debug = args.debug
    try:
        fake.bind()
    except OSError as exc:
        if exc.errno == errno.EADDRINUSE:
            detail = "the port is already in use"
        else:
            detail = exc.strerror or str(exc)
        print(f"Cannot listen on port {args.port}: {detail}.", file=sys.stderr)
        return 1

    print(f"Fake printer listening on port {fake.port}. Profile: {path}", flush=True)
    print("Press Ctrl-C to stop.", flush=True)

    # A signal handler can only be set in the main thread. Tests run main()
    # in another thread and stop the FakePrinter directly.
    in_main_thread = threading.current_thread() is threading.main_thread()
    previous = signal.signal(signal.SIGTERM, _on_sigterm) if in_main_thread else None
    try:
        fake.serve_forever()
    except (KeyboardInterrupt, _Terminated):
        pass
    finally:
        fake.stop()
        if in_main_thread:
            signal.signal(signal.SIGTERM, previous)
    print(STOPPED, flush=True)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Parse the arguments, run the Fake_Printer, and return the exit status.

    Invalid arguments make argparse exit with status 2. Ctrl-C and SIGTERM
    stop the Fake_Printer with status 0. Every other exception gives a
    short message and status 1, with the traceback only when --debug is
    given.
    """
    args = build_parser().parse_args(argv)
    try:
        return _run(args)
    except KeyboardInterrupt:
        print(STOPPED, flush=True)
        return 0
    except Exception as exc:
        if args.debug:
            traceback.print_exc()
        message = str(exc) or type(exc).__name__
        print(f"Error: {message}", file=sys.stderr)
        if not args.debug:
            print(RUN_AGAIN, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
