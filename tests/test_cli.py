from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from ai_dev_auto.cli import main


class CliTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.workspace = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_code_command(self) -> None:
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            code = main(
                [
                    "code",
                    "--prompt",
                    "Create a file named hello.py that prints hello",
                    "--workspace",
                    str(self.workspace),
                ]
            )
        self.assertEqual(code, 0)
        payload = json.loads(stdout.getvalue())
        self.assertEqual(payload["files"][0]["path"], "hello.py")

    def test_workflow_write_without_confirm_exits_nonzero(self) -> None:
        files_root = self.workspace / "files"
        files_root.mkdir()
        spec = self.workspace / "flow.json"
        spec.write_text(
            json.dumps(
                {
                    "steps": [
                        {
                            "connector": "files",
                            "action": "write",
                            "params": {"path": "out.txt", "content": "nope"},
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        stderr = io.StringIO()
        env = {**os.environ, "FILES_CONNECTOR_ROOT": str(files_root)}
        with patch.dict(os.environ, env, clear=True), redirect_stderr(stderr):
            code = main(["workflow", "--file", str(spec)])
        self.assertEqual(code, 3)
        self.assertIn("confirm", stderr.getvalue().lower())
        self.assertFalse((files_root / "out.txt").exists())

    def test_agent_command(self) -> None:
        (self.workspace / "readme.txt").write_text("ok\n", encoding="utf-8")
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            code = main(
                [
                    "agent",
                    "--goal",
                    "read file readme.txt",
                    "--workspace",
                    str(self.workspace),
                ]
            )
        self.assertEqual(code, 0)
        payload = json.loads(stdout.getvalue())
        self.assertEqual(payload["outputs"][-1], "ok\n")
