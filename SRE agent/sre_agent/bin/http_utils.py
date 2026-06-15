import json
import ssl
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, Optional


class HttpError(RuntimeError):
    pass


def _timeout_message(url: str, timeout: float) -> str:
    return f"Request timed out after {timeout:g} seconds for {url}"


def json_request(
    method: str,
    url: str,
    *,
    headers: Optional[Dict[str, str]] = None,
    body: Optional[Dict[str, Any]] = None,
    timeout: float = 30.0,
    verify_ssl: bool = False,
) -> Dict[str, Any]:
    data = None
    request_headers = {"Accept": "application/json", **(headers or {})}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        request_headers["Content-Type"] = "application/json"

    request = urllib.request.Request(url=url, method=method.upper(), headers=request_headers, data=data)
    context = ssl.create_default_context()
    if not verify_ssl:
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE

    try:
        with urllib.request.urlopen(request, timeout=timeout, context=context) as response:
            raw = response.read().decode("utf-8")
    except TimeoutError as exc:
        raise HttpError(_timeout_message(url, timeout)) from exc
    except urllib.error.HTTPError as exc:
        body_text = exc.read().decode("utf-8", errors="replace")
        raise HttpError(f"HTTP {exc.code} for {url}: {body_text[:400]}") from exc
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, TimeoutError):
            raise HttpError(_timeout_message(url, timeout)) from exc
        raise HttpError(f"Request failed for {url}: {exc.reason}") from exc

    if not raw.strip():
        return {}
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise HttpError(f"Non-JSON response from {url}: {raw[:200]}") from exc
    if isinstance(payload, dict):
        return payload
    return {"value": payload}


def form_request(
    method: str,
    url: str,
    *,
    headers: Optional[Dict[str, str]] = None,
    form: Optional[Dict[str, Any]] = None,
    timeout: float = 30.0,
    verify_ssl: bool = False,
) -> Dict[str, Any]:
    encoded = None
    request_headers = {"Accept": "application/json", **(headers or {})}
    if form is not None:
        encoded = urllib.parse.urlencode(form).encode("utf-8")
        request_headers["Content-Type"] = "application/x-www-form-urlencoded"

    request = urllib.request.Request(url=url, method=method.upper(), headers=request_headers, data=encoded)
    context = ssl.create_default_context()
    if not verify_ssl:
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE

    try:
        with urllib.request.urlopen(request, timeout=timeout, context=context) as response:
            raw = response.read().decode("utf-8")
    except TimeoutError as exc:
        raise HttpError(_timeout_message(url, timeout)) from exc
    except urllib.error.HTTPError as exc:
        body_text = exc.read().decode("utf-8", errors="replace")
        raise HttpError(f"HTTP {exc.code} for {url}: {body_text[:400]}") from exc
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, TimeoutError):
            raise HttpError(_timeout_message(url, timeout)) from exc
        raise HttpError(f"Request failed for {url}: {exc.reason}") from exc

    if not raw.strip():
        return {}
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return {"raw": raw}
    if isinstance(payload, dict):
        return payload
    return {"value": payload}
