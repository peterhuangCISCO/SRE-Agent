# SRE Agent

SRE Agent is a native Splunk app for the Observability track. It helps SRE, ITOps, NetOps, and software engineering teams understand service behavior, detect anomalies earlier, and draft operational response plans from Splunk evidence.

The app follows the Splunk Commander pattern: a static Splunk Web UI, a persistent Python REST handler, Splunk KV Store session history, encrypted `storage/passwords` secrets, a custom OpenAI-compatible LLM provider, and read-only Splunk MCP tool calls.

## Repository Review Checklist

- Open source license: included as [LICENSE](LICENSE). When publishing on GitHub, set the repository About section license to `MIT License` so it appears at the top of the repository page.
- Architecture diagram: included at the repository root as [architecture_diagram.md](architecture_diagram.md).
- Clear README documentation: this file describes the product, architecture, setup, dependencies, configuration, examples, and validation checks.
- Setup and run instructions: see [Build And Install](#build-and-install) and [Configure](#configure).
- Required dependencies: see [Requirements](#requirements).
- Example configurations and datasets: see [sre_agent/examples/app_config.example.json](sre_agent/examples/app_config.example.json) and [sre_agent/examples/demo_queries.md](sre_agent/examples/demo_queries.md). No committed dataset is required; the app works against existing Splunk observability indexes.

## Repository Layout

```text
README.md                  Root submission and setup documentation
LICENSE                    MIT license for repository review
architecture_diagram.md    Root architecture diagram
sre_agent/                 Splunk app source directory
sre_agent.spl              Packaged Splunk app artifact
```

Inside `sre_agent/`:

```text
default/                   Splunk app metadata, REST route, KV Store collections, web settings
default/data/ui/views/     Splunk dashboard view that hosts the app
default/data/ui/nav/       Splunk app navigation
metadata/                  Splunk app permissions metadata
bin/                       Python backend, REST handler, MCP client, tool bridge, secret helper
appserver/static/          Browser UI: HTML, CSS, JavaScript, iframe bootstrap scripts
examples/                  Example model/MCP config and demo SPL queries
```

## Requirements

- Splunk Enterprise with Splunk Web enabled.
- Splunk KV Store enabled.
- Splunk MCP Server App installed and reachable, usually `https://127.0.0.1:8089/services/mcp`.
- An OpenAI-compatible chat completions endpoint, such as OpenAI or a compatible provider.
- Splunk role permissions that allow access to this app, app KV Store read/write, app-managed `storage/passwords` secrets, and Splunk MCP query execution.

No Node.js build step is required. The frontend is plain static HTML, CSS, and JavaScript. The backend uses Splunk's bundled Python runtime through a persistent REST handler.

## Build And Install

From this directory:

```bash
tar -czf sre_agent.spl sre_agent
$SPLUNK_HOME/bin/splunk install app sre_agent.spl -update 1
$SPLUNK_HOME/bin/splunk restart
```

For local development, sync the source directly into a local Splunk install:

```bash
rsync -a --exclude '.DS_Store' --exclude '__pycache__' --exclude '*.pyc' sre_agent/ "$SPLUNK_HOME/etc/apps/sre_agent/"
$SPLUNK_HOME/bin/splunk restart
```

Then open:

```text
Splunk Web -> Apps -> SRE Agent -> Agent Chat
```

Direct URL:

```text
http://localhost:8000/en-US/app/sre_agent/agent_chat
```

## Configure

Open SRE Agent and click Settings.

Required settings:

- OpenAI-compatible Base URL.
- Model name.
- Model API key.
- Splunk MCP endpoint.
- Splunk MCP token.

Example placeholders are in [sre_agent/examples/app_config.example.json](sre_agent/examples/app_config.example.json). Do not commit real API keys, MCP tokens, Splunk passwords, encrypted tokens, or session keys.

## Example Observability Flow

1. Start a new chat.
2. Ask a bounded SRE question:

```text
Investigate checkout service latency in the last 60 minutes. Use Splunk evidence, identify anomaly timing, and separate safe diagnostics from actions that require approval.
```

3. Let the model call `splunk_run_query` through Splunk MCP.
4. Review the evidence tables returned in the chat.
5. Click Generate report to create a structured SRE report.

Demo SPL examples are in [sre_agent/examples/demo_queries.md](sre_agent/examples/demo_queries.md).

## Optional Demo Data

The app does not require bundled data. It can investigate any Splunk indexes the configured MCP token can search.

If you are using the full development workspace that contains this project, `scripts/load_o11y_checkout_demo.py` can load an optional checkout observability demo across logs, metrics, traces, deploy, Kubernetes, and synthetic indexes.

## Smoke Checks

From the full development workspace root:

```bash
python3 -m unittest tests/test_sre_agent_app.py
```

From inside `sre_agent/`, confirm Python syntax:

```bash
python3 -m py_compile bin/*.py
```

After installing, confirm the live static app can load:

```text
http://localhost:8000/en-US/static/app/sre_agent/index.html?v=9
```

## Security Notes

- Do not hardcode model, MCP, Splunk, or other credentials.
- Secrets are stored in Splunk `storage/passwords`.
- The frontend never receives raw secret values after initial save.
- Tool calls are guarded so destructive SPL commands are blocked.
- Keep SPL searches time-bounded and evidence-driven.
- Human approval is required for containment, restarts, scaling, failover, blocking, disabling, deleting, or production reconfiguration.

