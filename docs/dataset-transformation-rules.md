# Règles de transformation du planning Excel

Ces règles s'appliquent à `data/doctor_schedule.xlsx` (2 160 lignes, 9 colonnes) et sont implémentées dans `appointments/importer.py`.

## Modèle de planification

- Une journée est identifiée par le couple médecin + date (`DoctorDay`).
- `DoctorDay` stocke l'heure de début de la journée, la durée du créneau (30 minutes) et la capacité.
- Chaque ligne `Booked` est convertie en rendez-vous avec un rang continu (`order_number`) à partir de 1 pour ce médecin et ce jour.
- `Appointment` ne stocke pas l'heure source ni une heure fixe de rendez-vous. La contrainte unique garantit un seul rendez-vous par rang et par journée.
- La vue PostgreSQL `appointment_schedule` calcule l'heure estimée : `start_time + (order_number - 1) × slot_duration_minutes`. Modifier `DoctorDay.start_time` recalcule l'heure affichée sans modifier le rang.

## Transformation de l'Excel

- Les lignes sont regroupées par médecin et date; le nom du jour (`Day`) est contrôlé par rapport à `Date`.
- `Time Slot` est validé (format `HH:MM-HH:MM`, durée 30 minutes, pas de doublons ni de chevauchements). Son heure de début est utilisée uniquement pour classer les réservations source dans leur ordre chronologique avant attribution des rangs.
- `DoctorDay.start_time` prend la première heure source de la journée. `capacity` est le nombre de créneaux source distincts, `Booked` et `Available` confondus.
- Les rangs des réservations sont continus : une ligne `Available` ne réserve aucun rang et ne crée pas de rendez-vous. Les pauses source ne sont pas reproduites dans la séquence recalculée.
- Chaque journée présente doit être complète. Un rejeu identique préserve les identifiants. Une modification peut recréer les réservations importées de la journée. Une collision avec un rang API ou une réduction incompatible annule toute la transaction. Les journées absentes sont préservées.

## Données patient

- `Patient ID` est requis comme en-tête du format, mais n'est jamais copié en base.
- Le nom est obligatoire pour les lignes réservées puis remplacé par Patient fictif N. Les contacts ne sont pas enregistrés.
- `Booked By` est limité aux canaux autorisés. Un nom ou canal inconnu devient `other`.
- Une clé de rejeu hachée est stockée pour reconnaître les lignes importées. Elle n'enregistre pas en clair l'heure source ni le `Patient ID`.

## État de réalisation

Le schéma, l'importeur, les services d'ordre et de disponibilité, l'API et les tests appliquent ce modèle. Le test `test_estimated_time_changes_when_day_start_changes_but_order_does_not` vérifie le recalcul dans la vue PostgreSQL sans changement du rang.

## Mise à jour de l’étape 2

Les journées ayant un historique de gestion sont protégées contre tout réimport.
Le calcul de l’estimation ajoute le retard cumulé de la file. À partir de l’appel,
ce retard est figé sur la consultation. Les annulations libèrent le rang en conservant la ligne.
Voir le [guide de la file](gestion-file.md).
