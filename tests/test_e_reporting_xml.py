from datetime import date
from xml.etree import ElementTree as ET

from tassili.e_reporting import (
    B2CAggregate,
    InternationalTransaction,
    PaymentAmount,
    PaymentReport,
    VatAmount,
)
from tassili.e_reporting_xml import (
    to_b2c_xml,
    to_international_transaction_xml,
    to_payment_xml,
)


NS = {"t": "urn:tassili:french-e-reporting:2026"}


def test_b2c_xml_contains_daily_vat_breakdown():
    report = B2CAggregate(
        "123456789",
        "2026-12",
        date(2026, 12, 1),
        "GOODS",
        vat=[VatAmount(20, 100, 20)],
        transaction_count=4,
        currency="USD",
        foreign_vat_due_eur=5,
    )
    root = ET.fromstring(to_b2c_xml(report))
    assert root.tag == "{urn:tassili:french-e-reporting:2026}B2CAggregate"
    assert root.findtext("t:ReportingSIREN", namespaces=NS) == "123456789"
    assert root.findtext("t:TransactionDate", namespaces=NS) == "2026-12-01"
    assert root.findtext("t:VATBreakdown/t:VATAmount/t:Rate", namespaces=NS) == "20.00"
    assert root.findtext("t:VATBreakdown/t:VATAmount/t:TaxableBaseEUR", namespaces=NS) == "100.00"


def test_international_xml_contains_core_fields():
    report = InternationalTransaction(
        reporting_siren="123456789",
        invoice_number="INV-1",
        invoice_date=date(2026, 12, 1),
        supplier_country="FR",
        customer_country="BE",
        foreign_party_id="BE0123456789",
        category="SERVICES",
        currency="EUR",
        vat=[VatAmount(20, 100, 20)],
        total_net=100,
        total_vat=20,
        delivery_date=date(2026, 12, 2),
    )
    root = ET.fromstring(to_international_transaction_xml(report))
    assert root.findtext("t:InvoiceNumber", namespaces=NS) == "INV-1"
    assert root.findtext("t:CustomerCountry", namespaces=NS) == "BE"
    assert root.findtext("t:DeliveryDate", namespaces=NS) == "2026-12-02"


def test_payment_xml_contains_effective_date_and_amount_by_rate():
    report = PaymentReport(
        "123456789",
        "2026-12",
        invoice_number="INV-1",
        payment_date=date(2026, 12, 5),
        amounts=[PaymentAmount(20, 60)],
    )
    root = ET.fromstring(to_payment_xml(report))
    assert root.findtext("t:EffectivePaymentDate", namespaces=NS) == "2026-12-05"
    assert root.findtext("t:PaymentAmounts/t:PaymentAmount/t:VATRate", namespaces=NS) == "20.00"
    assert root.findtext("t:PaymentAmounts/t:PaymentAmount/t:CollectedAmountEUR", namespaces=NS) == "60.00"


def test_xml_is_utf8_with_declaration():
    report = PaymentReport(
        "123456789", "2026-12", payment_date=date(2026, 12, 5),
        amounts=[PaymentAmount(20, 10)],
    )
    xml = to_payment_xml(report)
    assert xml.startswith(b"<?xml version='1.0' encoding='utf-8'?>")
