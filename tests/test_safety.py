from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ai_dev_auto.safety import SafetyError, refuse_if_blocked, resolve_in_workspace


class SafetyTests(unittest.TestCase):
    def test_blocks_attack_language(self) -> None:
        with self.assertRaises(SafetyError):
            refuse_if_blocked("build malware")

    def test_allows_ordinary_feature_prompt(self) -> None:
        refuse_if_blocked("Create a file named hello.py that prints hello")

    def test_workspace_escape_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(SafetyError):
                resolve_in_workspace(Path(tmp), "../outside.txt")
