# 🧾 Tassili — Moteur européen de facturation électronique

**🇬🇧 English** · [🇫🇷 Français](#standards-suivis)

## Tassili in English

Tassili is an open-source Python engine to **check invoice data and generate European e-invoices**: EN 16931 XML in **UBL 2.1** and **UN/CEFACT CII**, and **Factur-X** PDF (a PDF with the XML embedded). It starts with France (SIREN, French VAT number, VAT rates and categories) and supports the **Peppol BIS Billing 3.1.0** profile (`"profile": "peppol"`) in both syntaxes, with the main Peppol country checks (DK, SE, SK, BE, LU, DE and others). Country rules are not exhaustive.

### What it does

- **Checks an invoice before it is sent**: SIREN (Luhn) and SIRET consistency, French VAT number (key computed from the SIREN), complete address, issue and due dates, VAT categories, IBAN format. Error messages are in French.
- **Exact totals** with `Decimal`, never floats.
- **Generates EN 16931 XML**: CII (default) or UBL 2.1 (Invoice and CreditNote), from the command line (`--format ubl`) or the Python API.
- **Factur-X PDF** with the XML embedded (optional extra).
- **Batch import** from CSV or Excel, one invoice file per number.
- **Optional validation** of generated XML against the official artifacts: XSD, then EN 16931, then Peppol rules. The result is `INVALID` if a mandatory step was not run, so well-formed XML is never reported as compliant.

### Quick start

```bash
git clone https://github.com/idris9402/tassili && cd tassili
pip install -e .                 # core: no dependencies, Python 3.9+

tassili check examples/facture.json
tassili convert examples/facture.json -o out/            # CII XML
tassili convert examples/facture.json -o out/ --format ubl   # UBL 2.1 XML (*.ubl.xml)
tassili batch examples/factures.csv --seller examples/vendeur.json -o out/
```

Optional extras: `".[validation]"`, `".[pdf]"`, `".[excel]"`, `".[api]"`.

As a library:

```python
import json
from tassili import Invoice, validate, to_cii, to_ubl

inv = Invoice.from_dict(json.load(open("examples/facture.json", encoding="utf-8")))
report = validate(inv)           # {"ok": True, "errors": [], "warnings": []}
cii_xml = to_cii(inv)            # bytes
ubl_xml = to_ubl(inv)            # bytes
```

### For developers testing it

- **Peppol conformance in CI**: generated UBL and CII samples for every VAT category (S, Z, E, AE, K, G, O; invoice and credit note) are checked against the official XSD, the EN 16931 Schematron and the Peppol 3.1.0 Schematron. See `.github/workflows/conformance.yml`.
- **Known limits**: Peppol Schematron runs on generated samples, not on your own data, so run `tassili validate` with the official artifacts on your cases. Deposit invoices and 503 credit notes are not supported. Some Peppol 3.1.0 country rules (for example Slovak ones) are warnings only. The Spanish VATEX category mapping is our reading of the code list.
- **Feedback**: open an issue with an anonymised invoice that Tassili refuses or renders wrongly. Strict refusals are often intended (for example VAT category O with a VAT number); the error message names the rule.

### What it is not

- It **does not send invoices**. Legal transmission goes through an approved platform; always check with your accountant.
- It **does not certify anything**. A generated PDF or XML must not be presented as certified without external validation.
- The **Peppol / AS4 preparation code and the HTTP API are experimental** and have not been independently audited (see [SECURITY.md](SECURITY.md)). Tassili is not a Peppol Access Point.

### Contributing

Issues and pull requests are welcome, in English or French. See [CONTRIBUTING.md](CONTRIBUTING.md) (French) for the setup and rules: a test with every behaviour change, `Decimal` for money, no new dependency in the core.

---


Tassili est un moteur open source pour construire et valider des factures électroniques européennes autour de EN 16931, UBL 2.1, CII et Factur-X.

## Standards suivis

- EN 16931 validation artefacts : **1.3.17**
- Peppol BIS Billing : **3.1.0 / 2026-Q4**
- Syntaxes : **UBL 2.1** et **UN/CEFACT CII**
- Documents : Invoice et CreditNote

Les artefacts officiels sont récupérés séparément par la CI ; ils ne sont pas copiés dans le paquet Tassili. La documentation Peppol décrit une validation en étapes : syntaxe, EN 16931 puis règles CIUS/Peppol. Les release notes 3.1.0 indiquent une publication le 23 novembre 2026 et une date obligatoire au 22 février 2027.

## Fonctionnalités

- Modèle européen de facture avec parties internationales
- Couche française : SIREN, TVA française, taux et catégories
- Calcul exact des totaux avec Decimal
- Génération CII EN 16931
- Génération UBL 2.1 Invoice / CreditNote
- Profil Peppol BIS Billing 3.1.0 en UBL et en CII (identifiants de processus et de personnalisation, contrôles pays)
- Validation UBL et CII : XML → XSD → EN 16931 → Peppol
- Rapport CLI ou JSON avec identifiants de règles
- PDF Factur-X avec XML embarqué
- Import CSV par lots
- Import Excel par lots
- API HTTP Cloud MVP
- Authentification utilisateur par sessions Bearer et rôles d'organisation
- Backend SQLite pour développement et PostgreSQL pour déploiement Cloud
- Tests automatisés et workflow de conformance

## Installation

    pip install -e .
    pip install -e ".[validation]"
    pip install -e ".[pdf]"
    pip install -e ".[excel]"
    pip install -e ".[api]"

## Utilisation

    tassili check examples/facture.json
    tassili convert examples/facture.json -o out/
    tassili convert examples/facture.json -o out/ --format ubl   # syntaxe UBL 2.1 (fichier *.ubl.xml)
    tassili batch examples/factures.csv --seller examples/vendeur.json -o out/
    tassili batch-xlsx factures.xlsx --seller examples/vendeur.json -o out/

### Validation UBL ou CII

    tassili validate out/document.xml --xsd path/to/document.xsd --cen-xslt path/to/EN16931-validation.xslt --peppol-xslt path/to/PEPPOL-validation.xslt

Pour un rapport machine-readable :

    tassili validate out/document.xml --cen-xslt path/to/EN16931-validation.xslt --peppol-xslt path/to/PEPPOL-validation.xslt --json

Le résultat est INVALID si une étape obligatoire n'a pas été exécutée. Cela évite de confondre XML bien formé avec document conforme.

### API

    pip install -e ".[api]"
    uvicorn tassili.api:app --host 0.0.0.0 --port 8000

Endpoints Cloud MVP :
- GET /health
- GET / — browser dashboard
- POST /v1/auth/login
- POST /v1/auth/logout
- GET /v1/auth/me
- POST /v1/auth/bootstrap-password
- POST /v1/organizations
- POST /v1/organizations/users
- GET/POST /v1/customers
- GET/POST /v1/products
- GET/POST /v1/invoices
- POST/GET /v1/documents — document archive and retrieval
- GET /v1/audit-log — organization audit trail
- POST /v1/invoices/validate
- POST /v1/invoices/render

The API supports two authentication modes:
- server-to-server `X-API-Key` via `TASSILI_API_KEY`;
- user login via `POST /v1/auth/login`, returning a short-lived Bearer session token.

Organization-scoped endpoints require `X-Organization-ID`. Session users can only access their own organization; owner/admin roles are required to create users.
New organizations require an owner email and password. Existing SQLite users created before real login can be migrated with the API-key protected `POST /v1/auth/bootstrap-password`.

SQLite is the zero-configuration development backend via `TASSILI_DB_PATH` (default: `tassili.db`). For PostgreSQL, install `tassili[postgres]` and set `TASSILI_DATABASE_URL` to a PostgreSQL connection URL. The PostgreSQL extra is pinned below 3.3 so the project remains compatible with Python 3.9; current Psycopg 3.3 releases no longer support Python 3.9.

L'API génère CII et UBL, mais ne prétend pas être un Access Point Peppol ni une plateforme agréée française.

### Peppol / AS4 (préparation locale)

Tassili prépare localement les éléments nécessaires à un échange Peppol : participant IDs, découverte SMP/SML, SBDH, enveloppe AS4, signature X.509, chiffrement du payload et parsing des receipts. Le smoke test hors réseau se lance avec :

    python scripts/peppol_smoke.py

Aucun envoi réseau n'est effectué par ce smoke test. L'envoi réel nécessite des certificats Peppol AP valides, un endpoint AP et un environnement d'interopérabilité. Le profil Peppol AS4 visé est peppol-transport-as4-v2_0.

### PDF Factur-X

    pip install -e ".[pdf]"
    tassili convert examples/facture.json -o out/ --pdf
    tassili extract out/F-2026-0042.pdf

La génération PDF est distincte de la validation de conformité. Un PDF produit par Tassili ne doit pas être présenté comme certifié sans validation externe effective.

## Architecture

    JSON / CSV / Excel / API
              |
              v
        Tassili Core
         /    |    \
        v     v     v
      CII    UBL    Factur-X PDF
        |     |          |
        v     v          v
      EN16931 XSD     PDF/A + XML
              |
              v
         Peppol BIS
              |
              v
      opérateur de transmission

## Feuille de route

- [x] Modèle européen
- [x] CII EN 16931
- [x] UBL 2.1 Invoice / CreditNote
- [x] Générateur Peppol UBL de base
- [x] Moteur de validation structuré
- [x] Validation CII / UBL dans le moteur
- [x] Rapport JSON
- [x] Import CSV
- [x] Import Excel
- [x] API HTTP MVP
- [x] CI EN 16931 / Peppol / PDF
- [ ] Validation Factur-X complète : PDF/A-3 + XML + profil + tests externes
- [ ] Couche France complète et règles pays détaillées
- [x] Authentification API par clé
- [x] Authentification utilisateur par sessions Bearer
- [x] Organisations et rôles
- [x] Persistance SQLite + audit log MVP
- [x] Interface web Tassili Cloud MVP
- [x] Gestion clients / produits / factures MVP
- [x] PostgreSQL backend
- [x] Stockage documentaire / archivage
- [x] Audit trail consultable
- [x] Réception et archivage (authenticated inbound document intake + idempotent SHA-256 archive)
- [ ] Intégration avec un opérateur de transmission autorisé
- [ ] Tests de conformité externes avant toute revendication de certification

## Tassili Cloud

Le cœur open source peut rester gratuit. Une future version Cloud pourra ajouter création de factures, clients, produits, modèles, PDF Factur-X, API, import Excel, archivage, comptes multi-utilisateurs et connexion à un opérateur de transmission approprié.

Les prix commerciaux seront définis après validation du MVP.

## Licence

MIT

Les artefacts EN 16931 officiels restent sous leur propre licence ; Tassili les utilise comme dépendances externes de validation.
