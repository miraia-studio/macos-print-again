from __future__ import annotations
# The notarize command (package-signing design, "notarize"):
#   python3 -m resurrect.builder notarize <out-folder> --keychain-profile <profile>
#
# Reads data.json, checks the Package it names, asks before sending it to
# Apple, waits for the result, staples and checks the ticket, then rewrites
# data.json with the stapled file's SHA-256 and size. The only credential is
# the name of a notarytool keychain profile; nothing here reads, prints or
# stores an email address or a password.
import json
import os
import shlex
import tempfile
from pathlib import Path
from typing import Callable, List

from resurrect.builder import data as data_module
from resurrect.builder import errors
from resurrect.builder.errors import Stop

STEP = "notarize"
SUBMIT_TIMEOUT = 60 * 60

WILL_RUN = "Next: "
STATUS = "Apple's answer: {status} (submission {id})."
SENDS = "This sends the package to Apple."
QUESTION = "Send it? [y/N] "
NOTHING_SENT = "nothing was sent"
REJECTED = "Apple did not accept the package (status {status})."
NOTARIZED = "Notarized: {file} SHA-256 {sha256}"


def submit_args(package, profile: str) -> List[str]:
    return ["xcrun", "notarytool", "submit", str(package), "--keychain-profile",
            profile, "--wait", "--output-format", "json"]


def log_args(submission_id: str, profile: str) -> List[str]:
    return ["xcrun", "notarytool", "log", submission_id, "--keychain-profile", profile]


def _read_data(out_folder: Path) -> dict:
    path = out_folder / data_module.DATA_FILE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise Stop(STEP, f"cannot read {path}: {exc}") from exc
    package = data.get("package") if isinstance(data, dict) else None
    if not isinstance(package, dict) or not all(
            k in package for k in ("file", "sha256", "size", "signed")):
        raise Stop(STEP, f"{path} has no package object with file, sha256, size and signed")
    return data


def check_package(out_folder: Path, data: dict) -> Path:
    """The Package next to data.json, with the SHA-256 it names, signed and
    not yet notarized."""
    package = data["package"]
    name = package["file"]
    if not isinstance(name, str) or "/" in name or name in ("", ".", ".."):
        raise Stop(STEP, f"data.json names the package {name!r}, not a file name")
    path = out_folder / name
    if path.is_symlink() or not path.is_file():
        raise Stop(STEP, f"{path} is not a file")
    if data_module.file_facts(path)["sha256"] != package["sha256"]:
        raise Stop(STEP, f"{path} does not have the SHA-256 that data.json names")
    if package["signed"] is not True:
        raise Stop(STEP, f"{name} is not signed; build it with --sign-installer")
    if package.get("notarized") is True:
        raise Stop(STEP, f"{name} is already notarized")
    return path


def agreed(answer_source: Callable[[str], str]) -> bool:
    try:
        answer = answer_source(QUESTION)
    except EOFError:
        return False
    return answer.strip().lower() in ("y", "yes")


def parse_submission(stdout: bytes) -> dict:
    text = stdout.decode("utf-8", errors="replace")
    try:
        result = json.loads(text)
        if not isinstance(result, dict):
            raise ValueError("not an object")
        if not isinstance(result.get("id"), str) or not isinstance(result.get("status"), str):
            raise ValueError("no id or status")
    except ValueError as exc:
        head = "\n".join(text.splitlines()[:20])
        raise Stop(STEP, f"cannot read the notarytool answer ({exc})\nIts output:\n{head}") from exc
    return result


def issue_lines(stdout: bytes) -> List[str]:
    """One line per issue of a notarytool log, as '  <path>: <message>'."""
    try:
        log = json.loads(stdout.decode("utf-8", errors="replace"))
    except ValueError:
        return ["  (the log could not be read)"]
    issues = log.get("issues") if isinstance(log, dict) else None
    if not issues:
        return ["  (the log lists no issues)"]
    lines = []
    for issue in issues:
        if isinstance(issue, dict):
            lines.append(f"  {issue.get('path', '?')}: {issue.get('message', '?')}")
    return lines


def _rewrite_data(out_folder: Path, data: dict, package: Path) -> dict:
    facts = data_module.file_facts(package)
    data["package"]["sha256"] = facts["sha256"]
    data["package"]["size"] = facts["size"]
    data["package"]["notarized"] = True
    handle, temp = tempfile.mkstemp(prefix=".data-", suffix=".json", dir=out_folder)
    try:
        with os.fdopen(handle, "wb") as out:
            out.write(data_module.dumps(data).encode("utf-8"))
        os.replace(temp, out_folder / data_module.DATA_FILE)
    except OSError as exc:
        if os.path.exists(temp):
            os.unlink(temp)
        raise Stop(STEP, f"cannot write data.json: {exc.strerror or exc}") from exc
    return facts


def notarize(out_folder, profile: str, ask: Callable[[str], str] = input) -> int:
    """Return 0 when the Package is notarized and stapled, 1 when Apple did
    not accept it. Raises Stop for every other problem."""
    out_folder = Path(out_folder)
    data = _read_data(out_folder)
    package = check_package(out_folder, data)

    submit = submit_args(package, profile)
    print(WILL_RUN + shlex.join(submit), flush=True)
    print(SENDS, flush=True)
    if not agreed(ask):
        raise Stop(STEP, NOTHING_SENT)
    result = parse_submission(errors.run(submit, STEP, timeout=SUBMIT_TIMEOUT).stdout)
    print(STATUS.format(status=result["status"], id=result["id"]), flush=True)

    if result["status"] != "Accepted":
        log = errors.run(log_args(result["id"], profile), STEP)
        print(REJECTED.format(status=result["status"]), flush=True)
        for line in issue_lines(log.stdout):
            print(line, flush=True)
        return 1

    errors.run(["xcrun", "stapler", "staple", str(package)], STEP)
    errors.run(["xcrun", "stapler", "validate", str(package)], STEP)
    assessed = errors.run(["spctl", "--assess", "--type", "install", "-v", str(package)], STEP)
    for line in (assessed.stderr + assessed.stdout).decode("utf-8", errors="replace").splitlines():
        if line.strip():
            print("  " + line.strip(), flush=True)
    facts = _rewrite_data(out_folder, data, package)
    print(NOTARIZED.format(file=package.name, sha256=facts["sha256"]), flush=True)
    return 0
