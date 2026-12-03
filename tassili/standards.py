"""Pinned external standards used by Tassili's conformance workflows.

These values are metadata, not bundled artefacts. CI downloads the official
releases and compiles the required Schematron stylesheets.
"""

EN16931_VERSION = "1.3.17"
PEPPOL_BIS_BILLING_VERSION = "3.1.0"
PEPPOL_RELEASE = "2026-Q4"

EN16931_REPOSITORY = "ConnectingEurope/eInvoicing-EN16931"
PEPPOL_REPOSITORY = "OpenPEPPOL/peppol-bis-invoice-3"
PEPPOL_STF_REPOSITORY = "OpenPEPPOL/Schematron"

SUPPORTED_SYNTAXES = ("UBL-2.1", "CII-16b")
SUPPORTED_DOCUMENTS = ("Invoice", "CreditNote")

VALIDATION_STAGES = ("XML", "SYNTAX-XSD", "EN16931", "PEPPOL")

__all__ = [
    "EN16931_VERSION",
    "PEPPOL_BIS_BILLING_VERSION",
    "PEPPOL_RELEASE",
    "EN16931_REPOSITORY",
    "PEPPOL_REPOSITORY",
    "PEPPOL_STF_REPOSITORY",
    "SUPPORTED_SYNTAXES",
    "SUPPORTED_DOCUMENTS",
    "VALIDATION_STAGES",
]
