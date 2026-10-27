"""ROLE : Modèle de données, contraintes portées par la base.
  - Specialty(name UNIQUE)
  - Doctor(name UNIQUE, specialty)
  - Slot(doctor, start_at, end_at, status available|booked) avec UNIQUE(doctor, start_at), CHECK end > start
  - Appointment(slot UNIQUE — un créneau un rendez-vous, request_id UNIQUE — idempotence, patient_name, contact, reason, booked_via = nom du canal seulement, status confirmed|cancelled)
  - identifiant public `apt-<id sur 4 chiffres>`

SQUELETTE D'ARCHITECTURE : aucune logique ici. À implémenter par le membre responsable.
"""
