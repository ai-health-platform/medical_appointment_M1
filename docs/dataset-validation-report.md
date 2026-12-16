# M1 • Validation des données du 16 décembre 2026

## Résultats observés

| Jeu | Dates incluses | Médecins | Journées médecin | Capacité | Réservés | Libres |
|---|---|---:|---:|---:|---:|---:|
| Source OneDrive, feuille Sheet1 | 14 au 30 mai 2026 | 12 | 180 | 2 160 | 681 | 1 479 |
| Démonstration fictive | 17 au 30 décembre 2026 | 12 | 168 | 2 016 | 420 | 1 596 |

Chaque jeu comporte six spécialités et 12 places par journée médecin. Les deux populations de praticiens sont distinctes.
Le classeur historique à neuf colonnes a été lu deux fois sans modification. Les réservations sont classées par heure source, puis compactées à partir du rang 1. Les pauses du planning initial ne sont pas reproduites. Le compte de places libres est une capacité théorique. L'API écarte les dates passées.

## Correspondance avec le cahier des charges

| Exigence | Mise en œuvre et contrôle |
|---|---|
| DV-18, base propre à M1 | PostgreSQL 16. Réseau interne Docker sans publication du port SQL. Identifiants fournis à l’exécution. |
| Schéma relationnel | Specialty → Doctor → DoctorDay → Appointment. Le couple médecin et date est unique. La journée et le rang remplacent le créneau individuel. Voir [schema.sql](schema.sql), export des objets métier testé dans une transaction annulée. Pour installer le service, utiliser les migrations Django. |
| Capacité et unicité | Rang positif et unique par journée, request_id unique pour les demandes API. Les déclencheurs bloquent les rangs hors capacité et les réductions incompatibles. |
| Import rejouable | Deux imports historiques puis ajout de la démonstration. La vue appointment_schedule retourne 1 101 lignes en local. Aucun groupe avec rang manquant. Les tests couvrent les collisions, la concurrence, le rejeu partiel et le rejet de lignes invalides. |
| Minimisation | Aucun nom de patient source, identifiant patient ou contact Excel persisté. Seuls les canaux autorisés sont repris. Les noms de médecins du fichier sont conservés dans la base locale. Docker utilise uniquement le jeu entièrement fictif. |
| Fuseau | Africa/Casablanca. Les bornes ambiguës ou inexistantes sont rejetées. Django et PostgreSQL Docker donnent +00:00 le 17 décembre 2026, Windows affiche +01:00. Vérifier ce décalage avec l'équipe avant une intégration dépendant des heures. Les rangs restent identiques. |
| Exploitation | 25 tests Django réussis sur PostgreSQL. Contrôles Django et pip réussis. Les deux conteneurs sont sains. GET /health et la consultation authentifiée des disponibilités du 17 décembre ont réussi. |

## Reproduire le contrôle

La base de démonstration Docker du service sur le port 8001 est indépendante de la base de validation Windows sur 127.0.0.1, port 55432. Les deux portent le nom m1. Les commandes Docker figurent dans le [README](../README.md).
Le fichier local data/demo.xlsx et les secrets .env sont exclus du suivi Git.
Pour régénérer de nouvelles dates, utiliser `python manage.py seed_demo --days 14`.

Après redémarrage de Windows, si le serveur de validation local est arrêté, lancer dans PowerShell depuis le dépôt :

```powershell
$db = Join-Path $env:LOCALAPPDATA 'M1-ordinal-pg16'
& 'C:\Program Files\PostgreSQL\16\bin\pg_ctl.exe' -D $db -l "$db\server.log" start
$src = (Get-Item '..\OneDrive_1_16-12-2026\Data\doctor_schedule.xlsx').FullName
.\.venv\Scripts\python.exe manage.py import_schedule $src
.\.venv\Scripts\python.exe manage.py test
```

Le secret administrateur de l’instance locale est chiffré pour le compte Windows dans admin.dpapi. Le rôle local m1 peut créer une base de tests.

```sql
SELECT min(day_date), max(day_date), count(*) AS journees,
       sum(capacity), sum(occupied), sum(remaining)
FROM doctor_day_availability
GROUP BY extract(month FROM day_date), extract(year FROM day_date);

-- Résultat attendu après import initial : aucune ligne.
SELECT doctor_day_id FROM appointments_appointment
GROUP BY doctor_day_id HAVING max(order_number) <> count(*);
```

## Limites de l’étape 1

Le modèle ordinal adapte les exigences initiales de créneaux. Les préférences horaires de l’API actuelle restent à traiter avec M4 lors de l’étape 2. La gestion des urgences, des retards en cours de consultation et de l’avancement de la file relève aussi de cette étape. La durée de conservation des contacts API reste à définir.
