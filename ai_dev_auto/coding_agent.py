"""Coding agent: turn a prompt into a proposed local code change.

The agent writes files only under the given workspace. It does not push,
deploy, install packages, or run the generated code.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
import uuid
from datetime import datetime, timezone
from pathlib import Path

from ai_dev_auto.safety import SafetyError, refuse_if_blocked, resolve_in_workspace

_FORBIDDEN_ACTIONS = re.compile(
    r"\b(git\s+push|deploy|publish\s+to|npm\s+publish|pip\s+install|"
    r"curl\s+|wget\s+|ssh\s+|rm\s+-rf)\b",
    re.IGNORECASE,
)

_CREATE_FILE = re.compile(
    r"(?:create|write|add)\s+(?:a\s+)?(?:file\s+)?(?:named\s+|called\s+)?"
    r"[`'\"]?(?P<path>[\w./-]+\.[A-Za-z0-9]+)[`'\"]?"
    r"(?:\s+(?:that|which|to)\s+(?P<desc>.+))?",
    re.IGNORECASE,
)

_PRINTS = re.compile(
    r"prints?\s+(?:the\s+)?(?:message\s+)?[`'\"]?(?P<msg>.+?)[`'\"]?\s*$",
    re.IGNORECASE,
)

_ADD_FUNCTION = re.compile(
    r"add\s+(?:a\s+)?function\s+(?P<name>[A-Za-z_]\w*)\s+to\s+"
    r"[`'\"]?(?P<path>[\w./-]+\.[A-Za-z0-9]+)[`'\"]?"
    r"(?:\s+(?:that|which)\s+(?P<desc>.+))?",
    re.IGNORECASE,
)

_FENCE = re.compile(r"```(?:\w+)?\n(.*?)```", re.DOTALL)
_PATH_HINT = re.compile(
    r"(?:file|path|in|into|as)\s+[`'\"]?(?P<path>[\w./-]+\.[A-Za-z0-9]+)[`'\"]?",
    re.IGNORECASE,
)


@dataclass
class ProposedFile:
    path: str
    content: str
    action: str  # create | update


@dataclass
class ProposedChange:
    prompt: str
    workspace: str
    proposal_dir: str
    files: list[ProposedFile] = field(default_factory=list)
    notes: str = ""

    def to_dict(self) -> dict:
        return {
            "prompt": self.prompt,
            "workspace": self.workspace,
            "proposal_dir": self.proposal_dir,
            "notes": self.notes,
            "files": [
                {"path": item.path, "action": item.action, "content": item.content}
                for item in self.files
            ],
        }


class CodingAgent:
    """Propose a local code change from a natural-language prompt."""

    def __init__(self, workspace: Path) -> None:
        self.workspace = Path(workspace).resolve()

    def propose(self, prompt: str, *, apply: bool = False) -> ProposedChange:
        refuse_if_blocked(prompt, what="coding prompt")
        if _FORBIDDEN_ACTIONS.search(prompt):
            raise SafetyError(
                "Refused coding prompt: the coding agent only proposes local "
                "file changes. It does not push, deploy, install, or run remote commands."
            )

        self.workspace.mkdir(parents=True, exist_ok=True)
        files = self._plan_files(prompt)
        if not files:
            raise SafetyError("Could not derive a local file change from the prompt.")

        for item in files:
            resolve_in_workspace(self.workspace, item.path)

        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        proposal_id = f"{stamp}-{uuid.uuid4().hex[:8]}"
        proposal_root = resolve_in_workspace(
            self.workspace, f".ai-dev-auto/proposals/{proposal_id}"
        )
        files_root = proposal_root / "files"
        files_root.mkdir(parents=True, exist_ok=True)

        for item in files:
            dest = resolve_in_workspace(files_root, item.path)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(item.content, encoding="utf-8")

        change = ProposedChange(
            prompt=prompt,
            workspace=str(self.workspace),
            proposal_dir=str(proposal_root),
            files=files,
            notes=(
                "Proposed change only. Review the files under the proposal "
                "directory before applying them to the workspace."
            ),
        )
        (proposal_root / "proposal.json").write_text(
            json.dumps(change.to_dict(), indent=2) + "\n", encoding="utf-8"
        )
        (proposal_root / "PROPOSAL.md").write_text(
            self._render_markdown(change), encoding="utf-8"
        )

        if apply:
            self.apply(change)
            change.notes = "Proposed change applied to the local workspace only."
        return change

    def apply(self, change: ProposedChange) -> None:
        """Copy proposed files into the workspace. Still local; no git operations."""
        for item in change.files:
            dest = resolve_in_workspace(self.workspace, item.path)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(item.content, encoding="utf-8")

    def _plan_files(self, prompt: str) -> list[ProposedFile]:
        fenced = _FENCE.search(prompt)
        if fenced:
            hint = _PATH_HINT.search(prompt)
            rel = hint.group("path") if hint else "proposed.py"
            return [self._file_entry(rel, fenced.group(1).rstrip() + "\n")]

        add_fn = _ADD_FUNCTION.search(prompt)
        if add_fn:
            return [self._add_function(add_fn)]

        created = _CREATE_FILE.search(prompt)
        if created:
            rel = created.group("path")
            desc = (created.group("desc") or prompt).strip()
            return [self._file_entry(rel, self._content_for(rel, desc, prompt))]

        # Fallback: a small module whose docstring records the request.
        slug = _slug(prompt) or "feature"
        rel = f"{slug}.py"
        return [self._file_entry(rel, self._fallback_module(prompt))]

    def _add_function(self, match: re.Match[str]) -> ProposedFile:
        rel = match.group("path")
        name = match.group("name")
        desc = (match.group("desc") or f"implement {name}").strip()
        existing = ""
        live = self.workspace / rel
        if live.is_file():
            existing = live.read_text(encoding="utf-8")
        body = (
            f"\n\ndef {name}():\n"
            f'    """{desc}"""\n'
            f"    raise NotImplementedError({name!r})\n"
        )
        if f"def {name}(" in existing:
            content = existing
        else:
            content = (existing.rstrip() + body) if existing else body.lstrip()
        return self._file_entry(rel, content if content.endswith("\n") else content + "\n")

    def _file_entry(self, rel: str, content: str) -> ProposedFile:
        action = "update" if (self.workspace / rel).is_file() else "create"
        return ProposedFile(path=rel, content=content, action=action)

    def _content_for(self, rel: str, desc: str, prompt: str) -> str:
        suffix = Path(rel).suffix.lower()
        printed = _PRINTS.search(desc) or _PRINTS.search(prompt)
        if printed and suffix in {".py", ".js", ".ts"}:
            message = printed.group("msg").strip().strip("\"'")
            if suffix == ".py":
                return f"print({message!r})\n"
            return f"console.log({json.dumps(message)});\n"
        if suffix == ".md":
            return f"# {Path(rel).stem}\n\n{desc}\n"
        if suffix == ".json":
            return json.dumps({"description": desc, "prompt": prompt}, indent=2) + "\n"
        if suffix == ".py":
            return self._fallback_module(prompt, desc=desc)
        return f"{desc}\n"

    def _fallback_module(self, prompt: str, desc: str | None = None) -> str:
        summary = (desc or prompt).strip().replace('"""', "'''")
        return (
            f'"""Proposed implementation for: {summary}"""\n\n'
            "def run() -> None:\n"
            f'    """Entry point for the requested feature."""\n'
            f"    raise NotImplementedError({summary!r})\n\n\n"
            'if __name__ == "__main__":\n'
            "    run()\n"
        )

    def _render_markdown(self, change: ProposedChange) -> str:
        lines = [
            "# Proposed code change",
            "",
            f"Prompt: {change.prompt}",
            "",
            change.notes,
            "",
            "## Files",
            "",
        ]
        for item in change.files:
            lines.append(f"- `{item.path}` ({item.action})")
        lines.append("")
        return "\n".join(lines)


def _slug(text: str) -> str:
    words = re.findall(r"[A-Za-z0-9]+", text.lower())
    return "_".join(words[:6])
