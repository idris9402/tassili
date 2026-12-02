"""Business-rule checks taken from EN 16931-1 (BR-xx) plus a few French
checks (SIREN, French VAT number).

This is a fast pre-flight check, not a replacement for the official
EN 16931 Schematron. Rule ids match the standard so errors can be
looked up.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .model import EXEMPT_CATEGORIES, VAT_CATEGORIES, Invoice

ISO_CURRENCY = re.compile(r"^[A-Z]{3}$")
ISO_COUNTRY = re.compile(r"^[A-Z]{2}$")
IBAN = re.compile(r"^[A-Z]{2}\d{2}[A-Z0-9]{11,30}$")
TYPE_CODES = {"380", "381", "384", "389", "751"}


@dataclass
class Issue:
    rule: str
    message: str
    level: str = "error"  # "error" or "warning"

    def __str__(self) -> str:
        return f"[{self.level.upper()}] {self.rule}: {self.message}"


def _luhn_ok(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        n = int(ch)
        if i % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


def siren_ok(siren: str) -> bool:
    s = siren.replace(" ", "")
    return bool(re.fullmatch(r"\d{9}", s)) and _luhn_ok(s)


def fr_vat_ok(vat: str) -> bool:
    """FR + 2-char key + SIREN; numeric key = (12 + 3 * (SIREN % 97)) % 97."""
    v = vat.replace(" ", "").upper()
    m = re.fullmatch(r"FR([0-9A-Z]{2})(\d{9})", v)
    if not m:
        return False
    key, siren = m.groups()
    if key.isdigit():
        return int(key) == (12 + 3 * (int(siren) % 97)) % 97
    return True  # alphanumeric keys (new-style) are not checked here


def iban_ok(iban: str) -> bool:
    s = iban.replace(" ", "").upper()
    if not IBAN.match(s):
        return False
    rearranged = s[4:] + s[:4]
    num = "".join(str(int(c, 36)) for c in rearranged)
    return int(num) % 97 == 1


def validate(inv: Invoice) -> list[Issue]:
    issues: list[Issue] = []
    err = lambda r, m: issues.append(Issue(r, m))  # noqa: E731
    warn = lambda r, m: issues.append(Issue(r, m, "warning"))  # noqa: E731

    # --- mandatory document fields ---------------------------------------
    if not inv.number:
        err("BR-02", "Invoice number (BT-1) is required.")
    if not inv.issue_date:
        err("BR-03", "Issue date (BT-2) is required.")
    if inv.type_code not in TYPE_CODES:
        err("BR-04", f"Invoice type code (BT-3) '{inv.type_code}' is not supported.")
    if not ISO_CURRENCY.match(inv.currency or ""):
        err("BR-05", "Currency (BT-5) must be an ISO 4217 code, e.g. EUR.")

    # --- parties -----------------------------------------------------------
    if not inv.seller.name:
        err("BR-06", "Seller name (BT-27) is required.")
    if not inv.buyer.name:
        err("BR-07", "Buyer name (BT-44) is required.")
    if not ISO_COUNTRY.match(inv.seller.address.country or ""):
        err("BR-09", "Seller country (BT-40) must be an ISO 3166-1 alpha-2 code.")
    if not ISO_COUNTRY.match(inv.buyer.address.country or ""):
        err("BR-11", "Buyer country (BT-55) must be an ISO 3166-1 alpha-2 code.")

    # --- lines -------------------------------------------------------------
    if not inv.lines:
        err("BR-16", "An invoice must contain at least one line (BG-25).")
    categories = set()
    for i, line in enumerate(inv.lines, start=1):
        if not line.name:
            err("BR-25", f"Line {i}: item name (BT-153) is required.")
        if line.unit_price < 0:
            err("BR-27", f"Line {i}: net price (BT-146) must not be negative.")
        if line.vat_category not in VAT_CATEGORIES:
            err("BR-CO-04", f"Line {i}: unknown VAT category '{line.vat_category}'.")
        if line.vat_category == "S" and line.vat_rate <= 0:
            err("BR-S-05", f"Line {i}: standard-rated line needs a VAT rate > 0.")
        if line.vat_category in ("Z", "E", "AE", "K", "G") and line.vat_rate != 0:
            err(f"BR-{line.vat_category}-05", f"Line {i}: VAT rate must be 0 for category {line.vat_category}.")
        categories.add(line.vat_category)

    # --- VAT ---------------------------------------------------------------
    seller_has_vat = bool(inv.seller.vat_id)
    if "S" in categories and not seller_has_vat:
        err("BR-S-02", "Seller VAT identifier (BT-31) is required when lines are standard-rated.")
    if categories & EXEMPT_CATEGORIES and not inv.exemption_reason:
        cat = sorted(categories & EXEMPT_CATEGORIES)[0]
        err(f"BR-{cat}-10", f"An exemption reason (BT-120) is required for category {cat}.")
    if "AE" in categories and not inv.buyer.vat_id:
        err("BR-AE-02", "Buyer VAT identifier (BT-48) is required for reverse charge.")
    if "K" in categories and not inv.buyer.vat_id:
        err("BR-IC-02", "Buyer VAT identifier (BT-48) is required for intra-community supply.")

    # --- totals consistency (always true for generated totals; kept as guard)
    if inv.grand_total != inv.tax_basis_total + inv.tax_total:
        err("BR-CO-15", "Grand total must equal tax basis total + VAT total.")

    # --- payment -----------------------------------------------------------
    if inv.due_payable > 0 and not inv.due_date and not inv.payment_terms:
        err("BR-CO-25", "When an amount is due, a due date (BT-9) or payment terms (BT-20) is required.")
    if inv.iban and not iban_ok(inv.iban):
        err("IBAN", f"IBAN '{inv.iban}' has an invalid checksum or format.")

    # --- France-specific checks (warnings) --------------------------------
    for role, party in (("Seller", inv.seller), ("Buyer", inv.buyer)):
        if party.address.country == "FR":
            if not party.siren:
                warn("FR-SIREN", f"{role} is in France but has no SIREN (BT-30/BT-47); required under the 2026 reform.")
            elif not siren_ok(party.siren):
                err("FR-SIREN", f"{role} SIREN '{party.siren}' is invalid (must be 9 digits, Luhn check).")
            if party.vat_id and party.vat_id.upper().startswith("FR") and not fr_vat_ok(party.vat_id):
                err("FR-VAT", f"{role} French VAT number '{party.vat_id}' does not match its SIREN key.")

    return issues
