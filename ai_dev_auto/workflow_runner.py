"""Workflow runner: connect a few local apps, with writes behind confirmation."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

from ai_dev_auto.connectors import Connector, ConnectorError, default_connectors
from ai_dev_auto.safety import SafetyError, refuse_if_blocked, redact_mapping


class ConfirmationRequired(PermissionError):
    """Raised when a write step is requested without caller confirmation."""


@dataclass
class StepResult:
    connector: str
    action: str
    kind: str
    output: Any


@dataclass
class WorkflowResult:
    steps: list[StepResult] = field(default_factory=list)
    confirmed: bool = False

    def to_dict(self) -> dict:
        return {
            "confirmed": self.confirmed,
            "steps": [
                {
                    "connector": step.connector,
                    "action": step.action,
                    "kind": step.kind,
                    "output": step.output,
                }
                for step in self.steps
            ],
        }


class WorkflowRunner:
    def __init__(
        self,
        connectors: Mapping[str, Connector] | None = None,
        env: Mapping[str, str] | None = None,
    ) -> None:
        self.connectors = dict(connectors or default_connectors())
        self.env = dict(env) if env is not None else None

    def run(self, spec: Mapping[str, Any] | str | Path, *, confirm: bool = False) -> WorkflowResult:
        workflow = self._load(spec)
        refuse_if_blocked(json.dumps(workflow), what="workflow")
        steps = workflow.get("steps")
        if not isinstance(steps, list) or not steps:
            raise SafetyError("Workflow must include a non-empty steps list.")

        planned = [self._validate_step(step) for step in steps]
        if any(kind == "write" for _, _, kind, _ in planned) and not confirm:
            raise ConfirmationRequired(
                "This workflow includes a write action. Re-run with confirm=True "
                "(CLI: --confirm) after reviewing the steps."
            )

        env = self._env()
        result = WorkflowResult(confirmed=confirm)
        for connector_name, action_name, kind, params in planned:
            connector = self.connectors[connector_name]
            action = connector.actions[action_name]
            try:
                output = action.handler(params, env)
            except ConnectorError:
                raise
            except Exception as exc:  # noqa: BLE001 - surface connector failures cleanly
                raise ConnectorError(str(exc)) from exc
            result.steps.append(
                StepResult(
                    connector=connector_name,
                    action=action_name,
                    kind=kind,
                    output=output,
                )
            )
        return result

    def _validate_step(self, step: Any) -> tuple[str, str, str, dict]:
        if not isinstance(step, dict):
            raise SafetyError("Each workflow step must be an object.")
        connector_name = str(step.get("connector") or "")
        action_name = str(step.get("action") or "")
        params = step.get("params") or {}
        if not isinstance(params, dict):
            raise SafetyError("Step params must be an object.")
        refuse_if_blocked(json.dumps(step), what="workflow step")
        if connector_name not in self.connectors:
            raise ConnectorError(f"Unknown connector: {connector_name}")
        connector = self.connectors[connector_name]
        if action_name not in connector.actions:
            raise ConnectorError(
                f"Unknown action {action_name!r} for connector {connector_name!r}"
            )
        kind = connector.actions[action_name].kind
        return connector_name, action_name, kind, params

    def _load(self, spec: Mapping[str, Any] | str | Path) -> dict:
        if isinstance(spec, Mapping):
            return dict(spec)
        path = Path(spec)
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise SafetyError("Workflow file must contain a JSON object.")
        return data

    def _env(self) -> dict[str, str]:
        if self.env is not None:
            return dict(self.env)
        import os

        return dict(os.environ)

    def describe(self) -> dict:
        """Public connector catalog without credential values."""
        catalog = {}
        for name, connector in self.connectors.items():
            catalog[name] = {
                "credential_env": connector.credential_env,
                "actions": {
                    action_name: action.kind
                    for action_name, action in connector.actions.items()
                },
            }
        return redact_mapping(catalog)
