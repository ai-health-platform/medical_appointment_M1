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
- Le fichier entier est validé avant toute écriture. L'import se fait en transaction et peut être rejoué; les rendez-vous issus du fichier sont remplacés. Les réservations de l'API sont préservées; un conflit de rang annule le rejeu.

## Données patient

- `Patient ID` est requis comme en-tête du format, mais n'est jamais copié en base.
- Le nom du patient est gardé pour les lignes `Booked`; contact et numéro figurant dans `Booked By` ne sont pas importés.
- `Booked By` est réduit au canal, c'est-à-dire la partie avant `:`.
- Une clé de rejeu hachée est stockée pour reconnaître les lignes importées. Elle n'enregistre pas en clair l'heure source ni le `Patient ID`.

## État de réalisation

Le schéma, l'importeur, les services d'ordre et de disponibilité, l'API et les tests appliquent ce modèle. Le test `test_estimated_time_changes_when_day_start_changes_but_order_does_not` vérifie le recalcul dans la vue PostgreSQL sans changement du rang.
