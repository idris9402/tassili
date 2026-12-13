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


# ---- cas types (examples/cas-types) -------------------------------------
import glob
import xml.etree.ElementTree as _ET
from decimal import Decimal as _D

from tassili.cii import to_cii as _to_cii
from tassili.ubl import to_ubl as _to_ubl

_CASDIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "cas-types")
_CAS = sorted(glob.glob(os.path.join(_CASDIR, "*.json")))


def _load(name):
    return Invoice.from_json(os.path.join(_CASDIR, f"{name}.json"))


def test_cas_types_are_valid_and_serialize_to_wellformed_xml():
    assert len(_CAS) == 5
    for path in _CAS:
        inv = Invoice.from_json(path)
        assert validate(inv)["ok"], path
        _ET.fromstring(_to_cii(inv))
        _ET.fromstring(_to_ubl(inv))


def test_prepaid_amount_reduces_the_amount_due_in_both_syntaxes():
    inv = _load("03-facture-finale-apres-acompte")
    assert inv.total_gross == _D("2400.00") and inv.amount_due == _D("1800.00")
    cii = _to_cii(inv).decode()
    assert "<ram:TotalPrepaidAmount>600.00</ram:TotalPrepaidAmount>" in cii
    assert "<ram:DuePayableAmount>1800.00</ram:DuePayableAmount>" in cii
    ubl = _to_ubl(inv).decode()
    assert ">600.00</cbc:PrepaidAmount>" in ubl and ">1800.00</cbc:PayableAmount>" in ubl


def test_fully_paid_invoice_has_zero_amount_due_and_no_payment_means():
    inv = _load("04-facture-deja-reglee")
    assert inv.amount_due == _D("0.00") and inv.payment_iban is None
    assert "PaymentMeans" not in _to_ubl(inv).decode()


def test_credit_note_references_the_original_invoice():
    inv = _load("05-avoir-381")
    cii = _to_cii(inv).decode()
    assert "<ram:IssuerAssignedID>F-2026-0042</ram:IssuerAssignedID>" in cii
    ubl = _to_ubl(inv).decode()
    assert "BillingReference" in ubl and ">F-2026-0042</cbc:ID>" in ubl
    bare = Invoice.from_dict({**__import__("json").load(open(os.path.join(_CASDIR, "05-avoir-381.json"), encoding="utf-8")),
                              "preceding_invoice": None, "preceding_invoice_date": None})
    assert any("référence" in w for w in validate(bare)["warnings"])


def test_franchise_en_base_writes_the_exemption_reason():
    inv = _load("01-franchise-en-base")
    assert "<ram:ExemptionReason>TVA non applicable, art. 293 B du CGI</ram:ExemptionReason>" in _to_cii(inv).decode()
    assert "TaxExemptionReason" in _to_ubl(inv).decode()


def test_vat_is_rounded_once_per_rate():
    inv = _load("02-plusieurs-taux-tva")
    assert inv.total_vat == sum((g["tax"] for g in inv.vat_breakdown().values()), _D("0"))
    assert len(inv.vat_breakdown()) == 4


def test_negative_prepaid_amount_is_an_error():
    inv = _load("03-facture-finale-apres-acompte")
    inv.prepaid_amount = _D("-1")
    assert not validate(inv)["ok"]


def test_cii_preserves_payment_means_and_reference():
    inv = Invoice.from_dict(load())
    inv.payment_iban = "FR761234567890"
    inv.payment_means_code = "30"
    inv.payment_id = "REM-42"
    root = ET.fromstring(to_cii(inv))
    st = root.find("rsm:SupplyChainTradeTransaction/ram:ApplicableHeaderTradeSettlement", NS)
    assert st.find("ram:SpecifiedTradeSettlementPaymentMeans/ram:TypeCode", NS).text == "30"
    assert st.find("ram:PaymentReference", NS).text == "REM-42"


def test_cii_maps_payment_bic():
    inv = Invoice.from_dict(load())
    inv.payment_iban = "FR761234567890"
    inv.payment_bic = "AGRIFRPPXXX"
    root = ET.fromstring(to_cii(inv))
    st = root.find("rsm:SupplyChainTradeTransaction/ram:ApplicableHeaderTradeSettlement", NS)
    bic = st.find("ram:SpecifiedTradeSettlementPaymentMeans/ram:PayeeSpecifiedCreditorFinancialInstitution/ram:BICID", NS)
    assert bic is not None and bic.text == "AGRIFRPPXXX"


def test_cii_maps_order_reference_and_electronic_endpoints():
    inv = Invoice.from_dict(load())
    inv.order_reference = "PO-2026-77"
    inv.seller.endpoint_id = "seller-endpoint"
    inv.seller.endpoint_scheme = "0002"
    inv.buyer.endpoint_id = "buyer-endpoint"
    inv.buyer.endpoint_scheme = "0007"
    root = ET.fromstring(to_cii(inv))
    agr = root.find("rsm:SupplyChainTradeTransaction/ram:ApplicableHeaderTradeAgreement", NS)
    assert agr.find("ram:BuyerOrderReferencedDocument/ram:IssuerAssignedID", NS).text == "PO-2026-77"
    seller_uri = agr.find("ram:SellerTradeParty/ram:URIUniversalCommunication/ram:URIID", NS)
    buyer_uri = agr.find("ram:BuyerTradeParty/ram:URIUniversalCommunication/ram:URIID", NS)
    assert seller_uri.text == "seller-endpoint" and seller_uri.attrib["schemeID"] == "0002"
    assert buyer_uri.text == "buyer-endpoint" and buyer_uri.attrib["schemeID"] == "0007"
