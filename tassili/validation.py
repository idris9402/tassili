"""Standards-based XML validation for UBL invoices and credit notes.

The engine intentionally does not bundle third-party standards artefacts. Supply
official, pinned artefacts locally (for example CEN 1.3.17 and Peppol 2026-Q4).
Validation order is XSD -> EN 16931 -> Peppol.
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
        for finding in self.findings:
            lines.append(str(finding))
        return "\n".join(lines)


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _parse_xml(xml: bytes):
    try:
        return ET.fromstring(xml)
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
        result = executable.transform_to_string(xdm_node=node)
        return result.encode("utf-8")


def _xsd_validate(xml: bytes, xsd_path: str) -> Optional[Finding]:
    try:
        from lxml import etree
    except ImportError as exc:
        raise RuntimeError(
            "UBL XSD validation requires lxml. Install with: "
            "pip install 'tassili[validation]'"
        ) from exc

    parser = etree.XMLParser(resolve_entities=False, no_network=True)
    document = etree.fromstring(xml, parser)
    schema_doc = etree.parse(str(xsd_path), parser)
    schema = etree.XMLSchema(schema_doc)
    if schema.validate(document):
        return None
    error = schema.error_log.last_error
    message = error.message if error is not None else "UBL XML Schema validation failed"
    location = None
    if error is not None:
        location = f"line {error.line}, column {error.column}"
    return Finding("UBL-XSD", message, "ERROR", location)


def validate_ubl(
    xml: bytes,
    *,
    xsd: Optional[str] = None,
    cen_xslt: Optional[str] = None,
    peppol_xslt: Optional[str] = None,
) -> ValidationReport:
    """Validate a UBL document using supplied official validation artefacts.

    A report is VALID only when all three stages have run and no fatal finding
    exists. Missing artefacts cannot accidentally be reported as conformant.
    """
    findings: List[Finding] = []
    stages: List[str] = []

    root, parse_error = _parse_xml(xml)
    if parse_error:
        return ValidationReport(False, [parse_error], ["XML"], complete=False)

    root_name = _local_name(root.tag)
    if root_name not in {"Invoice", "CreditNote"}:
        return ValidationReport(
            False,
            [Finding("UBL-ROOT", f"Unsupported UBL root: {root_name}")],
            ["XML"],
            complete=False,
        )
    stages.append("XML")

    complete = True

    if xsd:
        finding = _xsd_validate(xml, xsd)
        stages.append("UBL-XSD")
        if finding:
            findings.append(finding)
            return ValidationReport(False, findings, stages)
    else:
        complete = False
        findings.append(Finding("UBL-XSD-NOT-RUN", "UBL XSD artefact not supplied", "WARNING"))

    if cen_xslt:
        svrl = _saxon_transform(xml, cen_xslt)
        findings.extend(_svrl_findings(svrl))
        stages.append("EN16931")
        if any(f.severity == "ERROR" for f in findings):
            return ValidationReport(False, findings, stages, complete=complete)
    else:
        complete = False
        findings.append(Finding("EN16931-NOT-RUN", "EN 16931 Schematron artefact not supplied", "WARNING"))

    if peppol_xslt:
        svrl = _saxon_transform(xml, peppol_xslt)
        findings.extend(_svrl_findings(svrl))
        stages.append("PEPPOL")
    else:
        complete = False
        findings.append(Finding("PEPPOL-NOT-RUN", "Peppol Schematron artefact not supplied", "WARNING"))

    valid = complete and not any(f.severity == "ERROR" for f in findings)
    return ValidationReport(valid, findings, stages, complete=complete)


def validate_file(path: str, **artefacts) -> ValidationReport:
    """Validate a UBL XML file from disk."""
    return validate_ubl(Path(path).read_bytes(), **artefacts)
