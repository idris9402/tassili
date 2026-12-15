import pytest
import xml.etree.ElementTree as ET

from tassili import Invoice, to_cii


def peppol_invoice(**overrides):
    data = {
        "number": "CII-1",
        "issue_date": "2026-12-14",
        "seller": {
            "name": "Seller",
            "vat_id": "FR12345678901",
            "country": "FR",
            "endpoint_id": "1234567890128",
            "endpoint_scheme": "0088",
        },
        "buyer": {
            "name": "Buyer",
            "vat_id": "FR10987654321",
            "country": "FR",
            "endpoint_id": "1234567890128",
            "endpoint_scheme": "0088",
        },
        "lines": [
            {"description": "Service", "quantity": 1, "unit_price": 100, "vat_rate": 20}
        ],
        "buyer_reference": "REF-1",
        "profile": "peppol",
    }
    data.update(overrides)
    return Invoice.from_dict(data)


def test_peppol_cii_requires_buyer_and_seller_endpoints():
    invoice = peppol_invoice()
    invoice.seller.endpoint_id = None
    with pytest.raises(ValueError, match="seller endpoint"):
        to_cii(invoice)


def test_peppol_cii_rejects_same_tax_currency():
    invoice = peppol_invoice(tax_currency="EUR", tax_vat_amount=20)
    with pytest.raises(ValueError, match="TaxCurrencyCode"):
        to_cii(invoice)


def test_peppol_cii_omits_vat_rate_for_category_o():
    invoice = peppol_invoice()
    invoice.lines[0].vat_category = "O"
    invoice.lines[0].vat_rate = 0
    invoice.vat_exemption_reason = "Not subject to VAT"
    root = ET.fromstring(to_cii(invoice))
    ns = {"ram": "urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100"}
    rates = root.findall(".//ram:ApplicableTradeTax/ram:RateApplicablePercent", ns)
    assert rates == []


def test_swedish_peppol_vat_format_is_enforced_in_cii():
    from tassili.model import validate_swedish_vat_id
    assert validate_swedish_vat_id("SE556016068001") == "SE556016068001"
    import pytest
    with pytest.raises(ValueError):
        validate_swedish_vat_id("SE5560160680")


def test_swedish_f_skatt_registration_is_serialized_in_cii():
    from datetime import date
    from decimal import Decimal
    from tassili.model import Invoice, Line, Party
    from tassili.cii import to_cii
    seller = Party(name="Seller", country="SE", vat_id="SE556016068001",
                   siren="5560160680", tax_registration_identifier="Godkänd för F-skatt",
                   endpoint_id="5560160680", endpoint_scheme="0007")
    buyer = Party(name="Buyer", country="SE", vat_id="SE556016068001",
                  endpoint_id="5560160680", endpoint_scheme="0007")
    inv = Invoice(number="F-SKATT-CII", issue_date=date(2026, 12, 14), seller=seller, buyer=buyer,
                  lines=[Line(description="Item", quantity=Decimal("1"), unit_price=Decimal("100"), vat_rate=Decimal("25"))],
                  buyer_reference="REF", profile="peppol")
    xml = to_cii(inv).decode("utf-8")
    assert 'schemeID="FC">Godkänd för F-skatt' in xml
    bad = Party(name="Seller", country="SE", vat_id="SE556016068001",
                siren="5560160680", tax_registration_identifier="Wrong",
                endpoint_id="5560160680", endpoint_scheme="0007")
    inv.seller = bad
    import pytest
    with pytest.raises(ValueError):
        to_cii(inv)


def test_danish_unspsc_version_is_enforced_in_cii():
    from datetime import date
    from decimal import Decimal
    from tassili.model import Invoice, Line, Party
    from tassili.cii import to_cii
    seller = Party(name="Seller", country="DK", siren="12345678",
                   endpoint_id="12345678", endpoint_scheme="0184")
    buyer = Party(name="Buyer", country="DK", siren="87654321",
                  endpoint_id="87654321", endpoint_scheme="0184")
    line = Line(description="Item", quantity=Decimal("1"), unit_price=Decimal("100"),
                item_classification_code="44121701", item_classification_scheme="TST",
                item_classification_version="26.08.01")
    inv = Invoice(number="DK-CII", issue_date=date(2026, 12, 15), seller=seller, buyer=buyer,
                  lines=[line], buyer_reference="REF", profile="peppol")
    xml = to_cii(inv).decode("utf-8")
    assert 'listID="TST" listVersionID="26.08.01"' in xml
    line.item_classification_version = "20.06.01"
    import pytest
    with pytest.raises(ValueError):
        to_cii(inv)
