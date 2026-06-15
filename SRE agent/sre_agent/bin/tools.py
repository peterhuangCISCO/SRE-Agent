import re
from typing import Any, Dict

from mcp_client import SplunkMCPClient

COMMAND_PATTERN = re.compile(r"(?:^|\|)\s*([a-z][a-z0-9_]*)", re.IGNORECASE)
BLOCKED_COMMANDS = {
    "collect",
    "delete",
    "map",
    "outputcsv",
    "outputlookup",
    "outputtext",
    "script",
    "sendalert",
    "sendemail",
}
def is_read_only_spl(query: str) -> None:
    stripped = query.strip()
    if not stripped:
        raise ValueError("SPL query is empty.")
    lower_query = stripped.lower()
    commands = [match.group(1).lower() for match in COMMAND_PATTERN.finditer(stripped)]
    for command in commands:
        if command in BLOCKED_COMMANDS:
            raise ValueError(f"SPL command '{command}' is blocked.")
    if "inputlookup" in commands and re.search(
        r"\bappend\s*=\s*(?:1|t|true|yes)\b|\b(create|update|write)\s*=", lower_query
    ):
        raise ValueError("inputlookup append/write is blocked.")
    if "rest" in commands and re.search(r"\bmethod\s*=\s*(?:post|put|patch|delete)\b", lower_query):
        raise ValueError("REST write methods are blocked.")

def execute_tool(name: str, args: Dict[str, Any], config: Dict[str, Any]) -> Dict[str, Any]:
    if name == "splunk_run_query":
        endpoint = config.get("mcp_endpoint", "")
        token = config.get("mcp_token", "")
        if not endpoint or not token:
            raise ValueError("Splunk MCP endpoint/token is not configured.")
        query = str(args.get("query", "")).strip()
        is_read_only_spl(query)
        client = SplunkMCPClient(endpoint=endpoint, token=token, timeout=30.0, verify_tls=False)
        return client.run_query(
            query=query,
            earliest_time=str(args.get("earliest_time", "-6h")),
            latest_time=str(args.get("latest_time", "now")),
            row_limit=int(args.get("row_limit", 200)),
        )

    raise ValueError(f"Unknown tool: {name}")


def tool_schemas(config: Dict[str, Any]) -> list[Dict[str, Any]]:
    schemas: list[Dict[str, Any]] = []
    if config.get("mcp_endpoint") and config.get("mcp_token"):
        schemas.append(
            {
                "type": "function",
                "function": {
                    "name": "splunk_run_query",
                    "description": "Run read-only SPL via Splunk MCP and return real Splunk rows.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "query": {"type": "string"},
                            "earliest_time": {"type": "string", "default": "-6h"},
                            "latest_time": {"type": "string", "default": "now"},
                            "row_limit": {"type": "integer", "default": 100, "minimum": 1, "maximum": 1000},
                        },
                        "required": ["query"],
                    },
                },
            }
        )
    return schemas


def tool_result_for_evidence(result: Dict[str, Any]) -> Dict[str, Any]:
    if result.get("tool") == "splunk_run_query":
        rows = result.get("rows", [])
        return {"kind": "splunk_rows", "query": result.get("query"), "rows": rows if isinstance(rows, list) else []}
    return {"kind": "tool_result", "data": result}
