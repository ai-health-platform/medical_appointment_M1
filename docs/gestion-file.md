# M1 • Réservation et gestion d’une file

## Appels depuis M4

M3 reconnaît l’intention. M4 envoie à M1 le message et les paramètres connus. M1 complète les valeurs manquantes à partir du texte. Toutes les routes versionnées attendent `X-Internal-Token`. Réutiliser le même `request_id` pour une nouvelle tentative de la même opération et fournir cette valeur dans `X-Request-ID` pour la corrélation. Les erreurs HTTP contiennent `error.code`, `error.message` et `request_id`.

| Méthode | Route | Résultat dans data |
|---|---|---|
| GET | /v2/appointments/availability?date_from=2026-12-17&date_to=2026-12-19 | slots, rangs libres avec doctor_day_id |
| POST | /v2/appointments/requests | confirmed, needs_information ou slot_unavailable |
| GET | /v2/appointments/apt-0001 | appointment, rang et estimation actualisés sans nom ni contact |

La v1 reste disponible. Pour un appel v1, une heure ou période explicite ou extraite du texte peut filtrer les rangs. La v2 ignore ces préférences. Les deux versions partagent les mêmes réservations. Les champs start et end sont indicatifs. Le chatbot doit communiquer le jour, le médecin et le numéro de passage. Le numéro peut évoluer. Conserver l’identifiant apt-… pour relire le rang.

Exemple de corps JSON pour la réservation par ordre :

```json
{
  "request_id": "m4-exemple-001",
  "message": "Je voudrais un rendez-vous chez un généraliste",
  "parameters": {
    "specialty": "Généraliste",
    "preferred_date": "2026-12-17",
    "patient_name": "Patient fictif",
    "contact": "test@example.org"
  }
}
```

La date, le nom et le contact sont nécessaires. La spécialité d’un médecin explicite est déduite lorsque possible. À défaut de spécialité, le service utilise DEFAULT_SPECIALTY si elle existe. Une journée passée ou clôturée ne reçoit plus de réservation. Pour une journée ouverte, le premier rang libre après les passages engagés ou prioritaires reste réservable même si son estimation est dépassée. Entre médecins, le plus petit rang est choisi puis le nom départage les égalités. Si aucune place ne convient, M1 propose au plus trois rangs dans les 31 jours à partir de la date demandée ou d’aujourd’hui si elle est passée.

## Commandes réservées au personnel via M4

M4 doit vérifier le rôle du personnel et ajouter `X-Staff-Token` côté serveur uniquement. La valeur correspond à STAFF_TOKEN, distinct du jeton interne. Un jeton absent ou invalide produit HTTP 403. Une priorité relève d’une décision humaine. Aucun message du chatbot ne suffit à la déclencher.

| Méthode et route | Corps JSON ou paramètres |
|---|---|
| GET /v1/doctor-days | date obligatoire, doctor facultatif. Inclut les journées complètes |
| GET /v1/doctor-days/{id}/queue | File, capacité, état, ordre et priorité sans identité patient |
| POST /v1/doctor-days/{id}/delay | `{"request_id":"d-1","minutes":45}` |
| POST /v1/doctor-days/{id}/emergency | `{"request_id":"u-1","patient_name":"Patient fictif"}` |
| POST /v1/doctor-days/{id}/next | `{"request_id":"n-1"}` |

Remplacer {id} par doctor_day_id. Utiliser un nouvel identifiant pour chaque action distincte. Le rejeu retourne le résultat initial de la commande. Relire la file pour connaître son état actuel.

* Avant le premier appel, le retard augmente day_start_time. Ensuite delay_minutes cumule les retards supplémentaires des personnes en attente. Le décalage est figé à chaque appel. Un dépassement de journée est refusé.
* La priorité vient après la consultation en cours et les autres priorités déjà inscrites. Seuls les rangs occupés jusqu’à la première place libre se décalent. Les identifiants restent stables. Une file pleine donne HTTP 409 sans éviction ni dépassement de capacité.
* Le premier next appelle le premier patient. Les suivants terminent la consultation active et appellent le suivant. Le dernier clôture la journée, même si la capacité initiale dépassait le nombre d’inscrits. L’appel est limité au jour courant dans le fuseau du service.
* Les mutations prennent un verrou PostgreSQL sur la journée. Un seul passage peut être en cours. Les rendez-vous annulés sont conservés et libèrent leur rang. Aucune route d’annulation n’est ouverte.
* Une journée touchée par une commande du personnel est protégée contre le réimport. Un tel conflit annule le classeur entier. Désactiver le réimport automatique des plannings en activité.

## Validation du 16 décembre 2026

33 tests Django sur PostgreSQL. Le test de concurrence mélange quatre réservations et quatre envois de la même admission prioritaire. Résultat attendu et observé, cinq rangs uniques et une seule priorité.

Essai temporaire dans Docker avec deux réservations, retard de 45 minutes avant ouverture, premier appel, retard supplémentaire de 15 minutes puis priorité. Le second patient conserve son identifiant, passe du rang 2 au rang 3 et son estimation devient 11 h 00. Annulation de la transaction de test après vérification. Les 420 réservations de démonstration sont conservées.

Le contrat [OpenAPI](openapi.yaml) est validé. L’intégration réelle avec M4, les notifications et la validation du décalage entre Windows et les règles IANA restent à traiter avec l’équipe.
