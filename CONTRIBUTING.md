# Contribuer à Tassili

Merci de votre intérêt ! Le cœur de Tassili reste sans dépendance obligatoire (Python 3.9+) ; les fonctions avancées (PDF, Excel, API, validation officielle) sont dans des extras optionnels. Les messages destinés à l'utilisateur final sont en français.

## Mise en place

```bash
git clone https://github.com/idris9402/tassili
cd tassili
pip install -e ".[dev]"
pytest
```

## Règles simples

- Chaque changement de comportement vient avec un test dans `tests/` (un test qui échoue avant le changement et passe après).
- Les montants utilisent `Decimal`, jamais `float`.
- Pas de nouvelle dépendance dans le cœur sans discussion préalable dans une issue ; une fonction qui en a besoin passe par un extra optionnel.
- Les données d'une facture ne doivent jamais servir telles quelles de nom de fichier ou de chemin.
- Tassili ne revendique aucune certification : ne présentez pas un document généré comme « conforme » sans validation externe.

## Idées de premières contributions

- Nouveaux contrôles de validation, avec le test qui les accompagne
- Exemples de factures (avoir, TVA à taux réduit, autoliquidation)
- Corrections ou traductions de la documentation

Ouvrez une *issue* avant un gros changement pour qu'on s'accorde sur l'approche.

Pour signaler une faille de sécurité, ne créez pas d'issue publique : voir [SECURITY.md](SECURITY.md).
