import json
from typing import Any, Dict, List

from http_utils import json_request


class MCPClientError(RuntimeError):
    pass


class SplunkMCPClient:
    def __init__(self, endpoint: str, token: str, timeout: float = 30.0, verify_tls: bool = False) -> None:
        self.endpoint = endpoint.rstrip("/")
        self.token = token
        self.timeout = timeout
        self.verify_tls = verify_tls
        self.request_id = 0

    def _next_id(self) -> int:
        self.request_id += 1
        return self.request_id

    def _rpc(self, method: str, params: Dict[str, Any]) -> Dict[str, Any]:
        payload = {"jsonrpc": "2.0", "id": self._next_id(), "method": method, "params": params}
        data = json_request(
            "POST",
            self.endpoint,
            headers={"Authorization": f"Bearer {self.token}"},
            body=payload,
            timeout=self.timeout,
            verify_ssl=self.verify_tls,
        )
        if "error" in data:
            raise MCPClientError(str(data["error"]))
        result = data.get("result")
        if isinstance(result, dict):
            return result
        return {"value": result}

    def list_tools(self) -> List[Dict[str, Any]]:
        result = self._rpc("tools/list", {})
        tools = result.get("tools", [])
        return tools if isinstance(tools, list) else []

    def call_tool(self, name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        return self._rpc("tools/call", {"name": name, "arguments": arguments})

    def run_query(
        self,
        query: str,
        earliest_time: str = "-6h",
        latest_time: str = "now",
        row_limit: int = 200,
    ) -> Dict[str, Any]:
        result = self.call_tool(
            "splunk_run_query",
            {
                "query": query,
                "earliest_time": earliest_time,
                "latest_time": latest_time,
                "row_limit": row_limit,
            },
        )
        rows: List[Dict[str, Any]] = []
        content = result.get("content", [])
        if isinstance(content, list):
            for block in content:
                if not isinstance(block, dict) or block.get("type") != "text":
                    continue
                text = str(block.get("text", ""))
                try:
                    parsed = json.loads(text)
                except json.JSONDecodeError:
                    continue
                if isinstance(parsed, list):
                    rows = [item for item in parsed if isinstance(item, dict)]
                    break
                if isinstance(parsed, dict):
                    result_rows = parsed.get("results")
                    if isinstance(result_rows, list):
                        rows = [item for item in result_rows if isinstance(item, dict)]
                    else:
                        rows = [parsed]
                    break
        return {"tool": "splunk_run_query", "query": query, "rows": rows[:row_limit]}

