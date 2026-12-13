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


def test_facturx_inspection_requires_embedded_file_association():
    from tassili.facturx import inspect_facturx
    from tassili.pdf import render_pdf
    import pikepdf
    import io

    pdf_bytes = render_pdf(invoice())
    pdf = pikepdf.open(io.BytesIO(pdf_bytes))
    spec = pikepdf.AttachedFileSpec(pdf, to_cii(invoice()), mime_type="text/xml")
    pdf.attachments["factur-x.xml"] = spec
    out = io.BytesIO()
    pdf.save(out)
    inspection = inspect_facturx(out.getvalue())
    assert inspection.embedded_xml is False
    assert inspection.attachment_relationship is None


def test_facturx_inspection_rejects_unrelated_data_attachment():
    from tassili.facturx import inspect_facturx
    from tassili.pdf import render_pdf
    import io
    import pikepdf

    pdf = pikepdf.open(io.BytesIO(render_pdf(invoice())))
    spec = pikepdf.AttachedFileSpec(pdf, to_cii(invoice()), mime_type="text/xml")
    pdf.attachments["factur-x.xml"] = spec
    unrelated = pikepdf.AttachedFileSpec(pdf, b"other", mime_type="text/plain")
    pdf.attachments["other.txt"] = unrelated
    pdf.Root.AF = pikepdf.Array([unrelated.obj])
    out = io.BytesIO()
    pdf.save(out)
    inspection = inspect_facturx(out.getvalue())
    assert inspection.embedded_xml is False
    assert inspection.attachment_relationship is None
