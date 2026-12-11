"""French e-reporting data models and validation.

Models the structured data needed before transmission through a registered
French plateforme agréée. It does not claim PDP registration or tax
certification and does not implement an administration submission endpoint.
"""
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import List, Optional

from .model import Invoice, money

# Categories described by CGI Annex II article 242 nonies M.
TRANSACTION_CATEGORIES = {"GOODS", "SERVICES", "OUT_OF_FRANCE", "MARGIN"}


@dataclass(frozen=True)
class VatAmount:
    rate: Decimal
    taxable_base: Decimal
    tax_amount: Decimal

    def __post_init__(self) -> None:
        object.__setattr__(self, "rate", Decimal(str(self.rate)))
        object.__setattr__(self, "taxable_base", money(self.taxable_base))
        object.__setattr__(self, "tax_amount", money(self.tax_amount))


@dataclass
class B2CAggregate:
    reporting_siren: str
    period: str
    day: date
    category: str
    vat: List[VatAmount] = field(default_factory=list)
    vat_on_debits: bool = False
    transaction_count: Optional[int] = None
    foreign_vat_due_eur: Optional[Decimal] = None
    currency: Optional[str] = None
    invoice_number: Optional[str] = None

    def __post_init__(self) -> None:
        if not self.reporting_siren.isdigit() or len(self.reporting_siren) != 9:
            raise ValueError("reporting_siren must contain exactly 9 digits")
        if self.category not in TRANSACTION_CATEGORIES:
            raise ValueError(
                "category must be one of GOODS, SERVICES, OUT_OF_FRANCE, MARGIN"
            )
        if not self.period:
            raise ValueError("period is required")
        if self.transaction_count is not None and self.transaction_count < 0:
            raise ValueError("transaction_count cannot be negative")
        if self.foreign_vat_due_eur is not None:
            self.foreign_vat_due_eur = money(self.foreign_vat_due_eur)
        if self.currency is not None and not self.currency.strip():
            raise ValueError("currency cannot be blank")


@dataclass
class InternationalTransaction:
    reporting_siren: str
    invoice_number: str
    invoice_date: date
    supplier_country: str
    customer_country: str
    foreign_party_id: str
    category: str
    currency: str
    vat: List[VatAmount] = field(default_factory=list)
    total_net: Decimal = Decimal("0")
    total_vat: Decimal = Decimal("0")
    supplier_vat_id: Optional[str] = None
    customer_vat_id: Optional[str] = None
    representative_vat_id: Optional[str] = None
    vat_on_debits: bool = False
    corrected_invoice_number: Optional[str] = None
    delivery_date: Optional[date] = None
    advance_payment_date: Optional[date] = None
    exemption_reason: Optional[str] = None

    def __post_init__(self) -> None:
        if not self.reporting_siren.isdigit() or len(self.reporting_siren) != 9:
            raise ValueError("reporting_siren must contain exactly 9 digits")
        if self.category not in TRANSACTION_CATEGORIES:
            raise ValueError("invalid transaction category")
        for value, name in ((self.supplier_country, "supplier_country"),
                            (self.customer_country, "customer_country")):
            if len(value) != 2 or not value.isalpha():
                raise ValueError(f"{name} must be a two-letter country code")
        if not self.foreign_party_id.strip():
            raise ValueError("foreign_party_id is required")
        if not self.invoice_number.strip():
            raise ValueError("invoice_number is required")
        if not self.currency.strip():
            raise ValueError("currency is required")
        self.total_net = money(self.total_net)
        self.total_vat = money(self.total_vat)


@dataclass(frozen=True)
class PaymentAmount:
    rate: Decimal
    amount: Decimal

    def __post_init__(self) -> None:
        object.__setattr__(self, "rate", Decimal(str(self.rate)))
        object.__setattr__(self, "amount", money(self.amount))


@dataclass
class PaymentReport:
    reporting_siren: str
    period: str
    invoice_number: Optional[str] = None
    payment_date: Optional[date] = None
    amounts: List[PaymentAmount] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.reporting_siren.isdigit() or len(self.reporting_siren) != 9:
            raise ValueError("reporting_siren must contain exactly 9 digits")
        if not self.period:
            raise ValueError("period is required")
        if not self.invoice_number and not self.payment_date:
            raise ValueError("invoice_number or payment_date is required")


def invoice_vat_amounts(invoice: Invoice) -> List[VatAmount]:
    return [
        VatAmount(rate=rate, taxable_base=data["base"], tax_amount=data["tax"])
        for (category, rate), data in sorted(
            invoice.vat_breakdown().items(), key=lambda x: x[0][1]
        )
    ]


def validate_b2c_aggregate(report: B2CAggregate) -> List[str]:
    errors: List[str] = []
    if not report.vat:
        errors.append("at least one VAT rate aggregate is required")
    return errors


def validate_international_transaction(report: InternationalTransaction) -> List[str]:
    errors: List[str] = []
    if report.supplier_country.upper() == report.customer_country.upper():
        errors.append("international transaction requires different supplier/customer countries")
    if not report.vat:
        errors.append("at least one VAT breakdown is required")
    if report.total_net < 0 or report.total_vat < 0:
        errors.append("total amounts cannot be negative")
    return errors


def validate_payment_report(report: PaymentReport) -> List[str]:
    errors: List[str] = []
    if not report.amounts:
        errors.append("at least one payment amount is required")
    return errors
