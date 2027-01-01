"""AI-Dev-Auto: a small framework with a coding agent, workflow runner, and planner."""

from ai_dev_auto.coding_agent import CodingAgent, ProposedChange
from ai_dev_auto.general_agent import GeneralAgent, PlanResult
from ai_dev_auto.tools import ToolRegistry, default_registry
from ai_dev_auto.workflow_runner import WorkflowResult, WorkflowRunner

__all__ = [
    "CodingAgent",
    "GeneralAgent",
    "PlanResult",
    "ProposedChange",
    "ToolRegistry",
    "WorkflowResult",
    "WorkflowRunner",
    "default_registry",
]

__version__ = "0.1.0"
