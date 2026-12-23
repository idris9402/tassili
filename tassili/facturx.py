"""Factur-X inspection and validation helpers.

The validator checks the package-level invariants that Tassili can verify locally:
embedded XML presence, Factur-X XMP metadata, CII well-formedness, and optional
official CII validation artefacts. PDF/A-3 conformance itself remains an external
validator responsibility (for example veraPDF).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from .validation import Finding, ValidationReport, validate_cii

# pdf.py needs the optional "pdf" extra, so it is only imported when a PDF is read.
FACTURX_FILENAME = "factur-x.xml"
FACTURX_PROFILES = {"MINIMUM", "BASIC WL", "BASIC", "EN 16931", "EXTENDED"}


@dataclass
class FacturXInspection:
    embedded_xml: bool
    filename: Optional[str]
    profile: Optional[str]
    pdfa_part: Optional[str]
    pdfa_conformance: Optional[str]
    attachment_relationship: Optional[str]
    attachment_mime_type: Optional[str]


def inspect_facturx(pdf_bytes: bytes) -> FacturXInspection:
    """Inspect Factur-X attachment and the XMP metadata produced by Tassili."""
    import pikepdf

    pdf = pikepdf.open(__import__("io").BytesIO(pdf_bytes))
    xml_present = FACTURX_FILENAME in pdf.attachments
    filename = FACTURX_FILENAME if xml_present else None

    # Factur-X requires the invoice XML to be associated with the document
    # through an AF entry and an /AFRelationship value of /Data.
    attachment_relationship_ok = False
    attachment_mime_ok = False
    if xml_present:
        try:
            spec = pdf.attachments[FACTURX_FILENAME]
            attachment_mime_ok = str(spec.obj.get("/EF", {}).get("/F", {}).get("/Subtype", "")) in {
                "/text#2Fxml", "/application#2Fxml", "/text/xml", "/application/xml"
            }
            af_entries = list(pdf.Root.get("/AF", []))
            attachment_relationship_ok = any(
                str(entry.get("/AFRelationship", "")) == "/Data"
                for entry in af_entries
                if entry is not None
            )
        except Exception:
            attachment_relationship_ok = False

    xmp = b""
    metadata = pdf.Root.get("/Metadata")
    if metadata is not None:
        try:
            xmp = metadata.read_bytes()
        except Exception:
            xmp = b""

    def tag(name: str) -> Optional[str]:
        m = re.search(rb"<[^>]*" + name.encode() + rb">([^<]+)</", xmp)
        return m.group(1).decode("utf-8", "replace").strip() if m else None

    return FacturXInspection(
        embedded_xml=xml_present and attachment_relationship_ok and attachment_mime_ok,
        filename=filename,
        profile=tag("fx:ConformanceLevel"),
        pdfa_part=tag("pdfaid:part"),
        pdfa_conformance=tag("pdfaid:conformance"),
        attachment_relationship="/Data" if attachment_relationship_ok else None,
        attachment_mime_type="xml" if attachment_mime_ok else None,
    )


def validate_facturx(
    pdf_bytes: bytes,
    *,
    cii_xsd: Optional[str] = None,
    cii_cen_xslt: Optional[str] = None,
) -> ValidationReport:
    """Validate a Factur-X package and, when supplied, its CII against official artefacts."""
    findings: list[Finding] = []
    inspection = inspect_facturx(pdf_bytes)

    if not inspection.embedded_xml:
        findings.append(Finding("FACTURX-XML-MISSING", "Embedded Factur-X XML is missing"))
        return ValidationReport(False, findings, ["FACTURX-PACKAGE"], complete=False)

    if inspection.filename != FACTURX_FILENAME:
        findings.append(Finding("FACTURX-FILENAME", "Expected factur-x.xml attachment"))

    if inspection.pdfa_part != "3" or inspection.pdfa_conformance != "B":
        findings.append(Finding(
            "PDFA-METADATA",
            "Factur-X metadata does not declare PDF/A-3b",
        ))

    if inspection.profile not in FACTURX_PROFILES:
        findings.append(Finding(
            "FACTURX-PROFILE",
            f"Unsupported or missing Factur-X profile: {inspection.profile!r}",
        ))

    semantic_required = inspection.profile in {"EN 16931", "EXTENDED"}

    from .pdf import extract_xml

    xml = extract_xml(pdf_bytes)
    if xml is None:
        findings.append(Finding("FACTURX-XML-MISSING", "Unable to read embedded XML"))
        return ValidationReport(False, findings, ["FACTURX-PACKAGE"], complete=False)

    if not cii_xsd:
        findings.append(Finding(
            "CII-XSD-NOT-RUN",
            "Official CII XSD artefact was not supplied",
            "WARNING",
        ))

    if semantic_required and not cii_cen_xslt:
        findings.append(Finding(
            "FACTURX-CII-SEMANTIC-NOT-RUN",
            f"Factur-X {inspection.profile} profile requires the official EN 16931 CII Schematron artefact",
            "ERROR",
        ))

    if not cii_xsd and not cii_cen_xslt:
        valid = not any(f.severity == "ERROR" for f in findings)
        return ValidationReport(valid, findings, ["FACTURX-PACKAGE", "CII-XML"], complete=False)

    cii_report = validate_cii(xml, xsd=cii_xsd, cen_xslt=cii_cen_xslt)
    findings.extend(cii_report.findings)
    stages = ["FACTURX-PACKAGE", *cii_report.stages]
    valid = not any(f.severity == "ERROR" for f in findings) and cii_report.valid
    return ValidationReport(valid, findings, stages, complete=cii_report.complete)
