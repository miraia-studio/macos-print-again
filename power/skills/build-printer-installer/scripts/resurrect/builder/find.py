from __future__ import annotations
# The find command: look a printer model up in the printagain model list.
#
# The model list is the home page of the printagain website. Each model the
# maintainers' installers serve is a link <a class="model-name"> inside an
# item whose data-download names the installer; each model the installers
# leave out is a <span class="model-name"> followed by a <span class="reason">.
# find reads that page, over https or from a local site folder, and changes
# nothing. It never guesses: a model matches only when every model number in
# the question is in the model's name.
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from typing import List, Optional, Tuple
from urllib.parse import unquote, urljoin, urlsplit

from resurrect.builder.errors import Stop

STEP = "find"
SITE = "https://miraia-studio.github.io/macos-print-again/"
RECIPES = "https://raw.githubusercontent.com/miraia-studio/macos-print-again/main/recipes/"
HOME = "index.html"
TIMEOUT = 30
NO_NUMBER = ('"{query}" has no model number. Ask the User what it says on the '
             "front of the printer")
NOT_A_LIST = "{where} holds no model list"
CANNOT_READ = "could not read {where}: {reason}"

_PACKAGE = re.compile(r"resurrect-(?P<id>[a-z0-9-]+)-(?P<version>[0-9]+(?:\.[0-9]+)*)\.pkg")
_TOKEN = re.compile(r"[a-z0-9]+")


@dataclass
class Entry:
    """One model of the list. served: True for a link to a model page,
    False for a model the installers leave out."""
    name: str
    served: bool
    page: str = ""
    download: str = ""
    tested: str = ""
    reason: str = ""


class _ModelList(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.entries: List[Entry] = []
        self._item: Optional[Tuple[str, str]] = None  # data-download, data-tested
        self._open: Optional[Entry] = None
        self._field = ""
        self._text: List[str] = []

    def handle_starttag(self, tag, attrs) -> None:
        a = dict(attrs)
        classes = (a.get("class") or "").split()
        if tag == "li":
            self._item = (a.get("data-download") or "", a.get("data-tested") or "")
        elif tag == "a" and "model-name" in classes and self._item:
            self._open = Entry("", True, a.get("href") or "", *self._item)
            self._field, self._text = "name", []
        elif tag == "span" and "model-name" in classes:
            self._open = Entry("", False)
            self._field, self._text = "name", []
        elif tag == "span" and "reason" in classes and self.entries \
                and not self.entries[-1].served and not self.entries[-1].reason:
            self._open = self.entries.pop()
            self._field, self._text = "reason", []

    def handle_data(self, data) -> None:
        if self._open is not None:
            self._text.append(data)

    def handle_endtag(self, tag) -> None:
        if self._open is not None and tag in ("a", "span"):
            setattr(self._open, self._field, " ".join("".join(self._text).split()))
            self.entries.append(self._open)
            self._open = None
        elif tag == "li":
            self._item = None


def parse(html: str) -> List[Entry]:
    """The model list of a printagain home page, in page order."""
    reader = _ModelList()
    reader.feed(html)
    reader.close()
    return [e for e in reader.entries if e.name]


def tokens(text: str) -> List[str]:
    return _TOKEN.findall(text.lower())


def _numbers(words: List[str]) -> List[Tuple[str, str]]:
    """Each word with a digit, and the word before it joined to it, so that
    "MF 12" can match "MF12"."""
    return [(w, (words[i - 1] + w) if i else w)
            for i, w in enumerate(words) if any(c.isdigit() for c in w)]


def _word_matches(word: str, name_word: str) -> bool:
    if word == name_word:
        return True
    # A series name such as "M262x" stands for M2620 to M2629: an "x" after
    # a digit stands for one digit, and letters may follow the last digit.
    if re.search(r"[0-9]x", name_word):
        pattern = re.sub(r"(?<=[0-9])x", "[0-9]", name_word)
        return re.fullmatch(pattern + "[a-z]*", word) is not None
    return False


def matches(query: str, name: str, makers: set) -> bool:
    """True when every model number of query is a word of name, and a maker
    named in query is in name."""
    words, name_words = tokens(query), tokens(name)
    numbers = _numbers(words)
    if not numbers:
        return False
    in_name = set(name_words) | {a + b for a, b in zip(name_words, name_words[1:])}
    for word, joined in numbers:
        if not any(_word_matches(w, n) for w in (word, joined) for n in in_name):
            return False
    named = [w for w in words if w in makers]
    return not named or any(w in name_words for w in named)


def lookup(query: str, entries: List[Entry]) -> List[Entry]:
    if not _numbers(tokens(query)):
        raise Stop(STEP, NO_NUMBER.format(query=query))
    makers = {tokens(e.name)[0] for e in entries if tokens(e.name)}
    return [e for e in entries if matches(query, e.name, makers)]


def read_home(site: str) -> Tuple[str, str]:
    """The home page of site, a URL or a local folder, and its address."""
    if urlsplit(site).scheme in ("http", "https"):
        where = site if site.endswith("/") else site + "/"
        try:
            with urllib.request.urlopen(where, timeout=TIMEOUT) as answer:
                return answer.read().decode("utf-8", errors="replace"), where
        except (urllib.error.URLError, OSError, ValueError) as exc:
            reason = getattr(exc, "reason", None) or exc
            raise Stop(STEP, CANNOT_READ.format(where=where, reason=reason)) from exc
    path = Path(site) / HOME
    try:
        return path.read_text(encoding="utf-8", errors="replace"), str(path)
    except OSError as exc:
        raise Stop(STEP, CANNOT_READ.format(where=path, reason=exc.strerror)) from exc


def _address(base: str, href: str) -> str:
    if urlsplit(base).scheme in ("http", "https"):
        return urljoin(base, href)
    return str(Path(base).parent / unquote(href))


def report(query: str, site: str) -> Tuple[str, bool]:
    """The text find prints, and whether the model is in the list."""
    html, where = read_home(site)
    entries = parse(html)
    if not entries:
        raise Stop(STEP, NOT_A_LIST.format(where=where))
    found = lookup(query, entries)
    lines = [f'Looked up "{query}" in the printagain model list: {where}']
    for entry in found:
        if entry.served:
            lines.append(f"Found: {entry.name}")
            package = _PACKAGE.search(entry.download.rsplit("/", 1)[-1])
            if package:
                lines.append(f"  Driver: {package.group('id')}")
            lines.append(f"  Page: {_address(where, entry.page)}")
            if entry.download:
                lines.append(f"  Installer: {_address(where, entry.download)}")
            if package:
                lines.append(f"  Recipe: {RECIPES}{package.group('id')}/recipe.json")
            if entry.tested:
                lines.append(f"  Tested: {entry.tested}")
        else:
            lines.append(f"Left out: {entry.name}")
            lines.append(f"  Reason: {entry.reason}")
    if not found:
        lines.append("Not in the printagain model list.")
    return "\n".join(lines) + "\n", any(e.served for e in found)
