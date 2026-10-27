"""ROLE : Logique métier, SANS dépendance à HTTP.
  - process_request(request_id, message, parameters) → dict `data` du contrat
  - resolve_params : paramètres explicites prioritaires, sinon lus dans le message ; spécialité par défaut
  - missing_fields : specialty (si inconnue), preferred_date, preferred_period (si ni heure ni période), contact
  - recherche : heure précise → ce seul créneau ; période → premier libre puis suivants en cas de conflit
  - try_book : transaction.atomic { UPDATE slot SET booked WHERE id AND status=available ; INSERT appointment } ; IntegrityError sur request_id → annule, créneau libre
  - rejeu : si un rendez-vous existe pour ce request_id → même confirmed
  - slot_unavailable : jusqu'à 3 suggestions (même spécialité / médecin)
  - dates de sortie en UTC avec décalage (+00:00)

SQUELETTE D'ARCHITECTURE : aucune logique ici. À implémenter par le membre responsable.
"""
