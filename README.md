# 🧾 Tassili — Facturation électronique simple pour les PME

**La facture électronique devient obligatoire en France.** Toutes les entreprises doivent pouvoir *recevoir* des factures électroniques depuis septembre 2026, et les PME / micro-entreprises devront les *émettre* à partir de septembre 2027 — au format structuré **EN 16931** (Factur-X, UBL ou CII), transmises via une plateforme agréée (PA).

Des millions de TPE, artisans et indépendants facturent encore avec Word, Excel ou un PDF. **Tassili** transforme leurs factures en XML conforme, en vérifiant d'abord les erreurs qui feraient rejeter la facture.

```
 JSON / CSV / Excel  ──►  Tassili check  ──►  Tassili convert  ──►  XML CII (Factur-X EN 16931)
                         (SIREN, TVA, totaux,                       prêt pour votre plateforme agréée
                          mentions obligatoires)
```

## Fonctionnalités

- ✅ **Contrôles avant envoi** : SIREN (clé de Luhn), n° de TVA FR (clé calculée), taux de TVA français, catégories de TVA, dates, IBAN, adresses
- 🧮 **Calcul exact** des totaux HT / TVA / TTC et ventilation par taux (arithmétique décimale, pas de flottants)
- 📄 **Génération XML CII** profil EN 16931 (le XML embarqué dans un Factur-X)
- 📦 **Mode lot** : un CSV exporté d'Excel → une facture XML par numéro
- 🇫🇷 Messages d'erreur en français · zéro dépendance · Python 3.9+

## Installation

```bash
pip install -e .
```

## Utilisation

```bash
tassili check examples/facture.json
tassili convert examples/facture.json -o out/
tassili batch examples/factures.csv --seller examples/vendeur.json -o out/
```

```
Facture F-2026-0042: OK  HT 2441.00 · TVA 477.91 · TTC 2918.91 EUR
  → out/F-2026-0042.xml
```

En Python :

```python
from tassili import Invoice, validate, to_cii

inv = Invoice.from_json("facture.json")
report = validate(inv)
if report["ok"]:
    open("facture.xml", "wb").write(to_cii(inv))
```

## PDF Factur-X (optionnel, expérimental)

Le cœur n'a aucune dépendance. Pour produire en plus un **PDF Factur-X** (PDF lisible + XML embarqué, métadonnées PDF/A-3, polices intégrées) :

```bash
pip install -e ".[pdf]"
tassili convert examples/facture.json -o out/ --pdf     # → out/F-2026-0042.xml + .pdf
tassili batch examples/factures.csv --seller examples/vendeur.json -o out/ --pdf
tassili extract out/F-2026-0042.pdf                     # affiche le XML embarqué
```

⚠️ Non encore validé avec veraPDF (conformité PDF/A-3) ni avec le Schematron officiel EN 16931 : ne pas considérer comme conforme sans validation externe.

## Tassili Cloud (payant)

Le cœur reste gratuit et open source (MIT). **Tassili Cloud** ajoute :

- 🌐 Interface web : créer une facture en 1 minute, sans rien installer
- 📎 PDF Factur-X **certifié conforme** (validation PDF/A-3 + Schematron EN 16931 à chaque envoi), modèles de facture personnalisés (logo, mentions)
- 🔌 Connexion directe aux plateformes agréées (PA) pour l'envoi et la réception
- 📥 Import depuis Excel, Sage, EBP, QuickBooks · archivage légal 10 ans
- 👨‍💼 Espace expert-comptable multi-clients

| Offre | Prix | Pour |
|---|---|---|
| Open Source | Gratuit | Développeurs |
| Solo | 9 € / mois | Indépendants, auto-entrepreneurs — 50 factures |
| PME | 29 € / mois | Petites entreprises — illimité |
| Cabinet | 99 € / mois | Experts-comptables — 50 clients |

## Feuille de route
- [ ] Export UBL 2.1
- [ ] PDF Factur-X (extra optionnel)
- [ ] Validation Schematron officielle EN 16931
- [ ] Réception et lecture des factures fournisseurs

> ⚠️ Tassili prépare des fichiers conformes au format ; l'envoi légal passe par une plateforme agréée. Vérifiez toujours avec votre expert-comptable.

## Licence
MIT
