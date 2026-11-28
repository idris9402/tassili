"""Business-rule checks before an invoice is sent.

Messages are in French because the target users are French SMEs.
"""
import re
from decimal import Decimal
from typing import List

from .model import Invoice, Party

VALID_RATES_FR = {Decimal("20"), Decimal("10"), Decimal("5.5"), Decimal("2.1"), Decimal("0")}
VALID_CATEGORIES = {"S", "Z", "E", "AE", "K", "G", "O"}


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


def fr_vat_from_siren(siren: str) -> str:
    key = (12 + 3 * (int(siren) % 97)) % 97
    return f"FR{key:02d}{siren}"


def fr_vat_ok(vat: str) -> bool:
    m = re.fullmatch(r"FR(\d{2})(\d{9})", vat or "")
    return bool(m) and fr_vat_from_siren(m.group(2)) == vat


def _party(p: Party, role: str, errors: List[str], warnings: List[str], vat_required: bool):
    if not p.name.strip():
        errors.append(f"{role} : raison sociale manquante")
    if p.country == "FR":
        if not p.siren:
            errors.append(f"{role} : SIREN obligatoire pour une entreprise française")
        elif not siren_ok(p.siren):
            errors.append(f"{role} : SIREN invalide ({p.siren})")
        if p.vat_id and not fr_vat_ok(p.vat_id):
            errors.append(f"{role} : numéro de TVA invalide ({p.vat_id}) — attendu {fr_vat_from_siren(p.siren) if p.siren and siren_ok(p.siren) else 'FRxx + SIREN'}")
    if vat_required and not p.vat_id:
        errors.append(f"{role} : numéro de TVA intracommunautaire manquant")
    if not (p.address and p.postcode and p.city):
        errors.append(f"{role} : adresse incomplète (adresse, code postal, ville)")
    if not p.email:
        warnings.append(f"{role} : adresse électronique conseillée pour l'acheminement")


def validate(inv: Invoice) -> dict:
    errors: List[str] = []
    warnings: List[str] = []

    if not inv.number.strip():
        errors.append("Numéro de facture manquant (BT-1)")
    if inv.type_code not in {"380", "381", "384", "389"}:
        errors.append(f"Type de document inconnu : {inv.type_code}")
    if inv.due_date and inv.due_date < inv.issue_date:
        errors.append("La date d'échéance est antérieure à la date d'émission")
    if not inv.due_date:
        warnings.append("Date d'échéance absente (mentions obligatoires de paiement)")

    has_vat = any(l.vat_category == "S" for l in inv.lines)
    _party(inv.seller, "Vendeur", errors, warnings, vat_required=has_vat)
    _party(inv.buyer, "Acheteur", errors, warnings,
           vat_required=any(l.vat_category == "AE" for l in inv.lines))

    if not inv.lines:
        errors.append("La facture doit contenir au moins une ligne")
    for i, l in enumerate(inv.lines, 1):
        if not l.description.strip():
            errors.append(f"Ligne {i} : désignation manquante")
        if l.quantity == 0:
            errors.append(f"Ligne {i} : quantité nulle")
        if l.vat_category not in VALID_CATEGORIES:
            errors.append(f"Ligne {i} : catégorie de TVA inconnue ({l.vat_category})")
        if l.vat_category == "S" and l.vat_rate == 0:
            errors.append(f"Ligne {i} : catégorie S avec un taux de 0 %")
        if l.vat_category != "S" and l.vat_rate != 0:
            errors.append(f"Ligne {i} : catégorie {l.vat_category} exige un taux de 0 %")
        if inv.seller.country == "FR" and l.vat_rate not in VALID_RATES_FR:
            warnings.append(f"Ligne {i} : taux {l.vat_rate} % inhabituel en France")
        if l.vat_category in {"E", "AE", "K", "G"} and not inv.note:
            warnings.append(f"Ligne {i} : ajoutez la mention d'exonération dans la note")

    if inv.payment_iban and not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{10,30}", inv.payment_iban.replace(" ", "")):
        errors.append("IBAN mal formé")

    return {"ok": not errors, "errors": errors, "warnings": warnings}
