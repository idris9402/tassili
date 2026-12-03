"""Generate UN/CEFACT CII XML (Factur-X / ZUGFeRD, EN 16931 profile)."""
import xml.etree.ElementTree as ET

from .model import EXEMPT_CATEGORIES, Invoice, Party

NS = {
    "rsm": "urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100",
    "ram": "urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100",
    "udt": "urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100",
    "qdt": "urn:un:unece:uncefact:data:standard:QualifiedDataType:100",
}
for _p, _u in NS.items():
    ET.register_namespace(_p, _u)

PROFILE_EN16931 = "urn:cen.eu:en16931:2017"


def _q(tag: str) -> str:
    p, t = tag.split(":")
    return f"{{{NS[p]}}}{t}"


def _el(parent, tag, text=None, **attrs):
    e = ET.SubElement(parent, _q(tag), {k: str(v) for k, v in attrs.items()})
    if text is not None:
        e.text = str(text)
    return e


def _date(parent, tag, d):
    w = _el(parent, tag)
    _el(w, "udt:DateTimeString", d.strftime("%Y%m%d"), format="102")


def _party(parent, tag, p: Party):
    tp = _el(parent, tag)
    _el(tp, "ram:Name", p.name)
    legal = p.legal_identifier
    if legal:
        lo = _el(tp, "ram:SpecifiedLegalOrganization")
        _el(lo, "ram:ID", legal[0], **({"schemeID": legal[1]} if legal[1] else {}))
    addr = _el(tp, "ram:PostalTradeAddress")
    if p.postcode:
        _el(addr, "ram:PostcodeCode", p.postcode)
    if p.address:
        _el(addr, "ram:LineOne", p.address)
    if p.city:
        _el(addr, "ram:CityName", p.city)
    _el(addr, "ram:CountryID", p.country)
    ep = p.endpoint
    if ep:
        uc = _el(tp, "ram:URIUniversalCommunication")
        _el(uc, "ram:URIID", ep[0], schemeID=ep[1])
    if p.vat_id:
        tr = _el(tp, "ram:SpecifiedTaxRegistration")
        _el(tr, "ram:ID", p.vat_id, schemeID="VA")


def _rate(r) -> str:
    return f"{r:.2f}"


def to_cii(inv: Invoice) -> bytes:
    root = ET.Element(_q("rsm:CrossIndustryInvoice"))

    ctx = _el(root, "rsm:ExchangedDocumentContext")
    _el(_el(ctx, "ram:GuidelineSpecifiedDocumentContextParameter"), "ram:ID", PROFILE_EN16931)

    doc = _el(root, "rsm:ExchangedDocument")
    _el(doc, "ram:ID", inv.number)
    _el(doc, "ram:TypeCode", inv.type_code)
    _date(doc, "ram:IssueDateTime", inv.issue_date)
    if inv.note:
        _el(_el(doc, "ram:IncludedNote"), "ram:Content", inv.note)

    tx = _el(root, "rsm:SupplyChainTradeTransaction")

    for i, ln in enumerate(inv.lines, 1):
        item = _el(tx, "ram:IncludedSupplyChainTradeLineItem")
        _el(_el(item, "ram:AssociatedDocumentLineDocument"), "ram:LineID", ln.id or i)
        _el(_el(item, "ram:SpecifiedTradeProduct"), "ram:Name", ln.description)
        agr = _el(item, "ram:SpecifiedLineTradeAgreement")
        _el(_el(agr, "ram:NetPriceProductTradePrice"), "ram:ChargeAmount", ln.unit_price)
        _el(_el(item, "ram:SpecifiedLineTradeDelivery"), "ram:BilledQuantity", ln.quantity, unitCode=ln.unit)
        st = _el(item, "ram:SpecifiedLineTradeSettlement")
        tax = _el(st, "ram:ApplicableTradeTax")
        _el(tax, "ram:TypeCode", "VAT")
        _el(tax, "ram:CategoryCode", ln.vat_category)
        if ln.vat_category != "O":
            _el(tax, "ram:RateApplicablePercent", _rate(ln.vat_rate))
        _el(_el(st, "ram:SpecifiedTradeSettlementLineMonetarySummation"), "ram:LineTotalAmount", ln.net)

    agr = _el(tx, "ram:ApplicableHeaderTradeAgreement")
    if inv.buyer_reference:
        _el(agr, "ram:BuyerReference", inv.buyer_reference)
    _party(agr, "ram:SellerTradeParty", inv.seller)
    _party(agr, "ram:BuyerTradeParty", inv.buyer)
    if inv.order_reference:
        _el(_el(agr, "ram:BuyerOrderReferencedDocument"), "ram:IssuerAssignedID", inv.order_reference)

    dlv = _el(tx, "ram:ApplicableHeaderTradeDelivery")
    if inv.delivery_date:
        _date(_el(dlv, "ram:ActualDeliverySupplyChainEvent"), "ram:OccurrenceDateTime", inv.delivery_date)

    st = _el(tx, "ram:ApplicableHeaderTradeSettlement")
    _el(st, "ram:InvoiceCurrencyCode", inv.currency)
    if inv.payment_iban:
        pm = _el(st, "ram:SpecifiedTradeSettlementPaymentMeans")
        _el(pm, "ram:TypeCode", inv.payment_means_code)  # 58 = SEPA credit transfer
        _el(_el(pm, "ram:PayeePartyCreditorFinancialAccount"), "ram:IBANID", inv.payment_iban.replace(" ", ""))
    for (cat, rate), g in inv.vat_breakdown().items():
        t = _el(st, "ram:ApplicableTradeTax")
        _el(t, "ram:CalculatedAmount", g["tax"])
        _el(t, "ram:TypeCode", "VAT")
        if cat in EXEMPT_CATEGORIES and inv.exemption_reason:
            _el(t, "ram:ExemptionReason", inv.exemption_reason)
        _el(t, "ram:BasisAmount", g["base"])
        _el(t, "ram:CategoryCode", cat)
        if cat in EXEMPT_CATEGORIES and inv.exemption_reason_code:
            _el(t, "ram:ExemptionReasonCode", inv.exemption_reason_code)
        if cat != "O":
            _el(t, "ram:RateApplicablePercent", _rate(rate))
    if inv.due_date or inv.payment_terms:
        pt = _el(st, "ram:SpecifiedTradePaymentTerms")
        if inv.payment_terms:
            _el(pt, "ram:Description", inv.payment_terms)
        if inv.due_date:
            _date(pt, "ram:DueDateDateTime", inv.due_date)
    ms = _el(st, "ram:SpecifiedTradeSettlementHeaderMonetarySummation")
    _el(ms, "ram:LineTotalAmount", inv.total_net)
    _el(ms, "ram:TaxBasisTotalAmount", inv.total_net)
    _el(ms, "ram:TaxTotalAmount", inv.total_vat, currencyID=inv.currency)
    _el(ms, "ram:GrandTotalAmount", inv.total_gross)
    _el(ms, "ram:DuePayableAmount", inv.total_gross)
    if inv.preceding_invoice:
        _el(_el(st, "ram:InvoiceReferencedDocument"), "ram:IssuerAssignedID", inv.preceding_invoice)

    ET.indent(root)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)
