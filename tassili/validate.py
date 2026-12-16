"""Business-rule checks for European e-invoicing, with a French profile."""
import re
from decimal import Decimal
from typing import List, Optional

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


def siret_ok(siret: str) -> bool:
    return bool(re.fullmatch(r"\d{14}", siret or "")) and luhn_ok(siret)

def gln_ok(gln: str) -> bool:
    """Validate a 13-digit GS1 GLN using its modulo-10 check digit."""
    if not re.fullmatch(r"\d{13}", gln or ""):
        return False
    digits = [int(ch) for ch in gln[:-1]][::-1]
    weighted = sum(d * (3 if i % 2 == 0 else 1) for i, d in enumerate(digits))
    return (10 - (weighted % 10)) % 10 == int(gln[-1])


def fr_vat_from_siren(siren: str) -> str:
    key = (12 + 3 * (int(siren) % 97)) % 97
    return f"FR{key:02d}{siren}"


def fr_vat_ok(vat: str) -> bool:
    m = re.fullmatch(r"FR(\d{2})(\d{9})", vat or "")
    return bool(m) and fr_vat_from_siren(m.group(2)) == vat


def _party(p: Party, role: str, errors: List[str], warnings: List[str], vat_required: bool, french: bool, peppol: bool):
    if not p.name.strip():
        errors.append(f"{role} : raison sociale manquante")
    if french and p.country.upper() == "FR":
        if not p.siren:
            errors.append(f"{role} : SIREN obligatoire pour une entreprise française")
        elif not siren_ok(p.siren):
            errors.append(f"{role} : SIREN invalide ({p.siren})")
        if p.siret:
            if not siret_ok(p.siret):
                errors.append(f"{role} : SIRET invalide ({p.siret})")
            elif p.siren and p.siret[:9] != p.siren:
                errors.append(f"{role} : le SIRET ne correspond pas au SIREN ({p.siret})")
        if p.vat_id and not fr_vat_ok(p.vat_id):
            expected = fr_vat_from_siren(p.siren) if p.siren and siren_ok(p.siren) else "FRxx + SIREN"
            errors.append(f"{role} : numéro de TVA invalide ({p.vat_id}) — attendu {expected}")
    if vat_required and not p.vat_id:
        errors.append(f"{role} : numéro de TVA intracommunautaire manquant")
    if not (p.address and p.postcode and p.city):
        errors.append(f"{role} : adresse incomplète (adresse, code postal, ville)")
    if peppol:
        if not p.endpoint_id:
            errors.append(f"{role} : EndpointID obligatoire pour Peppol")
        if not p.endpoint_scheme:
            errors.append(f"{role} : schemeID EndpointID obligatoire pour Peppol")
        elif p.endpoint_scheme == "0088" and not gln_ok(p.endpoint_id):
            errors.append(f"{role} : EndpointID GLN invalide pour le schemeID 0088 ({p.endpoint_id})")


def validate(inv: Invoice, profile: Optional[str] = None) -> dict:
    profile = profile or inv.profile or "eu"
    if profile not in {"eu", "fr", "peppol"}:
        raise ValueError("profile must be 'eu', 'fr', or 'peppol'")

    errors: List[str] = []
    warnings: List[str] = []
    french = profile == "fr"
    peppol = profile == "peppol"

    if not inv.number.strip():
        errors.append("Numéro de facture manquant (BT-1)")
    if not inv.issue_date:
        errors.append("Date d'émission manquante (BT-2)")
    if inv.type_code not in {"380", "381", "384", "389"}:
        errors.append(f"Type de document inconnu : {inv.type_code}")
    if not re.fullmatch(r"[A-Z]{3}", inv.currency or ""):
        errors.append("Code devise invalide (BT-5)")
    if inv.due_date and inv.due_date < inv.issue_date:
        errors.append("La date d'échéance est antérieure à la date d'émission")
    if not inv.lines:
        errors.append("La facture doit contenir au moins une ligne")

    has_vat = any(l.vat_category == "S" for l in inv.lines)
    _party(inv.seller, "Vendeur", errors, warnings, vat_required=has_vat, french=french, peppol=peppol)
    _party(inv.buyer, "Acheteur", errors, warnings,
           vat_required=any(l.vat_category == "AE" for l in inv.lines),
           french=french, peppol=peppol)

    if peppol and not inv.buyer_reference and not inv.order_reference:
        errors.append("Peppol : buyer_reference ou order_reference obligatoire")

    for i, l in enumerate(inv.lines, 1):
        if not l.description.strip():
            errors.append(f"Ligne {i} : désignation manquante")
        if l.quantity <= 0:
            errors.append(f"Ligne {i} : quantité doit être positive")
        if l.unit_price < 0:
            errors.append(f"Ligne {i} : prix unitaire négatif")
        if l.vat_category not in VALID_CATEGORIES:
            errors.append(f"Ligne {i} : catégorie de TVA inconnue ({l.vat_category})")
        if l.vat_category == "S" and l.vat_rate == 0:
            errors.append(f"Ligne {i} : catégorie S avec un taux de 0 %")
        if l.vat_category != "S" and l.vat_rate != 0:
            errors.append(f"Ligne {i} : catégorie {l.vat_category} exige un taux de 0 %")
        if french and inv.seller.country.upper() == "FR" and l.vat_rate not in VALID_RATES_FR:
            warnings.append(f"Ligne {i} : taux {l.vat_rate} % inhabituel en France")
        if l.vat_category in {"E", "AE", "K", "G"} and not inv.exemption_text:
            warnings.append(f"Ligne {i} : ajoutez la mention d'exonération (vat_exemption_reason ou note)")

    if inv.prepaid_amount < 0:
        errors.append("Le montant déjà payé ne peut pas être négatif (BT-113)")
    elif inv.prepaid_amount > inv.total_gross:
        warnings.append("Le montant déjà payé dépasse le total TTC : le net à payer sera négatif")
    if inv.type_code == "381" and not inv.preceding_invoice:
        warnings.append("Avoir sans référence à la facture d'origine (preceding_invoice, BT-25)")
    if peppol and inv.seller.country == "SK" and inv.buyer.country == "SK":
        # Peppol 3.1.0 SK-R-001..007 (warnings now, fatal from May 2027)
        if inv.type_code == "384" and not inv.preceding_invoice:
            warnings.append("SK-R-001 : facture corrective (384) slovaque sans référence à la facture précédente (BG-3)")
        for role, party, ids in (("vendeur", inv.seller, "SK-R-002/003/004"), ("acheteur", inv.buyer, "SK-R-005/006/007")):
            missing = [n for n, v in (("adresse", party.address), ("ville", party.city), ("code postal", party.postcode)) if not (v or "").strip()]
            if missing:
                warnings.append(f"{ids} : {role} slovaque, champs d'adresse manquants : {', '.join(missing)}")
    if inv.preceding_invoice_date and not inv.preceding_invoice:
        errors.append("preceding_invoice_date est renseignée sans preceding_invoice")

    if inv.payment_iban and not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{10,30}", inv.payment_iban.replace(" ", "")):
        errors.append("IBAN mal formé")

    return {"ok": not errors, "errors": errors, "warnings": warnings}
