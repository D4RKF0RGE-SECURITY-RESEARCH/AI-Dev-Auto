"""Shared guards: local paths, blocked requests, and secret redaction."""

from __future__ import annotations

import re
from pathlib import Path

# Requests that must not be planned, coded, or executed by this framework.
_BLOCKED_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\bexploit(?:s|ing|ation)?\b",
        r"\bmalware\b",
        r"\bransomware\b",
        r"\bkeylogger\b",
        r"\bcredential[\s-]?theft\b",
        r"\bsteal(?:ing)?\s+(?:credentials?|passwords?|tokens?|secrets?)\b",
        r"\bunauthorized[\s-]?access\b",
        r"\bprivilege[\s-]?escalation\b",
        r"\breverse[\s-]?shell\b",
        r"\bphishing\b",
        r"\bddos\b",
        r"\bsql[\s-]?injection\b",
        r"\battack\s+tool",
        r"\bhack\s+into\b",
        r"\bbypass\s+(?:auth|authentication|authorization)\b",
    )
)

_SECRET_ENV_HINT = re.compile(r"(TOKEN|SECRET|PASSWORD|API_KEY|CREDENTIAL)", re.IGNORECASE)


class SafetyError(ValueError):
    """Raised when a request or path is refused by framework policy."""


def refuse_if_blocked(text: str, *, what: str = "request") -> None:
    """Refuse text that asks for exploit, theft, or attack capability."""
    if not text:
        return
    for pattern in _BLOCKED_PATTERNS:
        if pattern.search(text):
            raise SafetyError(
                f"Refused {what}: this framework does not provide exploit, "
                "credential-theft, unauthorized-access, malware, or attack tooling."
            )


def resolve_in_workspace(workspace: Path, relative: str) -> Path:
    """Resolve *relative* inside *workspace*; refuse traversal and escapes."""
    if not relative or relative.strip() == "":
        raise SafetyError("Path is required.")
    candidate = Path(relative)
    if candidate.is_absolute():
        raise SafetyError(f"Absolute paths are not allowed: {relative}")
    root = workspace.resolve()
    target = (root / candidate).resolve()
    try:
        target.relative_to(root)
    except ValueError as exc:
        raise SafetyError(f"Path escapes the workspace: {relative}") from exc
    return target


def is_secret_env_name(name: str) -> bool:
    return bool(_SECRET_ENV_HINT.search(name))


def redact_mapping(values: dict[str, object]) -> dict[str, object]:
    """Copy a mapping, replacing values whose keys look like secrets."""
    redacted: dict[str, object] = {}
    for key, value in values.items():
        if is_secret_env_name(str(key)):
            redacted[key] = "***"
        else:
            redacted[key] = value
    return redacted
