"""European invoice data model (EN 16931 business terms)."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import List, Optional, Dict
import json

TWO = Decimal("0.01")

# Peppol BIS Billing / EN 16931 VAT category subset (UN/CEFACT 5305).
VALID_VAT_CATEGORIES = {"AE", "E", "S", "Z", "G", "O", "K", "L", "M"}

def validate_vat_category(category: str) -> str:
    value = str(category).strip().upper()
    if value not in VALID_VAT_CATEGORIES:
        raise ValueError(f"invalid VAT category code: {category}")
    return value

# UN/CEFACT 4461 D.16B payment means codes allowed by Peppol BIS Billing.
VALID_PAYMENT_MEANS_CODES = {
    "1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12", "13", "14",
    "15", "16", "17", "18", "19", "20", "21", "22", "23", "24", "25", "26", "27",
    "28", "29", "30", "31", "32", "33", "34", "35", "36", "37", "38", "39", "40",
    "41", "42", "43", "44", "45", "46", "47", "48", "49", "50", "51", "52", "53",
    "54", "55", "56", "57", "58", "59", "60", "61", "62", "63", "64", "65", "66",
    "67", "68", "69", "70", "74", "75", "76", "77", "78", "91", "92", "93", "94",
    "95", "96", "97", "98", "ZZZ",
}

def validate_payment_means_code(code: str) -> str:
    value = str(code).strip().upper()
    if value not in VALID_PAYMENT_MEANS_CODES:
        raise ValueError(f"invalid payment means code: {code}")
    return value


# Peppol ISO 3166-1 alpha-2 country codelist (OpenPeppol billing release).
VALID_COUNTRY_CODES = {
    "1A", "AD", "AE", "AF", "AG", "AI", "AL", "AM", "AO", "AQ", "AR", "AS", "AT", "AU", "AW", "AX", "AZ", "BA", "BB", "BD", "BE", "BF", "BG", "BH", "BI", "BJ", "BL", "BM", "BN", "BO", "BQ", "BR", "BS", "BT", "BV", "BW", "BY", "BZ", "CA", "CC", "CD", "CF", "CG", "CH", "CI", "CK", "CL", "CM", "CN", "CO", "CR", "CU", "CV", "CW", "CX", "CY", "CZ", "DE", "DJ", "DK", "DM", "DO", "DZ", "EC", "EE", "EG", "EH", "ER", "ES", "ET", "FI", "FJ", "FK", "FM", "FO", "FR", "GA", "GB", "GD", "GE", "GF", "GG", "GH", "GI", "GL", "GM", "GN", "GP", "GQ", "GR", "GS", "GT", "GU", "GW", "GY", "HK", "HM", "HN", "HR", "HT", "HU", "ID", "IE", "IL", "IM", "IN", "IO", "IQ", "IR", "IS", "IT", "JE", "JM", "JO", "JP", "KE", "KG", "KH", "KI", "KM", "KN", "KP", "KR", "KW", "KY", "KZ", "LA", "LB", "LC", "LI", "LK", "LR", "LS", "LT", "LU", "LV", "LY", "MA", "MC", "MD", "ME", "MF", "MG", "MH", "MK", "ML", "MM", "MN", "MO", "MP", "MQ", "MR", "MS", "MT", "MU", "MV", "MW", "MX", "MY", "MZ", "NA", "NC", "NE", "NF", "NG", "NI", "NL", "NO", "NP", "NR", "NU", "NZ", "OM", "PA", "PE", "PF", "PG", "PH", "PK", "PL", "PM", "PN", "PR", "PS", "PT", "PW", "PY", "QA", "RE", "RO", "RS", "RU", "RW", "SA", "SB", "SC", "SD", "SE", "SG", "SH", "SI", "SJ", "SK", "SL", "SM", "SN", "SO", "SR", "SS", "ST", "SV", "SX", "SY", "SZ", "TC", "TD", "TF", "TG", "TH", "TJ", "TK", "TL", "TM", "TN", "TO", "TR", "TT", "TV", "TW", "TZ", "UA", "UG", "UM", "US", "UY", "UZ", "VA", "VC", "VE", "VG", "VI", "VN", "VU", "WF", "WS", "XI", "YE", "YT", "ZA", "ZM", "ZW",
}

# Peppol UNECE Recommendation 20/21 unit-code validation.
# The authoritative list is maintained by OpenPeppol; this validator accepts
# the common Revision 11 codes used by the project and X-prefixed Rec.21 codes.
VALID_UNIT_CODES = {
    "C62", "DAY", "HUR", "KGM", "KMT", "LTR", "MTR", "MTK", "MTQ",
    "EA", "H87", "XBX", "XPK", "XCT", "XCU", "XST", "XCR", "XRO",
}

def validate_unit_code(code: str) -> str:
    value = str(code).strip().upper()
    if value not in VALID_UNIT_CODES:
        raise ValueError(f"invalid unit code: {code}")
    return value


def validate_country_code(code: str) -> str:
    value = str(code).strip().upper()
    if value not in VALID_COUNTRY_CODES:
        raise ValueError(f"invalid country code: {code}")
    return value


# Peppol ISO 4217 currency codelist (OpenPeppol billing release).
VALID_CURRENCY_CODES = {
    "AED", "AFN", "ALL", "AMD", "AOA", "ARS", "AUD", "AWG", "AZN", "BAM", "BBD", "BDT", "BHD", "BIF", "BMD", "BND", "BOB", "BOV", "BRL", "BSD", "BTN", "BWP", "BYN", "BZD", "CAD", "CDF", "CHE", "CHF", "CHW", "CLF", "CLP", "CNH", "CNY", "COP", "COU", "CRC", "CUP", "CVE", "CZK", "DJF", "DKK", "DOP", "DZD", "EGP", "ERN", "ETB", "EUR", "FJD", "FKP", "GBP", "GEL", "GHS", "GIP", "GMD", "GNF", "GTQ", "GYD", "HKD", "HNL", "HTG", "HUF", "IDR", "ILS", "INR", "IQD", "IRR", "ISK", "JMD", "JOD", "JPY", "KES", "KGS", "KHR", "KMF", "KPW", "KRW", "KWD", "KYD", "KZT", "LAK", "LBP", "LKR", "LRD", "LSL", "LYD", "MAD", "MDL", "MGA", "MKD", "MMK", "MNT", "MOP", "MRU", "MUR", "MVR", "MWK", "MXN", "MXV", "MYR", "MZN", "NAD", "NGN", "NIO", "NOK", "NPR", "NZD", "OMR", "PAB", "PEN", "PGK", "PHP", "PKR", "PLN", "PYG", "QAR", "RON", "RSD", "RUB", "RWF", "SAR", "SBD", "SCR", "SDG", "SEK", "SGD", "SHP", "SLE", "SOS", "SRD", "SSP", "STN", "SVC", "SYP", "SZL", "THB", "TJS", "TMT", "TND", "TOP", "TRY", "TTD", "TWD", "TZS", "UAH", "UGX", "USD", "USN", "UYI", "UYU", "UYW", "UZS", "VED", "VES", "VND", "VUV", "WST", "XAF", "XAG", "XAU", "XBA", "XBB", "XBC", "XBD", "XCD", "XCG", "XDR", "XOF", "XPD", "XPF", "XPT", "XSU", "XTS", "XUA", "XXX", "YER", "ZAR", "ZMW", "ZWG",
}

def validate_currency_code(code: str) -> str:
    value = str(code).strip().upper()
    if value not in VALID_CURRENCY_CODES:
        raise ValueError(f"invalid currency code: {code}")
    return value



def money(x) -> Decimal:
    return Decimal(str(x)).quantize(TWO, rounding=ROUND_HALF_UP)


@dataclass
class Party:
    name: str
    siren: Optional[str] = None
    siret: Optional[str] = None
    vat_id: Optional[str] = None
    address: str = ""
    postcode: str = ""
    city: str = ""
    country: str = "FR"
    email: Optional[str] = None
    endpoint_id: Optional[str] = None
    endpoint_scheme: Optional[str] = None


@dataclass
class Line:
    description: str
    quantity: Decimal
    unit_price: Decimal
    vat_rate: Decimal = Decimal("20")
    unit: str = "C62"
    vat_category: str = "S"

    @property
    def net(self) -> Decimal:
        return money(self.quantity * self.unit_price)


@dataclass
class Invoice:
    number: str
    issue_date: date
    seller: Party
    buyer: Party
    lines: List[Line]
    currency: str = "EUR"
    type_code: str = "380"
    due_date: Optional[date] = None
    buyer_reference: Optional[str] = None
    order_reference: Optional[str] = None
    payment_iban: Optional[str] = None
    payment_means_code: Optional[str] = None
    payment_id: Optional[str] = None
    payment_bic: Optional[str] = None
    payment_proprietary_id: Optional[str] = None  # BT-84 when no IBAN is used
    payment_terms: Optional[str] = None
    note: Optional[str] = None
    profile: str = "eu"
    prepaid_amount: Decimal = Decimal("0")            # BT-113: already paid (deposit, settled at issue)
    preceding_invoice: Optional[str] = None           # BT-25: number of the invoice a credit note refers to
    preceding_invoice_date: Optional[date] = None     # BT-26
    vat_exemption_reason: Optional[str] = None        # BT-120, falls back to note
    operation_category: Optional[str] = None          # French reform: S (services), G (goods), M (mixed)
    vat_on_debits: Optional[bool] = None              # French reform: option for VAT on debits
    delivery_address: Optional[str] = None            # BT-75: delivery address line 1
    delivery_postcode: Optional[str] = None           # BT-78: delivery post code
    delivery_city: Optional[str] = None               # BT-77: delivery city
    delivery_country: Optional[str] = None            # BT-80: ISO 3166-1 alpha-2 country code

    def vat_breakdown(self) -> Dict[tuple, Dict[str, Decimal]]:
        groups: Dict[tuple, Dict[str, Decimal]] = {}
        for ln in self.lines:
            category = validate_vat_category(ln.vat_category)
            key = (category, Decimal(ln.vat_rate))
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
        return money(self.total_net + self.total_vat)

    @property
    def amount_due(self) -> Decimal:
        """BT-115: amount due for payment (total with VAT minus what is already paid)."""
        return money(self.total_gross - self.prepaid_amount)

    @property
    def exemption_text(self) -> Optional[str]:
        return self.vat_exemption_reason or self.note

    @classmethod
    def from_dict(cls, d: dict) -> "Invoice":
        def party(p):
            return Party(**p)

        def ln(l):
            return Line(
                description=l["description"],
                quantity=Decimal(str(l["quantity"])),
                unit_price=Decimal(str(l["unit_price"])),
                vat_rate=Decimal(str(l.get("vat_rate", 20))),
                unit=l.get("unit", "C62"),
                vat_category=validate_vat_category(l.get("vat_category", "S")),
            )

        return cls(
            number=str(d["number"]),
            issue_date=date.fromisoformat(d["issue_date"]),
            seller=party(d["seller"]),
            buyer=party(d["buyer"]),
            lines=[ln(l) for l in d["lines"]],
            currency=validate_currency_code(d.get("currency", "EUR")),
            type_code=str(d.get("type_code", "380")),
            due_date=date.fromisoformat(d["due_date"]) if d.get("due_date") else None,
            buyer_reference=d.get("buyer_reference"),
            order_reference=d.get("order_reference"),
            payment_iban=d.get("payment_iban"),
            payment_means_code=(validate_payment_means_code(d["payment_means_code"]) if d.get("payment_means_code") is not None else None),
            payment_id=d.get("payment_id"),
            payment_bic=d.get("payment_bic"),
            payment_proprietary_id=d.get("payment_proprietary_id"),
            payment_terms=d.get("payment_terms"),
            note=d.get("note"),
            profile=d.get("profile", "eu"),
            prepaid_amount=money(Decimal(str(d.get("prepaid_amount", 0)))),
            preceding_invoice=d.get("preceding_invoice"),
            preceding_invoice_date=(date.fromisoformat(d["preceding_invoice_date"])
                                    if d.get("preceding_invoice_date") else None),
            vat_exemption_reason=d.get("vat_exemption_reason"),
            operation_category=d.get("operation_category"),
            vat_on_debits=d.get("vat_on_debits"),
            delivery_address=d.get("delivery_address"),
            delivery_postcode=d.get("delivery_postcode"),
            delivery_city=d.get("delivery_city"),
            delivery_country=d.get("delivery_country"),
        )

    @classmethod
    def from_json(cls, path: str) -> "Invoice":
        with open(path, encoding="utf-8") as fh:
            return cls.from_dict(json.load(fh))