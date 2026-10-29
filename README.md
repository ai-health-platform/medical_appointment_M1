# Service de rendez-vous médicaux (M1)

Service Django REST Framework avec stockage PostgreSQL. **Le rang de passage est la donnée de référence du rendez-vous** : par médecin et par jour, les rendez-vous occupent les rangs 1, 2, 3, etc.

## Règle de planification

- `DoctorDay` stocke le médecin, la date, l'heure de début de sa journée, la durée d'un créneau et la capacité.
- `Appointment` stocke le jour du médecin et `order_number`, ainsi que les données nécessaires au rendez-vous. Il ne possède aucune colonne d'heure ou de date-heure de rendez-vous.
- L'heure éventuellement affichée est calculée à la demande : `heure_debut + (order_number - 1) × durée_du_créneau`. La vue PostgreSQL `appointment_schedule` expose le même calcul.
- Si l'heure de début change, les heures estimées changent, mais les rangs des rendez-vous restent inchangés.
- À l'import du classeur, `Time Slot` sert à ordonner chronologiquement les réservations déjà présentes afin de leur attribuer un rang. Ces heures source ne sont pas enregistrées sur les rendez-vous. Les lignes `Available` déterminent la capacité.

Les règles détaillées et le contrôle du classeur se trouvent dans `docs/dataset-transformation-rules.md` et `docs/dataset-validation-report.md`.

## Développement local

Créer un environnement Python et installer les dépendances :

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Copier `.env.example` vers `.env`, puis renseigner la clé Django, `INTERNAL_TOKEN` et les identifiants PostgreSQL. Le fichier `.env` est ignoré par Git. Définir `POSTGRES_HOST` pour utiliser PostgreSQL; s'il est vide, Django utilise SQLite.

Appliquer les migrations puis importer le classeur autorisé placé localement dans `data/doctor_schedule.xlsx` :

```powershell
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py import_schedule data\doctor_schedule.xlsx
```

L'import valide tout le classeur avant d'écrire. Il peut être rejoué dans une transaction; les rendez-vous de ce fichier sont remplacés et les rendez-vous créés par l'API sont préservés. Un conflit de rang annule l'import.

Les fichiers Excel de `data/` ne sont pas versionnés : ils peuvent contenir des données personnelles. Fournir un classeur synthétique ou autorisé dans cet emplacement avant l'import.

## API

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
    "preferred_date": "2026-11-02",
    "patient_name": "Amine Exemple",
    "contact": "+212600000001"
  }
}
```

Les résultats métier sont `confirmed`, `needs_information` et `slot_unavailable`. La réponse confirmée inclut `order_number`; les heures ISO 8601 de début et de fin sont calculées depuis cet ordre.

Le contrat complet figure dans `docs/openapi.yaml`.

## Données et confidentialité

- La colonne source `Patient ID` n'est jamais enregistrée.
- `Booked By` est réduit au canal; le nom du patient est importé selon le modèle actuel.
- Ne pas importer de données de patients réelles dans un environnement de démonstration.
- Les journaux applicatifs ne doivent pas contenir le message, les coordonnées ou les données patient.

## Tests

```powershell
.\.venv\Scripts\python.exe manage.py test
```

Le test de concurrence utilise PostgreSQL et est ignoré sur SQLite. Le test du calcul vérifie qu'un changement d'heure de début décale l'heure estimée sans toucher au rang.
