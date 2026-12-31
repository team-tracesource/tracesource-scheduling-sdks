from __future__ import annotations

import base64
import hashlib
import hmac
import time
from typing import Mapping


def sign_webhook_payload(
    delivery_id: str,
    timestamp: int,
    payload: str | bytes,
    secret: str,
) -> str:
    """Computes a Standard Webhooks `v1,<base64>` HMAC-SHA256 signature matching TraceSource Api."""
    body = payload.decode("utf-8") if isinstance(payload, bytes) else payload
    signed = f"{delivery_id}.{timestamp}.{body}".encode("utf-8")
    digest = hmac.new(secret.encode("utf-8"), signed, hashlib.sha256).digest()
    return "v1," + base64.b64encode(digest).decode("ascii")


def verify_webhook_signature(
    *,
    payload: str | bytes,
    headers: Mapping[str, str],
    secret: str,
    tolerance_seconds: int = 300,
    now_seconds: int | None = None,
) -> tuple[str, int]:
    """Verifies `webhook-id`, `webhook-timestamp`, and `webhook-signature` in constant time."""
    lowered = {k.lower(): v for k, v in headers.items()}
    delivery_id = (lowered.get("webhook-id") or "").strip()
    raw_ts = (lowered.get("webhook-timestamp") or "").strip()
    raw_sig = (lowered.get("webhook-signature") or "").strip()

    if not delivery_id or not raw_ts or not raw_sig:
        raise ValueError("Missing required webhook headers (webhook-id, webhook-timestamp, webhook-signature).")

    try:
        timestamp = int(raw_ts)
    except ValueError as exc:
        raise ValueError("Invalid webhook-timestamp header.") from exc
    if timestamp <= 0:
        raise ValueError("Invalid webhook-timestamp header.")

    if tolerance_seconds > 0:
        now = int(time.time()) if now_seconds is None else now_seconds
        if abs(now - timestamp) > tolerance_seconds:
            raise ValueError(f"Webhook timestamp {timestamp} is outside the {tolerance_seconds}s tolerance window.")

    expected = sign_webhook_payload(delivery_id, timestamp, payload, secret)
    for candidate in raw_sig.split():
        if candidate.startswith("v1,") and hmac.compare_digest(candidate, expected):
            return delivery_id, timestamp

    raise ValueError("Webhook signature verification failed.")
