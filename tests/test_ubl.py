import xml.etree.ElementTree as ET

from tassili import Invoice, Party, to_ubl

NS = {
    "cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
    "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
}


def inv():
    seller = Party(
        "Seller",
        siren="123456789",
        vat_id="FR11123456782",
        address="1 Rue A",
        postcode="75001",
        city="Paris",
        country="FR",
        endpoint_id="1234567890128",
        endpoint_scheme="0088",
    )
    buyer = Party(
        "Buyer",
        vat_id="FR14987654324",
        address="2 Rue B",
        postcode="69001",
        city="Lyon",
        country="FR",
        endpoint_id="9876543210987",
        endpoint_scheme="0088",
    )
    return Invoice.from_dict(
        {
            "number": "INV-1",
            "issue_date": "2026-12-03",
            "seller": seller.__dict__,
            "buyer": buyer.__dict__,
            "lines": [
                {
                    "description": "Service",
                    "quantity": 2,
                    "unit_price": 100,
                    "vat_rate": 20,
                }
            ],
            "buyer_reference": "BR-1",
            "payment_iban": "FR7630006000011234567890189",
            "payment_bic": "BNPAFRPP",
            "profile": "peppol",
        }
    )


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
    assert root.find(".//cac:PaymentMeans/cbc:PaymentID", NS).text is None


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
