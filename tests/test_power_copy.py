from __future__ import annotations
# Tests for the Copy_Command (resurrect/power_copy.py) and the Builder_Copy
# in the power (Requirement 3). Synthetic trees live in temporary folders.
import io
import os
import sys
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

from resurrect import power_copy, system

ROOT = power_copy.ROOT
COPY = ROOT / power_copy.COPY_ROOT
RUN_AGAIN = "Run python3 -m resurrect.power_copy to write the copy again."


def make_source(root: Path, files: dict) -> None:
    """A synthetic source tree: resurrect/__init__.py, system.py, builder/*.py."""
    for rel, data in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def synthetic_files(builder: dict) -> dict:
    files = {"resurrect/__init__.py": b"# synthetic init\n",
             "resurrect/system.py": b"# synthetic system\n"}
    for name, data in builder.items():
        files[f"resurrect/builder/{name}"] = data
    return files


@contextmanager
def temp_trees():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        copy_root = tmp_path / power_copy.COPY_ROOT
        copy_root.mkdir(parents=True)
        yield tmp_path / "src", copy_root


@contextmanager
def working_folder(path: Path):
    before = os.getcwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(before)


class WriteCopyTest(unittest.TestCase):
    def test_prints_one_line_per_file(self) -> None:
        with temp_trees() as (src, copy_root):
            make_source(src, synthetic_files({"__init__.py": b"x\n", "a.py": b"a\n"}))
            out = io.StringIO()
            power_copy.write_copy(src, copy_root, out)
            self.assertEqual(out.getvalue().splitlines(), [
                f"Wrote {power_copy.COPY_ROOT}/resurrect/__init__.py",
                f"Wrote {power_copy.COPY_ROOT}/resurrect/system.py",
                f"Wrote {power_copy.COPY_ROOT}/resurrect/builder/__init__.py",
                f"Wrote {power_copy.COPY_ROOT}/resurrect/builder/a.py",
            ])
            self.assertEqual(power_copy.differences(src, copy_root), [])

    def test_removes_an_old_extra_file(self) -> None:
        with temp_trees() as (src, copy_root):
            make_source(src, synthetic_files({"a.py": b"a\n"}))
            old = copy_root / "resurrect" / "builder" / "old.py"
            old.parent.mkdir(parents=True)
            old.write_bytes(b"old\n")
            power_copy.write_copy(src, copy_root, io.StringIO())
            self.assertFalse(old.exists())

    def test_refuses_a_wrong_target(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "src"
            make_source(src, synthetic_files({"a.py": b"a\n"}))
            wrong = Path(tmp) / "elsewhere"
            keep = wrong / "resurrect" / "keep.txt"
            keep.parent.mkdir(parents=True)
            keep.write_bytes(b"keep\n")
            with self.assertRaises(ValueError) as caught:
                power_copy.write_copy(src, wrong, io.StringIO())
            self.assertIn("refusing to replace", str(caught.exception))
            self.assertEqual(keep.read_bytes(), b"keep\n")

    def test_each_kind_of_difference(self) -> None:
        with temp_trees() as (src, copy_root):
            make_source(src, synthetic_files({"a.py": b"a\n", "b.py": b"b\n"}))
            power_copy.write_copy(src, copy_root, io.StringIO())
            (copy_root / "resurrect/builder/a.py").write_bytes(b"A\n")
            (copy_root / "resurrect/builder/b.py").unlink()
            (copy_root / "resurrect/builder/__pycache__").mkdir()
            (copy_root / "resurrect/builder/__pycache__/a.pyc").write_bytes(b"")
            self.assertEqual(power_copy.differences(src, copy_root), [
                "differs: resurrect/builder/a.py",
                "extra: resurrect/builder/__pycache__/a.pyc",
                "missing: resurrect/builder/b.py",
            ])


_NAMES = st.lists(st.from_regex(r"[a-z][a-z0-9_]{0,8}", fullmatch=True), min_size=1, max_size=5, unique=True)


class CopyProperty(unittest.TestCase):
    # Feature: power, Property 2: Copy is exact
    @settings(max_examples=100, deadline=None)
    @given(names=_NAMES, data=st.data())
    def test_copy_is_exact_and_each_change_is_one_line(self, names, data) -> None:
        builder = {f"{n}.py": data.draw(st.binary(max_size=200)) for n in names}
        with temp_trees() as (src, copy_root):
            make_source(src, synthetic_files(builder))
            power_copy.write_copy(src, copy_root, io.StringIO())
            self.assertEqual(power_copy.differences(src, copy_root), [])
            rel = f"resurrect/builder/{data.draw(st.sampled_from(sorted(builder)))}"
            kind = data.draw(st.sampled_from(["differs", "missing", "extra"]))
            target = copy_root / rel
            if kind == "differs":
                content = target.read_bytes()
                target.write_bytes(bytes([content[0] ^ 1]) + content[1:] if content else b"x")
            elif kind == "missing":
                target.unlink()
            else:
                rel = rel + ".extra"
                (copy_root / rel).write_bytes(b"")
            self.assertEqual(power_copy.differences(src, copy_root), [f"{kind}: {rel}"])


class RealCopyTest(unittest.TestCase):
    def test_copy_in_the_power_is_exact(self) -> None:
        lines = power_copy.differences(ROOT, COPY)
        self.assertEqual(lines, [], RUN_AGAIN)

    def test_copy_runs_from_a_folder_outside_the_repository(self) -> None:
        if not (COPY / "resurrect" / "builder" / "__main__.py").is_file():
            self.fail(RUN_AGAIN)
        with tempfile.TemporaryDirectory() as tmp, working_folder(Path(tmp)):
            env = ["/usr/bin/env", "-i", f"PYTHONPATH={COPY}", "PYTHONDONTWRITEBYTECODE=1"]
            where = system.run(env + [sys.executable, "-c",
                                      "import resurrect.builder; print(resurrect.builder.__file__)"], timeout=60)
            self.assertEqual(where.returncode, 0, where.stderr.decode())
            loaded = str(Path(where.stdout.decode().strip()).resolve())
            self.assertTrue(loaded.startswith(str(COPY.resolve()) + os.sep), loaded)
            result = system.run(env + [sys.executable, "-m", "resurrect.builder", "--help"], timeout=60)
            self.assertEqual(result.returncode, 0, result.stderr.decode())
            text = result.stdout.decode()
            self.assertIn("check", text)
            self.assertIn("build", text)
            self.assertEqual(list(Path(tmp).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
