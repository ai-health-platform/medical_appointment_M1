from datetime import date, time

from django.test import SimpleTestCase

from appointments.nlp import (
    parse_contact,
    parse_date,
    parse_doctor,
    parse_patient_name,
    parse_period,
    parse_specialty,
    parse_time,
)


class NlpParsingTests(SimpleTestCase):
    def test_relative_and_numeric_dates(self):
        today = date(2026, 10, 29)
        self.assertEqual(parse_date("demain", today), date(2026, 10, 30))
        self.assertEqual(parse_date("après-demain", today), date(2026, 10, 31))
        self.assertEqual(parse_date("05/11/2026", today), date(2026, 11, 5))
        self.assertEqual(parse_date("5 novembre", today), date(2026, 11, 5))

    def test_weekday_and_invalid_date(self):
        self.assertEqual(parse_date("mardi", date(2026, 10, 29)), date(2026, 11, 3))
        self.assertIsNone(parse_date("31/02/2026", date(2026, 1, 1)))

    def test_time_and_period(self):
        self.assertEqual(parse_time("rendez-vous à 9h30"), time(9, 30))
        self.assertEqual(parse_time("vers 14:00"), time(14, 0))
        self.assertIsNone(parse_time("quand vous voulez"))
        self.assertEqual(parse_period("le matin"), "morning")
        self.assertEqual(parse_period("après-midi"), "afternoon")
        self.assertEqual(parse_period("ce soir"), "evening")

    def test_contact_name_specialty_and_doctor(self):
        text = "Pour Marie Dupont demain, téléphone +212 600 000 001, cardiologie avec Dr Test"
        self.assertEqual(parse_contact(text), "+212600000001")
        self.assertEqual(parse_patient_name("au nom de Marie Dupont, demain à 9h"), "Marie Dupont")
        self.assertEqual(parse_specialty(text, ["Généraliste", "Cardiologie"]), "Cardiologie")
        self.assertEqual(parse_doctor(text, ["Dr Test", "Dr Other"]), "Dr Test")
