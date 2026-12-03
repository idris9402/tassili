"""France-specific rules (SIREN, French VAT number, usual VAT rates).

Applied automatically by :func:`tassili.validate.validate` when the seller or
the buyer is established in France. Everything here is optional: the generic
EN 16931 core works without it.
"""
import re
from decimal import Decimal
from typing import List

from .model import Party

VALID_RATES_FR = {Decimal("20"), Decimal("10"), Decimal("5.5"), Decimal("2.1"), Decimal("0")}


def luhn_ok(number: str) -> bool:
    if not number.isdigit():
        return False
    total = 0
    for i, ch in enumerate(reversed(number)):
        d = int(ch)
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def siren_ok(siren: str) -> bool:
    return bool(re.fullmatch(r"\d{9}", siren or "")) and luhn_ok(siren)


def siret_ok(siret: str) -> bool:
    return bool(re.fullmatch(r"\d{14}", siret or "")) and luhn_ok(siret)


def fr_vat_from_siren(siren: str) -> str:
    key = (12 + 3 * (int(siren) % 97)) % 97
    return f"FR{key:02d}{siren}"


def fr_vat_ok(vat: str) -> bool:
    m = re.fullmatch(r"FR(\d{2})(\d{9})", vat or "")
    return bool(m) and fr_vat_from_siren(m.group(2)) == vat


def check_party(p: Party, role: str, errors: List[str], warnings: List[str], lang: str = "fr") -> None:
    """Checks for a party established in France. Messages: French (default) or English."""
    fr = lang == "fr"
    siren = p.siren or (p.legal_id if p.legal_id_scheme == "0002" else None)
    if not siren and p.legal_id_scheme == "0009" and re.fullmatch(r"\d{14}", p.legal_id or ""):
        siren = p.legal_id[:9]  # a SIRET starts with the SIREN
    if not siren:
        errors.append(f"{role} : SIREN obligatoire pour une entreprise française" if fr
                      else f"{role}: SIREN is required for a French business")
    elif not siren_ok(siren):
        errors.append(f"{role} : SIREN invalide ({siren})" if fr else f"{role}: invalid SIREN ({siren})")
    if p.legal_id and p.legal_id_scheme == "0009" and not siret_ok(p.legal_id):
        errors.append(f"{role} : SIRET invalide ({p.legal_id})" if fr else f"{role}: invalid SIRET ({p.legal_id})")
    if p.vat_id and p.vat_id.upper().startswith("FR") and not fr_vat_ok(p.vat_id):
        expected = fr_vat_from_siren(siren) if siren and siren_ok(siren) else "FRxx + SIREN"
        errors.append(f"{role} : numéro de TVA invalide ({p.vat_id}) — attendu {expected}" if fr
                      else f"{role}: invalid VAT number ({p.vat_id}); expected {expected}")
    if not (p.address and p.postcode and p.city):
        errors.append(f"{role} : adresse incomplète (adresse, code postal, ville)" if fr
                      else f"{role}: incomplete address (street, postcode, city)")
