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
from typing import Any, Dict, Optional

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


def _api_key_valid(candidate: Optional[str]) -> bool:
    if not API_KEY or not candidate:
        return False
    return hmac.compare_digest(
        hashlib.sha256(candidate.encode("utf-8")).digest(),
        hashlib.sha256(API_KEY.encode("utf-8")).digest(),
    )


def require_api_key(candidate: Optional[str] = Depends(api_key_header)) -> str:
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
)


@app.middleware("http")
async def enforce_body_limit(request: Request, call_next):
    content_length = request.headers.get("content-length")
    if content_length and int(content_length) > MAX_BODY_SIZE:
        raise HTTPException(status_code=413, detail="Request body too large")
    return await call_next(request)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/health")
def health() -> Dict[str, str]:
    try:
        store.ping()
        return {"status": "ok", "service": "tassili", "database": "ok"}
    except Exception:
        return {"status": "degraded", "service": "tassili", "database": "unavailable"}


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

from .store import Store
from .web import dashboard_html

store = Store()


def organization_id_header(request: Request) -> str:
    organization_id = request.headers.get("X-Organization-ID", "").strip()
    if not organization_id:
        raise HTTPException(status_code=400, detail="X-Organization-ID header is required")
    return organization_id


@app.post("/v1/organizations")
def create_organization(payload: Dict[str, Any], _: str = Depends(require_api_key)) -> Dict[str, Any]:
    name = str(payload.get("name", "")).strip()
    country = str(payload.get("country", "FR")).strip().upper()
    owner_email = str(payload.get("owner_email", "")).strip()
    if not name or not owner_email:
        raise HTTPException(status_code=422, detail="name and owner_email are required")
    if len(name) > 200 or len(owner_email) > 320:
        raise HTTPException(status_code=422, detail="organization fields are too long")
    return store.create_organization(name, country, owner_email)


@app.post("/v1/organizations/users")
def create_user(request: Request, payload: Dict[str, Any], _: str = Depends(require_api_key)) -> Dict[str, Any]:
    organization_id = organization_id_header(request)
    email = str(payload.get("email", "")).strip()
    role = str(payload.get("role", "member")).strip().lower()
    if not email:
        raise HTTPException(status_code=422, detail="email is required")
    try:
        return store.add_user(organization_id, email, role)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=404, detail="organization not found") from exc


@app.post("/v1/customers")
def create_customer(request: Request, payload: Dict[str, Any], _: str = Depends(require_api_key)) -> Dict[str, Any]:
    organization_id = organization_id_header(request)
    name = str(payload.get("name", "")).strip()
    if not name:
        raise HTTPException(status_code=422, detail="name is required")
    data = dict(payload)
    data.pop("name", None)
    try:
        return store.create_record("customers", organization_id, name, data, "api-key")
    except Exception as exc:
        raise HTTPException(status_code=404, detail="organization not found") from exc


@app.get("/v1/customers")
def list_customers(request: Request, _: str = Depends(require_api_key)):
    return store.list_records("customers", organization_id_header(request))


@app.post("/v1/products")
def create_product(request: Request, payload: Dict[str, Any], _: str = Depends(require_api_key)) -> Dict[str, Any]:
    organization_id = organization_id_header(request)
    name = str(payload.get("name", "")).strip()
    if not name:
        raise HTTPException(status_code=422, detail="name is required")
    data = dict(payload)
    data.pop("name", None)
    try:
        return store.create_record("products", organization_id, name, data, "api-key")
    except Exception as exc:
        raise HTTPException(status_code=404, detail="organization not found") from exc


@app.get("/v1/products")
def list_products(request: Request, _: str = Depends(require_api_key)):
    return store.list_records("products", organization_id_header(request))


@app.post("/v1/invoices")
def create_invoice(request: Request, payload: Dict[str, Any], _: str = Depends(require_api_key)) -> Dict[str, Any]:
    organization_id = organization_id_header(request)
    try:
        invoice = Invoice.from_dict(payload)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    report = validate(invoice)
    status = "validated" if report["ok"] else "draft"
    try:
        saved = store.create_invoice(organization_id, payload, status, "api-key")
        return {**saved, "validation": report}
    except Exception as exc:
        raise HTTPException(status_code=409, detail="invoice number already exists or organization not found") from exc


@app.get("/v1/invoices")
def list_invoices(request: Request, _: str = Depends(require_api_key)):
    return store.list_invoices(organization_id_header(request))


@app.get("/v1/invoices/{invoice_id}")
def get_invoice(request: Request, invoice_id: str, _: str = Depends(require_api_key)):
    item = store.get_invoice(organization_id_header(request), invoice_id)
    if item is None:
        raise HTTPException(status_code=404, detail="invoice not found")
    return item


@app.put("/v1/invoices/{invoice_id}")
def update_invoice(
    request: Request,
    invoice_id: str,
    payload: Dict[str, Any],
    _: str = Depends(require_api_key),
) -> Dict[str, Any]:
    organization_id = organization_id_header(request)
    try:
        invoice = Invoice.from_dict(payload)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    report = validate(invoice)
    status = "validated" if report["ok"] else "draft"
    try:
        saved = store.update_invoice(organization_id, invoice_id, payload, status, "api-key")
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if saved is None:
        raise HTTPException(status_code=404, detail="invoice not found")
    return {**saved, "validation": report}


@app.post("/v1/invoices/{invoice_id}/render")
def render_saved_invoice(
    request: Request,
    invoice_id: str,
    _: str = Depends(require_api_key),
) -> Dict[str, Any]:
    item = store.get_invoice(organization_id_header(request), invoice_id)
    if item is None:
        raise HTTPException(status_code=404, detail="invoice not found")
    try:
        invoice = Invoice.from_dict(item["data"])
    except Exception as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    report = validate(invoice)
    if not report["ok"]:
        raise HTTPException(status_code=422, detail=report)
    out: Dict[str, Any] = {
        "invoice_number": invoice.number,
        "cii_xml_base64": base64.b64encode(to_cii(invoice)).decode("ascii"),
        "ubl_xml_base64": base64.b64encode(to_ubl(invoice)).decode("ascii"),
    }
    try:
        from .pdf import make_facturx
        out["facturx_pdf_base64"] = base64.b64encode(make_facturx(invoice)).decode("ascii")
    except ImportError:
        out["facturx_pdf_base64"] = None
        out["facturx_pdf_error"] = "Install the PDF extra: pip install 'tassili[pdf]'"
    return out


@app.get("/", include_in_schema=False)
def dashboard():
    return dashboard_html()
