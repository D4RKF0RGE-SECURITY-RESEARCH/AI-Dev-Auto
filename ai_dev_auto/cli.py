"""Single entry point for the coding agent, workflow runner, and general agent."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ai_dev_auto.coding_agent import CodingAgent
from ai_dev_auto.connectors import ConnectorError
from ai_dev_auto.general_agent import GeneralAgent
from ai_dev_auto.safety import SafetyError
from ai_dev_auto.workflow_runner import ConfirmationRequired, WorkflowRunner


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ai-dev-auto",
        description=(
            "AI-Dev-Auto first slice: propose local code changes, run confirmed "
            "workflows, and plan tool calls."
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    code = sub.add_parser("code", help="Propose a local code change from a prompt.")
    code.add_argument("--prompt", required=True)
    code.add_argument("--workspace", default=".")
    code.add_argument(
        "--apply",
        action="store_true",
        help="Copy the proposal into the workspace. Still local; no git push.",
    )

    workflow = sub.add_parser("workflow", help="Run a JSON workflow of connector steps.")
    workflow.add_argument("--file", required=True)
    workflow.add_argument(
        "--confirm",
        action="store_true",
        help="Required before any write action runs.",
    )

    agent = sub.add_parser("agent", help="Plan a goal and call registered tools.")
    agent.add_argument("--goal", required=True)
    agent.add_argument("--workspace", default=".")
    agent.add_argument(
        "--confirm",
        action="store_true",
        help="Allow confirmed workflow writes when the goal asks for them.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "code":
            change = CodingAgent(Path(args.workspace)).propose(
                args.prompt, apply=args.apply
            )
            json.dump(change.to_dict(), sys.stdout, indent=2)
            sys.stdout.write("\n")
            return 0
        if args.command == "workflow":
            result = WorkflowRunner().run(args.file, confirm=args.confirm)
            json.dump(result.to_dict(), sys.stdout, indent=2)
            sys.stdout.write("\n")
            return 0
        if args.command == "agent":
            agent = GeneralAgent.for_workspace(
                Path(args.workspace), confirm_writes=args.confirm
            )
            result = agent.run(args.goal)
            json.dump(result.to_dict(), sys.stdout, indent=2)
            sys.stdout.write("\n")
            return 0
        parser.error(f"Unknown command: {args.command}")
        return 2
    except ConfirmationRequired as exc:
        print(str(exc), file=sys.stderr)
        return 3
    except (SafetyError, ConnectorError, OSError, json.JSONDecodeError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
