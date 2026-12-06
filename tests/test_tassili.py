import os
import copy
import json
import xml.etree.ElementTree as ET
from decimal import Decimal

from tassili import Invoice, validate, to_cii, siren_ok, fr_vat_ok, fr_vat_from_siren, gln_ok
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


def test_csv_batch():
    invs = load_csv(os.path.join(EX, "factures.csv"), os.path.join(EX, "vendeur.json"))
    assert [i.number for i in invs] == ["F-2026-0100", "F-2026-0101"]
    assert invs[0].total_net == Decimal("490.00")
    assert all(validate(i)["ok"] for i in invs)



def test_french_siret_validation():
    from tassili import siren_ok, siret_ok

    assert siren_ok("123456782")
    assert siret_ok("12345678200002")
    assert not siret_ok("12345678200003")


def test_peppol_gln_validation():
    assert gln_ok("1234567890128")
    assert gln_ok("9876543210982")
    assert not gln_ok("9876543210987")



def test_safe_filename_blocks_path_traversal():
    from tassili.cli import safe_filename

    assert safe_filename("F-2026-0042") == "F-2026-0042"
    assert safe_filename("F/2026/1") == "F_2026_1"
    assert "/" not in safe_filename("../../etc/passwd")
    assert not safe_filename("../../etc/passwd").startswith(".")
    assert safe_filename("   ") == "facture"


# ---- CLI: --format ubl ---------------------------------------------------
def test_cli_convert_ubl_writes_ubl_and_default_stays_cii(tmp_path, capsys):
    import os
    from tassili.cli import main
    src = os.path.join(os.path.dirname(__file__), "..", "examples", "facture.json")
    out = tmp_path / "out"
    assert main(["convert", src, "-o", str(out)]) == 0
    assert main(["convert", src, "-o", str(out), "--format", "ubl"]) == 0
    files = sorted(p.name for p in out.iterdir())
    assert len(files) == 2 and any(f.endswith(".ubl.xml") for f in files)
    ubl = next(p for p in out.iterdir() if p.name.endswith(".ubl.xml")).read_bytes()
    cii = next(p for p in out.iterdir() if not p.name.endswith(".ubl.xml")).read_bytes()
    assert b"urn:oasis:names:specification:ubl:schema:xsd:Invoice-2" in ubl
    assert b"CrossIndustryInvoice" in cii
