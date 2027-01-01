"""General agent: plan a short sequence of steps and call registered tools only."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ai_dev_auto.safety import SafetyError, refuse_if_blocked
from ai_dev_auto.tools import ToolRegistry, default_registry


@dataclass
class PlanStep:
    tool: str
    args: dict[str, Any]
    reason: str


@dataclass
class PlanResult:
    goal: str
    steps: list[PlanStep] = field(default_factory=list)
    outputs: list[Any] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "goal": self.goal,
            "steps": [
                {"tool": step.tool, "args": step.args, "reason": step.reason}
                for step in self.steps
            ],
            "outputs": self.outputs,
        }


class GeneralAgent:
    """Rule-based planner. No model download, no unregistered tools."""

    def __init__(self, registry: ToolRegistry) -> None:
        self.registry = registry

    @classmethod
    def for_workspace(
        cls,
        workspace: Path,
        *,
        workflow_env: dict[str, str] | None = None,
        confirm_writes: bool = False,
    ) -> "GeneralAgent":
        return cls(
            default_registry(
                workspace,
                workflow_env=workflow_env,
                confirm_writes=confirm_writes,
            )
        )

    def plan(self, goal: str) -> list[PlanStep]:
        refuse_if_blocked(goal, what="goal")
        text = goal.strip()
        if not text:
            raise SafetyError("Goal is required.")

        steps: list[PlanStep] = []
        lowered = text.lower()

        if "list tools" in lowered or lowered in {"tools", "help"}:
            steps.append(PlanStep("list_tools", {}, "Show the registered tool catalog."))
            return self._only_registered(steps)

        if re.search(r"\blist\b.*\b(files|workspace|directory)\b", lowered) or lowered.startswith(
            "list "
        ):
            path = "."
            match = re.search(r"(?:in|under)\s+([\w./-]+)", text, re.IGNORECASE)
            if match:
                path = match.group(1)
            steps.append(
                PlanStep("list_workspace", {"path": path}, "Inspect the local workspace.")
            )
            return self._only_registered(steps)

        read_match = re.search(
            r"\bread\s+(?:file\s+)?[`'\"]?([\w./-]+\.[A-Za-z0-9]+)[`'\"]?",
            text,
            re.IGNORECASE,
        )
        if read_match:
            steps.append(
                PlanStep(
                    "list_workspace",
                    {"path": "."},
                    "Confirm the workspace before reading.",
                )
            )
            steps.append(
                PlanStep(
                    "read_workspace_file",
                    {"path": read_match.group(1)},
                    "Read the requested local file.",
                )
            )
            return self._only_registered(steps)

        if "workflow" in lowered or re.search(r"\bconnector\b", lowered):
            spec = _extract_json_object(text)
            if spec is None:
                raise SafetyError(
                    "Workflow goals must include a JSON object with a steps list."
                )
            confirm = bool(re.search(r"\bconfirm(?:ed)?\b", lowered))
            steps.append(
                PlanStep(
                    "run_workflow",
                    {"spec": spec, "confirm": confirm},
                    "Run the workflow through registered connectors.",
                )
            )
            return self._only_registered(steps)

        # Default: treat the goal as a coding request.
        steps.append(
            PlanStep(
                "propose_code_change",
                {"prompt": text},
                "Propose a local code change for the requested feature.",
            )
        )
        return self._only_registered(steps)

    def run(self, goal: str) -> PlanResult:
        steps = self.plan(goal)
        result = PlanResult(goal=goal, steps=steps)
        for step in steps:
            result.outputs.append(self.registry.call(step.tool, **step.args))
        return result

    def _only_registered(self, steps: list[PlanStep]) -> list[PlanStep]:
        allowed = set(self.registry.names())
        for step in steps:
            if step.tool not in allowed:
                raise SafetyError(
                    f"Planner produced unregistered tool {step.tool!r}; refusing to run."
                )
        return steps


def _extract_json_object(text: str) -> dict | None:
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    try:
        data = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None
