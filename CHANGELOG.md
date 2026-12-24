# Changelog

## 0.2.1 (2026-12-24)
- Fix: the core install (`pip install -e .`) no longer needs the `pdf` extra. In 0.2.0, every `tassili` command failed with `No module named 'pikepdf'`. CI now tests the core-only install.
- CLI: a short French message for an unreadable input file or invalid JSON instead of a traceback.

## 0.2.0 (2026-12-16)
- Peppol BIS Billing 3.1.0: conformance CI is pinned to the real 3.1.0 tag (it used an older commit) and now runs the Peppol Schematron on UBL and CII samples for every VAT category. CII for the `peppol` profile now carries the Peppol business process and customization IDs; Factur-X PDFs keep the plain EN 16931 context (`to_cii(inv, peppol_context=False)`).
- CII: element order follows the UN/CEFACT D16B sequences (settlement, payment terms, monetary summation, line prices, delivery); CI validates generated CII against the official XSD.
- Stricter rules: VAT category O forbids seller/buyer VAT identifiers (BR-O-02..04); seller needs a VAT or registration identifier (BR-CO-26); VATEX codes must match the VAT category (including the Spanish codes); Peppol allowance reason codes (UNCL5189 subset); Belgian and Luxembourg VAT checksums (R062, R058); type codes 326/384/389 restricted by country (P0112); SK-R-001..007 warnings; CII payment means require an account only for codes 30 and 58.
- VATEX and exemption constants are now shared by CII and UBL.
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
