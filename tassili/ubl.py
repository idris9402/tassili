"""Generate OASIS UBL 2.1 XML (EN 16931 syntax binding).

Invoices (type codes 380, 384, 389) become an ``Invoice`` document and credit
notes (381) become a ``CreditNote`` document, as UBL requires.
"""
import xml.etree.ElementTree as ET

from .model import Invoice, Party

NS_CAC = "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
NS_CBC = "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"
NS_INVOICE = "urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
NS_CREDIT_NOTE = "urn:oasis:names:specification:ubl:schema:xsd:CreditNote-2"

NS = {"ubl": NS_INVOICE, "cac": NS_CAC, "cbc": NS_CBC}

CUSTOMIZATION_EN16931 = "urn:cen.eu:en16931:2017"


def _q(tag: str, default_ns: str) -> str:
    if ":" in tag:
        p, t = tag.split(":")
        return f"{{{NS[p]}}}{t}"
    return f"{{{default_ns}}}{tag}"


class _Builder:
    def __init__(self, default_ns: str):
        self.default_ns = default_ns

    def el(self, parent, tag, text=None, **attrs):
        q = _q(tag, self.default_ns)
        attrs = {k: str(v) for k, v in attrs.items()}
        e = ET.Element(q, attrs) if parent is None else ET.SubElement(parent, q, attrs)
        if text is not None:
            e.text = str(text)
        return e


def _party(b: _Builder, parent, tag, p: Party):
    wrapper = b.el(parent, tag)
    party = b.el(wrapper, "cac:Party")
    if p.email:
        b.el(party, "cbc:EndpointID", p.email, schemeID="EM")
    b.el(b.el(party, "cac:PartyName"), "cbc:Name", p.name)

    addr = b.el(party, "cac:PostalAddress")
    if p.address:
        b.el(addr, "cbc:StreetName", p.address)
    if p.city:
        b.el(addr, "cbc:CityName", p.city)
    if p.postcode:
        b.el(addr, "cbc:PostalZone", p.postcode)
    b.el(b.el(addr, "cac:Country"), "cbc:IdentificationCode", p.country)

    if p.vat_id:
        ts = b.el(party, "cac:PartyTaxScheme")
        b.el(ts, "cbc:CompanyID", p.vat_id)
        b.el(b.el(ts, "cac:TaxScheme"), "cbc:ID", "VAT")

    le = b.el(party, "cac:PartyLegalEntity")
    b.el(le, "cbc:RegistrationName", p.name)
    if p.siren:
        b.el(le, "cbc:CompanyID", p.siren, schemeID="0002")


def _tax_category(b: _Builder, parent, tag, category, rate):
    cat = b.el(parent, tag)
    b.el(cat, "cbc:ID", category)
    b.el(cat, "cbc:Percent", f"{rate:.2f}")
    b.el(b.el(cat, "cac:TaxScheme"), "cbc:ID", "VAT")


def to_ubl(inv: Invoice) -> bytes:
    """Return the invoice as UBL 2.1 XML (UTF-8 bytes)."""
    is_credit_note = inv.type_code == "381"
    default_ns = NS_CREDIT_NOTE if is_credit_note else NS_INVOICE
    root_tag = "CreditNote" if is_credit_note else "Invoice"
    type_tag = "cbc:CreditNoteTypeCode" if is_credit_note else "cbc:InvoiceTypeCode"
    line_tag = "cac:CreditNoteLine" if is_credit_note else "cac:InvoiceLine"
    qty_tag = "cbc:CreditedQuantity" if is_credit_note else "cbc:InvoicedQuantity"
    cur = inv.currency

    # The default namespace differs between Invoice and CreditNote, and
    # ElementTree keeps prefixes in module-global state: register right before use.
    ET.register_namespace("", default_ns)
    ET.register_namespace("cac", NS_CAC)
    ET.register_namespace("cbc", NS_CBC)

    b = _Builder(default_ns)
    root = b.el(None, root_tag)

    b.el(root, "cbc:CustomizationID", CUSTOMIZATION_EN16931)
    b.el(root, "cbc:ID", inv.number)
    b.el(root, "cbc:IssueDate", inv.issue_date.isoformat())
    if inv.due_date and not is_credit_note:      # CreditNote has no DueDate element
        b.el(root, "cbc:DueDate", inv.due_date.isoformat())
    b.el(root, type_tag, inv.type_code)
    if inv.note:
        b.el(root, "cbc:Note", inv.note)
    b.el(root, "cbc:DocumentCurrencyCode", cur)
    if inv.buyer_reference:
        b.el(root, "cbc:BuyerReference", inv.buyer_reference)

    _party(b, root, "cac:AccountingSupplierParty", inv.seller)
    _party(b, root, "cac:AccountingCustomerParty", inv.buyer)

    if inv.payment_iban or (is_credit_note and inv.due_date):
        pm = b.el(root, "cac:PaymentMeans")
        b.el(pm, "cbc:PaymentMeansCode", "58")   # SEPA credit transfer
        if is_credit_note and inv.due_date:
            b.el(pm, "cbc:PaymentDueDate", inv.due_date.isoformat())
        if inv.payment_iban:
            fa = b.el(pm, "cac:PayeeFinancialAccount")
            b.el(fa, "cbc:ID", inv.payment_iban.replace(" ", ""))

    breakdown = inv.vat_breakdown()
    tt = b.el(root, "cac:TaxTotal")
    b.el(tt, "cbc:TaxAmount", inv.total_vat, currencyID=cur)
    for (cat, rate), g in breakdown.items():
        sub = b.el(tt, "cac:TaxSubtotal")
        b.el(sub, "cbc:TaxableAmount", g["base"], currencyID=cur)
        b.el(sub, "cbc:TaxAmount", g["tax"], currencyID=cur)
        _tax_category(b, sub, "cac:TaxCategory", cat, rate)

    lm = b.el(root, "cac:LegalMonetaryTotal")
    b.el(lm, "cbc:LineExtensionAmount", inv.total_net, currencyID=cur)
    b.el(lm, "cbc:TaxExclusiveAmount", inv.total_net, currencyID=cur)
    b.el(lm, "cbc:TaxInclusiveAmount", inv.total_gross, currencyID=cur)
    b.el(lm, "cbc:PayableAmount", inv.total_gross, currencyID=cur)

    for i, ln in enumerate(inv.lines, 1):
        line = b.el(root, line_tag)
        b.el(line, "cbc:ID", i)
        b.el(line, qty_tag, ln.quantity, unitCode=ln.unit)
        b.el(line, "cbc:LineExtensionAmount", ln.net, currencyID=cur)
        item = b.el(line, "cac:Item")
        b.el(item, "cbc:Name", ln.description)
        _tax_category(b, item, "cac:ClassifiedTaxCategory", ln.vat_category, ln.vat_rate)
        b.el(b.el(line, "cac:Price"), "cbc:PriceAmount", ln.unit_price, currencyID=cur)

    ET.indent(root)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)
