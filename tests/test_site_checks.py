from __future__ import annotations

import datetime
import unittest
from html.parser import HTMLParser
from pathlib import Path

from hypothesis import assume, given, settings
from hypothesis import strategies as st

from resurrect.site import checks, privacy

# The Banned_Phrase list of the requirements glossary, kept here as well as
# in the Generator, so a change to one of them fails this test.
GLOSSARY_BANNED = (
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

SITE_DIR = Path(__file__).resolve().parent.parent / "resurrect" / "site"


class IsHttpsTest(unittest.TestCase):
    def test_accepts(self) -> None:
        for value in (
            "https://github.com/Owl-Maintain/brlaser",
            "https://example.invalid/",
            "https://example.invalid/releases/download/v1",
            "https://example.invalid:8443/path",
        ):
            with self.subTest(value=value):
                self.assertTrue(checks.is_https(value))

    def test_rejects(self) -> None:
        for value in (
            "",
            "http://example.invalid/",
            "HTTPS://example.invalid/",
            " https://example.invalid/",
            "https://",
            "https:///path",
            "https://:443/",
            "https://[::1/",
            "ftp://example.invalid/",
            "example.invalid",
            "git@github.com:Owl-Maintain/brlaser.git",
            None,
            42,
            ["https://example.invalid/"],
        ):
            with self.subTest(value=value):
                self.assertFalse(checks.is_https(value))


class FindBannedTest(unittest.TestCase):
    def test_list_matches_glossary(self) -> None:
        self.assertEqual(checks.BANNED, GLOSSARY_BANNED)

    def test_each_entry_is_found(self) -> None:
        for phrase in GLOSSARY_BANNED:
            with self.subTest(phrase=phrase):
                self.assertEqual(checks.find_banned(phrase), phrase)
                text = "Synthetic text. The vendor " + phrase + " here."
                self.assertEqual(checks.find_banned(text), phrase)

    def test_case_and_whitespace(self) -> None:
        for phrase in GLOSSARY_BANNED:
            changed = phrase.upper().replace(" ", " \n\t ")
            with self.subTest(phrase=phrase):
                self.assertEqual(checks.find_banned(changed), phrase)

    def test_needs_no_driver_passes(self) -> None:
        for text in (
            "needs no driver",
            "This printer needs no driver from the vendor.",
            "NEEDS   NO\nDRIVER",
        ):
            with self.subTest(text=text):
                self.assertIsNone(checks.find_banned(text))

    def test_plain_text_passes(self) -> None:
        self.assertIsNone(checks.find_banned(""))
        self.assertIsNone(
            checks.find_banned("Printed on paper with macOS 26 on 1 December 2026.")
        )


def _synthetic_driver(driver_id: str, names: list, excluded: tuple = ()):
    from resurrect.site.datafile import Driver
    data = {
        "driver": {"id": driver_id},
        "models": [{"model_name": n} for n in names],
        "excluded": [{"model_name": n, "reason": "synthetic"} for n in excluded],
    }
    folder = Path("synthetic")
    return Driver(data=data, path=folder / "data.json", folder=folder)


class SlugTest(unittest.TestCase):
    def test_examples(self) -> None:
        self.assertEqual(
            checks.slug("Brother DCP-1610W series"), "brother-dcp-1610w-series"
        )
        self.assertEqual(checks.slug("  Synthetic  P/2 (x) "), "synthetic-p-2-x")
        self.assertEqual(checks.slug("Ünïcode Ö"), "n-code")
        self.assertEqual(checks.slug("---"), "")

    def test_mapping_over_drivers(self) -> None:
        drivers = [
            _synthetic_driver("synthetic-a", ["Synthetic One", "Synthetic Two"]),
            _synthetic_driver("synthetic-b", ["Synthetic Three"], ("Synthetic One",)),
        ]
        self.assertEqual(
            checks.check_slugs(drivers),
            {
                ("synthetic-a", "Synthetic One"): "synthetic-one",
                ("synthetic-a", "Synthetic Two"): "synthetic-two",
                ("synthetic-b", "Synthetic Three"): "synthetic-three",
            },
        )

    def _stop(self, drivers: list) -> str:
        from resurrect.builder.errors import Stop
        with self.assertRaises(Stop) as caught:
            checks.check_slugs(drivers)
        self.assertEqual(caught.exception.step, "pages")
        return caught.exception.message

    def test_empty_slug_stops(self) -> None:
        message = self._stop([_synthetic_driver("synthetic-a", ["Synthetic", "Ö!"])])
        self.assertEqual(message, 'the model "Ö!" (synthetic-a) gives an empty slug')

    def test_index_stops(self) -> None:
        message = self._stop([_synthetic_driver("synthetic-a", ["INDEX"])])
        self.assertEqual(
            message,
            'the model "INDEX" (synthetic-a) gives the slug index, '
            "which is reserved",
        )

    def test_clash_in_one_driver_stops(self) -> None:
        message = self._stop(
            [_synthetic_driver("synthetic-a", ["Synthetic P1", "SYNTHETIC  P1"])]
        )
        self.assertEqual(
            message,
            'the models "Synthetic P1" (synthetic-a) and "SYNTHETIC  P1" '
            "(synthetic-a) both have the slug synthetic-p1",
        )

    def test_clash_over_two_drivers_stops(self) -> None:
        message = self._stop(
            [
                _synthetic_driver("synthetic-a", ["Synthetic P1"]),
                _synthetic_driver("synthetic-b", ["Synthetic_P1"]),
            ]
        )
        self.assertEqual(
            message,
            'the models "Synthetic P1" (synthetic-a) and "Synthetic_P1" '
            "(synthetic-b) both have the slug synthetic-p1",
        )


# Characters that are not a-z or 0-9 after lower(): separators, punctuation
# and non-ASCII letters. Used to build names whose slug is empty or index.
_SEPARATORS = st.text(
    alphabet=st.sampled_from(list(" -_/().,!?\t\nÖöÜüßéÅ漢字ПриветΩ€")),
    max_size=6,
)


class SlugPropertyTest(unittest.TestCase):
    # Feature: website, Property 4: Slug characters
    # **Validates: Requirements 2.3, 2.5**
    @settings(max_examples=300)
    @given(st.text())
    def test_slug_characters(self, name: str) -> None:
        value = checks.slug(name)
        self.assertRegex(value, r"\A[a-z0-9-]*\Z")
        self.assertFalse(value.startswith("-"))
        self.assertFalse(value.endswith("-"))
        self.assertNotIn("--", value)
        self.assertEqual(checks.slug(value), value)

    # Feature: website, Property 4: Slug characters
    # **Validates: Requirements 2.3, 2.5**
    @settings(max_examples=100)
    @given(st.text(alphabet=st.characters(blacklist_categories=("Cs",))))
    def test_check_slugs_stops_on_empty_or_index(self, name: str) -> None:
        from resurrect.builder.errors import Stop
        driver = _synthetic_driver("synthetic-a", [name])
        value = checks.slug(name)
        if value in ("", "index"):
            with self.assertRaises(Stop) as caught:
                checks.check_slugs([driver])
            self.assertEqual(caught.exception.step, "pages")
        else:
            self.assertEqual(
                checks.check_slugs([driver]), {("synthetic-a", name): value}
            )

    # Feature: website, Property 4: Slug characters
    # **Validates: Requirements 2.5**
    @settings(max_examples=100)
    @given(
        _SEPARATORS,
        _SEPARATORS,
        st.sampled_from(["", "index"]),
        st.lists(st.booleans(), min_size=5, max_size=5),
    )
    def test_empty_or_index_name_stops(
        self, before: str, after: str, core: str, upper: list
    ) -> None:
        from resurrect.builder.errors import Stop
        core = "".join(c.upper() if u else c for c, u in zip(core, upper))
        name = before + core + after
        self.assertIn(checks.slug(name), ("", "index"))
        driver = _synthetic_driver("synthetic-a", ["Synthetic Ok", name])
        with self.assertRaises(Stop) as caught:
            checks.check_slugs([driver])
        self.assertEqual(caught.exception.step, "pages")
        self.assertIn(f'"{name}" (synthetic-a)', caught.exception.message)


# The policy line of Requirement 4.8, as literal text.
_CSP_LINE = (
    '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
    "style-src 'self'; script-src 'self'; img-src 'self'; form-action 'none'; "
    "base-uri 'none'\">"
)
_SCRIPT_LINE = '<script src="search.js" defer></script>'
# The stylesheet link and the two icon links of Requirement 4.12, as literal text.
_LINK_LINES = (
    '<link rel="stylesheet" href="style.css">'
    '<link rel="icon" href="icon.svg" type="image/svg+xml">'
    '<link rel="icon" href="icon.png" type="image/png">'
)


def _page(body: str, title: str = "Synthetic page", script: bool = False) -> str:
    """A synthetic page with the policy line after <meta charset>, the
    stylesheet and icon links, and the fixed script element when script is
    true (as the Home_Page has)."""
    return (
        "<!DOCTYPE html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">"
        f"{_CSP_LINE}<title>{title}</title>{_LINK_LINES}"
        f"{_SCRIPT_LINE if script else ''}</head><body>{body}</body></html>\n"
    )


class CheckPageTest(unittest.TestCase):
    def _stop(self, html: str, name: str = "synthetic.html") -> str:
        from resurrect.builder.errors import Stop
        with self.assertRaises(Stop) as caught:
            checks.check_page(name, html)
        self.assertEqual(caught.exception.step, "pages")
        return caught.exception.message

    def test_plain_page_passes(self) -> None:
        checks.check_page(
            "index.html",
            _page('<p class="x"><a href="https://example.invalid/" target="_blank" rel="noopener noreferrer">Synthetic</a></p>',
                  script=True),
        )
        checks.check_page(
            "synthetic.html",
            _page('<p class="x"><a href="https://example.invalid/" target="_blank" rel="noopener noreferrer">Synthetic</a></p>'),
        )

    def test_banned_phrase_stops(self) -> None:
        message = self._stop(
            _page("<p>The vendor has NO\n  working   driver.</p>"), "synthetic-p1.html"
        )
        self.assertEqual(
            message, 'synthetic-p1.html contains the banned phrase "no working driver"'
        )

    def test_banned_phrase_in_title_stops(self) -> None:
        message = self._stop(_page("<p>Synthetic</p>", title="Reverse engineer it"))
        self.assertEqual(
            message, 'synthetic.html contains the banned phrase "reverse engineer"'
        )

    def test_phrase_split_over_two_elements_is_found(self) -> None:
        message = self._stop(_page("<p>The vendor has no</p><p>driver for it.</p>"))
        self.assertEqual(
            message, 'synthetic.html contains the banned phrase "has no driver"'
        )
        message = self._stop(_page("<p>no <strong>driver</strong> exists</p>"))
        self.assertEqual(
            message, 'synthetic.html contains the banned phrase "no driver exists"'
        )

    def test_phrase_only_in_attribute_value_passes(self) -> None:
        html = _page(
            '<p title="no working driver" class="has no driver">Synthetic</p>'
            '<a href="https://example.invalid/reverse-engineer" target="_blank" rel="noopener noreferrer">Synthetic link</a>'
        )
        self.assertNotIn("no working driver", checks.page_text(html))
        checks.check_page("synthetic.html", html)

    def test_needs_no_driver_passes(self) -> None:
        checks.check_page(
            "synthetic.html", _page("<p>This synthetic printer needs no driver.</p>")
        )
        checks.check_page("synthetic.html", _page("<p>NEEDS no</p><p>DRIVER</p>"))

    def test_script_element_stops(self) -> None:
        for body in (
            "<script>synthetic()</script>",
            "<SCRIPT>synthetic()</SCRIPT>",
            "<ScRiPt src=\"https://example.invalid/s.js\"></ScRiPt>",
            "<script/>",
            "<SCRIPT />",
        ):
            with self.subTest(body=body):
                self.assertEqual(
                    self._stop(_page(body)), "synthetic.html contains a script element"
                )

    def test_event_attribute_stops(self) -> None:
        cases = (
            ('<p onclick="x">Synthetic</p>', "onclick"),
            ('<p ONCLICK="x">Synthetic</p>', "onclick"),
            ('<img src="a.png" OnLoad="x" alt="">', "onload"),
            ('<p On="x">Synthetic</p>', "on"),
            ("<br onerror/>", "onerror"),
        )
        for body, attr in cases:
            with self.subTest(body=body):
                self.assertEqual(
                    self._stop(_page(body)),
                    f"synthetic.html contains the event attribute {attr}",
                )

    def test_javascript_link_stops(self) -> None:
        for body in (
            '<a href="javascript:x()">Synthetic</a>',
            '<a href="JavaScript:x()">Synthetic</a>',
            '<a href="  \n\tJAVASCRIPT:x()">Synthetic</a>',
            '<form action=" javascript:x()"></form>',
        ):
            with self.subTest(body=body):
                self.assertEqual(
                    self._stop(_page(body)), "synthetic.html contains a javascript: link"
                )

    def test_javascript_not_at_start_passes(self) -> None:
        checks.check_page(
            "synthetic.html",
            _page('<a href="https://example.invalid/javascript:x" target="_blank" rel="noopener noreferrer">Synthetic</a>'),
        )

    def test_page_text_includes_title(self) -> None:
        text = checks.page_text(
            _page("<p>Synthetic &amp; body</p>", title="Synthetic &lt;title&gt;")
        )
        self.assertIn("Synthetic <title>", text)
        self.assertIn("Synthetic & body", text)

    def test_page_text_joins_chunks_with_space(self) -> None:
        self.assertEqual(checks.page_text("<p>a</p><p>b</p>"), "a b")


# Property 2: pages from pages.py with hostile values.

# Pieces that would make a script, an event attribute or a javascript: link
# if a value reached the page without escaping.
_HOSTILE_PIECES = (
    "<script>", "</script>", "<SCRIPT src=x>", "<ScRiPt/>", "<script",
    "onload=", "ONLOAD=x", '" onload="x()', "' onerror='x()", " onclick=x ",
    "javascript:", "JavaScript:x()", " \t\njavascript:x()", "<a href=javascript:x>",
    "<img src=x onerror=x()>", "<svg onload=x()>", "<!--", "-->", "<![CDATA[",
    "&lt;script&gt;", "&#106;avascript:", "&", "<", ">", '"', "'", "=", "`",
)

_HOSTILE_TEXT = st.lists(
    st.one_of(st.sampled_from(_HOSTILE_PIECES), st.text(max_size=6)),
    min_size=1, max_size=4,
).map("".join).filter(
    lambda v: v.strip() != "" and checks.find_banned(v) is None
)

# The same, without "/", for file names and installed path parts.
_HOSTILE_PART = _HOSTILE_TEXT.map(lambda v: v.replace("/", "_")).filter(
    lambda v: v.strip() != "" and not v.startswith(".") and v != ".."
)

_SYNTHETIC_ID = st.from_regex(r"\Asynthetic(-[a-z0-9]{1,4}){0,2}\Z")
_HEX = "0123456789abcdef"
_COMMIT = st.text(alphabet=_HEX, min_size=40, max_size=40)
_SHA256 = st.text(alphabet=_HEX, min_size=64, max_size=64)
_DATE = st.dates(
    min_value=datetime.date(2000, 1, 1), max_value=datetime.date(2100, 12, 31),
).map(lambda d: d.isoformat())
_MACOS = st.sampled_from(["26", "26.0", "13.7.1", "15.1"])


@st.composite
def _hostile_driver(draw, driver_id: str, position: int):
    """A synthetic Driver with hostile values wherever the Data_File and the
    Reports_File rules allow free text, and the links the Generator would
    make for its two files."""
    from resurrect.site import reports
    from resurrect.site.datafile import Driver
    from urllib.parse import quote

    text = lambda: draw(_HOSTILE_TEXT)  # noqa: E731
    part = lambda: draw(_HOSTILE_PART)  # noqa: E731
    commit = draw(_COMMIT)
    package_sha = draw(_SHA256)
    model_names = [
        f"Synthetic {position}{i} " + text()
        for i in range(draw(st.integers(min_value=1, max_value=3)))
    ]
    settings_paths = [
        f"/Library/Printers/PPDs/Contents/Resources/Resurrect-{driver_id}-{part()}"
        for _ in range(draw(st.integers(min_value=0, max_value=3)))
    ]
    other_paths = [
        f"/Library/Printers/Resurrect/{driver_id}/{part()}",
        f"/usr/libexec/cups/filter/{part()}",
        f"/{part()}/{part()}",
    ]
    data = {
        "format": 2,
        "development_build": draw(st.booleans()),
        "driver": {
            "id": driver_id,
            "name": text(),
            "credit": text(),
            "source": "https://example.invalid/" + text(),
            "commit": commit,
            "commit_url": (
                "https://example.invalid/" + part() + "/" + commit + "/" + text()
            ),
            "licence": {"spdx": text(), "file": text()},
        },
        "package": {
            "file": part(),
            "sha256": package_sha,
            "size": draw(st.integers(min_value=0, max_value=10**9)),
            "version": text(),
            "identifier_prefix": text(),
            "identifiers": [text()],
        },
        "source_archive": {
            "file": part(),
            "sha256": draw(_SHA256),
            "size": draw(st.integers(min_value=0, max_value=10**9)),
        },
        "installed": [
            {"path": path, "mode": text()}
            for path in draw(st.permutations(settings_paths + other_paths))
        ],
        "models": [
            {
                "model_name": name,
                "manufacturer": text(),
                "use_name": text(),
                "settings_file": text(),
                "product": draw(st.one_of(st.none(), _HOSTILE_TEXT)),
                "device_id": draw(st.one_of(st.none(), _HOSTILE_TEXT)),
                "hand_written": draw(st.booleans()),
                "maker_fix_reason": draw(st.one_of(st.none(), _HOSTILE_TEXT)),
            }
            for name in model_names
        ],
        "excluded": [
            {"model_name": text(), "source_file": text(), "reason": text(),
             "printer": draw(st.booleans())}
            for _ in range(draw(st.integers(min_value=0, max_value=2)))
        ],
        "built_with": {"macos": text(), "builder": text()},
    }
    if "{commit}" in data["driver"]["commit_url"]:
        data["driver"]["commit_url"] = (
            "https://example.invalid/" + commit
        )

    def sha() -> str:
        return draw(st.sampled_from([package_sha, draw(_SHA256)]))

    print_reports = [
        {
            "model_name": draw(st.sampled_from(model_names)),
            "date": draw(_DATE),
            "macos": draw(_MACOS),
            "package_sha256": sha(),
            "use_filled_by": draw(st.sampled_from(["macos", "human"])),
            "page_counter_before": 10,
            "page_counter_after": 11,
            "paper": text(),
            "removed_before": [text() for _ in range(draw(st.integers(0, 2)))],
        }
        for _ in range(draw(st.integers(0, 3)))
    ]
    vendor_notes = [
        {
            "model_name": draw(st.sampled_from(model_names)),
            "sentence": text(),
            "checked": draw(_DATE),
        }
        for _ in range(draw(st.integers(0, 2)))
    ]
    removal_reports = [
        {"date": draw(_DATE), "macos": draw(_MACOS), "package_sha256": sha()}
        for _ in range(draw(st.integers(0, 2)))
    ]
    folder = Path("synthetic") / driver_id
    found = reports.Reports(
        path=folder / "reports.json",
        found=True,
        print_reports=print_reports,
        vendor_notes=vendor_notes,
        removal_reports=removal_reports,
    )
    driver = Driver(
        data=data, path=folder / "data.json", folder=folder, reports=found
    )

    # Release links as in the design: relative, or under a Release_Base.
    tag = quote(f"{driver_id}-{data['package']['version']}", safe="")
    base = draw(st.sampled_from([None, "https://example.invalid/releases/download/"]))
    links = {}
    for facts in (data["package"], data["source_archive"]):
        name = facts["file"]
        if base is None:
            links[name] = quote(name, safe="")
        else:
            links[name] = base.rstrip("/") + "/" + tag + "/" + quote(name, safe="")
    return driver, links


class _ScriptWalk(HTMLParser):
    """An html.parser walk of its own, so the property does not rely on
    check_page alone. Collects every script problem it sees."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.problems: list = []
        self.script_attrs: list = []

    def _tag(self, tag: str, attrs: list) -> None:
        if tag.lower() == "script":
            self.problems.append(("script element", tag))
            self.script_attrs.append(list(attrs))
        for name, value in attrs:
            if name.lower().startswith("on"):
                self.problems.append(("event attribute", name))
            if value is not None and value.lstrip().lower().startswith("javascript:"):
                self.problems.append(("javascript: value", value))

    def handle_starttag(self, tag: str, attrs: list) -> None:
        self._tag(tag, attrs)

    def handle_startendtag(self, tag: str, attrs: list) -> None:
        self._tag(tag, attrs)


class NoScriptPropertyTest(unittest.TestCase):
    # Feature: website, Property 2: Only the fixed search script
    # **Validates: Requirements 4.3**
    @settings(max_examples=150, deadline=None)
    @given(st.data())
    def test_only_fixed_script(self, data) -> None:
        from resurrect.site import datafile, pages
        from resurrect.site import reports as reports_module

        ids = data.draw(
            st.lists(_SYNTHETIC_ID, min_size=1, max_size=2, unique=True)
        )
        drivers = []
        links = {}
        for position, driver_id in enumerate(ids):
            driver, driver_links = data.draw(_hostile_driver(driver_id, position))
            # The values are ones the loaders would accept.
            datafile.check_fields(driver.data)
            reports_module.check_fields({
                "format": 1,
                "print_reports": driver.reports.print_reports,
                "vendor_notes": driver.reports.vendor_notes,
                "removal_reports": driver.reports.removal_reports,
            })
            drivers.append(driver)
            links.update(driver_links)
        slugs = checks.check_slugs(drivers)

        rendered = [("index.html", pages.home_page(drivers, links))]
        for driver in drivers:
            for model in driver.data["models"]:
                name = slugs[(driver.id, model["model_name"])] + ".html"
                rendered.append((name, pages.model_page(driver, model, links)))

        for name, html_text in rendered:
            # A banned phrase formed across a value and a fixed text is a
            # different stop (Property 3); such examples are not used here.
            assume(checks.find_banned(checks.page_text(html_text)) is None)
        for name, html_text in rendered:
            walk = _ScriptWalk()
            walk.feed(html_text)
            walk.close()
            lower = html_text.lower()
            if name == "index.html":
                # Exactly the fixed element, empty, and nothing else.
                self.assertEqual(walk.problems, [("script element", "script")],
                                 name)
                self.assertEqual(walk.script_attrs,
                                 [[("src", "search.js"), ("defer", None)]], name)
                self.assertEqual(lower.count("<script"), 1, name)
                self.assertEqual(lower.count("</script"), 1, name)
                self.assertIn(_SCRIPT_LINE, html_text, name)
            else:
                self.assertEqual(walk.problems, [], name)
                self.assertNotIn("<script", lower, name)
            checks.check_page(name, html_text)


# Every character for which str.isspace() is true, so the property uses
# each kind of Unicode whitespace that str.split() splits on.
_WHITESPACE = "".join(chr(c) for c in range(0x110000) if chr(c).isspace())


def _reference_banned(text: str) -> set:
    """The reference check of Property 3, with its own copy of the list:
    each run of whitespace becomes one space (leading and trailing runs are
    dropped, as str.split() does), the case is lowered, and every entry
    found as a substring is returned."""
    parts = []
    word = ""
    for char in text:
        if char.isspace():
            if word:
                parts.append(word)
            word = ""
        else:
            word += char
    if word:
        parts.append(word)
    normal = " ".join(parts).lower()
    return {phrase for phrase in GLOSSARY_BANNED if phrase in normal}


# Text built from pieces of the Banned_Phrases, "needs" (Requirement 4.7),
# whitespace, the two characters whose lower case is unusual (U+0130 gives
# two characters, U+212A gives ASCII k) and any other text, so that hits,
# near misses and plain text all occur.
_FRAGMENTS = sorted({w for p in GLOSSARY_BANNED for w in p.split()}
                    | {"needs", "wor\u212aing", "\u0130", "reverse-",
                       "engineer", "-"})
_ANY_TEXT = st.lists(
    st.one_of(
        st.sampled_from(_FRAGMENTS),
        st.text(alphabet=_WHITESPACE, min_size=1, max_size=3),
        st.text(max_size=5),
    ),
    max_size=12,
).map("".join)

# Surrounding text for embedding: letters, digits and simple punctuation
# only, so it holds no Private_Text and parses as plain page text.
_PLAIN = st.text(
    alphabet="abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 .,",
    max_size=20,
)


@st.composite
def _disguised(draw):
    """An entry of the list with random ASCII letter case and a random
    non-empty run of Unicode whitespace between its words. Returns the
    words in their new case and the runs that go between them."""
    phrase = draw(st.sampled_from(GLOSSARY_BANNED))
    words = []
    for word in phrase.split(" "):
        flips = draw(st.lists(st.booleans(), min_size=len(word),
                              max_size=len(word)))
        words.append("".join(c.upper() if f else c
                             for c, f in zip(word, flips)))
    runs = [draw(st.text(alphabet=_WHITESPACE, min_size=1, max_size=4))
            for _ in words[1:]]
    return words, runs


def _join(words: list, runs: list) -> str:
    text = words[0]
    for run, word in zip(runs, words[1:]):
        text += run + word
    return text


class BannedPropertyTest(unittest.TestCase):
    # Feature: website, Property 3: Banned phrases are found after whitespace and case changes
    # **Validates: Requirements 1.9, 4.4, 4.7**

    @settings(max_examples=300, deadline=None)
    @given(_ANY_TEXT)
    def test_find_banned_agrees_with_reference(self, text: str) -> None:
        found = checks.find_banned(text)
        expected = _reference_banned(text)
        if expected:
            self.assertIn(found, expected)
            # The first entry of the list that the reference finds.
            self.assertEqual(
                found, next(p for p in GLOSSARY_BANNED if p in expected)
            )
        else:
            self.assertIsNone(found)

    @settings(max_examples=150, deadline=None)
    @given(_disguised(), _PLAIN, _PLAIN, st.data())
    def test_disguised_phrase_is_found_and_stops(
        self, disguised, before: str, after: str, data
    ) -> None:
        import html as html_module

        from resurrect.builder.errors import Stop
        from resurrect.site.datafile import load_data_files
        from resurrect.site.reports import load_reports
        from tests.site_inputs import SiteInputs, empty_reports, write_reports

        words, runs = disguised
        text = before + _join(words, runs) + after
        phrase = checks.find_banned(text)
        self.assertIsNotNone(phrase)
        self.assertIn(phrase, _reference_banned(text))

        # A Vendor_Note holding it stops at step reports (Requirement 1.9).
        reports = empty_reports()
        reports["vendor_notes"] = [{
            "model_name": "Synthetic One",
            "sentence": text,
            "checked": "2026-01-03",
        }]
        with SiteInputs() as inputs:
            driver = load_data_files([inputs.data_file], None)[0]
            path = write_reports(inputs.recipes, reports)
            lines = []
            with self.assertRaises(Stop) as caught:
                load_reports(driver, inputs.recipes, say=lines.append)
        self.assertEqual(caught.exception.step, "reports")
        # The privacy check runs before the Banned_Phrase check, so a
        # sentence that also holds Private_Text (for example a word such as
        # "DrIvEr0000", which looks like a serial number) stops there first.
        kind = privacy.find_private(text)
        if kind is None:
            expected = (f'{path}: vendor_notes[0] for "Synthetic One" '
                        f'contains the banned phrase "{phrase}"')
        else:
            expected = (f"{path}: vendor_notes[0] field sentence contains "
                        f"{privacy.article(kind)} {kind}")
        self.assertEqual(caught.exception.message, expected)
        self.assertEqual(lines, [])

        # A page holding it stops at step pages (Requirement 4.4). Each gap
        # between words is either the whitespace run in one text chunk or an
        # element boundary, which page_text joins with one space.
        body = "<p>" + html_module.escape(before) + html_module.escape(words[0])
        for run, word in zip(runs, words[1:]):
            if data.draw(st.booleans(), label="split here"):
                body += "</p><p><strong>" + html_module.escape(word) + "</strong>"
            else:
                body += run + html_module.escape(word)
        body += html_module.escape(after) + "</p>"
        page = _page(body)
        page_phrase = checks.find_banned(checks.page_text(page))
        self.assertIsNotNone(page_phrase)
        with self.assertRaises(Stop) as caught:
            checks.check_page("synthetic.html", page)
        self.assertEqual(caught.exception.step, "pages")
        self.assertEqual(
            caught.exception.message,
            f'synthetic.html contains the banned phrase "{page_phrase}"',
        )


class SizeTest(unittest.TestCase):
    def test_each_site_file_under_500_lines(self) -> None:
        files = sorted(SITE_DIR.glob("*.py"))
        self.assertTrue(files)
        for path in files:
            with self.subTest(file=path.name):
                with path.open(encoding="utf-8") as handle:
                    count = sum(1 for _ in handle)
                self.assertLess(count, 500)


if __name__ == "__main__":
    unittest.main()
