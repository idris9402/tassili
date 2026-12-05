# Politique de sécurité / Security policy

## Signaler une vulnérabilité

Merci de **ne pas ouvrir d'issue publique** pour une faille de sécurité.

Utilisez l'onglet **Security → Report a vulnerability** de ce dépôt (signalement privé GitHub). Si cette option n'apparaît pas, ouvrez une issue intitulée « Security contact request » **sans détail technique** : nous vous répondrons pour convenir d'un canal privé.

Indiquez si possible la version, les étapes pour reproduire le problème et son impact.

Please do **not** open a public issue for a security problem. Use **Security → Report a vulnerability** on this repository. If that option is not available, open an issue titled "Security contact request" with no technical details and we will arrange a private channel.

## Périmètre

Tassili est un projet jeune, publié sous licence MIT, **sans garantie**. En particulier :

- Les fonctions de préparation Peppol / AS4 (signature, chiffrement, enveloppe) et l'API HTTP sont **expérimentales** et n'ont pas fait l'objet d'un audit de sécurité indépendant. Ne les utilisez pas en production sans revue.
- Tassili n'est ni un Access Point Peppol ni une plateforme agréée ; il ne certifie aucun document.

## Versions prises en charge

Seule la dernière version publiée reçoit des corrections.
