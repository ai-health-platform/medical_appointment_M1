# medical-appointment-image-service — M1 — Service de rendez-vous médicaux

> **Squelette d'architecture** : ce dépôt contient l'arborescence, le rôle de chaque fichier et les contrats à respecter. **Aucune logique n'est écrite** : c'est au responsable (Membre 1) de l'implémenter.
>
> Nom de dépôt conservé du cahier des charges. La génération d'images est abandonnée (DV-01 : non) ; le dépôt peut être renommé, seule la valeur du champ `service` vue par M4 est à adapter.

## 1. Rôle
Prendre les demandes de rendez-vous transmises par M4 : lire les médecins et créneaux importés depuis l'Excel, réserver un créneau de façon atomique et idempotente, garantir en base qu'un créneau n'est jamais réservé deux fois.

**Pile technique :** Django 5.2 + Django REST Framework, PostgreSQL 16 (base privée), openpyxl pour l'import Excel, gunicorn

**Port :** 8001

## 2. Responsabilités
- Importer l'Excel des médecins et créneaux dans PostgreSQL (rejouable, sans doublon, données personnelles minimisées)
- Interpréter le message quand `parameters` est incomplet (DV-17) : spécialité, médecin, date, heure, période, contact, nom
- Lister les disponibilités filtrées (spécialité, médecin, période)
- Réserver un créneau de 30 min sans double réservation, même sous demandes simultanées
- Rejouer sans effet de bord un même request_id (idempotence)
- Rendre trois résultats métier : confirmed, needs_information, slot_unavailable (HTTP 200, status success — DV-14 hypothèse)

## 3. Hors périmètre (ne pas faire)
- Détecter ou reclasser l'intention (M3) ; router (M4) ; répondre à des questions médicales (M2)
- Annuler ou reporter un rendez-vous, envoyer des rappels (hors version de base, DV-10)
- Partager sa base avec un autre service ; stocker le texte de la demande ; journaliser un contenu de demande

## 4. Qui appelle qui
- **Appelé par :** M4 uniquement (réseau interne, X-Internal-Token)
- **Appelle :** Aucun service (sa base PostgreSQL est privée)

## 5. Interfaces
| Méthode | Chemin | Accès | Contenu |
|---|---|---|---|
| GET | `/health` | Sans jeton | 200 ok / 503 si base injoignable ; components.database |
| POST | `/v1/appointments/requests` | X-Internal-Token | Corps : request_id, message (≤ 2000), parameters{specialty, doctor, preferred_date, preferred_time, preferred_period, contact, patient_name, reason}. Réponse : data.outcome + appointment | missing_fields | suggested_slots |
| GET | `/v1/appointments/availability` | X-Internal-Token | Requête : date_from, date_to (≤ 31 jours), specialty, doctor, limit (20). Réponse : data.slots[{start,end,doctor,specialty}] triés par début puis médecin |

Règles communes (voir `00_LISEZ-MOI.md` à la racine du ZIP) : JSON UTF-8 ; `X-Request-ID` ; `X-Internal-Token` ; format d'erreur commun ; dates ISO 8601 avec décalage.

## 6. Arborescence commentée
```
medical-appointment-image-service/
├── .github/
│   └── workflows/
│       └── ci.yml   # CI : checkout, Python 3
├── appointments/
│   ├── management/
│   │   ├── commands/
│   │   │   ├── __init__.py   # Paquet des commandes
│   │   │   ├── check_timezone.py   # `manage
│   │   │   ├── import_schedule.py   # `manage
│   │   │   ├── make_sample_excel.py   # `manage
│   │   │   └── seed_demo.py   # `manage
│   │   └── __init__.py   # Paquet des commandes
│   ├── migrations/
│   │   └── __init__.py   # Migrations générées par `makemigrations` (à committer)
│   ├── __init__.py   # Paquet applicatif
│   ├── apps.py   # Déclaration de l'application
│   ├── importer.py   # Import Excel rejouable
│   ├── models.py   # Modèle de données, contraintes portées par la base
│   ├── nlp.py   # Lecture déterministe du message (règles, pas de modèle)
│   ├── sample.py   # Données FICTIVES de démonstration : Généraliste (2 médecins), Cardiolo
│   ├── serializers.py   # Validation des entrées (message non vide ≤ 2000, formats de date/heure
│   ├── services.py   # Logique métier, SANS dépendance à HTTP
│   ├── urls.py   # Routes /v1/appointments/requests et /v1/appointments/availability
│   └── views.py   # HealthView, AppointmentRequestView, AvailabilityView : fines, elles dé
├── config/
│   ├── __init__.py   # Paquet de configuration
│   ├── asgi.py   # Point d'entrée ASGI (non utilisé en version de base)
│   ├── settings.py   # Configuration lue **uniquement** dans les variables d'environnement (v
│   ├── urls.py   # Routes racine : /health sans jeton, puis le préfixe versionné du servi
│   └── wsgi.py   # Point d'entrée gunicorn : config
├── core/
│   ├── __init__.py   # Paquet transverse
│   ├── apps.py   # Déclaration de l'application core
│   ├── errors.py   # Format d'erreur commun de la plateforme
│   ├── logging.py   # Journaux JSON avec request_id ; aucun contenu de demande
│   ├── middleware.py   # Traçabilité et sécurité inter-composants
│   └── views.py   # Utilitaire de réponse /health
├── data/
│   └── .gitkeep   # Dossier des fichiers Excel locaux
├── docs/
│   └── openapi.yaml   # Contrat OpenAPI 3
├── tests/
│   ├── __init__.py   # Silence les journaux pendant les tests
│   ├── base.py   # Jeu de données fictif commun (2 généralistes, 1 cardiologue, créneaux 
│   ├── test_api.py   # Sécurité, validation, X-Request-ID, trois résultats métier, idempotenc
│   ├── test_concurrency.py   # 8 demandes simultanées → 1 confirmed + 7 slot_unavailable ; même reque
│   ├── test_import.py   # Import rejouable, masquage des données personnelles, fichiers invalide
│   └── test_nlp.py   # Dates, heures, périodes, contact, spécialité, nom
├── .dockerignore   # Exclut 
├── .env.example   # Liste de toutes les variables avec des valeurs FACTICES (change-me-…)
├── .gitignore   # Ignore 
├── Dockerfile   # Image python:3
├── README.md   # Guide du dépôt
├── docker-compose.yml   # Lancement AUTONOME de M1 avec sa base PostgreSQL privée (service db + 
├── docker-entrypoint.sh   # Attend PostgreSQL, applique les migrations, charge les données (IMPORT
├── manage.py   # Point d'entrée Django (commandes : runserver, migrate, test, commandes
└── requirements.txt   # Django, djangorestframework, psycopg2-binary, openpyxl, gunicorn, tzda
```

### Détail du rôle de chaque fichier
- `manage.py` — Point d'entrée Django (commandes : runserver, migrate, test, commandes de gestion du dépôt).
- `config/__init__.py` — Paquet de configuration.
- `config/settings.py` — Configuration lue **uniquement** dans les variables d'environnement (voir .env.example).
    - DJANGO_SECRET_KEY obligatoire hors DJANGO_DEBUG=1 : le démarrage échoue explicitement s'il manque
    - ALLOWED_HOSTS lu dans DJANGO_ALLOWED_HOSTS (en Docker : le nom du service, ex. m1)
    - EXCEPTION_HANDLER DRF = gestionnaire d'erreurs du dépôt ; parseur JSON uniquement
    - journaux JSON corrélés par request_id, jamais de contenu de demande ni de donnée de santé
- `config/urls.py` — Routes racine : /health sans jeton, puis le préfixe versionné du service.
- `config/wsgi.py` — Point d'entrée gunicorn : config.wsgi:application.
- `config/asgi.py` — Point d'entrée ASGI (non utilisé en version de base).
- `.env.example` — Liste de toutes les variables avec des valeurs FACTICES (change-me-…). Le vrai .env n'est jamais committé.
- `.gitignore` — Ignore .env, environnements virtuels, caches Python, bases locales.
- `.dockerignore` — Exclut .git, .env, caches, docs lourds de l'image Docker.
- `Dockerfile` — Image python:3.12-slim, utilisateur non-root, installation des dépendances, ENTRYPOINT/CMD gunicorn sur le port 8001, HEALTHCHECK sur /health.
- `.github/workflows/ci.yml` — CI : checkout, Python 3.12, installation, `manage.py check`, `manage.py test`, puis job `docker build`.
- `requirements.txt` — Django, djangorestframework, psycopg2-binary, openpyxl, gunicorn, tzdata (versions bornées).
- `docker-entrypoint.sh` — Attend PostgreSQL, applique les migrations, charge les données (IMPORT_FILE ou DEMO_SEED=1), affiche le décalage du fuseau, puis lance la commande.
- `docker-compose.yml` — Lancement AUTONOME de M1 avec sa base PostgreSQL privée (service db + service m1) pour développer sans les autres membres.
- `docs/openapi.yaml` — Contrat OpenAPI 3.0 de M1, source de vérité avec le contrat d'API validé ; mis à jour à chaque évolution du contrat.
- `core/__init__.py` — Paquet transverse.
- `core/apps.py` — Déclaration de l'application core.
- `core/errors.py` — Format d'erreur commun de la plateforme.
    - classe ApiError(code, message, details, retryable)
    - table des codes : INVALID_REQUEST 400, UNAUTHORIZED 401, INTERNAL_ERROR 500 (+ codes communs)
    - exception_handler DRF : toute exception (JSON invalide, 404, 405, 500) devient {status:error, request_id, error:{code,message,retryable,details}}
    - jamais de trace technique, jamais la valeur d'un champ invalide dans details
- `core/middleware.py` — Traçabilité et sécurité inter-composants.
    - RequestIdMiddleware : X-Request-ID de l'en-tête (prioritaire), sinon champ request_id du corps, sinon génération `req-<8 hex>` ; renvoyé en en-tête
    - InternalTokenMiddleware : sur /v1/*, compare X-Internal-Token à INTERNAL_TOKEN avec hmac.compare_digest ; absent, faux ou INTERNAL_TOKEN vide → 401 UNAUTHORIZED (échec fermé) ; /health jamais protégé
- `core/logging.py` — Journaux JSON avec request_id ; aucun contenu de demande.
- `core/views.py` — Utilitaire de réponse /health.
- `appointments/__init__.py` — Paquet applicatif.
- `appointments/apps.py` — Déclaration de l'application.
- `appointments/models.py` — Modèle de données, contraintes portées par la base.
    - Specialty(name UNIQUE)
    - Doctor(name UNIQUE, specialty)
    - Slot(doctor, start_at, end_at, status available|booked) avec UNIQUE(doctor, start_at), CHECK end > start
    - Appointment(slot UNIQUE — un créneau un rendez-vous, request_id UNIQUE — idempotence, patient_name, contact, reason, booked_via = nom du canal seulement, status confirmed|cancelled)
    - identifiant public `apt-<id sur 4 chiffres>`
- `appointments/migrations/__init__.py` — Migrations générées par `makemigrations` (à committer).
- `appointments/nlp.py` — Lecture déterministe du message (règles, pas de modèle).
    - parse_date : demain, après-demain, jours de la semaine, AAAA-MM-JJ, JJ/MM[/AAAA], « 5 novembre »
    - parse_time (9h30, 09:00) ; parse_period (matin < 12 h, après-midi 12–18 h, soir)
    - parse_contact (e-mail, numéro) ; parse_patient_name (« au nom de X ») ; parse_specialty (radical : cardiologie ≈ cardiologue) ; parse_doctor
- `appointments/services.py` — Logique métier, SANS dépendance à HTTP.
    - process_request(request_id, message, parameters) → dict `data` du contrat
    - resolve_params : paramètres explicites prioritaires, sinon lus dans le message ; spécialité par défaut
    - missing_fields : specialty (si inconnue), preferred_date, preferred_period (si ni heure ni période), contact
    - recherche : heure précise → ce seul créneau ; période → premier libre puis suivants en cas de conflit
    - try_book : transaction.atomic { UPDATE slot SET booked WHERE id AND status=available ; INSERT appointment } ; IntegrityError sur request_id → annule, créneau libre
    - rejeu : si un rendez-vous existe pour ce request_id → même confirmed
    - slot_unavailable : jusqu'à 3 suggestions (même spécialité / médecin)
    - dates de sortie en UTC avec décalage (+00:00)
- `appointments/serializers.py` — Validation des entrées (message non vide ≤ 2000, formats de date/heure, période ∈ morning|afternoon|evening, plage de disponibilités ≤ 31 jours).
- `appointments/views.py` — HealthView, AppointmentRequestView, AvailabilityView : fines, elles délèguent à services.py.
- `appointments/urls.py` — Routes /v1/appointments/requests et /v1/appointments/availability.
- `appointments/importer.py` — Import Excel rejouable.
    - colonnes : Date, Day, Time Slot (HH:MM-HH:MM), Specialty, Doctor Name, Patient Name, Patient ID, Booked By, Status (Available|Booked)
    - get_or_create sur clés naturelles → aucun doublon au rejeu
    - Patient ID jamais importé ; Booked By réduit au nom du canal ('whatsapp:+212…' → 'whatsapp')
    - fichier invalide rejeté en entier avec le numéro de ligne
- `appointments/sample.py` — Données FICTIVES de démonstration : Généraliste (2 médecins), Cardiologie (1), Dermatologie (1), Pédiatrie (1) ; 09:00–12:00 et 14:00–17:00 par pas de 30 min, 14 jours.
- `appointments/management/__init__.py` — Paquet des commandes.
- `appointments/management/commands/__init__.py` — Paquet des commandes.
- `appointments/management/commands/import_schedule.py` — `manage.py import_schedule fichier.xlsx` : importe l'Excel et affiche le décalage du fuseau.
- `appointments/management/commands/seed_demo.py` — `manage.py seed_demo --days N` : crée des créneaux fictifs.
- `appointments/management/commands/make_sample_excel.py` — `manage.py make_sample_excel sortie.xlsx` : écrit un Excel fictif au format attendu.
- `appointments/management/commands/check_timezone.py` — `manage.py check_timezone` : affiche le fuseau et son décalage actuel (à vérifier : +01:00 attendu au Maroc hors Ramadan).
- `tests/__init__.py` — Silence les journaux pendant les tests.
- `tests/base.py` — Jeu de données fictif commun (2 généralistes, 1 cardiologue, créneaux dans 3 jours) et client avec jeton.
- `tests/test_api.py` — Sécurité, validation, X-Request-ID, trois résultats métier, idempotence, créneau passé, intention ignorée, disponibilités.
- `tests/test_concurrency.py` — 8 demandes simultanées → 1 confirmed + 7 slot_unavailable ; même request_id en parallèle → 1 seul rendez-vous. Ignoré sans PostgreSQL.
- `tests/test_import.py` — Import rejouable, masquage des données personnelles, fichiers invalides, seed_demo.
- `tests/test_nlp.py` — Dates, heures, périodes, contact, spécialité, nom.
- `README.md` — Guide du dépôt.

## 7. Variables d'environnement
| Variable | Défaut | Rôle |
|---|---|---|
| `DJANGO_SECRET_KEY` | — | Clé secrète (obligatoire hors DEBUG) |
| `DJANGO_DEBUG` | 0 | 1 seulement en développement |
| `DJANGO_ALLOWED_HOSTS` | localhost,127.0.0.1 | Ajouter `m1` en Docker |
| `INTERNAL_TOKEN` | — | Jeton accepté sur /v1 ; vide = tout refusé |
| `LOG_LEVEL` | INFO | Niveau des journaux |
| `POSTGRES_DB / POSTGRES_USER / POSTGRES_PASSWORD` | m1 / m1 / — | Base PostgreSQL privée |
| `POSTGRES_HOST / POSTGRES_PORT` | vide / 5432 | Vide = SQLite (tests et développement seulement) |
| `TIME_ZONE` | Africa/Casablanca | Fuseau des créneaux ; vérifier le décalage (+01:00 attendu hors Ramadan) |
| `DEFAULT_SPECIALTY` | Généraliste | Spécialité par défaut |
| `MIN_LEAD_MINUTES` | 0 | Délai minimum avant un créneau |
| `MAX_AVAILABILITY_DAYS` | 31 | Largeur maximale d'une recherche |
| `DEMO_SEED` | 0 | 1 = génère un Excel fictif de 14 jours et l'importe au démarrage |
| `IMPORT_FILE` | vide | Chemin d'un Excel à importer au démarrage |

Aucun secret dans le dépôt : seul `.env.example` (valeurs factices) est committé.

## 8. Tests à écrire
- [ ] Jeton absent / invalide / vide → 401 UNAUTHORIZED au format commun
- [ ] Validation : message vide, blanc ou > 2000, date invalide, période inconnue → 400 INVALID_REQUEST
- [ ] Les trois résultats : confirmed, needs_information (missing_fields), slot_unavailable (suggested_slots)
- [ ] Un même request_id rejoué → même résultat, un seul rendez-vous
- [ ] **8 demandes simultanées sur le même créneau → 1 confirmed + 7 slot_unavailable** (sur PostgreSQL, pas SQLite)
- [ ] Aucun rendez-vous sur un créneau passé
- [ ] Disponibilités : filtres spécialité/médecin, spécialité inconnue → liste vide, période invalide → 400
- [ ] Import Excel rejoué plusieurs fois → aucun doublon ; Patient ID jamais importé ; Booked By réduit au canal
- [ ] Le service ignore une intention présente dans le corps (le chemin seul fait foi)
- [ ] Le contrat est vérifié contre le simulateur de M4 avant l'intégration réelle

## 9. Intégration continue
`.github/workflows/ci.yml` : installation, `python manage.py check`, `python manage.py test`, puis `docker build`.

## 10. Définition de « terminé »
- [ ] Les trois routes respectent docs/openapi.yaml
- [ ] Les tests ci-dessus passent sur PostgreSQL en CI
- [ ] `docker compose up` lance M1 + sa base et répond sur /health
- [ ] Aucun secret ni donnée réelle dans le dépôt
- [ ] Le décalage horaire est vérifié (`check_timezone`) et documenté dans le README

## 11. Ordre de travail conseillé
- 1. config + core (erreurs, X-Request-ID, jeton) — copie du gabarit commun
- 2. models + migrations (contraintes UNIQUE)
- 3. importer + commandes d'import et de démonstration
- 4. services : disponibilités, puis réservation atomique, puis idempotence
- 5. nlp (interprétation du message)
- 6. views + serializers + openapi
- 7. tests, Dockerfile, CI

## 12. Règles de sécurité et de données
- Aucune donnée patient réelle, jamais (données fictives ou synthétiques uniquement).
- Aucun secret committé ; jetons et clés uniquement par variables d'environnement.
- Les journaux contiennent `request_id`, la route, la durée et le code, jamais le texte d'une demande, d'une réponse ou d'un jeton d'état.
- Chaque service garde ses données privées : pas de base partagée entre services.

