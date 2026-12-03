import os
import copy
import json
import xml.etree.ElementTree as ET
from decimal import Decimal

from tassili import Invoice, validate, to_cii, siren_ok, fr_vat_ok, fr_vat_from_siren
from tassili.cii import NS
from tassili.csv_import import load_csv

HERE = os.path.dirname(__file__)
EX = os.path.join(HERE, "..", "examples")


def load():
    with open(os.path.join(EX, "facture.json"), encoding="utf-8") as fh:
        return json.load(fh)


def test_siren_and_vat():
    assert siren_ok("123456782")
    assert not siren_ok("123456789")
    assert fr_vat_from_siren("123456782") == "FR11123456782"
    assert fr_vat_ok("FR11123456782")
    assert not fr_vat_ok("FR12123456782")


def test_totals():
    inv = Invoice.from_dict(load())
    assert inv.total_net == Decimal("2441.00")          # 2250 + 120 + 71
    assert inv.total_vat == Decimal("477.91")           # 474.00 + 3.905→3.91
    assert inv.total_gross == Decimal("2918.91")


def test_valid_invoice():
    res = validate(Invoice.from_dict(load()))
    assert res["ok"], res["errors"]


def test_detects_errors():
    d = load()
    d["seller"]["siren"] = "123456789"
    d["buyer"]["vat_id"] = "FR99987654324"
    d["lines"][0]["vat_rate"] = 0
    d["due_date"] = "2026-01-01"
    res = validate(Invoice.from_dict(d))
    text = " ".join(res["errors"])
    assert not res["ok"]
    assert "SIREN invalide" in text
    assert "TVA invalide" in text
    assert "catégorie S avec un taux de 0" in text
    assert "antérieure" in text


def test_cii_xml_structure():
    inv = Invoice.from_dict(load())
    root = ET.fromstring(to_cii(inv))
    f = lambda path: root.find(path, NS)
    assert f("rsm:ExchangedDocumentContext/ram:GuidelineSpecifiedDocumentContextParameter/ram:ID").text == "urn:cen.eu:en16931:2017"
    assert f("rsm:ExchangedDocument/ram:ID").text == "F-2026-0042"
    ms = "rsm:SupplyChainTradeTransaction/ram:ApplicableHeaderTradeSettlement/ram:SpecifiedTradeSettlementHeaderMonetarySummation/"
    assert f(ms + "ram:GrandTotalAmount").text == "2918.91"
    assert len(root.findall("rsm:SupplyChainTradeTransaction/ram:IncludedSupplyChainTradeLineItem", NS)) == 3
    taxes = root.findall("rsm:SupplyChainTradeTransaction/ram:ApplicableHeaderTradeSettlement/ram:ApplicableTradeTax", NS)
    assert {t.find("ram:RateApplicablePercent", NS).text for t in taxes} == {"20.00", "5.50"}


def test_ubl_invoice_structure():
    from tassili import to_ubl
    from tassili.ubl import NS as UBL_NS, NS_INVOICE

    inv = Invoice.from_dict(load())
    root = ET.fromstring(to_ubl(inv))
    f = lambda path: root.find(path, UBL_NS)
    assert root.tag == "{%s}Invoice" % NS_INVOICE
    assert f("cbc:CustomizationID").text == "urn:cen.eu:en16931:2017"
    assert f("cbc:ID").text == "F-2026-0042"
    assert f("cbc:InvoiceTypeCode").text == "380"
    assert f("cbc:DocumentCurrencyCode").text == "EUR"
    assert f("cac:LegalMonetaryTotal/cbc:PayableAmount").text == "2918.91"
    assert f("cac:LegalMonetaryTotal/cbc:PayableAmount").get("currencyID") == "EUR"
    assert f("cac:TaxTotal/cbc:TaxAmount").text == "477.91"
    assert len(root.findall("cac:InvoiceLine", UBL_NS)) == 3
    subs = root.findall("cac:TaxTotal/cac:TaxSubtotal", UBL_NS)
    assert {s.find("cac:TaxCategory/cbc:Percent", UBL_NS).text for s in subs} == {"20.00", "5.50"}
    assert f("cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:CompanyID").get("schemeID") == "0002"


def test_ubl_element_order_matches_schema():
    """UBL is an ordered schema: header elements must come in a fixed sequence."""
    from tassili import to_ubl

    inv = Invoice.from_dict(load())
    names = [c.tag.split("}")[1] for c in ET.fromstring(to_ubl(inv))]
    expected = ["CustomizationID", "ID", "IssueDate", "DueDate", "InvoiceTypeCode", "DocumentCurrencyCode",
                "AccountingSupplierParty", "AccountingCustomerParty", "TaxTotal", "LegalMonetaryTotal",
                "InvoiceLine"]
    positions = [names.index(n) for n in expected if n in names]
    assert positions == sorted(positions)


def test_ubl_credit_note_uses_creditnote_root():
    from tassili import to_ubl
    from tassili.ubl import NS as UBL_NS, NS_CREDIT_NOTE

    d = load()
    d["type_code"] = "381"
    root = ET.fromstring(to_ubl(Invoice.from_dict(d)))
    assert root.tag == "{%s}CreditNote" % NS_CREDIT_NOTE
    assert root.find("cbc:CreditNoteTypeCode", UBL_NS).text == "381"
    assert root.find("cbc:DueDate", UBL_NS) is None          # not allowed in a CreditNote
    assert len(root.findall("cac:CreditNoteLine", UBL_NS)) == 3
    assert root.find("cac:CreditNoteLine/cbc:CreditedQuantity", UBL_NS) is not None


def test_ubl_and_cii_agree_on_totals():
    from tassili import to_ubl
    from tassili.ubl import NS as UBL_NS

    inv = Invoice.from_dict(load())
    cii = ET.fromstring(to_cii(inv))
    ubl = ET.fromstring(to_ubl(inv))
    cii_total = cii.find("rsm:SupplyChainTradeTransaction/ram:ApplicableHeaderTradeSettlement/"
                         "ram:SpecifiedTradeSettlementHeaderMonetarySummation/ram:GrandTotalAmount", NS).text
    ubl_total = ubl.find("cac:LegalMonetaryTotal/cbc:PayableAmount", UBL_NS).text
    assert cii_total == ubl_total


def test_safe_filename_blocks_path_traversal():
    from tassili.cli import safe_filename

    assert safe_filename("F-2026-0042") == "F-2026-0042"
    assert safe_filename("F/2026/1") == "F_2026_1"
    assert "/" not in safe_filename("../../etc/passwd")
    assert not safe_filename("../../etc/passwd").startswith(".")
    assert safe_filename("   ") == "facture"


def test_cli_convert_ubl_writes_inside_outdir(tmp_path):
    from tassili.cli import main

    d = load()
    d["number"] = "../évil/F-1"
    src = tmp_path / "f.json"
    src.write_text(json.dumps(d), encoding="utf-8")
    out = tmp_path / "out"
    assert main(["convert", str(src), "-o", str(out), "--format", "ubl", "--force"]) in (0, 1)
    files = list(out.iterdir())
    assert len(files) == 1 and files[0].name.endswith(".ubl.xml")
    assert not (tmp_path / "évil").exists()


def test_csv_batch():
    invs = load_csv(os.path.join(EX, "factures.csv"), os.path.join(EX, "vendeur.json"))
    assert [i.number for i in invs] == ["F-2026-0100", "F-2026-0101"]
    assert invs[0].total_net == Decimal("490.00")
    assert all(validate(i)["ok"] for i in invs)
