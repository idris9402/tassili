"""Optional HTTP API for Tassili Cloud MVP.

Install with: pip install 'tassili[api]'
Run with: uvicorn tassili.api:app --host 0.0.0.0 --port 8000

The API deliberately performs document validation and generation only. It does
not claim to be a Peppol Access Point or French approved platform.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
from typing import Any, Dict

try:
    from fastapi import Depends, FastAPI, HTTPException, Request
    from fastapi.security import APIKeyHeader
except ImportError as exc:  # pragma: no cover
    raise RuntimeError("Install the API extra: pip install 'tassili[api]'") from exc

from .cii import to_cii
from .model import Invoice
from .ubl import to_ubl
from .validate import validate

MAX_BODY_SIZE = int(os.getenv("TASSILI_MAX_BODY_SIZE", str(1024 * 1024)))
API_KEY = os.getenv("TASSILI_API_KEY", "")
api_key_header = APIKeyHeader(
    name="X-API-Key",
    auto_error=False,
    description="Tassili API key configured with TASSILI_API_KEY.",
)


def _api_key_valid(candidate: str | None) -> bool:
    if not API_KEY or not candidate:
        return False
    return hmac.compare_digest(
        hashlib.sha256(candidate.encode("utf-8")).digest(),
        hashlib.sha256(API_KEY.encode("utf-8")).digest(),
    )


def require_api_key(candidate: str | None = Depends(api_key_header)) -> str:
    if not API_KEY:
        raise HTTPException(
            status_code=503,
            detail="API authentication is not configured; set TASSILI_API_KEY",
        )
    if not _api_key_valid(candidate):
        raise HTTPException(status_code=401, detail="Invalid or missing API key")
    return candidate or ""


app = FastAPI(
    title="Tassili API",
    version="0.1.0",
    description="European e-invoicing engine: EN 16931 / UBL / CII / Factur-X.",
    max_body_size=MAX_BODY_SIZE,
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/health")
def health() -> Dict[str, str]:
    return {"status": "ok", "service": "tassili"}


@app.post("/v1/invoices/validate")
def validate_invoice(
    payload: Dict[str, Any],
    _: str = Depends(require_api_key),
) -> Dict[str, Any]:
    try:
        invoice = Invoice.from_dict(payload)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    report = validate(invoice)
    return {
        "valid": report["ok"],
        "errors": report["errors"],
        "warnings": report["warnings"],
        "invoice_number": invoice.number,
    }


@app.post("/v1/invoices/render")
def render_invoice(
    payload: Dict[str, Any],
    _: str = Depends(require_api_key),
) -> Dict[str, Any]:
    try:
        invoice = Invoice.from_dict(payload)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    report = validate(invoice)
    if not report["ok"]:
        raise HTTPException(status_code=422, detail=report)
    return {
        "invoice_number": invoice.number,
        "cii_xml_base64": base64.b64encode(to_cii(invoice)).decode("ascii"),
        "ubl_xml_base64": base64.b64encode(to_ubl(invoice)).decode("ascii"),
    }
