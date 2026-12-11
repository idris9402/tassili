"""French e-invoicing profile helpers.

This module models validation of the French reform-specific invoice data
without claiming that Tassili itself is a French registered platform (PDP).
"""

from dataclasses import dataclass
from typing import List, Optional

from .model import Invoice


OPERATION_CATEGORIES = {"S", "G", "M"}


@dataclass(frozen=True)
class FranceValidationResult:
    valid: bool
    errors: List[str]
    warnings: List[str]


def _clean(value: Optional[str]) -> str:
    return str(value or "").strip()


def validate_siren(value: Optional[str]) -> bool:
    value = _clean(value)
    return len(value) == 9 and value.isdigit()


def validate_french_invoice(invoice: Invoice) -> FranceValidationResult:
    """Validate French reform-specific data on an invoice.

    This checks data completeness/shape only. It does not certify EN 16931,
    Chorus Pro, a PDP connection, or French tax compliance.
    """
    errors: List[str] = []
    warnings: List[str] = []

    if _clean(invoice.buyer.country).upper() == "FR":
        if not validate_siren(invoice.buyer.siren):
            errors.append("buyer.siren must contain exactly 9 digits for a French buyer")

        if invoice.operation_category not in OPERATION_CATEGORIES:
            errors.append(
                "operation_category is required for France and must be S (services), "
                "G (goods), or M (mixed)"
            )

        if invoice.vat_on_debits is None:
            errors.append("vat_on_debits must be explicitly set for France")

        billing = " ".join(
            p for p in (
                invoice.buyer.address,
                invoice.buyer.postcode,
                invoice.buyer.city,
            ) if _clean(p)
        ).strip()
        if invoice.delivery_address and not _clean(invoice.delivery_address):
            errors.append("delivery_address cannot be blank when supplied")
        if not billing:
            warnings.append("buyer billing address is incomplete")

    if invoice.seller.country.upper() == "FR" and invoice.seller.siren:
        if not validate_siren(invoice.seller.siren):
            errors.append("seller.siren must contain exactly 9 digits when supplied")

    if invoice.delivery_address and not _clean(invoice.delivery_address):
        errors.append("delivery_address cannot be blank")

    return FranceValidationResult(valid=not errors, errors=errors, warnings=warnings)
