# Rapport de validation du planning Excel

Fichier contrôlé : `data/doctor_schedule.xlsx`. Le classeur source n'a pas été modifié.

## Résultats de validation

- 2 160 lignes, 9 colonnes, feuille `Sheet1`.
- 12 médecins et 6 spécialités.
- 15 dates actives entre le 14 et le 30 mai 2026.
- 180 groupes médecin-date, avec 12 lignes source dans chaque groupe.
- 1 479 lignes `Available` et 681 lignes `Booked`.
- Les créneaux durent 30 minutes. Aucun statut inattendu, heure invalide, doublon, chevauchement, patient manquant sur une réservation ou jour incohérent avec la date n'a été détecté.
- Chaque médecin conserve une seule spécialité dans le fichier.

## Import dans PostgreSQL

Le fichier a été importé : la base contient 12 médecins, 6 spécialités, 180 journées médecin et 681 rendez-vous. La vue `appointment_schedule` retourne 681 lignes et calcule l'heure estimée avec la formule basée sur `order_number`.

Les heures de départ source comportent des pauses. La transformation crée une file continue de patients ordonnée; l'heure de chaque patient est calculée depuis son rang. Un changement d'heure de début décale les estimations sans modifier les rangs.

`Patient ID` n'est pas enregistré. Le nom est conservé pour les lignes réservées; les informations de contact provenant de `Booked By` ne sont pas importées.

## Disponibilités

Les dates présentes dans ce classeur (14–30 mai 2026) sont passées. Les données servent à valider l'import et la transformation; elles ne génèrent pas de disponibilités futures dans l'API. Pour proposer des rendez-vous, importer un planning dont les dates sont à venir.
