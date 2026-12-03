# 🧾 Tassili — Facturation électronique simple pour les PME

**La facture électronique devient obligatoire en France.** Toutes les entreprises doivent pouvoir *recevoir* des factures électroniques depuis septembre 2026, et les PME / micro-entreprises devront les *émettre* à partir de septembre 2027 — au format structuré **EN 16931** (Factur-X, UBL ou CII), transmises via une plateforme agréée (PA).

Des millions de TPE, artisans et indépendants facturent encore avec Word, Excel ou un PDF. **Tassili** transforme leurs factures en XML conforme, en vérifiant d'abord les erreurs qui feraient rejeter la facture.

```
 JSON / CSV / Excel  ──►  Tassili check  ──►  Tassili convert  ──►  XML CII (Factur-X) ou UBL 2.1
                         (SIREN, TVA, totaux,                       EN 16931, prêt pour votre
                          mentions obligatoires)                    plateforme agréée
```

## Fonctionnalités

- ✅ **Contrôles avant envoi** : SIREN (clé de Luhn), n° de TVA FR (clé calculée), taux de TVA français, catégories de TVA, dates, IBAN, adresses
- 🧮 **Calcul exact** des totaux HT / TVA / TTC et ventilation par taux (arithmétique décimale, pas de flottants)
- 📄 **Génération XML CII** profil EN 16931 (le XML embarqué dans un Factur-X)
- 🌍 **Génération XML UBL 2.1** profil EN 16931 (factures et avoirs)
- 📦 **Mode lot** : un CSV exporté d'Excel → une facture XML par numéro
- 🇫🇷 Messages d'erreur en français · zéro dépendance · Python 3.9+

## Installation

```bash
pip install -e .
```

## Utilisation

```bash
tassili check examples/facture.json
tassili convert examples/facture.json -o out/                 # CII (Factur-X), par défaut
tassili convert examples/facture.json -o out/ --format ubl    # UBL 2.1
tassili batch examples/factures.csv --seller examples/vendeur.json -o out/
```

```
Facture F-2026-0042: OK  HT 2441.00 · TVA 477.91 · TTC 2918.91 EUR
  → out/F-2026-0042.xml
```

En Python :

```python
from tassili import Invoice, validate, to_cii, to_ubl

inv = Invoice.from_json("facture.json")
report = validate(inv)
if report["ok"]:
    open("facture.xml", "wb").write(to_cii(inv))        # CII / Factur-X
    open("facture.ubl.xml", "wb").write(to_ubl(inv))    # UBL 2.1
```

## Développement

```bash
pip install -e ".[dev]"
pytest
```

Les contributions sont les bienvenues : voir [CONTRIBUTING.md](CONTRIBUTING.md).

## Tassili Cloud (à venir)

> 🚧 **Pas encore disponible.** Tassili Cloud est une offre payante en projet : rien n'est vendu aujourd'hui et les tarifs ci-dessous sont indicatifs. Seul le cœur open source ci-dessus existe.

Le cœur reste gratuit et open source (MIT). **Tassili Cloud** ajouterait :

- 🌐 Interface web : créer une facture en 1 minute, sans rien installer
- 📎 PDF Factur-X complet (PDF/A-3 + XML embarqué)
- 🔌 Connexion directe aux plateformes agréées (PA) pour l'envoi et la réception
- 📥 Import depuis Excel, Sage, EBP, QuickBooks · archivage légal 10 ans
- 👨‍💼 Espace expert-comptable multi-clients

| Offre | Prix indicatif | Pour |
|---|---|---|
| Open Source | Gratuit | Développeurs |
| Solo | 9 € / mois | Indépendants, auto-entrepreneurs — 50 factures |
| PME | 29 € / mois | Petites entreprises — illimité |
| Cabinet | 99 € / mois | Experts-comptables — 50 clients |

## Feuille de route
- [x] Export UBL 2.1
- [ ] PDF Factur-X (extra optionnel)
- [ ] Validation Schematron officielle EN 16931
- [ ] Réception et lecture des factures fournisseurs

> ⚠️ Tassili prépare des fichiers conformes au format ; l'envoi légal passe par une plateforme agréée. Les contrôles intégrés couvrent les erreurs courantes mais ne remplacent pas la validation Schematron officielle (pas encore intégrée). Vérifiez toujours avec votre expert-comptable.

## Licence
MIT
