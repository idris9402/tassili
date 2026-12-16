"""Generate UN/CEFACT CII XML (Factur-X / ZUGFeRD, EN 16931 profile)."""
import xml.etree.ElementTree as ET

from .model import Invoice, Party, money, validate_country_code, validate_currency_code, validate_eas_endpoint, validate_eas_scheme, validate_payment_means_code, validate_unit_code, validate_vat_category, validate_peppol_vat_id, validate_swedish_vat_id, validate_swedish_domestic_vat_rates, validate_peppol_allowance_charge_reason_codes, validate_vat_category_o_identifiers, EXEMPT_CATEGORIES, VATEX_CATEGORY, DEFAULT_EXEMPTION_TEXT, validate_peppol_type_code_countries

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
    if p.siren:
        lo = _el(tp, "ram:SpecifiedLegalOrganization")
        legal_scheme = "0184" if p.country == "DK" else "0002"
        _el(lo, "ram:ID", p.siren, schemeID=legal_scheme)
    addr = _el(tp, "ram:PostalTradeAddress")
    if p.postcode:
        _el(addr, "ram:PostcodeCode", p.postcode)
    if p.address:
        _el(addr, "ram:LineOne", p.address)
    if p.city:
        _el(addr, "ram:CityName", p.city)
    _el(addr, "ram:CountryID", validate_country_code(p.country))
    if p.endpoint_id:
        uc = _el(tp, "ram:URIUniversalCommunication")
        if p.endpoint_scheme:
            _el(uc, "ram:URIID", validate_eas_endpoint(p.endpoint_id, p.endpoint_scheme), schemeID=validate_eas_scheme(p.endpoint_scheme))
        else:
            _el(uc, "ram:URIID", p.endpoint_id)
    elif p.email:
        uc = _el(tp, "ram:URIUniversalCommunication")
        _el(uc, "ram:URIID", p.email, schemeID="EM")
    if p.vat_id:
        tr = _el(tp, "ram:SpecifiedTaxRegistration")
        _el(tr, "ram:ID", p.vat_id, schemeID="VA")
    tax_registration = str(p.tax_registration_identifier or "").strip()
    if p.tax_registration_identifier is not None and not tax_registration:
        raise ValueError("tax_registration_identifier must not be empty")
    if tax_registration:
        if p.country == "SE" and tax_registration.upper() != "GODKÄND FÖR F-SKATT":
            raise ValueError("Swedish seller tax registration identifier must state 'Godkänd för F-skatt'")
        tr = _el(tp, "ram:SpecifiedTaxRegistration")
        _el(tr, "ram:ID", tax_registration, schemeID="FC")


def _rate(r) -> str:
    return f"{r:.2f}"


def _cii_allowance_charge(parent, ac, include_tax=True):
    node = _el(parent, "ram:SpecifiedTradeAllowanceCharge")
    indicator = _el(node, "ram:ChargeIndicator")
    _el(indicator, "udt:Indicator", "true" if ac.charge_indicator else "false")
    if ac.percentage is not None:
        _el(node, "ram:CalculationPercent", _rate(ac.percentage))
        _el(node, "ram:BasisAmount", ac.base_amount)
    _el(node, "ram:ActualAmount", ac.amount)
    if ac.reason_code:
        _el(node, "ram:ReasonCode", ac.reason_code)
    if ac.reason:
        _el(node, "ram:Reason", ac.reason)
    if include_tax:
        tax = _el(node, "ram:CategoryTradeTax")
        _el(tax, "ram:TypeCode", "VAT")
        _el(tax, "ram:CategoryCode", validate_vat_category(ac.vat_category))
        if ac.vat_category != "O":
            _el(tax, "ram:RateApplicablePercent", _rate(ac.vat_rate))
    return node


def to_cii(inv: Invoice, peppol_context: bool = True) -> bytes:
    peppol = inv.profile == "peppol"
    validate_vat_category_o_identifiers(inv)
    if peppol and inv.seller.country == "DK" and inv.buyer.country == "DK":
        if not inv.seller.siren:
            raise ValueError("Danish supplier requires a CVR legal identifier")
        if not inv.buyer.siren:
            raise ValueError("Danish customer requires a legal identifier")
        from .model import validate_peppol_scheme_identifier
        validate_peppol_scheme_identifier(inv.seller.siren, "0184")
        validate_peppol_scheme_identifier(inv.buyer.siren, "0184")
    if peppol:
        validate_swedish_domestic_vat_rates(inv)
        validate_peppol_allowance_charge_reason_codes(inv)
        validate_peppol_type_code_countries(inv)
        if not inv.buyer_reference and not inv.order_reference:
            raise ValueError("Peppol requires buyer_reference or order_reference")
        for role, party in (("seller", inv.seller), ("buyer", inv.buyer)):
            if not party.endpoint_id or not party.endpoint_scheme:
                raise ValueError(f"Peppol requires {role} endpoint_id and endpoint_scheme")
            validate_eas_scheme(party.endpoint_scheme)
            validate_eas_endpoint(party.endpoint_id, party.endpoint_scheme)
            if party.vat_id:
                validate_peppol_vat_id(party.vat_id)
                if party.country == "SE":
                    validate_swedish_vat_id(party.vat_id)
        if inv.tax_currency and validate_currency_code(inv.tax_currency) == validate_currency_code(inv.currency):
            raise ValueError("TaxCurrencyCode must differ from invoice currency")
    root = ET.Element(_q("rsm:CrossIndustryInvoice"))

    ctx = _el(root, "rsm:ExchangedDocumentContext")
    if peppol and peppol_context:
        # Peppol CII: business process (R001/R007) comes first, then the Peppol customization (R004)
        from .ubl import PEPPOL_CUSTOMIZATION_ID, PEPPOL_PROFILE_ID
        _el(_el(ctx, "ram:BusinessProcessSpecifiedDocumentContextParameter"), "ram:ID", PEPPOL_PROFILE_ID)
        _el(_el(ctx, "ram:GuidelineSpecifiedDocumentContextParameter"), "ram:ID", PEPPOL_CUSTOMIZATION_ID)
    else:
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
        _el(_el(item, "ram:AssociatedDocumentLineDocument"), "ram:LineID", i)
        product = _el(item, "ram:SpecifiedTradeProduct")
        _el(product, "ram:Name", ln.description)
        if ln.item_classification_code:
            if not ln.item_classification_scheme:
                raise ValueError("item_classification_scheme is required when item_classification_code is provided")
            attrs = {"listID": ln.item_classification_scheme}
            if ln.item_classification_version:
                attrs["listVersionID"] = ln.item_classification_version
            _el(_el(product, "ram:DesignatedProductClassification"), "ram:ClassCode", ln.item_classification_code, **attrs)
            if peppol and inv.seller.country == "DK" and inv.buyer.country == "DK" and ln.item_classification_scheme == "TST":
                if ln.item_classification_version not in {"19.05.01", "19.0501", "26.08.01", "26.0801"}:
                    raise ValueError("DK-R-003 requires UNSPSC version 19.05.01 or 26.08.01")
        agr = _el(item, "ram:SpecifiedLineTradeAgreement")
        # CII sequence: GrossPriceProductTradePrice, then NetPriceProductTradePrice
        if ln.gross_price is not None:
            discount = money(ln.gross_price - ln.unit_price)
            if discount > 0:
                gross = _el(agr, "ram:GrossPriceProductTradePrice")
                _el(gross, "ram:ChargeAmount", ln.gross_price)
                applied = _el(gross, "ram:AppliedTradeAllowanceCharge")
                indicator = _el(applied, "ram:ChargeIndicator")
                _el(indicator, "udt:Indicator", "false")
                _el(applied, "ram:BasisAmount", ln.gross_price)
                _el(applied, "ram:ActualAmount", discount)
        net_price = _el(agr, "ram:NetPriceProductTradePrice")
        _el(net_price, "ram:ChargeAmount", ln.unit_price)
        if ln.price_base_quantity is not None:
            _el(net_price, "ram:BasisQuantity", ln.price_base_quantity, unitCode=validate_unit_code(ln.price_base_unit or ln.unit))
        _el(_el(item, "ram:SpecifiedLineTradeDelivery"), "ram:BilledQuantity", ln.quantity, unitCode=validate_unit_code(ln.unit))
        st = _el(item, "ram:SpecifiedLineTradeSettlement")
        tax = _el(st, "ram:ApplicableTradeTax")
        _el(tax, "ram:TypeCode", "VAT")
        line_category = validate_vat_category(ln.vat_category)
        _el(tax, "ram:CategoryCode", line_category)
        if line_category != "O":
            _el(tax, "ram:RateApplicablePercent", _rate(ln.vat_rate))
        for ac in ln.allowances:
            _cii_allowance_charge(st, ac, include_tax=False)
        for ac in ln.charges:
            _cii_allowance_charge(st, ac, include_tax=False)
        _el(_el(st, "ram:SpecifiedTradeSettlementLineMonetarySummation"), "ram:LineTotalAmount", ln.net)

    agr = _el(tx, "ram:ApplicableHeaderTradeAgreement")
    if inv.buyer_reference:
        _el(agr, "ram:BuyerReference", inv.buyer_reference)
    if inv.order_reference:
        ref = _el(agr, "ram:BuyerOrderReferencedDocument")
        _el(ref, "ram:IssuerAssignedID", inv.order_reference)
    _party(agr, "ram:SellerTradeParty", inv.seller)
    _party(agr, "ram:BuyerTradeParty", inv.buyer)

    delivery = _el(tx, "ram:ApplicableHeaderTradeDelivery")
    if any(
        value is not None
        for value in (
            inv.delivery_address,
            inv.delivery_postcode,
            inv.delivery_city,
            inv.delivery_country,
        )
    ):
        if not inv.delivery_country:
            raise ValueError("delivery address requires delivery_country")
        country_code = inv.delivery_country.strip().upper()
        if len(country_code) != 2 or not country_code.isalpha():
            raise ValueError("delivery_country must be an ISO 3166-1 alpha-2 code")
        ship_to = _el(delivery, "ram:ShipToTradeParty")
        addr = _el(ship_to, "ram:PostalTradeAddress")
        if inv.delivery_postcode:
            _el(addr, "ram:PostcodeCode", inv.delivery_postcode)
        if inv.delivery_address:
            _el(addr, "ram:LineOne", inv.delivery_address)
        if inv.delivery_city:
            _el(addr, "ram:CityName", inv.delivery_city)
        _el(addr, "ram:CountryID", country_code)
    # D16B sequence: ShipToTradeParty precedes ActualDeliverySupplyChainEvent
    if inv.actual_delivery_date:
        event = _el(delivery, "ram:ActualDeliverySupplyChainEvent")
        _date(event, "ram:OccurrenceDateTime", inv.actual_delivery_date)

    st = _el(tx, "ram:ApplicableHeaderTradeSettlement")
    invoice_currency = validate_currency_code(inv.currency)
    # CII sequence: PaymentReference, TaxCurrencyCode, InvoiceCurrencyCode, PaymentMeans,
    # ApplicableTradeTax, allowances/charges, PaymentTerms, monetary summation, InvoiceReferencedDocument
    if inv.payment_id and (inv.payment_iban or inv.payment_means_code or inv.payment_bic or inv.payment_proprietary_id):
        _el(st, "ram:PaymentReference", inv.payment_id)
    if inv.tax_currency:
        _el(st, "ram:TaxCurrencyCode", validate_currency_code(inv.tax_currency))
    _el(st, "ram:InvoiceCurrencyCode", invoice_currency)
    if inv.payment_iban or inv.payment_means_code or inv.payment_id or inv.payment_bic or inv.payment_proprietary_id:
        for name in ("payment_iban", "payment_bic", "payment_proprietary_id", "payment_id"):
            value = getattr(inv, name)
            if value is not None and not str(value).strip():
                raise ValueError(f"{name} must not be empty")
        payment_code = validate_payment_means_code(inv.payment_means_code or "58")
        # BR-61: an account identifier is only mandatory for credit transfers (30, 58)
        if payment_code in {"30", "58"} and not inv.payment_iban and not inv.payment_proprietary_id:
            raise ValueError("CII payment means requires payment_iban or payment_proprietary_id")
        pm = _el(st, "ram:SpecifiedTradeSettlementPaymentMeans")
        _el(pm, "ram:TypeCode", payment_code)
        if inv.payment_iban:
            _el(_el(pm, "ram:PayeePartyCreditorFinancialAccount"), "ram:IBANID", inv.payment_iban.replace(" ", ""))
        elif inv.payment_proprietary_id:
            _el(_el(pm, "ram:PayeePartyCreditorFinancialAccount"), "ram:ProprietaryID", inv.payment_proprietary_id)
        if inv.payment_bic:
            fi = _el(pm, "ram:PayeeSpecifiedCreditorFinancialInstitution")
            _el(fi, "ram:BICID", inv.payment_bic)

    for (cat, rate), g in inv.vat_breakdown().items():
        reason_text, reason_code = None, None
        if cat in EXEMPT_CATEGORIES:
            reason = (inv.exemption_text or "").strip()
            if not reason:
                raise ValueError(f"VAT category {cat} requires an exemption reason")
            vat_ex_codes = VATEX_CATEGORY
            expected = DEFAULT_EXEMPTION_TEXT
            if reason.upper() in vat_ex_codes:
                reason_code = reason.upper()
                if vat_ex_codes[reason_code] != cat:
                    raise ValueError(
                        f"VAT exemption reason code {reason} requires VAT category {vat_ex_codes[reason_code]}"
                    )
            else:
                if cat in expected and reason.casefold() != expected[cat].casefold():
                    raise ValueError(
                        f"VAT category {cat} requires exemption reason '{expected[cat]}'"
                    )
                reason_text = reason
        # CII D16B sequence inside ApplicableTradeTax:
        # CalculatedAmount, TypeCode, ExemptionReason, BasisAmount, CategoryCode,
        # ExemptionReasonCode, RateApplicablePercent
        t = _el(st, "ram:ApplicableTradeTax")
        _el(t, "ram:CalculatedAmount", g["tax"])
        _el(t, "ram:TypeCode", "VAT")
        if reason_text:
            _el(t, "ram:ExemptionReason", reason_text)
        _el(t, "ram:BasisAmount", g["base"])
        _el(t, "ram:CategoryCode", validate_vat_category(cat))
        if reason_code:
            _el(t, "ram:ExemptionReasonCode", reason_code)
        if cat != "O":
            _el(t, "ram:RateApplicablePercent", _rate(rate))
    for ac in inv.allowances:
        _cii_allowance_charge(st, ac, include_tax=True)
    for ac in inv.charges:
        _cii_allowance_charge(st, ac, include_tax=True)
    if inv.due_date or inv.payment_terms:
        terms = _el(st, "ram:SpecifiedTradePaymentTerms")
        if inv.payment_terms:
            _el(terms, "ram:Description", inv.payment_terms)
        if inv.due_date:
            _date(terms, "ram:DueDateDateTime", inv.due_date)
    ms = _el(st, "ram:SpecifiedTradeSettlementHeaderMonetarySummation")
    _el(ms, "ram:LineTotalAmount", sum((ln.net for ln in inv.lines), money(0)))
    if inv.charges:
        _el(ms, "ram:ChargeTotalAmount", sum((ac.amount for ac in inv.charges), money(0)))
    if inv.allowances:
        _el(ms, "ram:AllowanceTotalAmount", sum((ac.amount for ac in inv.allowances), money(0)))
    _el(ms, "ram:TaxBasisTotalAmount", inv.total_net)
    _el(ms, "ram:TaxTotalAmount", inv.total_vat, currencyID=invoice_currency)
    if inv.tax_currency:
        _el(ms, "ram:TaxTotalAmount", inv.tax_vat_amount, currencyID=validate_currency_code(inv.tax_currency))
    _el(ms, "ram:GrandTotalAmount", inv.total_gross)
    if inv.prepaid_amount:
        _el(ms, "ram:TotalPrepaidAmount", inv.prepaid_amount)
    _el(ms, "ram:DuePayableAmount", inv.amount_due)
    if inv.preceding_invoice:
        ref = _el(st, "ram:InvoiceReferencedDocument")
        _el(ref, "ram:IssuerAssignedID", inv.preceding_invoice)
        if inv.preceding_invoice_date:
            _date(ref, "ram:FormattedIssueDateTime", inv.preceding_invoice_date)

    ET.indent(root)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)