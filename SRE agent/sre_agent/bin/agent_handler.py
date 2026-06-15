import json
import os
import sys
from typing import Any, Dict, List, Tuple
from urllib.parse import parse_qs

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if CURRENT_DIR not in sys.path:
    sys.path.insert(0, CURRENT_DIR)

from http_utils import json_request
from kvstore import KVStore
from secrets import SecretStore
from splunk_rest import SplunkRestClient
from tools import execute_tool, tool_result_for_evidence, tool_schemas

try:
    from splunk.persistconn.application import PersistentServerConnectionApplication
except ImportError:  # pragma: no cover
    class PersistentServerConnectionApplication:  # type: ignore[override]
        def __init__(self, _command_line: str, _command_arg: str) -> None:
            pass


APP_NAME = "sre_agent"
MODEL_SECRET_REALM = "sre_agent:model"
MCP_SECRET_REALM = "sre_agent:mcp"
MAX_TOOL_CALLS = 40
DEFAULT_MODEL_REQUEST_TIMEOUT_SECONDS = 300.0
MIN_MODEL_REQUEST_TIMEOUT_SECONDS = 30.0
MAX_MODEL_REQUEST_TIMEOUT_SECONDS = 900.0
TITLE_MODEL_REQUEST_TIMEOUT_SECONDS = 20.0
REPORT_SECTION_TITLES = (
    "incident_summary",
    "service_health_summary",
    "anomaly_timeline",
    "failure_chain",
    "supporting_splunk_evidence",
    "live_spl_evidence_drilldown",
    "probable_root_cause",
    "customer_impact",
    "evidence_gaps",
    "confidence",
    "operational_response_plan",
    "human_approval_required_actions",
    "key_entities",
)
REPORT_FORMAT_PROMPT = """You are an SRE observability assistant for Splunk.
Return only a Markdown SRE report with these exact level-2 headings, in this order:
## incident_summary
## service_health_summary
## anomaly_timeline
## failure_chain
## supporting_splunk_evidence
## live_spl_evidence_drilldown
## probable_root_cause
## customer_impact
## evidence_gaps
## confidence
## operational_response_plan
## human_approval_required_actions
## key_entities

Rules:
- SPL evidence first, conclusions second. Ground every claim in supplied Splunk evidence.
- Every numeric claim in incident_summary or service_health_summary must appear in a cited result row.
- Do not invent services, versions, timestamps, status codes, regions, customer counts, revenue, support tickets, provider names, or exact percentages.
- Do not mention Redis maxclients, memory pressure, blocked clients, key eviction, PCI provider, duplicate charges, customer count, support volume, geographic scope, or revenue unless returned Splunk rows explicitly prove them.
- Use SRE language, not security language. Use failure_chain, not attack_lineage. Use key_entities, not iocs. Use Change, Config activation, Saturation, Propagation, Impact, and Mitigation phases.
- supporting_splunk_evidence must cite the SPL/tool evidence and important rows.
- live_spl_evidence_drilldown is the Live SPL Evidence Drilldown section and must contain 5-8 evidence cards. Each card must include Purpose, a runnable fenced ```spl query, Relevant result rows, and Drilldown action.
- Drilldown cards should cover change/config correlation, dependency saturation, latency propagation, checkout API impact, queue/backlog, synthetics if present, rollback/mitigation, and competing-cause checks when useful.
- Identify anomalies in latency, errors, saturation, availability, ingestion gaps, and service dependencies when evidence supports them.
- operational_response_plan may include safe diagnostic next steps and runbook suggestions.
- If evidence is missing for a section, say "Not available in current evidence."
- Do not recommend restarts, scaling, failover, throttling, blocking, disabling, deleting, or production reconfiguration without putting it under human_approval_required_actions.

Known checkout o11y demo anchors to verify when the user asks about index=o11y_*:
- payment-service v2.8.14 deployed at 2026-06-12 10:07 CST.
- checkout.payment.retry_policy changed to max_attempts=5, backoff_ms=25, redis_pool=60, retry_fanout=parallel.
- redis_checkout_primary client pool saturated in payment-service.
- payment latency, checkout queue depth, checkout p95/p99, and checkout 5xx increased.
- rollback_started happened at 2026-06-12 12:35 CST.
Use these anchors only if verified by supplied Splunk evidence; otherwise list them as evidence gaps.
"""


def _json_response(status: int, payload: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "status": status,
        "payload": json.dumps(payload),
        "headers": {"Content-Type": "application/json"},
    }


def _parse_payload(raw_payload: Any) -> Dict[str, Any]:
    if isinstance(raw_payload, dict):
        nested_payload = raw_payload.get("payload")
        if isinstance(nested_payload, str) and nested_payload.strip():
            return _parse_payload(nested_payload)
        return {str(key): _normalize_payload_value(value) for key, value in raw_payload.items()}
    if isinstance(raw_payload, list):
        merged: Dict[str, Any] = {}
        for item in raw_payload:
            if isinstance(item, dict):
                merged.update(item)
            elif isinstance(item, (list, tuple)) and len(item) >= 2:
                merged[str(item[0])] = item[1]
        return _parse_payload(merged)
    if isinstance(raw_payload, str) and raw_payload.strip():
        try:
            parsed = json.loads(raw_payload)
        except json.JSONDecodeError:
            parsed_query = parse_qs(raw_payload, keep_blank_values=True)
            return _parse_payload(parsed_query) if parsed_query else {}
        if isinstance(parsed, dict):
            return _parse_payload(parsed)
    return {}


def _normalize_payload_value(value: Any) -> Any:
    if isinstance(value, list):
        if len(value) == 1:
            return _normalize_payload_value(value[0])
        return [_normalize_payload_value(item) for item in value]
    if isinstance(value, tuple):
        if len(value) == 1:
            return _normalize_payload_value(value[0])
        return [_normalize_payload_value(item) for item in value]
    return value


def _extract_path(path_info: str) -> str:
    value = path_info.strip("/")
    if value.startswith("sre_agent_chat/"):
        return value[len("sre_agent_chat/") :]
    if value == "sre_agent_chat":
        return ""
    if value.startswith("agent_chat/"):
        return value[len("agent_chat/") :]
    if value == "agent_chat":
        return ""
    return value


def _tool_call_budget() -> int:
    raw_value = os.getenv("SRE_AGENT_MAX_TOOL_CALLS", str(MAX_TOOL_CALLS))
    try:
        value = int(raw_value)
    except ValueError:
        value = MAX_TOOL_CALLS
    return max(1, min(value, 100))


def _coerce_model_timeout(raw_value: Any, default: float = DEFAULT_MODEL_REQUEST_TIMEOUT_SECONDS) -> float:
    try:
        value = float(raw_value)
    except (TypeError, ValueError):
        value = default
    if value <= 0:
        value = default
    return max(MIN_MODEL_REQUEST_TIMEOUT_SECONDS, min(value, MAX_MODEL_REQUEST_TIMEOUT_SECONDS))


def _model_request_timeout(config: Dict[str, Any]) -> float:
    raw_value = config.get("model_timeout_seconds")
    if raw_value in (None, ""):
        raw_value = os.getenv("SRE_AGENT_MODEL_TIMEOUT_SECONDS")
    return _coerce_model_timeout(raw_value)


def ensure_report_sections(report_text: str) -> str:
    report = report_text.strip() or "Not available in current evidence."
    normalized = report.lower()
    for title in REPORT_SECTION_TITLES:
        heading = f"## {title}"
        if heading.lower() not in normalized:
            report = f"{report}\n\n{heading}\nNot available in current evidence."
            normalized = report.lower()
    return report.strip()


def compose_sre_report(
    config: Dict[str, Any],
    conversation: List[Dict[str, Any]],
    evidence: List[Dict[str, Any]],
    draft_text: str,
) -> str:
    report_input = {
        "conversation": conversation[-20:],
        "evidence": evidence,
        "draft_response": draft_text,
    }
    report_messages = [
        {"role": "system", "content": REPORT_FORMAT_PROMPT},
        {
            "role": "user",
            "content": json.dumps(report_input, ensure_ascii=False),
        },
    ]
    response = call_openai_compatible(
        base_url=str(config.get("base_url", "https://api.openai.com/v1")),
        api_key=str(config.get("model_api_key", "")),
        model=str(config.get("model", "gpt-4.1-mini")),
        messages=report_messages,
        tools=[],
        timeout_seconds=_model_request_timeout(config),
    )
    choices = response.get("choices", [])
    if not isinstance(choices, list) or not choices:
        raise ValueError("Model response missing choices.")
    message = choices[0].get("message", {})
    if not isinstance(message, dict):
        raise ValueError("Model message is invalid.")
    return ensure_report_sections(read_text_content(message.get("content")) or draft_text)


class AgentChatHandler(PersistentServerConnectionApplication):
    def __init__(self, command_line: str, command_arg: str) -> None:
        try:
            super().__init__()
        except TypeError:
            super().__init__(command_line, command_arg)

    def handle(self, in_string: str) -> Dict[str, Any]:
        try:
            request = json.loads(in_string)
        except json.JSONDecodeError:
            return _json_response(400, {"error": "Invalid request payload."})

        session = request.get("session", {})
        session_key = str(session.get("authtoken") or "")
        if not session_key:
            return _json_response(401, {"error": "Missing Splunk session token."})

        method = str(request.get("method", "GET")).upper()
        route = _extract_path(str(request.get("path_info", "")))
        payload = _parse_payload(request.get("payload"))
        if not payload:
            payload = _parse_payload(request.get("form"))
        if not payload:
            payload = _parse_payload(request.get("query"))

        try:
            client = SplunkRestClient(APP_NAME, session_key)
            kv = KVStore(client)
            secrets = SecretStore(client)

            if route == "chat" and method == "POST":
                return self._chat(kv, secrets, payload)
            if route == "sessions" and method == "GET":
                return _json_response(200, {"sessions": kv.list_sessions()})
            if route == "sessions" and method == "POST":
                title = str(payload.get("title") or "New chat")
                session_doc = kv.create_session(title)
                return _json_response(200, {"session": session_doc})
            if route == "session" and method == "GET":
                session_id = str(payload.get("session_id") or "")
                session_doc = kv.get_session(session_id) if session_id else None
                if not session_doc:
                    return _json_response(404, {"error": "Session not found."})
                return _json_response(
                    200,
                    {"session": session_doc, "messages": kv.list_messages(session_id)},
                )
            if route.startswith("sessions/") and method == "GET":
                session_id = route.split("/", 1)[1]
                session_doc = kv.get_session(session_id)
                if not session_doc:
                    return _json_response(404, {"error": "Session not found."})
                return _json_response(
                    200,
                    {"session": session_doc, "messages": kv.list_messages(session_id)},
                )
            if route == "report" and method == "POST":
                return self._generate_report(kv, secrets, payload)
            if route == "reports" and method == "GET":
                return _json_response(200, {"reports": kv.list_reports()})
            if route == "report" and method == "GET":
                report_id = str(payload.get("report_id") or "")
                report_doc = kv.get_report(report_id) if report_id else None
                if not report_doc:
                    return _json_response(404, {"error": "Report not found."})
                return _json_response(200, {"report": report_doc})
            if route == "config" and method == "GET":
                return _json_response(200, {"config": self._load_runtime_config(kv, secrets, include_secrets=False)})
            if route == "config" and method == "POST":
                updated = self._save_config(kv, secrets, payload)
                return _json_response(200, {"config": updated})
        except Exception as exc:
            return _json_response(500, {"error": str(exc)})

        return _json_response(404, {"error": f"Unsupported endpoint: {method} {route}"})

    def _load_runtime_config(
        self,
        kv: KVStore,
        secrets: SecretStore,
        *,
        include_secrets: bool,
    ) -> Dict[str, Any]:
        settings = kv.get_app_settings()
        model_api_key = secrets.get(MODEL_SECRET_REALM, "api_key")
        mcp_token = secrets.get(MCP_SECRET_REALM, "token")

        base = {
            "base_url": str(settings.get("base_url") or "https://api.openai.com/v1"),
            "model": str(settings.get("model") or "gpt-4.1-mini"),
            "model_timeout_seconds": _model_request_timeout(settings),
            "mcp_endpoint": str(settings.get("mcp_endpoint") or ""),
            "has_model_api_key": bool(model_api_key),
            "has_mcp_token": bool(mcp_token),
        }
        if include_secrets:
            base["model_api_key"] = model_api_key or ""
            base["mcp_token"] = mcp_token or ""
        return base

    def _save_config(self, kv: KVStore, secrets: SecretStore, payload: Dict[str, Any]) -> Dict[str, Any]:
        settings = kv.get_app_settings()
        settings["base_url"] = str(payload.get("base_url") or settings.get("base_url") or "https://api.openai.com/v1")
        settings["model"] = str(payload.get("model") or settings.get("model") or "gpt-4.1-mini")
        if "model_timeout_seconds" in payload:
            settings["model_timeout_seconds"] = _model_request_timeout(
                {"model_timeout_seconds": payload.get("model_timeout_seconds")}
            )
        settings["mcp_endpoint"] = str(payload.get("mcp_endpoint") or settings.get("mcp_endpoint") or "")
        kv.set_app_settings(settings)

        model_api_key = str(payload.get("model_api_key") or "").strip()
        if model_api_key:
            secrets.set(MODEL_SECRET_REALM, "api_key", model_api_key)

        mcp_token = str(payload.get("mcp_token") or "").strip()
        if mcp_token:
            secrets.set(MCP_SECRET_REALM, "token", mcp_token)

        return self._load_runtime_config(kv, secrets, include_secrets=False)

    def _chat(self, kv: KVStore, secrets: SecretStore, payload: Dict[str, Any]) -> Dict[str, Any]:
        user_message = str(payload.get("message") or "").strip()
        if not user_message:
            return _json_response(400, {"error": "message is required"})

        incoming_session_id = str(payload.get("session_id") or "").strip()
        is_new_session = not incoming_session_id
        session = kv.get_or_create_session(incoming_session_id, user_message)
        session_id = str(session["_key"])
        kv.add_message(session_id, "user", user_message)

        config = self._load_runtime_config(kv, secrets, include_secrets=True)
        history_rows = kv.list_messages(session_id)
        model_messages = self._to_model_messages(history_rows)
        assistant_text, evidence = run_agent_loop(config, model_messages)
        saved = kv.add_message(session_id, "assistant", assistant_text, evidence=evidence)

        session_title = None
        if is_new_session:
            session_title = generate_title(config, user_message)
            if session_title:
                kv.update_session_title(session_id, session_title)

        return _json_response(
            200,
            {
                "session_id": session_id,
                "session_title": session_title,
                "assistant_message": saved,
                "evidence": evidence,
                "tools": [item.get("kind") for item in evidence],
            },
        )

    def _generate_report(self, kv: KVStore, secrets: SecretStore, payload: Dict[str, Any]) -> Dict[str, Any]:
        session_id = str(payload.get("session_id") or "").strip()
        if not session_id:
            return _json_response(400, {"error": "session_id is required"})
        session_doc = kv.get_session(session_id)
        if not session_doc:
            return _json_response(404, {"error": "Session not found."})

        messages = kv.list_messages(session_id)
        if not messages:
            return _json_response(400, {"error": "No conversation to report on yet."})

        config = self._load_runtime_config(kv, secrets, include_secrets=True)
        conversation: List[Dict[str, Any]] = []
        evidence: List[Dict[str, Any]] = []
        draft_text = ""
        for row in messages:
            role = str(row.get("role") or "")
            content = str(row.get("content") or "")
            if role in {"user", "assistant"}:
                conversation.append({"role": role, "content": content})
            if role == "assistant":
                draft_text = content
            row_evidence = row.get("evidence")
            if isinstance(row_evidence, list):
                evidence.extend([item for item in row_evidence if isinstance(item, dict)])

        report_text = compose_sre_report(config, conversation, evidence, draft_text)
        title = str(session_doc.get("title") or "SRE report")
        report = kv.create_report(session_id, title, report_text)
        return _json_response(200, {"report": report})

    @staticmethod
    def _to_model_messages(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        messages: List[Dict[str, Any]] = []
        for row in rows[-20:]:
            role = str(row.get("role") or "")
            if role not in {"user", "assistant"}:
                continue
            messages.append({"role": role, "content": str(row.get("content") or "")})
        return messages


def call_openai_compatible(
    base_url: str,
    api_key: str,
    model: str,
    messages: List[Dict[str, Any]],
    tools: List[Dict[str, Any]],
    timeout_seconds: float = DEFAULT_MODEL_REQUEST_TIMEOUT_SECONDS,
) -> Dict[str, Any]:
    if not api_key:
        raise ValueError("Model API key is not configured.")
    endpoint = f"{base_url.rstrip('/')}/chat/completions"
    body: Dict[str, Any] = {"model": model, "messages": messages, "temperature": 0.2}
    if tools:
        body["tools"] = tools
        body["tool_choice"] = "auto"
    return json_request(
        "POST",
        endpoint,
        headers={"Authorization": f"Bearer {api_key}"},
        body=body,
        verify_ssl=True,
        timeout=_coerce_model_timeout(timeout_seconds),
    )


def read_text_content(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        chunks: List[str] = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                chunks.append(str(item.get("text") or ""))
        return "\n".join([chunk for chunk in chunks if chunk]).strip()
    return ""


def make_fallback_title(user_message: str) -> str:
    first_line = str(user_message or "").strip().splitlines()[0] if user_message.strip() else ""
    words = first_line.split()
    title = " ".join(words[:8]).strip().strip("\"'")
    if len(title) > 48:
        title = title[:48].rstrip() + "…"
    return title or "New chat"


def generate_title(config: Dict[str, Any], user_message: str) -> str:
    fallback = make_fallback_title(user_message)
    api_key = str(config.get("model_api_key") or "").strip()
    if not api_key:
        return fallback
    try:
        response = call_openai_compatible(
            base_url=str(config.get("base_url", "https://api.openai.com/v1")),
            api_key=api_key,
            model=str(config.get("model", "gpt-4.1-mini")),
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Generate a concise chat title of at most 6 words that summarizes the "
                        "user's request. Reply with only the title, no quotes, no trailing period."
                    ),
                },
                {"role": "user", "content": user_message[:500]},
            ],
            tools=[],
            timeout_seconds=TITLE_MODEL_REQUEST_TIMEOUT_SECONDS,
        )
        choices = response.get("choices", [])
        if isinstance(choices, list) and choices:
            message = choices[0].get("message", {})
            text = read_text_content(message.get("content")) if isinstance(message, dict) else ""
            clean = text.strip().strip("\"'").splitlines()[0].strip() if text.strip() else ""
            clean = clean[:60].rstrip()
            if clean:
                return clean
    except Exception:
        return fallback
    return fallback


def run_agent_loop(config: Dict[str, Any], conversation: List[Dict[str, Any]]) -> Tuple[str, List[Dict[str, Any]]]:
    messages = list(conversation)
    schemas = tool_schemas(config)
    evidence: List[Dict[str, Any]] = []
    tool_call_count = 0
    tool_call_budget = _tool_call_budget()

    system_prompt = (
        "You are a Splunk SRE observability assistant. "
        "Use read-only Splunk MCP tools when needed to understand service health, anomalies, "
        "latency, errors, saturation, dependencies, and customer impact. Keep answers grounded "
        "in returned tool data. Do not invent services, versions, timestamps, status codes, "
        "regions, revenue, support tickets, customer counts, or Redis internals that are not "
        "present in returned rows. Prefer field and source discovery before root-cause claims. "
        "When preparing the final answer, include Live SPL Evidence Drilldown cards with runnable "
        "SPL, relevant rows, and drilldown actions. After gathering evidence, stop calling tools "
        "and prepare an SRE report."
    )
    messages.insert(0, {"role": "system", "content": system_prompt})

    while True:
        response = call_openai_compatible(
            base_url=str(config.get("base_url", "https://api.openai.com/v1")),
            api_key=str(config.get("model_api_key", "")),
            model=str(config.get("model", "gpt-4.1-mini")),
            messages=messages,
            tools=schemas,
            timeout_seconds=_model_request_timeout(config),
        )
        choices = response.get("choices", [])
        if not isinstance(choices, list) or not choices:
            raise ValueError("Model response missing choices.")
        message = choices[0].get("message", {})
        if not isinstance(message, dict):
            raise ValueError("Model message is invalid.")

        tool_calls = message.get("tool_calls", [])
        content_text = read_text_content(message.get("content"))
        assistant_message: Dict[str, Any] = {"role": "assistant", "content": content_text}
        if tool_calls:
            assistant_message["tool_calls"] = tool_calls
        messages.append(assistant_message)

        if not tool_calls:
            return compose_sre_report(config, messages, evidence, content_text), evidence

        for call in tool_calls:
            if tool_call_count >= tool_call_budget:
                evidence.append(
                    {
                        "kind": "tool_guard",
                        "reason": "Tool-call safety budget reached before the model stopped requesting tools.",
                    }
                )
                return compose_sre_report(config, messages, evidence, content_text), evidence

            tool_call_count += 1
            function_info = call.get("function", {}) if isinstance(call, dict) else {}
            tool_name = str(function_info.get("name") or "")
            raw_args = function_info.get("arguments")
            call_id = str(call.get("id") or "")
            try:
                args = json.loads(raw_args) if isinstance(raw_args, str) and raw_args.strip() else {}
                if not isinstance(args, dict):
                    args = {}
            except json.JSONDecodeError:
                args = {}

            try:
                result = execute_tool(tool_name, args, config)
            except Exception as exc:
                result = {"tool": tool_name, "error": str(exc)}
            evidence.append(tool_result_for_evidence(result))
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call_id,
                    "content": json.dumps(result, ensure_ascii=False),
                }
            )
