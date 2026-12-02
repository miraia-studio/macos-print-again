from __future__ import annotations

# Compile iphone/Sources/Logic.swift with iphone/Tests/LogicTests.swift and
# run the result (iphone-printing design, "Tests"). Skipped without swiftc.

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOGIC = ROOT / "iphone" / "Sources" / "Logic.swift"
TESTS = ROOT / "iphone" / "Tests" / "LogicTests.swift"


@unittest.skipUnless(shutil.which("swiftc"), "swiftc not found")
class SwiftLogicTest(unittest.TestCase):
    def test_logic(self):
        with tempfile.TemporaryDirectory(prefix="synthetic-swift-") as tmp:
            binary = Path(tmp) / "logic-tests"
            built = subprocess.run(
                ["swiftc", "-parse-as-library", str(LOGIC), str(TESTS), "-o", str(binary)],
                capture_output=True, text=True, timeout=600)
            self.assertEqual(built.returncode, 0, built.stderr)
            ran = subprocess.run([str(binary)], capture_output=True, text=True, timeout=60)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
        self.assertEqual(ran.stdout, "OK\n")


if __name__ == "__main__":
    unittest.main()
