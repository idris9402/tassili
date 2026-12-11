"""Structured XML serialization for the French e-reporting data layer.

The XML produced here is Tassili's stable semantic interchange format. It is
intentionally not presented as the DGFiP submission XSD: official external
specifications are versioned separately and the administration-facing XML
must be validated against the applicable specification before transmission.
"""

from decimal import Decimal
from xml.etree.ElementTree import Element, SubElement, tostring

from .e_reporting import (
    B2CAggregate,
    InternationalTransaction,
    PaymentReport,
    VatAmount,
)

ROOT_VERSION = "2026"
NS = "urn:tassili:french-e-reporting:2026"


def _e(parent, name, text=None, **attrs):
    node = SubElement(parent, f"{{{NS}}}{name}", {k: str(v) for k, v in attrs.items()})
    if text is not None:
        node.text = str(text)
    return node


def _money(value) -> str:
    return f"{Decimal(str(value)):.2f}"


def _vat(parent, amount: VatAmount, *, payment: bool = False) -> None:
    node = _e(parent, "PaymentAmount" if payment else "VATAmount")
    _e(node, "Rate", _money(amount.rate))
    if payment:
        _e(node, "CollectedAmountEUR", _money(amount.tax_amount))
    else:
        _e(node, "TaxableBaseEUR", _money(amount.taxable_base))
        _e(node, "TaxAmountEUR", _money(amount.tax_amount))


def _root(name: str):
    return Element(
        f"{{{NS}}}{name}",
        {"version": ROOT_VERSION, "format": "tassili-semantic"},
    )


def _bytes(root) -> bytes:
    ET = __import__("xml.etree.ElementTree", fromlist=["register_namespace"])
    ET.register_namespace("", NS)
    ET.indent(root)
    return tostring(root, encoding="utf-8", xml_declaration=True)


def to_b2c_xml(report: B2CAggregate) -> bytes:
    """Serialize one B2C daily aggregate to Tassili semantic XML."""
    root = _root("B2CAggregate")
    _e(root, "ReportingSIREN", report.reporting_siren)
    _e(root, "ReportingPeriod", report.period)
    _e(root, "TransactionDate", report.day.isoformat())
    _e(root, "VATOnDebits", str(report.vat_on_debits).lower())
    _e(root, "Category", report.category)

    vat = _e(root, "VATBreakdown")
    for amount in report.vat:
        _vat(vat, amount)

    if report.foreign_vat_due_eur is not None:
        _e(root, "ForeignVATDueEUR", _money(report.foreign_vat_due_eur))
    if report.currency is not None:
        _e(root, "Currency", report.currency.upper())
    if report.transaction_count is not None:
        _e(root, "TransactionCount", report.transaction_count)
    if report.invoice_number is not None:
        _e(root, "InvoiceNumber", report.invoice_number)
    return _bytes(root)


def to_international_transaction_xml(report: InternationalTransaction) -> bytes:
    """Serialize one international transaction to Tassili semantic XML."""
    root = _root("InternationalTransaction")
    _e(root, "ReportingSIREN", report.reporting_siren)
    _e(root, "InvoiceNumber", report.invoice_number)
    _e(root, "InvoiceDate", report.invoice_date.isoformat())
    _e(root, "SupplierCountry", report.supplier_country.upper())
    _e(root, "CustomerCountry", report.customer_country.upper())
    _e(root, "ForeignPartyID", report.foreign_party_id)
    _e(root, "Category", report.category)
    _e(root, "Currency", report.currency.upper())
    _e(root, "VATOnDebits", str(report.vat_on_debits).lower())
    _e(root, "TotalNetEUR", _money(report.total_net))
    _e(root, "TotalVATEUR", _money(report.total_vat))

    vat = _e(root, "VATBreakdown")
    for amount in report.vat:
        _vat(vat, amount)

    optional = (
        ("SupplierVATID", report.supplier_vat_id),
        ("CustomerVATID", report.customer_vat_id),
        ("RepresentativeVATID", report.representative_vat_id),
        ("CorrectedInvoiceNumber", report.corrected_invoice_number),
        ("DeliveryDate", report.delivery_date.isoformat() if report.delivery_date else None),
        ("AdvancePaymentDate", report.advance_payment_date.isoformat() if report.advance_payment_date else None),
        ("ExemptionReason", report.exemption_reason),
    )
    for name, value in optional:
        if value is not None:
            _e(root, name, value)
    return _bytes(root)


def to_payment_xml(report: PaymentReport) -> bytes:
    """Serialize payment e-reporting data to Tassili semantic XML."""
    root = _root("PaymentReport")
    _e(root, "ReportingSIREN", report.reporting_siren)
    _e(root, "ReportingPeriod", report.period)
    if report.invoice_number is not None:
        _e(root, "InvoiceNumber", report.invoice_number)
    if report.payment_date is not None:
        _e(root, "EffectivePaymentDate", report.payment_date.isoformat())

    amounts = _e(root, "PaymentAmounts")
    for amount in report.amounts:
        node = _e(amounts, "PaymentAmount")
        _e(node, "VATRate", _money(amount.rate))
        _e(node, "CollectedAmountEUR", _money(amount.amount))
    return _bytes(root)
