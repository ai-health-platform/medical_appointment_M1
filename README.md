# Service de rendez-vous médicaux (M1)

Service Django REST Framework avec stockage PostgreSQL. **Le rang de passage est la donnée de référence du rendez-vous** : par médecin et par jour, les rendez-vous occupent les rangs 1, 2, 3, etc.

## Démonstration du service avec le simulateur M4

Depuis la racine du dépôt avec Docker Desktop démarré, exécuter :

```powershell
python scripts/demo.py
```

Cette commande lance une instance temporaire de M1 avec des données fictives, un simulateur HTTP de M4 et une base PostgreSQL indépendante.
Le [guide d’intégration et de déploiement](docs/integration-deploiement.md) décrit la démonstration, les diagrammes, les réseaux Docker, les journaux et la configuration à transmettre à M4.

## Règle de planification

- `DoctorDay` stocke le médecin, la date, l'heure de début de sa journée, la durée d'un créneau et la capacité.
- `Appointment` stocke le jour du médecin et `order_number`, ainsi que les données nécessaires au rendez-vous. Les horodatages de début et de fin décrivent le déroulement réel de la consultation.
- L'heure éventuellement affichée est calculée à la demande : `heure_debut + (order_number - 1) × durée_du_créneau + retard_applicable`. La vue PostgreSQL `appointment_schedule` expose le même calcul.
- Si l'heure de début change, les heures estimées changent, mais les rangs des rendez-vous restent inchangés.
- L'import classe les réservations par heure source. La capacité additionne les lignes `Booked` et `Available`.

Les règles détaillées et le contrôle du classeur se trouvent dans `docs/dataset-transformation-rules.md` et `docs/dataset-validation-report.md`.

## Démarrage Docker

Préparer `.env` à partir de `.env.example` si nécessaire et remplacer les trois valeurs `change-me` par des secrets distincts.
La base privée PostgreSQL 16 de Compose utilise son propre volume. Seul le service M1 est publié sur 127.0.0.1.

```powershell
docker compose up -d --build --wait
docker compose exec m1 python manage.py seed_demo --days 14
Invoke-RestMethod http://127.0.0.1:8001/health
docker compose exec db psql -U m1 -d m1 -c "SELECT * FROM doctor_day_availability ORDER BY day_date, doctor_id LIMIT 10"
```

Arrêt avec `docker compose stop`. Les fichiers de `data/` sont montés en lecture seule sous `/app/data`.
Pour charger un classeur au démarrage, définir `IMPORT_FILE=/app/data/demo.xlsx`. Cette option est prioritaire sur `DEMO_SEED=1`.
Voir le [rapport](docs/dataset-validation-report.md) et le [schéma SQL](docs/schema.sql).

## Développement local

Créer un environnement Python et installer les dépendances :

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Renseigner les secrets et les paramètres PostgreSQL dans `.env`. POSTGRES_HOST est obligatoire.

Appliquer les migrations et générer un fichier fictif ou omettre la génération si le fichier existe déjà.

```powershell
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py make_sample_excel data\doctor_schedule.xlsx --days 14
.\.venv\Scripts\python.exe manage.py import_schedule data\doctor_schedule.xlsx
```

L’import valide le fichier avant écriture. La transaction préserve les journées absentes et les réservations API. Une collision annule toute la transaction.

Les fichiers Excel de `data/` ne sont pas versionnés : ils peuvent contenir des données personnelles. Fournir un classeur synthétique ou autorisé dans cet emplacement avant l'import.

## Réservation par ordre et gestion de la file

Utiliser `POST /v2/appointments/requests` pour réserver indépendamment des horaires.
Consulter le [guide de M4 et des opérations du personnel](docs/gestion-file.md).
Les routes de gestion exigent un second secret `STAFF_TOKEN`, à configurer dans `.env` avant de démarrer Docker.
Ne jamais transmettre ce secret au navigateur. La v1 ci-dessous reste accessible pour les clients existants.

## API v1

Les routes versionnées requièrent l'en-tête `X-Internal-Token`. `X-Request-ID` est accepté et renvoyé pour la traçabilité.

- `GET /health` vérifie le service et la base sans jeton.
- `GET /v1/appointments/availability?date_from=AAAA-MM-JJ&date_to=AAAA-MM-JJ&specialty=...&doctor=...&limit=20` retourne les rangs libres. Les champs `start` et `end` sont des estimations calculées.
- `POST /v1/appointments/requests` crée ou rejoue une demande de réservation. `request_id` rend la demande idempotente.

Exemple de demande sans préférence horaire : le service attribue le premier rang disponible. `preferred_time` ou `preferred_period` sont facultatifs et servent uniquement à choisir un rang dont l'heure estimée correspond à cette préférence.

```json
{
  "request_id": "req-123",
  "message": "Rendez-vous pour demain",
  "parameters": {
    "specialty": "Généraliste",
    "preferred_date": "2026-12-17",
    "patient_name": "Amine Exemple",
    "contact": "+212600000001"
  }
}
```

Les résultats métier sont `confirmed`, `needs_information` et `slot_unavailable`. La réponse confirmée inclut `order_number`; les heures ISO 8601 de début et de fin sont calculées depuis cet ordre.

Le contrat complet figure dans `docs/openapi.yaml`.

## Données et confidentialité

- La colonne source `Patient ID` n'est jamais enregistrée.
- Le nom du patient est remplacé par un libellé fictif. Seul le canal autorisé est conservé.
- Ne pas importer de données de patients réelles dans un environnement de démonstration.
- Les journaux applicatifs ne doivent pas contenir le message, les coordonnées ou les données patient.

## Tests et couverture

Depuis le dépôt, utiliser un environnement de développement avec PostgreSQL et un rôle pouvant créer la base de test. Le fichier .env doit être configuré. Le classeur de référence est facultatif. Sans M1_REFERENCE_XLSX, seul son contrôle spécifique est ignoré.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-test.txt
$env:M1_REFERENCE_XLSX = (Resolve-Path '..\OneDrive_1_16-12-2026\Data\doctor_schedule.xlsx').Path
.\.venv\Scripts\python.exe -m coverage run manage.py test -v 2
.\.venv\Scripts\python.exe -m coverage report
.\.venv\Scripts\python.exe -m coverage html
.\.venv\Scripts\python.exe -m coverage json -o reports/coverage.json
.\.venv\Scripts\python.exe scripts/demo.py --qualify
```

La couverture HTML est consultable dans `reports/coverage/index.html`. Le mode `--qualify` lance la charge, la coupure de la base éphémère, le redémarrage et le parcours M4. Voir le [rapport de qualification](docs/qualification.md).
