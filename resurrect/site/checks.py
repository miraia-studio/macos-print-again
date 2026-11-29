from __future__ import annotations
# Checks shared by the website generator.
#
# is_https() holds the one https rule used for driver.source,
# driver.commit_url and --release-base. BANNED and find_banned() hold the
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


def find_banned(text: str) -> Optional[str]:
    """The first entry of BANNED found in text after each run of whitespace
    is collapsed to one space and the case is lowered, or None."""
    normal = " ".join(text.split()).lower()
    for phrase in BANNED:
        if phrase in normal:
            return phrase
    return None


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
    empty or index, or equals the Slug of an earlier model, is a
    Stop("pages", ...). In a clash the earlier model is named first."""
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
            if value == "index":
                raise Stop(
                    "pages",
                    f'the model "{name}" ({driver_id}) gives the slug index, '
                    "which is the home page",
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


class _PageReader(HTMLParser):
    """Collects the text of a page and the first script problem in it."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.chunks: List[str] = []
        self.problem: Optional[str] = None

    def handle_data(self, data: str) -> None:
        self.chunks.append(data)

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        # handle_startendtag calls this method too, so <script/> is seen.
        if self.problem is not None:
            return
        if tag.lower() == "script":
            self.problem = "a script element"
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


def check_page(name: str, html: str) -> None:
    """Stop("pages", ...) when the page text holds a Banned_Phrase, or the
    page has a script start tag, an attribute whose name starts with on in
    any case, or an attribute value that starts with javascript: in any
    case after leading whitespace (design.md, "Banned_Phrase matching")."""
    reader = _read(html)
    phrase = find_banned(" ".join(reader.chunks))
    if phrase is not None:
        raise Stop("pages", f'{name} contains the banned phrase "{phrase}"')
    if reader.problem is not None:
        raise Stop("pages", f"{name} contains {reader.problem}")
