# Changelog

## Unreleased
- `prepaid_amount` (BT-113): amount already paid (deposit, invoice settled at issue). The amount due (BT-115) is the total with VAT minus this amount, in CII (`TotalPrepaidAmount`), UBL (`PrepaidAmount`), the PDF and `tassili check`.
- `preceding_invoice` / `preceding_invoice_date` (BT-25 / BT-26): a credit note can reference the original invoice (CII `InvoiceReferencedDocument`, UBL `BillingReference`). `validate` warns when a 381 credit note has none.
- `vat_exemption_reason` (BT-120, falls back to `note`): written as the exemption reason for categories E, AE, K, G and O, in CII and UBL.
- `examples/cas-types/`: five fictitious invoices (franchise en base, several VAT rates, final invoice after a deposit, invoice settled at issue, credit note) with tests, and a README listing what is and is not handled. Deposit invoices and 503 credit notes are still not supported.

## 0.1.1
- CLI: `--format ubl` for `convert`, `batch` and `batch-xlsx` writes UBL 2.1 (`<number>.ubl.xml`). CII stays the default. A Factur-X PDF always embeds the CII XML.
- Peppol: SBDH and AS4 fixes (HeaderVersion, COUNTRY_C1 scope, AP party id type).
- CLI: output file names can no longer leave the output folder.
- English README, CONTRIBUTING.md and SECURITY.md.

## 0.1.0
- First version: validation and EN 16931 / Factur-X XML generation.
