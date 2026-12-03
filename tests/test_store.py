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
