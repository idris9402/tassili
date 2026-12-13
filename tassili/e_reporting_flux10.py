"""French e-reporting Flux 10 XML model and serializer.

This module follows the public Flux 10 schema vocabulary used by the French
reform (Report/TB-0, ReportDocument/TB-1, TransactionsReport/TB-2 and
PaymentsReport/TB-3). It is deliberately separate from the earlier Tassili
semantic XML format.

The official v3.2 XSD package remains the authority for final validation.
This module does not claim PDP/PA registration or direct PPF submission.
"""

from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import List, Optional
from xml.etree.ElementTree import Element, SubElement, tostring


def _text(parent, name: str, value: object, *, required: bool = False, **attrs):
    if value is None or (not required and value == ""):
        return None
    node = SubElement(parent, name, {k: str(v) for k, v in attrs.items()})
    node.text = str(value)
    return node


def _date(value: Optional[date]) -> str:
    return value.strftime("%Y%m%d") if value else ""


def _datetime(value: Optional[datetime]) -> str:
    if value is None:
        return ""
    # Flux 10 uses a timezone-less YYYYMMDDHHMMSS representation.
    value = value.astimezone(timezone.utc)
    return value.strftime("%Y%m%d%H%M%S")


def _decimal(value: Decimal) -> str:
    return str(Decimal(str(value)))


@dataclass
class Flux10Party:
    id: str
    scheme_id: str
    name: str
    role_code: str
    uri: str = ""


@dataclass
class Flux10Document:
    id: str
    issue_datetime: datetime
    type_code: str
    sender: Flux10Party
    issuer: Flux10Party
    name: str = ""


@dataclass
class Flux10Period:
    start: date
    end: date


@dataclass
class Flux10RateTotal:
    rate: Decimal
    taxable_amount: Decimal
    tax_total: Decimal
    category_code: str = ""
    exemption_reason: str = ""
    exemption_reason_code: str = ""


@dataclass
class Flux10TransactionTotals:
    date: date
    currency: str
    category_code: str
    tax_exclusive_amount: Decimal
    tax_total: Decimal
    tax_due_date_type_code: str = ""
    transaction_count: Optional[int] = None
    tax_subtotals: List[Flux10RateTotal] = field(default_factory=list)


@dataclass
class Flux10Invoice:
    id: str
    issue_date: date
    type_code: str
    currency: str
    seller_id: str
    seller_id_scheme: str = ""
    seller_vat_id: str = ""
    seller_vat_scheme: str = ""
    seller_country: str = ""
    buyer_id: str = ""
    buyer_id_scheme: str = ""
    buyer_vat_id: str = ""
    buyer_vat_scheme: str = ""
    buyer_country: str = ""
    due_date: Optional[date] = None
    tax_due_date_type_code: str = ""
    business_process_id: str = ""
    business_process_type_id: str = ""
    tax_exclusive_amount: Decimal = Decimal("0")
    tax_amount: Decimal = Decimal("0")
    tax_currency: str = ""
    tax_subtotals: List[Flux10RateTotal] = field(default_factory=list)


@dataclass
class Flux10PaymentSubtotal:
    rate: Decimal
    currency: str
    amount: Decimal


@dataclass
class Flux10Payment:
    date: date
    subtotals: List[Flux10PaymentSubtotal] = field(default_factory=list)
    # Eligibility inputs used by business-rule validation. These are semantic
    # validation hints and are intentionally not serialized into Flux 10 XML.
    vat_due_on_payment: Optional[bool] = None
    reverse_charge: Optional[bool] = None
    is_service: Optional[bool] = None


@dataclass
class Flux10InvoicePayment:
    invoice_id: str
    issue_date: date
    payment: Flux10Payment


@dataclass
class Flux10Report:
    document: Flux10Document
    transaction_period: Optional[Flux10Period] = None
    invoices: List[Flux10Invoice] = field(default_factory=list)
    transactions: List[Flux10TransactionTotals] = field(default_factory=list)
    payment_period: Optional[Flux10Period] = None
    invoice_payments: List[Flux10InvoicePayment] = field(default_factory=list)
    transaction_payments: List[Flux10Payment] = field(default_factory=list)


def _party(parent, name: str, party: Flux10Party) -> None:
    node = SubElement(parent, name)
    _text(node, "Id", party.id, required=True, schemeId=party.scheme_id)
    _text(node, "Name", party.name, required=True)
    _text(node, "RoleCode", party.role_code, required=True)
    if party.uri:
        communication = SubElement(node, "URIUniversalCommunication")
        _text(communication, "URIID", party.uri, required=True)


def _period(parent, name: str, period: Flux10Period) -> None:
    node = SubElement(parent, name)
    _text(node, "StartDate", _date(period.start), required=True)
    _text(node, "EndDate", _date(period.end), required=True)


def _tax_subtotals(parent, subtotals: List[Flux10RateTotal]) -> None:
    for item in subtotals:
        node = SubElement(parent, "TaxSubtotal")
        _text(node, "TaxPercent", _decimal(item.rate), required=True)
        _text(node, "TaxableAmount", _decimal(item.taxable_amount), required=True)
        _text(node, "TaxTotal", _decimal(item.tax_total), required=True)


def _invoice_tax_subtotals(parent, subtotals: List[Flux10RateTotal]) -> None:
    for item in subtotals:
        node = SubElement(parent, "TaxSubTotal")
        _text(node, "TaxableAmount", _decimal(item.taxable_amount), required=True)
        _text(node, "TaxAmount", _decimal(item.tax_total), required=True)
        category = SubElement(node, "TaxCategory")
        _text(category, "Code", item.category_code)
        _text(category, "Percent", _decimal(item.rate), required=True)
        _text(category, "TaxExemptionReason", item.exemption_reason)
        _text(category, "TaxExemptionReasonCode", item.exemption_reason_code)


def _invoice(parent, invoice: Flux10Invoice) -> None:
    node = SubElement(parent, "Invoice")
    _text(node, "ID", invoice.id, required=True)
    _text(node, "IssueDate", _date(invoice.issue_date), required=True)
    _text(node, "TypeCode", invoice.type_code, required=True)
    _text(node, "CurrencyCode", invoice.currency, required=True)
    _text(node, "DueDate", _date(invoice.due_date))
    _text(node, "TaxDueDateTypeCode", invoice.tax_due_date_type_code)

    business = SubElement(node, "BusinessProcess")
    _text(business, "ID", invoice.business_process_id, required=True)
    _text(business, "TypeID", invoice.business_process_type_id, required=True)

    seller = SubElement(node, "Seller")
    _text(seller, "CompanyId", invoice.seller_id, required=True, schemeId=invoice.seller_id_scheme)
    if invoice.seller_vat_id:
        _text(seller, "TaxRegistrationId", invoice.seller_vat_id,
              qualifyingId=invoice.seller_vat_scheme)
    if invoice.seller_country:
        address = SubElement(seller, "PostalAddress")
        _text(address, "CountryId", invoice.seller_country, required=True)

    if invoice.buyer_id or invoice.buyer_vat_id or invoice.buyer_country:
        buyer = SubElement(node, "Buyer")
        _text(buyer, "CompanyId", invoice.buyer_id,
              schemeId=invoice.buyer_id_scheme)
        if invoice.buyer_vat_id:
            _text(buyer, "TaxRegistrationId", invoice.buyer_vat_id,
                  qualifyingId=invoice.buyer_vat_scheme)
        if invoice.buyer_country:
            address = SubElement(buyer, "PostalAddress")
            _text(address, "CountryId", invoice.buyer_country, required=True)

    monetary = SubElement(node, "MonetaryTotal")
    _text(monetary, "TaxExclusiveAmount", _decimal(invoice.tax_exclusive_amount),
          required=True)
    _text(monetary, "TaxAmount", _decimal(invoice.tax_amount),
          required=True, CurrencyCode=invoice.tax_currency or invoice.currency)
    _invoice_tax_subtotals(node, invoice.tax_subtotals)


def _transactions(parent, report: Flux10Report) -> None:
    node = SubElement(parent, "TransactionsReport")
    if report.transaction_period:
        _period(node, "ReportPeriod", report.transaction_period)
    for invoice in report.invoices:
        _invoice(node, invoice)
    for item in report.transactions:
        tx = SubElement(node, "Transactions")
        _text(tx, "Date", _date(item.date), required=True)
        _text(tx, "TransactionsCurrency", item.currency, required=True)
        _text(tx, "TaxDueDateTypeCode", item.tax_due_date_type_code)
        _text(tx, "CategoryCode", item.category_code, required=True)
        _text(tx, "TaxExclusiveAmount", _decimal(item.tax_exclusive_amount),
              required=True)
        _text(tx, "TaxTotal", _decimal(item.tax_total), required=True)
        if item.transaction_count is not None:
            _text(tx, "TransactionsCount", item.transaction_count, required=True)
        _tax_subtotals(tx, item.tax_subtotals)


def _payments(parent, report: Flux10Report) -> None:
    node = SubElement(parent, "PaymentsReport")
    if report.payment_period:
        _period(node, "ReportPeriod", report.payment_period)
    for item in report.invoice_payments:
        inv = SubElement(node, "Invoice")
        _text(inv, "InvoiceID", item.invoice_id, required=True)
        _text(inv, "IssueDate", _date(item.issue_date), required=True)
        _payment(inv, item.payment)
    for payment in report.transaction_payments:
        tx = SubElement(node, "Transactions")
        _payment(tx, payment)


def _payment(parent, payment: Flux10Payment) -> None:
    node = SubElement(parent, "Payment")
    _text(node, "Date", _date(payment.date), required=True)
    for subtotal in payment.subtotals:
        item = SubElement(node, "SubTotals")
        _text(item, "TaxPercent", _decimal(subtotal.rate), required=True)
        _text(item, "CurrencyCode", subtotal.currency)
        _text(item, "Amount", _decimal(subtotal.amount), required=True)


def to_flux10_xml(report: Flux10Report, *, indent: bool = True) -> bytes:
    """Serialize a Flux 10 report using the official element vocabulary."""
    root = Element("Report")
    document = SubElement(root, "ReportDocument")
    _text(document, "Id", report.document.id, required=True)
    if report.document.name:
        _text(document, "Name", report.document.name)
    issue = SubElement(document, "IssueDateTime")
    _text(issue, "DateTimeString", _datetime(report.document.issue_datetime),
          required=True)
    _text(document, "TypeCode", report.document.type_code, required=True)
    _party(document, "Sender", report.document.sender)
    _party(document, "Issuer", report.document.issuer)

    if report.transaction_period or report.invoices or report.transactions:
        _transactions(root, report)
    if report.payment_period or report.invoice_payments or report.transaction_payments:
        _payments(root, report)

    if indent:
        import xml.etree.ElementTree as ET
        ET.indent(root)
    return tostring(root, encoding="utf-8", xml_declaration=True)


def is_flux10_xml(data: bytes) -> bool:
    """Return True when the XML root is the Flux 10 no-namespace Report."""
    import xml.etree.ElementTree as ET
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        return False
    return root.tag == "Report"
