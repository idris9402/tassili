# 🧾 Tassili — Moteur européen de facturation électronique

Tassili est un moteur open source pour construire et valider des factures électroniques européennes autour de EN 16931, UBL 2.1, CII et Factur-X.

Le projet distingue volontairement :
- le format et la conformité documentaire (EN 16931 / Peppol / Factur-X) ;
- la couche pays (par exemple France : SIREN, SIRET, TVA FR) ;
- l'acheminement légal via un opérateur / une plateforme disposant des autorisations nécessaires.

Peppol BIS Billing 3.1.0 est une CIUS de EN 16931. Sa validation officielle est organisée par étapes : syntaxe UBL, EN 16931, puis règles CIUS/Peppol.

## Fonctionnalités

- Modèle européen de facture avec parties internationales
- Calcul exact des totaux avec Decimal
- Génération CII EN 16931
- Génération UBL 2.1 Invoice / CreditNote
- Support du profil Peppol dans le générateur UBL
- PDF Factur-X avec XML embarqué
- Import CSV par lots
- Validation structurée UBL XSD → EN 16931 → Peppol
- Rapport CLI ou JSON avec identifiants de règles
- Tests automatisés
- Artefacts officiels EN 16931 version 1.3.17 utilisés en CI
- Validation Peppol BIS Billing 3.1.0 / 2026-Q4 en CI

## Installation

    pip install -e .
    pip install -e ".[validation]"

## Utilisation

    tassili check examples/facture.json
    tassili convert examples/facture.json -o out/
    tassili batch examples/factures.csv --seller examples/vendeur.json -o out/

### Validation UBL

Pour une validation complète, fournir les artefacts officiels locaux :

    tassili validate out/peppol-ubl.xml --xsd path/to/UBL-Invoice-2.1.xsd --cen-xslt path/to/EN16931-UBL-validation.xslt --peppol-xslt path/to/PEPPOL-EN16931-UBL.xslt

Le résultat est INVALID si une des trois étapes n'a pas été exécutée. Cela évite de confondre XML bien formé avec facture conforme.

Pour une intégration API :

    tassili validate out/peppol-ubl.xml --cen-xslt path/to/EN16931-UBL-validation.xslt --peppol-xslt path/to/PEPPOL-EN16931-UBL.xslt --json

## PDF Factur-X

    pip install -e ".[pdf]"
    tassili convert examples/facture.json -o out/ --pdf
    tassili extract out/F-2026-0042.pdf

La génération PDF est distincte de la validation de conformité. Un PDF produit par Tassili ne doit pas être présenté comme certifié sans validation externe effective.

## Architecture

    JSON / CSV / API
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
       Peppol BIS 3.1.0
            |
            v
    plateforme de transmission

## Feuille de route

- [x] Modèle européen
- [x] CII EN 16931
- [x] UBL 2.1 Invoice / CreditNote
- [x] Générateur Peppol UBL de base
- [x] Moteur de validation structuré
- [x] Rapport JSON
- [x] CI EN 16931 / Peppol
- [ ] Validation CII complète intégrée au même moteur
- [ ] Validation Factur-X PDF/A-3 + XML + profil
- [ ] Couche France complète
- [ ] API HTTP
- [ ] Authentification et comptes
- [ ] Stockage/archivage
- [ ] Import Excel
- [ ] Interface web Tassili Cloud
- [ ] Intégration avec un opérateur autorisé pour l'émission/réception
- [ ] Tests de conformité externes avant toute revendication de certification

## Tassili Cloud

Le cœur open source peut rester gratuit. Une future version Cloud pourra ajouter :
- création et gestion des factures ;
- clients, produits et modèles ;
- PDF Factur-X ;
- API ;
- import Excel ;
- archivage ;
- comptes multi-utilisateurs ;
- connexion à un opérateur de transmission approprié.

Les prix commerciaux seront définis après validation du MVP.

## Licence

MIT

Les artefacts officiels EN 16931 sont distribués sous EUPL 1.2. Tassili ne les vend ni ne les présente comme sa propre œuvre ; la CI les récupère comme dépendances de validation externes.
