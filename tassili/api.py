"""HTTP API for Tassili Cloud.

Supports both the existing server-to-server X-API-Key and real user sessions
using Authorization: Bearer <token>. Passwords are never stored in plaintext.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import xml.etree.ElementTree as ET
from typing import Any, Dict, Optional

try:
    from fastapi import Depends, FastAPI, HTTPException, Request
    from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer
except ImportError as exc:  # pragma: no cover
    raise RuntimeError("Install the API extra: pip install 'tassili[api]'") from exc

from .cii import to_cii
from .model import Invoice
from .store import Store
from .ubl import to_ubl
from .validate import validate
from .web import dashboard_html
from .peppol import (
    DryRunPeppolTransport,
    HttpPeppolTransport,
    NativeAs4Transport,
    PeppolRoute,
    PeppolSmpClient,
    PeppolSmpLookupError,
    make_participant,
)

MAX_BODY_SIZE = int(os.getenv("TASSILI_MAX_BODY_SIZE", str(1024 * 1024)))
API_KEY = os.getenv("TASSILI_API_KEY", "")
store = Store()

api_key_header = APIKeyHeader(
    name="X-API-Key",
    auto_error=False,
    description="Optional server-to-server key configured with TASSILI_API_KEY.",
)
bearer = HTTPBearer(auto_error=False, description="Tassili user session bearer token.")


def _api_key_valid(candidate: Optional[str]) -> bool:
    if not API_KEY or not candidate:
        return False
    return hmac.compare_digest(
        hashlib.sha256(candidate.encode("utf-8")).digest(),
        hashlib.sha256(API_KEY.encode("utf-8")).digest(),
    )


def require_api_key(candidate: Optional[str] = Depends(api_key_header)) -> str:
    if not API_KEY:
        raise HTTPException(status_code=503, detail="API authentication is not configured")
    if not _api_key_valid(candidate):
        raise HTTPException(status_code=401, detail="Invalid or missing API key")
    return candidate or ""


def require_identity(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer),
    api_key: Optional[str] = Depends(api_key_header),
) -> Dict[str, Any]:
    if credentials and credentials.scheme.lower() == "bearer":
        user = store.get_session_user(credentials.credentials)
        if user:
            user["_auth"] = "session"
            return user
        raise HTTPException(status_code=401, detail="Invalid or expired session")
    if _api_key_valid(api_key):
        return {"_auth": "api-key", "email": "api-key"}
    if credentials or api_key:
        raise HTTPException(status_code=401, detail="Invalid authentication")
    if API_KEY:
        raise HTTPException(status_code=401, detail="Authentication required")
    raise HTTPException(status_code=503, detail="Authentication is not configured")


def organization_id_header(request: Request) -> str:
    organization_id = request.headers.get("X-Organization-ID", "").strip()
    if not organization_id:
        raise HTTPException(status_code=400, detail="X-Organization-ID header is required")
    return organization_id


def require_org_access(
    request: Request,
    identity: Dict[str, Any] = Depends(require_identity),
) -> Dict[str, Any]:
    organization_id = organization_id_header(request)
    if identity.get("_auth") == "session" and identity.get("organization_id") != organization_id:
        raise HTTPException(status_code=403, detail="User is not a member of this organization")
    identity["_organization_id"] = organization_id
    return identity


def require_admin(identity: Dict[str, Any]) -> None:
    if identity.get("_auth") == "session" and identity.get("role") not in {"owner", "admin"}:
        raise HTTPException(status_code=403, detail="Owner or admin role required")


app = FastAPI(
    title="Tassili API",
    version="0.2.0",
    description="European e-invoicing engine: EN 16931 / UBL / CII / Factur-X.",
)


@app.middleware("http")
async def enforce_body_limit(request: Request, call_next):
    from starlette.responses import PlainTextResponse

    # Content-Length is only an early rejection. For chunked requests it is
    # absent, so inspect the actual decoded body before handing it to FastAPI.
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            declared = int(content_length)
        except ValueError:
            return PlainTextResponse("Invalid Content-Length", status_code=400)
        if declared < 0 or declared > MAX_BODY_SIZE:
            return PlainTextResponse("Request body too large", status_code=413)

    body = await request.body()
    if len(body) > MAX_BODY_SIZE:
        return PlainTextResponse("Request body too large", status_code=413)
    return await call_next(request)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.get("/health")
def health() -> Dict[str, str]:
    try:
        store.ping()
        return {"status": "ok", "service": "tassili", "database": "ok"}
    except Exception:
        return {"status": "degraded", "service": "tassili", "database": "unavailable"}


@app.post("/v1/auth/login")
def login(payload: Dict[str, Any]) -> Dict[str, Any]:
    email = str(payload.get("email", "")).strip().lower()
    password = str(payload.get("password", ""))
    if not email or not password:
        raise HTTPException(status_code=422, detail="email and password are required")
    organization_id = str(payload.get("organization_id", "")).strip() or None
    user = store.authenticate_user(email, password, organization_id)
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid email, password, or organization")
    token = store.create_session(user["id"])
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": user,
        "expires_in_days": int(os.getenv("TASSILI_SESSION_TTL_DAYS", "14")),
    }


@app.post("/v1/auth/bootstrap-password")
def bootstrap_password(payload: Dict[str, Any], _: str = Depends(require_api_key)) -> Dict[str, str]:
    organization_id = str(payload.get("organization_id", "")).strip()
    email = str(payload.get("email", "")).strip().lower()
    password = str(payload.get("password", ""))
    if not organization_id or not email or not password:
        raise HTTPException(status_code=422, detail="organization_id, email and password are required")
    try:
        changed = store.set_user_password(organization_id, email, password)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if not changed:
        raise HTTPException(status_code=404, detail="user not found")
    return {"status": "ok", "message": "Password set. The user can now log in."}


@app.post("/v1/auth/logout")
def logout(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer),
) -> Dict[str, str]:
    if credentials and credentials.scheme.lower() == "bearer":
        store.revoke_session(credentials.credentials)
    return {"status": "ok"}


@app.get("/v1/auth/me")
def me(identity: Dict[str, Any] = Depends(require_identity)) -> Dict[str, Any]:
    return {k: v for k, v in identity.items() if not k.startswith("_")}


@app.post("/v1/invoices/validate")
def validate_invoice(payload: Dict[str, Any], _: str = Depends(require_api_key)) -> Dict[str, Any]:
    try:
        invoice = Invoice.from_dict(payload)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    report = validate(invoice)
    return {
        "valid": report["ok"], "errors": report["errors"],
        "warnings": report["warnings"], "invoice_number": invoice.number,
    }


@app.post("/v1/invoices/render")
def render_invoice(payload: Dict[str, Any], _: str = Depends(require_api_key)) -> Dict[str, Any]:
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


@app.post("/v1/organizations")
def create_organization(payload: Dict[str, Any], _: str = Depends(require_api_key)) -> Dict[str, Any]:
    name = str(payload.get("name", "")).strip()
    country = str(payload.get("country", "FR")).strip().upper()
    owner_email = str(payload.get("owner_email", "")).strip().lower()
    owner_password = str(payload.get("owner_password", ""))
    if not name or not owner_email or not owner_password:
        raise HTTPException(status_code=422, detail="name, owner_email and owner_password are required")
    if len(name) > 200 or len(owner_email) > 320:
        raise HTTPException(status_code=422, detail="organization fields are too long")
    try:
        return store.create_organization(name, country, owner_email, owner_password)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/v1/organizations/users")
def create_user(
    request: Request,
    payload: Dict[str, Any],
    identity: Dict[str, Any] = Depends(require_org_access),
) -> Dict[str, Any]:
    require_admin(identity)
    email = str(payload.get("email", "")).strip().lower()
    role = str(payload.get("role", "member")).strip().lower()
    password = str(payload.get("password", ""))
    if not email or not password:
        raise HTTPException(status_code=422, detail="email and password are required")
    try:
        return store.add_user(identity["_organization_id"], email, role, password)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=409, detail="user already exists") from exc


@app.post("/v1/customers")
def create_customer(
    request: Request,
    payload: Dict[str, Any],
    identity: Dict[str, Any] = Depends(require_org_access),
) -> Dict[str, Any]:
    organization_id = identity["_organization_id"]
    name = str(payload.get("name", "")).strip()
    if not name:
        raise HTTPException(status_code=422, detail="name is required")
    data = dict(payload)
    data.pop("name", None)
    try:
        return store.create_record("customers", organization_id, name, data, identity.get("email", "user"))
    except Exception as exc:
        raise HTTPException(status_code=404, detail="organization not found") from exc


@app.get("/v1/customers")
def list_customers(identity: Dict[str, Any] = Depends(require_org_access)):
    return store.list_records("customers", identity["_organization_id"])


@app.post("/v1/products")
def create_product(
    request: Request,
    payload: Dict[str, Any],
    identity: Dict[str, Any] = Depends(require_org_access),
) -> Dict[str, Any]:
    organization_id = identity["_organization_id"]
    name = str(payload.get("name", "")).strip()
    if not name:
        raise HTTPException(status_code=422, detail="name is required")
    data = dict(payload)
    data.pop("name", None)
    try:
        return store.create_record("products", organization_id, name, data, identity.get("email", "user"))
    except Exception as exc:
        raise HTTPException(status_code=404, detail="organization not found") from exc


@app.get("/v1/products")
def list_products(identity: Dict[str, Any] = Depends(require_org_access)):
    return store.list_records("products", identity["_organization_id"])


@app.post("/v1/documents")
def archive_document(
    payload: Dict[str, Any],
    identity: Dict[str, Any] = Depends(require_org_access),
) -> Dict[str, Any]:
    filename = str(payload.get("filename", "")).strip()
    mime_type = str(payload.get("mime_type", "application/octet-stream")).strip()
    document_type = str(payload.get("document_type", "other")).strip()
    content_b64 = str(payload.get("content_base64", ""))
    invoice_id = str(payload.get("invoice_id", "")).strip() or None
    if not filename or not content_b64:
        raise HTTPException(status_code=422, detail="filename and content_base64 are required")
    try:
        content = base64.b64decode(content_b64, validate=True)
    except Exception as exc:
        raise HTTPException(status_code=422, detail="content_base64 is invalid") from exc
    if not content:
        raise HTTPException(status_code=422, detail="document content is empty")
    if len(content) > MAX_BODY_SIZE:
        raise HTTPException(status_code=413, detail="document too large")
    try:
        return store.create_document(
            identity["_organization_id"], filename, mime_type, document_type, content,
            identity.get("email", "user"), invoice_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=404, detail="invoice or organization not found") from exc


@app.post("/v1/inbound/documents")
def receive_inbound_document(
    payload: Dict[str, Any],
    identity: Dict[str, Any] = Depends(require_org_access),
) -> Dict[str, Any]:
    """Receive and idempotently archive an inbound invoice/document.

    This endpoint records the received bytes and a SHA-256 digest. It does not
    claim that the document is compliant or that it was delivered by a Peppol
    Access Point; transport authentication remains the operator's responsibility.
    """
    filename = str(payload.get("filename", "")).strip()
    mime_type = str(payload.get("mime_type", "application/octet-stream")).strip()
    content_b64 = str(payload.get("content_base64", ""))
    message_id = str(payload.get("message_id", "")).strip() or None
    if not filename or not content_b64:
        raise HTTPException(status_code=422, detail="filename and content_base64 are required")
    try:
        content = base64.b64decode(content_b64, validate=True)
    except Exception as exc:
        raise HTTPException(status_code=422, detail="content_base64 is invalid") from exc
    if not content:
        raise HTTPException(status_code=422, detail="document content is empty")
    if len(content) > MAX_BODY_SIZE:
        raise HTTPException(status_code=413, detail="document too large")

    if "xml" in mime_type.lower() or content.lstrip().startswith(b"<"):
        try:
            ET.fromstring(content)
        except ET.ParseError as exc:
            raise HTTPException(status_code=422, detail="inbound XML is not well-formed") from exc

    try:
        return store.receive_document(
            identity["_organization_id"], filename, mime_type, content,
            identity.get("email", "user"), message_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

@app.get("/v1/documents")
def list_documents(
    invoice_id: Optional[str] = None,
    identity: Dict[str, Any] = Depends(require_org_access),
):
    return store.list_documents(identity["_organization_id"], invoice_id)


@app.get("/v1/documents/{document_id}")
def get_document(
    document_id: str,
    identity: Dict[str, Any] = Depends(require_org_access),
):
    document = store.get_document(identity["_organization_id"], document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="document not found")
    return {
        "id": document["id"], "invoice_id": document["invoice_id"],
        "filename": document["filename"], "mime_type": document["mime_type"],
        "document_type": document["document_type"], "sha256": document["sha256"],
        "size_bytes": document["size_bytes"], "created_at": document["created_at"],
        "content_base64": base64.b64encode(document["content"]).decode("ascii"),
    }


@app.get("/v1/audit-log")
def audit_log(
    limit: int = 100,
    identity: Dict[str, Any] = Depends(require_org_access),
):
    return store.list_audit_log(identity["_organization_id"], limit)


@app.post("/v1/invoices")
def create_invoice(
    request: Request,
    payload: Dict[str, Any],
    identity: Dict[str, Any] = Depends(require_org_access),
) -> Dict[str, Any]:
    organization_id = identity["_organization_id"]
    try:
        invoice = Invoice.from_dict(payload)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    report = validate(invoice)
    status = "validated" if report["ok"] else "draft"
    try:
        saved = store.create_invoice(organization_id, payload, status, identity.get("email", "user"))
        return {**saved, "validation": report}
    except Exception as exc:
        raise HTTPException(status_code=409, detail="invoice number already exists or organization not found") from exc


@app.post("/v1/invoices/{invoice_id}/send")
def send_invoice(
    invoice_id: str,
    payload: Dict[str, Any],
    identity: Dict[str, Any] = Depends(require_org_access),
) -> Dict[str, Any]:
    item = store.get_invoice(identity["_organization_id"], invoice_id)
    if item is None:
        raise HTTPException(status_code=404, detail="invoice not found")
    if item["status"] != "archived":
        raise HTTPException(status_code=409, detail="invoice must be archived before sending")
    try:
        invoice = Invoice.from_dict(item["data"])
    except Exception as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    report = validate(invoice)
    if not report["ok"]:
        raise HTTPException(status_code=422, detail=report)
    sender_id = str(payload.get("sender_id", "")).strip() or (invoice.seller.endpoint_id or "")
    receiver_id = str(payload.get("receiver_id", "")).strip() or (invoice.buyer.endpoint_id or "")
    sender_scheme = str(payload.get("sender_scheme", "")).strip() or (invoice.seller.endpoint_scheme or "")
    receiver_scheme = str(payload.get("receiver_scheme", "")).strip() or (invoice.buyer.endpoint_scheme or "")
    if not sender_id or not receiver_id or not sender_scheme or not receiver_scheme:
        raise HTTPException(status_code=422, detail="sender/receiver ID and scheme are required")
    try:
        sender = make_participant(sender_scheme, sender_id)
        receiver = make_participant(receiver_scheme, receiver_id)
        route = PeppolRoute(sender=sender, receiver=receiver)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    smp_endpoint = None
    if str(payload.get("discover_smp", "")).lower() in {"1", "true", "yes"}:
        try:
            smp = PeppolSmpClient(timeout=float(os.getenv("TASSILI_PEPPOL_SMP_TIMEOUT", "10")))
            smp_endpoint = smp.fetch_as4_endpoint(receiver)
        except (PeppolSmpLookupError, ValueError) as exc:
            raise HTTPException(status_code=502, detail=f"Peppol SMP discovery failed: {exc}") from exc
    native = str(payload.get("native_as4", os.getenv("TASSILI_PEPPOL_NATIVE_AS4", ""))).lower() in {"1", "true", "yes"}
    if native:
        cert_path = os.getenv("TASSILI_PEPPOL_SIGNING_CERT", "").strip()
        key_path = os.getenv("TASSILI_PEPPOL_SIGNING_KEY", "").strip()
        trust_path = os.getenv("TASSILI_PEPPOL_PKI_TRUST_BUNDLE", "").strip()
        if not cert_path or not key_path or not trust_path:
            raise HTTPException(status_code=503, detail="Native Peppol AS4 requires TASSILI_PEPPOL_SIGNING_CERT, TASSILI_PEPPOL_SIGNING_KEY and TASSILI_PEPPOL_PKI_TRUST_BUNDLE")
        try:
            with open(cert_path, "r", encoding="ascii") as f:
                signing_cert = f.read()
            with open(key_path, "r", encoding="ascii") as f:
                signing_key = f.read()
        except OSError as exc:
            raise HTTPException(status_code=503, detail=f"Peppol signing material unavailable: {exc}") from exc
        transport = NativeAs4Transport(
            signing_cert, signing_key, trust_path,
            sml_domain=os.getenv("TASSILI_PEPPOL_SML_DOMAIN"),
            country_c1=invoice.seller.country,
            timeout=float(os.getenv("TASSILI_PEPPOL_AS4_TIMEOUT", "30")),
        )
    else:
        transport_url = os.getenv("TASSILI_PEPPOL_TRANSPORT_URL", "").strip()
        transport = HttpPeppolTransport(
            transport_url, os.getenv("TASSILI_PEPPOL_TRANSPORT_API_KEY", "")
        ) if transport_url else DryRunPeppolTransport()
    document = to_ubl(invoice)
    result = transport.send(
        document=document, sender_id=sender.identifier, receiver_id=receiver.identifier,
        document_type_id=route.document_type_id, process_id=route.process_id,
    )
    if result.accepted:
        saved = store.transition_invoice(
            identity["_organization_id"], invoice_id, "sent", identity.get("email", "user")
        )
    else:
        saved = {"id": invoice_id, "number": invoice.number, "status": item["status"]}
    return {
        **saved, "delivery": {
            "accepted": result.accepted, "message_id": result.message_id,
            "status": result.status, "detail": result.detail, "sent_at": result.sent_at,
            "route": route.as_dict(),
            "smp_endpoint": ({"address": smp_endpoint.address, "transport_profile": smp_endpoint.transport_profile} if smp_endpoint else None),
        }
    }


@app.post("/v1/invoices/{invoice_id}/status")
def transition_invoice(
    invoice_id: str,
    payload: Dict[str, Any],
    identity: Dict[str, Any] = Depends(require_org_access),
) -> Dict[str, Any]:
    target = str(payload.get("status", "")).strip().lower()
    if not target:
        raise HTTPException(status_code=422, detail="status is required")
    try:
        saved = store.transition_invoice(
            identity["_organization_id"], invoice_id, target, identity.get("email", "user")
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if saved is None:
        raise HTTPException(status_code=404, detail="invoice not found")
    return saved


@app.get("/v1/invoices")
def list_invoices(identity: Dict[str, Any] = Depends(require_org_access)):
    return store.list_invoices(identity["_organization_id"])


@app.get("/v1/invoices/{invoice_id}")
def get_invoice(invoice_id: str, identity: Dict[str, Any] = Depends(require_org_access)):
    item = store.get_invoice(identity["_organization_id"], invoice_id)
    if item is None:
        raise HTTPException(status_code=404, detail="invoice not found")
    return item


@app.put("/v1/invoices/{invoice_id}")
def update_invoice(
    invoice_id: str,
    payload: Dict[str, Any],
    identity: Dict[str, Any] = Depends(require_org_access),
) -> Dict[str, Any]:
    try:
        invoice = Invoice.from_dict(payload)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    report = validate(invoice)
    status = "validated" if report["ok"] else "draft"
    try:
        saved = store.update_invoice(
            identity["_organization_id"], invoice_id, payload, status, identity.get("email", "user")
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if saved is None:
        raise HTTPException(status_code=404, detail="invoice not found")
    return {**saved, "validation": report}


@app.post("/v1/invoices/{invoice_id}/render")
def render_saved_invoice(
    invoice_id: str,
    identity: Dict[str, Any] = Depends(require_org_access),
) -> Dict[str, Any]:
    item = store.get_invoice(identity["_organization_id"], invoice_id)
    if item is None:
        raise HTTPException(status_code=404, detail="invoice not found")
    try:
        invoice = Invoice.from_dict(item["data"])
    except Exception as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    report = validate(invoice)
    if not report["ok"]:
        raise HTTPException(status_code=422, detail=report)
    cii_xml = to_cii(invoice)
    ubl_xml = to_ubl(invoice)
    out: Dict[str, Any] = {
        "invoice_number": invoice.number,
        "cii_xml_base64": base64.b64encode(cii_xml).decode("ascii"),
        "ubl_xml_base64": base64.b64encode(ubl_xml).decode("ascii"),
    }
    actor = identity.get("email", "user")
    archived = []
    archived.append(store.create_document(
        identity["_organization_id"], f"{invoice.number}-cii.xml", "application/xml",
        "cii", cii_xml, actor, invoice_id
    ))
    archived.append(store.create_document(
        identity["_organization_id"], f"{invoice.number}.xml", "application/xml",
        "ubl", ubl_xml, actor, invoice_id
    ))
    try:
        from .pdf import make_facturx
        facturx_pdf = make_facturx(invoice)
        out["facturx_pdf_base64"] = base64.b64encode(facturx_pdf).decode("ascii")
        archived.append(store.create_document(
            identity["_organization_id"], f"{invoice.number}-facturx.pdf", "application/pdf",
            "factur-x", facturx_pdf, actor, invoice_id
        ))
    except ImportError:
        out["facturx_pdf_base64"] = None
        out["facturx_pdf_error"] = "Install the PDF extra: pip install 'tassili[pdf]'"
    out["archived_documents"] = [
        {"id": d["id"], "filename": d["filename"], "document_type": d["document_type"],
         "sha256": d["sha256"], "size_bytes": d["size_bytes"]}
        for d in archived
    ]
    return out


@app.get("/", include_in_schema=False)
def dashboard():
    return dashboard_html()
