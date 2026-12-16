# Qualification de M1 • 16 décembre 2026

**76 tests Django réussis en 16,054 s, aucun échec et aucun test ignoré.** La suite utilise PostgreSQL 16 sur une base de test créée puis supprimée par Django. Les essais HTTP dans Docker sont comptabilisés séparément.

## Périmètre automatisé

| Fichier dans tests/ | Nombre | Contrôles principaux |
|---|---:|---|
| test_units.py | 13 | Conversion de dates, contact, spécialité, estimation, capacité et retards |
| test_nlp.py | 4 | Extraction des informations de la demande |
| test_import.py | 17 | Excel historique et fictif, validation, anonymisation, rejeu, protection des réservations et contraintes SQL |
| test_services.py | 7 | Préférences v1, choix du médecin, disponibilités devenues obsolètes, suggestions |
| test_api.py | 11 | Authentification, réservation, disponibilités et rejeu |
| test_contract.py | 10 | Schémas OpenAPI, refus d’accès, journaux, erreurs, délai SQL réel |
| test_queue.py | 12 | File, priorités, historique, clôture, accès personnel et opérations concurrentes |
| test_concurrency.py | 2 | Huit demandes simultanées sur un rang et rejeu de la même demande |

Le classeur original a été importé deux fois dans la base de test. Résultat après rejeu, 681 réservations avec les mêmes identifiants, 180 journées médecin, 1 479 places libres et aucun trou dans les rangs.

Les régressions corrigées concernent une date ISO reconnue comme téléphone, le terme « confirmer » interprété comme IRM, les noms de médecins partageant un préfixe, la date « aujourd’hui » et un article pris pour un nom après « pour ».

## Couverture Python

| Indicateur | Éléments couverts | Taux |
|---|---:|---:|
| Instructions | 1 036 / 1 070 | 96,82 % |
| Branches | 310 / 332 | 93,37 % |
| Ensemble | 1 346 / 1 402 | **96,01 %** |

Mesure coverage.py sur appointments, core et config, migrations incluses. Les scripts Docker, le SQL interne de PostgreSQL et le service M4 externe sont hors de cette mesure. Les résultats détaillés locaux figurent dans `reports/coverage/index.html`, `reports/coverage.json` et `reports/django.txt`.

## Charge HTTP locale et reprise

Un projet Docker temporaire a exécuté M1 avec Gunicorn, deux processus, PostgreSQL 16 et un client simulant M4. Huit clients concurrents ont exécuté les deux séries successivement.

| Opération | Appels | Débit observé | Médiane | 95e percentile | Maximum |
|---|---:|---:|---:|---:|---:|
| Disponibilités | 160 | 58,2/s | 132,2 ms | 211,2 ms | 240,8 ms |
| Réservations | 40 | 37,3/s | 178,8 ms | 347,7 ms | 405,9 ms |

Les 40 demandes portaient sur une journée vide de 12 places. M1 a confirmé 12 identifiants distincts aux rangs 1 à 12 et retourné 28 résultats slot_unavailable. Les 160 lectures ont retourné le même nombre de disponibilités. Ces mesures correspondent à une exécution locale de courte durée. Elles ne déterminent pas la capacité maximale ni un engagement de délai en production.

Après arrêt de la base temporaire, /health et /v2/appointments/availability ont renvoyé HTTP 503, DATABASE_UNAVAILABLE et retryable=true. La suite Django a aussi provoqué un dépassement réel de statement_timeout avec PostgreSQL et obtenu HTTP 504. Après réinitialisation de la base éphémère et redémarrage de M1, le simulateur a exercé les trois résultats métier, le rejeu, les retards, la priorité, le passage du rang 2 au rang 3 et la clôture. Ce scénario vérifie le redémarrage sur données fictives. Il ne mesure pas une restauration de sauvegarde.

## Reproduction et limites

Les [commandes du README](../README.md#tests-et-couverture) génèrent les rapports. Le workflow GitHub Actions est configuré pour la suite et la qualification Docker. Le classeur non versionné reste facultatif en CI. Cette exécution a eu lieu en local avec le classeur. La validation distante de GitHub Actions et le trajet de bout en bout avec les véritables M3 et M4 restent à effectuer lorsque ces environnements seront accessibles. Les contrôles d’accès couvrent les jetons du microservice, les rôles des utilisateurs finaux relèvent de M4.

Après reconstruction du service local, les deux conteneurs sont sains et les 420 réservations de démonstration sont conservées. Le contrat OpenAPI est valide et Django ne signale aucune migration manquante.
