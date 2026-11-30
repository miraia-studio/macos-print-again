from __future__ import annotations
# Test helper: a local git repository holding the synthetic driver, and a
# Recipe object for it.
#
# Not a test module. Every git command goes through resurrect.system.run.
# Nothing here uses the network or commits in this repository.
import json
import shutil
from pathlib import Path
from typing import Any, List, Tuple

from resurrect import system
from resurrect.builder.recipe import FilterNames, Licence, PpdSource, Recipe

DRIVER_DIR = Path(__file__).resolve().parent / "synthetic_driver"
REPOSITORY_NAME = "synthetic-driver-repository"
GIT_TIMEOUT = 60

# Options given to every git command, so the user's global config cannot
# change the result: no hooks, no signing, no line ending conversion, and a
# fixed branch name. system.run takes no environment, so these are -c
# options; `git init --template=` keeps template hooks out of .git.
GIT_OPTIONS = [
    "-c", "init.defaultBranch=main",
    "-c", "commit.gpgsign=false",
    "-c", "core.hooksPath=/dev/null",
    "-c", "core.autocrlf=false",
    "-c", "user.name=synthetic",
    "-c", "user.email=synthetic@invalid",
]


def _git(repo: Path, *args: str) -> str:
    command = ["git", *GIT_OPTIONS, "-C", str(repo), *args]
    result = system.run(command, timeout=GIT_TIMEOUT)
    if result.returncode != 0:
        stderr = result.stderr.decode("utf-8", "replace").strip()
        raise RuntimeError(
            f"{' '.join(command)} exited with status {result.returncode}: {stderr}"
        )
    return result.stdout.decode("utf-8", "replace").strip()


def make_repository(tmp) -> Tuple[str, str]:
    """Copy tests/synthetic_driver/ into ``tmp`` and commit it with git.

    Returns the file:// URL of the new repository and the 40-character
    commit. Raises system.CommandError when git is not installed.
    """
    repo = Path(tmp) / REPOSITORY_NAME
    shutil.copytree(DRIVER_DIR, repo)
    _git(repo, "init", "--quiet", "--template=")
    _git(repo, "add", "--all")
    _git(repo, "commit", "--quiet", "--no-verify", "-m", "Synthetic driver for tests")
    commit = _git(repo, "rev-parse", "HEAD")
    return repo.resolve().as_uri(), commit


def synthetic_build_steps() -> List[List[str]]:
    """The steps in build-steps.json, then a copy of synthetic.drv into {work}.

    The ppdc kind reads its .drv from {work}, as brlaser's cmake step
    writes brlaser.drv there; the cp step does the same for the synthetic
    driver.
    """
    steps = json.loads((DRIVER_DIR / "build-steps.json").read_text(encoding="utf-8"))
    return steps + [["cp", "{src}/synthetic.drv", "{work}/synthetic.drv"]]


def synthetic_recipe(url: str, commit: str, **overrides: Any) -> Recipe:
    """A Recipe for the synthetic driver, built directly (no recipe.load).

    Any Recipe field can be replaced with a keyword argument.
    """
    fields: dict = dict(
        id="synthetic",
        name="synthetic driver",
        credit="synthetic test author",
        source=url,
        commit=commit,
        commit_url="https://synthetic.invalid/commit/{commit}",
        package_version="1",
        licence=Licence(spdx="synthetic-licence", file="COPYING-synthetic"),
        filter=FilterNames(built="synthetic-filter", install_base="synthetic-filter-resurrect"),
        build=synthetic_build_steps(),
        ppds=PpdSource(kind="ppdc", drv=["synthetic.drv"]),
        exclude_rules=[],
        hand_written=[],
        folder=None,
    )
    unknown = sorted(set(overrides) - set(fields) - {"format"})
    if unknown:
        raise TypeError(f"synthetic_recipe: unknown field {unknown[0]}")
    fields.update(overrides)
    return Recipe(**fields)
