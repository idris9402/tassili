from tassili.store import Store


def test_store_organization_and_invoice(tmp_path):
    store = Store(str(tmp_path / "tassili.db"))
    org = store.create_organization("Demo", "fr", "owner@example.test")
    assert org["country"] == "FR"

    user = store.add_user(org["id"], "accountant@example.test", "accountant")
    assert user["role"] == "accountant"

    customer = store.create_record(
        "customers",
        org["id"],
        "Client",
        {"vat_id": "FR00149876543"},
        "test",
    )
    assert customer["name"] == "Client"
    assert store.list_records("customers", org["id"])[0]["vat_id"] == "FR00149876543"

    invoice = {
        "number": "INV-1",
        "profile": "fr",
        "seller": {"name": "Seller"},
        "buyer": {"name": "Buyer"},
        "lines": [],
    }
    saved = store.create_invoice(org["id"], invoice, "validated", "test")
    assert saved["number"] == "INV-1"
    assert store.list_invoices(org["id"])[0]["status"] == "validated"


def test_store_user_auth_and_session(tmp_path):
    store = Store(str(tmp_path / "auth.db"))
    org = store.create_organization("Secure Demo", "fr", "owner@example.test", "correct horse battery")
    user = store.authenticate_user("owner@example.test", "correct horse battery")
    assert user is not None
    assert user["organization_id"] == org["id"]

    token = store.create_session(user["id"])
    session_user = store.get_session_user(token)
    assert session_user is not None
    assert session_user["email"] == "owner@example.test"

    store.revoke_session(token)
    assert store.get_session_user(token) is None


def test_store_password_bootstrap(tmp_path):
    store = Store(str(tmp_path / "bootstrap.db"))
    org = store.create_organization("Legacy Demo", "fr", "legacy@example.test")
    assert store.authenticate_user("legacy@example.test", "correct horse battery") is None
    assert store.set_user_password(org["id"], "legacy@example.test", "correct horse battery")
    assert store.authenticate_user("legacy@example.test", "correct horse battery") is not None


def test_store_document_archive_and_audit(tmp_path):
    store = Store(str(tmp_path / "archive.db"))
    org = store.create_organization("Archive Demo", "fr", "owner@example.test", "correct horse battery")
    doc = store.create_document(
        org["id"], "invoice.pdf", "application/pdf", "invoice", b"PDF-DATA", "owner@example.test"
    )
    assert doc["size_bytes"] == 8
    assert len(doc["sha256"]) == 64
    listed = store.list_documents(org["id"])
    assert listed[0]["filename"] == "invoice.pdf"
    stored = store.get_document(org["id"], doc["id"])
    assert stored["content"] == b"PDF-DATA"
    audit = store.list_audit_log(org["id"])
    assert any(item["action"] == "archive" and item["entity_type"] == "document" for item in audit)


def test_render_archives_generated_documents(tmp_path, monkeypatch):
    monkeypatch.setenv("TASSILI_DB_PATH", str(tmp_path / "api.db"))
    from fastapi.testclient import TestClient
    import importlib
    api = importlib.import_module("tassili.api")
    api.store = Store(str(tmp_path / "api.db"))
    org = api.store.create_organization("Render Demo", "fr", "owner@example.test", "correct horse battery")
    token = api.store.create_session(org["owner_user_id"])
    client = TestClient(api.app)
    payload = {
        "number": "ARCH-1", "issue_date": "2026-12-03",
        "seller": {"name": "Seller", "country": "FR", "siren": "123456782", "vat_id": "FR11123456782",
                   "address": "12 rue de la République", "postcode": "69002", "city": "Lyon"},
        "buyer": {"name": "Buyer", "country": "FR", "siren": "987654324", "vat_id": "FR14987654324",
                  "address": "5 avenue des Champs", "postcode": "75008", "city": "Paris"},
        "lines": [{"description": "Service", "quantity": 1, "unit_price": 100, "vat_rate": 20, "unit": "C62", "vat_category": "S"}],
        "currency": "EUR", "profile": "eu",
    }
    headers = {"Authorization": "Bearer " + token, "X-Organization-ID": org["id"]}
    created = client.post("/v1/invoices", json=payload, headers=headers)
    assert created.status_code == 200
    invoice_id = created.json()["id"]
    rendered = client.post(f"/v1/invoices/{invoice_id}/render", headers=headers)
    assert rendered.status_code == 200
    docs = api.store.list_documents(org["id"], invoice_id)
    assert {d["document_type"] for d in docs} >= {"cii", "ubl"}


def test_invoice_status_transitions(tmp_path):
    store = Store(str(tmp_path / "status.db"))
    org = store.create_organization("Status Demo", "FR", "owner@example.test", "correct horse battery")
    inv = {"number": "LIFE-1", "profile": "eu"}
    created = store.create_invoice(org["id"], inv, "draft", "owner@example.test")
    invoice_id = created["id"]
    assert store.transition_invoice(org["id"], invoice_id, "validated", "owner@example.test")["status"] == "validated"
    assert store.transition_invoice(org["id"], invoice_id, "rendered", "owner@example.test")["status"] == "rendered"
    assert store.transition_invoice(org["id"], invoice_id, "archived", "owner@example.test")["status"] == "archived"
    assert store.transition_invoice(org["id"], invoice_id, "sent", "owner@example.test")["status"] == "sent"
    try:
        store.transition_invoice(org["id"], invoice_id, "draft", "owner@example.test")
        assert False, "sent invoice must not move backwards"
    except ValueError:
        pass


def test_inbound_reception_is_idempotent(tmp_path):
    store = Store(str(tmp_path / "inbound.db"))
    org = store.create_organization("Inbound Demo", "FR", "owner@example.test", "correct horse battery")
    first = store.receive_document(
        org["id"], "incoming.xml", "application/xml", b"<Invoice/>", "owner@example.test", "msg-1"
    )
    second = store.receive_document(
        org["id"], "incoming-copy.xml", "application/xml", b"<Invoice/>", "owner@example.test", "msg-2"
    )
    assert first["duplicate"] is False
    assert second["duplicate"] is True
    assert second["id"] == first["id"]
    assert any(item["action"] == "receive_duplicate" for item in store.list_audit_log(org["id"]))


def test_api_inbound_reception_rejects_bad_xml_and_deduplicates(tmp_path):
    import base64
    from fastapi.testclient import TestClient
    import importlib
    api = importlib.import_module("tassili.api")
    api.store = Store(str(tmp_path / "api-inbound.db"))
    org = api.store.create_organization("Inbound API", "FR", "owner@example.test", "correct horse battery")
    token = api.store.create_session(org["owner_user_id"])
    client = TestClient(api.app)
    headers = {"Authorization": "Bearer " + token, "X-Organization-ID": org["id"]}
    bad = base64.b64encode(b"<Invoice>").decode("ascii")
    response = client.post("/v1/inbound/documents", json={
        "filename": "bad.xml", "mime_type": "application/xml", "content_base64": bad
    }, headers=headers)
    assert response.status_code == 422
    payload = base64.b64encode(b"<Invoice/>").decode("ascii")
    body = {"filename": "in.xml", "mime_type": "application/xml", "content_base64": payload, "message_id": "m-1"}
    first = client.post("/v1/inbound/documents", json=body, headers=headers)
    second = client.post("/v1/inbound/documents", json={**body, "message_id": "m-2"}, headers=headers)
    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["duplicate"] is False
    assert second.json()["duplicate"] is True
    assert second.json()["id"] == first.json()["id"]


def test_authentication_is_tenant_scoped_when_email_is_reused(tmp_path):
    store = Store(str(tmp_path / "multi-tenant-auth.db"))
    first = store.create_organization("First", "FR", "same@example.test", "same-password")
    second = store.create_organization("Second", "FR", "same@example.test", "same-password")

    # Without an organization selector, the store must not silently choose a tenant.
    assert store.authenticate_user("same@example.test", "same-password") is None

    user = store.authenticate_user(
        "same@example.test", "same-password", organization_id=second["id"]
    )
    assert user is not None
    assert user["organization_id"] == second["id"]

    assert store.authenticate_user(
        "same@example.test", "same-password", organization_id=first["id"]
    )["organization_id"] == first["id"]


def test_document_cannot_reference_invoice_from_another_organization(tmp_path):
    store = Store(str(tmp_path / "document-tenant.db"))
    first = store.create_organization("First", "FR", "first@example.test")
    second = store.create_organization("Second", "FR", "second@example.test")
    invoice = store.create_invoice(
        first["id"], {"number": "FIRST-1", "profile": "eu"}, "draft", "first@example.test"
    )
    try:
        store.create_document(
            second["id"], "invoice.xml", "application/xml", "invoice", b"XML",
            "second@example.test", invoice_id=invoice["id"],
        )
        assert False, "cross-tenant invoice reference must be rejected"
    except ValueError as exc:
        assert str(exc) == "invoice not found in organization"
    assert store.list_documents(second["id"]) == []
