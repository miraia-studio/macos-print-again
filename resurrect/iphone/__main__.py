from __future__ import annotations
# python3 -m resurrect.iphone build   [--out DIR] [--identifier-prefix P]
# python3 -m resurrect.iphone package [--out DIR] [--identifier-prefix P]
#                                     [--sign-application ID --sign-installer ID]
#
# build writes the app bundle only. package builds the app, signs it when
# --sign-application is given, makes the package, checks it, signs it when
# --sign-installer is given, and writes data.json. Notarize with
# python3 -m resurrect.builder notarize <out>.
#
# Exit status: 0 on success, 1 when the work stops, 2 for invalid arguments.
import argparse
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import List, Optional

from resurrect.builder import data as data_module
from resurrect.builder import sign
from resurrect.builder.__main__ import ROOT_MESSAGE, WORK_KEPT, _stop_line, identifier_prefix
from resurrect.builder.errors import Stop
from resurrect.iphone import __version__
from resurrect.iphone import compile as app_compile
from resurrect.iphone import package as app_package

PROG = "python3 -m resurrect.iphone"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=PROG, description="Build the iPhone sharing app.")
    commands = parser.add_subparsers(dest="command", metavar="command")
    commands.required = True
    for name, text in (("build", "build the app bundle"),
                       ("package", "build, sign and package the app")):
        sub = commands.add_parser(name, help=text)
        sub.add_argument("--out", metavar="DIR", default=None,
                         help=f"the output folder; must not exist "
                              f"(default: build/iphone/{name}-{__version__})")
        sub.add_argument("--identifier-prefix", metavar="PREFIX", type=identifier_prefix,
                         default=data_module.PLACEHOLDER_PREFIX, dest="prefix")
        sub.add_argument("--debug", action="store_true")
        if name == "package":
            sub.add_argument("--sign-application", metavar="IDENTITY", default=None)
            sub.add_argument("--sign-installer", metavar="IDENTITY", default=None)
    return parser


def run(options, work: Path) -> int:
    out = Path(options.out or f"build/iphone/{options.command}-{__version__}")
    if os.path.lexists(out):
        raise Stop("start", f"{out} already exists. Choose another --out or remove it yourself")
    sign_application = getattr(options, "sign_application", None)
    sign_installer = getattr(options, "sign_installer", None)
    if sign_installer is not None and sign_application is None:
        raise Stop("start", sign.NEEDS_APPLICATION)
    out.parent.mkdir(parents=True, exist_ok=True)
    temp_out = Path(tempfile.mkdtemp(prefix=f".{out.name}.partial-", dir=out.parent))
    try:
        app_dir = temp_out if options.command == "build" else work
        app = app_compile.build_app(options.prefix, __version__, work, app_dir)
        if sign_application is not None:
            sign.sign_program(app, sign_application)
        text = f"Built {app.name}.\n"
        if options.command == "package":
            result = app_package.make_package(app, options.prefix, __version__, work,
                                              temp_out, sign_installer)
            data = app_package.build_data(result, options.prefix, __version__,
                                          sign_installer is not None)
            app_package.write_data(data, temp_out)
            text = app_package.summary(data, out)
        os.rename(temp_out, out)
    except BaseException:
        shutil.rmtree(temp_out, ignore_errors=True)
        raise
    sys.stdout.write(text)
    if data_module.development_build(options.prefix):
        print(data_module.DEVELOPMENT_LINE)
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    options = _parser().parse_args(argv)
    if os.geteuid() == 0:
        print(_stop_line("start", ROOT_MESSAGE), file=sys.stderr)
        return 1
    work = Path(tempfile.mkdtemp(prefix="resurrect-iphone-"))
    try:
        status = run(options, work)
    except KeyboardInterrupt:
        print("Stopped by Ctrl-C.", file=sys.stderr)
        print(WORK_KEPT.format(path=work), file=sys.stderr)
        return 1
    except Stop as exc:
        print(_stop_line(exc.step, exc.message), file=sys.stderr)
        print(WORK_KEPT.format(path=work), file=sys.stderr)
        return 1
    shutil.rmtree(work, ignore_errors=True)
    return status


if __name__ == "__main__":
    sys.exit(main())
