import xml.etree.ElementTree as ET
from copy import deepcopy
from decimal import Decimal

import pytest

from tassili import Invoice, Party, Line, to_ubl
from tassili.model import AllowanceCharge

NS = {
    "cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
    "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
}


def invoice_dict():
    seller = Party(
        "Seller",
        siren="123456789",
        vat_id="FR32123456789",
        address="1 Rue A",
        postcode="75001",
        city="Paris",
        country="FR",
        endpoint_id="1234567890128",
        endpoint_scheme="0088",
    )
    buyer = Party(
        "Buyer",
        vat_id="FR00149876543",
        address="2 Rue B",
        postcode="69001",
        city="Lyon",
        country="FR",
        endpoint_id="9876543210982",
        endpoint_scheme="0088",
    )
    return {
        "number": "INV-1",
        "issue_date": "2026-12-03",
        "seller": seller.__dict__,
        "buyer": buyer.__dict__,
        "lines": [{
            "description": "Service",
            "quantity": 2,
            "unit_price": 100,
            "vat_rate": 20,
        }],
        "buyer_reference": "BR-1",
        "payment_iban": "FR7630006000011234567890189",
        "payment_bic": "BNPAFRPP",
        "profile": "peppol",
    }


def inv(**overrides):
    invoice = Invoice.from_dict(deepcopy(invoice_dict()))
    for key, value in overrides.items():
        setattr(invoice, key, value)
    invoice.__post_init__()
    return invoice


def test_french_peppol_profiles_are_serialized():
    for profile, expected in [
        ("peppol_france_regulated", "urn:peppol:france:billing:regulated"),
        ("peppol_france_non_regulated", "urn:peppol:france:billing:non-regulated"),
        ("urn:peppol:france:billing:regulated", "urn:peppol:france:billing:regulated"),
    ]:
        invoice = inv()
        invoice.profile = profile
        root = ET.fromstring(to_ubl(invoice))
        assert root.find("cbc:ProfileID", NS).text == expected


def test_peppol_ubl():
    root = ET.fromstring(to_ubl(inv()))
    assert root.find("cbc:CustomizationID", NS).text.startswith(
        "urn:cen.eu:en16931:2017#compliant#urn:fdc:peppol.eu:2017:poacc:billing:3.0"
    )
    assert root.find("cbc:ProfileID", NS).text.endswith(":billing:01:1.0")
    assert {x.attrib["schemeID"] for x in root.findall(".//cbc:EndpointID", NS)} == {
        "0088"
    }
    assert root.find("cbc:BuyerReference", NS).text == "BR-1"
    assert root.find(".//cac:PartyName/cbc:Name", NS).text == "Seller"
    assert root.find(".//cac:PartyLegalEntity/cbc:CompanyID", NS).text == "123456789"
    assert root.find(".//cac:PaymentMeans/cbc:PaymentID", NS) is None


def test_payment_bic_mapping():
    root = ET.fromstring(to_ubl(inv()))
    assert root.find(
        ".//cac:FinancialInstitutionBranch/cbc:ID", NS
    ).text == "BNPAFRPP"


def test_order_reference():
    invoice = inv()
    invoice.buyer_reference = None
    invoice.order_reference = "PO-42"
    root = ET.fromstring(to_ubl(invoice))
    assert root.find("cac:OrderReference/cbc:ID", NS).text == "PO-42"


def test_reference_required():
    invoice = inv()
    invoice.buyer_reference = None
    invoice.order_reference = None
    try:
        to_ubl(invoice)
        assert False
    except ValueError as exc:
        assert "buyer_reference or order_reference" in str(exc)


def test_generic_en16931_does_not_require_peppol_endpoint():
    invoice = inv()
    invoice.profile = "eu"
    invoice.seller.endpoint_id = None
    invoice.seller.endpoint_scheme = None
    invoice.buyer.endpoint_id = None
    invoice.buyer.endpoint_scheme = None
    invoice.buyer_reference = None
    invoice.order_reference = None
    root = ET.fromstring(to_ubl(invoice))
    assert root.find("cbc:CustomizationID", NS).text == "urn:cen.eu:en16931:2017"
    assert root.find("cbc:ProfileID", NS) is None


def test_credit_note_uses_creditnote_root():
    invoice = inv()
    invoice.type_code = "381"
    root = ET.fromstring(to_ubl(invoice))
    assert root.tag.endswith("CreditNote")
    assert root.find("cbc:CreditNoteTypeCode", NS).text == "381"

def test_ubl_header_sequence_due_date_and_note():
    invoice = inv()
    invoice.due_date = __import__("datetime").date(2026, 12, 31)
    invoice.note = "Payment for December services"
    invoice.order_reference = "PO-2026-12"
    root = ET.fromstring(to_ubl(invoice))

    tags = [
        child.tag.split("}")[-1]
        for child in root
    ]
    assert tags.index("IssueDate") < tags.index("DueDate")
    assert tags.index("DueDate") < tags.index("InvoiceTypeCode")
    assert tags.index("InvoiceTypeCode") < tags.index("Note")
    assert tags.index("Note") < tags.index("DocumentCurrencyCode")
    assert tags.index("DocumentCurrencyCode") < tags.index("BuyerReference")
    assert tags.index("BuyerReference") < tags.index("OrderReference")
    assert tags.index("OrderReference") < tags.index("AccountingSupplierParty")
    assert tags.index("AccountingSupplierParty") < tags.index("AccountingCustomerParty")
    assert tags.index("AccountingCustomerParty") < tags.index("PaymentMeans")
    assert tags.index("PaymentMeans") < tags.index("TaxTotal")
    assert tags.index("TaxTotal") < tags.index("LegalMonetaryTotal")
    assert tags.index("LegalMonetaryTotal") < tags.index("InvoiceLine")


def test_credit_note_header_sequence():
    invoice = inv()
    invoice.type_code = "381"
    invoice.due_date = __import__("datetime").date(2026, 12, 31)
    invoice.note = "Credit note reason"
    root = ET.fromstring(to_ubl(invoice))

    tags = [child.tag.split("}")[-1] for child in root]
    assert "DueDate" not in tags            # not allowed at the root of a CreditNote
    assert tags.index("IssueDate") < tags.index("CreditNoteTypeCode")
    assert tags.index("CreditNoteTypeCode") < tags.index("Note")
    assert tags.index("Note") < tags.index("DocumentCurrencyCode")
    due = root.find("cac:PaymentMeans/cbc:PaymentDueDate", NS)
    assert due is not None and due.text == "2026-12-31"
    means = [c.tag.split("}")[-1] for c in root.find("cac:PaymentMeans", NS)]
    assert means.index("PaymentMeansCode") < means.index("PaymentDueDate")


def test_ubl_monetary_total_and_allowance_order():
    from tassili.model import AllowanceCharge
    invoice = inv()
    invoice.allowances = [AllowanceCharge(charge_indicator=False, amount=Decimal("1.00"), reason="Discount", reason_code="95")]
    root = ET.fromstring(to_ubl(invoice))
    tags = [c.tag.split("}")[-1] for c in root.find("cac:LegalMonetaryTotal", NS)]
    assert tags.index("TaxExclusiveAmount") < tags.index("TaxInclusiveAmount") < tags.index("AllowanceTotalAmount") < tags.index("PayableAmount")
    ac = [c.tag.split("}")[-1] for c in root.find("cac:AllowanceCharge", NS)]
    assert ac.index("ChargeIndicator") < ac.index("AllowanceChargeReasonCode") < ac.index("AllowanceChargeReason") < ac.index("Amount")


def test_ubl_nested_sequences_payment_party_and_line():
    invoice = inv()
    invoice.payment_id = "PMT-42"
    root = ET.fromstring(to_ubl(invoice))

    supplier = root.find("cac:AccountingSupplierParty/cac:Party", NS)
    assert supplier is not None
    supplier_tags = [child.tag.split("}")[-1] for child in supplier]
    assert supplier_tags.index("EndpointID") < supplier_tags.index("PartyName")
    assert supplier_tags.index("PartyName") < supplier_tags.index("PostalAddress")
    assert supplier_tags.index("PostalAddress") < supplier_tags.index("PartyTaxScheme")
    assert supplier_tags.index("PartyTaxScheme") < supplier_tags.index("PartyLegalEntity")

    payment = root.find("cac:PaymentMeans", NS)
    assert payment is not None
    payment_tags = [child.tag.split("}")[-1] for child in payment]
    assert payment_tags.index("PaymentMeansCode") < payment_tags.index("PaymentID")
    assert payment_tags.index("PaymentID") < payment_tags.index("PayeeFinancialAccount")

    account = payment.find("cac:PayeeFinancialAccount", NS)
    assert account is not None
    account_tags = [child.tag.split("}")[-1] for child in account]
    assert account_tags.index("ID") < account_tags.index("FinancialInstitutionBranch")

    line = root.find("cac:InvoiceLine", NS)
    assert line is not None
    line_tags = [child.tag.split("}")[-1] for child in line]
    assert line_tags.index("ID") < line_tags.index("InvoicedQuantity")
    assert line_tags.index("InvoicedQuantity") < line_tags.index("LineExtensionAmount")
    assert line_tags.index("LineExtensionAmount") < line_tags.index("Item")
    assert line_tags.index("Item") < line_tags.index("Price")

    item = line.find("cac:Item", NS)
    assert item is not None
    item_tags = [child.tag.split("}")[-1] for child in item]
    assert item_tags.index("Description") < item_tags.index("Name")
    assert item_tags.index("Name") < item_tags.index("ClassifiedTaxCategory")


def test_payment_terms_and_bic_without_iban():
    invoice = inv()
    invoice.payment_iban = None
    invoice.payment_means_code = "30"
    invoice.payment_bic = "BNPAFRPP"
    invoice.payment_proprietary_id = "FR123456789"
    invoice.payment_terms = "30 days net"
    root = ET.fromstring(to_ubl(invoice))
    payment = root.find("cac:PaymentMeans", NS)
    assert payment is not None
    assert payment.find("cbc:PaymentMeansCode", NS).text == "30"
    assert payment.find("cac:PayeeFinancialAccount/cbc:ID", NS).text == "FR123456789"
    assert payment.find("cac:PayeeFinancialAccount/cac:FinancialInstitutionBranch/cbc:ID", NS).text == "BNPAFRPP"
    assert root.find("cac:PaymentTerms/cbc:Note", NS).text == "30 days net"


def test_cii_payment_means_without_iban():
    from tassili.cii import to_cii
    invoice = inv()
    invoice.payment_iban = None
    invoice.payment_means_code = "30"
    invoice.payment_id = "PMT-7"
    invoice.payment_bic = "BNPAFRPP"
    invoice.payment_proprietary_id = "FR123456789"
    invoice.payment_terms = "30 days net"
    root = ET.fromstring(to_cii(invoice))
    ram = {"ram": "urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100"}
    assert root.find(".//ram:SpecifiedTradeSettlementPaymentMeans/ram:TypeCode", ram).text == "30"
    assert root.find(".//ram:PaymentReference", ram).text == "PMT-7"
    assert root.find(".//ram:PayeePartyCreditorFinancialAccount/ram:ProprietaryID", ram).text == "FR123456789"
    assert root.find(".//ram:PayeeSpecifiedCreditorFinancialInstitution/ram:BICID", ram).text == "BNPAFRPP"
    assert root.find(".//ram:SpecifiedTradePaymentTerms/ram:Description", ram).text == "30 days net"


def test_payment_bic_without_iban_omits_empty_account_id():
    invoice = inv()
    invoice.payment_iban = None
    invoice.payment_means_code = "30"
    invoice.payment_bic = "BNPAFRPP"
    invoice.payment_proprietary_id = "FR123456789"
    root = ET.fromstring(to_ubl(invoice))
    account = root.find(".//cac:PayeeFinancialAccount", NS)
    assert account is not None
    assert account.find("cbc:ID", NS).text == "FR123456789"
    assert account.find("cac:FinancialInstitutionBranch/cbc:ID", NS).text == "BNPAFRPP"

def test_ubl_credit_transfer_requires_payment_account_id():
    invoice = inv()
    invoice.payment_iban = None
    invoice.payment_proprietary_id = None
    invoice.payment_means_code = "30"
    invoice.payment_bic = "BNPAFRPP"
    try:
        to_ubl(invoice)
        assert False
    except ValueError as exc:
        assert "payment_iban or payment_proprietary_id" in str(exc)


def test_ubl_sepa_credit_transfer_requires_payment_account_id():
    invoice = inv()
    invoice.payment_iban = None
    invoice.payment_proprietary_id = None
    invoice.payment_means_code = "58"
    invoice.payment_bic = None
    try:
        to_ubl(invoice)
        assert False
    except ValueError as exc:
        assert "payment_iban or payment_proprietary_id" in str(exc)


def test_ubl_payment_iban_is_normalized():
    invoice = inv()
    invoice.payment_iban = "FR76 3000 6000 0112 3456 7890 189"
    root = ET.fromstring(to_ubl(invoice))
    assert root.find("cac:PaymentMeans/cac:PayeeFinancialAccount/cbc:ID", NS).text == "FR7630006000011234567890189"

def test_cii_payment_bic_without_account_id_is_rejected():
    from tassili.cii import to_cii
    invoice = inv()
    invoice.payment_iban = None
    invoice.payment_means_code = "30"
    invoice.payment_bic = "BNPAFRPP"
    try:
        to_cii(invoice)
        assert False
    except ValueError as exc:
        assert "payment_iban or payment_proprietary_id" in str(exc)

def test_ubl_proprietary_payment_account_is_serialized():
    invoice = inv()
    invoice.payment_iban = None
    invoice.payment_means_code = "58"
    invoice.payment_proprietary_id = "ACC-123"
    root = ET.fromstring(to_ubl(invoice))
    account = root.find("cac:PaymentMeans/cac:PayeeFinancialAccount", NS)
    assert account is not None
    assert account.find("cbc:ID", NS).text == "ACC-123"

def test_ubl_delivery_actual_date_precedes_delivery_location():
    invoice = inv()
    invoice.delivery_address = "10 Delivery Street"
    invoice.delivery_country = "FR"
    invoice.actual_delivery_date = __import__("datetime").date(2026, 12, 14)
    root = ET.fromstring(to_ubl(invoice))
    delivery = root.find("cac:Delivery", NS)
    tags = [child.tag.split("}")[-1] for child in delivery]
    assert tags.index("ActualDeliveryDate") < tags.index("DeliveryLocation")
    assert delivery.find("cbc:ActualDeliveryDate", NS).text == "2026-12-14"


def test_ubl_delivery_address_mapping():
    invoice = inv()
    invoice.delivery_address = "10 Delivery Street"
    invoice.delivery_postcode = "10001"
    invoice.delivery_city = "Paris"
    invoice.delivery_country = "FR"
    root = ET.fromstring(to_ubl(invoice))
    address = root.find("cac:Delivery/cac:DeliveryLocation/cac:Address", NS)
    assert address is not None
    assert address.find("cbc:StreetName", NS).text == "10 Delivery Street"
    assert address.find("cbc:PostalZone", NS).text == "10001"
    assert address.find("cbc:CityName", NS).text == "Paris"
    assert address.find("cac:Country/cbc:IdentificationCode", NS).text == "FR"


def test_ubl_delivery_address_requires_country():
    invoice = inv()
    invoice.delivery_address = "10 Delivery Street"
    try:
        to_ubl(invoice)
        assert False
    except ValueError as exc:
        assert "delivery_country" in str(exc)


def test_cii_delivery_address_mapping():
    from tassili.cii import to_cii
    invoice = inv()
    invoice.delivery_address = "10 Delivery Street"
    invoice.delivery_postcode = "10001"
    invoice.delivery_city = "Paris"
    invoice.delivery_country = "FR"
    root = ET.fromstring(to_cii(invoice))
    ram = {"ram": "urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100"}
    address = root.find(
        ".//ram:ApplicableHeaderTradeDelivery/ram:ShipToTradeParty/ram:PostalTradeAddress",
        ram,
    )
    assert address is not None
    assert address.find("ram:LineOne", ram).text == "10 Delivery Street"
    assert address.find("ram:PostcodeCode", ram).text == "10001"
    assert address.find("ram:CityName", ram).text == "Paris"
    assert address.find("ram:CountryID", ram).text == "FR"


def test_cii_delivery_address_requires_country():
    from tassili.cii import to_cii
    invoice = inv()
    invoice.delivery_address = "10 Delivery Street"
    try:
        to_cii(invoice)
        assert False
    except ValueError as exc:
        assert "delivery_country" in str(exc)


def test_invalid_vat_category_is_rejected_in_ubl_and_cii():
    invoice = inv()
    invoice.lines[0].vat_category = "X"
    try:
        to_ubl(invoice)
        assert False
    except ValueError as exc:
        assert "invalid VAT category code" in str(exc)

    from tassili.cii import to_cii
    try:
        to_cii(invoice)
        assert False
    except ValueError as exc:
        assert "invalid VAT category code" in str(exc)


def test_vat_category_is_normalized_to_uppercase():
    invoice = inv()
    invoice.lines[0].vat_category = "s"
    root = ET.fromstring(to_ubl(invoice))
    assert root.find(".//cac:ClassifiedTaxCategory/cbc:ID", NS).text == "S"


def test_invalid_payment_means_code_is_rejected():
    invoice = inv()
    invoice.payment_means_code = "999"
    try:
        to_ubl(invoice)
        assert False
    except ValueError as exc:
        assert "invalid payment means code" in str(exc)


def test_payment_means_code_is_normalized_to_uppercase():
    invoice = inv()
    invoice.payment_means_code = "zzz"
    root = ET.fromstring(to_ubl(invoice))
    assert root.find("cac:PaymentMeans/cbc:PaymentMeansCode", NS).text == "ZZZ"


def test_invalid_country_code_is_rejected_in_ubl_and_cii():
    invoice = inv()
    invoice.seller.country = "ZZ"
    try:
        to_ubl(invoice)
        assert False
    except ValueError as exc:
        assert "invalid country code" in str(exc)

    from tassili.cii import to_cii
    try:
        to_cii(invoice)
        assert False
    except ValueError as exc:
        assert "invalid country code" in str(exc)


def test_country_and_currency_codes_are_normalized():
    invoice = inv()
    invoice.seller.country = "dz"
    invoice.currency = "eur"
    root = ET.fromstring(to_ubl(invoice))
    assert root.find(".//cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cac:Country/cbc:IdentificationCode", NS).text == "DZ"
    assert root.find("cbc:DocumentCurrencyCode", NS).text == "EUR"


def test_invalid_currency_code_is_rejected_in_ubl_and_cii():
    invoice = inv()
    invoice.currency = "XYZ"
    try:
        to_ubl(invoice)
        assert False
    except ValueError as exc:
        assert "invalid currency code" in str(exc)

    from tassili.cii import to_cii
    try:
        to_cii(invoice)
        assert False
    except ValueError as exc:
        assert "invalid currency code" in str(exc)


def test_invalid_unit_code_is_rejected():
    invoice = inv()
    invoice.lines[0].unit = "BAD"
    with pytest.raises(ValueError, match="invalid unit code"):
        to_ubl(invoice)


def test_unit_code_is_normalized_to_uppercase():
    invoice = inv()
    invoice.lines[0].unit = "c62"
    root = ET.fromstring(to_ubl(invoice))
    assert root.find(".//cac:InvoiceLine/cbc:InvoicedQuantity", NS).attrib["unitCode"] == "C62"


def test_invalid_unit_code_is_rejected_in_cii():
    from tassili.cii import to_cii
    invoice = inv()
    invoice.lines[0].unit = "BAD"
    with pytest.raises(ValueError, match="invalid unit code"):
        to_cii(invoice)


def test_cii_unit_code_is_normalized_to_uppercase():
    from tassili.cii import to_cii
    invoice = inv()
    invoice.lines[0].unit = "c62"
    root = ET.fromstring(to_cii(invoice))
    ram = {"ram": "urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100"}
    assert root.find(".//ram:SpecifiedLineTradeDelivery/ram:BilledQuantity", ram).attrib["unitCode"] == "C62"



def test_invalid_gln_is_rejected_for_scheme_0088_in_ubl():
    invoice = inv()
    invoice.seller.endpoint_id = "1234567890123"
    with pytest.raises(ValueError, match="invalid GLN"):
        to_ubl(invoice)


def test_valid_gln_is_accepted_for_scheme_0088_in_ubl():
    invoice = inv()
    invoice.seller.endpoint_id = "9501101530003"
    root = ET.fromstring(to_ubl(invoice))
    assert root.find("cac:AccountingSupplierParty/cac:Party/cbc:EndpointID", NS).text == "9501101530003"


def test_invalid_gln_is_rejected_for_scheme_0088_in_cii():
    from tassili.cii import to_cii
    invoice = inv()
    invoice.seller.endpoint_id = "1234567890123"
    with pytest.raises(ValueError, match="invalid GLN"):
        to_cii(invoice)


def test_exempt_vat_requires_reason_in_ubl():
    invoice = inv()
    invoice.lines[0].vat_category = "E"
    with pytest.raises(ValueError, match="requires an exemption reason"):
        to_ubl(invoice)


def test_reverse_charge_requires_exact_reason_in_ubl():
    invoice = inv()
    invoice.lines[0].vat_category = "AE"
    invoice.vat_exemption_reason = "Exempt"
    with pytest.raises(ValueError, match="Reverse charge"):
        to_ubl(invoice)


def test_reverse_charge_vatex_code_in_ubl():
    invoice = inv()
    invoice.lines[0].vat_category = "AE"
    invoice.vat_exemption_reason = "VATEX-EU-AE"
    root = ET.fromstring(to_ubl(invoice))
    codes = root.findall(".//cbc:TaxExemptionReasonCode", NS)
    assert codes and codes[0].text == "VATEX-EU-AE"


def test_mismatched_vatex_code_and_vat_category_is_rejected():
    invoice = inv()
    invoice.lines[0].vat_category = "AE"
    invoice.vat_exemption_reason = "VATEX-EU-G"
    with pytest.raises(ValueError, match="requires VAT category G"):
        to_ubl(invoice)


def test_reverse_charge_valid_reason_in_ubl():
    invoice = inv()
    invoice.lines[0].vat_category = "AE"
    invoice.vat_exemption_reason = "Reverse charge"
    root = ET.fromstring(to_ubl(invoice))
    reasons = root.findall(".//cbc:TaxExemptionReason", NS)
    assert reasons and reasons[0].text == "Reverse charge"


def test_peppol_credit_note_type_396_uses_creditnote_root():
    invoice = inv()
    invoice.type_code = "396"
    invoice.profile = "peppol"
    invoice.buyer_reference = "BR-1"
    root = ET.fromstring(to_ubl(invoice))
    assert root.tag.endswith("CreditNote")
    assert root.find("cbc:CreditNoteTypeCode", NS).text == "396"


def test_peppol_tax_currency_must_differ_from_document_currency():
    invoice = inv()
    invoice.profile = "peppol"
    invoice.buyer_reference = "BR-1"
    invoice.tax_currency = "EUR"
    with pytest.raises(ValueError, match="TaxCurrencyCode"):
        to_ubl(invoice)


def test_peppol_direct_debit_requires_mandate_reference():
    invoice = inv()
    invoice.profile = "peppol"
    invoice.buyer_reference = "BR-1"
    invoice.payment_means_code = "59"
    with pytest.raises(ValueError, match="mandate_reference"):
        to_ubl(invoice)


def test_peppol_direct_debit_emits_mandate_reference():
    invoice = inv()
    invoice.profile = "peppol"
    invoice.buyer_reference = "BR-1"
    invoice.payment_means_code = "59"
    invoice.mandate_reference = "MANDATE-123"
    root = ET.fromstring(to_ubl(invoice))
    assert root.find(".//cac:PaymentMandate/cbc:ID", NS).text == "MANDATE-123"


def test_peppol_price_base_quantity_drives_r120_line_amount():
    invoice = inv()
    invoice.lines[0].price_base_quantity = 10
    root = ET.fromstring(to_ubl(invoice))
    amount = root.find("./cac:InvoiceLine/cbc:LineExtensionAmount", NS)
    assert amount.text == "20.00"


def test_whitespace_only_invoice_note_is_rejected():
    invoice = inv()
    invoice.note = "   "
    with pytest.raises(ValueError, match="invoice note"):
        to_ubl(invoice)


def test_empty_invoice_number_is_rejected():
    with pytest.raises(ValueError, match="invoice number"):
        Invoice.from_dict({
            "number": "   ",
            "issue_date": "2026-12-14",
            "seller": {"name": "Seller", "country": "FR"},
            "buyer": {"name": "Buyer", "country": "FR"},
            "lines": [{"description": "Service", "quantity": 1, "unit_price": 10}],
        })


def test_empty_line_description_is_rejected():
    with pytest.raises(ValueError, match="line description"):
        Invoice.from_dict({
            "number": "INV-1",
            "issue_date": "2026-12-14",
            "seller": {"name": "Seller", "country": "FR"},
            "buyer": {"name": "Buyer", "country": "FR"},
            "lines": [{"description": " ", "quantity": 1, "unit_price": 10}],
        })


def test_from_dict_parses_gross_price():
    invoice = inv()
    data = {
        "number": invoice.number,
        "issue_date": invoice.issue_date.isoformat(),
        "seller": invoice.seller.__dict__,
        "buyer": invoice.buyer.__dict__,
        "lines": [{
            "description": "Service",
            "quantity": 2,
            "unit_price": 100,
            "gross_price": 120,
            "vat_rate": 20,
        }],
        "buyer_reference": "BR-1",
        "profile": "peppol",
    }
    parsed = Invoice.from_dict(data)
    assert parsed.lines[0].gross_price == 120


def test_peppol_gross_price_emits_price_allowance():
    invoice = inv()
    invoice.lines[0].gross_price = 120
    root = ET.fromstring(to_ubl(invoice))
    price = root.find("./cac:InvoiceLine/cac:Price", NS)
    ac = price.find("./cac:AllowanceCharge", NS)
    assert ac.find("./cbc:ChargeIndicator", NS).text == "false"
    assert ac.find("./cbc:Amount", NS).text == "20.00"
    assert ac.find("./cbc:BaseAmount", NS).text == "120.00"


def test_gross_price_cannot_be_below_net_price():
    invoice = inv()
    invoice.lines[0].gross_price = 90
    with pytest.raises(ValueError, match="greater than or equal"):
        invoice.lines[0].__post_init__()


def test_peppol_price_base_quantity_is_emitted_and_validated():
    invoice = inv()
    invoice.lines[0].price_base_quantity = 10
    invoice.lines[0].price_base_unit = invoice.lines[0].unit
    root = ET.fromstring(to_ubl(invoice))
    base = root.find("./cac:InvoiceLine/cac:Price/cbc:BaseQuantity", NS)
    assert base.text == "10"
    assert base.attrib["unitCode"] == invoice.lines[0].unit


def test_price_base_quantity_must_be_positive():
    invoice = inv()
    with pytest.raises(ValueError, match="greater than zero"):
        invoice.lines[0].price_base_quantity = 0
        invoice.lines[0].__post_init__()


def test_price_base_unit_must_match_invoiced_unit():
    invoice = inv()
    invoice.lines[0].price_base_quantity = 1
    invoice.lines[0].price_base_unit = "KGM"
    with pytest.raises(ValueError, match="must match"):
        invoice.lines[0].__post_init__()


def test_peppol_allowance_charge_serialization_and_totals():
    invoice = inv()
    invoice.allowances = [AllowanceCharge(10, False, base_amount=100, percentage=10, reason="Discount")]
    invoice.charges = [AllowanceCharge(5, True, reason="Shipping")]
    root = ET.fromstring(to_ubl(invoice))
    ac = root.findall("./cac:AllowanceCharge", NS)
    assert len(ac) == 2
    assert root.find("./cac:LegalMonetaryTotal/cbc:AllowanceTotalAmount", NS).text == "10.00"
    assert root.find("./cac:LegalMonetaryTotal/cbc:ChargeTotalAmount", NS).text == "5.00"


def test_allowance_charge_requires_base_and_percentage_together():
    with pytest.raises(ValueError, match="provided together"):
        AllowanceCharge(10, False, base_amount=100, reason="Discount")


def test_allowance_charge_percentage_must_match_amount():
    with pytest.raises(ValueError, match="must equal"):
        AllowanceCharge(11, False, base_amount=100, percentage=10, reason="Discount")


def test_peppol_tax_currency_vat_amount_must_have_same_sign():
    invoice = inv()
    invoice.profile = "peppol"
    invoice.buyer_reference = "BR-1"
    invoice.tax_currency = "USD"
    invoice.tax_vat_amount = -invoice.total_vat
    with pytest.raises(ValueError, match="same sign"):
        to_ubl(invoice)


def test_peppol_tax_currency_is_emitted_when_different():
    invoice = inv()
    invoice.profile = "peppol"
    invoice.buyer_reference = "BR-1"
    invoice.tax_currency = "USD"
    invoice.tax_vat_amount = invoice.total_vat
    root = ET.fromstring(to_ubl(invoice))
    assert root.find("cbc:TaxCurrencyCode", NS).text == "USD"


def test_peppol_type_326_requires_german_parties():
    invoice = inv()
    invoice.type_code = "326"
    invoice.profile = "peppol"
    invoice.buyer_reference = "BR-1"
    with pytest.raises(ValueError, match="German"):
        to_ubl(invoice)


def test_peppol_type_384_allows_slovak_parties():
    invoice = inv()
    invoice.type_code = "384"
    invoice.profile = "peppol"
    invoice.buyer_reference = "BR-1"
    invoice.seller.country = "SK"
    invoice.buyer.country = "SK"
    root = ET.fromstring(to_ubl(invoice))
    assert root.find("cbc:InvoiceTypeCode", NS).text == "384"


def test_ubl_does_not_emit_empty_party_address_elements():
    invoice = inv()
    invoice.seller.address = ""
    invoice.seller.city = ""
    invoice.seller.postcode = ""
    root = ET.fromstring(to_ubl(invoice))
    assert root.find(".//cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:StreetName", NS) is None
    assert root.find(".//cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:CityName", NS) is None
    assert root.find(".//cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:PostalZone", NS) is None


def test_invalid_peppol_type_code_is_rejected():
    invoice = inv()
    invoice.type_code = "999"
    invoice.profile = "peppol"
    with pytest.raises(ValueError, match="invalid Peppol invoice type code"):
        to_ubl(invoice)


def test_invalid_eas_scheme_is_rejected_in_ubl():
    invoice = inv()
    invoice.seller.endpoint_scheme = "9999"
    with pytest.raises(ValueError, match="invalid EAS scheme"):
        to_ubl(invoice)


def test_eas_scheme_is_normalized_to_uppercase_in_ubl():
    invoice = inv()
    invoice.seller.endpoint_scheme = "em"
    root = ET.fromstring(to_ubl(invoice))
    assert root.find("cac:AccountingSupplierParty/cac:Party/cbc:EndpointID", NS).attrib["schemeID"] == "EM"


def test_invalid_eas_scheme_is_rejected_in_cii():
    from tassili.cii import to_cii
    invoice = inv()
    invoice.seller.endpoint_scheme = "9999"
    with pytest.raises(ValueError, match="invalid EAS scheme"):
        to_cii(invoice)


def test_whitespace_only_invoice_note_is_rejected():
    invoice = inv()
    invoice.note = "   "
    with pytest.raises(ValueError, match="invoice note"):
        to_ubl(invoice)


def test_whitespace_only_buyer_reference_is_rejected():
    invoice = inv()
    invoice.profile = "peppol"
    invoice.buyer_reference = "   "
    with pytest.raises(ValueError, match="buyer_reference"):
        to_ubl(invoice)


def test_whitespace_only_order_reference_is_rejected():
    invoice = inv()
    invoice.order_reference = "   "
    with pytest.raises(ValueError, match="order_reference"):
        to_ubl(invoice)


def test_whitespace_only_payment_id_is_rejected():
    invoice = inv()
    invoice.payment_means_code = "58"
    invoice.payment_iban = "FR7630006000011234567890189"
    invoice.payment_id = "   "
    with pytest.raises(ValueError, match="payment_id"):
        to_ubl(invoice)


def test_whitespace_only_payment_terms_are_rejected():
    invoice = inv()
    invoice.payment_terms = "   "
    with pytest.raises(ValueError, match="payment_terms"):
        to_ubl(invoice)


def test_payment_mandate_follows_payee_financial_account_in_ubl_sequence():
    invoice = inv()
    invoice.payment_means_code = "59"
    invoice.mandate_reference = "MANDATE-123"
    root = ET.fromstring(to_ubl(invoice))
    payment = root.find("cac:PaymentMeans", NS)
    tags = [child.tag.split("}")[-1] for child in payment]
    assert tags.index("PayeeFinancialAccount") < tags.index("PaymentMandate")


def test_whitespace_only_party_address_fields_are_omitted():
    invoice = inv()
    invoice.seller.address = "   "
    invoice.seller.city = "   "
    invoice.seller.postcode = "   "
    root = ET.fromstring(to_ubl(invoice))
    address = root.find("cac:AccountingSupplierParty/cac:Party/cac:PostalAddress", NS)
    assert address.find("cbc:StreetName", NS) is None
    assert address.find("cbc:CityName", NS) is None
    assert address.find("cbc:PostalZone", NS) is None


def test_whitespace_only_delivery_address_fields_are_omitted():
    invoice = inv()
    invoice.delivery_address = "   "
    invoice.delivery_city = "   "
    invoice.delivery_postcode = "   "
    invoice.delivery_country = "FR"
    root = ET.fromstring(to_ubl(invoice))
    address = root.find("cac:Delivery/cac:DeliveryLocation/cac:Address", NS)
    assert address.find("cbc:StreetName", NS) is None
    assert address.find("cbc:CityName", NS) is None
    assert address.find("cbc:PostalZone", NS) is None


@pytest.mark.parametrize("field", ["payment_iban", "payment_bic", "payment_proprietary_id"])
def test_whitespace_only_payment_fields_are_rejected(field):
    invoice = inv()
    setattr(invoice, field, "   ")
    with pytest.raises(ValueError, match=f"{field} must not be empty"):
        to_ubl(invoice)


def test_whitespace_only_party_identifiers_are_rejected():
    invoice = inv()
    invoice.seller.vat_id = "   "
    with pytest.raises(ValueError, match="vat_id must not be empty"):
        to_ubl(invoice)

    invoice = inv()
    invoice.seller.siren = "   "
    with pytest.raises(ValueError, match="siren must not be empty"):
        to_ubl(invoice)


def test_whitespace_only_allowance_charge_reason_is_rejected():
    with pytest.raises(ValueError, match="allowance/charge reason is required"):
        AllowanceCharge(amount=10, charge_indicator=False, reason="   ")


def test_whitespace_only_mandate_reference_is_rejected():
    invoice = inv()
    invoice.payment_means_code = "59"
    invoice.mandate_reference = "   "
    with pytest.raises(ValueError, match="mandate_reference must not be empty"):
        to_ubl(invoice)


def test_tax_vat_amount_requires_tax_currency():
    invoice = inv()
    invoice.tax_vat_amount = invoice.total_vat
    with pytest.raises(ValueError, match="tax_currency is required"):
        to_ubl(invoice)


def test_allowance_charge_requires_reason():
    with pytest.raises(ValueError, match="reason is required"):
        AllowanceCharge(amount=10, charge_indicator=False)

def test_invoice_requires_at_least_one_line():
    with pytest.raises(ValueError, match="at least one line"):
        inv(lines=[])

def test_line_rejects_negative_unit_price():
    with pytest.raises(ValueError, match="unit_price"):
        Line(description="Item", quantity=Decimal("1"), unit_price=Decimal("-1"))

def test_invoice_rejects_negative_prepaid_amount():
    with pytest.raises(ValueError, match="prepaid_amount"):
        inv(prepaid_amount=-1)

def test_invoice_normalizes_currency_code():
    invoice = inv(currency="eur")
    assert invoice.currency == "EUR"

def test_peppol_rejects_vat_id_without_country_prefix():
    invoice = inv()
    invoice.profile = "peppol"
    invoice.buyer_reference = "BR-1"
    invoice.seller.vat_id = "123456789"
    with pytest.raises(ValueError, match="VAT identifier"):
        to_ubl(invoice)

def test_peppol_accepts_greek_el_vat_prefix():
    invoice = inv()
    invoice.profile = "peppol"
    invoice.buyer_reference = "BR-1"
    invoice.seller.vat_id = "EL123456789"
    xml = to_ubl(invoice)
    assert "EL123456789" in xml.decode()

def test_peppol_o_category_omits_vat_percent():
    invoice = inv()
    invoice.profile = "peppol"
    invoice.buyer_reference = "BR-1"
    invoice.lines[0].vat_category = "O"
    invoice.lines[0].vat_rate = 0
    invoice.vat_exemption_reason = "Not subject to VAT"
    invoice.seller.vat_id = invoice.buyer.vat_id = None  # BR-O-02
    invoice.seller.siren = "732829320"
    root = ET.fromstring(to_ubl(invoice))
    category = root.find(".//cac:TaxSubtotal/cac:TaxCategory", NS)
    assert category.find("cbc:Percent", NS) is None

def test_allowance_charge_amount_must_be_non_negative():
    with pytest.raises(ValueError, match="must not be negative"):
        AllowanceCharge(amount=-1, charge_indicator=False, reason="Discount")


def test_allowance_charge_base_amount_must_be_positive():
    with pytest.raises(ValueError, match="base_amount must be greater than zero"):
        AllowanceCharge(amount=0, charge_indicator=False, base_amount=0, percentage=0, reason="Discount")


def test_allowance_charge_percentage_must_be_non_negative():
    with pytest.raises(ValueError, match="percentage must not be negative"):
        AllowanceCharge(amount=0, charge_indicator=False, base_amount=100, percentage=-1, reason="Discount")


def test_vat_breakdown_does_not_double_count_line_allowances():
    invoice = inv()
    invoice.lines[0].allowances = [AllowanceCharge(amount=10, charge_indicator=False, vat_rate=20, vat_category="S", reason="Discount")]
    assert invoice.lines[0].net == 190
    breakdown = invoice.vat_breakdown()
    assert breakdown[("S", 20)]["base"] == 190
    assert breakdown[("S", 20)]["tax"] == 38


def test_vat_category_o_has_zero_tax():
    invoice = inv()
    invoice.lines[0].vat_category = "O"
    invoice.lines[0].vat_rate = 0
    assert invoice.total_vat == 0


def test_line_allowance_vat_category_must_match_line():
    invoice = inv()
    invoice.lines[0].allowances = [AllowanceCharge(amount=10, charge_indicator=False, vat_rate=0, vat_category="Z", reason="Discount")]
    with pytest.raises(ValueError, match="must match the line"):
        invoice.lines[0].__post_init__()


@pytest.mark.parametrize("category", ["E", "G", "K", "AE", "L", "M"])
def test_zero_rate_vat_categories_reject_nonzero_rate(category):
    invoice = inv()
    invoice.lines[0].vat_category = category
    invoice.lines[0].vat_rate = 20
    with pytest.raises(ValueError, match="must have a zero VAT rate"):
        invoice.lines[0].__post_init__()


def test_standard_vat_category_rejects_zero_rate():
    invoice = inv()
    invoice.lines[0].vat_category = "S"
    invoice.lines[0].vat_rate = 0
    with pytest.raises(ValueError, match="must have a positive VAT rate"):
        invoice.lines[0].__post_init__()


@pytest.mark.parametrize(("category", "seller_vat", "buyer_vat"), [
    ("E", None, "BE0123456749"),
    ("G", None, "BE0123456749"),
    ("K", "BE0123456749", None),
    ("AE", None, "BE0123456749"),
])
def test_peppol_special_vat_categories_require_identifiers(category, seller_vat, buyer_vat):
    invoice = inv()
    invoice.profile = "peppol"
    invoice.seller.vat_id = seller_vat
    invoice.buyer.vat_id = buyer_vat
    invoice.lines[0].vat_category = category
    invoice.lines[0].vat_rate = 0
    with pytest.raises(ValueError):
        to_ubl(invoice)


def test_peppol_k_requires_delivery_date_and_country():
    invoice = inv()
    invoice.profile = "peppol"
    invoice.seller.vat_id = "BE0123456749"
    invoice.buyer.vat_id = "BE0000000097"
    invoice.lines[0].vat_category = "K"
    invoice.lines[0].vat_rate = 0
    with pytest.raises(ValueError, match="VAT category K"):
        to_ubl(invoice)


def test_peppol_o_rejects_vat_identifiers():
    invoice = inv()
    invoice.profile = "peppol"
    invoice.lines[0].vat_category = "O"
    invoice.lines[0].vat_rate = 0
    invoice.seller.vat_id = "BE0123456749"
    with pytest.raises(ValueError, match="VAT category O"):
        to_ubl(invoice)


def test_from_dict_parses_tax_currency_and_amount():
    data = invoice_dict()
    data["tax_currency"] = "DZD"
    data["tax_vat_amount"] = "123.45"
    parsed = Invoice.from_dict(data)
    assert parsed.tax_currency == "DZD"
    assert parsed.tax_vat_amount == Decimal("123.45")


def test_line_net_rounds_base_calculation_before_adjustments():
    line = Line(
        description="Rounding",
        quantity=Decimal("3"),
        unit_price=Decimal("0.333"),
        vat_rate=20,
        allowances=[AllowanceCharge(amount=Decimal("0.01"), charge_indicator=False,
                                    vat_rate=20, vat_category="S", reason="Discount")],
        charges=[AllowanceCharge(amount=Decimal("0.02"), charge_indicator=True,
                                vat_rate=20, vat_category="S", reason="Charge")],
    )
    # 3 * 0.333 = 0.999 -> 1.00, then +0.02 - 0.01 = 1.01.
    assert line.net == Decimal("1.01")


def test_swedish_peppol_vat_format_is_enforced():
    from tassili.model import validate_swedish_vat_id
    assert validate_swedish_vat_id("SE556016068001") == "SE556016068001"
    import pytest
    with pytest.raises(ValueError):
        validate_swedish_vat_id("SE5560160680")
    with pytest.raises(ValueError):
        validate_swedish_vat_id("SE5560160680AB")


def test_swedish_domestic_standard_vat_rates_are_restricted():
    from datetime import date
    from decimal import Decimal
    import pytest
    from tassili.model import Invoice, Line, Party
    seller = Party(name="Seller", country="SE", vat_id="SE556016068001", endpoint_id="5560160680", endpoint_scheme="0007")
    buyer = Party(name="Buyer", country="SE", vat_id="SE556016068001", endpoint_id="5560160680", endpoint_scheme="0007")
    bad = Invoice(number="SE-R-006", issue_date=date(2026, 12, 14), seller=seller, buyer=buyer,
                  lines=[Line(description="Item", quantity=Decimal("1"), unit_price=Decimal("100"), vat_rate=Decimal("20"), vat_category="S")],
                  buyer_reference="REF", profile="peppol")
    with pytest.raises(ValueError):
        from tassili.ubl import to_ubl
        to_ubl(bad)


def test_swedish_f_skatt_registration_text_is_enforced():
    from datetime import date
    from decimal import Decimal
    import pytest
    from tassili.model import Invoice, Line, Party
    from tassili.ubl import to_ubl
    seller = Party(name="Seller", country="SE", vat_id="SE556016068001",
                   siren="5560160680", tax_registration_identifier="Godkänd för F-skatt",
                   endpoint_id="5560160680", endpoint_scheme="0007")
    buyer = Party(name="Buyer", country="SE", vat_id="SE556016068001",
                  endpoint_id="5560160680", endpoint_scheme="0007")
    inv = Invoice(number="F-SKATT", issue_date=date(2026, 12, 14), seller=seller, buyer=buyer,
                  lines=[Line(description="Item", quantity=Decimal("1"), unit_price=Decimal("100"), vat_rate=Decimal("25"))],
                  buyer_reference="REF", profile="peppol")
    xml = to_ubl(inv).decode("utf-8")
    assert "Godkänd för F-skatt" in xml
    bad = Party(name="Seller", country="SE", vat_id="SE556016068001",
                siren="5560160680", tax_registration_identifier="Wrong",
                endpoint_id="5560160680", endpoint_scheme="0007")
    inv.seller = bad
    with pytest.raises(ValueError):
        to_ubl(inv)
