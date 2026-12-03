# Contribuer à Tassili

Merci de votre intérêt ! Tassili est volontairement petit : zéro dépendance, Python 3.9+, messages d'erreur en français.

## Mise en place

```bash
git clone https://github.com/idris9402/tassili
cd tassili
pip install -e ".[dev]"
pytest
```

## Règles simples

- Chaque changement de comportement vient avec un test dans `tests/`.
- Les montants utilisent `Decimal` (jamais `float`).
- Pas de nouvelle dépendance sans discussion préalable dans une issue : le cœur reste sans dépendance.
- Les messages destinés à l'utilisateur final sont en français.

## Idées de premières contributions

- Validation Schematron officielle EN 16931 (voir la feuille de route du README)
- Nouveaux contrôles dans `tassili/validate.py` (avec un test qui échoue avant, passe après)
- Exemples de factures (avoir, TVA à taux réduit, autoliquidation)

Ouvrez une *issue* avant un gros changement pour qu'on s'accorde sur l'approche.
