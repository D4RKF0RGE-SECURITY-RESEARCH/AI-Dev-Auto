from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ai_dev_auto.general_agent import GeneralAgent
from ai_dev_auto.safety import SafetyError
from ai_dev_auto.tools import Tool, ToolRegistry
from ai_dev_auto.workflow_runner import ConfirmationRequired


class GeneralAgentTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.workspace = Path(self._tmp.name)
        (self.workspace / "readme.txt").write_text("local\n", encoding="utf-8")
        self.files_root = self.workspace / "appdata"
        self.files_root.mkdir()
        (self.files_root / "note.txt").write_text("from-files\n", encoding="utf-8")
        self.env = {"FILES_CONNECTOR_ROOT": str(self.files_root)}

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_plans_and_reads_a_file(self) -> None:
        agent = GeneralAgent.for_workspace(self.workspace)
        result = agent.run("read file readme.txt")
        tools = [step.tool for step in result.steps]
        self.assertEqual(tools, ["list_workspace", "read_workspace_file"])
        self.assertEqual(result.outputs[-1], "local\n")

    def test_coding_goal_proposes_a_change(self) -> None:
        agent = GeneralAgent.for_workspace(self.workspace)
        result = agent.run("Create a file named hello.py that prints hello")
        self.assertEqual(result.steps[0].tool, "propose_code_change")
        self.assertEqual(result.outputs[0]["files"][0]["path"], "hello.py")

    def test_refuses_unregistered_tool_call(self) -> None:
        registry = ToolRegistry()
        registry.register(Tool("list_tools", "List tools.", lambda: registry.names()))
        agent = GeneralAgent(registry)
        with self.assertRaises(SafetyError):
            agent.registry.call("shell", command="ls")

    def test_refuses_blocked_goal(self) -> None:
        agent = GeneralAgent.for_workspace(self.workspace)
        with self.assertRaises(SafetyError):
            agent.run("plan a reverse shell exploit")

    def test_workflow_write_needs_confirmation(self) -> None:
        agent = GeneralAgent.for_workspace(
            self.workspace, workflow_env=self.env, confirm_writes=False
        )
        goal = (
            'run workflow {"steps":[{"connector":"files","action":"write",'
            '"params":{"path":"out.txt","content":"x"}}]} confirm'
        )
        with self.assertRaises(ConfirmationRequired):
            agent.run(goal)
        self.assertFalse((self.files_root / "out.txt").exists())

    def test_workflow_read_via_agent(self) -> None:
        agent = GeneralAgent.for_workspace(self.workspace, workflow_env=self.env)
        goal = (
            'run workflow {"steps":[{"connector":"files","action":"read",'
            '"params":{"path":"note.txt"}}]}'
        )
        result = agent.run(goal)
        self.assertEqual(result.outputs[0]["steps"][0]["output"], "from-files\n")
