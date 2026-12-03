import copy
import json
import os
import xml.etree.ElementTree as ET
from decimal import Decimal

import pytest

from tassili import Invoice, to_cii, to_peppol, to_ubl, validate
from tassili.cii import NS as CII_NS
from tassili.cli import main
from tassili.validate import iban_ok

HERE = os.path.dirname(__file__)
EX = os.path.join(HERE, "..", "examples")
UBL = {
    "cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
    "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
}


def load(*path):
    with open(os.path.join(EX, *path), encoding="utf-8") as fh:
        return json.load(fh)


def inv(*path):
    return Invoice.from_dict(load(*path))


PEPPOL_EXAMPLES = ["facture-fr-be.json", "avoir-fr-be.json", "invoice-de-nl.json"]


# ---------- validation ----------------------------------------------------
@pytest.mark.parametrize("name", PEPPOL_EXAMPLES)
def test_peppol_examples_are_valid(name):
    res = validate(inv("peppol", name), profile="peppol")
    assert res["ok"], res["errors"]


def test_french_rules_only_for_french_parties():
    i = inv("peppol", "invoice-de-nl.json")
    d = load("peppol", "invoice-de-nl.json")
    d["seller"]["vat_id"] = "DE1"        # still fine for the generic core (prefix check only)
    assert not any("SIREN" in e for e in validate(Invoice.from_dict(d))["errors"])
    d = load("facture.json")
    d["seller"].pop("siren")
    assert any("SIREN" in e for e in validate(Invoice.from_dict(d))["errors"])
    assert validate(i)["ok"]


def test_siret_endpoint_yields_siren_check():
    d = load("peppol", "facture-fr-be.json")
    d["seller"]["legal_id"] = "12345678900001"   # SIRET with a bad SIREN prefix / Luhn
    errors = " ".join(validate(Invoice.from_dict(d))["errors"])
    assert "SIREN" in errors or "SIRET" in errors


def test_peppol_requires_endpoints_and_references():
    d = load("peppol", "invoice-de-nl.json")
    for k in ("endpoint_id", "endpoint_scheme"):
        d["seller"].pop(k)
    d["buyer_reference"] = None
    errors = " ".join(validate(Invoice.from_dict(d), profile="peppol")["errors"])
    assert "R020" in errors and "R003" in errors
    # same invoice is fine for plain EN 16931
    assert validate(Invoice.from_dict(d))["ok"]


def test_peppol_rejects_email_endpoint():
    d = load("peppol", "invoice-de-nl.json")
    d["buyer"].update(endpoint_id="a@b.nl", endpoint_scheme="EM")
    assert any("EM" in e for e in validate(Invoice.from_dict(d), profile="peppol")["errors"])


def test_exemption_reason_required():
    d = load("peppol", "facture-fr-be.json")
    d.pop("exemption_reason"), d.pop("exemption_reason_code")
    res = validate(Invoice.from_dict(d))
    assert any("BR-AE-10" in e for e in res["errors"])


def test_reverse_charge_needs_buyer_vat():
    d = load("peppol", "facture-fr-be.json")
    d["buyer"]["vat_id"] = None
    assert any("BR-AE-02" in e for e in validate(Invoice.from_dict(d))["errors"])


def test_due_date_or_terms_required():
    d = load("peppol", "invoice-de-nl.json")
    d["due_date"] = None
    d["payment_terms"] = None
    assert any("BR-CO-25" in e for e in validate(Invoice.from_dict(d))["errors"])
    d["payment_terms"] = "Net 30 days"
    assert validate(Invoice.from_dict(d))["ok"]


def test_credit_note_without_reference_warns():
    d = load("peppol", "avoir-fr-be.json")
    d.pop("preceding_invoice")
    res = validate(Invoice.from_dict(d))
    assert res["ok"] and any("BT-25" in w for w in res["warnings"])


def test_iban_checksum():
    assert iban_ok("DE89370400440532013000")
    assert not iban_ok("DE89370400440532013001")
    d = load("facture.json")
    d["payment_iban"] = "FR7630006000011234567890188"
    assert any("IBAN" in e for e in validate(Invoice.from_dict(d))["errors"])


def test_languages():
    d = load("facture.json")
    d["number"] = " "
    assert "BR-02" in validate(Invoice.from_dict(d))["errors"][0]
    assert "manquant" in validate(Invoice.from_dict(d), lang="fr")["errors"][0]


def test_unknown_profile():
    with pytest.raises(ValueError):
        validate(inv("facture.json"), profile="nope")


# ---------- UBL / Peppol ----------------------------------------------------
def test_ubl_invoice_structure():
    i = inv("peppol", "invoice-de-nl.json")
    root = ET.fromstring(to_ubl(i))
    assert root.tag.endswith("}Invoice")
    f = lambda p: root.find(p, UBL)
    assert f("cbc:CustomizationID").text == "urn:cen.eu:en16931:2017"
    assert f("cbc:ProfileID") is None
    assert f("cbc:InvoiceTypeCode").text == "380"
    assert f("cbc:BuyerReference").text == "04011000-12345-34"
    assert f("cac:LegalMonetaryTotal/cbc:PayableAmount").text == "744.51"
    assert f("cac:LegalMonetaryTotal/cbc:PayableAmount").get("currencyID") == "EUR"
    assert len(root.findall("cac:InvoiceLine", UBL)) == 3
    ep = f("cac:AccountingSupplierParty/cac:Party/cbc:EndpointID")
    assert (ep.text, ep.get("schemeID")) == ("DE123456789", "9930")
    rates = {t.find("cac:TaxCategory/cbc:Percent", UBL).text for t in root.findall("cac:TaxTotal/cac:TaxSubtotal", UBL)}
    assert rates == {"19.00", "7.00"}


def test_peppol_ids_and_order_of_header():
    root = ET.fromstring(to_peppol(inv("peppol", "facture-fr-be.json")))
    tags = [c.tag.split("}")[1] for c in root]
    assert tags[:4] == ["CustomizationID", "ProfileID", "ID", "IssueDate"]
    assert root.find("cbc:CustomizationID", UBL).text.endswith("urn:fdc:peppol.eu:2017:poacc:billing:3.0")
    assert root.find("cbc:ProfileID", UBL).text == "urn:fdc:peppol.eu:2017:poacc:billing:01:1.0"
    # UBL sequence: references before parties, parties before payment, totals before lines
    order = ["BuyerReference", "OrderReference", "AccountingSupplierParty", "AccountingCustomerParty", "Delivery",
             "PaymentMeans", "PaymentTerms", "TaxTotal", "LegalMonetaryTotal", "InvoiceLine"]
    pos = [tags.index(t) for t in order]
    assert pos == sorted(pos)
    assert root.find("cac:OrderReference/cbc:ID", UBL).text == "PO-88123"


def test_ubl_exemption_reason():
    root = ET.fromstring(to_ubl(inv("peppol", "facture-fr-be.json")))
    cat = root.find("cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory", UBL)
    assert cat.find("cbc:ID", UBL).text == "AE"
    assert cat.find("cbc:TaxExemptionReasonCode", UBL).text == "VATEX-EU-AE"
    assert cat.find("cbc:TaxExemptionReason", UBL).text.startswith("Autoliquidation")
    assert root.find("cac:TaxTotal/cbc:TaxAmount", UBL).text == "0.00"


def test_ubl_credit_note():
    root = ET.fromstring(to_peppol(inv("peppol", "avoir-fr-be.json")))
    assert root.tag == "{urn:oasis:names:specification:ubl:schema:xsd:CreditNote-2}CreditNote"
    assert root.find("cbc:CreditNoteTypeCode", UBL).text == "381"
    assert root.find("cbc:DueDate", UBL) is None            # not allowed in CreditNote
    assert root.find("cac:PaymentMeans/cbc:PaymentDueDate", UBL).text == "2026-12-10"
    assert root.find("cac:BillingReference/cac:InvoiceDocumentReference/cbc:ID", UBL).text == "FA-2026-0201"
    line = root.find("cac:CreditNoteLine", UBL)
    assert line.find("cbc:CreditedQuantity", UBL).get("unitCode") == "DAY"
    assert root.find("cac:InvoiceLine", UBL) is None
    assert root.find("cac:LegalMonetaryTotal/cbc:PayableAmount", UBL).text == "650.00"


# ---------- CII additions ---------------------------------------------------
def test_cii_references_and_exemption():
    root = ET.fromstring(to_cii(inv("peppol", "facture-fr-be.json")))
    ns = CII_NS
    base = "rsm:SupplyChainTradeTransaction/"
    assert root.find(base + "ram:ApplicableHeaderTradeAgreement/ram:BuyerOrderReferencedDocument/ram:IssuerAssignedID", ns).text == "PO-88123"
    assert root.find(base + "ram:ApplicableHeaderTradeAgreement/ram:BuyerReference", ns).text == "PROJET-ALPHA"
    sell = root.find(base + "ram:ApplicableHeaderTradeAgreement/ram:SellerTradeParty", ns)
    uri = sell.find("ram:URIUniversalCommunication/ram:URIID", ns)
    assert (uri.text, uri.get("schemeID")) == ("12345678200002", "0009")
    assert sell.find("ram:SpecifiedLegalOrganization/ram:ID", ns).get("schemeID") == "0009"
    tax = root.find(base + "ram:ApplicableHeaderTradeSettlement/ram:ApplicableTradeTax", ns)
    assert tax.find("ram:ExemptionReasonCode", ns).text == "VATEX-EU-AE"
    assert tax.find("ram:CategoryCode", ns).text == "AE"
    assert root.find(base + "ram:ApplicableHeaderTradeDelivery/ram:ActualDeliverySupplyChainEvent/ram:OccurrenceDateTime/udt:DateTimeString", ns).text == "20261128"


def test_cii_credit_note_reference():
    root = ET.fromstring(to_cii(inv("peppol", "avoir-fr-be.json")))
    ns = CII_NS
    assert root.find("rsm:ExchangedDocument/ram:TypeCode", ns).text == "381"
    ref = root.find("rsm:SupplyChainTradeTransaction/ram:ApplicableHeaderTradeSettlement/ram:InvoiceReferencedDocument/ram:IssuerAssignedID", ns)
    assert ref.text == "FA-2026-0201"


# ---------- totals ----------------------------------------------------------
def test_totals_multi_rate_german_invoice():
    i = inv("peppol", "invoice-de-nl.json")
    assert i.total_net == Decimal("633.70")      # 298.80 + 255 + 79.90
    assert i.total_vat == Decimal("110.81")      # 56.77 + 48.45 + 5.59
    assert i.total_gross == Decimal("744.51")


# ---------- CLI -------------------------------------------------------------
def test_cli_all_formats(tmp_path, capsys):
    src = os.path.join(EX, "peppol", "facture-fr-be.json")
    assert main(["convert", src, "-o", str(tmp_path), "-f", "all"]) == 0
    assert sorted(os.listdir(tmp_path)) == ["FA-2026-0201.peppol.xml", "FA-2026-0201.ubl.xml", "FA-2026-0201.xml"]
    out = capsys.readouterr().out
    assert "[peppol]" in out


def test_cli_peppol_blocks_non_peppol_invoice(tmp_path):
    src = os.path.join(EX, "facture.json")       # e-mail endpoints only
    assert main(["convert", src, "-o", str(tmp_path), "-f", "peppol"]) == 1
    assert os.listdir(tmp_path) == []
    assert main(["convert", src, "-o", str(tmp_path), "-f", "cii,ubl"]) == 0


def test_cli_french_messages(capsys):
    assert main(["--lang", "fr", "check", os.path.join(EX, "avoir.json")]) == 0
    assert "Avoir AV-2026-0003" in capsys.readouterr().out


def test_cli_batch_with_new_columns(tmp_path):
    import csv
    seller = os.path.join(EX, "vendeur.json")
    path = tmp_path / "in.csv"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["number", "issue_date", "due_date", "buyer_name", "buyer_vat", "buyer_address", "buyer_postcode",
                    "buyer_city", "buyer_country", "buyer_endpoint_id", "buyer_endpoint_scheme", "order_reference",
                    "description", "quantity", "unit_price", "vat_rate"])
        w.writerow(["X-1", "2026-12-01", "2026-12-31", "Voorbeeld Handel B.V.", "NL123456782B01", "Keizersgracht 100",
                    "1015 AA", "Amsterdam", "NL", "NL123456782B01", "9944", "PO-1", "Service", "1", "100", "20"])
    from tassili.csv_import import load_csv
    [i] = load_csv(str(path), seller)
    assert i.order_reference == "PO-1" and i.buyer.endpoint == ("NL123456782B01", "9944")
