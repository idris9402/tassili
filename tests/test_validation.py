from tassili.validation import validate_ubl, validate_cii, validate_xml, _svrl_findings


UBL = b'''<?xml version="1.0" encoding="UTF-8"?>
<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2">
  <ID>INV-1</ID>
</Invoice>'''

CII = b'''<?xml version="1.0" encoding="UTF-8"?>
<rsm:CrossIndustryInvoice
 xmlns:rsm="urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100">
  <rsm:ExchangedDocument/>
</rsm:CrossIndustryInvoice>'''


def test_missing_official_artefacts_is_not_valid():
    report = validate_ubl(UBL)
    assert report.valid is False
    assert report.complete is False
    assert "PEPPOL-NOT-RUN" in {f.rule_id for f in report.warnings}


def test_invalid_root_is_rejected():
    report = validate_ubl(b"<Foo/>")
    assert report.valid is False
    assert report.findings[0].rule_id == "XML-ROOT"


def test_cii_missing_artefacts_is_not_valid():
    report = validate_cii(CII)
    assert report.valid is False
    assert report.complete is False
    assert "CII-XSD-NOT-RUN" in {f.rule_id for f in report.warnings}


def test_validate_xml_auto_detects_cii():
    report = validate_xml(CII)
    assert report.complete is False
    assert report.stages == ["XML"]


def test_svrl_failed_assert_is_structured():
    svrl = b'''<schematron-output xmlns="http://purl.oclc.org/dsdl/svrl">
      <failed-assert id="PEPPOL-EN16931-R003" flag="fatal" location="/Invoice">
        <text>A buyer reference or purchase order reference must be provided.</text>
      </failed-assert>
      <failed-assert id="BR-CO-10" flag="warning">
        <text>Example warning.</text>
      </failed-assert>
    </schematron-output>'''
    findings = _svrl_findings(svrl)
    assert findings[0].rule_id == "PEPPOL-EN16931-R003"
    assert findings[0].severity == "ERROR"
    assert findings[1].severity == "WARNING"
