"""The iPhone page, iphone.html (iphone-printing Requirement 9).

It is written only when the generator is given the sharing app's data.json
with --iphone. Its one fact sentence comes from iphone/reports.json, which
holds only prints the maintainer reported. Every value from a data file is
escaped.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Optional

from resurrect.builder.errors import Stop
from resurrect.site import texts
from resurrect.site.checks import is_https
from resurrect.site.layout import HOME, badge, e, fill, link, ol, p, page, span, via

STEP = "iphone"
PAGE = "iphone.html"
TAG_PREFIX = "iphone-sharing-"
_DATE = re.compile(r"\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])")

TITLE = "Print from an iPhone"
HEADING = "Print from an iPhone"
INTRO = ("The driver installer makes your printer print from this Mac. An iPhone "
         "cannot see it by itself. The small app printagain iPhone Sharing shows the "
         "printer to iPhones on the same network while you keep the app open. Your "
         "Mac then prints what the iPhone sends, with the driver you installed.")
TRIED = "I have tried this only with the Brother DCP-1610W."
DOWNLOAD = "Download printagain iPhone Sharing"
LINE_NOTARIZED = "{file}, {size}. Free. Signed with my Apple Developer ID and checked by Apple."
LINE_UNSIGNED = "{file}, {size}. Free. Not signed: do not publish this build."
WARNING = ("While the app shows the printer, anyone on this network can print on it "
           "without a password.")
STEPS_HEADING = "How to set it up"
STEPS = (
    "Install the driver for your printer from its page on this site, add the printer, "
    "and print one page from this Mac to see that it works.",
    "Open the Apple menu, choose System Settings, click Printers & Scanners, then click "
    "your printer. Turn on Share this printer on the network, and click Done.",
    "In your Downloads folder, double-click {file}. Click Continue, then Install, and "
    "use Touch ID or your Mac password. When it says the installation was successful, "
    "click Close.",
    "Open printagain iPhone Sharing from your Applications folder. Click Show to iPhone. "
    "If macOS asks whether the app may find devices on local networks, click Allow.",
    "On the iPhone, open what you want to print, tap the Share button, then Print, and "
    "choose your printer.",
    "When you are done, click Stop showing, or close the app's window.",
)
NOT_DONE_HEADING = "What the app does not do"
NOT_DONE = ("It does not change your printer, its settings or Printer Sharing. It does "
            "not convert anything: your Mac prints with the driver you installed. It "
            "works only while this Mac is awake and the app's window is open. It does "
            "not show a page counter: look at the paper.")
NOT_REPORTED = "Nobody has reported a print through this version of the app yet."
PRINTED = "Printed from an iPhone through this app with macOS {major} on {date}."
# A print made with an earlier build of the same version that the report's
# counts_for names; {difference} says how this build differs.
PRINTED_EARLIER = ("An earlier build of this version, which differed only in "
                   "{difference}, printed from an iPhone with macOS {major} on {date}.")
SOURCE = "The app's source code is in the iphone folder of {link}."
TECH = "SHA-256: {sha256}"
LINK_FROM_HOME = "Print from an iPhone"


def load_app(path) -> dict:
    """Read and check the app's data.json (iphone-printing Requirement 7.4)."""
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise Stop(STEP, f"cannot read {path}: {exc}") from exc
    def text(value) -> bool:
        return isinstance(value, str) and bool(value.strip())
    try:
        app, package = data["app"], data["package"]
        good = (data["format"] == 1
                and isinstance(data["development_build"], bool)
                and all(text(app[k]) for k in ("name", "version", "bundle_id"))
                and text(package["file"]) and "/" not in package["file"]
                and text(package["sha256"]) and len(package["sha256"]) == 64
                and isinstance(package["size"], int) and not isinstance(package["size"], bool)
                and package["size"] > 0
                and isinstance(package["signed"], bool)
                and isinstance(package["notarized"], bool))
    except (KeyError, TypeError):
        good = False
    if not good:
        raise Stop(STEP, f"{path} is not a data.json of the iPhone sharing app")
    data["_folder"] = str(path.parent)
    return data


def load_reports(path, package_sha256: str) -> List[dict]:
    """The prints in iphone/reports.json for this package. A missing file
    means no print was reported."""
    path = Path(path)
    if not path.exists():
        return []
    try:
        reports = json.loads(path.read_text(encoding="utf-8"))
        prints = reports["prints"]
        good = (reports["format"] == 1 and isinstance(prints, list)
                and all(isinstance(r, dict) and all(
                    isinstance(r.get(k), str) and r[k]
                    for k in ("date", "macos", "package_sha256", "job", "paper"))
                    for r in prints)
                and all(_DATE.fullmatch(r["date"]) for r in prints))
    except (OSError, ValueError, KeyError, TypeError):
        good = False
    if not good:
        raise Stop(STEP, f"{path} is not a valid reports file")
    shown = []
    for entry in prints:
        later = entry.get("counts_for", [])
        if "counts_for" in entry and not (
                isinstance(later, list) and later
                and all(isinstance(s, str) and len(s) == 64 for s in later)
                and isinstance(entry.get("difference"), str) and entry["difference"].strip()):
            raise Stop(STEP, f"{path}: counts_for needs a list of SHA-256 values "
                             "and a difference")
        if entry["package_sha256"] == package_sha256:
            shown.append(entry)
        elif package_sha256 in later:
            shown.append(dict(entry, earlier_build=True))
    return shown


def tag(data: dict) -> str:
    return TAG_PREFIX + data["app"]["version"]


def fact(prints: List[dict]) -> str:
    if not prints:
        return fill(NOT_REPORTED)
    latest = max(prints, key=lambda r: r["date"])
    year, month, day = latest["date"].split("-")
    months = ("January February March April May June July August September "
              "October November December").split()
    date = f"{int(day)} {months[int(month) - 1]} {year}"
    major = e(latest["macos"].split(".")[0])
    if latest.get("earlier_build"):
        return fill(PRINTED_EARLIER, difference=e(latest["difference"]),
                    major=major, date=e(date))
    return fill(PRINTED, major=major, date=e(date))


def iphone_page(data: dict, href: str, prints: List[dict],
                repository: Optional[str]) -> str:
    package = data["package"]
    file_html = e(package["file"])
    template = LINE_NOTARIZED if package["notarized"] else LINE_UNSIGNED
    main = ["<nav>", link(HOME, fill(texts.SITE_NAME)), "</nav>",
            f"<h1>{fill(HEADING)}</h1>",
            p(fill(INTRO)), p(fill(TRIED)),
            p(fact(prints), "tested")]
    if data["development_build"]:
        main.append(p(fill(texts.DEVELOPMENT), "development"))
    main += ['<div class="get">', link(via(href, "iphone-sharing"), fill(DOWNLOAD), "download"),
             p(fill(template, file=file_html, size=e(texts.format_size(package["size"]))))]
    main += badge("iphone-sharing") + ["</div>",
             p(fill(WARNING), "warning"),
             f"<h2>{fill(STEPS_HEADING)}</h2>"]
    main += ol((fill(s, file=file_html) for s in STEPS), "steps")
    main += ['<section class="card">', f"<h2>{fill(NOT_DONE_HEADING)}</h2>",
             p(fill(NOT_DONE)), "</section>",
             p(fill(TECH, sha256=span("sha256", package["sha256"])))]
    if repository is not None and is_https(repository):
        main.append(p(fill(SOURCE, link=link(repository, e(repository)))))
    return page(fill(TITLE), fill(HEADING), main, script=False,
                description_html=fill(texts.IPHONE_DESCRIPTION))
