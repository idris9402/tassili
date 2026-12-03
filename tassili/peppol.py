"""Peppol transport abstraction.

Tassili prepares Peppol messages and records delivery outcomes, but does not
pretend to be an accredited Peppol Access Point. A real Access Point can be
plugged in through the transport interface.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, Protocol
import uuid


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class DeliveryResult:
    accepted: bool
    message_id: str
    status: str
    detail: str = ""
    sent_at: str = ""


class PeppolTransport(Protocol):
    def send(self, *, document: bytes, sender_id: str, receiver_id: str,
             document_type_id: str, process_id: str) -> DeliveryResult: ...


class DryRunPeppolTransport:
    """Safe transport for development and integration testing."""

    def send(self, *, document: bytes, sender_id: str, receiver_id: str,
             document_type_id: str, process_id: str) -> DeliveryResult:
        return DeliveryResult(
            accepted=True,
            message_id=str(uuid.uuid4()),
            status="accepted",
            detail="dry-run: no external Access Point was contacted",
            sent_at=_now(),
        )


class HttpPeppolTransport:
    """Generic adapter for an external Access Point HTTP gateway.

    The gateway contract is intentionally small: the adapter sends the
    validated UBL payload and Peppol identifiers. Authentication and the
    provider-specific response mapping stay outside the core engine.
    """

    def __init__(self, url: str, api_key: str = "", timeout: float = 30.0):
        self.url = url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout

    def send(self, *, document: bytes, sender_id: str, receiver_id: str,
             document_type_id: str, process_id: str) -> DeliveryResult:
        import urllib.request
        import json

        body = json.dumps({
            "document_base64": __import__("base64").b64encode(document).decode("ascii"),
            "sender_id": sender_id,
            "receiver_id": receiver_id,
            "document_type_id": document_type_id,
            "process_id": process_id,
        }).encode("utf-8")
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.api_key:
            headers["Authorization"] = "Bearer " + self.api_key
        request = urllib.request.Request(self.url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read()
                payload: Dict[str, Any] = json.loads(raw.decode("utf-8") or "{}")
                return DeliveryResult(
                    accepted=200 <= response.status < 300,
                    message_id=str(payload.get("message_id") or payload.get("id") or uuid.uuid4()),
                    status=str(payload.get("status") or ("accepted" if 200 <= response.status < 300 else "rejected")),
                    detail=str(payload.get("detail") or ""),
                    sent_at=_now(),
                )
        except Exception as exc:
            return DeliveryResult(
                accepted=False,
                message_id="",
                status="failed",
                detail=str(exc),
                sent_at=_now(),
            )
