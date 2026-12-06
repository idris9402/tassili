# Changelog

## Unreleased
- CLI: `--format ubl` for `convert`, `batch` and `batch-xlsx` writes UBL 2.1 (`<number>.ubl.xml`). CII stays the default. A Factur-X PDF always embeds the CII XML.
- Peppol: SBDH and AS4 fixes (HeaderVersion, COUNTRY_C1 scope, AP party id type).
- CLI: output file names can no longer leave the output folder.
- English README, CONTRIBUTING.md and SECURITY.md.

## 0.1.0
- First version: validation and EN 16931 / Factur-X XML generation.
