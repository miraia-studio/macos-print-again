from __future__ import annotations
# Test helper: synthetic inputs for the website generator.
#
# Not a test module. Everything here is synthetic: a Data_File for a driver
# called "synthetic", small byte strings as its Package and Source_Archive
# with their real SHA-256, and a writer for a Reports_File. All files are
# written into a folder the caller gives, normally a temporary folder.
import copy
import hashlib
import json
import tempfile
from pathlib import Path
from typing import Any, Optional

from resurrect.builder.data import DATA_FILE, dumps

DRIVER_ID = "synthetic"
PACKAGE_VERSION = "1.0"
COMMIT = "0123456789abcdef0123456789abcdef01234567"
PACKAGE_FILE = f"resurrect-{DRIVER_ID}-{PACKAGE_VERSION}.pkg"
ARCHIVE_FILE = f"{DRIVER_ID}-{COMMIT}.tar.gz"
PACKAGE_BYTES = b"synthetic package, not a real installer\n"
ARCHIVE_BYTES = b"synthetic source archive, not a real archive\n"
SETTINGS_FOLDER = "/Library/Printers/PPDs/Contents/Resources/"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def synthetic_data(package_bytes: bytes = PACKAGE_BYTES,
                   archive_bytes: bytes = ARCHIVE_BYTES,
                   development_build: bool = True) -> dict:
    """A valid synthetic Data_File as a dict, in format 2 of the
    installer-builder design ("Data file"). The package and archive facts
    are those of the given bytes. The excluded list holds one printer and
    one entry that is not a printer."""
    prefix = "invalid.resurrect" if development_build else "invalid.synthetic"
    return {
        "format": 2,
        "development_build": development_build,
        "driver": {
            "id": DRIVER_ID,
            "name": "synthetic driver",
            "credit": "Synthetic Author",
            "source": "https://example.invalid/synthetic/driver.git",
            "commit": COMMIT,
            "commit_url": f"https://example.invalid/synthetic/driver/commit/{COMMIT}",
            "licence": {"spdx": "GPL-2.0-or-later", "file": "COPYING"},
        },
        "package": {
            "file": PACKAGE_FILE,
            "sha256": sha256(package_bytes),
            "size": len(package_bytes),
            "version": PACKAGE_VERSION,
            "identifier_prefix": prefix,
            "identifiers": [
                f"{prefix}.{DRIVER_ID}.filter",
                f"{prefix}.{DRIVER_ID}.ppds",
                f"{prefix}.{DRIVER_ID}.notes",
            ],
        },
        "source_archive": {
            "file": ARCHIVE_FILE,
            "sha256": sha256(archive_bytes),
            "size": len(archive_bytes),
        },
        "installed": [
            {"path": f"{SETTINGS_FOLDER}Resurrect-{DRIVER_ID}-Synthetic-One.ppd.gz",
             "mode": "644"},
            {"path": f"{SETTINGS_FOLDER}Resurrect-{DRIVER_ID}-Synthetic-Two.ppd.gz",
             "mode": "644"},
            {"path": f"/Library/Printers/Resurrect/{DRIVER_ID}/COPYING", "mode": "644"},
            {"path": f"/Library/Printers/Resurrect/{DRIVER_ID}/SOURCE.txt",
             "mode": "644"},
            {"path": f"/usr/libexec/cups/filter/rastertosynthetic-resurrect-{PACKAGE_VERSION}",
             "mode": "755"},
        ],
        "models": [
            {
                "model_name": "Synthetic One",
                "manufacturer": "Synthetic",
                "use_name": "Synthetic One (Resurrect)",
                "settings_file": f"Resurrect-{DRIVER_ID}-Synthetic-One.ppd.gz",
                "product": "(Synthetic One)",
                "device_id": "MFG:Synthetic;MDL:Synthetic One;CLS:PRINTER;",
                "hand_written": False,
                "maker_fix_reason": None,
            },
            {
                "model_name": "Synthetic Two",
                "manufacturer": "Synthetic",
                "use_name": "Synthetic Two (Resurrect)",
                "settings_file": f"Resurrect-{DRIVER_ID}-Synthetic-Two.ppd.gz",
                "product": None,
                "device_id": None,
                "hand_written": True,
                "maker_fix_reason": None,
            },
        ],
        "excluded": [
            {
                "model_name": "Synthetic Excluded",
                "source_file": "synthetic.drv",
                "reason": "a synthetic reason for leaving this model out",
                "printer": True,
            },
            {
                "model_name": "Synthetic Test Entry",
                "source_file": "synthetic2.drv",
                "reason": "a synthetic test entry that is not a printer",
                "printer": False,
            },
        ],
        "built_with": {"macos": "26.0", "builder": "1"},
    }


def write_data_file(folder, data: Optional[dict] = None,
                    package_bytes: bytes = PACKAGE_BYTES,
                    archive_bytes: bytes = ARCHIVE_BYTES) -> Path:
    """Write data.json, the Package and the Source_Archive into folder and
    return the path of data.json. Without data, synthetic_data() of the
    given bytes is used. The file names come from data."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    if data is None:
        data = synthetic_data(package_bytes, archive_bytes)
    (folder / data["package"]["file"]).write_bytes(package_bytes)
    (folder / data["source_archive"]["file"]).write_bytes(archive_bytes)
    path = folder / DATA_FILE
    path.write_bytes(dumps(data).encode("utf-8"))
    return path


def empty_reports() -> dict:
    """A valid Reports_File with no entries."""
    return {"format": 1, "print_reports": [], "vendor_notes": [],
            "removal_reports": []}


def synthetic_reports(package_sha256: str) -> dict:
    """A valid synthetic Reports_File with one entry in each list, for the
    model "Synthetic One" and the given Package SHA-256."""
    return {
        "format": 1,
        "print_reports": [{
            "model_name": "Synthetic One",
            "date": "2026-01-02",
            "macos": "26.0",
            "package_sha256": package_sha256,
            "use_filled_by": "macos",
            "job": "Synthetic_Queue-1",
            "page_counter_before": 10,
            "page_counter_after": 11,
            "not_checked": [],
            "paper": "A synthetic page with readable text.",
            "removed_before": ["A synthetic old print queue."],
        }],
        "vendor_notes": [{
            "model_name": "Synthetic One",
            "sentence": "A synthetic sentence about the vendor driver.",
            "checked": "2026-01-03",
        }],
        "removal_reports": [{
            "date": "2026-01-04",
            "macos": "26.0",
            "package_sha256": package_sha256,
        }],
    }


def write_reports(recipes_dir, reports: Any, driver_id: str = DRIVER_ID) -> Path:
    """Write <recipes_dir>/<driver_id>/reports.json and return its path.
    A dict or list is written as JSON; a str is written as it is, so tests
    can write text that is not valid JSON."""
    folder = Path(recipes_dir) / driver_id
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "reports.json"
    if isinstance(reports, str):
        text = reports
    else:
        text = json.dumps(reports, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    path.write_bytes(text.encode("utf-8"))
    return path


class SiteInputs:
    """A temporary folder with a synthetic Data_File (in <root>/dist), a
    recipes folder (<root>/recipes) and room for the site (<root>/site).
    Use as a context manager; the folder is removed on exit."""

    def __init__(self, data: Optional[dict] = None, reports: Any = None):
        self._temp = tempfile.TemporaryDirectory(prefix="synthetic-site-")
        self.root = Path(self._temp.name)
        self.data = copy.deepcopy(data) if data is not None else synthetic_data()
        self.data_file = write_data_file(self.root / "dist", self.data)
        self.recipes = self.root / "recipes"
        self.recipes.mkdir()
        self.out = self.root / "site"
        self.reports_file: Optional[Path] = None
        if reports is not None:
            self.reports_file = write_reports(self.recipes, reports,
                                              self.data["driver"]["id"])

    def close(self) -> None:
        self._temp.cleanup()

    def __enter__(self) -> "SiteInputs":
        return self

    def __exit__(self, *exc) -> None:
        self.close()
