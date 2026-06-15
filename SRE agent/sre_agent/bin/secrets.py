from typing import Optional
from urllib.parse import quote

from splunk_rest import SplunkRestClient


class SecretStore:
    def __init__(self, client: SplunkRestClient) -> None:
        self.client = client
        self.path = f"servicesNS/nobody/{client.app}/storage/passwords"

    def get(self, realm: str, name: str) -> Optional[str]:
        payload = self.client.form(
            "GET",
            self.path,
            form={"output_mode": "json"},
        )
        for entry in payload.get("entry", []):
            content = entry.get("content", {})
            if content.get("realm") == realm and content.get("username") == name:
                value = content.get("clear_password")
                return str(value) if value else None
        return None

    def set(self, realm: str, name: str, value: str) -> None:
        if not value:
            return
        self.delete(realm, name)
        self.client.form(
            "POST",
            self.path,
            form={"name": name, "password": value, "realm": realm},
        )

    def delete(self, realm: str, name: str) -> None:
        payload = self.client.form(
            "GET",
            self.path,
            form={"output_mode": "json"},
        )
        for entry in payload.get("entry", []):
            content = entry.get("content", {})
            if content.get("realm") != realm or content.get("username") != name:
                continue
            item_name = entry.get("name")
            if item_name:
                self.client.form("DELETE", f"{self.path}/{quote(item_name, safe='')}", form={"output_mode": "json"})
