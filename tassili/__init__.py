"""Tassili — European e-invoicing core (EN 16931 / CII / UBL)."""
from .model import AllowanceCharge, Invoice, Party, Line
from .validate import gln_ok, validate, siren_ok, siret_ok, fr_vat_ok, fr_vat_from_siren
from .cii import to_cii
from .ubl import to_ubl
from .validation import (
    Finding, ValidationReport, validate_file, validate_ubl, validate_cii, validate_xml,
)
from .standards import EN16931_VERSION, PEPPOL_BIS_BILLING_VERSION, PEPPOL_RELEASE, FACTURX_PROFILES
from .facturx import FacturXInspection, inspect_facturx, validate_facturx
from .france import FranceValidationResult, validate_french_invoice, validate_siren
from .e_reporting import (
    B2CAggregate, InternationalTransaction, PaymentAmount, PaymentReport, VatAmount,
    invoice_vat_amounts, validate_b2c_aggregate, validate_international_transaction,
    validate_payment_report,
)
from .e_reporting_xml import (
    to_b2c_xml, to_international_transaction_xml, to_payment_xml,
)
from .e_reporting_flux10_validation import is_valid_flux10_xml, validate_flux10_xml
from .e_reporting_flux10_business_rules import is_valid_flux10_business_rules, validate_flux10_business_rules
from .e_reporting_flux10 import (
    Flux10Document, Flux10Invoice, Flux10Party, Flux10Period, Flux10Payment,
    Flux10InvoicePayment, Flux10PaymentSubtotal, Flux10RateTotal, Flux10Report,
    Flux10TransactionTotals, is_flux10_xml, to_flux10_xml,
)
from .peppol import (
    DeliveryResult, DryRunPeppolTransport, HttpPeppolTransport,
    PeppolParticipant, PeppolRoute, PeppolEndpoint, PeppolSmpClient,
    PeppolSmpLookupError, make_participant, lookup_smp_base_url,
    build_smp_service_url, parse_smp_service_metadata, endpoint_is_active, sign_as4_soap_envelope, sign_as4_soap_with_attachment, encrypt_as4_attachment, build_native_as4_mime, parse_as4_receipt, extract_ap_certificate_id, require_business_level_signature, validate_x509_material, validate_peppol_certificate, PeppolSecurityMaterial,
)

__all__ = [
    "Invoice", "Party", "Line", "AllowanceCharge", "validate", "to_cii", "to_ubl",
    "siren_ok", "siret_ok", "gln_ok", "fr_vat_ok", "fr_vat_from_siren",
    "Finding", "ValidationReport", "validate_file",
    "validate_ubl", "validate_cii", "validate_xml",
    "EN16931_VERSION", "PEPPOL_BIS_BILLING_VERSION", "PEPPOL_RELEASE", "FACTURX_PROFILES",
    "FacturXInspection", "inspect_facturx", "validate_facturx", "FranceValidationResult", "validate_french_invoice", "validate_siren",
    "B2CAggregate", "InternationalTransaction", "PaymentAmount", "PaymentReport", "VatAmount",
    "invoice_vat_amounts", "validate_b2c_aggregate", "validate_international_transaction",
    "validate_payment_report", "to_b2c_xml", "to_international_transaction_xml", "to_payment_xml",
    "Flux10Document", "Flux10Invoice", "Flux10Party", "Flux10Period", "Flux10Payment",
    "Flux10InvoicePayment", "Flux10PaymentSubtotal", "Flux10RateTotal", "Flux10Report",
    "Flux10TransactionTotals", "is_flux10_xml", "to_flux10_xml", "validate_flux10_xml", "is_valid_flux10_xml", "validate_flux10_business_rules", "is_valid_flux10_business_rules",
    "DeliveryResult", "DryRunPeppolTransport", "HttpPeppolTransport", "PeppolParticipant", "PeppolRoute", "PeppolEndpoint",
    "PeppolSmpClient", "PeppolSmpLookupError", "make_participant", "sign_as4_soap_with_attachment", "encrypt_as4_attachment", "build_native_as4_mime", "parse_as4_receipt", "extract_ap_certificate_id", "require_business_level_signature",
    "lookup_smp_base_url", "build_smp_service_url", "parse_smp_service_metadata", "endpoint_is_active", "sign_as4_soap_envelope", "validate_x509_material", "validate_peppol_certificate", "PeppolSecurityMaterial",
]
__version__ = "0.1.1"

from .peppol import PeppolSecurityMaterial, validate_x509_material, sign_as4_soap_envelope
