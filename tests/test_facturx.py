import pytest

pytest.importorskip("pikepdf")
pytest.importorskip("reportlab")

from tassili import Invoice, to_cii
from tassili.facturx import validate_facturx
from tassili.pdf import make_facturx


def invoice():
    return Invoice.from_dict(
        {
            "number": "FX-1",
            "issue_date": "2026-12-03",
            "seller": {
                "name": "Seller",
                "siren": "123456789",
                "vat_id": "FR32123456789",
                "address": "1 Rue A",
                "postcode": "75001",
                "city": "Paris",
                "country": "FR",
            },
            "buyer": {
                "name": "Buyer",
                "vat_id": "FR00149876543",
                "address": "2 Rue B",
                "postcode": "69001",
                "city": "Lyon",
                "country": "FR",
            },
            "lines": [{"description": "Service", "quantity": 1, "unit_price": 100, "vat_rate": 20}],
            "profile": "fr",
        }
    )


def test_facturx_en16931_requires_semantic_artefact():
    pdf = make_facturx(invoice(), to_cii(invoice()))
    report = validate_facturx(pdf, cii_xsd="missing.xsd")
    assert report.valid is False
    assert "FACTURX-CII-SEMANTIC-NOT-RUN" in {f.rule_id for f in report.errors}


def test_facturx_without_artefacts_is_incomplete():
    pdf = make_facturx(invoice(), to_cii(invoice()))
    report = validate_facturx(pdf)
    assert report.valid is False
    assert report.complete is False
    assert "FACTURX-CII-SEMANTIC-NOT-RUN" in {f.rule_id for f in report.errors}
