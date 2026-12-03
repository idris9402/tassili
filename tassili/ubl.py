"""Generate OASIS UBL 2.1 Invoice / CreditNote XML.

* :func:`to_ubl`    — UBL 2.1 with the EN 16931 customization id.
* :func:`to_peppol` — same document with the Peppol BIS Billing 3.0 customization
  and profile ids (adds ``cbc:ProfileID``).

Element order follows the UBL 2.1 schema sequence (the XSD is order-sensitive).
Credit notes use the ``CreditNote`` root with ``CreditNoteLine`` / ``CreditedQuantity``;
amounts stay positive, as in EN 16931.
"""
import xml.etree.ElementTree as ET
from decimal import Decimal

from .model import EXEMPT_CATEGORIES, Invoice, Party

NS_INVOICE = "urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
NS_CREDIT = "urn:oasis:names:specification:ubl:schema:xsd:CreditNote-2"
NS_CAC = "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
NS_CBC = "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"

CUSTOMIZATION_EN16931 = "urn:cen.eu:en16931:2017"
CUSTOMIZATION_PEPPOL = "urn:cen.eu:en16931:2017#compliant#urn:fdc:peppol.eu:2017:poacc:billing:3.0"
PROFILE_PEPPOL = "urn:fdc:peppol.eu:2017:poacc:billing:01:1.0"

ET.register_namespace("cac", NS_CAC)
ET.register_namespace("cbc", NS_CBC)


def _cac(t):
    return f"{{{NS_CAC}}}{t}"


def _cbc(t):
    return f"{{{NS_CBC}}}{t}"


def _add(parent, qname, text=None, **attrs):
    e = ET.SubElement(parent, qname, {k: str(v) for k, v in attrs.items()})
    if text is not None:
        e.text = text if isinstance(text, str) else _num(text)
    return e


def _num(v) -> str:
    return format(v, "f") if isinstance(v, Decimal) else str(v)


def _pct(rate) -> str:
    return f"{Decimal(rate):.2f}"


def _party(parent, wrapper: str, p: Party):
    w = _add(parent, _cac(wrapper))
    party = _add(w, _cac("Party"))
    ep = p.endpoint
    if ep:
        _add(party, _cbc("EndpointID"), ep[0], schemeID=ep[1])
    _add(_add(party, _cac("PartyName")), _cbc("Name"), p.name)
    addr = _add(party, _cac("PostalAddress"))
    if p.address:
        _add(addr, _cbc("StreetName"), p.address)
    if p.city:
        _add(addr, _cbc("CityName"), p.city)
    if p.postcode:
        _add(addr, _cbc("PostalZone"), p.postcode)
    _add(_add(addr, _cac("Country")), _cbc("IdentificationCode"), p.country)
    if p.vat_id:
        pts = _add(party, _cac("PartyTaxScheme"))
        _add(pts, _cbc("CompanyID"), p.vat_id)
        _add(_add(pts, _cac("TaxScheme")), _cbc("ID"), "VAT")
    ple = _add(party, _cac("PartyLegalEntity"))
    _add(ple, _cbc("RegistrationName"), p.name)
    legal = p.legal_identifier
    if legal:
        _add(ple, _cbc("CompanyID"), legal[0], **({"schemeID": legal[1]} if legal[1] else {}))


def _tax_category(parent, tag: str, cat: str, rate, inv: Invoice, with_reason: bool = False):
    tc = _add(parent, _cac(tag))
    _add(tc, _cbc("ID"), cat)
    if cat != "O":
        _add(tc, _cbc("Percent"), _pct(rate))
    if with_reason and cat in EXEMPT_CATEGORIES:
        if inv.exemption_reason_code:
            _add(tc, _cbc("TaxExemptionReasonCode"), inv.exemption_reason_code)
        if inv.exemption_reason:
            _add(tc, _cbc("TaxExemptionReason"), inv.exemption_reason)
    _add(_add(tc, _cac("TaxScheme")), _cbc("ID"), "VAT")


def _build(inv: Invoice, customization: str, profile=None) -> bytes:
    credit = inv.is_credit_note
    ns_root = NS_CREDIT if credit else NS_INVOICE
    ET.register_namespace("", ns_root)
    root = ET.Element(f"{{{ns_root}}}{'CreditNote' if credit else 'Invoice'}")
    cur = inv.currency

    _add(root, _cbc("CustomizationID"), customization)
    if profile:
        _add(root, _cbc("ProfileID"), profile)
    _add(root, _cbc("ID"), inv.number)
    _add(root, _cbc("IssueDate"), inv.issue_date.isoformat())
    if inv.due_date and not credit:
        _add(root, _cbc("DueDate"), inv.due_date.isoformat())
    _add(root, _cbc("CreditNoteTypeCode" if credit else "InvoiceTypeCode"), inv.type_code)
    if inv.note:
        _add(root, _cbc("Note"), inv.note)
    _add(root, _cbc("DocumentCurrencyCode"), cur)
    if inv.buyer_reference:
        _add(root, _cbc("BuyerReference"), inv.buyer_reference)
    if inv.order_reference:
        _add(_add(root, _cac("OrderReference")), _cbc("ID"), inv.order_reference)
    if inv.preceding_invoice:
        ref = _add(_add(root, _cac("BillingReference")), _cac("InvoiceDocumentReference"))
        _add(ref, _cbc("ID"), inv.preceding_invoice)

    _party(root, "AccountingSupplierParty", inv.seller)
    _party(root, "AccountingCustomerParty", inv.buyer)

    if inv.delivery_date:
        _add(_add(root, _cac("Delivery")), _cbc("ActualDeliveryDate"), inv.delivery_date.isoformat())

    if inv.payment_iban or (credit and inv.due_date):
        pm = _add(root, _cac("PaymentMeans"))
        _add(pm, _cbc("PaymentMeansCode"), inv.payment_means_code)
        if credit and inv.due_date:
            _add(pm, _cbc("PaymentDueDate"), inv.due_date.isoformat())
        if inv.payment_iban:
            _add(_add(pm, _cac("PayeeFinancialAccount")), _cbc("ID"), inv.payment_iban.replace(" ", ""))
    if inv.payment_terms:
        _add(_add(root, _cac("PaymentTerms")), _cbc("Note"), inv.payment_terms)

    tt = _add(root, _cac("TaxTotal"))
    _add(tt, _cbc("TaxAmount"), inv.total_vat, currencyID=cur)
    for (cat, rate), g in inv.vat_breakdown().items():
        sub = _add(tt, _cac("TaxSubtotal"))
        _add(sub, _cbc("TaxableAmount"), g["base"], currencyID=cur)
        _add(sub, _cbc("TaxAmount"), g["tax"], currencyID=cur)
        _tax_category(sub, "TaxCategory", cat, rate, inv, with_reason=True)

    lm = _add(root, _cac("LegalMonetaryTotal"))
    _add(lm, _cbc("LineExtensionAmount"), inv.total_net, currencyID=cur)
    _add(lm, _cbc("TaxExclusiveAmount"), inv.total_net, currencyID=cur)
    _add(lm, _cbc("TaxInclusiveAmount"), inv.total_gross, currencyID=cur)
    _add(lm, _cbc("PayableAmount"), inv.total_gross, currencyID=cur)

    line_tag, qty_tag = ("CreditNoteLine", "CreditedQuantity") if credit else ("InvoiceLine", "InvoicedQuantity")
    for i, ln in enumerate(inv.lines, 1):
        el = _add(root, _cac(line_tag))
        _add(el, _cbc("ID"), str(ln.id or i))
        _add(el, _cbc(qty_tag), ln.quantity, unitCode=ln.unit)
        _add(el, _cbc("LineExtensionAmount"), ln.net, currencyID=cur)
        item = _add(el, _cac("Item"))
        _add(item, _cbc("Name"), ln.description)
        _tax_category(item, "ClassifiedTaxCategory", ln.vat_category, ln.vat_rate, inv)
        _add(_add(el, _cac("Price")), _cbc("PriceAmount"), ln.unit_price, currencyID=cur)

    ET.indent(root)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def to_ubl(inv: Invoice) -> bytes:
    """UBL 2.1 Invoice or CreditNote (EN 16931 customization)."""
    return _build(inv, CUSTOMIZATION_EN16931)


def to_peppol(inv: Invoice) -> bytes:
    """UBL 2.1 for Peppol BIS Billing 3.0 (validate first with ``profile="peppol"``)."""
    return _build(inv, CUSTOMIZATION_PEPPOL, PROFILE_PEPPOL)
