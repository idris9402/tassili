"""Generate and parse UN/CEFACT Cross Industry Invoice (CII D16B) XML
for the Factur-X / ZUGFeRD "EN 16931" profile.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from lxml import etree

from .model import Invoice, Party

NS = {
    "rsm": "urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100",
    "ram": "urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100",
    "qdt": "urn:un:unece:uncefact:data:standard:QualifiedDataType:100",
    "udt": "urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100",
}
PROFILE_EN16931 = "urn:cen.eu:en16931:2017"


def _q(tag: str) -> str:
    prefix, local = tag.split(":")
    return f"{{{NS[prefix]}}}{local}"


def _sub(parent, tag: str, text=None, **attrs):
    el = etree.SubElement(parent, _q(tag), {k: str(v) for k, v in attrs.items()})
    if text is not None:
        el.text = _fmt(text)
    return el


def _fmt(value) -> str:
    if isinstance(value, Decimal):
        # Plain notation, no exponent, keep at least 2 decimals for amounts.
        s = format(value, "f")
        return s
    return str(value)


def _date102(parent, tag: str, d: date, wrapper: str = "udt:DateTimeString"):
    holder = _sub(parent, tag)
    _sub(holder, wrapper, d.strftime("%Y%m%d"), format="102")
    return holder


def _party(parent, tag: str, party: Party):
    p = _sub(parent, tag)
    _sub(p, "ram:Name", party.name)
    if party.siren:
        org = _sub(p, "ram:SpecifiedLegalOrganization")
        _sub(org, "ram:ID", party.siren, schemeID="0002")
    a = party.address
    addr = _sub(p, "ram:PostalTradeAddress")
    if a.postcode:
        _sub(addr, "ram:PostcodeCode", a.postcode)
    if a.line1:
        _sub(addr, "ram:LineOne", a.line1)
    if a.line2:
        _sub(addr, "ram:LineTwo", a.line2)
    if a.city:
        _sub(addr, "ram:CityName", a.city)
    _sub(addr, "ram:CountryID", a.country)
    if party.email:
        uri = _sub(p, "ram:URIUniversalCommunication")
        _sub(uri, "ram:URIID", party.email, schemeID="EM")
    if party.vat_id:
        reg = _sub(p, "ram:SpecifiedTaxRegistration")
        _sub(reg, "ram:ID", party.vat_id, schemeID="VA")
    return p


def build_xml(inv: Invoice) -> bytes:
    """Return the CII XML (UTF-8 bytes) for *inv*."""
    root = etree.Element(_q("rsm:CrossIndustryInvoice"), nsmap=NS)

    ctx = _sub(root, "rsm:ExchangedDocumentContext")
    guide = _sub(ctx, "ram:GuidelineSpecifiedDocumentContextParameter")
    _sub(guide, "ram:ID", PROFILE_EN16931)

    doc = _sub(root, "rsm:ExchangedDocument")
    _sub(doc, "ram:ID", inv.number)
    _sub(doc, "ram:TypeCode", inv.type_code)
    _date102(doc, "ram:IssueDateTime", inv.issue_date)
    if inv.note:
        note = _sub(doc, "ram:IncludedNote")
        _sub(note, "ram:Content", inv.note)

    tx = _sub(root, "rsm:SupplyChainTradeTransaction")

    for i, line in enumerate(inv.lines, start=1):
        item = _sub(tx, "ram:IncludedSupplyChainTradeLineItem")
        ldoc = _sub(item, "ram:AssociatedDocumentLineDocument")
        _sub(ldoc, "ram:LineID", line.id or str(i))
        prod = _sub(item, "ram:SpecifiedTradeProduct")
        _sub(prod, "ram:Name", line.name)
        agr = _sub(item, "ram:SpecifiedLineTradeAgreement")
        price = _sub(agr, "ram:NetPriceProductTradePrice")
        _sub(price, "ram:ChargeAmount", line.unit_price)
        dlv = _sub(item, "ram:SpecifiedLineTradeDelivery")
        _sub(dlv, "ram:BilledQuantity", line.quantity, unitCode=line.unit_code)
        lset = _sub(item, "ram:SpecifiedLineTradeSettlement")
        tax = _sub(lset, "ram:ApplicableTradeTax")
        _sub(tax, "ram:TypeCode", "VAT")
        _sub(tax, "ram:CategoryCode", line.vat_category)
        if line.vat_category != "O":
            _sub(tax, "ram:RateApplicablePercent", line.vat_rate)
        summ = _sub(lset, "ram:SpecifiedTradeSettlementLineMonetarySummation")
        _sub(summ, "ram:LineTotalAmount", line.net_amount)

    agreement = _sub(tx, "ram:ApplicableHeaderTradeAgreement")
    if inv.buyer_reference:
        _sub(agreement, "ram:BuyerReference", inv.buyer_reference)
    _party(agreement, "ram:SellerTradeParty", inv.seller)
    _party(agreement, "ram:BuyerTradeParty", inv.buyer)

    delivery = _sub(tx, "ram:ApplicableHeaderTradeDelivery")
    if inv.delivery_date:
        ev = _sub(delivery, "ram:ActualDeliverySupplyChainEvent")
        _date102(ev, "ram:OccurrenceDateTime", inv.delivery_date)

    settle = _sub(tx, "ram:ApplicableHeaderTradeSettlement")
    _sub(settle, "ram:InvoiceCurrencyCode", inv.currency)
    if inv.iban:
        pm = _sub(settle, "ram:SpecifiedTradeSettlementPaymentMeans")
        _sub(pm, "ram:TypeCode", "58")  # SEPA credit transfer
        acct = _sub(pm, "ram:PayeePartyCreditorFinancialAccount")
        _sub(acct, "ram:IBANID", inv.iban.replace(" ", ""))
    for vb in inv.vat_breakdown():
        t = _sub(settle, "ram:ApplicableTradeTax")
        _sub(t, "ram:CalculatedAmount", vb.tax)
        _sub(t, "ram:TypeCode", "VAT")
        if vb.exemption_reason:
            _sub(t, "ram:ExemptionReason", vb.exemption_reason)
        _sub(t, "ram:BasisAmount", vb.basis)
        _sub(t, "ram:CategoryCode", vb.category)
        if vb.category != "O":
            _sub(t, "ram:RateApplicablePercent", vb.rate)
    if inv.payment_terms or inv.due_date:
        terms = _sub(settle, "ram:SpecifiedTradePaymentTerms")
        if inv.payment_terms:
            _sub(terms, "ram:Description", inv.payment_terms)
        if inv.due_date:
            _date102(terms, "ram:DueDateDateTime", inv.due_date)
    tot = _sub(settle, "ram:SpecifiedTradeSettlementHeaderMonetarySummation")
    _sub(tot, "ram:LineTotalAmount", inv.line_total)
    _sub(tot, "ram:TaxBasisTotalAmount", inv.tax_basis_total)
    _sub(tot, "ram:TaxTotalAmount", inv.tax_total, currencyID=inv.currency)
    _sub(tot, "ram:GrandTotalAmount", inv.grand_total)
    _sub(tot, "ram:DuePayableAmount", inv.due_payable)

    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", pretty_print=True)


def read_summary(xml: bytes) -> dict:
    """Extract the key fields of a CII invoice (used by `tassili extract`)."""
    root = etree.fromstring(xml)

    def text(path: str) -> str | None:
        found = root.xpath(path, namespaces=NS)
        return found[0].text if found else None

    s = "rsm:SupplyChainTradeTransaction/ram:ApplicableHeaderTradeSettlement"
    a = "rsm:SupplyChainTradeTransaction/ram:ApplicableHeaderTradeAgreement"
    return {
        "profile": text("rsm:ExchangedDocumentContext/ram:GuidelineSpecifiedDocumentContextParameter/ram:ID"),
        "number": text("rsm:ExchangedDocument/ram:ID"),
        "type_code": text("rsm:ExchangedDocument/ram:TypeCode"),
        "issue_date": text("rsm:ExchangedDocument/ram:IssueDateTime/udt:DateTimeString"),
        "seller": text(f"{a}/ram:SellerTradeParty/ram:Name"),
        "buyer": text(f"{a}/ram:BuyerTradeParty/ram:Name"),
        "currency": text(f"{s}/ram:InvoiceCurrencyCode"),
        "tax_basis_total": text(f"{s}/ram:SpecifiedTradeSettlementHeaderMonetarySummation/ram:TaxBasisTotalAmount"),
        "tax_total": text(f"{s}/ram:SpecifiedTradeSettlementHeaderMonetarySummation/ram:TaxTotalAmount"),
        "grand_total": text(f"{s}/ram:SpecifiedTradeSettlementHeaderMonetarySummation/ram:GrandTotalAmount"),
        "lines": len(root.xpath("rsm:SupplyChainTradeTransaction/ram:IncludedSupplyChainTradeLineItem", namespaces=NS)),
    }
