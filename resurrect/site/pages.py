"""The pages of the website.

``removal_steps`` builds the removal steps of a Model_Page from the
Data_File ``installed`` list, as in the design's "Removal steps".
Values stay unescaped there; the page code escapes them when it renders.

``home_page``, ``model_page`` and ``build_page`` render the pages as in the
design's "Pages". Every value from a Data_File or Reports_File goes through
``html.escape(value, quote=True)`` (layout.e). The HTML helpers and the
common frame of every page are in layout.py, split out so that this file
stays under 500 lines.

The shown reports are chosen here with ``reports.shown`` and a ``say``
that prints nothing. The lines for left-out reports are printed once, by
the caller in step ``reports``; the pages never print.
"""
from __future__ import annotations

import datetime
import functools
import posixpath
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Mapping, Optional

from resurrect.builder.errors import Stop
from resurrect.site import reports as reports_module
from resurrect.site import downloads, texts
from resurrect.site.checks import is_https, slug
from resurrect.site.datafile import Driver
from resurrect.site.layout import (BUILD, HOME, development, e, fill, fold,
                                   link, ol, p, page, span, via, badge)
from resurrect.site.style import STYLESHEET

__all__ = ["Step", "removal_steps", "home_page", "model_page", "build_page", "tested_sentence",
           "STYLESHEET", "SCREENSHOTS", "screenshot_bytes"]

SETTINGS_FOLDER = "/Library/Printers/PPDs/Contents/Resources/"
NOTES_PARENT = "/Library/Printers/Resurrect/"
FILTER_FOLDER = "/usr/libexec/cups/filter/"

# Screenshots from the real check, kept in resurrect/site/screenshots/ and
# written into the site under the same names. Each is placed after one
# install sub-step: (step number, sub-step number, file name, alt text).
SCREENSHOT_FOLDER = Path(__file__).resolve().parent / "screenshots"
SCREENSHOTS = (
    (1, 1, "screenshot-not-opened.png", texts.ALT_NOT_OPENED),
    (1, 2, "screenshot-open-anyway-line.png", texts.ALT_OPEN_ANYWAY_LINE),
    (1, 3, "screenshot-open-anyway-question.png", texts.ALT_OPEN_ANYWAY_QUESTION),
)


@functools.lru_cache(maxsize=None)
def screenshot_bytes(name: str) -> bytes:
    """The bytes of one screenshot file."""
    return (SCREENSHOT_FOLDER / name).read_bytes()


def _image(name: str, alt: str) -> str:
    """An <img> for a screenshot, shown at half its pixel size, because the
    screenshots are taken on a screen with two pixels per point."""
    width, height = struct.unpack(">II", screenshot_bytes(name)[16:24])
    return (f'<img src="{e(name)}" alt="{e(alt)}" '
            f'width="{width // 2}" height="{height // 2}">')


@dataclass(frozen=True)
class Step:
    """One numbered removal step. ``text`` is the plain, unescaped step
    text. No step text holds a full installed path."""

    text: str


def _names(names: List[str]) -> str:
    """Write "the file a", "the files a and b" or "the files a, b and c"."""
    if len(names) == 1:
        return f"the file {names[0]}"
    return "the files " + ", ".join(names[:-1]) + " and " + names[-1]


def _folder_step(folder: str, middle: str, after: str = "") -> Step:
    parts = [texts.OPEN_FOLDER.format(folder=folder), middle, texts.TRASH]
    if after:
        parts.append(after)
    return Step(" ".join(parts))


def removal_steps(driver: Driver) -> List[Step]:
    """Return the removal steps: delete the printer, then one step per
    folder of ``installed`` in the order of first appearance."""
    driver_id = driver.id
    notes_folder = f"{NOTES_PARENT}{driver_id}/"
    prefix = f"Resurrect-{driver_id}-"

    folders: Dict[str, List[str]] = {}
    for entry in driver.data["installed"]:
        path = entry["path"]
        folder = posixpath.dirname(path) + "/"
        folders.setdefault(folder, []).append(path)

    steps = [Step(texts.REMOVE_PRINTER)]
    for folder, paths in folders.items():
        if folder == SETTINGS_FOLDER:
            for path in paths:
                if not posixpath.basename(path).startswith(prefix):
                    raise Stop("pages", f"the installed path {path} is in the "
                                        f"settings folder but does not start "
                                        f"with {prefix}")
            middle = texts.SELECT_PREFIX.format(count=len(paths), id=driver_id)
            steps.append(_folder_step(
                folder, middle, texts.COUNT_CHECK.format(count=len(paths))))
        elif folder == notes_folder:
            middle = texts.SELECT_FOLDER.format(id=driver_id)
            steps.append(_folder_step(NOTES_PARENT, middle))
        else:
            names = [posixpath.basename(path) for path in paths]
            middle = texts.SELECT_FILES.format(names=_names(names))
            if folder == FILTER_FOLDER:
                middle = f"{middle} {texts.FILTER_ICON}"
            steps.append(_folder_step(folder, middle))
    return steps


def _date(value: str) -> str:
    return texts.format_date(datetime.date.fromisoformat(value))


# Home_Page: in home.py, so that this file stays under 500 lines.
def home_page(drivers: Iterable[Driver], links: Mapping[str, str],
              iphone: bool = False) -> str:
    """The Home_Page, index.html (design, "Home_Page"); see home.py."""
    from resurrect.site import home
    return home.home_page(drivers, links, iphone)


# Model_Page.

def _quiet(_line: str) -> None:
    """A say() that prints nothing; the caller prints the left-out lines."""


def _shown(driver: Driver) -> reports_module.Shown:
    found = driver.reports
    if found is None:
        return reports_module.Shown(print_reports=[], removal_reports=[])
    return reports_module.shown(found, driver.data["package"]["sha256"],
                                driver.id, say=_quiet,
                                same_files_as=driver.data["package"].get("same_files_as", ()))


def _vendor_notes(driver: Driver, model_name: str) -> List[dict]:
    found = driver.reports
    if found is None:
        return []
    return [n for n in found.vendor_notes if n["model_name"] == model_name]


def _for_you(model_name: str) -> List[str]:
    """The FOR_YOU_HEADING box. It holds nothing else (design, "Model_Page")."""
    return ['<section class="card for-you">',
            f"<h2>{fill(texts.FOR_YOU_HEADING)}</h2>",
            p(fill(texts.FOR_YOU, model_name=e(model_name), macos=e(texts.MIN_MACOS))),
            "</section>"]


def tested_sentence(shown: reports_module.Shown, model_name: str) -> str:
    """The sentence of the tested line (Requirement 3.23), as plain text:
    PRINTED for the latest shown Print_Report of the model, else NOT_REPORTED."""
    report = reports_module.latest(shown.print_reports, model_name)
    if report is None:
        return texts.NOT_REPORTED
    return texts.PRINTED.format(major=texts.major(report["macos"]),
                                date=_date(report["date"]))


def _tested(driver: Driver, model_name: str,
            shown: reports_module.Shown) -> List[str]:
    """The tested line of Requirement 3.23, the macOS support line (3.3),
    then the Vendor_Notes (3.6), all outside the FOR_YOU_HEADING box."""
    sentence = e(tested_sentence(shown, model_name))
    label = f'<span class="tested-label">{fill(texts.TESTED_LABEL)}</span>'
    lines = [p(f"{label} {sentence}", "tested"),
             p(fill(texts.MACOS_SUPPORT if shown.print_reports
                    else texts.MACOS_SUPPORT_UNINSTALLED, macos=e(texts.MIN_MACOS)),
               "macos-support")]
    for note in _vendor_notes(driver, model_name):
        lines.append(p(fill(texts.VENDOR_NOTE,
                            sentence=span("vendor-note", note["sentence"]),
                            date=e(_date(note["checked"]))), "note"))
    return lines


def _download(driver: Driver, links: Mapping[str, str],
              model_name: str = "") -> List[str]:
    """The download button and DOWNLOAD_LINE, the only line under it
    (Requirement 3.20)."""
    package = driver.data["package"]
    template = (texts.DOWNLOAD_LINE_NOTARIZED if texts.notarized(package)
                else texts.DOWNLOAD_LINE)
    line = fill(template, file=e(package["file"]),
                size=e(texts.format_size(package["size"])))
    return (['<div class="get">',
             link(via(links[package["file"]], slug(model_name)),
                  fill(texts.DOWNLOAD_BUTTON), "download"),
             p(line)]
            + downloads.line(texts.MODEL_DOWNLOADS, [package["file"]])
            + badge(slug(model_name))
            + ["</div>"])


def _install(driver: Driver, model: dict) -> List[str]:
    file_html = e(driver.data["package"]["file"])
    use_span = span("use-name", model["use_name"])
    use_html = e(model["use_name"])
    by_hand = fold(fill(texts.BY_HAND_SUMMARY),
                   ol(fill(s, use_name=use_html)
                      for s in texts.CHOOSE_BY_HAND_STEPS))
    notarized = texts.notarized(driver.data["package"])
    steps = texts.INSTALL_STEPS_NOTARIZED if notarized else texts.INSTALL_STEPS
    # The screenshots show the blocked unsigned package; a notarized one is
    # not blocked, so they are left out (package-signing 5.1).
    images = {} if notarized else {(step, sub): _image(name, alt)
                                   for step, sub, name, alt in SCREENSHOTS}
    items: List[str] = []
    for number, (step, subs) in enumerate(steps, start=1):
        parts = [f'<span class="step">{fill(step)}</span>']
        if number == 1:
            parts.append(p(fill(texts.WHY_OPENS if notarized else texts.WHY_BLOCKED)))
        if subs:
            sub_items = []
            for sub_number, s in enumerate(subs, start=1):
                item = fill(s, file=file_html, use_name=use_span)
                if (number, sub_number) in images:
                    item += "\n" + images[(number, sub_number)]
                sub_items.append(item)
            parts.extend(ol(sub_items))
        if number == 2:
            parts.extend(by_hand)
        items.append("\n".join(parts))
    # id="install" is the anchor the Result_Card download leads to (2.18).
    return [f'<p class="bin-note" id="install">{fill(texts.BIN_NOTE)}</p>'] + ol(items, "steps")


def _not_done(iphone: bool = False) -> List[str]:
    if iphone:
        text = fill(texts.NOT_DONE_IPHONE,
                    link=link("iphone.html", fill(texts.IPHONE_LINK), "iphone-link"))
    else:
        text = fill(texts.NOT_DONE)
    return ['<section class="card">', f"<h2>{fill(texts.NOT_DONE_HEADING)}</h2>",
            p(text), "</section>"]


def _removal(driver: Driver, shown: reports_module.Shown) -> List[str]:
    report = reports_module.latest(shown.removal_reports)
    if report is None:
        sentence = fill(texts.REMOVAL_UNTRIED)
    else:
        sentence = fill(texts.REMOVAL_TRIED,
                        major=e(texts.major(report["macos"])),
                        date=e(_date(report["date"])))
    steps = removal_steps(driver)
    summary = fill(texts.REMOVAL_SUMMARY, count=e(len(steps)))
    return (['<section class="removal">',
             f"<h2>{fill(texts.REMOVAL_HEADING)}</h2>", p(sentence)]
            + fold(summary, ol(e(step.text) for step in steps)
                   + [p(fill(texts.REMOVAL_LEFT))])
            + ["</section>"])


def _file_facts(label_html: str, facts: dict) -> List[str]:
    sha = span("sha256", facts["sha256"], "code")
    return [p(label_html), "<ul>",
            f"<li>{fill(texts.TECH_SIZE, size=e(texts.format_size(facts['size'])))}</li>",
            f"<li>{fill(texts.SHA256_LINE, sha256=sha)}</li>", "</ul>"]


def _maker_fix(model: dict) -> List[str]:
    """The maker-fix line of Requirement 3.26, or nothing."""
    reason = model["maker_fix_reason"]
    if reason is None:
        return []
    label = f'<span class="maker-fix-label">{fill(texts.MAKER_FIX_LABEL)}</span>'
    return [p(f"{label} {span('maker-fix', reason)}", "maker-fix-line")]


def _technical(driver: Driver, model: dict,
               links: Mapping[str, str]) -> List[str]:
    info = driver.data["driver"]
    package = driver.data["package"]
    archive = driver.data["source_archive"]
    installed = [entry["path"] for entry in driver.data["installed"]]
    commit = link(info["commit_url"], e(info["commit"]))
    source = fill(texts.SOURCE_LINK_TEXT, link=fill(texts.SOURCE_LINK),
                  size=e(texts.format_size(archive["size"])))
    note = f"<code>{e(f'{NOTES_PARENT}{driver.id}/SOURCE.txt')}</code>"
    # The source link is the first item of the Fold and the only link to
    # the Source_Archive on the page (Requirement 3.24); the build link is
    # the last item (3.25).
    # Driver_Notes first, each once (Requirement 3.27).
    notes = driver.reports.driver_notes if driver.reports is not None else []
    body = [span("driver-note", n["sentence"], "p") for n in notes]
    body += [
        p(link(links[archive["file"]], source, "source-link")),
        p(fill(texts.DRIVER_LINE, name=e(info["name"]))),
        p(fill(texts.CREDIT_LINE, credit=e(info["credit"]))),
        p(fill(texts.LICENCE_LINE, licence=e(info["licence"]["spdx"]))),
    ]
    body.extend(_maker_fix(model))
    body.append(p(fill(texts.COMMIT_LINE, commit=commit)))
    body.extend(_file_facts(fill(texts.TECH_PACKAGE, file=e(package["file"])),
                            package))
    body.extend(_file_facts(fill(texts.TECH_ARCHIVE, file=e(archive["file"])),
                            archive))
    body.append(f"<h3>{fill(texts.FILES_HEADING, count=e(len(installed)))}</h3>")
    body.append('<ul class="paths">')
    body.extend(span("path", path, "li") for path in installed)
    body.append("</ul>")
    body.append(p(fill(texts.SOURCE_NOTE, path=note)))
    body.append(p(link(BUILD, fill(texts.MODEL_BUILD_LINK), "build-link"),
                  "build-model"))
    return fold(fill(texts.TECH_SUMMARY), body, "tech")


def model_page(driver: Driver, model: dict, links: Mapping[str, str],
               iphone: bool = False) -> str:
    """The Model_Page of one model of driver, <slug>.html. ``model`` is an
    entry of the Data_File ``models`` list. ``links`` maps a file name to
    its href (design, "Release links")."""
    name = model["model_name"]
    shown = _shown(driver)
    main = [
        "<nav>",
        link(HOME, fill(texts.SITE_NAME)),
        span("crumb", model["manufacturer"]),
        "</nav>",
        f"<h1>{fill(texts.MODEL_HEADING, model_name=e(name))}</h1>",
    ]
    if driver.data["development_build"]:
        main.append(development())
    main.extend(_for_you(name))
    main.extend(_tested(driver, name, shown))
    main.extend(_download(driver, links, name))
    main.extend(_install(driver, model))
    main.extend(_not_done(iphone))
    main.extend(_removal(driver, shown))
    main.extend(_technical(driver, model, links))
    return page(fill(texts.MODEL_TITLE, model_name=e(name)), e(name), main,
                script=False,
                description_html=fill(texts.MODEL_DESCRIPTION, model_name=e(name)))


# Build_Page.

def build_page(repository: Optional[str]) -> str:
    """The Build_Page, build-it-yourself.html (design, "Build_Page"). It is
    a function of ``repository`` only. The Repository_URL is linked as
    written; it was checked by the --repository type function and is
    checked here again with is_https."""
    if repository is None:
        first = fill(texts.BUILD_NO_REPO)
        power = fill(texts.BUILD_NO_REPO)
    else:
        if not is_https(repository):
            raise Stop("pages", f"the repository {repository} is not an "
                                "https:// URL with a host name")
        first = fill(texts.BUILD_STEP_REPO,
                     link=link(repository, e(repository)))
        power_url = repository.rstrip("/") + texts.POWER_PATH
        power = fill(texts.POWER_LINK, link=link(power_url, e(power_url)))
    main = ([f"<h1>{fill(texts.BUILD_HEADING)}</h1>",
             p(fill(texts.BUILD_INTRO)),
             f"<h2>{fill(texts.BUILD_FOR_HEADING)}</h2>",
             "<ul>",
             f"<li>{fill(texts.BUILD_CASE_OWN)}</li>",
             f"<li>{fill(texts.BUILD_CASE_NEW)}</li>",
             "</ul>",
             f"<h2>{fill(texts.BUILD_HOW_HEADING)}</h2>"]
            + ol([first, fill(texts.BUILD_STEP_README)])
            + [p(fill(texts.BUILD_POWER)), p(power, "power-link")])
    return page(fill(texts.BUILD_TITLE), fill(texts.BUILD_HEADING), main,
                script=False, description_html=fill(texts.BUILD_DESCRIPTION))
