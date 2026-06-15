# Architecture Diagram

SRE Agent is a native Splunk Observability app. It combines a static browser UI, a persistent Python REST handler, Splunk KV Store, Splunk encrypted secret storage, an OpenAI-compatible model endpoint, and Splunk MCP read-only observability tools.

```mermaid
flowchart TB
    User["SRE, ITOps, NetOps, or software engineer"] --> SplunkWeb["Splunk Web"]

    subgraph App["SRE Agent native Splunk app"]
        View["agent_chat.xml<br/>Splunk dashboard view"]
        StaticUI["Static SPA<br/>index.html, app.js, app.css"]
        Handler["Persistent Python REST handler<br/>bin/agent_handler.py"]
        Guardrails["Read-only SPL guardrails<br/>bin/tools.py"]
        KV["Splunk KV Store<br/>sessions, messages, settings, reports"]
        Secrets["Splunk storage/passwords<br/>model and MCP secrets"]
    end

    subgraph Providers["Configured providers"]
        LLM["OpenAI-compatible model endpoint<br/>chat/completions"]
        MCP["Splunk MCP Server<br/>splunk_run_query"]
    end

    SplunkWeb --> View
    View --> StaticUI
    StaticUI -->|"GET/POST<br/>sre_agent_chat/*"| Handler
    Handler --> KV
    Handler --> Secrets
    Handler --> LLM
    Handler --> Guardrails
    Guardrails --> MCP
    MCP --> SplunkData["Splunk observability indexes<br/>logs, metrics, traces, deploys, alerts"]
    SplunkData --> MCP
    MCP --> Guardrails
    LLM --> Handler
    Guardrails --> Handler
    Handler -->|"answer, evidence, SRE report"| StaticUI
```

## Data Flow

1. The user opens SRE Agent in Splunk Web.
2. Splunk loads `sre_agent/default/data/ui/views/agent_chat.xml`.
3. The view bootstraps the static app from `sre_agent/appserver/static/`.
4. The browser calls the REST endpoint exposed by `sre_agent/default/restmap.conf`.
5. The Python handler reads settings from KV Store and secrets from Splunk `storage/passwords`.
6. The handler sends conversation context to the configured OpenAI-compatible model.
7. When the model asks for Splunk evidence, the tool bridge calls Splunk MCP with read-only SPL guardrails.
8. Chat messages, evidence, sessions, and generated SRE reports are saved in Splunk KV Store.

## Trust Boundaries

- Browser UI never stores raw API keys after saving settings.
- Secret values are stored through Splunk `storage/passwords`.
- Model-requested SPL is validated before it is sent to Splunk MCP.
- The app performs read-only investigation by default; containment or production-changing actions require human approval.

