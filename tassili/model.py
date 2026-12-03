"""Country-neutral invoice data model (subset of the EN 16931 semantic model).

Business-term ids (BT-xx) refer to EN 16931-1. French specifics (SIREN, French
VAT number rules) live in :mod:`tassili.fr`; this module only knows generic
concepts such as a *legal identifier* and an *electronic address* (endpoint).
"""
import json
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Dict, List, Optional, Tuple

TWO = Decimal("0.01")

# Document type codes (UNTDID 1001) handled as credit notes.
CREDIT_NOTE_CODES = {"381"}
# VAT categories (UNTDID 5305) that need an exemption reason (BT-120 / BT-121).
EXEMPT_CATEGORIES = {"E", "AE", "K", "G", "O"}


def money(x) -> Decimal:
    return Decimal(str(x)).quantize(TWO, rounding=ROUND_HALF_UP)


@dataclass
class Party:
    name: str                              # BT-27 / BT-44
    siren: Optional[str] = None            # French shortcut: legal id with scheme 0002
    vat_id: Optional[str] = None           # BT-31 / BT-48, e.g. FR11123456782, DE123456789
    address: str = ""                      # BT-35 / BT-50
    postcode: str = ""                     # BT-38 / BT-53
    city: str = ""                         # BT-37 / BT-52
    country: str = "FR"                    # BT-40 / BT-55 (ISO 3166-1 alpha-2)
    email: Optional[str] = None            # used as endpoint (scheme EM) if no endpoint_id
    legal_id: Optional[str] = None         # BT-30 / BT-47 legal registration id
    legal_id_scheme: Optional[str] = None  # ICD code, e.g. 0002 SIREN, 0009 SIRET, 0208 KBO/BCE
    endpoint_id: Optional[str] = None      # BT-34 / BT-49 electronic address
    endpoint_scheme: Optional[str] = None  # EAS code, e.g. 0088 GLN, 9925 VAT, 0208 BE, EM e-mail

    @property
    def legal_identifier(self) -> Optional[Tuple[str, Optional[str]]]:
        """(id, scheme) of the legal registration, or None."""
        if self.legal_id:
            return self.legal_id, self.legal_id_scheme
        if self.siren:
            return self.siren, "0002"
        return None

    @property
    def endpoint(self) -> Optional[Tuple[str, str]]:
        """(id, EAS scheme) of the electronic address, or None."""
        if self.endpoint_id and self.endpoint_scheme:
            return self.endpoint_id, self.endpoint_scheme
        if self.email:
            return self.email, "EM"
        return None


@dataclass
class Line:
    description: str                       # BT-153 item name
    quantity: Decimal                      # BT-129
    unit_price: Decimal                    # BT-146 net price, excl. VAT
    vat_rate: Decimal = Decimal("20")      # BT-152
    unit: str = "C62"                      # BT-130, UN/ECE Rec 20 ("one")
    vat_category: str = "S"                # BT-151: S, Z, E, AE, K, G, O
    id: Optional[str] = None               # BT-126, defaults to the line position

    @property
    def net(self) -> Decimal:              # BT-131
        return money(self.quantity * self.unit_price)


@dataclass
class Invoice:
    number: str                            # BT-1
    issue_date: date                       # BT-2
    seller: Party
    buyer: Party
    lines: List[Line]
    currency: str = "EUR"                  # BT-5
    type_code: str = "380"                 # BT-3: 380 invoice, 381 credit note
    due_date: Optional[date] = None        # BT-9
    buyer_reference: Optional[str] = None  # BT-10
    payment_iban: Optional[str] = None     # BT-84
    note: Optional[str] = None             # BT-22
    order_reference: Optional[str] = None  # BT-13 purchase order reference
    preceding_invoice: Optional[str] = None  # BT-25 invoice corrected by a credit note
    delivery_date: Optional[date] = None   # BT-72
    payment_terms: Optional[str] = None    # BT-20
    payment_means_code: str = "58"         # BT-81 (58 = SEPA credit transfer, 30 = credit transfer)
    exemption_reason: Optional[str] = None       # BT-120, applies to every non-S category used
    exemption_reason_code: Optional[str] = None  # BT-121, VATEX code

    @property
    def is_credit_note(self) -> bool:
        return self.type_code in CREDIT_NOTE_CODES

    # ----- totals -----
    def vat_breakdown(self) -> Dict[tuple, Dict[str, Decimal]]:
        groups: Dict[tuple, Dict[str, Decimal]] = {}
        for ln in self.lines:
            rate = Decimal(0) if ln.vat_category == "O" else Decimal(ln.vat_rate)
            g = groups.setdefault((ln.vat_category, rate), {"base": Decimal("0")})
            g["base"] += ln.net
        for (cat, rate), g in groups.items():
            g["base"] = money(g["base"])
            g["tax"] = money(g["base"] * rate / 100)
        return groups

    @property
    def total_net(self) -> Decimal:
        return money(sum((ln.net for ln in self.lines), Decimal("0")))

    @property
    def total_vat(self) -> Decimal:
        return money(sum((g["tax"] for g in self.vat_breakdown().values()), Decimal("0")))

    @property
    def total_gross(self) -> Decimal:
        return self.total_net + self.total_vat

    # ----- loading -----
    @classmethod
    def from_dict(cls, d: dict) -> "Invoice":
        def ln(l):
            return Line(description=l["description"], quantity=Decimal(str(l["quantity"])),
                        unit_price=Decimal(str(l["unit_price"])),
                        vat_rate=Decimal(str(l.get("vat_rate", 20))),
                        unit=l.get("unit", "C62"), vat_category=l.get("vat_category", "S"),
                        id=str(l["id"]) if l.get("id") is not None else None)

        def dt(key):
            return date.fromisoformat(d[key]) if d.get(key) else None

        return cls(
            number=str(d["number"]),
            issue_date=date.fromisoformat(d["issue_date"]),
            seller=Party(**d["seller"]), buyer=Party(**d["buyer"]),
            lines=[ln(l) for l in d["lines"]],
            currency=d.get("currency", "EUR"), type_code=str(d.get("type_code", "380")),
            due_date=dt("due_date"), delivery_date=dt("delivery_date"),
            buyer_reference=d.get("buyer_reference"), payment_iban=d.get("payment_iban"),
            note=d.get("note"), order_reference=d.get("order_reference"),
            preceding_invoice=d.get("preceding_invoice"), payment_terms=d.get("payment_terms"),
            payment_means_code=str(d.get("payment_means_code", "58")),
            exemption_reason=d.get("exemption_reason"),
            exemption_reason_code=d.get("exemption_reason_code"),
        )

    @classmethod
    def from_json(cls, path: str) -> "Invoice":
        with open(path, encoding="utf-8") as fh:
            return cls.from_dict(json.load(fh))
