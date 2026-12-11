from datetime import date

from tassili.france import validate_french_invoice
from tassili.model import Invoice, Line, Party


def make_invoice(**kwargs):
    seller = Party(name="Seller", country="FR", siren="123456789")
    buyer = Party(
        name="Buyer",
        country="FR",
        siren=kwargs.pop("buyer_siren", "987654321"),
        address="1 Rue Test",
        postcode="75001",
        city="Paris",
    )
    return Invoice(
        number="FR-2026-001",
        issue_date=date(2026, 12, 11),
        seller=seller,
        buyer=buyer,
        lines=[Line("Service", 1, 100)],
        operation_category=kwargs.pop("operation_category", "S"),
        vat_on_debits=kwargs.pop("vat_on_debits", False),
        delivery_address=kwargs.pop("delivery_address", None),
        **kwargs,
    )


def test_valid_french_invoice():
    result = validate_french_invoice(make_invoice())
    assert result.valid
    assert result.errors == []


def test_french_invoice_requires_siren():
    result = validate_french_invoice(make_invoice(buyer_siren="123"))
    assert not result.valid
    assert any("buyer.siren" in error for error in result.errors)


def test_french_invoice_requires_operation_category():
    result = validate_french_invoice(make_invoice(operation_category=None))
    assert not result.valid
    assert any("operation_category" in error for error in result.errors)


def test_french_invoice_requires_vat_on_debits_choice():
    result = validate_french_invoice(make_invoice(vat_on_debits=None))
    assert not result.valid
    assert any("vat_on_debits" in error for error in result.errors)


def test_non_french_buyer_does_not_require_french_fields():
    invoice = make_invoice()
    invoice.buyer.country = "DE"
    invoice.buyer.siren = None
    invoice.operation_category = None
    invoice.vat_on_debits = None
    result = validate_french_invoice(invoice)
    assert result.valid
