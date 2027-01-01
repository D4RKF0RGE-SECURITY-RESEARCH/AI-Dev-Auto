from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ai_dev_auto.connectors import ConnectorError
from ai_dev_auto.workflow_runner import ConfirmationRequired, WorkflowRunner


class WorkflowRunnerTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.files_root = self.root / "files"
        self.files_root.mkdir()
        (self.files_root / "note.txt").write_text("alpha\n", encoding="utf-8")
        self.notes_path = self.root / "notes.json"
        self.log_path = self.root / "app.log"
        self.env = {
            "FILES_CONNECTOR_ROOT": str(self.files_root),
            "NOTES_CONNECTOR_TOKEN": "notes-token",
            "NOTES_CONNECTOR_PATH": str(self.notes_path),
            "LOG_CONNECTOR_TOKEN": "log-token",
            "LOG_CONNECTOR_PATH": str(self.log_path),
        }
        self.runner = WorkflowRunner(env=self.env)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_read_workflow_runs_without_confirm(self) -> None:
        result = self.runner.run(
            {
                "steps": [
                    {
                        "connector": "files",
                        "action": "read",
                        "params": {"path": "note.txt"},
                    }
                ]
            }
        )
        self.assertEqual(result.steps[0].output, "alpha\n")

    def test_write_refused_without_confirm(self) -> None:
        with self.assertRaises(ConfirmationRequired):
            self.runner.run(
                {
                    "steps": [
                        {
                            "connector": "files",
                            "action": "write",
                            "params": {"path": "out.txt", "content": "beta\n"},
                        }
                    ]
                },
                confirm=False,
            )
        self.assertFalse((self.files_root / "out.txt").exists())

    def test_write_runs_with_confirm(self) -> None:
        result = self.runner.run(
            {
                "steps": [
                    {
                        "connector": "files",
                        "action": "write",
                        "params": {"path": "out.txt", "content": "beta\n"},
                    },
                    {
                        "connector": "notes",
                        "action": "add",
                        "params": {"text": "saved"},
                    },
                    {
                        "connector": "log",
                        "action": "append",
                        "params": {"message": "wrote out.txt"},
                    },
                ]
            },
            confirm=True,
        )
        self.assertEqual((self.files_root / "out.txt").read_text(encoding="utf-8"), "beta\n")
        self.assertEqual(result.steps[1].output["text"], "saved")
        self.assertIn("wrote out.txt", self.log_path.read_text(encoding="utf-8"))

    def test_missing_credential_is_refused(self) -> None:
        runner = WorkflowRunner(env={})
        with self.assertRaises(ConnectorError):
            runner.run(
                {
                    "steps": [
                        {
                            "connector": "files",
                            "action": "list",
                            "params": {"path": "."},
                        }
                    ]
                }
            )

    def test_unknown_connector_is_refused(self) -> None:
        with self.assertRaises(ConnectorError):
            self.runner.run(
                {"steps": [{"connector": "email", "action": "send", "params": {}}]}
            )
