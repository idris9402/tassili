# Cas types

Factures **fictives** pour tester un moteur ou une conversion EN 16931. Chaque fichier se teste avec :

```bash
tassili check examples/cas-types/01-franchise-en-base.json
tassili convert examples/cas-types/01-franchise-en-base.json -o out/ --format ubl
```

| Cas | Fichier | État dans Tassili |
|---|---|---|
| Franchise en base (catégorie E, mention 293 B) | `01-franchise-en-base.json` | Géré : la mention est écrite comme motif d'exonération (BT-120) |
| Plusieurs taux de TVA, beaucoup de lignes (arrondi par taux) | `02-plusieurs-taux-tva.json` | Géré : arrondi par ligne, TVA arrondie une fois par taux |
| Facture finale après acompte | `03-facture-finale-apres-acompte.json` | Géré : `prepaid_amount` (BT-113), net à payer (BT-115) |
| Facture déjà réglée à l'émission (net à payer 0, sans moyen de paiement) | `04-facture-deja-reglee.json` | Géré |
| Avoir 381 qui référence la facture d'origine | `05-avoir-381.json` | Géré : `preceding_invoice` (BT-25) et `preceding_invoice_date` (BT-26) |

## Pas encore géré

- La **facture d'acompte** elle-même et l'**avoir 503 à prix négatifs** : seuls les types 380, 381, 384 et 389 sont acceptés pour l'instant, et aucune quantité ni aucun prix négatif n'est autorisé (c'est voulu, conforme à EN 16931).
- Ces fichiers ne remplacent pas la validation officielle (XSD, EN 16931, Peppol) : voir la section validation du README.

## Contribuer un cas

Ouvrez une pull request avec un fichier JSON fictif (aucune donnée réelle) et une ligne dans le tableau ci-dessus indiquant ce que Tassili fait aujourd'hui, même si c'est un échec.
