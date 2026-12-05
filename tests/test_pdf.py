import json
import os

import pytest

pytest.importorskip("pikepdf")
pytest.importorskip("reportlab")

import pikepdf  # noqa: E402

from tassili import Invoice, to_cii  # noqa: E402
from tassili.cli import main  # noqa: E402
from tassili.pdf import extract_xml, make_facturx  # noqa: E402

EX = os.path.join(os.path.dirname(__file__), "..", "examples")


def inv():
    with open(os.path.join(EX, "facture.json"), encoding="utf-8") as fh:
        return Invoice.from_dict(json.load(fh))


def test_facturx_roundtrip():
    i = inv()
    xml = to_cii(i)
    pdf = make_facturx(i, xml)
    assert pdf.startswith(b"%PDF")
    assert extract_xml(pdf) == xml


def test_pdf_a3_basics():
    import io
    pdf = pikepdf.open(io.BytesIO(make_facturx(inv())))
    assert "factur-x.xml" in pdf.attachments
    assert pdf.Root.AF[0].AFRelationship == "/Data"
    assert pdf.Root.OutputIntents
    assert b"pdfaid:part>3<" in pdf.Root.Metadata.read_bytes()
    # PDF/A: every font must be embedded
    for page in pdf.pages:
        for font in page.Resources.Font.values():
            desc = font.get("/FontDescriptor")
            assert desc is not None and any(k in desc for k in ("/FontFile", "/FontFile2", "/FontFile3"))


def test_cli_convert_pdf_and_extract(tmp_path, capsys):
    assert main(["convert", os.path.join(EX, "facture.json"), "-o", str(tmp_path), "--pdf"]) == 0
    pdf = tmp_path / "F-2026-0042.pdf"
    assert pdf.exists()
    capsys.readouterr()
    assert main(["extract", str(pdf)]) == 0
