# Architecture Diagram

SRE Agent is a native Splunk app that runs inside Splunk Web. It combines a static browser UI, a persistent Python REST handler, Splunk KV Store, Splunk encrypted secret storage, an OpenAI-compatible model endpoint, and Splunk MCP read-only observability tools.

```mermaid
flowchart TB
    SRE["SRE, ITOps, NetOps, or software engineer"] --> SplunkWeb["Splunk Web"]

    subgraph SREAgent["SRE Agent native app"]
        View["agent_chat.xml<br/>Splunk dashboard view"]
        SPA["Static SPA<br/>index.html, app.js, app.css"]
        Handler["Persistent Python REST handler<br/>bin/agent_handler.py"]
        Tools["Tool bridge<br/>read-only Splunk MCP"]
        KV["Splunk KV Store<br/>sessions, messages, settings, reports"]
        Secrets["Splunk storage/passwords<br/>model and MCP secrets"]
    end

    subgraph External["Configured services"]
        Model["OpenAI-compatible model endpoint<br/>chat/completions"]
        MCP["Splunk MCP Server<br/>splunk_run_query"]
    end

    SplunkWeb --> View
    View --> SPA
    SPA -->|"GET/POST<br/>sre_agent_chat/*"| Handler
    Handler --> KV
    Handler --> Secrets
    Handler --> Model
    Handler --> Tools
    Tools --> MCP
    MCP --> SplunkData["Splunk indexes<br/>logs, metrics, traces, alerts, service events"]
    SplunkData --> MCP
    MCP --> Tools
    Model --> Handler
    Tools --> Handler
    Handler -->|"answer, evidence, SRE reports"| SPA
```

## Data Flow

1. The user opens SRE Agent in Splunk Web.
2. Splunk loads `agent_chat.xml`, which bootstraps the static app from `appserver/static/`.
3. The browser calls the app REST endpoint exposed by `default/restmap.conf`.
4. The Python handler reads app settings from KV Store and secrets from Splunk `storage/passwords`.
5. The handler sends conversation context to the configured OpenAI-compatible model.
6. When the model asks for Splunk evidence, the tool bridge calls Splunk MCP with read-only SPL guardrails.
7. Chat messages, evidence, sessions, and generated SRE reports are saved in Splunk KV Store.

## Trust Boundaries

- Browser UI never stores raw API keys after saving settings.
- Secret values are stored through Splunk `storage/passwords`.
- Model-requested SPL is validated before it is sent to Splunk MCP.
- Restarts, scaling, failover, throttling, blocking, disabling, deleting, or production reconfiguration are not performed automatically.
