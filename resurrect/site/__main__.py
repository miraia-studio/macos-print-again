from __future__ import annotations

# The command line: python3 -m resurrect.site <data-file> [<data-file> ...]
#
# Reads only the given Data_Files and, for each, the Reports_File
# <recipes>/<driver id>/reports.json. Writes the site into --out. Runs no
# external command and opens no network connection.
#
# Exit status: 0 on success, 1 when the work stops, 2 for invalid arguments
# (argparse exits with 2 by itself). See "Error Handling" in the website
# design for every text printed here.

import argparse
import sys
import traceback
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union
from urllib.parse import quote, urlsplit

from resurrect.builder.errors import Stop
from resurrect.site import checks
from resurrect.site import datafile
from resurrect.site import downloads
from resurrect.site import icon
from resurrect.site import iphonepage
from resurrect.site import layout
from resurrect.site import output
from resurrect.site import pages
from resurrect.site import reports as reports_module
from resurrect.site import script

PROG = "python3 -m resurrect.site"
DEFAULT_OUT = "build/site"
DEFAULT_RECIPES = "recipes"
HOME = "index.html"
BUILD = "build-it-yourself.html"
STYLESHEET_NAME = "style.css"
SCRIPT_NAME = "search.js"
ICON_SVG_NAME = "icon.svg"
ICON_PNG_NAME = "icon.png"

START = "start"
OUTPUT = output.STEP
DATA_FILE = datafile.STEP
REPORTS = reports_module.STEP
PAGES = "pages"

BAD_URL = "'{value}' is not an https:// URL with a host name."
NEEDS_REPOSITORY = "--repository is required with --release-base"
SUMMARY_HEAD = "Site written to {out}:"
SUMMARY_PAGE = "  {name}"
LINKS_LOCAL = "Download links point to copies in {out}."
LINKS_RELEASE = "Download links point to {base}/."
STOPPED = "Stopped at {step}: {reason}"
STOPPED_CTRL_C = "Stopped by Ctrl-C."


class _State:
    """The current step, so an error that is not a Stop names it."""

    def __init__(self) -> None:
        self.step = START


def release_base(value: str) -> str:
    """argparse type for --release-base: an https:// URL with a host name,
    with no query and no fragment. A bare ? or # counts as a query or a
    fragment, because the links are built by adding parts after it."""
    if not checks.is_repository(value):
        raise argparse.ArgumentTypeError(BAD_URL.format(value=value))
    return value


def repository(value: str) -> str:
    """argparse type for --repository: the same rule as --release-base
    (design, "Release links")."""
    if not checks.is_repository(value):
        raise argparse.ArgumentTypeError(BAD_URL.format(value=value))
    return value


def site_url(value: str) -> str:
    """argparse type for --site-url: the https:// address the site is served
    at, ending with a slash."""
    parts = urlsplit(value)
    if parts.scheme != "https" or not parts.hostname or parts.query or parts.fragment:
        raise argparse.ArgumentTypeError(BAD_URL.format(value=value))
    return value if value.endswith("/") else value + "/"


def search_files(url: str, names: List[str]) -> Dict[str, str]:
    """sitemap.xml and robots.txt for a site served at ``url``, and CNAME
    when ``url`` is a custom domain at its root, so that GitHub Pages keeps
    serving the site at that domain after the folder is replaced."""
    locs = [url + ("" if name == HOME else quote(name)) for name in names]
    sitemap = ['<?xml version="1.0" encoding="UTF-8"?>',
               '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    sitemap += [f"<url><loc>{loc}</loc></url>" for loc in locs]
    sitemap += ["</urlset>", ""]
    files = {"sitemap.xml": "\n".join(sitemap),
             "robots.txt": f"User-agent: *\nAllow: /\nSitemap: {url}sitemap.xml\n"}
    parts = urlsplit(url)
    if parts.path == "/" and not parts.hostname.endswith(".github.io"):
        files["CNAME"] = parts.hostname + "\n"
    return files


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=PROG,
        description="Write the static website from the data.json of one or "
                    "more driver builds and each driver's reports.json.",
    )
    parser.add_argument("data_files", metavar="data-file", nargs="+",
                        help="a data.json written by python3 -m resurrect.builder "
                             "(at least one Data_File is required)")
    parser.add_argument("--out", metavar="DIR", default=DEFAULT_OUT,
                        help=f"the site folder (default: {DEFAULT_OUT})")
    parser.add_argument("--recipes", metavar="DIR", default=DEFAULT_RECIPES,
                        help="the folder with <driver id>/reports.json "
                             f"(default: {DEFAULT_RECIPES})")
    parser.add_argument("--release-base", metavar="URL", type=release_base,
                        default=None,
                        help="link downloads to <URL>/<driver id>-<package "
                             "version>/<file> instead of copying the files")
    parser.add_argument("--repository", metavar="URL", type=repository,
                        default=None,
                        help="the source repository linked from "
                             f"{BUILD} (required with --release-base)")
    parser.add_argument("--iphone", metavar="DATA", default=None,
                        help="the data.json of the iPhone sharing app; writes "
                             f"{iphonepage.PAGE}")
    parser.add_argument("--iphone-reports", metavar="FILE",
                        default="iphone/reports.json",
                        help="prints from an iPhone (default: iphone/reports.json)")
    parser.add_argument("--site-url", metavar="URL", type=site_url, default=None,
                        help="the https:// address the site is served at; adds "
                             "sitemap.xml, robots.txt and, for a custom domain, CNAME")
    parser.add_argument("--download-via", metavar="URL", type=site_url, default=None,
                        help="the download counter (worker/): every Download button links "
                             "to URL/d/<model>?to=<file>, which counts and redirects")
    parser.add_argument("--download-badges", action="store_true",
                        help="with --download-via: show the live download count of each "
                             "model (and the total on the home page) as an image from the counter")
    parser.add_argument("--downloads", metavar="FILE", default=None,
                        help="a JSON file of download counts by file name, from "
                             "python3 -m resurrect.site.downloads fetch; shows them on the pages")
    parser.add_argument("--debug", action="store_true",
                        help="print a traceback when the work stops")
    return parser


def release_tag(driver: datafile.Driver) -> str:
    return f"{driver.id}-{driver.data['package']['version']}"


def file_link(file_name: str, base: Optional[str], tag: str) -> str:
    """The href of a Package or Source_Archive (design, "Release links")."""
    name = quote(file_name, safe="")
    if base is None:
        return name
    return base.rstrip("/") + "/" + quote(tag, safe="") + "/" + name


def _links(driver: datafile.Driver, base: Optional[str]) -> Dict[str, str]:
    tag = release_tag(driver)
    names = (driver.data["package"]["file"],
             driver.data["source_archive"]["file"])
    return {name: file_link(name, base, tag) for name in names}


def _copies(drivers: List[datafile.Driver]) -> List[Tuple[Path, str]]:
    result: List[Tuple[Path, str]] = []
    for driver in drivers:
        for key in ("package", "source_archive"):
            name = driver.data[key]["file"]
            result.append((driver.folder / name, name))
    return result


def _say(line: str) -> None:
    print(line, flush=True)


def _render(drivers: List[datafile.Driver], base: Optional[str],
            repo: Optional[str], app: Optional[dict] = None,
            prints: Optional[List[dict]] = None) -> Tuple[Dict[str, str], List[str]]:
    """Every page as text, checked, and the page names in summary order:
    index.html, build-it-yourself.html, then model pages by slug."""
    slugs = checks.check_slugs(drivers)
    links: Dict[str, Dict[str, str]] = {d.id: _links(d, base) for d in drivers}
    every_link: Dict[str, str] = {}
    for driver in drivers:
        every_link.update(links[driver.id])
    ordered = sorted(drivers, key=lambda d: d.id)
    iphone = app is not None
    rendered: Dict[str, str] = {HOME: pages.home_page(ordered, every_link, iphone),
                                BUILD: pages.build_page(repo)}
    for driver in drivers:
        for model in driver.data["models"]:
            name = slugs[(driver.id, model["model_name"])] + ".html"
            rendered[name] = pages.model_page(driver, model, links[driver.id], iphone)
    if iphone:
        if iphonepage.PAGE in rendered:
            raise Stop(PAGES, f"a model page is named {iphonepage.PAGE}")
        href = file_link(app["package"]["file"], base, iphonepage.tag(app))
        rendered[iphonepage.PAGE] = iphonepage.iphone_page(app, href, prints or [], repo)
    names = [HOME, BUILD] + sorted(n for n in rendered if n not in (HOME, BUILD))
    site_files = set(names) | {STYLESHEET_NAME, SCRIPT_NAME, ICON_SVG_NAME,
                               ICON_PNG_NAME}
    site_files.update(name for _s, _n, name, _a in pages.SCREENSHOTS)
    if base is None:
        site_files.update(name for _source, name in _copies(drivers))
        if iphone:
            site_files.add(app["package"]["file"])
    checks.check_assets(pages.STYLESHEET, script.SEARCH_SCRIPT, icon.ICON_SVG)
    for name in names:
        checks.check_page(name, rendered[name], site_files)
    return rendered, names


def _run(options: argparse.Namespace, state: _State) -> int:
    out = options.out
    base = options.release_base

    state.step = OUTPUT
    output.check_out(out)

    state.step = DATA_FILE
    drivers = datafile.load_data_files(options.data_files, base)
    for driver in drivers:
        datafile.check_files(driver)

    state.step = REPORTS
    for driver in drivers:
        driver.reports = reports_module.load_reports(
            driver, Path(options.recipes), say=_say)
        reports_module.shown(driver.reports, driver.data["package"]["sha256"],
                                driver.id, say=_say,
                                same_files_as=driver.data["package"].get("same_files_as", ()))

    app, prints, copies = None, [], [] if base is not None else _copies(drivers)
    if options.iphone is not None:
        state.step = iphonepage.STEP
        app = iphonepage.load_app(options.iphone)
        if base is not None and app["development_build"]:
            raise Stop(iphonepage.STEP, f"{options.iphone} is a development build and "
                                        "cannot be published with --release-base")
        prints = iphonepage.load_reports(options.iphone_reports, app["package"]["sha256"])
        if base is None:
            copies.append((Path(app["_folder"]) / app["package"]["file"],
                           app["package"]["file"]))

    state.step = PAGES
    downloads.COUNTS = downloads.load(options.downloads) if options.downloads else None
    layout.DOWNLOAD_VIA = options.download_via.rstrip("/") if options.download_via else None
    if options.download_badges and layout.DOWNLOAD_VIA is None:
        raise Stop(PAGES, "--download-badges needs --download-via")
    checks.BADGE_ORIGIN = layout.DOWNLOAD_VIA if options.download_badges else None
    try:
        rendered, names = _render(drivers, base, options.repository, app, prints)
    finally:
        downloads.COUNTS = None
        layout.DOWNLOAD_VIA = None
        checks.BADGE_ORIGIN = None
    files: Dict[str, Union[str, bytes]] = {name: rendered[name]
                                           for name in names}
    files[STYLESHEET_NAME] = pages.STYLESHEET
    files[SCRIPT_NAME] = script.SEARCH_SCRIPT
    files[ICON_SVG_NAME] = icon.ICON_SVG
    files[ICON_PNG_NAME] = icon.icon_png()
    for _step, _sub, name, _alt in pages.SCREENSHOTS:
        files[name] = pages.screenshot_bytes(name)

    if options.site_url is not None:
        files.update(search_files(options.site_url, names))

    state.step = OUTPUT
    output.write_site(out, files, copies)

    lines = [SUMMARY_HEAD.format(out=out)]
    lines.extend(SUMMARY_PAGE.format(name=name) for name in names)
    if base is None:
        lines.append(LINKS_LOCAL.format(out=out))
    else:
        lines.append(LINKS_RELEASE.format(base=base.rstrip("/")))
    sys.stdout.write("\n".join(lines) + "\n")
    sys.stdout.flush()
    return 0


def _one_line(text: str) -> str:
    return " ".join(text.split())


def stop_line(step: str, reason: str) -> str:
    """Stopped at <step>: <reason>. on one line: each line break in the
    reason becomes a space, and a final full stop is added when missing."""
    reason = reason.replace("\r\n", " ").replace("\r", " ").replace("\n", " ")
    if not reason.endswith("."):
        reason += "."
    return STOPPED.format(step=step, reason=reason)


def main(argv: Optional[List[str]] = None) -> int:
    parser = _parser()
    options = parser.parse_args(argv)
    if options.release_base is not None and options.repository is None:
        parser.error(NEEDS_REPOSITORY)
    state = _State()
    try:
        return _run(options, state)
    except KeyboardInterrupt:
        sys.stdout.flush()
        print(STOPPED_CTRL_C, file=sys.stderr, flush=True)
        return 1
    except Stop as exc:
        sys.stdout.flush()
        print(stop_line(exc.step, exc.message), file=sys.stderr, flush=True)
        if options.debug:
            traceback.print_exc()
        return 1
    except Exception as exc:  # noqa: BLE001 - every error becomes one line
        sys.stdout.flush()
        text = _one_line(str(exc)) or type(exc).__name__
        print(stop_line(state.step, text), file=sys.stderr, flush=True)
        if options.debug:
            traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
