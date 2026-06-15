import os
import urllib.parse
from typing import Any, Dict, Optional

from http_utils import form_request, json_request


class SplunkRestClient:
    def __init__(self, app: str, session_key: str, timeout: float = 30.0) -> None:
        self.app = app
        self.session_key = session_key
        self.timeout = timeout
        self.base_url = os.getenv("SPLUNKD_URI", "https://127.0.0.1:8089").rstrip("/")
        self.headers = {"Authorization": f"Splunk {session_key}"}

    def json(self, method: str, path: str, body: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return json_request(
            method,
            f"{self.base_url}/{path.lstrip('/')}",
            headers=self.headers,
            body=body,
            timeout=self.timeout,
            verify_ssl=False,
        )

    def form(self, method: str, path: str, form: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return form_request(
            method,
            f"{self.base_url}/{path.lstrip('/')}",
            headers=self.headers,
            form=form,
            timeout=self.timeout,
            verify_ssl=False,
        )

    def endpoint_with_query(self, path: str, params: Dict[str, Any]) -> str:
        query = urllib.parse.urlencode(params)
        return f"{self.base_url}/{path.lstrip('/')}?{query}"

