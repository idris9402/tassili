import pytest
import xml.etree.ElementTree as ET
from decimal import Decimal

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
    invoice.seller.vat_id = invoice.buyer.vat_id = None  # BR-O-02
    invoice.seller.siren = "732829320"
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


def test_cii_serializes_header_and_line_allowances_and_charges():
    from decimal import Decimal
    invoice = peppol_invoice()
    invoice.allowances = []
    invoice.charges = []
    from tassili.model import AllowanceCharge
    invoice.allowances = [AllowanceCharge(amount=Decimal("10"), charge_indicator=False, reason="Discount", vat_rate=Decimal("20"))]
    invoice.lines[0].allowances = [AllowanceCharge(amount=Decimal("5"), charge_indicator=False, reason="Line discount", vat_rate=Decimal("20"))]
    invoice.lines[0].gross_price = Decimal("110")
    invoice.lines[0].price_base_quantity = Decimal("1")
    xml = to_cii(invoice).decode("utf-8")
    assert "SpecifiedTradeAllowanceCharge" in xml
    assert "<ram:ActualAmount>10.00</ram:ActualAmount>" in xml
    assert "<ram:ActualAmount>5.00</ram:ActualAmount>" in xml
    assert "GrossPriceProductTradePrice" in xml
    assert "BasisQuantity unitCode=" in xml


def test_cii_serializes_tax_currency_total():
    invoice = peppol_invoice(tax_currency="SEK", tax_vat_amount=Decimal("200"))
    xml = to_cii(invoice).decode("utf-8")
    assert "<ram:TaxCurrencyCode>SEK</ram:TaxCurrencyCode>" in xml
    assert 'currencyID="EUR">20.00</ram:TaxTotalAmount>' in xml
    assert 'currencyID="SEK">200.00</ram:TaxTotalAmount>' in xml


def test_cii_vat_breakdown_includes_basis_amount():
    invoice = peppol_invoice()
    xml = to_cii(invoice).decode("utf-8")
    assert "<ram:BasisAmount>100.00</ram:BasisAmount>" in xml
    assert "<ram:CategoryCode>S</ram:CategoryCode>" in xml


def test_cii_serializes_actual_delivery_date():
    invoice = peppol_invoice(actual_delivery_date="2026-12-15")
    xml = to_cii(invoice).decode("utf-8")
    assert "<ram:ActualDeliverySupplyChainEvent>" in xml
    assert "<ram:OccurrenceDateTime>" in xml
    assert '<udt:DateTimeString format="102">20261215</udt:DateTimeString>' in xml


def test_cii_serializes_vat_exemption_reason_code_without_text():
    invoice = peppol_invoice()
    invoice.lines[0].vat_category = "G"
    invoice.lines[0].vat_rate = 0
    invoice.vat_exemption_reason = "VATEX-EU-G"
    xml = to_cii(invoice).decode("utf-8")
    assert "<ram:ExemptionReasonCode>VATEX-EU-G</ram:ExemptionReasonCode>" in xml
    assert "<ram:ExemptionReason>VATEX-EU-G</ram:ExemptionReason>" not in xml


def test_cii_trade_tax_children_follow_schema_order():
    """The CII XSD is order-sensitive: ExemptionReason before BasisAmount, ExemptionReasonCode after CategoryCode."""
    import xml.etree.ElementTree as ET
    from tassili.cii import NS

    for reason, expect in (("VATEX-EU-G", ["CalculatedAmount", "TypeCode", "BasisAmount", "CategoryCode", "ExemptionReasonCode"]),
                           ("Export outside the EU", ["CalculatedAmount", "TypeCode", "ExemptionReason", "BasisAmount", "CategoryCode"])):
        invoice = peppol_invoice()
        invoice.lines[0].vat_category = "G"
        invoice.lines[0].vat_rate = 0
        invoice.vat_exemption_reason = reason
        root = ET.fromstring(to_cii(invoice))
        tax = root.find("rsm:SupplyChainTradeTransaction/ram:ApplicableHeaderTradeSettlement/ram:ApplicableTradeTax", NS)
        tags = [c.tag.split("}")[1] for c in tax]
        assert tags[:len(expect)] == expect, tags
        assert tags[-1] == "RateApplicablePercent"


def test_cii_full_invoice_follows_d16b_sequences():
    """Full-featured invoice: every complex element must respect the D16B sequence (XSD is order-sensitive)."""
    import xml.etree.ElementTree as ET
    from tassili.cii import NS

    invoice = peppol_invoice(
        tax_currency="SEK", tax_vat_amount=200,
        due_date="2027-01-13", payment_terms="Net 30",
        payment_iban="FR7630006000011234567890189", payment_id="PAY-1", payment_bic="AGRIFRPP",
        allowances=[{"amount": 5, "charge_indicator": False, "vat_rate": 20, "reason": "Promo", "reason_code": "95"}],
        charges=[{"amount": 3, "charge_indicator": True, "vat_rate": 20, "reason": "Freight", "reason_code": "FC"}],
    )
    invoice.lines[0].gross_price = 110
    root = ET.fromstring(to_cii(invoice))

    def order(path):
        node = root.find(path, NS)
        return [c.tag.split("}")[1] for c in node]

    def assert_subsequence(actual, expected):
        pos = [actual.index(t) for t in expected if t in actual]
        assert pos == sorted(pos), actual

    base = "rsm:SupplyChainTradeTransaction/"
    assert_subsequence(order(base + "ram:ApplicableHeaderTradeSettlement"), [
        "PaymentReference", "TaxCurrencyCode", "InvoiceCurrencyCode",
        "SpecifiedTradeSettlementPaymentMeans", "ApplicableTradeTax",
        "SpecifiedTradeAllowanceCharge", "SpecifiedTradePaymentTerms",
        "SpecifiedTradeSettlementHeaderMonetarySummation"])
    assert_subsequence(order(base + "ram:ApplicableHeaderTradeSettlement/ram:SpecifiedTradePaymentTerms"),
                       ["Description", "DueDateDateTime"])
    ms = base + "ram:ApplicableHeaderTradeSettlement/ram:SpecifiedTradeSettlementHeaderMonetarySummation"
    assert_subsequence(order(ms), ["LineTotalAmount", "ChargeTotalAmount", "AllowanceTotalAmount",
                                   "TaxBasisTotalAmount", "TaxTotalAmount", "GrandTotalAmount", "DuePayableAmount"])
    line = base + "ram:IncludedSupplyChainTradeLineItem/ram:SpecifiedLineTradeAgreement"
    assert_subsequence(order(line), ["GrossPriceProductTradePrice", "NetPriceProductTradePrice"])
    assert_subsequence(order(line + "/ram:GrossPriceProductTradePrice/ram:AppliedTradeAllowanceCharge"),
                       ["ChargeIndicator", "BasisAmount", "ActualAmount"])
    for ac in root.findall(base + "ram:ApplicableHeaderTradeSettlement/ram:SpecifiedTradeAllowanceCharge", NS):
        assert_subsequence([c.tag.split("}")[1] for c in ac],
                           ["ChargeIndicator", "CalculationPercent", "BasisAmount", "ActualAmount",
                            "ReasonCode", "Reason", "CategoryTradeTax"])


def test_peppol_rejects_non_peppol_allowance_reason_code():
    from tassili import to_ubl
    bad = {"amount": 5, "charge_indicator": False, "vat_rate": 20, "reason": "x", "reason_code": "ZZ9"}
    for fn in (to_cii, to_ubl):
        with pytest.raises(ValueError, match="allowance reason_code"):
            fn(peppol_invoice(allowances=[bad]))
    ok = dict(bad, reason_code="95")
    to_cii(peppol_invoice(allowances=[ok]))
    with pytest.raises(ValueError, match="charge reason_code"):
        to_cii(peppol_invoice(charges=[dict(bad, charge_indicator=True, reason_code="toolong")]))


VAT_CASES = [
    ("S", 20, None), ("Z", 0, None), ("E", 0, "Exempt under art. 261"),
    ("AE", 0, "VATEX-EU-AE"), ("K", 0, "VATEX-EU-IC"), ("G", 0, "VATEX-EU-G"), ("O", 0, "Not subject to VAT"),
]


@pytest.mark.parametrize("cat,rate,reason", VAT_CASES)
@pytest.mark.parametrize("credit", [False, True])
def test_cii_vat_categories_totals_match_ubl_and_model(cat, rate, reason, credit):
    import xml.etree.ElementTree as ET
    from decimal import Decimal
    from tassili import to_ubl
    from tassili.cii import NS

    extra = {"type_code": "381"} if credit else {}
    invoice = peppol_invoice(
        lines=[{"description": "Item", "quantity": 3, "unit_price": "33.33", "vat_rate": rate, "vat_category": cat}],
        vat_exemption_reason=reason,
        allowances=[{"amount": 5, "charge_indicator": False, "vat_rate": rate, "vat_category": cat, "reason": "Promo", "reason_code": "95"}],
        charges=[{"amount": 2, "charge_indicator": True, "vat_rate": rate, "vat_category": cat, "reason": "Freight", "reason_code": "FC"}],
        **extra,
    )
    if cat == "O":
        invoice.seller.vat_id = invoice.buyer.vat_id = None
        invoice.seller.siren = "732829320"
    if cat == "K":
        invoice.actual_delivery_date = invoice.issue_date
        invoice.delivery_country = "BE"
    root = ET.fromstring(to_cii(invoice))
    st = root.find("rsm:SupplyChainTradeTransaction/ram:ApplicableHeaderTradeSettlement", NS)
    tax = st.find("ram:ApplicableTradeTax", NS)
    basis = Decimal(tax.find("ram:BasisAmount", NS).text)
    calc = Decimal(tax.find("ram:CalculatedAmount", NS).text)
    assert tax.find("ram:CategoryCode", NS).text == cat
    ms = st.find("ram:SpecifiedTradeSettlementHeaderMonetarySummation", NS)
    assert Decimal(ms.find("ram:TaxBasisTotalAmount", NS).text) == basis
    assert Decimal(ms.find("ram:TaxTotalAmount", NS).text) == calc
    assert Decimal(ms.find("ram:GrandTotalAmount", NS).text) == basis + calc
    # line 99.99 - 5 + 2 = 96.99 taxable base; matches the internal model and UBL
    assert basis == Decimal("96.99")
    assert calc == (basis * Decimal(rate) / 100).quantize(Decimal("0.01"))
    ubl = ET.fromstring(to_ubl(invoice))
    ns = {"cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
          "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"}
    assert Decimal(ubl.find("cac:TaxTotal/cbc:TaxAmount", ns).text) == calc
    assert Decimal(ubl.find("cac:TaxTotal/cac:TaxSubtotal/cbc:TaxableAmount", ns).text) == basis


def test_vat_category_o_rejects_vat_identifiers():
    from tassili import to_ubl
    for fn in (to_cii, to_ubl):
        invoice = peppol_invoice(lines=[{"description": "Item", "quantity": 1, "unit_price": 10, "vat_rate": 0, "vat_category": "O"}],
                                 vat_exemption_reason="Not subject to VAT")
        with pytest.raises(ValueError, match="BR-O-02"):
            fn(invoice)


def test_cii_ship_to_precedes_delivery_event():
    import xml.etree.ElementTree as ET
    from tassili.cii import NS
    invoice = peppol_invoice(actual_delivery_date="2026-12-14", delivery_country="BE", delivery_city="Brussels")
    root = ET.fromstring(to_cii(invoice))
    d = root.find("rsm:SupplyChainTradeTransaction/ram:ApplicableHeaderTradeDelivery", NS)
    assert [c.tag.split("}")[1] for c in d] == ["ShipToTradeParty", "ActualDeliverySupplyChainEvent"]


def test_cii_cash_payment_without_account_is_valid_and_credit_transfer_needs_one():
    import xml.etree.ElementTree as ET
    from tassili.cii import NS
    root = ET.fromstring(to_cii(peppol_invoice(payment_means_code="10", payment_id="CASH-1")))
    pm = root.find(".//ram:SpecifiedTradeSettlementPaymentMeans", NS)
    assert pm.find("ram:TypeCode", NS).text == "10"
    assert pm.find("ram:PayeePartyCreditorFinancialAccount", NS) is None
    with pytest.raises(ValueError, match="payment_iban"):
        to_cii(peppol_invoice(payment_means_code="58", payment_id="X"))


def test_peppol_restricted_type_codes_by_country():
    from tassili import to_ubl
    for fn in (to_cii, to_ubl):
        for code in ("326", "389", "384"):
            with pytest.raises(ValueError, match="P0112"):
                fn(peppol_invoice(type_code=code))


def test_peppol_be_and_lu_vat_checksums():
    from tassili.model import validate_peppol_vat_id
    assert validate_peppol_vat_id("BE0123456749") == "BE0123456749"   # 97 - 01234567 % 97 = 49
    assert validate_peppol_vat_id("LU15027442") == "LU15027442"        # 150274 % 89 = 42
    for bad in ("BE0123456748", "BE2123456749", "LU15027443", "LU1502744"):
        with pytest.raises(ValueError):
            validate_peppol_vat_id(bad)


def test_slovak_domestic_peppol_warnings_sk_r():
    from tassili.validate import validate
    inv = peppol_invoice(type_code="384")
    inv.seller.country = inv.buyer.country = "SK"
    inv.seller.vat_id, inv.buyer.vat_id = "SK2020123456", "SK2020654321"
    text = " ".join(validate(inv, "peppol")["warnings"])
    for rule in ("SK-R-001", "SK-R-002/003/004", "SK-R-005/006/007"):
        assert rule in text
    inv.preceding_invoice = "INV-0"
    for p in (inv.seller, inv.buyer):
        p.address, p.city, p.postcode = "Main 1", "Bratislava", "81101"
    text = " ".join(validate(inv, "peppol")["warnings"])
    assert "SK-R" not in text


def test_spanish_vatex_codes_must_match_category():
    import xml.etree.ElementTree as ET
    from tassili import to_ubl
    from tassili.cii import NS
    line = {"description": "Item", "quantity": 1, "unit_price": 10, "vat_rate": 0}
    ok = peppol_invoice(lines=[dict(line, vat_category="E")], vat_exemption_reason="VATEX-ES-IVA20")
    root = ET.fromstring(to_cii(ok))
    assert root.find(".//ram:ApplicableTradeTax/ram:ExemptionReasonCode", NS).text == "VATEX-ES-IVA20"
    to_ubl(ok)
    for fn in (to_cii, to_ubl):
        with pytest.raises(ValueError, match="requires VAT category"):
            fn(peppol_invoice(lines=[dict(line, vat_category="E")], vat_exemption_reason="VATEX-ES-N1"))


def test_peppol_cii_carries_peppol_context_but_facturx_does_not():
    import xml.etree.ElementTree as ET
    from tassili.cii import NS
    inv = peppol_invoice()
    ctx = ET.fromstring(to_cii(inv)).find("rsm:ExchangedDocumentContext", NS)
    assert [c.tag.split("}")[1] for c in ctx] == ["BusinessProcessSpecifiedDocumentContextParameter",
                                                  "GuidelineSpecifiedDocumentContextParameter"]
    assert ctx.find("ram:GuidelineSpecifiedDocumentContextParameter/ram:ID", NS).text.endswith("peppol.eu:2017:poacc:billing:3.0")
    plain = ET.fromstring(to_cii(inv, peppol_context=False)).find("rsm:ExchangedDocumentContext", NS)
    assert plain.find("ram:GuidelineSpecifiedDocumentContextParameter/ram:ID", NS).text == "urn:cen.eu:en16931:2017"
