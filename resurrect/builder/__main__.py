from __future__ import annotations

# The command line: python3 -m resurrect.builder <command> ...
#
# Exit status: 0 on success, 1 when the work stops, 2 for invalid arguments
# (argparse exits with 2 by itself).

import argparse
import os
import re
import shutil
import sys
import tempfile
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, List, Optional

from resurrect.builder import checktext
from resurrect.builder import compile as compile_module
from resurrect.builder import data as data_module
from resurrect.builder import find as find_module
from resurrect.builder import notarize as notarize_module
from resurrect.builder import package as package_module
from resurrect.builder import pkgcheck
from resurrect.builder import ppdfiles
from resurrect.builder import recipe as recipe_module
from resurrect.builder import sign
from resurrect.builder import source
from resurrect.builder.errors import Stop

PROG = "python3 -m resurrect.builder"
START = "start"
OUTPUT = data_module.STEP
ROOT_MESSAGE = "do not run the builder as root or with sudo"
WORK_KEPT = "Work folder kept: {path}"
_PREFIX = re.compile(r"[a-z0-9-]+(\.[a-z0-9-]+)+")


class _State:
    """What main() needs to report a stop: the current step, and the work
    folder while it exists and has not been removed."""

    def __init__(self) -> None:
        self.step = START
        self.work_folder: Optional[Path] = None


@dataclass
class BuildOptions:
    """What build_recipe needs besides the Recipe.

    cache: the Cache folder, or None for source.default_cache().
    yes: fetch without asking (--yes).
    prefix: the identifier prefix, already checked.
    work_folder: an existing work folder; build_recipe makes src/, build/
        and the package folders inside it.
    temp_out: an existing, empty temporary output folder; every output
        file is written here.
    shown_out: the --out folder as the summary names it.
    """

    cache: Optional[Path]
    yes: bool
    prefix: str
    work_folder: Path
    temp_out: Path
    shown_out: str
    same_files_as: Optional[Path] = None  # --same-files-as
    sign_application: Optional[str] = None  # --sign-application
    sign_installer: Optional[str] = None  # --sign-installer


@dataclass
class BuildResult:
    data: dict  # the Data_File content, as written
    data_path: Path  # <temp_out>/data.json
    summary: str  # the success summary, naming shown_out
    dot_underscore: int  # the count of "._" entries pkgcheck reported


def build_recipe(recipe, options: BuildOptions,
                 state: Optional[_State] = None) -> BuildResult:
    """Steps 4 to 9 of the order of work in design.md, for a loaded Recipe,
    up to and including writing data.json.

    Sets state.step before each step, so an error that is not a Stop names
    the step it happened in. Writes the Package, the Source_Archive and
    data.json into options.temp_out. Does not rename that folder, print the
    summary or remove anything; the build command does that.
    """
    state = state if state is not None else _State()
    work_folder = Path(options.work_folder)
    temp_out = Path(options.temp_out)

    state.step = source.FETCH
    clone = source.ensure_commit(recipe, options.cache, options.yes)

    state.step = source.ARCHIVE
    archive, archive_sha256 = source.make_archive(recipe, clone, temp_out)
    src = source.unpack(recipe, archive, work_folder)
    source.check_licence(recipe, src)

    state.step = compile_module.BUILD
    work = compile_module.make_build_folder(work_folder)
    compile_module.run_steps(recipe, src, work)

    state.step = compile_module.FILTER_CHECK
    built_filter = compile_module.filter_path(recipe, work)
    compile_module.check_filter(built_filter, work_folder)
    if options.sign_application is not None:
        state.step = sign.STEP
        sign.sign_program(built_filter, options.sign_application)

    state.step = ppdfiles.STEP
    prepared, excluded = ppdfiles.prepare_settings(recipe, src, work)

    state.step = package_module.STEP
    result = package_module.make_package(
        recipe, built_filter, prepared, src, archive.name, archive_sha256,
        options.prefix, work_folder, temp_out)

    state.step = pkgcheck.STEP
    dot_underscore = pkgcheck.check_package(result, work_folder)
    earlier = options.same_files_as
    if earlier is not None:
        pkgcheck.same_files(earlier, result.path, work_folder)
    if options.sign_installer is not None:
        state.step = sign.STEP
        sign.sign_package(result.path, options.sign_installer, work_folder)

    state.step = data_module.STEP
    data = data_module.build_data(recipe, result, options.prefix, archive,
                                  prepared, excluded,
                                  signed=options.sign_installer is not None)
    if earlier is not None:
        data["package"]["same_files_as"] = [data_module.file_facts(earlier)["sha256"]]
    data_path = data_module.write_data(data, temp_out)
    return BuildResult(
        data=data,
        data_path=data_path,
        summary=data_module.summary_text(data, options.shown_out),
        dot_underscore=dot_underscore,
    )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=PROG,
        description="Build a macOS installer package for one open-source printer driver.",
    )
    commands = parser.add_subparsers(dest="command", metavar="command")
    commands.required = True

    check = commands.add_parser("check", help="check a recipe without building anything")
    check.add_argument("recipe_dir", metavar="recipe-dir", help="the recipe folder, e.g. recipes/<id>")
    check.add_argument("--debug", action="store_true", help="print a traceback when the work stops")
    check.set_defaults(handler=_check)

    build = commands.add_parser("build", help="build the package, the source archive and data.json")
    build.add_argument("recipe_dir", metavar="recipe-dir", help="the recipe folder, e.g. recipes/<id>")
    build.add_argument("--out", metavar="DIR", default=None,
                       help="the output folder; must not exist "
                            "(default: build/dist/<id>-<package version>)")
    build.add_argument("--cache", metavar="DIR", type=Path, default=None,
                       help="the folder for git clones "
                            "(default: ~/Library/Caches/resurrect-builder)")
    build.add_argument("--identifier-prefix", metavar="PREFIX", type=identifier_prefix,
                       default=data_module.PLACEHOLDER_PREFIX, dest="prefix",
                       help=f"the package identifier prefix (default: {data_module.PLACEHOLDER_PREFIX})")
    build.add_argument("--yes", action="store_true", help="fetch the source without asking")
    build.add_argument("--keep-work", action="store_true", help="keep the work folder after a successful build")
    build.add_argument("--same-files-as", metavar="PKG", type=Path, default=None,
                       help="an earlier package whose installed files must be byte for "
                            "byte the same; its SHA-256 goes into data.json")
    build.add_argument("--sign-application", metavar="IDENTITY", default=None,
                       help="sign the filter with this Developer ID Application identity, "
                            "with the hardened runtime")
    build.add_argument("--sign-installer", metavar="IDENTITY", default=None,
                       help="sign the package with this Developer ID Installer identity "
                            "(needs --sign-application)")
    build.add_argument("--debug", action="store_true", help="print a traceback when the work stops")
    build.set_defaults(handler=_build)

    notarize = commands.add_parser(
        "notarize", help="send a signed package to Apple for notarization, after a yes")
    notarize.add_argument("out_folder", metavar="out-folder", type=Path,
                          help="a folder written by build, holding the package and data.json")
    notarize.add_argument("--keychain-profile", metavar="PROFILE", required=True,
                          help="the notarytool keychain profile to use")
    notarize.add_argument("--debug", action="store_true", help="print a traceback when the work stops")
    notarize.set_defaults(handler=_notarize)

    find = commands.add_parser(
        "find", help="look a printer model up in the printagain model list; changes nothing")
    find.add_argument("model", help='the model as the User wrote it, in quotes')
    find.add_argument("--site", metavar="URL-OR-DIR", default=find_module.SITE,
                      help=f"the site to read (default: {find_module.SITE})")
    find.add_argument("--debug", action="store_true", help="print a traceback when the work stops")
    find.set_defaults(handler=_find)
    return parser


def _find(options: argparse.Namespace, state: _State) -> int:
    state.step = find_module.STEP
    text, found = find_module.report(options.model, options.site)
    sys.stdout.write(text)
    sys.stdout.flush()
    return 0 if found else 1


def _notarize(options: argparse.Namespace, state: _State) -> int:
    state.step = notarize_module.STEP
    if os.geteuid() == 0:
        raise Stop(START, ROOT_MESSAGE)
    return notarize_module.notarize(options.out_folder, options.keychain_profile)


def identifier_prefix(value: str) -> str:
    """argparse type: two or more dot-separated parts of [a-z0-9-]."""
    if not _PREFIX.fullmatch(value):
        raise argparse.ArgumentTypeError(
            f"{value!r} is not two or more parts of lowercase letters, digits "
            "and hyphens separated by dots")
    return value


def _check(options: argparse.Namespace, state: _State) -> int:
    state.step = recipe_module.STEP
    loaded = recipe_module.load(options.recipe_dir)
    sys.stdout.write(checktext.check_text(loaded))
    sys.stdout.flush()
    return 0


def default_out(recipe) -> str:
    return f"build/dist/{recipe.id}-{recipe.package_version}"


def _out_must_not_exist(out: str) -> None:
    if os.path.lexists(out):
        raise Stop(OUTPUT, f"{out} already exists. Choose another --out or remove it yourself")


def _build(options: argparse.Namespace, state: _State) -> int:
    # Step 1: root, then --out when it was given.
    state.step = START
    if os.geteuid() == 0:
        raise Stop(START, ROOT_MESSAGE)
    if options.same_files_as is not None and not options.same_files_as.is_file():
        raise Stop(START, f"--same-files-as {options.same_files_as} is not a file")
    if options.sign_installer is not None and options.sign_application is None:
        raise Stop(START, sign.NEEDS_APPLICATION)
    if options.out is not None:
        state.step = OUTPUT
        _out_must_not_exist(options.out)

    # Step 2: the Recipe. The default --out needs its id and version.
    state.step = recipe_module.STEP
    loaded = recipe_module.load(options.recipe_dir)
    shown_out = options.out if options.out is not None else default_out(loaded)
    state.step = OUTPUT
    _out_must_not_exist(shown_out)
    out = Path(shown_out)

    # Step 3: the work folder, then the temporary output folder beside --out.
    state.step = START
    state.work_folder = Path(tempfile.mkdtemp(prefix=f"resurrect-builder-{loaded.id}-"))
    state.step = OUTPUT
    out.parent.mkdir(parents=True, exist_ok=True)
    temp_out = Path(tempfile.mkdtemp(prefix=f".{out.name}.partial-", dir=out.parent))

    # Steps 4 to 9. On any stop, including Ctrl-C, the temporary output
    # folder goes; main() names the work folder, which stays.
    try:
        result = build_recipe(loaded, BuildOptions(
            cache=options.cache, yes=options.yes, prefix=options.prefix,
            work_folder=state.work_folder, temp_out=temp_out,
            shown_out=shown_out, same_files_as=options.same_files_as,
            sign_application=options.sign_application,
            sign_installer=options.sign_installer), state)
        state.step = OUTPUT
        _out_must_not_exist(shown_out)
        os.rename(temp_out, out)
    except BaseException:
        shutil.rmtree(temp_out, ignore_errors=True)
        raise

    # Step 10.
    sys.stdout.write(result.summary)
    if data_module.development_build(options.prefix):
        sys.stdout.write(data_module.DEVELOPMENT_LINE + "\n")
    sys.stdout.flush()
    if options.keep_work:
        print(WORK_KEPT.format(path=state.work_folder), flush=True)
    else:
        shutil.rmtree(state.work_folder)
    state.work_folder = None
    return 0


def _stop_line(step: str, message: str) -> str:
    # The first line carries the step and the reason; any further lines
    # (for example the error output of a command) follow it unchanged.
    first, _, rest = message.partition("\n")
    first = first.rstrip()
    if not first.endswith("."):
        first += "."
    line = f"Stopped at {step}: {first}"
    return line + ("\n" + rest if rest else "")


def main(argv: Optional[List[str]] = None) -> int:
    options = _parser().parse_args(argv)
    handler: Callable[[argparse.Namespace, _State], int] = options.handler
    debug = bool(getattr(options, "debug", False))
    state = _State()
    try:
        return handler(options, state)
    except KeyboardInterrupt:
        sys.stdout.flush()
        print("Stopped by Ctrl-C.", file=sys.stderr)
        _print_work_kept(state)
        return 1
    except Stop as exc:
        sys.stdout.flush()
        if debug:
            traceback.print_exc()
        print(_stop_line(exc.step, exc.message), file=sys.stderr)
        _print_work_kept(state)
        return 1
    except Exception as exc:  # noqa: BLE001 - every error becomes one line
        sys.stdout.flush()
        if debug:
            traceback.print_exc()
        text = " ".join(str(exc).split()) or type(exc).__name__
        print(_stop_line(state.step, text), file=sys.stderr)
        _print_work_kept(state)
        if not debug:
            print("Run again with --debug to see the details.", file=sys.stderr)
        return 1


def _print_work_kept(state: _State) -> None:
    if state.work_folder is not None:
        print(WORK_KEPT.format(path=state.work_folder), file=sys.stderr)


if __name__ == "__main__":
    sys.exit(main())
