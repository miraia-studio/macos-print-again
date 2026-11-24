from __future__ import annotations

import importlib
import sys
import unittest


class SetupTest(unittest.TestCase):
    def test_python_version_and_hypothesis_available(self) -> None:
        self.assertGreaterEqual(sys.version_info[:2], (3, 9))
        importlib.import_module("hypothesis")


if __name__ == "__main__":
    unittest.main()
