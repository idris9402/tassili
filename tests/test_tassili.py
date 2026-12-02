import json
from decimal import Decimal
from pathlib import Path

import pytest
from lxml import etree

from tassili import Invoice, build_xml, read_summary, validate
from tassili.cli import main
from tassili.pdf import extract_xml, make_facturx
from tassili.validate import fr_vat_ok, iban_ok, siren_ok

EXAMPLE = Path(__file__).parent.parent / "examples" / "invoice.json"


@pytest.fixture
def data():
    return json.loads(EXAMPLE.read_text(encoding="utf-8"))


@pytest.fixture
def inv(data):
    return Invoice.from_dict(data)


def test_totals(inv):
    # 3*450 + 120 = 1470 @20% -> 294 ; 2*35.50 = 71 @5.5% -> 3.905 -> 3.91
    assert inv.line_total == Decimal("1541.00")
    assert inv.tax_total == Decimal("297.91")
    assert inv.grand_total == Decimal("1838.91")
    rates = {(v.category, v.rate): v.tax for v in inv.vat_breakdown()}
    assert rates[("S", Decimal("20"))] == Decimal("294.00")
    assert rates[("S", Decimal("5.5"))] == Decimal("3.91")


def test_example_is_valid(inv):
    assert [i for i in validate(inv) if i.level == "error"] == []


def test_xml_structure(inv):
    xml = build_xml(inv)
    root = etree.fromstring(xml)
    assert root.tag.endswith("CrossIndustryInvoice")
    s = read_summary(xml)
    assert s["profile"] == "urn:cen.eu:en16931:2017"
    assert s["number"] == "FA-2026-0042"
    assert s["grand_total"] == "1838.91"
    assert s["lines"] == 3


def test_missing_fields_are_reported(data):
    data["number"] = ""
    data["seller"]["vat_id"] = None
    data["lines"] = []
    rules = {i.rule for i in validate(Invoice.from_dict(data))}
    assert {"BR-02", "BR-16"} <= rules


def test_standard_rate_needs_seller_vat(data):
    data["seller"]["vat_id"] = None
    rules = {i.rule for i in validate(Invoice.from_dict(data))}
    assert "BR-S-02" in rules


def test_exempt_needs_reason(data):
    data["lines"] = [{"name": "Formation", "quantity": 1, "unit_price": 500, "vat_category": "E", "vat_rate": 0}]
    rules = {i.rule for i in validate(Invoice.from_dict(data))}
    assert "BR-E-10" in rules
    data["exemption_reason"] = "Exonération de TVA, article 261-4-4° du CGI"
    inv = Invoice.from_dict(data)
    assert not [i for i in validate(inv) if i.level == "error"]
    assert b"ExemptionReason" in build_xml(inv)
    assert inv.tax_total == Decimal("0.00")


def test_french_identifiers():
    assert siren_ok("123456782")
    assert not siren_ok("123456789")
    assert fr_vat_ok("FR11123456782")
    assert not fr_vat_ok("FR12123456782")
    assert iban_ok("FR76 3000 6000 0112 3456 7890 189")
    assert not iban_ok("FR76 3000 6000 0112 3456 7890 188")


def test_facturx_roundtrip(inv):
    xml = build_xml(inv)
    pdf = make_facturx(inv, xml)
    assert pdf.startswith(b"%PDF")
    assert extract_xml(pdf) == xml


def test_cli(tmp_path, capsys):
    out = tmp_path / "f.pdf"
    assert main(["create", str(EXAMPLE), "-o", str(out)]) == 0
    assert out.exists()
    assert main(["extract", str(out)]) == 0
    assert "FA-2026-0042" in capsys.readouterr().out
    assert main(["validate", str(EXAMPLE)]) == 0
