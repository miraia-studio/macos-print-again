from __future__ import annotations
# Sign a program with codesign and a package with productsign
# (package-signing design, "Signing the filter" and "Signing the package").
#
# The identity names come from the command line; nothing here names one.
# Every command goes through errors.run. Every problem raises
# Stop("sign", ...). Nothing here sends anything over the network except
# the timestamp request that codesign and productsign make themselves.
import os
import re
from pathlib import Path

from resurrect.builder import errors
from resurrect.builder.errors import Stop

STEP = "sign"
SIGNED_NAME = "signed.pkg"
NO_RUNTIME = "the signed program {path} has no hardened runtime flag"
NOT_DEVELOPER_ID = ("pkgutil --check-signature does not show {path} as signed "
                    "with a Developer ID Installer certificate")
NEEDS_APPLICATION = ("--sign-installer needs --sign-application: Apple does not "
                     "notarize a package holding an unsigned program")

_FLAGS = re.compile(r"flags=0x[0-9a-fA-F]+\(([^)]*)\)")
STATUS_LINE = "Status: signed by a developer certificate issued by Apple for distribution"
# One line per certificate of the chain, numbered from 1 on macOS 26
# (installer lessons file): "    1. Developer ID Installer: <name> (<team>)".
CHAIN_LINE = re.compile(r"^\s*\d+\.\s+(.*?)\s*$")


def codesign_args(path, identity: str):
    return ["codesign", "--force", "--sign", identity, "--options", "runtime",
            "--timestamp", str(path)]


def has_runtime(display_text: str) -> bool:
    """True when a CodeDirectory line of `codesign --display --verbose=2`
    lists `runtime` among its flags, for example flags=0x10000(runtime)."""
    for line in display_text.splitlines():
        if not line.startswith("CodeDirectory"):
            continue
        match = _FLAGS.search(line)
        if match and "runtime" in [f.strip() for f in match.group(1).split(",")]:
            return True
    return False


def sign_program(path, identity: str) -> None:
    """codesign the program in place with the hardened runtime and a secure
    timestamp, then verify it and check the runtime flag."""
    path = Path(path)
    errors.run(codesign_args(path, identity), STEP)
    errors.run(["codesign", "--verify", "--strict", str(path)], STEP)
    shown = errors.run(["codesign", "--display", "--verbose=2", str(path)], STEP)
    text = (shown.stderr + b"\n" + shown.stdout).decode("utf-8", errors="replace")
    if not has_runtime(text):
        raise Stop(STEP, NO_RUNTIME.format(path=path))


def developer_id_signed(check_text: str) -> bool:
    """True when `pkgutil --check-signature` output says the package is
    signed for distribution, by a Developer ID Installer leaf under the
    Developer ID Certification Authority."""
    lines = check_text.splitlines()
    status = any(line.strip() == STATUS_LINE for line in lines)
    chain = [m.group(1) for m in map(CHAIN_LINE.match, lines) if m]
    return (status and len(chain) >= 2
            and chain[0].startswith("Developer ID Installer: ")
            and chain[1] == "Developer ID Certification Authority")


def productsign_args(package, identity: str, out):
    return ["productsign", "--sign", identity, "--timestamp", str(package), str(out)]


def sign_package(package, identity: str, work_folder) -> None:
    """productsign the finished package into the work folder, check the
    signature, then put the signed file in place of ``package``. Nothing
    changes the package after this."""
    package = Path(package)
    out = Path(work_folder) / SIGNED_NAME
    if os.path.lexists(out):
        raise Stop(STEP, f"{out} already exists")
    errors.run(productsign_args(package, identity, out), STEP)
    if not out.is_file():
        raise Stop(STEP, f"productsign did not write {out}")
    result = errors.run(["pkgutil", "--check-signature", str(out)], STEP)
    if not developer_id_signed(result.stdout.decode("utf-8", errors="replace")):
        raise Stop(STEP, NOT_DEVELOPER_ID.format(path=out) + "\nIts output:\n"
                   + result.stdout.decode("utf-8", errors="replace").rstrip())
    try:
        os.replace(out, package)
    except OSError as exc:
        raise Stop(STEP, f"cannot replace {package}: {exc.strerror or exc}") from exc
