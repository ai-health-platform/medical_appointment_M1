# M1 • Intégration et déploiement local

M1 fonctionne sur PostgreSQL 16 avec des données fictives. La démonstration exécute le trajet HTTP avec un simulateur indépendant. Le raccordement au projet M4 réel reste à valider par l’équipe.

## Rejouer la démonstration en une commande

Prérequis locaux, Docker Compose v2 récent ou ultérieur avec conteneurs Linux, Python 3.10 ou ultérieur. Depuis le dépôt, lancer :

```powershell
python scripts/demo.py
```

Le script démarre un projet Compose à nom unique. Les secrets sont aléatoires, la base en mémoire utilise deux journées fictives et aucun port n'est publié. Le simulateur M4 ne peut atteindre que M1. À la fin, le script arrête son projet et retire ses ressources temporaires. Il ne monte ni le planning Excel ni la base habituelle. Une première construction nécessite le téléchargement des images et des dépendances.

Le simulateur exerce les trois réponses métier, réserve deux places, rejoue la seconde demande et enregistre deux retards et une urgence. La seconde réservation conserve son identifiant, passe du rang 2 au rang 3 et son estimation devient 11 h 00. Les appels suivants clôturent la journée. Les identifiants et la date varient selon l’exécution.

## Architecture cible

```mermaid
flowchart LR
  U[Chatbot] --> M3[M3 • intention]
  M3 --> M4[M4 • orchestration et droits]
  P[Personnel autorisé] --> M4
  subgraph liaison[Réseau M4 et M1]
    M4 -->|HTTP interne, JSON| M1[M1 • Django et Gunicorn]
  end
  M1 -->|Réseau privé| DB[(PostgreSQL 16)]
  X[Excel fictif] -->|Import contrôlé| M1
```

```mermaid
sequenceDiagram
    participant M4 as M4
    participant M1 as M1
    participant DB as PostgreSQL
    M4->>M1: POST /v2/appointments/requests avec request_id
    M1->>DB: Rechercher une réservation existante
    alt Rejeu
        M1-->>M4: Même identifiant, rang actuel
    else Paramètres manquants
        M1-->>M4: needs_information et missing_fields
    else Demande complète
        M1->>DB: Lire les journées ouvertes et les rangs
        alt Place disponible
            M1->>DB: Verrouiller la journée, revérifier et réserver
            M1-->>M4: confirmed avec id et order_number
        else Aucune place
            M1-->>M4: slot_unavailable et suggested_slots
        end
    end
    M4->>M1: POST /v1/doctor-days/{id}/emergency avec habilitation
    M1->>DB: Décaler les rangs et enregistrer l’événement en transaction
    M4->>M1: GET /v2/appointments/{id}
    M1-->>M4: Rang actualisé
```

## Service persistant de développement

1. Sur une nouvelle machine, créer `.env` depuis `.env.example` et remplacer les valeurs d’exemple par des secrets aléatoires distincts. Générer chaque valeur avec `python -c "import secrets; print(secrets.token_hex(32))"`. Pour activer la gestion du personnel, renseigner aussi STAFF_TOKEN. Garder ces secrets hors de Git et du navigateur.
2. Démarrer avec `docker compose up -d --build --wait`. Le démarrage attend PostgreSQL et applique les migrations. Le service fonctionne sous un utilisateur non privilégié, avec un système de fichiers en lecture seule et un répertoire temporaire en mémoire.
3. Sur une base vide, lancer `docker compose exec m1 python manage.py seed_demo --days 14`. Conserver DEMO_SEED=0 et IMPORT_FILE vide pour les redémarrages normaux. Une journée modifiée par le personnel est protégée contre le réimport.
4. Vérifier `docker compose ps` et `Invoke-RestMethod http://127.0.0.1:8001/health`. Seul M1 est accessible depuis la machine hôte. PostgreSQL n’a pas de port publié.
5. Arrêter avec `docker compose stop`. Relancer avec `docker compose start`. Conserver le volume pgdata. Avant une migration, sauvegarder la base avec les outils PostgreSQL du projet. Une ancienne image ne garantit pas la compatibilité avec un schéma plus récent.

## Brancher le véritable M4

Pour un orchestrateur lancé directement sur Windows, choisir l’adresse `http://127.0.0.1:8001`. Pour un orchestrateur dans Docker sur la même machine, utiliser une liaison dédiée. Créer une seule fois le réseau si nécessaire :

```powershell
docker network create --internal medical-m1-m4
docker compose -f docker-compose.yml -f compose.m4.yaml up -d --build --wait
```

Ce mode retire la publication du port 8001. Ajouter dans le Compose de M4 le réseau externe nommé `medical-m1-m4` au seul service orchestrateur, en conservant ses réseaux existants. L’adresse de M1 devient `http://m1:8001`. Aucune configuration PostgreSQL n’est à transmettre. Pour revenir au mode local, lancer `docker compose up -d --wait` depuis M1. Le fichier complémentaire nécessite la prise en charge des directives Compose !reset et !override.

| Configuration côté M4 | Valeur |
|---|---|
| Réservation par rang | POST /v2/appointments/requests |
| Contrat v1 existant | POST /v1/appointments/requests, préférences temporelles possibles |
| Authentification | X-Internal-Token provenant du secret INTERNAL_TOKEN |
| Corrélation | X-Request-ID et request_id identiques, opaques et sans données personnelles |
| Personnel | Vérifier les droits côté M4 avant d’ajouter X-Staff-Token |
| Lecture d’un rendez-vous | Contrôler le droit du demandeur sur l’identifiant avant l’appel |
| Délai du simulateur | 10 s par appel, une relance au maximum avec la même clé sur erreur réseau, 503 ou 504 |
| Délai PostgreSQL | Connexion 3 s, instruction SQL 5 s, réglables via DB_CONNECT_TIMEOUT et DB_STATEMENT_TIMEOUT_MS |

Ces délais sont des valeurs de développement. Le délai SQL s’applique à chaque instruction. M4 doit borner la durée totale, gérer les indisponibilités sans interrompre les autres intentions et ne jamais transformer une erreur réseau en confirmation. Les règles détaillées et les corps JSON figurent dans le [guide de la file](gestion-file.md) et le [contrat OpenAPI](openapi.yaml).

## Exploitation

- `docker compose logs --tail=50 m1` affiche les traces HTTP JSON avec identifiant, modèle de route, méthode, code, durée et résultat. Les contrôles de santé réussis sont silencieux. Ne jamais mettre de nom ni de contact dans request_id.
- `GET /health` contrôle l’accès à la table des événements. HTTP 503 signale une indisponibilité. Pour le diagnostic, consulter `docker compose ps`, puis `docker compose exec m1 python manage.py showmigrations appointments`.
- Le workflow GitHub Actions vérifie Django, PostgreSQL, les migrations, les dépendances et OpenAPI avant de construire l’image. Sur un push vers main, il conserve une archive de l’image sept jours dans GitHub Actions. La suite Django, la couverture et la qualification Docker sont exécutées automatiquement. Le classeur local est exclu de Git et son contrôle est donc ignoré sur GitHub. Aucun déploiement externe automatique.
- Pour la démonstration, utiliser exclusivement des informations fictives. Avant toute exploitation réelle, valider la conservation des contacts, les habilitations M4, la protection du transport et le décalage entre le poste Windows et Africa/Casablanca avec les responsables du projet.
