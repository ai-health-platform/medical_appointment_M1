"""ROLE : Lecture déterministe du message (règles, pas de modèle).
  - parse_date : demain, après-demain, jours de la semaine, AAAA-MM-JJ, JJ/MM[/AAAA], « 5 novembre »
  - parse_time (9h30, 09:00) ; parse_period (matin < 12 h, après-midi 12–18 h, soir)
  - parse_contact (e-mail, numéro) ; parse_patient_name (« au nom de X ») ; parse_specialty (radical : cardiologie ≈ cardiologue) ; parse_doctor

SQUELETTE D'ARCHITECTURE : aucune logique ici. À implémenter par le membre responsable.
"""
