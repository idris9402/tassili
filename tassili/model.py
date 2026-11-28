"""Invoice data model (subset of EN 16931 business terms)."""
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import List, Optional, Dict
import json

TWO = Decimal("0.01")


def money(x) -> Decimal:
    return Decimal(str(x)).quantize(TWO, rounding=ROUND_HALF_UP)


@dataclass
class Party:
    name: str                       # BT-27 / BT-44
    siren: Optional[str] = None     # BT-30 / BT-47 (scheme 0002)
    vat_id: Optional[str] = None    # BT-31 / BT-48  e.g. FR32123456789
    address: str = ""
    postcode: str = ""
    city: str = ""
    country: str = "FR"
    email: Optional[str] = None     # BT-34 / BT-49 electronic address


@dataclass
class Line:
    description: str
    quantity: Decimal
    unit_price: Decimal             # net, excl. VAT
    vat_rate: Decimal = Decimal("20")
    unit: str = "C62"               # UN/ECE rec 20 ("one")
    vat_category: str = "S"         # S standard, Z zero, E exempt, AE reverse charge

    @property
    def net(self) -> Decimal:
        return money(self.quantity * self.unit_price)


@dataclass
class Invoice:
    number: str                     # BT-1
    issue_date: date                # BT-2
    seller: Party
    buyer: Party
    lines: List[Line]
    currency: str = "EUR"           # BT-5
    type_code: str = "380"          # 380 invoice, 381 credit note
    due_date: Optional[date] = None
    buyer_reference: Optional[str] = None   # BT-10
    payment_iban: Optional[str] = None      # BT-84
    note: Optional[str] = None

    # ----- totals -----
    def vat_breakdown(self) -> Dict[tuple, Dict[str, Decimal]]:
        groups: Dict[tuple, Dict[str, Decimal]] = {}
        for ln in self.lines:
            key = (ln.vat_category, Decimal(ln.vat_rate))
            g = groups.setdefault(key, {"base": Decimal("0")})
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
        def party(p):
            return Party(**p)
        def ln(l):
            return Line(description=l["description"], quantity=Decimal(str(l["quantity"])),
                        unit_price=Decimal(str(l["unit_price"])),
                        vat_rate=Decimal(str(l.get("vat_rate", 20))),
                        unit=l.get("unit", "C62"), vat_category=l.get("vat_category", "S"))
        return cls(
            number=str(d["number"]),
            issue_date=date.fromisoformat(d["issue_date"]),
            seller=party(d["seller"]), buyer=party(d["buyer"]),
            lines=[ln(l) for l in d["lines"]],
            currency=d.get("currency", "EUR"), type_code=str(d.get("type_code", "380")),
            due_date=date.fromisoformat(d["due_date"]) if d.get("due_date") else None,
            buyer_reference=d.get("buyer_reference"), payment_iban=d.get("payment_iban"),
            note=d.get("note"),
        )

    @classmethod
    def from_json(cls, path: str) -> "Invoice":
        with open(path, encoding="utf-8") as fh:
            return cls.from_dict(json.load(fh))
