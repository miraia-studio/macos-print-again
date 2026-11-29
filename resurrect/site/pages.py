"""The pages of the website.

``removal_steps`` builds the removal steps of a Model_Page from the
Data_File ``installed`` list, as in the design's "Removal steps".
Values stay unescaped there; the page code escapes them when it renders.

``home_page`` and ``model_page`` render the pages as in the design's
"Pages". Every value from a Data_File or Reports_File goes through
``html.escape(value, quote=True)``. The fixed texts come from texts.py and
are escaped too, because some hold ``&``, ``>`` or ``"``.

The shown reports are chosen here with ``reports.shown`` and a ``say``
that prints nothing. The lines for left-out reports are printed once, by
the caller in step ``reports``; the pages never print.
"""
from __future__ import annotations

import datetime
import html
import posixpath
import string
from dataclasses import dataclass
from typing import Dict, Iterable, List, Mapping, Optional, Tuple

from resurrect.builder.errors import Stop
from resurrect.site import reports as reports_module
from resurrect.site import texts
from resurrect.site.checks import slug
from resurrect.site.datafile import Driver

SETTINGS_FOLDER = "/Library/Printers/PPDs/Contents/Resources/"
NOTES_PARENT = "/Library/Printers/Resurrect/"


@dataclass(frozen=True)
class Step:
    """One numbered removal step.

    ``text`` is the plain, unescaped step text. ``paths`` are installed
    paths to show in a list below the step; empty for most steps."""

    text: str
    paths: Tuple[str, ...] = ()


def _names(names: List[str]) -> str:
    """Write "the file a", "the files a and b" or "the files a, b and c"."""
    if len(names) == 1:
        return f"the file {names[0]}"
    return "the files " + ", ".join(names[:-1]) + " and " + names[-1]


def _folder_step(folder: str, middle: str, paths: Tuple[str, ...] = ()) -> Step:
    text = " ".join((texts.OPEN_FOLDER.format(folder=folder), middle, texts.TRASH))
    return Step(text, paths)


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
            steps.append(_folder_step(folder, middle, tuple(paths)))
        elif folder == notes_folder:
            middle = texts.SELECT_FOLDER.format(id=driver_id)
            steps.append(_folder_step(NOTES_PARENT, middle))
        else:
            names = [posixpath.basename(path) for path in paths]
            middle = texts.SELECT_FILES.format(names=_names(names))
            steps.append(_folder_step(folder, middle))
    return steps


# Rendering.

STYLESHEET = """\
body {
  font-family: -apple-system, "Helvetica Neue", Helvetica, Arial, sans-serif;
  font-size: 1.05rem;
  line-height: 1.5;
  color: #1d1d1f;
  background: #ffffff;
  max-width: 44rem;
  margin: 0 auto;
  padding: 1.5rem 1rem 3rem;
}
h1 { font-size: 1.8rem; line-height: 1.25; }
h2 { font-size: 1.35rem; margin-top: 2rem; }
h3 { font-size: 1.1rem; margin-top: 1.5rem; }
li { margin: 0.4rem 0; }
code, .path { font-family: Menlo, Monaco, monospace; font-size: 0.9rem; }
.sha256 { word-break: break-all; }
.path { word-break: break-all; }
.development {
  border: 2px solid #b00020;
  color: #b00020;
  padding: 0.5rem 0.75rem;
  font-weight: bold;
}
a { color: #0645ad; }
"""

_FORMATTER = string.Formatter()


def _e(value: object) -> str:
    """Escape one value for HTML text or an attribute value."""
    return html.escape(str(value), quote=True)


def _fill(template: str, **fragments: str) -> str:
    """Fill a fixed text from texts.py. The literal parts are escaped; each
    placeholder is replaced by its fragment, which is HTML the caller made
    from escaped values."""
    parts: List[str] = []
    for literal, name, _spec, _conv in _FORMATTER.parse(template):
        parts.append(html.escape(literal, quote=True))
        if name is not None:
            parts.append(fragments[name])
    return "".join(parts)


def _span(cls: str, value: object, tag: str = "span") -> str:
    """An element of class cls that holds the escaped value and nothing else."""
    return f'<{tag} class="{cls}">{_e(value)}</{tag}>'


def _link(href: str, text_html: str, cls: Optional[str] = None) -> str:
    attr = f' class="{cls}"' if cls else ""
    return f'<a href="{_e(href)}"{attr}>{text_html}</a>'


def _page(title: str, body: Iterable[str]) -> str:
    lines = [
        "<!DOCTYPE html>",
        '<html lang="en">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>{title}</title>",
        '<link rel="stylesheet" href="style.css">',
        "</head>",
        "<body>",
    ]
    lines.extend(body)
    lines.extend(["</body>", "</html>", ""])
    return "\n".join(lines)


def _development(driver: Driver) -> List[str]:
    if driver.data["development_build"]:
        return [f'<p class="development">{_fill(texts.DEVELOPMENT)}</p>']
    return []


def _date(value: str) -> str:
    return texts.format_date(datetime.date.fromisoformat(value))


def _ol(items: Iterable[str]) -> List[str]:
    """One <ol> with each item, already HTML, as its own <li>."""
    return ["<ol>"] + [f"<li>{item}</li>" for item in items] + ["</ol>"]


def _path_list(paths: Iterable[str]) -> List[str]:
    return (["<ul>"] + [f"<li>{_span('path', p, 'code')}</li>" for p in paths]
            + ["</ul>"])


# Home_Page.

def _home_driver(driver: Driver) -> List[str]:
    info = driver.data["driver"]
    lines = [
        "<section>",
        f"<h2>{_e(info['name'])}</h2>",
    ]
    lines.extend(_development(driver))
    lines.append(f"<p>{_fill(texts.CREDIT_LINE, credit=_e(info['credit']))}</p>")
    lines.append(f"<p>{_fill(texts.LICENCE_LINE, licence=_e(info['licence']['spdx']))}</p>")
    source = _link(info["source"], _e(info["source"]))
    lines.append(f"<p>{_fill(texts.SOURCE_LINE, source=source)}</p>")
    lines.append(f"<h3>{_fill(texts.MODELS_HEADING)}</h3>")
    lines.append("<ul>")
    models = sorted(driver.data["models"], key=lambda m: m["model_name"])
    for model in models:
        name = model["model_name"]
        href = slug(name) + ".html"
        lines.append(f"<li>{_link(href, _e(name), 'model-name')}</li>")
    lines.append("</ul>")
    excluded = driver.data["excluded"]
    if excluded:
        lines.append(f"<h3>{_fill(texts.EXCLUDED_HEADING)}</h3>")
        lines.append("<ul>")
        for entry in excluded:
            lines.append(f"<li>{_span('model-name', entry['model_name'])}: "
                         f"{_span('reason', entry['reason'])}</li>")
        lines.append("</ul>")
    lines.append("</section>")
    return lines


def home_page(drivers: Iterable[Driver], links: Mapping[str, str]) -> str:
    """The Home_Page, index.html. ``links`` is not used on this page; it is
    taken so both page functions have the same inputs."""
    del links
    body = [
        f"<h1>{_fill(texts.HOME_TITLE)}</h1>",
        f"<p>{_fill(texts.HOME_INTRO)}</p>",
    ]
    for driver in sorted(drivers, key=lambda d: d.id):
        body.extend(_home_driver(driver))
    return _page(_fill(texts.HOME_TITLE), body)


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


def _report_section(driver: Driver, model_name: str,
                    shown: reports_module.Shown) -> List[str]:
    report = reports_module.latest(shown.print_reports, model_name)
    if report is None:
        sentence = _fill(texts.NOT_REPORTED)
    else:
        sentence = _fill(texts.PRINTED, major=_e(texts.major(report["macos"])),
                         date=_e(_date(report["date"])))
    lines = ["<section>", f"<p>{sentence}</p>"]
    for note in _vendor_notes(driver, model_name):
        text = _fill(texts.VENDOR_NOTE,
                     sentence=_span("vendor-note", note["sentence"]),
                     date=_e(_date(note["checked"])))
        lines.append(f"<p>{text}</p>")
    lines.append("</section>")
    return lines


def _download(label: str, facts: dict, links: Mapping[str, str]) -> List[str]:
    name = facts["file"]
    link = _link(links[name], _e(name))
    sha = _span("sha256", facts["sha256"], "code")
    return [
        f"<p>{_fill(label, link=link)}</p>",
        "<ul>",
        f"<li>{_fill(texts.SIZE_LINE, size=_e(facts['size']))}</li>",
        f"<li>{_fill(texts.SHA256_LINE, sha256=sha)}</li>",
        "</ul>",
    ]


def _download_section(driver: Driver, links: Mapping[str, str]) -> List[str]:
    lines = ["<section>", f"<h2>{_fill(texts.DOWNLOAD_HEADING)}</h2>"]
    lines.extend(_download(texts.PACKAGE_LABEL, driver.data["package"], links))
    lines.extend(_download(texts.ARCHIVE_LABEL, driver.data["source_archive"],
                           links))
    lines.append(f"<p>{_fill(texts.MACOS_SUPPORT)}</p>")
    lines.append("</section>")
    return lines


def _install_section(driver: Driver) -> List[str]:
    file_html = _e(driver.data["package"]["file"])
    steps = [_fill(step, file=file_html) for step in texts.OPEN_ANYWAY_STEPS]
    return (["<section>", f"<h2>{_fill(texts.INSTALL_HEADING)}</h2>"]
            + _ol(steps) + ["</section>"])


def _add_printer_section(model: dict) -> List[str]:
    use_html = _e(model["use_name"])
    line = _fill(texts.USE_NAME_LINE, use_name=_span("use-name", model["use_name"]))
    lines = ["<section>", f"<h2>{_fill(texts.ADD_PRINTER_HEADING)}</h2>",
             f"<p>{line}</p>"]
    lines.extend(_ol(_fill(s, use_name=use_html) for s in texts.ADD_PRINTER_STEPS))
    lines.append(f"<h3>{_fill(texts.BY_HAND_HEADING)}</h3>")
    lines.extend(_ol(_fill(s, use_name=use_html)
                     for s in texts.CHOOSE_BY_HAND_STEPS))
    lines.append("</section>")
    return lines


def _not_done_section() -> List[str]:
    return ["<section>", f"<h2>{_fill(texts.NOT_DONE_HEADING)}</h2>",
            f"<p>{_fill(texts.NOT_DONE)}</p>", "</section>"]


def _source_section(driver: Driver) -> List[str]:
    info = driver.data["driver"]
    commit = _link(info["commit_url"], _e(info["commit"]))
    return [
        "<section>",
        f"<h2>{_fill(texts.SOURCE_HEADING)}</h2>",
        f"<p>{_fill(texts.DRIVER_LINE, name=_e(info['name']))}</p>",
        f"<p>{_fill(texts.CREDIT_LINE, credit=_e(info['credit']))}</p>",
        f"<p>{_fill(texts.LICENCE_LINE, licence=_e(info['licence']['spdx']))}</p>",
        f"<p>{_fill(texts.COMMIT_LINE, commit=commit)}</p>",
        "</section>",
    ]


def _removal_section(driver: Driver, shown: reports_module.Shown) -> List[str]:
    report = reports_module.latest(shown.removal_reports)
    if report is None:
        sentence = _fill(texts.REMOVAL_UNTRIED)
    else:
        sentence = _fill(texts.REMOVAL_TRIED,
                         major=_e(texts.major(report["macos"])),
                         date=_e(_date(report["date"])))
    lines = ["<section>", f"<h2>{_fill(texts.REMOVAL_HEADING)}</h2>",
             f"<p>{sentence}</p>", "<ol>"]
    for step in removal_steps(driver):
        if step.paths:
            lines.append(f"<li>{_e(step.text)}")
            lines.extend(_path_list(step.paths))
            lines.append("</li>")
        else:
            lines.append(f"<li>{_e(step.text)}</li>")
    lines.append("</ol>")
    lines.append(f"<h3>{_fill(texts.INSTALLED_HEADING)}</h3>")
    lines.extend(_path_list(entry["path"] for entry in driver.data["installed"]))
    note = f"{NOTES_PARENT}{driver.id}/SOURCE.txt"
    lines.append(f"<p>{_fill(texts.SOURCE_NOTE, path=_span('path', note, 'code'))}</p>")
    lines.append("</section>")
    return lines


def model_page(driver: Driver, model: dict, links: Mapping[str, str]) -> str:
    """The Model_Page of one model of driver, <slug>.html. ``model`` is an
    entry of the Data_File ``models`` list. ``links`` maps a file name to
    its href (design, "Release links")."""
    name = model["model_name"]
    shown = _shown(driver)
    body = [f"<h1>{_span('model-name', name)}</h1>"]
    body.extend(_development(driver))
    body.extend(_report_section(driver, name, shown))
    body.extend(_download_section(driver, links))
    body.extend(_install_section(driver))
    body.extend(_add_printer_section(model))
    body.extend(_not_done_section())
    body.extend(_source_section(driver))
    body.extend(_removal_section(driver, shown))
    return _page(_fill(texts.MODEL_TITLE, model_name=_e(name)), body)
