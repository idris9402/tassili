"""Optional HTTP API for Tassili Cloud MVP.

Install with: pip install 'tassili[api]'
Run with: uvicorn tassili.api:app --host 0.0.0.0 --port 8000

The API deliberately performs document validation and generation only. It does
not claim to be a Peppol Access Point or French approved platform.
"""
from __future__ import annotations

import base64
from typing import Any, Dict

try:
    from fastapi import FastAPI, HTTPException
except ImportError as exc:  # pragma: no cover
    raise RuntimeError("Install the API extra: pip install 'tassili[api]'") from exc

from .cii import to_cii
from .model import Invoice
from .ubl import to_ubl
from .validate import validate

app = FastAPI(
    title="Tassili API",
    version="0.1.0",
    description="European e-invoicing engine: EN 16931 / UBL / CII / Factur-X.",
)


@app.get("/health")
def health() -> Dict[str, str]:
    return {"status": "ok", "service": "tassili"}


@app.post("/v1/invoices/validate")
def validate_invoice(payload: Dict[str, Any]) -> Dict[str, Any]:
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
def render_invoice(payload: Dict[str, Any]) -> Dict[str, Any]:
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
