"""Standards-based XML validation for UBL and CII invoices.

The engine intentionally does not bundle third-party standards artefacts. Supply
official, pinned artefacts locally (for example CEN 1.3.17 and Peppol 2026-Q4).
"""
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional
import xml.etree.ElementTree as ET


@dataclass
class Finding:
    rule_id: str
    message: str
    severity: str = "ERROR"
    location: Optional[str] = None

    def __str__(self) -> str:
        prefix = self.rule_id or "XML"
        return f"{prefix}: {self.message}"


@dataclass
class ValidationReport:
    valid: bool
    findings: List[Finding]
    stages: List[str]
    complete: bool = True

    @property
    def errors(self) -> List[Finding]:
        return [f for f in self.findings if f.severity.upper() == "ERROR"]

    @property
    def warnings(self) -> List[Finding]:
        return [f for f in self.findings if f.severity.upper() == "WARNING"]

    def text(self) -> str:
        lines = ["VALID" if self.valid else "INVALID"]
        lines.extend(str(f) for f in self.findings)
        return "\n".join(lines)


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _parse_xml(xml: bytes):
    try:
        return ET.fromstring(xml), None
    except ET.ParseError as exc:
        return None, Finding("XML-PARSE", str(exc))


def _svrl_findings(svrl: bytes) -> List[Finding]:
    root = ET.fromstring(svrl)
    out: List[Finding] = []
    for elem in root.iter():
        if _local_name(elem.tag) != "failed-assert":
            continue
        rule_id = elem.attrib.get("id", "")
        flag = elem.attrib.get("flag", "fatal").lower()
        text = ""
        for child in elem:
            if _local_name(child.tag) == "text":
                text = "".join(child.itertext()).strip()
                break
        severity = "WARNING" if flag in {"warning", "warn"} else "ERROR"
        out.append(Finding(rule_id, text or "Schematron assertion failed", severity,
                           elem.attrib.get("location")))
    return out


def _saxon_transform(xml: bytes, xslt_path: str) -> bytes:
    try:
        from saxonche import PySaxonProcessor
    except ImportError as exc:
        raise RuntimeError(
            "Schematron validation requires saxonche. Install with: "
            "pip install 'tassili[validation]'"
        ) from exc
    with PySaxonProcessor(license=False) as proc:
        xslt = proc.new_xslt30_processor()
        executable = xslt.compile_stylesheet(stylesheet_file=str(xslt_path))
        node = proc.parse_xml(xml_text=xml.decode("utf-8"))
        return executable.transform_to_string(xdm_node=node).encode("utf-8")


def _xsd_validate(xml: bytes, xsd_path: str) -> Optional[Finding]:
    try:
        from lxml import etree
    except ImportError as exc:
        raise RuntimeError(
            "XSD validation requires lxml. Install with: "
            "pip install 'tassili[validation]'"
        ) from exc
    parser = etree.XMLParser(resolve_entities=False, no_network=True)
    document = etree.fromstring(xml, parser)
    schema_doc = etree.parse(str(xsd_path), parser)
    schema = etree.XMLSchema(schema_doc)
    if schema.validate(document):
        return None
    error = schema.error_log.last_error
    message = error.message if error is not None else "XML Schema validation failed"
    location = f"line {error.line}, column {error.column}" if error is not None else None
    return Finding("XML-XSD", message, "ERROR", location)


def _validate_xml_document(
    xml: bytes,
    *,
    expected_roots: set,
    xsd: Optional[str],
    cen_xslt: Optional[str],
    peppol_xslt: Optional[str],
    syntax_stage: str,
    semantic_stage: str = "EN16931",
    network_stage: str = "PEPPOL",
) -> ValidationReport:
    findings: List[Finding] = []
    stages: List[str] = []
    root, parse_error = _parse_xml(xml)
    if parse_error:
        return ValidationReport(False, [parse_error], ["XML"], complete=False)
    root_name = _local_name(root.tag)
    if root_name not in expected_roots:
        return ValidationReport(
            False,
            [Finding("XML-ROOT", f"Unsupported XML root: {root_name}")],
            ["XML"],
            complete=False,
        )
    stages.append("XML")
    complete = True

    if xsd:
        if not Path(xsd).is_file():
            findings.append(Finding(
                f"{syntax_stage}-ARTEFACT",
                f"XSD artefact not found: {xsd}",
                "ERROR",
            ))
            return ValidationReport(False, findings, stages, complete=False)
        finding = _xsd_validate(xml, xsd)
        stages.append(syntax_stage)
        if finding:
            findings.append(finding)
            return ValidationReport(False, findings, stages)
    else:
        complete = False
        findings.append(Finding(f"{syntax_stage}-NOT-RUN", "XSD artefact not supplied", "WARNING"))

    if cen_xslt:
        if not Path(cen_xslt).is_file():
            findings.append(Finding(
                f"{semantic_stage}-ARTEFACT",
                f"EN 16931 Schematron artefact not found: {cen_xslt}",
                "ERROR",
            ))
            return ValidationReport(False, findings, stages, complete=False)
        findings.extend(_svrl_findings(_saxon_transform(xml, cen_xslt)))
        stages.append(semantic_stage)
        if any(f.severity == "ERROR" for f in findings):
            return ValidationReport(False, findings, stages, complete=complete)
    else:
        complete = False
        findings.append(Finding(f"{semantic_stage}-NOT-RUN", "EN 16931 Schematron artefact not supplied", "WARNING"))

    if peppol_xslt:
        if not Path(peppol_xslt).is_file():
            findings.append(Finding(
                f"{network_stage}-ARTEFACT",
                f"Peppol Schematron artefact not found: {peppol_xslt}",
                "ERROR",
            ))
            return ValidationReport(False, findings, stages, complete=False)
        findings.extend(_svrl_findings(_saxon_transform(xml, peppol_xslt)))
        stages.append(network_stage)
    else:
        complete = False
        findings.append(Finding(f"{network_stage}-NOT-RUN", "Peppol Schematron artefact not supplied", "WARNING"))

    valid = complete and not any(f.severity == "ERROR" for f in findings)
    return ValidationReport(valid, findings, stages, complete=complete)


def validate_ubl(xml: bytes, *, xsd=None, cen_xslt=None, peppol_xslt=None) -> ValidationReport:
    """Validate a UBL 2.1 Invoice or CreditNote."""
    return _validate_xml_document(
        xml,
        expected_roots={"Invoice", "CreditNote"},
        xsd=xsd,
        cen_xslt=cen_xslt,
        peppol_xslt=peppol_xslt,
        syntax_stage="UBL-XSD",
    )


def validate_cii(xml: bytes, *, xsd=None, cen_xslt=None, peppol_xslt=None) -> ValidationReport:
    """Validate a UN/CEFACT CII CrossIndustryInvoice document."""
    return _validate_xml_document(
        xml,
        expected_roots={"CrossIndustryInvoice"},
        xsd=xsd,
        cen_xslt=cen_xslt,
        peppol_xslt=peppol_xslt,
        syntax_stage="CII-XSD",
    )


def validate_xml(xml: bytes, *, xsd=None, cen_xslt=None, peppol_xslt=None) -> ValidationReport:
    """Auto-detect UBL Invoice/CreditNote versus CII."""
    root, parse_error = _parse_xml(xml)
    if parse_error:
        return ValidationReport(False, [parse_error], ["XML"], complete=False)
    root_name = _local_name(root.tag)
    if root_name in {"Invoice", "CreditNote"}:
        return validate_ubl(xml, xsd=xsd, cen_xslt=cen_xslt, peppol_xslt=peppol_xslt)
    if root_name == "CrossIndustryInvoice":
        return validate_cii(xml, xsd=xsd, cen_xslt=cen_xslt, peppol_xslt=peppol_xslt)
    return ValidationReport(False, [Finding("XML-ROOT", f"Unsupported XML root: {root_name}")], ["XML"], complete=False)


def validate_file(path: str, **artefacts) -> ValidationReport:
    """Validate a UBL or CII XML file from disk."""
    return validate_xml(Path(path).read_bytes(), **artefacts)
