from datetime import date
from decimal import Decimal

from tassili.e_reporting import (
    B2CAggregate, InternationalTransaction, PaymentAmount, PaymentReport,
    VatAmount, invoice_vat_amounts, validate_b2c_aggregate,
    validate_international_transaction, validate_payment_report,
)


def test_b2c_aggregate_requires_vat_breakdown():
    report = B2CAggregate("123456789", "2026-12", date(2026, 12, 1), "SERVICES")
    assert "at least one VAT rate aggregate is required" in validate_b2c_aggregate(report)


def test_b2c_aggregate_supports_daily_count_and_currency():
    report = B2CAggregate(
        "123456789", "2026-12", date(2026, 12, 1), "GOODS",
        vat=[VatAmount(20, 100, 20)],
        transaction_count=4,
        foreign_vat_due_eur=5,
        currency="USD",
    )
    assert validate_b2c_aggregate(report) == []


def test_international_transaction():
    report = InternationalTransaction(
        reporting_siren="123456789",
        invoice_number="INV-1",
        invoice_date=date(2026, 12, 1),
        supplier_country="FR",
        customer_country="BE",
        foreign_party_id="BE0123456789",
        category="SERVICES",
        currency="EUR",
        vat=[VatAmount(20, Decimal("100"), Decimal("20"))],
        total_net=100,
        total_vat=20,
    )
    assert validate_international_transaction(report) == []


def test_international_transaction_rejects_same_country():
    report = InternationalTransaction(
        reporting_siren="123456789",
        invoice_number="INV-1",
        invoice_date=date(2026, 12, 1),
        supplier_country="FR",
        customer_country="FR",
        foreign_party_id="FR123",
        category="GOODS",
        currency="EUR",
        vat=[VatAmount(20, 100, 20)],
        total_net=100,
        total_vat=20,
    )
    assert "international transaction requires different supplier/customer countries" in validate_international_transaction(report)


def test_payment_report_requires_amounts():
    report = PaymentReport("123456789", "2026-12", invoice_number="INV-1")
    assert "at least one payment amount is required" in validate_payment_report(report)


def test_invoice_vat_mapping():
    class Fake:
        def vat_breakdown(self):
            return {("S", Decimal("20")): {"base": Decimal("100"), "tax": Decimal("20")}}
    result = invoice_vat_amounts(Fake())
    assert result == [VatAmount(Decimal("20"), Decimal("100"), Decimal("20"))]
