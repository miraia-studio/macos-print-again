from __future__ import annotations
# The Data_File (data.json) and the summary after a successful build.
#
# build_data() collects the facts the website needs from the Recipe, the
# prepared and excluded Settings_Files, the PackageResult and the files as
# written in the output folder. Every value comes from these inputs; the
# SHA-256 values and sizes are read from the written files. write_data()
# writes data.json next to the Package. summary_text() gives the text that
# __main__ prints after a successful build.
#
# Problems raise Stop("output", ...). Nothing here runs an external command.
import hashlib
import json
import os
import platform
from pathlib import Path
from typing import Optional, Sequence

from resurrect.builder import __version__
from resurrect.builder.errors import Stop

STEP = "output"
FORMAT = 2
DATA_FILE = "data.json"
PLACEHOLDER_PREFIX = "invalid.resurrect"
DEVELOPMENT_LINE = (
    f"Development build: the identifier prefix is {PLACEHOLDER_PREFIX}. "
    "Do not publish this package."
)

_CHUNK = 1024 * 1024


def development_build(prefix: str) -> bool:
    """True exactly when the prefix is the Placeholder_Identifier."""
    return prefix == PLACEHOLDER_PREFIX


def macos_version() -> str:
    """The macOS version of this Mac, from platform.mac_ver()."""
    version = platform.mac_ver()[0]
    if not version:
        raise Stop(STEP, "cannot read the macOS version (platform.mac_ver() gave none)")
    return version


def file_facts(path) -> dict:
    """{"file", "sha256", "size"} of a written file."""
    path = Path(path)
    digest = hashlib.sha256()
    try:
        with open(path, "rb") as handle:
            for chunk in iter(lambda: handle.read(_CHUNK), b""):
                digest.update(chunk)
        size = os.stat(path).st_size
    except OSError as exc:
        raise Stop(STEP, f"cannot read {path}: {exc.strerror or exc}") from exc
    return {"file": path.name, "sha256": digest.hexdigest(), "size": size}


def build_data(recipe, package_result, prefix: str, archive_path,
               prepared: Sequence, excluded: Sequence,
               macos: Optional[str] = None, signed: bool = False) -> dict:
    """The Data_File content as a dict, in the format of design.md.

    ``package_result`` is a package.PackageResult, ``archive_path`` the
    Source_Archive as written, ``prepared`` the ppd.Prepared files in the
    Package, ``excluded`` the ppd.Excluded files. ``macos`` defaults to
    macos_version()."""
    package = file_facts(package_result.path)
    package.update({
        "version": recipe.package_version,
        "identifier_prefix": prefix,
        "identifiers": list(package_result.identifiers),
        # package-signing: notarize sets "notarized" after stapling.
        "signed": bool(signed),
        "notarized": False,
    })
    models = [{
        "model_name": p.model_name,
        "manufacturer": p.manufacturer,
        "use_name": p.use_name,
        "settings_file": p.file_name,
        "product": p.product,
        "device_id": p.device_id,
        "hand_written": bool(p.hand_written),
        "maker_fix_reason": p.maker_fix_reason,
    } for p in prepared]
    models.sort(key=lambda m: (m["model_name"], m["settings_file"]))
    left_out = [{
        "model_name": e.model_name,
        "source_file": e.source_file,
        "reason": e.reason,
        "printer": bool(e.printer),
    } for e in excluded]
    left_out.sort(key=lambda e: (e["source_file"], e["model_name"]))
    installed = sorted(
        ({"path": i.path, "mode": i.mode} for i in package_result.installed),
        key=lambda i: i["path"],
    )
    return {
        "format": FORMAT,
        "development_build": development_build(prefix),
        "driver": {
            "id": recipe.id,
            "name": recipe.name,
            "credit": recipe.credit,
            "source": recipe.source,
            "commit": recipe.commit,
            "commit_url": recipe.commit_url.replace("{commit}", recipe.commit),
            "licence": {"spdx": recipe.licence.spdx, "file": recipe.licence.file},
        },
        "package": package,
        "source_archive": file_facts(archive_path),
        "installed": installed,
        "models": models,
        "excluded": left_out,
        "built_with": {
            "macos": macos if macos is not None else macos_version(),
            "builder": __version__,
        },
    }


def dumps(data: dict) -> str:
    """UTF-8 text, keys sorted, two-space indent, final newline."""
    return json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def write_data(data: dict, out_dir) -> Path:
    """Write <out_dir>/data.json and return its path."""
    path = Path(out_dir) / DATA_FILE
    try:
        path.write_bytes(dumps(data).encode("utf-8"))
    except OSError as exc:
        raise Stop(STEP, f"cannot write {path}: {exc.strerror or exc}") from exc
    return path


def summary_text(data: dict, out_dir) -> str:
    """The success summary of design.md. ``out_dir`` is the --out folder as
    it should be shown."""
    driver = data["driver"]
    lines = [
        f"Built {driver['id']} {data['package']['version']} "
        f"at commit {driver['commit']}.",
        f"Files in {out_dir}:",
        f"  {data['package']['file']}  SHA-256 {data['package']['sha256']}",
        f"  {data['source_archive']['file']}  SHA-256 "
        f"{data['source_archive']['sha256']}",
        f"  {DATA_FILE}",
        f'Models ({len(data["models"])}), with the name to expect in "Use":',
    ]
    lines += [f"  {m['model_name']}  ->  {m['use_name']}" for m in data["models"]]
    lines.append(f"Left out ({len(data['excluded'])}):")
    lines += [f"  {e['model_name']}: {e['reason']}" for e in data["excluded"]]
    return "\n".join(lines) + "\n"
