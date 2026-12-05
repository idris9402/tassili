# AGENTS.md — Tassili

Tassili is an open-core e-invoicing toolkit for French SMEs: JSON/CSV invoices → EN 16931 / Factur-X CII XML, optionally a Factur-X PDF (PDF/A-3 with the XML embedded).

## Setup and checks

```bash
pip install -e ".[dev,pdf]"
pytest -q
```

Run `pytest -q` before every commit; all tests must pass. CI also runs on Python 3.9, 3.12 and 3.13, so code must stay compatible with **Python 3.9** (use `from __future__ import annotations` for `X | None` hints, no `match`).

## Layout

- `tassili/model.py` — `Invoice`, `Party`, `Line`; amounts are `Decimal`, rounded half-up to 2 places via `money()`.
- `tassili/validate.py` — business rules and SIREN / French VAT checks; messages are in French.
- `tassili/cii.py` — `to_cii()` XML generation (profile `urn:cen.eu:en16931:2017`).
- `tassili/csv_import.py` — CSV batch import.
- `tassili/pdf.py` — optional Factur-X PDF (needs the `pdf` extra), plus `extract_xml`.
- `tassili/cli.py` — `check`, `convert [--pdf]`, `batch [--pdf]`, `extract`.
- `tests/`, `examples/` (fictitious data only), `scripts/check_schematron.py`.

## Rules

- **The core has zero runtime dependencies** (standard library only). Anything needing a third-party package belongs in an optional extra and must be imported lazily, with a clear message if it is missing.
- Never use `float` for money; use `Decimal`.
- User-facing messages and the README stay in French (README also has English where it already does).
- Examples and tests use only fictitious companies and valid-but-fake SIREN / VAT / IBAN numbers. Never add real personal or company data.
- Do **not** claim legal compliance. The `Conformance` workflow (veraPDF PDF/A-3b + official EN 16931 CII Schematron) only covers the cases in `examples/`; add an example for each new case (exemption, credit note, other currency, …) so it is checked too.
- Keep changes small and focused; add or update tests with every behavior change.
- Work on a branch and open a pull request; do not push to `main`.
