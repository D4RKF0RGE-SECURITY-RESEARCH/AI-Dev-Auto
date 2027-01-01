# AI-Dev-Auto
AI Multi-Agent System that can build and automate almost anything

## First slice

This repository starts a small Python framework with three modules behind one entry point:

1. **Coding agent** — accepts a prompt and writes a proposed code change into a local workspace. It does not push, deploy, or run the generated code.
2. **Workflow runner** — runs a short JSON workflow against local connectors (`files`, `notes`, `log`). Credentials come from environment variables. Write actions run only when the caller confirms.
3. **General agent** — plans a few steps and calls only tools registered in the framework.

The stack is Python 3.11+ with the standard library. No model API key is required for this slice; planning and code proposals are deterministic.

### Run

From the repository root:

```bash
python3 -m ai_dev_auto code --prompt "Create a file named hello.py that prints hello" --workspace ./workspace
python3 -m ai_dev_auto agent --goal "read file README.md" --workspace .
```

Workflows need connector credentials in the environment. Example read:

```bash
export FILES_CONNECTOR_ROOT="$PWD/workspace"
python3 -m ai_dev_auto workflow --file examples/read-note.json
```

Write steps are refused unless you pass `--confirm` after reviewing the file:

```bash
python3 -m ai_dev_auto workflow --file examples/write-note.json --confirm
```

Connector environment variables:

| Connector | Credential | Extra path |
| --- | --- | --- |
| `files` | `FILES_CONNECTOR_ROOT` | directory the connector may read or write |
| `notes` | `NOTES_CONNECTOR_TOKEN` | `NOTES_CONNECTOR_PATH` JSON store |
| `log` | `LOG_CONNECTOR_TOKEN` | `LOG_CONNECTOR_PATH` log file |

### Tests

```bash
python3 -m unittest discover -s tests -v
```

### Out of scope for this slice

Hosted model calls, real third-party SaaS OAuth, git push/deploy, executing generated or untrusted code, and any exploit, credential-theft, unauthorized-access, malware, or attack tooling.
