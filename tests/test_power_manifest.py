from __future__ import annotations
# Tests for the power manifest, power/plugin.json (Requirement 1).
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
POWER = ROOT / "power"
MANIFEST = POWER / "plugin.json"

KEYS = {"$schema", "name", "version", "description", "author", "homepage",
        "repository", "license", "keywords"}
VALUES = {
    "$schema": "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json",
    "name": "printagain-builder",
    "version": "1.0.0",
    "author": {"name": "marie0901"},
    "homepage": "https://miraia-studio.github.io/macos-print-again/",
    "repository": "https://github.com/miraia-studio/macos-print-again",
    "license": "MIT",
}


class ManifestTest(unittest.TestCase):
    def setUp(self) -> None:
        self.manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))

    def test_exact_keys(self) -> None:
        self.assertEqual(set(self.manifest), KEYS)

    def test_values(self) -> None:
        for key, value in VALUES.items():
            self.assertEqual(self.manifest[key], value, key)
        self.assertIsInstance(self.manifest["description"], str)
        self.assertTrue(self.manifest["description"].strip())

    def test_keywords_are_lower_case_texts(self) -> None:
        keywords = self.manifest["keywords"]
        self.assertIsInstance(keywords, list)
        self.assertTrue(keywords)
        for word in keywords:
            self.assertIsInstance(word, str)
            self.assertTrue(word.strip())
            self.assertEqual(word, word.lower())

    def test_no_mcp_server(self) -> None:
        self.assertEqual([p for p in POWER.rglob("*") if "mcp" in p.name.lower()], [])


if __name__ == "__main__":
    unittest.main()
