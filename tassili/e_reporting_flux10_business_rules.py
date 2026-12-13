"""Business-rule validation helpers for French e-reporting Flux 10.

These checks cover a conservative, executable subset of the Flux 10 management
rules. They complement XSD validation; they do not claim to implement the full
DGFiP Annex 7 rule set.
"""

from decimal import Decimal
from typing import List

from .e_reporting_flux10 import Flux10Report


def _sum(values):
    total = Decimal("0")
    for value in values:
        total += Decimal(str(value))
    return total


def _validate_rate_totals(errors, owner: str, subtotals, *, payment: bool = False):
    seen_rates = set()
    for item in subtotals:
        rate = Decimal(str(item.rate))
        if rate < 0 or rate > 100:
            code = "BR-F10-061" if payment else "BR-F10-035"
            errors.append(f"{code}: {owner} contains an invalid VAT rate.")
        if rate in seen_rates:
            code = "BR-F10-062" if payment else "BR-F10-036"
            errors.append(
                f"{code}: {owner} contains duplicate VAT rate {rate}."
            )
        seen_rates.add(rate)

        amount = Decimal(str(item.amount if payment else item.taxable_amount))
        tax = None if payment else Decimal(str(item.tax_total))
        if amount < 0:
            code = "BR-F10-063" if payment else "BR-F10-037"
            errors.append(f"{code}: {owner} contains a negative amount.")
        if tax is not None and tax < 0:
            errors.append(f"BR-F10-038: {owner} contains a negative VAT amount.")
        if payment and not item.currency:
            errors.append(f"BR-F10-064: {owner} payment currency is required.")


def validate_flux10_business_rules(report: Flux10Report) -> List[str]:
    """Return business-rule findings for a Flux 10 report.

    An empty list means the implemented business checks passed. These checks
    are intentionally narrower than the complete DGFiP Annex 7 rules.
    """
    errors: List[str] = []
    document = report.document

    if not document.id:
        errors.append("BR-F10-001: ReportDocument.Id is required.")
    if not document.type_code:
        errors.append("BR-F10-002: ReportDocument.TypeCode is required.")
    elif document.type_code not in {"IN", "RE"}:
        errors.append(
            f"BR-F10-005: Unsupported ReportDocument.TypeCode: {document.type_code}."
        )
    if not document.sender.id or not document.sender.scheme_id:
        errors.append("BR-F10-003: Sender Id and schemeId are required.")
    if not document.issuer.id or not document.issuer.scheme_id:
        errors.append("BR-F10-004: Issuer Id and schemeId are required.")

    if report.transaction_period:
        if report.transaction_period.start > report.transaction_period.end:
            errors.append("BR-F10-010: Transaction period start must not be after end.")
    if report.payment_period:
        if report.payment_period.start > report.payment_period.end:
            errors.append("BR-F10-011: Payment period start must not be after end.")

    has_transactions = bool(report.invoices or report.transactions)
    has_payments = bool(report.invoice_payments or report.transaction_payments)

    if has_transactions and report.transaction_period is None:
        errors.append(
            "BR-F10-012: Transaction blocks require a transaction reporting period."
        )
    if has_payments and report.payment_period is None:
        errors.append(
            "BR-F10-013: Payment blocks require a payment reporting period."
        )

    # F10.1+F10.3 and F10.2+F10.4 are valid groupings. Transaction and
    # payment groups must remain separate within one transmission.
    if has_payments and has_transactions:
        errors.append(
            "BR-F10-020: Transaction blocks (10.1/10.3) and payment blocks "
            "(10.2/10.4) must not be combined in the same transmission."
        )

    invoice_ids = set()
    for invoice in report.invoices:
        if invoice.id in invoice_ids:
            errors.append(f"BR-F10-030: Duplicate invoice identifier: {invoice.id}.")
        invoice_ids.add(invoice.id)

        if report.transaction_period and not (
            report.transaction_period.start <= invoice.issue_date <= report.transaction_period.end
        ):
            errors.append(
                f"BR-F10-031: Invoice {invoice.id} issue date is outside "
                "the transaction reporting period."
            )

        if invoice.tax_exclusive_amount < 0:
            errors.append(f"BR-F10-037: Invoice {invoice.id} has a negative taxable amount.")
        if invoice.tax_amount < 0:
            errors.append(f"BR-F10-038: Invoice {invoice.id} has a negative VAT amount.")

        if invoice.tax_exclusive_amount != _sum(
            item.taxable_amount for item in invoice.tax_subtotals
        ):
            errors.append(
                f"BR-F10-032: Invoice {invoice.id} taxable subtotal total does not "
                "match TaxExclusiveAmount."
            )
        if invoice.tax_amount != _sum(item.tax_total for item in invoice.tax_subtotals):
            errors.append(
                f"BR-F10-033: Invoice {invoice.id} tax subtotal total does not "
                "match TaxAmount."
            )

        if invoice.seller_country and invoice.buyer_country:
            seller_country = invoice.seller_country.upper()
            buyer_country = invoice.buyer_country.upper()
            if seller_country == buyer_country == "FR":
                errors.append(
                    f"BR-F10-034: Invoice {invoice.id} is marked as international "
                    "but both seller and buyer countries are FR."
                )

        _validate_rate_totals(errors, f"Invoice {invoice.id}", invoice.tax_subtotals)

    for transaction in report.transactions:
        if report.transaction_period and not (
            report.transaction_period.start <= transaction.date <= report.transaction_period.end
        ):
            errors.append(
                "BR-F10-040: Transaction date is outside the transaction reporting period."
            )
        if transaction.tax_exclusive_amount < 0:
            errors.append(
                f"BR-F10-045: Transaction on {transaction.date} has a negative taxable amount."
            )
        if transaction.tax_total < 0:
            errors.append(
                f"BR-F10-046: Transaction on {transaction.date} has a negative VAT amount."
            )
        if transaction.transaction_count is not None and transaction.transaction_count < 0:
            errors.append(
                f"BR-F10-047: Transaction on {transaction.date} has a negative transaction count."
            )
        if transaction.tax_exclusive_amount != _sum(
            item.taxable_amount for item in transaction.tax_subtotals
        ):
            errors.append(
                f"BR-F10-041: Transaction on {transaction.date} taxable subtotals "
                "do not match TaxExclusiveAmount."
            )
        if transaction.tax_total != _sum(
            item.tax_total for item in transaction.tax_subtotals
        ):
            errors.append(
                f"BR-F10-042: Transaction on {transaction.date} tax subtotals "
                "do not match TaxTotal."
            )
        _validate_rate_totals(
            errors, f"Transaction on {transaction.date}", transaction.tax_subtotals
        )

    for item in report.invoice_payments:
        if report.payment_period and not (
            report.payment_period.start <= item.payment.date <= report.payment_period.end
        ):
            errors.append(
                f"BR-F10-050: Payment for invoice {item.invoice_id} is outside "
                "the payment reporting period."
            )
        if not item.invoice_id:
            errors.append("BR-F10-051: Invoice payment requires an invoice identifier.")
        _validate_payment_subtotals(
            errors, f"Payment for invoice {item.invoice_id}", item.payment
        )

    for payment in report.transaction_payments:
        if report.payment_period and not (
            report.payment_period.start <= payment.date <= report.payment_period.end
        ):
            errors.append(
                "BR-F10-052: Transaction payment date is outside the payment reporting period."
            )
        _validate_payment_subtotals(
            errors, f"Transaction payment on {payment.date}", payment
        )

    # F10.3 B2C transaction data are daily aggregated in the transmission model.
    seen_transaction_dates = set()
    for transaction in report.transactions:
        if transaction.date in seen_transaction_dates:
            errors.append(
                f"BR-F10-044: Multiple F10.3 transaction totals found for {transaction.date}; "
                "B2C transactions must be daily aggregated."
            )
        seen_transaction_dates.add(transaction.date)

    return errors


def _validate_payment_eligibility(errors, owner: str, payment) -> None:
    # DGFiP payment e-reporting applies when VAT becomes chargeable on
    # collection. It is not required for VAT-on-debits or reverse-charge
    # operations. The model fields are optional so callers are not forced to
    # assert facts they do not know.
    if payment.vat_due_on_payment is False:
        errors.append(
            f"BR-F10-065: {owner} is not eligible for payment e-reporting "
            "because VAT is not due on collection."
        )
    if payment.reverse_charge is True:
        errors.append(
            f"BR-F10-066: {owner} is not eligible for payment e-reporting "
            "because the operation is reverse-charge."
        )
    if payment.is_service is False:
        errors.append(
            f"BR-F10-067: {owner} is not eligible for payment e-reporting "
            "because the operation is marked as a non-service."
        )


def _validate_payment_subtotals(errors, owner: str, payment) -> None:
    _validate_payment_eligibility(errors, owner, payment)
    _validate_rate_totals(errors, owner, payment.subtotals, payment=True)


def is_valid_flux10_business_rules(report: Flux10Report) -> bool:
    """Return True when the implemented Flux 10 business checks pass."""
    return not validate_flux10_business_rules(report)
