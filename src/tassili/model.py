"""Invoice data model (subset of the EN 16931 semantic model).

Business-term identifiers (BT-xx / BG-xx) from EN 16931-1 are given in
comments so that each field can be traced back to the standard.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

TWO_PLACES = Decimal("0.01")

# VAT category codes (UNTDID 5305) supported by this version.
VAT_CATEGORIES = {
    "S": "Standard rate",
    "Z": "Zero rated goods",
    "E": "Exempt from tax",
    "AE": "VAT reverse charge",
    "K": "Intra-community supply",
    "G": "Export outside the EU",
    "O": "Not subject to VAT",
}
EXEMPT_CATEGORIES = {"E", "AE", "K", "G", "O"}


def money(value: Decimal) -> Decimal:
    """Round a monetary amount to 2 decimals, half-up (EN 16931 convention)."""
    return value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def _dec(value: Any) -> Decimal:
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def _date(value: Any) -> date:
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


@dataclass
class Address:  # BG-5 / BG-8
    country: str  # BT-40 / BT-55 (ISO 3166-1 alpha-2)
    line1: str | None = None  # BT-35 / BT-50
    line2: str | None = None  # BT-36 / BT-51
    city: str | None = None  # BT-37 / BT-52
    postcode: str | None = None  # BT-38 / BT-53

    @classmethod
    def from_dict(cls, d: dict) -> "Address":
        return cls(
            country=d.get("country", ""),
            line1=d.get("line1"),
            line2=d.get("line2"),
            city=d.get("city"),
            postcode=d.get("postcode"),
        )


@dataclass
class Party:  # BG-4 Seller / BG-7 Buyer
    name: str  # BT-27 / BT-44
    address: Address
    siren: str | None = None  # BT-30 / BT-47 legal registration id (scheme 0002)
    vat_id: str | None = None  # BT-31 / BT-48
    email: str | None = None  # BT-34 / BT-49 electronic address

    @classmethod
    def from_dict(cls, d: dict) -> "Party":
        return cls(
            name=d.get("name", ""),
            address=Address.from_dict(d.get("address", {})),
            siren=d.get("siren"),
            vat_id=d.get("vat_id"),
            email=d.get("email"),
        )


@dataclass
class Line:  # BG-25
    name: str  # BT-153
    quantity: Decimal  # BT-129
    unit_price: Decimal  # BT-146 (net, excl. VAT)
    vat_category: str = "S"  # BT-151
    vat_rate: Decimal = Decimal("20")  # BT-152
    unit_code: str = "C62"  # BT-130 (UN/ECE Rec 20, C62 = "one")
    id: str | None = None  # BT-126

    @property
    def net_amount(self) -> Decimal:  # BT-131
        return money(self.quantity * self.unit_price)

    @classmethod
    def from_dict(cls, d: dict) -> "Line":
        return cls(
            name=d.get("name", ""),
            quantity=_dec(d.get("quantity", 1)),
            unit_price=_dec(d.get("unit_price", 0)),
            vat_category=d.get("vat_category", "S"),
            vat_rate=_dec(d.get("vat_rate", 20)),
            unit_code=d.get("unit_code", "C62"),
            id=d.get("id"),
        )


@dataclass
class VatBreakdown:  # BG-23
    category: str  # BT-118
    rate: Decimal  # BT-119
    basis: Decimal  # BT-116
    tax: Decimal  # BT-117
    exemption_reason: str | None = None  # BT-120


@dataclass
class Invoice:
    number: str  # BT-1
    issue_date: date  # BT-2
    seller: Party
    buyer: Party
    lines: list[Line]
    currency: str = "EUR"  # BT-5
    type_code: str = "380"  # BT-3 (380 invoice, 381 credit note)
    due_date: date | None = None  # BT-9
    delivery_date: date | None = None  # BT-72
    buyer_reference: str | None = None  # BT-10
    payment_terms: str | None = None  # BT-20
    iban: str | None = None  # BT-84
    note: str | None = None  # BT-22
    exemption_reason: str | None = None  # BT-120 (for E/AE/K/G/O lines)
    extra: dict = field(default_factory=dict)

    # ---- computed totals (BG-22) -------------------------------------
    @property
    def line_total(self) -> Decimal:  # BT-106
        return money(sum((l.net_amount for l in self.lines), Decimal("0")))

    def vat_breakdown(self) -> list[VatBreakdown]:
        groups: dict[tuple[str, Decimal], Decimal] = {}
        for line in self.lines:
            rate = Decimal("0") if line.vat_category == "O" else line.vat_rate
            key = (line.vat_category, rate)
            groups[key] = groups.get(key, Decimal("0")) + line.net_amount
        result = []
        for (cat, rate), basis in sorted(groups.items(), key=lambda kv: (kv[0][0], kv[0][1])):
            basis = money(basis)
            tax = money(basis * rate / Decimal(100))
            reason = self.exemption_reason if cat in EXEMPT_CATEGORIES else None
            result.append(VatBreakdown(cat, rate, basis, tax, reason))
        return result

    @property
    def tax_basis_total(self) -> Decimal:  # BT-109
        return self.line_total

    @property
    def tax_total(self) -> Decimal:  # BT-110
        return money(sum((v.tax for v in self.vat_breakdown()), Decimal("0")))

    @property
    def grand_total(self) -> Decimal:  # BT-112
        return money(self.tax_basis_total + self.tax_total)

    @property
    def due_payable(self) -> Decimal:  # BT-115
        return self.grand_total

    # ---- construction --------------------------------------------------
    @classmethod
    def from_dict(cls, d: dict) -> "Invoice":
        return cls(
            number=d.get("number", ""),
            issue_date=_date(d["issue_date"]),
            seller=Party.from_dict(d.get("seller", {})),
            buyer=Party.from_dict(d.get("buyer", {})),
            lines=[Line.from_dict(x) for x in d.get("lines", [])],
            currency=d.get("currency", "EUR"),
            type_code=str(d.get("type_code", "380")),
            due_date=_date(d["due_date"]) if d.get("due_date") else None,
            delivery_date=_date(d["delivery_date"]) if d.get("delivery_date") else None,
            buyer_reference=d.get("buyer_reference"),
            payment_terms=d.get("payment_terms"),
            iban=d.get("iban"),
            note=d.get("note"),
            exemption_reason=d.get("exemption_reason"),
        )
