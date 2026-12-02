# Tassili

**Open-source Factur-X / EN 16931 e-invoicing toolkit for French SMEs.**
**Boîte à outils open source de facturation électronique (Factur-X / EN 16931) pour les PME françaises.**

From France's 2026 reform onward, businesses must be able to receive electronic invoices and progressively issue them. Tassili turns a simple JSON invoice into a **Factur-X PDF** (a readable PDF with the structured CII XML embedded) and checks it against the main EN 16931 business rules.

> 🇫🇷 À partir de la réforme 2026, les entreprises françaises doivent pouvoir recevoir, puis émettre, des factures électroniques. Tassili transforme une facture JSON en **PDF Factur-X** (PDF lisible + XML CII embarqué) et vérifie les principales règles de gestion EN 16931.

## Status — v0.1 (early MVP)

| Feature | State |
|---|---|
| JSON → CII XML (profile EN 16931) | ✅ |
| Factur-X PDF (XML embedded, PDF/A-3 metadata, embedded fonts, sRGB output intent) | ✅ |
| Business-rule pre-checks (BR-xx), SIREN / FR VAT / IBAN checks | ✅ subset |
| Extract XML from a Factur-X PDF | ✅ |
| Official EN 16931 Schematron validation | ❌ planned |
| PDF/A-3 conformance proof (veraPDF) | ❌ planned — not yet verified |
| Connection to a PA (plateforme agréée) / PPF | ❌ planned |
| Credit notes, allowances/charges, attachments | ❌ planned |

**Do not rely on v0.1 for legal compliance yet.** Validate output with an official validator before use in production.

## Install

```bash
pip install -e .          # from a clone of this repo
```

## Usage

```bash
tassili validate examples/invoice.json
tassili create   examples/invoice.json -o facture.pdf   # Factur-X PDF
tassili create   examples/invoice.json -o facture.xml   # XML only
tassili extract  facture.pdf                            # summary of embedded XML
tassili extract  facture.pdf -o out.xml
```

As a library:

```python
import json
from tassili import Invoice, build_xml, validate
from tassili.pdf import make_facturx

inv = Invoice.from_dict(json.load(open("examples/invoice.json")))
assert not [i for i in validate(inv) if i.level == "error"]
xml = build_xml(inv)
open("facture.pdf", "wb").write(make_facturx(inv, xml))
```

See [`examples/invoice.json`](examples/invoice.json) for the input format (fictitious data).

## Open-core

The core in this repository (generation, validation, CLI) is Apache-2.0. A hosted offering (PA connectivity, archiving, multi-user, API) is planned as the commercial layer.

## Development

```bash
pip install -e ".[dev]"
pytest
```

## License

Apache-2.0. Bundled DejaVu fonts: see `src/tassili/fonts/LICENSE-DejaVu.txt`.
