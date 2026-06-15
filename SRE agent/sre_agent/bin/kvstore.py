import time
import urllib.parse
import uuid
from typing import Any, Dict, List, Optional

from http_utils import json_request
from splunk_rest import SplunkRestClient


class KVStore:
    def __init__(self, client: SplunkRestClient) -> None:
        self.client = client
        self.base = f"servicesNS/nobody/{client.app}/storage/collections/data"

    def _collection_url(self, collection: str, params: Optional[Dict[str, Any]] = None) -> str:
        base = f"{self.client.base_url}/{self.base}/{collection}"
        if not params:
            return base
        return f"{base}?{urllib.parse.urlencode(params)}"

    def _headers(self) -> Dict[str, str]:
        return {"Authorization": f"Splunk {self.client.session_key}"}

    def get_or_create_session(self, session_id: Optional[str], title_hint: str) -> Dict[str, Any]:
        if session_id:
            session = self.get_session(session_id)
            if session:
                return session
        return self.create_session(title_hint)

    def create_session(self, title_hint: str) -> Dict[str, Any]:
        now = int(time.time())
        doc = {
            "_key": str(uuid.uuid4()),
            "title": title_hint[:80] if title_hint else "New chat",
            "created_at": now,
            "updated_at": now,
        }
        json_request(
            "POST",
            self._collection_url("chat_sessions"),
            headers=self._headers(),
            body=doc,
            verify_ssl=False,
        )
        return doc

    def list_sessions(self) -> List[Dict[str, Any]]:
        payload = json_request(
            "GET",
            self._collection_url("chat_sessions"),
            headers=self._headers(),
            verify_ssl=False,
        )
        rows = payload.get("value", [])
        if not isinstance(rows, list):
            rows = []
        rows.sort(key=lambda item: int(item.get("updated_at", 0)), reverse=True)
        return rows

    def get_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        payload = json_request(
            "GET",
            self._collection_url("chat_sessions", {"query": f'{{"_key":"{session_id}"}}'}),
            headers=self._headers(),
            verify_ssl=False,
        )
        rows = payload.get("value", [])
        if isinstance(rows, list) and rows:
            return rows[0]
        return None

    def touch_session(self, session_id: str) -> None:
        now = int(time.time())
        json_request(
            "POST",
            self._collection_url(f"chat_sessions/{session_id}"),
            headers=self._headers(),
            body={"updated_at": now},
            verify_ssl=False,
        )

    def add_message(
        self,
        session_id: str,
        role: str,
        content: str,
        *,
        evidence: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        now = int(time.time())
        doc = {
            "_key": str(uuid.uuid4()),
            "session_id": session_id,
            "role": role,
            "content": content,
            "created_at": now,
            "evidence": evidence or [],
        }
        json_request(
            "POST",
            self._collection_url("chat_messages"),
            headers=self._headers(),
            body=doc,
            verify_ssl=False,
        )
        self.touch_session(session_id)
        return doc

    def list_messages(self, session_id: str) -> List[Dict[str, Any]]:
        payload = json_request(
            "GET",
            self._collection_url("chat_messages", {"query": f'{{"session_id":"{session_id}"}}'}),
            headers=self._headers(),
            verify_ssl=False,
        )
        rows = payload.get("value", [])
        if not isinstance(rows, list):
            rows = []
        rows.sort(key=lambda item: int(item.get("created_at", 0)))
        return rows

    def update_session_title(self, session_id: str, title: str) -> None:
        clean = (title or "").strip()[:80]
        if not clean:
            return
        json_request(
            "POST",
            self._collection_url(f"chat_sessions/{session_id}"),
            headers=self._headers(),
            body={"title": clean},
            verify_ssl=False,
        )

    def create_report(self, session_id: str, title: str, content: str) -> Dict[str, Any]:
        now = int(time.time())
        doc = {
            "_key": str(uuid.uuid4()),
            "session_id": session_id,
            "title": (title or "Incident report")[:120],
            "content": content,
            "created_at": now,
        }
        json_request(
            "POST",
            self._collection_url("chat_reports"),
            headers=self._headers(),
            body=doc,
            verify_ssl=False,
        )
        return doc

    def list_reports(self) -> List[Dict[str, Any]]:
        payload = json_request(
            "GET",
            self._collection_url("chat_reports"),
            headers=self._headers(),
            verify_ssl=False,
        )
        rows = payload.get("value", [])
        if not isinstance(rows, list):
            rows = []
        rows.sort(key=lambda item: int(item.get("created_at", 0)), reverse=True)
        return rows

    def get_report(self, report_id: str) -> Optional[Dict[str, Any]]:
        payload = json_request(
            "GET",
            self._collection_url("chat_reports", {"query": f'{{"_key":"{report_id}"}}'}),
            headers=self._headers(),
            verify_ssl=False,
        )
        rows = payload.get("value", [])
        if isinstance(rows, list) and rows:
            return rows[0]
        return None

    def get_app_settings(self) -> Dict[str, Any]:
        payload = json_request(
            "GET",
            self._collection_url("app_settings", {"query": '{"_key":"global"}'}),
            headers=self._headers(),
            verify_ssl=False,
        )
        rows = payload.get("value", [])
        if isinstance(rows, list) and rows:
            return rows[0]
        return {}

    def set_app_settings(self, settings: Dict[str, Any]) -> Dict[str, Any]:
        doc = {"_key": "global", **settings}
        current = self.get_app_settings()
        url = self._collection_url("app_settings/global" if current else "app_settings")
        json_request("POST", url, headers=self._headers(), body=doc, verify_ssl=False)
        return doc
