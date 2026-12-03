"""Business-rule checks run before an invoice is generated.

Generic EN 16931 rules (BR-xx ids from EN 16931-1) plus optional profile rules
(Peppol BIS Billing 3.0) and country rules (France, see :mod:`tassili.fr`).
This is a fast pre-flight check, not a replacement for the official Schematron
(see ``.github/workflows/conformance.yml``).

Messages are available in English (default) and French: ``validate(inv, lang="fr")``.
"""
import re
from decimal import Decimal
from typing import List

from . import fr as _fr
from .fr import fr_vat_from_siren, fr_vat_ok, luhn_ok, siren_ok  # noqa: F401  (re-exported)
from .model import EXEMPT_CATEGORIES, Invoice, Party

VALID_CATEGORIES = {"S", "Z", "E", "AE", "K", "G", "O"}
ZERO_RATE_CATEGORIES = {"Z", "E", "AE", "K", "G"}
TYPE_CODES = {"380", "381", "384", "389"}
PROFILES = ("en16931", "peppol")

# key -> (English, French)
MSG = {
    "number": ("BR-02: invoice number (BT-1) is missing", "Numéro de facture manquant (BT-1)"),
    "type": ("BR-04: unknown document type code ({v})", "Type de document inconnu : {v}"),
    "currency": ("BR-05: currency (BT-5) must be an ISO 4217 code ({v})", "Devise invalide (BT-5) : {v}"),
    "due_before": ("Due date is earlier than the issue date", "La date d'échéance est antérieure à la date d'émission"),
    "co25": ("BR-CO-25: a due date (BT-9) or payment terms (BT-20) is required when an amount is due",
             "BR-CO-25 : date d'échéance (BT-9) ou conditions de paiement (BT-20) obligatoires"),
    "name": ("{r}: name is missing", "{r} : raison sociale manquante"),
    "country": ("{r}: country code must be ISO 3166-1 alpha-2 ({v})", "{r} : code pays invalide ({v})"),
    "vat_missing": ("{r}: VAT identifier is missing", "{r} : numéro de TVA intracommunautaire manquant"),
    "vat_format": ("{r}: VAT identifier must start with a 2-letter country prefix ({v})",
                   "{r} : le numéro de TVA doit commencer par le préfixe pays ({v})"),
    "no_endpoint": ("{r}: electronic address (BT-34/BT-49) is recommended for delivery",
                    "{r} : adresse électronique conseillée pour l'acheminement"),
    "nolines": ("BR-16: the invoice needs at least one line", "La facture doit contenir au moins une ligne"),
    "line_name": ("Line {i}: item name is missing", "Ligne {i} : désignation manquante"),
    "line_qty": ("Line {i}: quantity is zero", "Ligne {i} : quantité nulle"),
    "line_price": ("Line {i}: BR-27: net price must not be negative", "Ligne {i} : prix net négatif"),
    "line_cat": ("Line {i}: unknown VAT category ({v})", "Ligne {i} : catégorie de TVA inconnue ({v})"),
    "s_zero": ("Line {i}: category S with a rate of 0 % (BR-S-05)", "Ligne {i} : catégorie S avec un taux de 0 %"),
    "nonS_rate": ("Line {i}: category {v} requires a 0 % rate", "Ligne {i} : catégorie {v} exige un taux de 0 %"),
    "exempt": ("BR-{c}-10: category {c} requires an exemption reason (BT-120) or code (BT-121)",
               "BR-{c}-10 : la catégorie {c} exige un motif (BT-120) ou un code d'exonération (BT-121)"),
    "ae_buyer": ("BR-AE-02: buyer VAT identifier is required for reverse charge",
                 "BR-AE-02 : numéro de TVA de l'acheteur obligatoire en autoliquidation"),
    "ic_buyer": ("BR-IC-02: buyer VAT identifier is required for intra-community supply",
                 "BR-IC-02 : numéro de TVA de l'acheteur obligatoire pour une livraison intracommunautaire"),
    "iban": ("Malformed IBAN", "IBAN mal formé"),
    "iban_sum": ("Invalid IBAN checksum", "IBAN : clé de contrôle invalide"),
    "credit_ref": ("Credit note without a reference to the original invoice (BT-25)",
                   "Avoir sans référence à la facture d'origine (BT-25)"),
    "rate_fr": ("Line {i}: unusual rate {v} % in France", "Ligne {i} : taux {v} % inhabituel en France"),
    # Peppol BIS Billing 3.0
    "p_endpoint": ("PEPPOL-EN16931-{n}: {r} electronic address (endpoint id + EAS scheme) is required",
                   "PEPPOL-EN16931-{n} : adresse électronique (identifiant + schéma EAS) de {r} obligatoire"),
    "p_scheme": ("{r}: scheme 'EM' (e-mail) cannot be used as a Peppol endpoint; use a Peppol participant scheme",
                 "{r} : le schéma 'EM' (e-mail) n'est pas utilisable comme adresse Peppol"),
    "p_ref": ("PEPPOL-EN16931-R003: a buyer reference (BT-10) or an order reference (BT-13) is required",
              "PEPPOL-EN16931-R003 : référence acheteur (BT-10) ou référence de commande (BT-13) obligatoire"),
    "p_type": ("Peppol BIS Billing supports only 380 (invoice) and 381 (credit note)",
               "Peppol BIS Billing ne gère que 380 (facture) et 381 (avoir)"),
}


def _vat_ok(v: str) -> bool:
    return bool(re.fullmatch(r"[A-Z]{2}\S{2,}", v or ""))


def iban_ok(iban: str) -> bool:
    s = (iban or "").replace(" ", "").upper()
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{10,30}", s):
        return False
    return int("".join(str(int(c, 36)) for c in s[4:] + s[:4])) % 97 == 1


def validate(inv: Invoice, lang: str = "en", profile: str = "en16931", country_rules: bool = True) -> dict:
    """Return ``{"ok", "errors", "warnings", "profile"}``.

    ``profile``: ``"en16931"`` (generic) or ``"peppol"`` (adds Peppol BIS Billing 3.0 rules).
    ``country_rules``: apply national rules (currently France) to French parties.
    """
    if profile not in PROFILES:
        raise ValueError(f"unknown profile {profile!r}; expected one of {PROFILES}")
    idx = 1 if lang == "fr" else 0
    roles = {"seller": ("Vendeur" if idx else "Seller"), "buyer": ("Acheteur" if idx else "Buyer")}
    errors: List[str] = []
    warnings: List[str] = []

    def err(key, **kw):
        errors.append(MSG[key][idx].format(**kw))

    def warn(key, **kw):
        warnings.append(MSG[key][idx].format(**kw))

    if not inv.number.strip():
        err("number")
    if inv.type_code not in TYPE_CODES:
        err("type", v=inv.type_code)
    if not re.fullmatch(r"[A-Z]{3}", inv.currency or ""):
        err("currency", v=inv.currency)
    if inv.due_date and inv.due_date < inv.issue_date:
        err("due_before")
    if not inv.due_date and not inv.payment_terms and inv.total_gross > 0:
        err("co25")
    if inv.is_credit_note and not inv.preceding_invoice:
        warn("credit_ref")

    cats = {l.vat_category for l in inv.lines}
    for key, p, needs_vat in (
        ("seller", inv.seller, "S" in cats or bool(cats & {"AE", "K"})),
        ("buyer", inv.buyer, bool(cats & {"AE", "K"})),
    ):
        _check_party(p, roles[key], needs_vat, err, warn)
        if country_rules and p.country == "FR":
            _fr.check_party(p, roles[key], errors, warnings, lang="fr" if idx else "en")
    if "AE" in cats and not inv.buyer.vat_id:
        err("ae_buyer")
    if "K" in cats and not inv.buyer.vat_id:
        err("ic_buyer")

    if not inv.lines:
        err("nolines")
    for i, l in enumerate(inv.lines, 1):
        if not l.description.strip():
            err("line_name", i=i)
        if l.quantity == 0:
            err("line_qty", i=i)
        if l.unit_price < 0:
            err("line_price", i=i)
        if l.vat_category not in VALID_CATEGORIES:
            err("line_cat", i=i, v=l.vat_category)
        if l.vat_category == "S" and l.vat_rate == 0:
            err("s_zero", i=i)
        if l.vat_category in ZERO_RATE_CATEGORIES and l.vat_rate != 0:
            err("nonS_rate", i=i, v=l.vat_category)
        if country_rules and inv.seller.country == "FR" and l.vat_rate not in _fr.VALID_RATES_FR:
            warn("rate_fr", i=i, v=l.vat_rate)
    if not (inv.exemption_reason or inv.exemption_reason_code):
        for c in sorted(cats & EXEMPT_CATEGORIES):
            err("exempt", c=c)

    if inv.payment_iban:
        if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{10,30}", inv.payment_iban.replace(" ", "").upper()):
            err("iban")
        elif not iban_ok(inv.payment_iban):
            err("iban_sum")

    if profile == "peppol":
        if inv.type_code not in {"380", "381"}:
            err("p_type")
        for key, p, n in (("seller", inv.seller, "R020"), ("buyer", inv.buyer, "R010")):
            ep = p.endpoint
            if not (p.endpoint_id and p.endpoint_scheme):
                err("p_endpoint", r=roles[key], n=n)
            elif ep and ep[1] == "EM":
                err("p_scheme", r=roles[key])
        if not (inv.buyer_reference or inv.order_reference):
            err("p_ref")

    return {"ok": not errors, "errors": errors, "warnings": warnings, "profile": profile}


def _check_party(p: Party, role: str, vat_required: bool, err, warn) -> None:
    if not p.name.strip():
        err("name", r=role)
    if not re.fullmatch(r"[A-Z]{2}", p.country or ""):
        err("country", r=role, v=p.country)
    if vat_required and not p.vat_id:
        err("vat_missing", r=role)
    if p.vat_id and not _vat_ok(p.vat_id):
        err("vat_format", r=role, v=p.vat_id)
    if not p.endpoint:
        warn("no_endpoint", r=role)
