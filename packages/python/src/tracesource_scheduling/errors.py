from __future__ import annotations

from typing import Any


class TraceSourceError(Exception):
    """Structured error raised when the TraceSource API returns a non-2xx response."""

    def __init__(
        self,
        message: str,
        *,
        status: int,
        code: str,
        details: Any = None,
        request_id: str | None = None,
        retry_after_seconds: float | None = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.details = details
        self.request_id = request_id
        self.retry_after_seconds = retry_after_seconds

    def __repr__(self) -> str:
        return f"TraceSourceError(status={self.status}, code={self.code!r}, message={str(self)!r})"
