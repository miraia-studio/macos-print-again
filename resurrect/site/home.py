"""The Home_Page, index.html (design, "Home_Page").

In order: the First_Screen (headline, lead, search block, quiet line, and
the Outcome_Picture), How it works, every printer on the list, Good to
know, who makes this, what other people report, and the Build_Block.

Every value from a Data_File or Reports_File goes through
``html.escape(value, quote=True)`` (layout.e); fixed texts go through
layout.fill. Each model's item in its brand Fold carries the values the
search script shows in a Result_Card, as ``data-download`` (the href of
the Model_Page download button) and ``data-tested`` (the Model_Page tested
sentence). The script reads them from the page; it is never built from them.
"""
from __future__ import annotations

from typing import Dict, Iterable, List, Mapping

from resurrect.builder.errors import Stop
from resurrect.site import downloads, pages, texts
from resurrect.site import reports as reports_module
from resurrect.site.checks import is_https, slug
from resurrect.site.datafile import Driver
from resurrect.site.layout import (BUILD, development, e, fill, fold, link, p,
                                   page, span, badge)


def _first_screen(drivers: List[Driver]) -> List[str]:
    text = [f"<h1>{fill(texts.HOME_HEADING)}</h1>", p(fill(texts.HOME_LEAD))]
    if any(d.data["development_build"] for d in drivers):
        text.append(development())
    text.extend([
        '<div class="search" hidden>',
        f'<label for="q">{fill(texts.SEARCH_LABEL)}</label>',
        f'<p class="field-help" id="q-help">{fill(texts.SEARCH_HELP)}</p>',
        '<div class="find-row">',
        f'<input id="q" type="search" placeholder="{e(texts.SEARCH_PLACEHOLDER)}"'
        ' autocomplete="off" aria-describedby="q-help">',
        '<button type="button" class="download find-button" id="find">'
        f"{fill(texts.FIND_BUTTON)}</button>",
        "</div>",
        "</div>",
        p(fill(texts.SEARCH_HINT), "search-hint"),
        f'<p class="search-none" hidden>{fill(texts.SEARCH_NONE)}</p>',
        '<p class="result-count" id="result-count" aria-live="polite"></p>',
        '<div id="results"></div>',
        p(fill(texts.QUIET_FACTS, macos=e(texts.MIN_MACOS)), "quiet-facts"),
    ])
    text.extend(downloads.line(texts.HOME_DOWNLOADS,
                               [d.data["package"]["file"] for d in drivers]))
    text.extend(badge("total"))
    lines = '<span class="sheet-line"></span>' * 7
    printed = ('<div class="sheet" aria-hidden="true">'
               '<span class="mark sheet-mark"></span>'
               f'<span class="sheet-line sheet-title"></span>{lines}</div>')
    picture = [
        '<figure class="outcome">',
        '<div class="outcome-sheets">',
        '<div class="outcome-item"><div class="sheet" aria-hidden="true"></div>'
        f'<span class="sheet-caption">{fill(texts.SHEET_NOW)}</span></div>',
        '<span class="outcome-arrow" aria-hidden="true">&rarr;</span>',
        f'<div class="outcome-item">{printed}'
        f'<span class="sheet-caption">{fill(texts.SHEET_AFTER)}</span></div>',
        "</div>",
        f"<figcaption>{fill(texts.OUTCOME_CAPTION)}</figcaption>",
        "</figure>",
    ]
    return (['<div class="offer">', '<div class="offer-text">'] + text
            + ["</div>"] + picture + ["</div>"])


def _how() -> List[str]:
    items = [f"<li><strong>{fill(title)}</strong> <span>{fill(text)}</span></li>"
             for title, text in texts.HOW_STEPS]
    return (['<section class="how">', f"<h2>{fill(texts.HOW_HEADING)}</h2>",
             '<ol class="how-list">'] + items + ["</ol>", "</section>"])


def _brands(drivers: List[Driver], links: Mapping[str, str]) -> List[str]:
    """One closed brand Fold per manufacturer (Requirement 2.6): summary
    BRAND_SUMMARY with the number of served models, then the model links
    in model_name order, ties by driver id. Each item carries data-download
    and data-tested (2.18). No Fold and no item carries hidden (4.10)."""
    groups: Dict[str, List[tuple]] = {}
    for driver in drivers:
        shown = pages._shown(driver)
        download = links[driver.data["package"]["file"]]
        for model in driver.data["models"]:
            name = model["model_name"]
            groups.setdefault(model["manufacturer"], []).append(
                (name, driver.id, download, pages.tested_sentence(shown, name)))
    lines: List[str] = []
    for manufacturer in sorted(groups, key=lambda m: (m.casefold(), m)):
        models = sorted(groups[manufacturer])
        summary = fill(texts.BRAND_SUMMARY, manufacturer=e(manufacturer),
                       count=e(len(models)))
        items = [f'<li data-download="{e(download)}" data-tested="{e(tested)}">'
                 f"{link(slug(name) + '.html', e(name), 'model-name')}</li>"
                 for name, _driver_id, download, tested in models]
        lines.extend(fold(summary, ['<ul class="model-list">'] + items
                          + ["</ul>"], "brand"))
    return lines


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


def _models(drivers: List[Driver], links: Mapping[str, str]) -> List[str]:
    return (['<section class="model-lists">',
             f"<h2>{fill(texts.MODELS_HEADING)}</h2>"]
            + _brands(drivers, links) + _excluded(drivers) + ["</section>"])


def printed_point(drivers: List[Driver]) -> str:
    """The first Good_To_Know point (Requirement 2.19), as HTML: from the
    shown Print_Reports of all drivers, each model once, with the major
    macOS version of its latest shown report."""
    found: Dict[str, str] = {}
    for driver in drivers:
        shown = pages._shown(driver)
        for report in shown.print_reports:
            name = report["model_name"]
            latest = reports_module.latest(shown.print_reports, name)
            found[name] = texts.major(latest["macos"])
    names = sorted(found)
    if not names:
        return fill(texts.GOOD_PRINTED_NONE)
    if len(names) == 1:
        return fill(texts.GOOD_PRINTED_ONE, model=e(names[0]),
                    major=e(found[names[0]]))
    items = "; ".join(fill(texts.GOOD_PRINTED_ITEM, model=e(n), major=e(found[n]))
                      for n in names)
    return fill(texts.GOOD_PRINTED_MANY, count=e(len(names)), models=items)


def _good(drivers: List[Driver]) -> List[str]:
    points = [printed_point(drivers), fill(texts.GOOD_MACS),
              fill(texts.GOOD_ONLY_PRINTING)]
    return (['<section class="card good">', f"<h2>{fill(texts.GOOD_HEADING)}</h2>",
             "<ul>"] + [f"<li>{x}</li>" for x in points] + ["</ul>", "</section>"])


def _maker(drivers: List[Driver]) -> List[str]:
    """Who makes this (Requirement 2.8): MAKER_TEXT, then each driver's name
    and credit, with its licence and source URL in a Fold, each once."""
    lines = ['<section class="maker">', f"<h2>{fill(texts.MAKER_HEADING)}</h2>",
             p(fill(texts.MAKER_TEXT))]
    for driver in drivers:
        info = driver.data["driver"]
        source = link(info["source"], e(info["source"]))
        body = [p(fill(texts.LICENCE_LINE, licence=e(info["licence"]["spdx"]))),
                p(fill(texts.SOURCE_LINE, source=source))]
        lines.extend(['<div class="credit">',
                      p(fill(texts.DRIVER_CREDIT, name=e(info["name"]),
                             credit=e(info["credit"])))]
                     + fold(fill(texts.CREDIT_FOLD), body) + ["</div>"])
    lines.append("</section>")
    return lines


def _familiar() -> List[str]:
    """The Fold of Requirement 2.12: one item per FAMILIAR_ITEMS entry, its
    source and date as a link when it has a URL, else as plain text; then
    FAMILIAR_NOTE. A URL that fails is_https is a stop, so a wrong constant
    can never reach a page."""
    items = []
    for text, source, date, url in texts.FAMILIAR_ITEMS:
        where = fill(texts.FAMILIAR_SOURCE, source=e(source), date=e(date))
        if url is not None:
            if not is_https(url):
                raise Stop("pages", f"the familiar item URL {url} is not an "
                                    "https:// URL with a host name")
            where = link(url, where)
        items.append(f'<li>{e(text)} <span class="familiar-source">{where}'
                     "</span></li>")
    body = (["<ul>"] + items + ["</ul>"]
            + [p(fill(texts.FAMILIAR_NOTE), "familiar-note")])
    return fold(fill(texts.FAMILIAR_HEADING), body, "familiar")


def _build_block() -> List[str]:
    """The Build_Block of Requirement 2.13, last on the page and the only
    link from the Home_Page to the Build_Page (9.5). No button."""
    return ['<section class="card build-block">',
            f"<h2>{fill(texts.HOME_BUILD_HEADING)}</h2>",
            p(fill(texts.HOME_BUILD_TEXT)),
            p(link(BUILD, fill(texts.HOME_BUILD_LINK), "build-link")),
            "</section>"]


def _iphone_block() -> List[str]:
    """A link to the iPhone page, only when that page is written."""
    return ['<section class="card iphone-block">',
            f"<h2>{fill(texts.IPHONE_LINK)}</h2>",
            p(fill(texts.HOME_IPHONE_TEXT)),
            p(link("iphone.html", fill(texts.IPHONE_LINK), "iphone-link")),
            "</section>"]


def home_page(drivers: Iterable[Driver], links: Mapping[str, str],
              iphone: bool = False) -> str:
    """The Home_Page. ``links`` maps each Package file name to the href of
    its download button, as on the Model_Pages."""
    ordered = sorted(drivers, key=lambda d: d.id)
    main = (_first_screen(ordered) + _how() + _models(ordered, links)
            + _good(ordered) + _maker(ordered) + _familiar()
            + (_iphone_block() if iphone else []) + _build_block())
    return page(fill(texts.HOME_TITLE), fill(texts.SITE_NAME), main,
                script=True, description_html=fill(texts.HOME_DESCRIPTION))
