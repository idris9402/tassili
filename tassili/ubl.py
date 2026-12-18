"""UBL 2.1 serialization for EN 16931 and Peppol BIS Billing."""
from decimal import Decimal

from .model import money
from xml.etree.ElementTree import Element, SubElement, register_namespace, tostring

from .model import validate_peppol_scheme_identifier, validate_country_code, validate_currency_code, validate_peppol_type_code, validate_peppol_vat_id, validate_swedish_vat_id, validate_swedish_domestic_vat_rates, is_credit_note_type, validate_eas_endpoint, validate_eas_scheme, validate_payment_means_code, validate_unit_code, validate_vat_category, validate_peppol_allowance_charge_reason_codes, validate_vat_category_o_identifiers, EXEMPT_CATEGORIES, VATEX_CATEGORY, DEFAULT_EXEMPTION_TEXT, validate_peppol_type_code_countries

UBL = "urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
CN = "urn:oasis:names:specification:ubl:schema:xsd:CreditNote-2"
CAC = "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
CBC = "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"

register_namespace("", UBL)
register_namespace("cac", CAC)
register_namespace("cbc", CBC)

EN16931_CUSTOMIZATION_ID = "urn:cen.eu:en16931:2017"
PEPPOL_CUSTOMIZATION_ID = (
    "urn:cen.eu:en16931:2017#compliant#"
    "urn:fdc:peppol.eu:2017:poacc:billing:3.0"
)
PEPPOL_PROFILE_ID = "urn:fdc:peppol.eu:2017:poacc:billing:01:1.0"
PEPPOL_FRANCE_REGULATED_PROFILE_ID = "urn:peppol:france:billing:regulated"
PEPPOL_FRANCE_NON_REGULATED_PROFILE_ID = "urn:peppol:france:billing:non-regulated"
PEPPOL_PROFILE_IDS = {
    "peppol": PEPPOL_PROFILE_ID,
    "peppol_france_regulated": PEPPOL_FRANCE_REGULATED_PROFILE_ID,
    "peppol_france_non_regulated": PEPPOL_FRANCE_NON_REGULATED_PROFILE_ID,
    PEPPOL_FRANCE_REGULATED_PROFILE_ID: PEPPOL_FRANCE_REGULATED_PROFILE_ID,
    PEPPOL_FRANCE_NON_REGULATED_PROFILE_ID: PEPPOL_FRANCE_NON_REGULATED_PROFILE_ID,
}


def _e(parent, tag, text=None, **attrs):
    node = SubElement(parent, f"{{{CBC}}}{tag}", attrs)
    node.text = None if text is None else str(text)
    return node


def _a(parent, tag):
    return SubElement(parent, f"{{{CAC}}}{tag}")


def _amount(parent, tag, value, currency):
    return _e(parent, tag, f"{Decimal(value):.2f}", currencyID=currency)


def _party(parent, name, party, require_endpoint=False):
    if require_endpoint and (not party.endpoint_id or not party.endpoint_scheme):
        raise ValueError(f"{name} requires endpoint_id and endpoint_scheme")

    aggregate = _a(parent, name)
    p = _a(aggregate, "Party")

    if party.endpoint_id:
        attrs = {}
        if party.endpoint_scheme:
            attrs["schemeID"] = validate_eas_scheme(party.endpoint_scheme)
            party_endpoint_id = validate_eas_endpoint(party.endpoint_id, party.endpoint_scheme)
        _e(p, "EndpointID", party_endpoint_id if party.endpoint_scheme else party.endpoint_id, **attrs)

    if not str(party.name).strip():
        raise ValueError(f"{name} party name must not be empty")
    party_name_text = str(party.name).strip()
    party_name = _a(p, "PartyName")
    _e(party_name, "Name", party_name_text)

    address = _a(p, "PostalAddress")
    party_address = str(party.address).strip()
    party_city = str(party.city).strip()
    party_postcode = str(party.postcode).strip()
    if party_address:
        _e(address, "StreetName", party_address)
    if party_city:
        _e(address, "CityName", party_city)
    if party_postcode:
        _e(address, "PostalZone", party_postcode)
    country = _a(address, "Country")
    _e(country, "IdentificationCode", validate_country_code(party.country))

    party_vat_id = str(party.vat_id or "").strip()
    if party.vat_id is not None and not party_vat_id:
        raise ValueError(f"{name} vat_id must not be empty")
    if party_vat_id:
        if require_endpoint:
            party_vat_id = validate_peppol_vat_id(party_vat_id)
            if party.country == "SE":
                party_vat_id = validate_swedish_vat_id(party_vat_id)
        tax = _a(p, "PartyTaxScheme")
        _e(tax, "CompanyID", party_vat_id)
        scheme = _a(tax, "TaxScheme")
        _e(scheme, "ID", "VAT")
    tax_registration = str(party.tax_registration_identifier or "").strip()
    if party.tax_registration_identifier is not None and not tax_registration:
        raise ValueError(f"{name} tax_registration_identifier must not be empty")
    if tax_registration and require_endpoint and party.country == "SE" and tax_registration.upper() != "GODKÄND FÖR F-SKATT":
        raise ValueError("Swedish seller tax registration identifier must state 'Godkänd för F-skatt'")
    if tax_registration:
        tax = _a(p, "PartyTaxScheme")
        _e(tax, "CompanyID", tax_registration)
        scheme = _a(tax, "TaxScheme")
        _e(scheme, "ID", "FC")

    legal = _a(p, "PartyLegalEntity")
    _e(legal, "RegistrationName", party_name_text)
    party_siren = str(party.siren or "").strip()
    if party.siren is not None and not party_siren:
        raise ValueError(f"{name} siren must not be empty")
    if party_siren:
        _e(legal, "CompanyID", party_siren)

    return aggregate


def _allowance_charge(parent, ac, currency, include_tax_category):
    node = _a(parent, "AllowanceCharge")
    _e(node, "ChargeIndicator", "true" if ac.charge_indicator else "false")
    reason = str(ac.reason or "").strip()
    if not reason:
        raise ValueError("allowance/charge reason is required")
    # UBL sequence: ChargeIndicator, ReasonCode, Reason, MultiplierFactorNumeric, Amount, BaseAmount
    if getattr(ac, "reason_code", None):
        _e(node, "AllowanceChargeReasonCode", ac.reason_code)
    _e(node, "AllowanceChargeReason", reason)
    if ac.percentage is not None:
        _e(node, "MultiplierFactorNumeric", f"{ac.percentage:.2f}")
    _amount(node, "Amount", ac.amount, currency)
    if ac.percentage is not None:
        _amount(node, "BaseAmount", ac.base_amount, currency)
    if include_tax_category:
        tax_category = _a(node, "TaxCategory")
        _e(tax_category, "ID", validate_vat_category(ac.vat_category))
        if ac.vat_category != "O":
            _e(tax_category, "Percent", f"{ac.vat_rate:.2f}")
        tax_scheme = _a(tax_category, "TaxScheme")
        _e(tax_scheme, "ID", "VAT")
    return node


def to_ubl(invoice):
    """Serialize an Invoice/CreditNote to UBL 2.1."""
    peppol = invoice.profile in PEPPOL_PROFILE_IDS
    validate_vat_category_o_identifiers(invoice)
    if peppol:
        validate_peppol_allowance_charge_reason_codes(invoice)
        validate_peppol_type_code_countries(invoice)
        if not invoice.buyer_reference and not invoice.order_reference:
            raise ValueError("Peppol requires buyer_reference or order_reference")
        if not invoice.seller.endpoint_id or not invoice.buyer.endpoint_id:
            raise ValueError("Peppol requires seller and buyer endpoint_id")
        if not invoice.seller.endpoint_scheme or not invoice.buyer.endpoint_scheme:
            raise ValueError("Peppol requires endpoint_scheme")

    if peppol:
        validate_peppol_type_code(invoice.type_code)
        validate_swedish_domestic_vat_rates(invoice)
        seller_country = validate_country_code(invoice.seller.country)
        buyer_country = validate_country_code(invoice.buyer.country)
        if invoice.type_code in {"326", "389"} and not (
            seller_country == "DE" and buyer_country == "DE"
        ):
            raise ValueError(
                f"Peppol invoice type code {invoice.type_code} requires both parties to be German"
            )
        if invoice.type_code == "384" and not (
            (seller_country == "DE" and buyer_country == "DE")
            or (seller_country == "SK" and buyer_country == "SK")
        ):
            raise ValueError(
                "Peppol invoice type code 384 requires both parties to be German or Slovak"
            )
    credit = is_credit_note_type(invoice.type_code)
    rootns = CN if credit else UBL
    root = Element(f"{{{rootns}}}{'CreditNote' if credit else 'Invoice'}")

    _e(
        root,
        "CustomizationID",
        PEPPOL_CUSTOMIZATION_ID if peppol else EN16931_CUSTOMIZATION_ID,
    )
    if peppol:
        _e(root, "ProfileID", PEPPOL_PROFILE_IDS[invoice.profile])

    _e(root, "ID", str(invoice.number).strip())
    _e(root, "IssueDate", invoice.issue_date.isoformat())

    # UBL 2.1 Invoice/CreditNote use a strict xsd:sequence.
    # Keep optional header fields in the normative order before party/payment totals.
    # CreditNote has no root DueDate in UBL 2.1: it goes in PaymentMeans/PaymentDueDate.
    if invoice.due_date and not credit:
        _e(root, "DueDate", invoice.due_date.isoformat())

    _e(root, "CreditNoteTypeCode" if credit else "InvoiceTypeCode", invoice.type_code)

    if invoice.note is not None:
        note = str(invoice.note).strip()
        if not note:
            raise ValueError("invoice note must not be empty")
        _e(root, "Note", note)

    document_currency = validate_currency_code(invoice.currency)
    _e(root, "DocumentCurrencyCode", document_currency)
    if invoice.tax_currency:
        tax_currency = validate_currency_code(invoice.tax_currency)
        if peppol and tax_currency == document_currency:
            raise ValueError("TaxCurrencyCode must differ from DocumentCurrencyCode")
        _e(root, "TaxCurrencyCode", tax_currency)

    if invoice.buyer_reference is not None:
        buyer_reference = str(invoice.buyer_reference).strip()
        if not buyer_reference:
            raise ValueError("buyer_reference must not be empty")
        _e(root, "BuyerReference", buyer_reference)
    if invoice.order_reference is not None:
        order_reference = str(invoice.order_reference).strip()
        if not order_reference:
            raise ValueError("order_reference must not be empty")
        order = _a(root, "OrderReference")
        _e(order, "ID", order_reference)
    if invoice.preceding_invoice is not None:
        preceding_invoice = str(invoice.preceding_invoice).strip()
        if not preceding_invoice:
            raise ValueError("preceding_invoice must not be empty")
        billing = _a(root, "BillingReference")
        ref = _a(billing, "InvoiceDocumentReference")
        _e(ref, "ID", preceding_invoice)
        if invoice.preceding_invoice_date:
            _e(ref, "IssueDate", invoice.preceding_invoice_date.isoformat())

    _party(root, "AccountingSupplierParty", invoice.seller, require_endpoint=peppol)
    _party(root, "AccountingCustomerParty", invoice.buyer, require_endpoint=peppol)

    if any(
        value is not None
        for value in (
            invoice.delivery_address,
            invoice.delivery_postcode,
            invoice.delivery_city,
            invoice.delivery_country,
        )
    ):
        if not invoice.delivery_country:
            raise ValueError("delivery address requires delivery_country")
        country_code = invoice.delivery_country.strip().upper()
        if len(country_code) != 2 or not country_code.isalpha():
            raise ValueError("delivery_country must be an ISO 3166-1 alpha-2 code")
        delivery = _a(root, "Delivery")
        # UBL 2.1 sequence places ActualDeliveryDate before DeliveryLocation.
        if invoice.actual_delivery_date:
            _e(delivery, "ActualDeliveryDate", invoice.actual_delivery_date.isoformat())
        location = _a(delivery, "DeliveryLocation")
        address = _a(location, "Address")
        delivery_address = str(invoice.delivery_address or "").strip()
        delivery_city = str(invoice.delivery_city or "").strip()
        delivery_postcode = str(invoice.delivery_postcode or "").strip()
        if delivery_address:
            _e(address, "StreetName", delivery_address)
        if delivery_city:
            _e(address, "CityName", delivery_city)
        if delivery_postcode:
            _e(address, "PostalZone", delivery_postcode)
        country = _a(address, "Country")
        _e(country, "IdentificationCode", country_code)

    payment_iban = str(invoice.payment_iban or "").strip()
    payment_bic = str(invoice.payment_bic or "").strip()
    payment_proprietary_id = str(invoice.payment_proprietary_id or "").strip()
    if invoice.payment_iban is not None and not payment_iban:
        raise ValueError("payment_iban must not be empty")
    if invoice.payment_bic is not None and not payment_bic:
        raise ValueError("payment_bic must not be empty")
    if invoice.payment_proprietary_id is not None and not payment_proprietary_id:
        raise ValueError("payment_proprietary_id must not be empty")
    has_payment = bool(payment_iban or invoice.payment_means_code or invoice.payment_id or payment_bic or payment_proprietary_id)
    if credit and invoice.due_date and not has_payment:
        raise ValueError("a credit note due date is written in PaymentMeans: provide payment details (e.g. payment_iban)")
    if has_payment:
        payment = _a(root, "PaymentMeans")
        payment_code = validate_payment_means_code(invoice.payment_means_code or "58")
        if peppol and invoice.seller.country == "DK":
            allowed_dk = {"1", "10", "31", "42", "48", "49", "50", "58", "59", "93", "97"}
            if payment_code not in allowed_dk:
                raise ValueError("Danish suppliers may only use Peppol payment means codes 1, 10, 31, 42, 48, 49, 50, 58, 59, 93 or 97")
        _e(payment, "PaymentMeansCode", payment_code)
        if credit and invoice.due_date:
            _e(payment, "PaymentDueDate", invoice.due_date.isoformat())
        if invoice.payment_id is not None:
            payment_id = str(invoice.payment_id).strip()
            if not payment_id:
                raise ValueError("payment_id must not be empty")
            _e(payment, "PaymentID", payment_id)
        if invoice.payment_means_code in {"49", "59"} and not invoice.mandate_reference and peppol:
            raise ValueError("mandate_reference is required for direct debit")

        has_account_id = bool(payment_iban or payment_proprietary_id)
        if payment_code in {"30", "58"} and not has_account_id:
            raise ValueError(
                "UBL payment means requires payment_iban or payment_proprietary_id"
            )
        if peppol and invoice.seller.country == "DK" and payment_code in {"31", "42"}:
            if not has_account_id or not payment_bic:
                raise ValueError("Danish payment means 31 or 42 requires PayeeFinancialAccount/ID and FinancialInstitutionBranch/ID")
        if peppol and invoice.seller.country == "DK" and payment_code == "50":
            if not payment_id or not (payment_id.startswith(("01#", "04#", "15#"))):
                raise ValueError("Danish payment means 50 requires PaymentID starting with 01#, 04# or 15#")
            if not payment_proprietary_id or not payment_proprietary_id.isdigit() or len(payment_proprietary_id) not in {7, 8}:
                raise ValueError("Danish payment means 50 requires a 7 or 8 digit Giro account")
            if payment_id.startswith(("04#", "15#")) and len(payment_id) != 19:
                raise ValueError("Danish payment means 50 with 04# or 15# requires a 16 digit instruction ID")
        if peppol and invoice.seller.country == "DK" and payment_code == "93":
            if not payment_id or not payment_id.startswith(("71#", "73#", "75#")):
                raise ValueError("Danish payment means 93 requires PaymentID starting with 71#, 73# or 75#")
            if not payment_proprietary_id or len(payment_proprietary_id) != 8:
                raise ValueError("Danish payment means 93 requires an 8 character FIK account")
            if payment_id.startswith(("71#", "75#")) and len(payment_id) not in {18, 19}:
                raise ValueError("Danish payment means 93 with 71# or 75# requires a 15 or 16 digit instruction ID")
        if invoice.payment_bic and not has_account_id:
            raise ValueError(
                "UBL payment means requires payment_iban or payment_proprietary_id"
            )

        if has_account_id:
            account = _a(payment, "PayeeFinancialAccount")
            if payment_iban:
                _e(account, "ID", payment_iban.replace(" ", ""))
            else:
                _e(account, "ID", payment_proprietary_id)
            if payment_bic:
                branch = _a(account, "FinancialInstitutionBranch")
                _e(branch, "ID", payment_bic)

        # UBL PaymentMeansType places PaymentMandate after PayeeFinancialAccount.
        mandate_reference = str(invoice.mandate_reference or "").strip()
        if invoice.mandate_reference is not None and not mandate_reference:
            raise ValueError("mandate_reference must not be empty")
        if invoice.payment_means_code in {"49", "59"} and mandate_reference:
            mandate = _a(payment, "PaymentMandate")
            _e(mandate, "ID", mandate_reference)

    if invoice.payment_terms is not None:
        payment_terms_text = str(invoice.payment_terms).strip()
        if not payment_terms_text:
            raise ValueError("payment_terms must not be empty")
        payment_terms = _a(root, "PaymentTerms")
        _e(payment_terms, "Note", payment_terms_text)

    if peppol and invoice.seller.country == "DK" and invoice.buyer.country == "DK":
        for role, party in (("seller", invoice.seller), ("buyer", invoice.buyer)):
            if party.siren:
                validate_peppol_scheme_identifier(party.siren, "0184")
            elif role == "seller":
                raise ValueError("Danish supplier requires a CVR legal identifier")
        if invoice.buyer.siren is None:
            raise ValueError("Danish customer requires a legal identifier when used for domestic Peppol")
 
    if peppol and invoice.seller.country == "DK" and invoice.buyer.country == "DK":
        for ac in invoice.allowances + invoice.charges:
            if ac.vat_category != "S":
                reason = str(ac.reason).strip()
                valid_reason = (len(reason) == 4 and reason.isdigit()) or (
                    "#" in reason and not reason.startswith("#") and not reason.endswith("#")
                )
                if ac.reason_code != "ZZZ" or not valid_reason:
                    raise ValueError("DK-R-004 requires reason_code ZZZ and a valid Danish non-VAT tax reason")
    if peppol:
        categories = {validate_vat_category(ln.vat_category) for ln in invoice.lines}
        categories.update(validate_vat_category(ac.vat_category) for ac in invoice.allowances + invoice.charges)
        if "E" in categories and not (invoice.seller.vat_id or invoice.seller.siren):
            raise ValueError("VAT category E requires a seller VAT or tax registration identifier")
        if "G" in categories and not invoice.seller.vat_id:
            raise ValueError("VAT category G requires a seller VAT identifier")
        if "K" in categories and (not invoice.seller.vat_id or not invoice.buyer.vat_id):
            raise ValueError("VAT category K requires seller and buyer VAT identifiers")
        if "AE" in categories and (not (invoice.seller.vat_id or invoice.seller.siren) or
                                   not (invoice.buyer.vat_id or invoice.buyer.siren)):
            raise ValueError("VAT category AE requires seller and buyer VAT or legal registration identifiers")
        if "K" in categories:
            if not invoice.actual_delivery_date:
                raise ValueError("VAT category K requires an actual delivery date or invoicing period")
            if not invoice.delivery_country:
                raise ValueError("VAT category K requires a delivery country")
    currency = validate_currency_code(invoice.currency)
    for ac in invoice.allowances:
        _allowance_charge(root, ac, currency, include_tax_category=True)
    for ac in invoice.charges:
        _allowance_charge(root, ac, currency, include_tax_category=True)

    tax_total = _a(root, "TaxTotal")
    _amount(tax_total, "TaxAmount", invoice.total_vat, currency)
    if invoice.tax_vat_amount is not None and not invoice.tax_currency:
        raise ValueError("tax_currency is required when tax_vat_amount is provided")
    if invoice.tax_currency:
        if invoice.tax_vat_amount is None:
            raise ValueError("tax_vat_amount is required when tax_currency is provided")
        if (invoice.total_vat < 0) != (invoice.tax_vat_amount < 0):
            raise ValueError("VAT amounts in invoice and tax currencies must have the same sign")
        accounting_tax_total = _a(root, "TaxTotal")
        _amount(accounting_tax_total, "TaxAmount", invoice.tax_vat_amount, validate_currency_code(invoice.tax_currency))
    for (category, rate), values in invoice.vat_breakdown().items():
        subtotal = _a(tax_total, "TaxSubtotal")
        _amount(subtotal, "TaxableAmount", values["base"], currency)
        _amount(subtotal, "TaxAmount", values["tax"], currency)
        tax_category = _a(subtotal, "TaxCategory")
        _e(tax_category, "ID", validate_vat_category(category))
        # Peppol BR-O-05/06/07: category O must not carry a VAT rate.
        if category != "O":
            _e(tax_category, "Percent", f"{rate:.2f}")
        if category in EXEMPT_CATEGORIES:
            reason = (invoice.exemption_text or "").strip()
            if not reason:
                raise ValueError(f"VAT category {category} requires an exemption reason")
            expected = DEFAULT_EXEMPTION_TEXT
            vat_ex_codes = VATEX_CATEGORY
            reason_code = reason.upper()
            if reason_code in vat_ex_codes:
                if vat_ex_codes[reason_code] != category:
                    raise ValueError(
                        f"VAT exemption reason code {reason} requires VAT category {vat_ex_codes[reason_code]}"
                    )
                _e(tax_category, "TaxExemptionReasonCode", reason_code)
            else:
                if category in expected and reason.casefold() != expected[category].casefold():
                    raise ValueError(
                        f"VAT category {category} requires exemption reason '{expected[category]}'"
                    )
                _e(tax_category, "TaxExemptionReason", reason)
        tax_scheme = _a(tax_category, "TaxScheme")
        _e(tax_scheme, "ID", "VAT")

    monetary = _a(root, "LegalMonetaryTotal")
    _amount(monetary, "LineExtensionAmount", sum((ln.net for ln in invoice.lines), Decimal("0")), currency)
    _amount(monetary, "TaxExclusiveAmount", invoice.total_net, currency)
    _amount(monetary, "TaxInclusiveAmount", invoice.total_gross, currency)
    if invoice.allowances:
        _amount(monetary, "AllowanceTotalAmount", sum((ac.amount for ac in invoice.allowances), Decimal("0")), currency)
    if invoice.charges:
        _amount(monetary, "ChargeTotalAmount", sum((ac.amount for ac in invoice.charges), Decimal("0")), currency)
    if invoice.prepaid_amount:
        _amount(monetary, "PrepaidAmount", invoice.prepaid_amount, currency)
    _amount(monetary, "PayableAmount", invoice.amount_due, currency)

    for index, line in enumerate(invoice.lines, 1):
        line_node = _a(root, "CreditNoteLine" if credit else "InvoiceLine")
        _e(line_node, "ID", index)
        _e(
            line_node,
            "CreditedQuantity" if credit else "InvoicedQuantity",
            line.quantity,
            unitCode=validate_unit_code(line.unit),
        )
        _amount(line_node, "LineExtensionAmount", line.net, currency)
        for ac in line.allowances:
            _allowance_charge(line_node, ac, currency, include_tax_category=False)
        for ac in line.charges:
            _allowance_charge(line_node, ac, currency, include_tax_category=False)

        item = _a(line_node, "Item")
        _e(item, "Description", line.description)
        _e(item, "Name", line.description)

        if line.item_classification_code:
            cc = _a(item, "CommodityClassification")
            attrs = {}
            if line.item_classification_scheme:
                attrs["listID"] = line.item_classification_scheme
            if line.item_classification_version:
                attrs["listVersionID"] = line.item_classification_version
            _e(cc, "ItemClassificationCode", line.item_classification_code, **attrs)
            if peppol and invoice.seller.country == "DK" and invoice.buyer.country == "DK" and line.item_classification_scheme == "TST":
                if line.item_classification_version not in {"19.05.01", "19.0501", "26.08.01", "26.0801"}:
                    raise ValueError("DK-R-003 requires UNSPSC version 19.05.01 or 26.08.01")
        tax_category = _a(item, "ClassifiedTaxCategory")
        _e(tax_category, "ID", validate_vat_category(line.vat_category))
        if line.vat_category != "O":
            _e(tax_category, "Percent", f"{line.vat_rate:.2f}")
        tax_scheme = _a(tax_category, "TaxScheme")
        _e(tax_scheme, "ID", "VAT")

        price = _a(line_node, "Price")
        _amount(price, "PriceAmount", line.unit_price, currency)
        if line.price_base_quantity is not None:
            _e(price, "BaseQuantity", line.price_base_quantity, unitCode=validate_unit_code(line.price_base_unit or line.unit))
        if line.gross_price is not None:
            discount = money(line.gross_price - line.unit_price)
            if discount > 0:
                price_ac = _a(price, "AllowanceCharge")
                _e(price_ac, "ChargeIndicator", "false")
                _amount(price_ac, "Amount", discount, currency)
                _amount(price_ac, "BaseAmount", line.gross_price, currency)

    return tostring(root, encoding="utf-8", xml_declaration=True)