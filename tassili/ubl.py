"""UBL 2.1 serialization for EN 16931 / Peppol BIS Billing."""
from decimal import Decimal
from xml.etree.ElementTree import Element, SubElement, register_namespace, tostring
UBL="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
CN="urn:oasis:names:specification:ubl:schema:xsd:CreditNote-2"
CAC="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
CBC="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"
register_namespace("", UBL); register_namespace("cac", CAC); register_namespace("cbc", CBC)
PEPPOL_CUSTOMIZATION_ID="urn:cen.eu:en16931:2017#compliant#urn:fdc:peppol.eu:2017:poacc:billing:3.0"
PEPPOL_PROFILE_ID="urn:fdc:peppol.eu:2017:poacc:billing:01:1.0"
def _e(p,t,text=None,**a):
    n=SubElement(p,f"{{{CBC}}}{t}",a); n.text=None if text is None else str(text); return n
def _a(p,t): return SubElement(p,f"{{{CAC}}}{t}")
def _amount(p,t,v,c): return _e(p,t,f"{Decimal(v):.2f}",currencyID=c)
def _party(parent,name,party):
    if not party.endpoint_id or not party.endpoint_scheme: raise ValueError(f"{name} requires endpoint_id and endpoint_scheme")
    agg=_a(parent,name); _e(agg,"EndpointID",party.endpoint_id,schemeID=party.endpoint_scheme)
    p=_a(agg,"Party"); addr=_a(p,"PostalAddress")
    _e(p,"PartyName",party.name) if False else None
    _e(addr,"StreetName",party.address); _e(addr,"PostalZone",party.postcode); _e(addr,"CityName",party.city)
    co=_a(addr,"Country"); _e(co,"IdentificationCode",party.country.upper())
    legal=_a(p,"PartyLegalEntity"); _e(legal,"RegistrationName",party.name)
    if party.vat_id:
        tax=_a(p,"PartyTaxScheme"); _e(tax,"CompanyID",party.vat_id); ts=_a(tax,"TaxScheme"); _e(ts,"ID","VAT")
    return agg
def to_ubl(invoice):
    if invoice.profile in ("eu","peppol"):
        if not invoice.buyer_reference and not invoice.order_reference: raise ValueError("Peppol requires buyer_reference or order_reference")
        if not invoice.seller.endpoint_id or not invoice.buyer.endpoint_id: raise ValueError("Peppol requires seller and buyer endpoint_id")
        if not invoice.seller.endpoint_scheme or not invoice.buyer.endpoint_scheme: raise ValueError("Peppol requires endpoint_scheme")
    credit=invoice.type_code=="381"; rootns=CN if credit else UBL
    root=Element(f"{{{rootns}}}{'CreditNote' if credit else 'Invoice'}")
    _e(root,"CustomizationID",PEPPOL_CUSTOMIZATION_ID); _e(root,"ProfileID",PEPPOL_PROFILE_ID)
    _e(root,"ID",invoice.number); _e(root,"IssueDate",invoice.issue_date.isoformat())
    _e(root,"CreditNoteTypeCode" if credit else "InvoiceTypeCode",invoice.type_code); _e(root,"DocumentCurrencyCode",invoice.currency)
    if invoice.buyer_reference: _e(root,"BuyerReference",invoice.buyer_reference)
    if invoice.order_reference: o=_a(root,"OrderReference"); _e(o,"ID",invoice.order_reference)
    if invoice.note: _e(root,"Note",invoice.note)
    _party(root,"AccountingSupplierParty",invoice.seller); _party(root,"AccountingCustomerParty",invoice.buyer)
    if invoice.payment_iban or invoice.payment_means_code or invoice.payment_id:
        pm=_a(root,"PaymentMeans"); _e(pm,"PaymentMeansCode",invoice.payment_means_code or "58")
        if invoice.payment_id: _e(pm,"InstructionID",invoice.payment_id)
        if invoice.payment_iban: pa=_a(pm,"PayeeFinancialAccount"); _e(pa,"ID",invoice.payment_iban)
    if invoice.due_date: _e(root,"DueDate",invoice.due_date.isoformat())
    for i,line in enumerate(invoice.lines,1):
        li=_a(root,"CreditNoteLine" if credit else "InvoiceLine"); _e(li,"ID",i)
        _e(li,"CreditedQuantity" if credit else "InvoicedQuantity",line.quantity,unitCode=line.unit)
        _amount(li,"LineExtensionAmount",line.net,invoice.currency)
        item=_a(li,"Item"); _e(item,"Description",line.description); _e(item,"Name",line.description)
        tc=_a(item,"ClassifiedTaxCategory"); _e(tc,"ID",line.vat_category); _e(tc,"Percent",f"{line.vat_rate:.2f}"); ts=_a(tc,"TaxScheme"); _e(ts,"ID","VAT")
        price=_a(li,"Price"); _amount(price,"PriceAmount",line.unit_price,invoice.currency)
    tt=_a(root,"TaxTotal"); _amount(tt,"TaxAmount",invoice.total_vat,invoice.currency)
    for (cat,rate),v in invoice.vat_breakdown().items():
        st=_a(tt,"TaxSubtotal"); _amount(st,"TaxableAmount",v["base"],invoice.currency); _amount(st,"TaxAmount",v["tax"],invoice.currency)
        tc=_a(st,"TaxCategory"); _e(tc,"ID",cat); _e(tc,"Percent",f"{rate:.2f}"); ts=_a(tc,"TaxScheme"); _e(ts,"ID","VAT")
    lm=_a(root,"LegalMonetaryTotal"); _amount(lm,"LineExtensionAmount",invoice.total_net,invoice.currency); _amount(lm,"TaxExclusiveAmount",invoice.total_net,invoice.currency); _amount(lm,"TaxInclusiveAmount",invoice.total_gross,invoice.currency); _amount(lm,"PayableAmount",invoice.total_gross,invoice.currency)
    return tostring(root,encoding="utf-8",xml_declaration=True)
