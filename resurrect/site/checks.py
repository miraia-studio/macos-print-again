from __future__ import annotations
# Checks shared by the website generator.
#
# is_https() holds the one https rule used for driver.source,
# driver.commit_url, --release-base and --repository; is_repository() adds
# "no query, no fragment" for the two options. BANNED and find_banned() hold the
# Banned_Phrase list and its matching rule (design.md, "Banned_Phrase
# matching"). Nothing here runs an external command.
import re
from html.parser import HTMLParser
from typing import Any, Dict, Iterable, List, Optional, Tuple
from urllib.parse import urlsplit

from resurrect.builder.errors import Stop

# The Banned_Phrase list of the requirements glossary, in lower case, each
# with single spaces.
BANNED = (
    "no working driver",
    "offers no driver",
    "does not offer a driver",
    "doesn't offer a driver",
    "has no driver",
    "no driver exists",
    "no driver is available",
    "reverse engineer",
    "reverse-engineer",
)


def is_https(value: Any) -> bool:
    """True when value is text that starts with https:// and that urlsplit
    reads as scheme https with a non-empty host. This is the builder's rule
    (resurrect/builder/recipe.py); a host name is also required."""
    if not isinstance(value, str) or not value.startswith("https://"):
        return False
    try:
        parsed = urlsplit(value)
        host = parsed.hostname
    except ValueError:
        return False
    return parsed.scheme == "https" and bool(parsed.netloc) and bool(host)


def is_repository(value: Any) -> bool:
    """True when is_https(value) holds and the value has no query and no
    fragment. A bare ? or # counts as a query or a fragment. This is the
    rule of --repository and --release-base (design, "Release links")."""
    if not is_https(value) or "?" in value or "#" in value:
        return False
    parts = urlsplit(value)
    return parts.query == "" and parts.fragment == ""


def find_banned(text: str) -> Optional[str]:
    """The first entry of BANNED found in text after each run of whitespace
    is collapsed to one space and the case is lowered, or None."""
    normal = " ".join(text.split()).lower()
    for phrase in BANNED:
        if phrase in normal:
            return phrase
    return None


# The names of the Home_Page and the Build_Page; no model may take them.
RESERVED_SLUGS = ("index", "build-it-yourself")


def slug(name: str) -> str:
    """The Slug of a model name: lower case, each run of characters other
    than a-z and 0-9 replaced by one -, leading and trailing - removed.
    The result holds only a-z, 0-9 and -."""
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def check_slugs(drivers: Iterable[Any]) -> Dict[Tuple[str, str], str]:
    """The Slug of every served model, keyed by (driver id, model_name).

    drivers are resurrect.site.datafile.Driver objects (not imported here:
    datafile imports this module). Drivers are read in the given order and
    the models of each driver in the order of data["models"]; excluded
    models get no page and are not read. The first model whose Slug is
    empty or in RESERVED_SLUGS, or equals the Slug of an earlier model, is
    a Stop("pages", ...). In a clash the earlier model is named first."""
    slugs: Dict[Tuple[str, str], str] = {}
    owner: Dict[str, Tuple[str, str]] = {}
    for driver in drivers:
        driver_id = driver.id
        for model in driver.data["models"]:
            name = model["model_name"]
            value = slug(name)
            if value == "":
                raise Stop(
                    "pages",
                    f'the model "{name}" ({driver_id}) gives an empty slug',
                )
            if value in RESERVED_SLUGS:
                raise Stop(
                    "pages",
                    f'the model "{name}" ({driver_id}) gives the slug {value}, '
                    "which is reserved",
                )
            if value in owner:
                first_id, first_name = owner[value]
                raise Stop(
                    "pages",
                    f'the models "{first_name}" ({first_id}) and "{name}" '
                    f"({driver_id}) both have the slug {value}",
                )
            owner[value] = (driver_id, name)
            slugs[(driver_id, name)] = value
    return slugs


HOME = "index.html"

# The Content-Security-Policy of Requirement 4.8, and the one script element
# the Home_Page may have.
CSP = ("default-src 'none'; style-src 'self'; script-src 'self'; "
       "img-src 'self'; form-action 'none'; base-uri 'none'")
CSP_ATTRS = [("http-equiv", "Content-Security-Policy"), ("content", CSP)]

# Visit and download-click counting with GoatCounter (Requirement 12). The
# Generator sets COUNT_URL for one run when --count-url is given; None keeps
# every page as Requirement 4.8 says. The counter script is our own copy,
# count.js, so script-src stays 'self'; only its endpoint is added.
COUNT_URL: Optional[str] = None
COUNT_JS_NAME = "count.js"


def count_origin() -> str:
    parts = urlsplit(COUNT_URL or "")
    return f"{parts.scheme}://{parts.netloc}"


def current_csp() -> str:
    if COUNT_URL is None:
        return CSP
    origin = count_origin()
    return ("default-src 'none'; style-src 'self'; script-src 'self'; "
            f"img-src 'self' {origin}; connect-src {origin}; "
            "form-action 'none'; base-uri 'none'")


def count_script_attrs() -> List[Tuple[str, Optional[str]]]:
    return [("data-goatcounter", COUNT_URL), ("async", None), ("src", COUNT_JS_NAME)]


def count_script_element() -> str:
    from html import escape
    return (f'<script data-goatcounter="{escape(COUNT_URL or "", quote=True)}" async '
            f'src="{COUNT_JS_NAME}"></script>')
CHARSET_ATTRS = [("charset", "utf-8")]
SCRIPT_ATTRS = [("src", "search.js"), ("defer", None)]
# The only <link> elements a page may have, in this order (Requirement 4.9,
# 4.12): the stylesheet link and the two icon links.
LINK_ATTRS = [
    [("rel", "stylesheet"), ("href", "style.css")],
    [("rel", "icon"), ("href", "icon.svg"), ("type", "image/svg+xml")],
    [("rel", "icon"), ("href", "icon.png"), ("type", "image/png")],
]


class _Script:
    """One script element as html.parser saw it."""

    def __init__(self, attrs: List[Tuple[str, Optional[str]]], closed: bool):
        self.attrs = attrs
        self.closed = closed
        self.content = ""

    def is_fixed(self) -> bool:
        return self.attrs == SCRIPT_ATTRS and self.closed and self.content == ""


class _PageReader(HTMLParser):
    """Collects the text of a page, the first event attribute or
    javascript: value, every script element, and whether the first start
    tag after <meta charset="utf-8"> is the policy line."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.chunks: List[str] = []
        self.problem: Optional[str] = None
        self.scripts: List[_Script] = []
        self._open: Optional[_Script] = None
        self._after_charset = False
        self.csp_ok: Optional[bool] = None
        self.images: List[List[Tuple[str, Optional[str]]]] = []
        self.links: List[List[Tuple[str, Optional[str]]]] = []
        self.anchors: List[List[Tuple[str, Optional[str]]]] = []

    def handle_data(self, data: str) -> None:
        self.chunks.append(data)
        if self._open is not None:
            self._open.content += data

    def handle_startendtag(self, tag: str,
                           attrs: List[Tuple[str, Optional[str]]]) -> None:
        # <script/> starts a script in HTML; it is never the fixed element.
        self._start(tag, attrs, self_closing=True)

    def handle_starttag(self, tag: str,
                        attrs: List[Tuple[str, Optional[str]]]) -> None:
        self._start(tag, attrs, self_closing=False)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "script" and self._open is not None:
            self._open.closed = True
            self._open = None

    def _start(self, tag: str, attrs: List[Tuple[str, Optional[str]]],
               self_closing: bool) -> None:
        tag = tag.lower()
        if self._after_charset:
            self._after_charset = False
            self.csp_ok = tag == "meta" and attrs == [
                ("http-equiv", "Content-Security-Policy"), ("content", current_csp())]
        elif tag == "meta" and attrs == CHARSET_ATTRS and self.csp_ok is None:
            self._after_charset = True
        if tag == "img":
            self.images.append(attrs)
        if tag == "link":
            self.links.append(attrs)
        if tag == "a":
            self.anchors.append(attrs)
        if tag == "script":
            script = _Script(attrs, closed=False)
            self.scripts.append(script)
            if not self_closing:
                self._open = script
        if self.problem is not None:
            return
        for attr_name, value in attrs:
            if attr_name.lower().startswith("on"):
                self.problem = f"the event attribute {attr_name}"
                return
            if value is not None and value.lstrip().lower().startswith("javascript:"):
                self.problem = "a javascript: link"
                return


def _read(html: str) -> _PageReader:
    reader = _PageReader()
    reader.feed(html)
    reader.close()
    return reader


def page_text(html: str) -> str:
    """Every text chunk html.parser reads from the page, the title
    included, joined with one space. Attribute values are not page text."""
    return " ".join(_read(html).chunks)


def _image_problem(attrs: List[Tuple[str, Optional[str]]],
                   files: Iterable[str]) -> Optional[str]:
    """The reason an <img> breaks Requirement 4.11, or None. The alt text
    must be non-empty; the src must be a relative file name of the site:
    no scheme (a : before any /), no leading // or /, no .. segment, and a
    name in files."""
    values = dict(attrs)
    alt = values.get("alt")
    if alt is None or alt.strip() == "":
        return "an image with no alt text"
    src = values.get("src") or ""
    colon, slash = src.find(":"), src.find("/")
    bad = (src == "" or (colon != -1 and (slash == -1 or colon < slash))
           or src.startswith("/") or ".." in src.split("/")
           or src not in set(files))
    if bad:
        return f"an image whose src {src} is not a site file"
    return None


def _anchor_problem(name: str,
                    attrs: List[Tuple[str, Optional[str]]]) -> Optional[str]:
    """The reason an <a> breaks the link rule of Requirement 4.13, or None.
    An https:// href needs target="_blank" and rel="noopener noreferrer";
    a relative href (no scheme, no leading // or /) has no target."""
    values = dict(attrs)
    href = values.get("href") or ""
    if href.startswith("https://"):
        if values.get("target") != "_blank":
            return (f'{name} has the https:// link {href} without '
                    'target="_blank"')
        if values.get("rel") != "noopener noreferrer":
            return (f'{name} has the https:// link {href} without '
                    'rel="noopener noreferrer"')
        return None
    colon, slash = href.find(":"), href.find("/")
    relative = not ((colon != -1 and (slash == -1 or colon < slash))
                    or href.startswith("/"))
    if relative and "target" in values:
        return f"{name} has the site link {href} with a target"
    return None


def check_page(name: str, html: str, files: Iterable[str] = ()) -> None:
    """Stop("pages", ...) when, in this order:
    - the page text holds a Banned_Phrase;
    - an attribute name starts with on in any case, or an attribute value
      starts with javascript: in any case after leading whitespace;
    - a Model_Page or the Build_Page has a script element, or the Home_Page
      (index.html) does not have exactly one script element,
      <script src="search.js" defer></script>, empty;
    - the first start tag after <meta charset="utf-8"> is not the
      Content-Security-Policy line of Requirement 4.8, with exactly its two
      attributes (design.md, "Banned_Phrase matching");
    - the <link> elements are not exactly the stylesheet link and the two
      icon links, with exactly their attributes, in that order (4.9, 4.12);
    - an <img> breaks the image rule of Requirement 4.11. ``files`` is the
      set of file names the Generator writes into the site;
    - an <a> breaks the link rule of Requirement 4.13: an https:// link
      without target="_blank" or rel="noopener noreferrer", or a relative
      link with a target."""
    files = list(files)
    reader = _read(html)
    phrase = find_banned(" ".join(reader.chunks))
    if phrase is not None:
        raise Stop("pages", f'{name} contains the banned phrase "{phrase}"')
    if reader.problem is not None:
        raise Stop("pages", f"{name} contains {reader.problem}")
    scripts = reader.scripts
    if COUNT_URL is not None:
        counters = [s for s in scripts if s.attrs == count_script_attrs()
                    and s.closed and s.content == ""]
        if len(counters) != 1:
            raise Stop("pages", f"{name} must have exactly one counter script element")
        scripts = [s for s in scripts if s not in counters]
    reader.scripts = scripts
    if name == HOME:
        if len(reader.scripts) != 1 or not reader.scripts[0].is_fixed():
            raise Stop("pages", f"{HOME} must have exactly one script element, "
                                '<script src="search.js" defer></script>')
    elif reader.scripts:
        raise Stop("pages", f"{name} contains a script element")
    if not reader.csp_ok:
        raise Stop("pages", f"{name} lacks the Content-Security-Policy line "
                            "after <meta charset>, or it differs")
    if reader.links != LINK_ATTRS:
        raise Stop("pages", f"{name} must have exactly the stylesheet link "
                            "and the two icon links")
    for attrs in reader.images:
        problem = _image_problem(attrs, files)
        if problem is not None:
            raise Stop("pages", f"{name} has {problem}")
    for attrs in reader.anchors:
        problem = _anchor_problem(name, attrs)
        if problem is not None:
            raise Stop("pages", problem)


# What style.css and search.js must not hold (Requirement 4.9), and the API
# names search.js must not use (design, "Search script"). JavaScript names
# are case-sensitive, so the names are matched as written.
EXTERNAL = ("http:", "https:", "url(", "@import", "@font-face")
BANNED_NAMES = (
    "innerHTML", "outerHTML", "document.write", "eval", "Function(", "fetch",
    "XMLHttpRequest", "WebSocket", "sendBeacon", "import", "localStorage",
    "sessionStorage", "document.cookie",
)


# The one attribute icon.svg may hold with http: in it: the name of the SVG
# namespace, which is not a load (design, "Site icon"). The names icon.svg
# must not hold are matched without regard to case.
SVG_NAMESPACE = 'xmlns="http://www.w3.org/2000/svg"'
SVG_BANNED_NAMES = ("<script", "href")


def _external(file_name: str, text: str) -> None:
    lower = text.lower()
    for token in EXTERNAL:
        if token in lower:
            raise Stop("pages", f"{file_name} loads something external: "
                                f"{token}")


def check_assets(stylesheet: str, script: str, icon_svg: str) -> None:
    """Stop("pages", ...) when style.css or search.js holds http:, https:,
    url(, @import or @font-face (in any case), when search.js holds a
    banned API name, or when icon.svg breaks the rule of "Site icon": each
    exact SVG_NAMESPACE text is removed, then the rest must hold none of
    EXTERNAL and none of SVG_BANNED_NAMES, without regard to case. The
    stylesheet is checked first, then the script, then the icon."""
    _external("style.css", stylesheet)
    _external("search.js", script)
    for name in BANNED_NAMES:
        if name in script:
            raise Stop("pages", f"search.js uses the banned name {name}")
    rest = icon_svg.replace(SVG_NAMESPACE, "")
    _external("icon.svg", rest)
    lower = rest.lower()
    for name in SVG_BANNED_NAMES:
        if name in lower:
            raise Stop("pages", f"icon.svg uses the banned name {name}")
