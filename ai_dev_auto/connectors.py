"""Local app connectors. Credentials come only from environment variables."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping

from ai_dev_auto.safety import SafetyError, resolve_in_workspace


class ConnectorError(ValueError):
    """Raised when a connector cannot run a step."""


@dataclass(frozen=True)
class ConnectorAction:
    name: str
    kind: str  # read | write
    handler: Callable[[Mapping[str, Any], Mapping[str, str]], Any]


class Connector:
    name: str
    credential_env: str
    actions: dict[str, ConnectorAction]

    def require_credentials(self, env: Mapping[str, str]) -> str:
        value = env.get(self.credential_env, "").strip()
        if not value:
            raise ConnectorError(
                f"Connector {self.name!r} needs credential {self.credential_env} "
                "in the environment."
            )
        return value


class FilesConnector(Connector):
    """Read and write files under FILES_CONNECTOR_ROOT."""

    name = "files"
    credential_env = "FILES_CONNECTOR_ROOT"

    def __init__(self) -> None:
        self.actions = {
            "list": ConnectorAction("list", "read", self._list),
            "read": ConnectorAction("read", "read", self._read),
            "write": ConnectorAction("write", "write", self._write),
        }

    def _root(self, env: Mapping[str, str]) -> Path:
        root = Path(self.require_credentials(env)).expanduser().resolve()
        if not root.is_dir():
            raise ConnectorError(f"FILES_CONNECTOR_ROOT is not a directory: {root}")
        return root

    def _list(self, params: Mapping[str, Any], env: Mapping[str, str]) -> list[str]:
        root = self._root(env)
        rel = str(params.get("path") or ".")
        target = root if rel in {".", ""} else resolve_in_workspace(root, rel)
        if not target.is_dir():
            raise ConnectorError(f"Not a directory: {rel}")
        names = sorted(p.name for p in target.iterdir())
        return names

    def _read(self, params: Mapping[str, Any], env: Mapping[str, str]) -> str:
        root = self._root(env)
        rel = str(params.get("path") or "")
        target = resolve_in_workspace(root, rel)
        if not target.is_file():
            raise ConnectorError(f"File not found: {rel}")
        return target.read_text(encoding="utf-8")

    def _write(self, params: Mapping[str, Any], env: Mapping[str, str]) -> str:
        root = self._root(env)
        rel = str(params.get("path") or "")
        content = params.get("content")
        if content is None:
            raise ConnectorError("write requires params.content")
        target = resolve_in_workspace(root, rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(str(content), encoding="utf-8")
        return rel


class NotesConnector(Connector):
    """A tiny notes app stored as JSON. Token must match NOTES_CONNECTOR_TOKEN."""

    name = "notes"
    credential_env = "NOTES_CONNECTOR_TOKEN"

    def __init__(self) -> None:
        self.actions = {
            "list": ConnectorAction("list", "read", self._list),
            "get": ConnectorAction("get", "read", self._get),
            "add": ConnectorAction("add", "write", self._add),
        }

    def _store_path(self, env: Mapping[str, str]) -> Path:
        self.require_credentials(env)
        raw = env.get("NOTES_CONNECTOR_PATH", "").strip()
        if not raw:
            raise ConnectorError(
                "Connector 'notes' needs NOTES_CONNECTOR_PATH for its local store."
            )
        path = Path(raw).expanduser().resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def _load(self, env: Mapping[str, str]) -> list[dict[str, str]]:
        path = self._store_path(env)
        if not path.is_file():
            return []
        data = json.loads(path.read_text(encoding="utf-8") or "[]")
        if not isinstance(data, list):
            raise ConnectorError("Notes store is corrupt.")
        return data

    def _save(self, env: Mapping[str, str], notes: list[dict[str, str]]) -> None:
        path = self._store_path(env)
        path.write_text(json.dumps(notes, indent=2) + "\n", encoding="utf-8")

    def _list(self, params: Mapping[str, Any], env: Mapping[str, str]) -> list[dict[str, str]]:
        return self._load(env)

    def _get(self, params: Mapping[str, Any], env: Mapping[str, str]) -> dict[str, str]:
        note_id = str(params.get("id") or "")
        for note in self._load(env):
            if note.get("id") == note_id:
                return note
        raise ConnectorError(f"Note not found: {note_id}")

    def _add(self, params: Mapping[str, Any], env: Mapping[str, str]) -> dict[str, str]:
        text = str(params.get("text") or "").strip()
        if not text:
            raise ConnectorError("add requires params.text")
        notes = self._load(env)
        note = {"id": str(len(notes) + 1), "text": text}
        notes.append(note)
        self._save(env, notes)
        return note


class LogConnector(Connector):
    """Append-only local log. Token must be set as LOG_CONNECTOR_TOKEN."""

    name = "log"
    credential_env = "LOG_CONNECTOR_TOKEN"

    def __init__(self) -> None:
        self.actions = {
            "read": ConnectorAction("read", "read", self._read),
            "append": ConnectorAction("append", "write", self._append),
        }

    def _path(self, env: Mapping[str, str]) -> Path:
        self.require_credentials(env)
        raw = env.get("LOG_CONNECTOR_PATH", "").strip()
        if not raw:
            raise ConnectorError(
                "Connector 'log' needs LOG_CONNECTOR_PATH for its local log file."
            )
        path = Path(raw).expanduser().resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def _read(self, params: Mapping[str, Any], env: Mapping[str, str]) -> str:
        path = self._path(env)
        if not path.is_file():
            return ""
        return path.read_text(encoding="utf-8")

    def _append(self, params: Mapping[str, Any], env: Mapping[str, str]) -> str:
        message = str(params.get("message") or "")
        if not message:
            raise ConnectorError("append requires params.message")
        path = self._path(env)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(message + "\n")
        return message


def default_connectors() -> dict[str, Connector]:
    connectors = [FilesConnector(), NotesConnector(), LogConnector()]
    return {item.name: item for item in connectors}


def current_environ() -> dict[str, str]:
    return dict(os.environ)
