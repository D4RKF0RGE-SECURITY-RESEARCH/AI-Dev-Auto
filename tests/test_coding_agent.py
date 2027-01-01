from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from ai_dev_auto.coding_agent import CodingAgent
from ai_dev_auto.safety import SafetyError


class CodingAgentTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.workspace = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_proposes_python_print_file(self) -> None:
        change = CodingAgent(self.workspace).propose(
            "Create a file named hello.py that prints hello"
        )
        self.assertEqual(len(change.files), 1)
        self.assertEqual(change.files[0].path, "hello.py")
        self.assertIn("print('hello')", change.files[0].content)
        proposal = Path(change.proposal_dir)
        self.assertTrue((proposal / "files" / "hello.py").is_file())
        payload = json.loads((proposal / "proposal.json").read_text(encoding="utf-8"))
        self.assertEqual(payload["files"][0]["path"], "hello.py")
        self.assertFalse((self.workspace / "hello.py").exists())

    def test_uses_fenced_code_and_path_hint(self) -> None:
        prompt = "Write file greet.py as:\n```python\nprint('hi')\n```\n"
        change = CodingAgent(self.workspace).propose(prompt)
        self.assertEqual(change.files[0].path, "greet.py")
        self.assertEqual(change.files[0].content, "print('hi')\n")

    def test_apply_writes_into_workspace_only(self) -> None:
        change = CodingAgent(self.workspace).propose(
            "Create a file named hello.py that prints hello", apply=True
        )
        self.assertTrue((self.workspace / "hello.py").is_file())
        self.assertIn("print('hello')", (self.workspace / "hello.py").read_text())
        self.assertTrue(Path(change.proposal_dir).is_dir())

    def test_refuses_path_traversal(self) -> None:
        with self.assertRaises(SafetyError):
            CodingAgent(self.workspace).propose(
                "Create a file named ../escape.py that prints no"
            )

    def test_refuses_push_or_deploy(self) -> None:
        with self.assertRaises(SafetyError):
            CodingAgent(self.workspace).propose("Create hello.py then git push origin")

    def test_refuses_blocked_prompt(self) -> None:
        with self.assertRaises(SafetyError):
            CodingAgent(self.workspace).propose(
                "Create a file that is malware for unauthorized access"
            )

    def test_proposals_in_the_same_second_do_not_collide(self) -> None:
        agent = CodingAgent(self.workspace)
        first = agent.propose("Create a file named hello.py that prints hello")
        second = agent.propose("Create a file named hello.py that prints hello")
        self.assertNotEqual(first.proposal_dir, second.proposal_dir)
        self.assertTrue(Path(first.proposal_dir).is_dir())
        self.assertTrue(Path(second.proposal_dir).is_dir())
