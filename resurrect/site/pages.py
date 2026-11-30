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
from resurrect.site import texts
from resurrect.site.checks import is_https, slug
from resurrect.site.datafile import Driver
from resurrect.site.layout import (BUILD, HOME, development, e, fill, fold,
                                   link, ol, p, page, span)
from resurrect.site.style import STYLESHEET

__all__ = ["Step", "removal_steps", "home_page", "model_page", "build_page",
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
    (2, 3, "screenshot-add-printer.png", texts.ALT_ADD_PRINTER),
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


# Home_Page.

def _hero(drivers: List[Driver]) -> List[str]:
    lines = ['<div class="hero">',
             f"<h1>{fill(texts.HOME_HEADING)}</h1>",
             p(fill(texts.HOME_PROBLEM))]
    if any(d.data["development_build"] for d in drivers):
        lines.append(development())
    lines.extend([
        '<div class="search" hidden>',
        f'<label for="q">{fill(texts.SEARCH_LABEL)}</label>',
        f'<input id="q" type="search" placeholder="{e(texts.SEARCH_PLACEHOLDER)}"'
        ' autocomplete="off">',
        "</div>",
        p(fill(texts.SEARCH_HINT), "search-hint"),
        '<p class="search-none" hidden>' + fill(texts.SEARCH_NONE) + "</p>",
        "</div>",
    ])
    return lines


def _familiar() -> List[str]:
    """The familiar section of Requirement 2.12: one item per FAMILIAR_ITEMS
    entry, its source and date as a link when it has a URL, else as plain
    text; then FAMILIAR_NOTE. A URL that fails is_https is a stop, so a
    wrong constant can never reach a page."""
    lines = ['<section class="familiar">',
             f"<h2>{fill(texts.FAMILIAR_HEADING)}</h2>", "<ul>"]
    for text, source, date, url in texts.FAMILIAR_ITEMS:
        where = fill(texts.FAMILIAR_SOURCE, source=e(source), date=e(date))
        if url is not None:
            if not is_https(url):
                raise Stop("pages", f"the familiar item URL {url} is not an "
                                    "https:// URL with a host name")
            where = link(url, where)
        lines.append(f'<li>{e(text)} <span class="familiar-source">{where}'
                     "</span></li>")
    lines.extend(["</ul>", p(fill(texts.FAMILIAR_NOTE)), "</section>"])
    return lines


def _brands(drivers: List[Driver]) -> List[str]:
    """One closed brand Fold per manufacturer (Requirement 2.6): summary
    BRAND_SUMMARY with the number of served models, then the model links
    in model_name order, ties by driver id. No Fold and no item carries
    hidden in the HTML (4.10)."""
    groups: Dict[str, List[tuple]] = {}
    for driver in drivers:
        for model in driver.data["models"]:
            groups.setdefault(model["manufacturer"], []).append(
                (model["model_name"], driver.id))
    lines: List[str] = []
    for manufacturer in sorted(groups, key=lambda m: (m.casefold(), m)):
        models = sorted(groups[manufacturer])
        summary = fill(texts.BRAND_SUMMARY, manufacturer=e(manufacturer),
                       count=e(len(models)))
        items = [f"<li>{link(slug(name) + '.html', e(name), 'model-name')}</li>"
                 for name, _driver_id in models]
        lines.extend(fold(summary, ['<ul class="model-list">'] + items
                          + ["</ul>"], "brand"))
    return lines


def _build_block() -> List[str]:
    """The Build_Block of Requirement 2.13, a plain card and the only link
    from the Home_Page to the Build_Page (9.5). No button."""
    return ['<section class="card build-block">',
            f"<h2>{fill(texts.HOME_BUILD_HEADING)}</h2>",
            p(fill(texts.HOME_BUILD_TEXT)),
            p(link(BUILD, fill(texts.HOME_BUILD_LINK), "build-link")),
            "</section>"]


def _excluded(drivers: List[Driver]) -> List[str]:
    """The excluded-model Fold (Requirement 2.7): only entries with
    ``printer`` true. Entries with ``printer`` false are on no page (2.16)."""
    entries = [entry for driver in drivers for entry in driver.data["excluded"]
               if entry["printer"] is True]
    if not entries:
        return []
    items = [f"{span('model-name', x['model_name'])}: "
             f"{span('reason', x['reason'])}" for x in entries]
    summary = fill(texts.EXCLUDED_SUMMARY, count=e(len(entries)))
    return fold(summary, ["<ul>"] + [f"<li>{i}</li>" for i in items] + ["</ul>"],
                "excluded")


def _sources(drivers: List[Driver]) -> List[str]:
    """The small muted block at the bottom of the Home_Page (Requirement
    2.8): each driver's name, credit, licence and source URL, once."""
    lines = ['<section class="sources">',
             f"<h2>{fill(texts.SOURCES_HEADING)}</h2>"]
    for driver in drivers:
        info = driver.data["driver"]
        source = link(info["source"], e(info["source"]))
        lines.extend([
            f"<h3>{e(info['name'])}</h3>",
            p(fill(texts.CREDIT_LINE, credit=e(info["credit"]))),
            p(fill(texts.LICENCE_LINE, licence=e(info["licence"]["spdx"]))),
            p(fill(texts.SOURCE_LINE, source=source)),
        ])
    lines.append("</section>")
    return lines


def home_page(drivers: Iterable[Driver], links: Mapping[str, str]) -> str:
    """The Home_Page, index.html. ``links`` is not used on this page; it is
    taken so both page functions have the same inputs."""
    del links
    ordered = sorted(drivers, key=lambda d: d.id)
    main = (_hero(ordered) + _brands(ordered) + _build_block() + _familiar()
            + _excluded(ordered) + _sources(ordered))
    return page(fill(texts.HOME_TITLE), fill(texts.SITE_NAME), main,
                script=True)


# Model_Page.

def _quiet(_line: str) -> None:
    """A say() that prints nothing; the caller prints the left-out lines."""


def _shown(driver: Driver) -> reports_module.Shown:
    found = driver.reports
    if found is None:
        return reports_module.Shown(print_reports=[], removal_reports=[])
    return reports_module.shown(found, driver.data["package"]["sha256"],
                                driver.id, say=_quiet)


def _vendor_notes(driver: Driver, model_name: str) -> List[dict]:
    found = driver.reports
    if found is None:
        return []
    return [n for n in found.vendor_notes if n["model_name"] == model_name]


def _for_you(model_name: str) -> List[str]:
    """The FOR_YOU_HEADING box. It holds nothing else (design, "Model_Page")."""
    return ['<section class="card for-you">',
            f"<h2>{fill(texts.FOR_YOU_HEADING)}</h2>",
            p(fill(texts.FOR_YOU, model_name=e(model_name))),
            "</section>"]


def _tested(driver: Driver, model_name: str,
            shown: reports_module.Shown) -> List[str]:
    """The tested line of Requirement 3.23, the macOS support line (3.3),
    then the Vendor_Notes (3.6), all outside the FOR_YOU_HEADING box."""
    report = reports_module.latest(shown.print_reports, model_name)
    if report is None:
        sentence = fill(texts.NOT_REPORTED)
    else:
        sentence = fill(texts.PRINTED, major=e(texts.major(report["macos"])),
                        date=e(_date(report["date"])))
    label = f'<span class="tested-label">{fill(texts.TESTED_LABEL)}</span>'
    lines = [p(f"{label} {sentence}", "tested"),
             p(fill(texts.MACOS_SUPPORT), "macos-support")]
    for note in _vendor_notes(driver, model_name):
        lines.append(p(fill(texts.VENDOR_NOTE,
                            sentence=span("vendor-note", note["sentence"]),
                            date=e(_date(note["checked"]))), "note"))
    return lines


def _download(driver: Driver, links: Mapping[str, str]) -> List[str]:
    """The download button and DOWNLOAD_LINE, the only line under it
    (Requirement 3.20)."""
    package = driver.data["package"]
    line = fill(texts.DOWNLOAD_LINE, file=e(package["file"]),
                size=e(texts.format_size(package["size"])))
    return ['<div class="get">',
            link(links[package["file"]], fill(texts.DOWNLOAD_BUTTON),
                 "download"),
            p(line),
            "</div>"]


def _install(driver: Driver, model: dict) -> List[str]:
    file_html = e(driver.data["package"]["file"])
    use_span = span("use-name", model["use_name"])
    use_html = e(model["use_name"])
    by_hand = fold(fill(texts.BY_HAND_SUMMARY),
                   ol(fill(s, use_name=use_html)
                      for s in texts.CHOOSE_BY_HAND_STEPS))
    images = {(step, sub): _image(name, alt)
              for step, sub, name, alt in SCREENSHOTS}
    items: List[str] = []
    for number, (step, subs) in enumerate(texts.INSTALL_STEPS, start=1):
        parts = [f'<span class="step">{fill(step)}</span>']
        if number == 1:
            parts.append(p(fill(texts.WHY_BLOCKED)))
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
    return [p(fill(texts.BIN_NOTE), "bin-note")] + ol(items, "steps")


def _not_done() -> List[str]:
    return ['<section class="card">', f"<h2>{fill(texts.NOT_DONE_HEADING)}</h2>",
            p(fill(texts.NOT_DONE)), "</section>"]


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
    body = [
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


def model_page(driver: Driver, model: dict, links: Mapping[str, str]) -> str:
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
    main.extend(_download(driver, links))
    main.extend(_install(driver, model))
    main.extend(_not_done())
    main.extend(_removal(driver, shown))
    main.extend(_technical(driver, model, links))
    return page(fill(texts.MODEL_TITLE, model_name=e(name)), e(name), main,
                script=False)


# Build_Page.

def build_page(repository: Optional[str]) -> str:
    """The Build_Page, build-it-yourself.html (design, "Build_Page"). It is
    a function of ``repository`` only. The Repository_URL is linked as
    written; it was checked by the --repository type function and is
    checked here again with is_https."""
    if repository is None:
        first = fill(texts.BUILD_NO_REPO)
    else:
        if not is_https(repository):
            raise Stop("pages", f"the repository {repository} is not an "
                                "https:// URL with a host name")
        first = fill(texts.BUILD_STEP_REPO,
                     link=link(repository, e(repository)))
    main = ([f"<h1>{fill(texts.BUILD_HEADING)}</h1>",
             p(fill(texts.BUILD_INTRO)),
             f"<h2>{fill(texts.BUILD_FOR_HEADING)}</h2>",
             "<ul>",
             f"<li>{fill(texts.BUILD_CASE_OWN)}</li>",
             f"<li>{fill(texts.BUILD_CASE_NEW)}</li>",
             "</ul>",
             f"<h2>{fill(texts.BUILD_HOW_HEADING)}</h2>"]
            + ol([first, fill(texts.BUILD_STEP_README)])
            + [p(fill(texts.BUILD_POWER))])
    return page(fill(texts.BUILD_TITLE), fill(texts.BUILD_HEADING), main,
                script=False)
