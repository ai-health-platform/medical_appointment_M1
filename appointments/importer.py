"""ROLE : Import Excel rejouable.
  - colonnes : Date, Day, Time Slot (HH:MM-HH:MM), Specialty, Doctor Name, Patient Name, Patient ID, Booked By, Status (Available|Booked)
  - get_or_create sur clés naturelles → aucun doublon au rejeu
  - Patient ID jamais importé ; Booked By réduit au nom du canal ('whatsapp:+212…' → 'whatsapp')
  - fichier invalide rejeté en entier avec le numéro de ligne

SQUELETTE D'ARCHITECTURE : aucune logique ici. À implémenter par le membre responsable.
"""
