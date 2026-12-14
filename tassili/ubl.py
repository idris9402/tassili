        _e(ref, "ID", invoice.preceding_invoice)
        if invoice.preceding_invoice_date:
            _e(ref, "IssueDate", invoice.preceding_invoice_date.isoformat())

    _party(root, "AccountingSupplierParty", invoice.seller, require_endpoint=peppol)
    _party(root, "AccountingCustomerParty", invoice.buyer, require_endpoint=peppol)

    if invoice.payment_iban or invoice.payment_means_code or invoice.payment_id or invoice.payment_bic or invoice.payment_proprietary_id:
        payment = _a(root, "PaymentMeans")
        _e(payment, "PaymentMeansCode", invoice.payment_means_code or "58")
        if invoice.payment_id:
            _e(payment, "PaymentID", invoice.payment_id)
        if invoice.payment_iban or invoice.payment_bic or invoice.payment_proprietary_id:
            account = _a(payment, "PayeeFinancialAccount")
            if invoice.payment_iban:
                _e(account, "ID", invoice.payment_iban.replace(" ", ""))
            elif invoice.payment_proprietary_id:
                _e(account, "ID", invoice.payment_proprietary_id)
            if invoice.payment_bic:
                branch = _a(account, "FinancialInstitutionBranch")
                _e(branch, "ID", invoice.payment_bic)

    if invoice.payment_terms:
        payment_terms = _a(root, "PaymentTerms")
        _e(payment_terms, "Note", invoice.payment_terms)

    tax_total = _a(root, "TaxTotal")
    _amount(tax_total, "TaxAmount", invoice.total_vat, invoice.currency)

    for (category, rate), values in invoice.vat_breakdown().items():
        subtotal = _a(tax_total, "TaxSubtotal")
        _amount(subtotal, "TaxableAmount", values["base"], invoice.currency)
        _amount(subtotal, "TaxAmount", values["tax"], invoice.currency)
        tax_category = _a(subtotal, "TaxCategory")
        _e(tax_category, "ID", category)
        _e(tax_category, "Percent", f"{rate:.2f}")