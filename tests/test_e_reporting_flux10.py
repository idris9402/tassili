from tassili.e_reporting_flux10_validation import validate_flux10_xml
from datetime import date, datetime, timezone
from decimal import Decimal
from xml.etree import ElementTree as ET

from tassili.e_reporting_flux10 import (
    Flux10Document,
    Flux10Invoice,
    Flux10Party,
    Flux10Period,
    Flux10Payment,
    Flux10PaymentSubtotal,
    Flux10InvoicePayment,
    Flux10RateTotal,
    Flux10Report,
    Flux10TransactionTotals,
    is_flux10_xml,
    to_flux10_xml,
)


def test_flux10_daily_transactions_match_official_vocabulary():
    report = Flux10Report(
        document=Flux10Document(
            id="TR-2026-09-0001",
            issue_datetime=datetime(2026, 10, 11, 9, 30, tzinfo=timezone.utc),
            type_code="IN",
            sender=Flux10Party("0042", "0238", "Plateforme agréée", "WK"),
            issuer=Flux10Party("123456782", "0002", "Fromagerie du Val", "SE"),
        ),
        transaction_period=Flux10Period(date(2026, 9, 1), date(2026, 9, 30)),
        transactions=[
            Flux10TransactionTotals(
                date=date(2026, 9, 30),
                currency="EUR",
                category_code="TLB1",
                tax_exclusive_amount=Decimal("100.00"),
                tax_total=Decimal("20.00"),
                tax_subtotals=[
                    Flux10RateTotal(Decimal("20"), Decimal("100.00"), Decimal("20.00"))
                ],
            )
        ],
    )
    xml = to_flux10_xml(report)
    root = ET.fromstring(xml)

    assert root.tag == "Report"
    assert root.findtext("ReportDocument/Id") == "TR-2026-09-0001"
    assert root.findtext("ReportDocument/IssueDateTime/DateTimeString") == "20261011093000"
    assert root.findtext("ReportDocument/Sender/Id") == "0042"
    assert root.find("TransactionsReport/Transactions") is not None
    assert root.findtext("TransactionsReport/Transactions/CategoryCode") == "TLB1"
    assert root.findtext("TransactionsReport/Transactions/TaxSubtotal/TaxPercent") == "20"
    assert is_flux10_xml(xml)


def test_flux10_invoice_and_payment_blocks():
    report = Flux10Report(
        document=Flux10Document(
            id="TR-1",
            issue_datetime=datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc),
            type_code="IN",
            sender=Flux10Party("0042", "0238", "PA", "WK"),
            issuer=Flux10Party("123456782", "0002", "Seller", "SE"),
        ),
        transaction_period=Flux10Period(date(2026, 11, 1), date(2026, 11, 30)),
        invoices=[
            Flux10Invoice(
                id="INV-1",
                issue_date=date(2026, 11, 3),
                type_code="380",
                currency="EUR",
                seller_id="123456782",
                seller_id_scheme="0002",
                seller_country="FR",
                tax_exclusive_amount=Decimal("100"),
                tax_amount=Decimal("20"),
                tax_subtotals=[
                    Flux10RateTotal(Decimal("20"), Decimal("100"), Decimal("20"), category_code="S")
                ],
                business_process_id="S1",
                business_process_type_id="",
            )
        ],
        payment_period=Flux10Period(date(2026, 11, 1), date(2026, 11, 30)),
    )
    xml = to_flux10_xml(report)
    assert b"<Invoice>" in xml
    assert b"<ID>INV-1</ID>" in xml
    assert b"<PaymentsReport>" in xml


def test_flux10_invoice_serialization_passes_bundled_xsd():
    report = Flux10Report(
        document=Flux10Document(
            id="TR-XSD-1",
            issue_datetime=datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc),
            type_code="IN",
            sender=Flux10Party("0042", "0238", "PA", "WK"),
            issuer=Flux10Party("123456782", "0002", "Seller", "SE"),
        ),
        transaction_period=Flux10Period(date(2026, 11, 1), date(2026, 11, 30)),
        invoices=[
            Flux10Invoice(
                id="INV-XSD-1",
                issue_date=date(2026, 11, 3),
                type_code="380",
                currency="EUR",
                seller_id="123456782",
                seller_id_scheme="0002",
                seller_country="FR",
                tax_exclusive_amount=Decimal("100"),
                tax_amount=Decimal("20"),
                tax_subtotals=[
                    Flux10RateTotal(
                        Decimal("20"), Decimal("100"), Decimal("20"),
                        category_code="S",
                    )
                ],
                business_process_id="S1",
                business_process_type_id="S",
            )
        ],
    )
    errors = validate_flux10_xml(to_flux10_xml(report))
    assert errors == []



def test_flux10_business_rules_require_period_for_transaction_blocks():
    report = Flux10Report(
        document=Flux10Document(
            id="TR-BR-8",
            issue_datetime=datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc),
            type_code="IN",
            sender=Flux10Party("0042", "0238", "PA", "WK"),
            issuer=Flux10Party("123456782", "0002", "Seller", "SE"),
        ),
        transactions=[
            Flux10TransactionTotals(
                date=date(2026, 11, 4), currency="EUR", category_code="TLB1",
                tax_exclusive_amount=Decimal("50"), tax_total=Decimal("10"),
            )
        ],
    )
    errors = validate_flux10_business_rules(report)
    assert any(error.startswith("BR-F10-012") for error in errors)


def test_flux10_business_rules_reject_invalid_payment_subtotals():
    report = Flux10Report(
        document=Flux10Document(
            id="TR-BR-9",
            issue_datetime=datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc),
            type_code="IN",
            sender=Flux10Party("0042", "0238", "PA", "WK"),
            issuer=Flux10Party("123456782", "0002", "Seller", "SE"),
        ),
        payment_period=Flux10Period(date(2026, 11, 1), date(2026, 11, 30)),
        transaction_payments=[
            Flux10Payment(
                date=date(2026, 11, 10),
                subtotals=[
                    # Duplicate rate and invalid rate are deliberately separate checks.
                    # The negative amount also violates the payment amount invariant.
                    Flux10PaymentSubtotal(Decimal("20"), "EUR", Decimal("10")),
                    Flux10PaymentSubtotal(Decimal("20"), "EUR", Decimal("-1")),
                    Flux10PaymentSubtotal(Decimal("101"), "", Decimal("2")),
                ],
            )
        ],
    )
    errors = validate_flux10_business_rules(report)
    assert any(error.startswith("BR-F10-062") for error in errors)
    assert any(error.startswith("BR-F10-061") for error in errors)
    assert any(error.startswith("BR-F10-063") for error in errors)
    assert any(error.startswith("BR-F10-064") for error in errors)


from tassili.e_reporting_flux10_business_rules import (
    is_valid_flux10_business_rules,
    validate_flux10_business_rules,
)


def test_flux10_business_rules_accept_consistent_transaction_report():
    report = Flux10Report(
        document=Flux10Document(
            id="TR-BR-1",
            issue_datetime=datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc),
            type_code="IN",
            sender=Flux10Party("0042", "0238", "PA", "WK"),
            issuer=Flux10Party("123456782", "0002", "Seller", "SE"),
        ),
        transaction_period=Flux10Period(date(2026, 11, 1), date(2026, 11, 30)),
        invoices=[
            Flux10Invoice(
                id="INV-BR-1",
                issue_date=date(2026, 11, 3),
                type_code="380",
                currency="EUR",
                seller_id="123456782",
                seller_id_scheme="0002",
                seller_country="FR",
                buyer_id="EU-1",
                buyer_country="DE",
                tax_exclusive_amount=Decimal("100"),
                tax_amount=Decimal("20"),
                tax_subtotals=[Flux10RateTotal(Decimal("20"), Decimal("100"), Decimal("20"))],
                business_process_id="S1",
                business_process_type_id="S",
            )
        ],
    )
    assert validate_flux10_business_rules(report) == []
    assert is_valid_flux10_business_rules(report)


def test_flux10_business_rules_reject_mismatched_tax_totals():
    report = Flux10Report(
        document=Flux10Document(
            id="TR-BR-2",
            issue_datetime=datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc),
            type_code="IN",
            sender=Flux10Party("0042", "0238", "PA", "WK"),
            issuer=Flux10Party("123456782", "0002", "Seller", "SE"),
        ),
        transaction_period=Flux10Period(date(2026, 11, 1), date(2026, 11, 30)),
        transactions=[
            Flux10TransactionTotals(
                date=date(2026, 11, 30),
                currency="EUR",
                category_code="TLB1",
                tax_exclusive_amount=Decimal("100"),
                tax_total=Decimal("20"),
                tax_subtotals=[Flux10RateTotal(Decimal("20"), Decimal("90"), Decimal("18"))],
            )
        ],
    )
    errors = validate_flux10_business_rules(report)
    assert any(error.startswith("BR-F10-041") for error in errors)
    assert any(error.startswith("BR-F10-042") for error in errors)
    assert not is_valid_flux10_business_rules(report)


def test_flux10_business_rules_allow_transaction_blocks_together():
    report = Flux10Report(
        document=Flux10Document(
            id="TR-BR-4",
            issue_datetime=datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc),
            type_code="IN",
            sender=Flux10Party("0042", "0238", "PA", "WK"),
            issuer=Flux10Party("123456782", "0002", "Seller", "SE"),
        ),
        transaction_period=Flux10Period(date(2026, 11, 1), date(2026, 11, 30)),
        invoices=[
            Flux10Invoice(
                id="INV-BR-4",
                issue_date=date(2026, 11, 3),
                type_code="380",
                currency="EUR",
                seller_id="123456782",
                seller_country="FR",
                buyer_id="EU-1",
                buyer_country="DE",
                tax_exclusive_amount=Decimal("100"),
                tax_amount=Decimal("20"),
                tax_subtotals=[Flux10RateTotal(Decimal("20"), Decimal("100"), Decimal("20"))],
            )
        ],
        transactions=[
            Flux10TransactionTotals(
                date=date(2026, 11, 4),
                currency="EUR",
                category_code="TLB1",
                tax_exclusive_amount=Decimal("50"),
                tax_total=Decimal("10"),
                tax_subtotals=[Flux10RateTotal(Decimal("20"), Decimal("50"), Decimal("10"))],
            )
        ],
    )
    assert validate_flux10_business_rules(report) == []


def test_flux10_business_rules_allow_payment_blocks_together():
    report = Flux10Report(
        document=Flux10Document(
            id="TR-BR-5",
            issue_datetime=datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc),
            type_code="IN",
            sender=Flux10Party("0042", "0238", "PA", "WK"),
            issuer=Flux10Party("123456782", "0002", "Seller", "SE"),
        ),
        payment_period=Flux10Period(date(2026, 11, 1), date(2026, 11, 30)),
        invoice_payments=[
            Flux10InvoicePayment(
                "INV-1",
                date(2026, 11, 3),
                Flux10Payment(date(2026, 11, 10)),
            )
        ],
        transaction_payments=[Flux10Payment(date(2026, 11, 11))],
    )
    assert validate_flux10_business_rules(report) == []


def test_flux10_business_rules_accept_rectificative_report_type():
    report = Flux10Report(
        document=Flux10Document(
            id="TR-BR-6",
            issue_datetime=datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc),
            type_code="RE",
            sender=Flux10Party("0042", "0238", "PA", "WK"),
            issuer=Flux10Party("123456782", "0002", "Seller", "SE"),
        )
    )
    assert validate_flux10_business_rules(report) == []


def test_flux10_business_rules_reject_duplicate_daily_transactions():
    report = Flux10Report(
        document=Flux10Document(
            id="TR-BR-7",
            issue_datetime=datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc),
            type_code="IN",
            sender=Flux10Party("0042", "0238", "PA", "WK"),
            issuer=Flux10Party("123456782", "0002", "Seller", "SE"),
        ),
        transaction_period=Flux10Period(date(2026, 11, 1), date(2026, 11, 30)),
        transactions=[
            Flux10TransactionTotals(
                date=date(2026, 11, 4), currency="EUR", category_code="TLB1",
                tax_exclusive_amount=Decimal("50"), tax_total=Decimal("10"),
            ),
            Flux10TransactionTotals(
                date=date(2026, 11, 4), currency="EUR", category_code="TLB2",
                tax_exclusive_amount=Decimal("20"), tax_total=Decimal("4"),
            ),
        ],
    )
    errors = validate_flux10_business_rules(report)
    assert any(error.startswith("BR-F10-044") for error in errors)


def test_flux10_business_rules_reject_mixed_transaction_and_payment_blocks():
    report = Flux10Report(
        document=Flux10Document(
            id="TR-BR-3",
            issue_datetime=datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc),
            type_code="IN",
            sender=Flux10Party("0042", "0238", "PA", "WK"),
            issuer=Flux10Party("123456782", "0002", "Seller", "SE"),
        ),
        transaction_period=Flux10Period(date(2026, 11, 1), date(2026, 11, 30)),
        transactions=[
            Flux10TransactionTotals(
                date=date(2026, 11, 30), currency="EUR", category_code="TLB1",
                tax_exclusive_amount=Decimal("100"), tax_total=Decimal("20"),
            )
        ],
        payment_period=Flux10Period(date(2026, 11, 1), date(2026, 11, 30)),
        transaction_payments=[Flux10Payment(date(2026, 11, 30))],
        invoice_payments=[Flux10InvoicePayment("INV-1", date(2026, 11, 3), Flux10Payment(date(2026, 11, 30)))],
    )
    errors = validate_flux10_business_rules(report)
    assert any(error.startswith("BR-F10-020") for error in errors)


def test_flux10_business_rules_reject_ineligible_payment_operations():
    report = Flux10Report(
        document=Flux10Document(
            id="TR-BR-10",
            issue_datetime=datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc),
            type_code="IN",
            sender=Flux10Party("0042", "0238", "PA", "WK"),
            issuer=Flux10Party("123456782", "0002", "Seller", "SE"),
        ),
        payment_period=Flux10Period(date(2026, 11, 1), date(2026, 11, 30)),
        transaction_payments=[
            Flux10Payment(
                date=date(2026, 11, 10),
                vat_due_on_payment=False,
                reverse_charge=True,
                is_service=False,
            )
        ],
    )
    errors = validate_flux10_business_rules(report)
    assert any(error.startswith("BR-F10-065") for error in errors)
    assert any(error.startswith("BR-F10-066") for error in errors)
    assert any(error.startswith("BR-F10-067") for error in errors)


def test_flux10_business_rules_allow_payment_when_eligibility_is_unknown():
    report = Flux10Report(
        document=Flux10Document(
            id="TR-BR-11",
            issue_datetime=datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc),
            type_code="IN",
            sender=Flux10Party("0042", "0238", "PA", "WK"),
            issuer=Flux10Party("123456782", "0002", "Seller", "SE"),
        ),
        payment_period=Flux10Period(date(2026, 11, 1), date(2026, 11, 30)),
        transaction_payments=[
            Flux10Payment(date=date(2026, 11, 10))
        ],
    )
    assert validate_flux10_business_rules(report) == []
