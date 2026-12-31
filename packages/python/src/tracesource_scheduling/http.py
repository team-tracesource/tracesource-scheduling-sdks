from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from typing import Any, Mapping

from .errors import TraceSourceError

_RETRYABLE_STATUSES = frozenset({429, 502, 503, 504})


class HttpTransport:
    """Zero-dependency HTTP transport with automatic Idempotency-Key & bounded retries."""

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str = "https://api.tracesource.co",
        timeout_seconds: float = 30.0,
        max_retries: int = 2,
    ) -> None:
        if not api_key or not api_key.strip():
            raise ValueError("TraceSourceSchedulingClient requires a non-empty api_key.")
        self._api_key = api_key.strip()
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout_seconds
        self._max_retries = max_retries

    def request(
        self,
        method: str,
        path: str,
        *,
        query: Mapping[str, Any] | None = None,
        body: Any = None,
        idempotent: bool = False,
        idempotency_key: str | None = None,
    ) -> Any:
        url = self._build_url(path, query)
        headers: dict[str, str] = {
            "Authorization": f"Bearer {self._api_key}",
            "Accept": "application/json",
            "User-Agent": "tracesource-scheduling-python/1.0.0rc1",
        }
        data: bytes | None = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body).encode("utf-8")

        if idempotent:
            headers["Idempotency-Key"] = idempotency_key or str(uuid.uuid4())
        elif idempotency_key:
            headers["Idempotency-Key"] = idempotency_key

        attempt = 0
        while True:
            req = urllib.request.Request(url, data=data, headers=headers, method=method)
            try:
                with urllib.request.urlopen(req, timeout=self._timeout) as resp:
                    status = resp.status
                    if status == 204:
                        return None
                    raw = resp.read().decode("utf-8")
                    parsed = json.loads(raw) if raw else None
                    if isinstance(parsed, dict) and "data" in parsed:
                        return parsed["data"]
                    return parsed
            except urllib.error.HTTPError as err:
                status = err.code
                retry_after = _parse_retry_after(err.headers.get("Retry-After"))
                if status in _RETRYABLE_STATUSES and attempt < self._max_retries:
                    err.close()
                    attempt += 1
                    wait = min(retry_after, 10.0) if retry_after is not None else min(0.25 * (2 ** (attempt - 1)), 4.0)
                    time.sleep(wait)
                    continue

                try:
                    raw = err.read().decode("utf-8", errors="replace")
                finally:
                    err.close()
                parsed = _safe_json(raw)
                err_obj = parsed.get("error") if isinstance(parsed, dict) and isinstance(parsed.get("error"), dict) else parsed
                code = err_obj.get("code") if isinstance(err_obj, dict) and isinstance(err_obj.get("code"), str) else f"HTTP_{status}"
                message = (
                    err_obj.get("message")
                    if isinstance(err_obj, dict) and isinstance(err_obj.get("message"), str)
                    else f"TraceSource API request failed with HTTP {status}"
                )
                details = err_obj.get("details") or err_obj.get("errors") if isinstance(err_obj, dict) else parsed
                raise TraceSourceError(
                    message,
                    status=status,
                    code=code,
                    details=details,
                    request_id=err.headers.get("X-Request-Id"),
                    retry_after_seconds=retry_after,
                ) from err

    def _build_url(self, path: str, query: Mapping[str, Any] | None) -> str:
        normalized = path if path.startswith("/") else f"/{path}"
        url = f"{self._base_url}{normalized}"
        if query:
            pairs = [(k, str(v)) for k, v in query.items() if v is not None]
            if pairs:
                url = f"{url}?{urllib.parse.urlencode(pairs)}"
        return url


def _safe_json(raw: str) -> Any:
    if not raw:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {"message": raw}


def _parse_retry_after(raw: str | None) -> float | None:
    if not raw:
        return None
    try:
        value = float(raw)
        return value if value >= 0 else None
    except ValueError:
        return None
