"""Download counts of the installers, shown on the site.

The numbers come from GitHub's own count of release asset downloads. A
visitor's browser never asks GitHub for them: the Generator writes them into
the pages (``--downloads FILE``), and ``update`` rewrites them in a published
site folder, which the daily workflow .github/workflows/downloads.yml does.

Every number sits in a marker element that names the package files it adds
up, so ``update`` needs nothing but the pages themselves:

    <span class="downloads" data-files="resurrect-brlaser-6.2.8.1.pkg">5</span>

Commands:
    python3 -m resurrect.site.downloads fetch --repo OWNER/NAME --out FILE
    python3 -m resurrect.site.downloads update SITE_DIR --repo OWNER/NAME
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.request
from pathlib import Path
from typing import Dict, Iterable, List, Mapping, Optional

from resurrect.site.layout import e, fill

# Set by the Generator for one run when --downloads is given; None leaves the
# download lines out of every page.
COUNTS: Optional[Dict[str, int]] = None

MARK = re.compile(r'(<span class="downloads" data-files=")([^"]*)(">)(\d+)(</span>)')
API = "https://api.github.com/repos/{repo}/releases?per_page=100&page={page}"
_REPO = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")


def total(files: Iterable[str], counts: Mapping[str, int]) -> int:
    return sum(int(counts.get(name, 0)) for name in files)


def marker(files: List[str], counts: Mapping[str, int]) -> str:
    return (f'<span class="downloads" data-files="{e(" ".join(files))}">'
            f"{total(files, counts)}</span>")


def line(template: str, files: List[str]) -> List[str]:
    """One <p> with the count of ``files`` filled into ``template`` at
    {count}, or nothing when the Generator runs without --downloads."""
    if COUNTS is None:
        return []
    return [f'<p class="downloads-line">{fill(template, count=marker(files, COUNTS))}</p>']


def load(path: str) -> Dict[str, int]:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict) or not all(
            isinstance(k, str) and isinstance(v, int) and v >= 0 for k, v in data.items()):
        raise ValueError(f"{path} must map file names to download counts")
    return data


def fetch(repo: str, token: Optional[str] = None) -> Dict[str, int]:
    """File name → download count of every asset of every release of repo.
    A name in several releases is added up."""
    if not _REPO.fullmatch(repo):
        raise ValueError(f"not a repository name: {repo}")
    counts: Dict[str, int] = {}
    page = 1
    while True:
        request = urllib.request.Request(API.format(repo=repo, page=page),
                                         headers={"Accept": "application/vnd.github+json",
                                                  "User-Agent": "printagain-downloads"})
        if token:
            request.add_header("Authorization", f"Bearer {token}")
        with urllib.request.urlopen(request, timeout=30) as answer:
            releases = json.load(answer)
        for release in releases:
            for asset in release.get("assets", []):
                name = asset["name"]
                counts[name] = counts.get(name, 0) + int(asset["download_count"])
        if len(releases) < 100:
            return counts
        page += 1


def update_text(text: str, counts: Mapping[str, int]) -> str:
    def repl(m: "re.Match[str]") -> str:
        files = m.group(2).split()
        return f"{m.group(1)}{m.group(2)}{m.group(3)}{total(files, counts)}{m.group(5)}"
    return MARK.sub(repl, text)


def update(site: str, counts: Mapping[str, int]) -> List[str]:
    """Rewrite every marker number in the .html files of ``site``; return the
    names of the files that changed."""
    changed = []
    for path in sorted(Path(site).glob("*.html")):
        text = path.read_text(encoding="utf-8")
        new = update_text(text, counts)
        if new != text:
            path.write_text(new, encoding="utf-8")
            changed.append(path.name)
    return changed


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="python3 -m resurrect.site.downloads")
    sub = parser.add_subparsers(dest="command", required=True)
    f = sub.add_parser("fetch", help="write the download counts of every release asset to a JSON file")
    f.add_argument("--repo", required=True)
    f.add_argument("--out", required=True)
    u = sub.add_parser("update", help="rewrite the download numbers in a site folder")
    u.add_argument("site")
    u.add_argument("--repo", required=True)
    options = parser.parse_args(argv)
    counts = fetch(options.repo, os.environ.get("GITHUB_TOKEN"))
    if options.command == "fetch":
        Path(options.out).write_text(json.dumps(counts, indent=2, sort_keys=True) + "\n",
                                     encoding="utf-8")
        print(f"{len(counts)} files, {sum(counts.values())} downloads in all → {options.out}")
    else:
        changed = update(options.site, counts)
        print(f"{len(changed)} pages changed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
