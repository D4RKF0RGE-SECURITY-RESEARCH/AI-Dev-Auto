"""Registered tools the general agent is allowed to call."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from ai_dev_auto.coding_agent import CodingAgent
from ai_dev_auto.safety import SafetyError, refuse_if_blocked, resolve_in_workspace
from ai_dev_auto.workflow_runner import WorkflowRunner


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    handler: Callable[..., Any]


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        refuse_if_blocked(tool.name, what="tool name")
        refuse_if_blocked(tool.description, what="tool description")
        if tool.name in self._tools:
            raise SafetyError(f"Tool already registered: {tool.name}")
        self._tools[tool.name] = tool

    def names(self) -> list[str]:
        return sorted(self._tools)

    def get(self, name: str) -> Tool:
        refuse_if_blocked(name, what="tool name")
        try:
            return self._tools[name]
        except KeyError as exc:
            raise SafetyError(
                f"Unknown tool {name!r}. The agent may only call registered tools: "
                f"{', '.join(self.names()) or '(none)'}"
            ) from exc

    def call(self, name: str, **kwargs: Any) -> Any:
        return self.get(name).handler(**kwargs)


def default_registry(
    workspace: Path,
    *,
    workflow_env: dict[str, str] | None = None,
    confirm_writes: bool = False,
) -> ToolRegistry:
    workspace = Path(workspace).resolve()
    registry = ToolRegistry()

    def list_workspace(path: str = ".") -> list[str]:
        target = workspace if path in {".", ""} else resolve_in_workspace(workspace, path)
        if not target.exists():
            raise SafetyError(f"Path not found: {path}")
        if target.is_file():
            return [target.name]
        return sorted(item.name for item in target.iterdir())

    def read_workspace_file(path: str) -> str:
        target = resolve_in_workspace(workspace, path)
        if not target.is_file():
            raise SafetyError(f"File not found: {path}")
        return target.read_text(encoding="utf-8")

    def propose_code_change(prompt: str) -> dict:
        change = CodingAgent(workspace).propose(prompt, apply=False)
        return change.to_dict()

    def run_workflow(spec: dict, confirm: bool = False) -> dict:
        runner = WorkflowRunner(env=workflow_env)
        # Writes still require the caller's confirm flag; the registry default
        # cannot silently elevate an unconfirmed write.
        allowed = bool(confirm) and bool(confirm_writes)
        return runner.run(spec, confirm=allowed).to_dict()

    def list_tools() -> list[str]:
        return registry.names()

    registry.register(
        Tool("list_workspace", "List files in the local workspace.", list_workspace)
    )
    registry.register(
        Tool(
            "read_workspace_file",
            "Read a text file from the local workspace.",
            read_workspace_file,
        )
    )
    registry.register(
        Tool(
            "propose_code_change",
            "Propose a local code change from a prompt. Does not push or deploy.",
            propose_code_change,
        )
    )
    registry.register(
        Tool(
            "run_workflow",
            "Run a local workflow. Write actions require confirmation.",
            run_workflow,
        )
    )
    registry.register(
        Tool("list_tools", "List tools registered in this framework.", list_tools)
    )
    return registry
