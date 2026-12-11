# Tassili : guide de test pour un cabinet comptable

Ce guide tient en une page. Il permet de tester Tassili sur quelques cas de factures réels et de dire ce qui manque. Aucune connaissance de Python n'est nécessaire, mais il faut un poste avec Python 3.9 ou plus récent.

## Ce que Tassili fait, et ne fait pas

- Il **contrôle** des données de facture (SIREN/SIRET, n° de TVA, adresses, dates, catégories de TVA, IBAN) et calcule les totaux avec une arithmétique décimale exacte.
- Il **génère** des fichiers EN 16931 : XML CII (par défaut) ou UBL 2.1, et un PDF Factur-X (PDF avec le XML embarqué).
- Il **ne transmet pas** de factures et ne **certifie** rien. La transmission légale passe par une plateforme agréée. L'envoi Peppol/AS4 et l'API HTTP sont expérimentaux, et Tassili n'est pas un point d'accès Peppol.
- Le projet est jeune : l'objectif de ce test est justement de trouver ce qui manque.

## 1. Installation (5 minutes)

```bash
git clone https://github.com/idris9402/tassili
cd tassili
pip install -e .
```

Options : `pip install -e ".[pdf]"` pour le PDF Factur-X, `".[excel]"` pour l'import Excel, `".[validation]"` pour la validation contre les artefacts officiels.

## 2. Premier essai

```bash
tassili check examples/facture.json
tassili convert examples/facture.json -o out/
tassili convert examples/facture.json -o out/ --format ubl
```

`check` affiche les erreurs (en français) ou les totaux HT, TVA et TTC. `convert` écrit le XML dans `out/`.

## 3. Tester vos propres cas

Copiez `examples/facture.json`, modifiez-le, puis lancez `tassili check` et `tassili convert`. Champs utiles :

| Cas | Comment le saisir |
|---|---|
| Avoir | `"type_code": "381"` |
| Plusieurs taux de TVA | un `"vat_rate"` différent par ligne (20, 10, 5.5, 2.1) |
| Exonération, autoliquidation | `"vat_category": "E"` ou `"AE"`, `"vat_rate": 0`, et la mention légale dans `"note"` |
| Beaucoup de factures | `tassili batch factures.csv --seller vendeur.json -o out/` (modèle : `examples/factures.csv`) |

Pour valider le XML contre les artefacts officiels (XSD, EN 16931, Peppol), voir le README, section validation. Un résultat `INVALID` est affiché si une étape obligatoire n'a pas été exécutée : un XML bien formé n'est jamais présenté comme conforme.

## 4. Les retours qui aident le plus

1. Un cas de facture réel (anonymisé) que Tassili refuse ou traite mal.
2. Une mention ou une donnée obligatoire qui manque dans le XML.
3. Un message d'erreur peu clair.
4. Ce que vos clients attendent en entrée (Excel, CSV, export de leur logiciel).

Des cas types fictifs sont dans `examples/cas-types/` (franchise en base, plusieurs taux de TVA, facture finale après acompte, facture déjà réglée, avoir 381 avec référence). Pas encore gérés : la facture d'acompte elle-même et l'avoir 503. Dites-nous si c'est bloquant.

## 5. Envoyer un retour

- Une *issue* GitHub : https://github.com/idris9402/tassili/issues
- Ou un message à l'auteur, Aissa Idris, par LinkedIn.

Ne joignez jamais de vraies données clients sans les avoir anonymisées.
