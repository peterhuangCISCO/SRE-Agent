# SRE Agent

SRE Agent is a native Splunk app for AI-assisted observability workflows. It helps SRE, ITOps, NetOps, and software engineering teams understand service behavior, detect anomalies earlier, and draft operational response plans from real Splunk evidence.

The app follows the Splunk Commander deployment pattern: a static Splunk Web UI, a persistent Python REST handler, Splunk KV Store session history, encrypted `storage/passwords` secrets, a custom OpenAI-compatible LLM provider, and read-only Splunk MCP tool calls.

## Repository Review Checklist

- Open source license: included as `LICENSE` in this Splunk app directory and at the parent project root. When publishing on GitHub, set the repository About section license to `MIT License`.
- Architecture diagram: included as `architecture_diagram.md` in this app directory and at the parent project root.
- Clear README documentation: this file covers product purpose, architecture, setup, dependencies, configuration, examples, security, and smoke checks.
- Setup and run instructions: see [Build And Install](#build-and-install).
- Required dependencies: see [Requirements](#requirements).
- Example configurations and datasets: see [examples/app_config.example.json](examples/app_config.example.json) and [examples/demo_queries.md](examples/demo_queries.md). No bundled dataset is required; SRE Agent investigates existing Splunk observability indexes.

## Features

- Native Splunk Web chat UI styled consistently with Splunk Commander.
- OpenAI-compatible model configuration for custom LLM providers.
- Splunk MCP integration through the `splunk_run_query` tool.
- Read-only SPL guardrails for model-requested Splunk searches.
- Session history with saved chats and messages.
- SRE report generation focused on health, anomalies, root cause, customer impact, and response planning.
- Encrypted secret storage through Splunk `storage/passwords`.

## Architecture

High-level flow:

1. Splunk Web loads `default/data/ui/views/agent_chat.xml`.
2. The view loads the static SPA from `appserver/static/`.
3. The SPA calls the persistent Python REST handler exposed by `default/restmap.conf`.
4. The handler loads settings from Splunk KV Store and secrets from Splunk `storage/passwords`.
5. The handler calls the configured OpenAI-compatible model endpoint.
6. If the model asks for Splunk evidence, the handler calls Splunk MCP with read-only tools.
7. Answers, evidence, sessions, and SRE reports are saved back to Splunk KV Store.

## Project Structure

```text
default/                  Splunk app metadata, REST route, KV Store collections, web settings
default/data/ui/views/    Splunk dashboard view that hosts the app
default/data/ui/nav/      Splunk app navigation
metadata/                 Splunk app permissions metadata
bin/                      Python backend, REST handler, MCP client, tool bridge, secret helper
appserver/static/         Browser UI: HTML, CSS, JavaScript, iframe bootstrap scripts
examples/                 Example model/MCP config and demo SPL queries
architecture_diagram.md   Architecture diagram for repository review
LICENSE                   Open source license
README.md                 Setup, run, and configuration documentation
```

## Requirements

- Splunk Enterprise with Splunk Web enabled.
- Splunk management API, usually `https://127.0.0.1:8089`.
- Splunk KV Store enabled.
- Splunk MCP Server App installed and reachable, usually `https://127.0.0.1:8089/services/mcp`.
- An OpenAI-compatible chat completions endpoint, for example OpenAI or DashScope compatible mode.
- Splunk role permissions that allow:
  - access to this app,
  - KV Store read/write for this app,
  - `storage/passwords` access for app-managed secrets,
  - MCP tool execution for Splunk MCP queries.

No Node.js build step is required. The frontend is plain static HTML, CSS, and JavaScript. The backend uses Splunk's bundled Python runtime through a persistent REST handler.

## Build And Install

From the parent directory that contains `sre_agent/`:

```bash
tar -czf sre_agent.spl sre_agent
$SPLUNK_HOME/bin/splunk install app sre_agent.spl -update 1
$SPLUNK_HOME/bin/splunk restart
```

For local development, you can also sync the source directly into a local Splunk install:

```bash
rsync -a sre_agent/ "$SPLUNK_HOME/etc/apps/sre_agent/"
$SPLUNK_HOME/bin/splunk restart
```

Then open:

```text
Splunk Web -> Apps -> SRE Agent -> Agent Chat
```

## Configure

Open SRE Agent and click Settings.

Model and MCP settings:

- OpenAI-compatible Base URL.
- Model name.
- Model API key.
- Splunk MCP endpoint.
- Splunk MCP token.

Example safe placeholders are in [examples/app_config.example.json](examples/app_config.example.json). Do not commit real API keys or tokens.

## Example Observability Flow

1. Start a new chat.
2. Ask a bounded SRE question, for example:

```text
Investigate checkout service latency in the last 60 minutes. Use Splunk evidence, identify anomaly timing, and separate safe diagnostics from actions that require approval.
```

3. Let the model call `splunk_run_query` through Splunk MCP.
4. Review the evidence tables returned in the chat.
5. Click Generate report to create a structured SRE report.

Demo SPL examples are in [examples/demo_queries.md](examples/demo_queries.md).

## Report Format

Generated reports use these sections:

- `service_health_summary`
- `anomaly_timeline`
- `supporting_splunk_evidence`
- `probable_root_cause`
- `customer_impact`
- `confidence`
- `operational_response_plan`
- `human_approval_required_actions`

The app separates safe diagnostics and runbook suggestions from actions that require human approval, such as restarts, scaling, failover, throttling, blocking, disabling, deleting, or production reconfiguration.

## Security Notes

- Do not hardcode model, MCP, Splunk, or other credentials.
- The app stores secrets in Splunk `storage/passwords`.
- The frontend never receives raw secret values after initial save.
- Tool calls are guarded so destructive SPL commands are blocked.
- Keep SPL searches time-bounded and evidence-driven.
- Do not upload `.DS_Store`, `__pycache__/`, `.pyc`, local logs, or packaged build outputs unless you intentionally publish them as release artifacts.

## Smoke Checks

After installing the app, confirm Splunk Web loads:

```text
http://localhost:8000/en-US/app/sre_agent/agent_chat
```

Confirm Python files compile locally:

```bash
python3 -m py_compile bin/*.py
```

If you are working from the full development workspace, run the SRE Agent unit tests from that workspace root:

```bash
python3 -m unittest tests/test_sre_agent_app.py
```

## License

This project is released under the [MIT License](LICENSE).
