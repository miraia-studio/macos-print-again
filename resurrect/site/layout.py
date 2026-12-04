"""The HTML helpers and the common frame of every page.

Split out of pages.py so that pages.py stays under 500 lines once the
Build_Page and the familiar section were added (tasks.md, task 10.5).

``page`` writes the common head with the Content-Security-Policy line, the
stylesheet link and the two icon links, the top row (the four-bar CSS mark,
SITE_NAME and SITE_LINE) and the macOS-window
card around <main> (design, "Pages" and "Look"). There is no footer: it
would hold nothing, because the drivers' credit is in the Home_Page sources
block and the Model_Page technical Fold.

Every value goes through ``html.escape(value, quote=True)``. The fixed
texts from texts.py are escaped too, because some hold ``&``, ``>`` or
``"``.
"""
from __future__ import annotations

import html
import string
from typing import Iterable, List, Optional

from resurrect.site import texts
from resurrect.site import checks

HOME = "index.html"
BUILD = "build-it-yourself.html"
SCRIPT_ELEMENT = '<script src="search.js" defer></script>'
# The stylesheet link and the two icon links of Requirement 4.12.
STYLESHEET_LINK = '<link rel="stylesheet" href="style.css">'
ICON_SVG_LINK = '<link rel="icon" href="icon.svg" type="image/svg+xml">'
ICON_PNG_LINK = '<link rel="icon" href="icon.png" type="image/png">'

_FORMATTER = string.Formatter()


def e(value: object) -> str:
    """Escape one value for HTML text or an attribute value."""
    return html.escape(str(value), quote=True)


def fill(template: str, **fragments: str) -> str:
    """Fill a fixed text from texts.py. The literal parts are escaped; each
    placeholder is replaced by its fragment, which is HTML the caller made
    from escaped values."""
    parts: List[str] = []
    for literal, name, _spec, _conv in _FORMATTER.parse(template):
        parts.append(html.escape(literal, quote=True))
        if name is not None:
            parts.append(fragments[name])
    return "".join(parts)


def span(cls: str, value: object, tag: str = "span") -> str:
    """An element of class cls that holds the escaped value and nothing else."""
    return f'<{tag} class="{cls}">{e(value)}</{tag}>'


def link(href: str, text_html: str, cls: Optional[str] = None) -> str:
    """The one writer of every <a> (Requirement 4.13). An https:// href
    opens in a new tab with target="_blank" and rel="noopener noreferrer";
    a relative href of the site carries neither attribute."""
    attr = f' class="{cls}"' if cls else ""
    tab = (' target="_blank" rel="noopener noreferrer"'
           if href.startswith("https://") else "")
    return f'<a{attr} href="{e(href)}"{tab}>{text_html}</a>'


# The download counter (worker/, Requirement 12). The Generator sets it for
# one run when --download-via is given; None links straight to the file.
DOWNLOAD_VIA: Optional[str] = None


def via(href: str, name: str) -> str:
    """The link of a "Download the installer" button: straight to ``href``,
    or through the download counter, which counts ``name`` and redirects."""
    if DOWNLOAD_VIA is None or not href.startswith("https://"):
        return href
    from urllib.parse import quote
    return f"{DOWNLOAD_VIA}/d/{quote(name, safe='')}?to={quote(href, safe='')}"


def badge(name: str) -> List[str]:
    """The live download count of ``name`` ("total" for every model) as an
    image from the download counter, or nothing without --download-badges."""
    if checks.BADGE_ORIGIN is None:
        return []
    return [f'<p class="downloads-line"><img src="{e(checks.BADGE_ORIGIN)}/badge/{e(name)}.svg" '
            f'alt="{e(fill(texts.BADGE_ALT))}" height="20"></p>']


def p(text_html: str, cls: Optional[str] = None) -> str:
    attr = f' class="{cls}"' if cls else ""
    return f"<p{attr}>{text_html}</p>"


def fold(summary_html: str, body: Iterable[str],
         cls: Optional[str] = None) -> List[str]:
    attr = f' class="{cls}"' if cls else ""
    return ([f"<details{attr}>", f"<summary>{summary_html}</summary>"]
            + list(body) + ["</details>"])


def ol(items: Iterable[str], cls: Optional[str] = None) -> List[str]:
    """One <ol> with each item, already HTML, as its own <li>."""
    attr = f' class="{cls}"' if cls else ""
    return [f"<ol{attr}>"] + [f"<li>{item}</li>" for item in items] + ["</ol>"]


def development() -> str:
    return p(fill(texts.DEVELOPMENT), "development")


def page(title_html: str, window_title_html: str, main: Iterable[str],
         script: bool, description_html: Optional[str] = None) -> str:
    """The common head, the top row, and <main> inside the window card.
    ``title_html`` fills {title} of PAGE_TITLE; {site} is SITE_NAME.
    ``window_title_html`` is the small grey text in the card's title bar."""
    full_title = fill(texts.PAGE_TITLE, title=title_html,
                      site=fill(texts.SITE_NAME))
    lines = [
        "<!DOCTYPE html>",
        '<html lang="en">',
        "<head>",
        '<meta charset="utf-8">',
        f'<meta http-equiv="Content-Security-Policy" content="{checks.current_csp()}">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>{full_title}</title>",
    ]
    if description_html:
        lines.append(f'<meta name="description" content="{description_html}">')
    lines += [
        STYLESHEET_LINK,
        ICON_SVG_LINK,
        ICON_PNG_LINK,
    ]
    if script:
        lines.append(SCRIPT_ELEMENT)
    lines.extend([
        "</head>",
        "<body>",
        '<header class="top">',
        link(HOME, '<span class="mark" aria-hidden="true"></span>'
             + fill(texts.SITE_NAME), "site-name"),
        f'<span class="site-line">{fill(texts.SITE_LINE)}</span>',
        "</header>",
        '<div class="window">',
        '<div class="titlebar" aria-hidden="true"><span class="dots"></span>'
        f'<span class="window-title">{window_title_html}</span></div>',
        "<main>",
    ])
    lines.extend(main)
    lines.extend(["</main>", "</div>", "</body>", "</html>", ""])
    return "\n".join(lines)
