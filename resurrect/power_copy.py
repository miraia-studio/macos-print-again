from __future__ import annotations
# The Copy_Command: python3 -m resurrect.power_copy
#
# Writes the Builder_Copy inside the power from its source files in this
# repository, then compares the two. This module is outside
# resurrect/builder/, so it is never copied itself.
import shutil
import sys
from pathlib import Path
from typing import List, TextIO

ROOT = Path(__file__).resolve().parents[1]
COPY_ROOT = "power/skills/build-printer-installer/scripts"
_TARGET_END = ("power", "skills", "build-printer-installer", "scripts", "resurrect")


def sources(source_root: Path) -> List[str]:
    """The copied files, as paths relative to source_root."""
    builder = sorted(p.name for p in (Path(source_root) / "resurrect" / "builder").glob("*.py"))
    return ["resurrect/__init__.py", "resurrect/system.py"] + [f"resurrect/builder/{n}" for n in builder]


def write_copy(source_root: Path, copy_root: Path, out: TextIO = sys.stdout) -> None:
    """Replace copy_root/resurrect with a fresh copy of the sources."""
    target = (Path(copy_root) / "resurrect").resolve()
    if target.parts[-len(_TARGET_END):] != _TARGET_END:
        raise ValueError(f"refusing to replace {target}: it is not the builder copy in the power")
    if target.exists():
        shutil.rmtree(target)
    for rel in sources(source_root):
        dest = Path(copy_root) / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(Path(source_root) / rel, dest)
        out.write(f"Wrote {COPY_ROOT}/{rel}\n")


def differences(source_root: Path, copy_root: Path) -> List[str]:
    """Lines naming each missing, extra or differing file; empty when exact."""
    wanted = set(sources(source_root))
    copy_root = Path(copy_root)
    present = set()
    if copy_root.is_dir():
        present = {p.relative_to(copy_root).as_posix() for p in copy_root.rglob("*") if not p.is_dir()}
    lines = [f"missing: {rel}" for rel in wanted - present]
    lines += [f"extra: {rel}" for rel in present - wanted]
    for rel in wanted & present:
        if (Path(source_root) / rel).read_bytes() != (copy_root / rel).read_bytes():
            lines.append(f"differs: {rel}")
    return sorted(lines)


def main() -> int:
    write_copy(ROOT, ROOT / COPY_ROOT)
    lines = differences(ROOT, ROOT / COPY_ROOT)
    if not lines:
        print("Copy is exact.")
        return 0
    for line in lines:
        print(line)
    return 1


if __name__ == "__main__":
    sys.exit(main())
