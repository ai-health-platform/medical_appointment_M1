from datetime import date, datetime, time
from unittest.mock import Mock

from django.core.exceptions import ValidationError
from django.test import SimpleTestCase

from appointments import nlp
from appointments.importer import _booked_via, _date, _parse_slot, ImportScheduleError
from appointments.models import DoctorDay, Appointment, Doctor, Specialty
from appointments.services import _as_date, _as_time, _slot_dict, _missing_fields
from appointments.queue import delay, emergency
from core.errors import ApiError


class ExtractionTests(SimpleTestCase):
    def test_iso_date_is_not_a_phone_number(self):
        self.assertIsNone(nlp.parse_contact("RDV le 2027-01-23"))
        self.assertEqual(nlp.parse_contact("2027-01-23 0612345678"), "0612345678")

    def test_irm_is_not_part_of_confirm(self):
        self.assertIsNone(nlp.parse_specialty("Je veux confirmer", ["IRM"]))
        self.assertEqual(nlp.parse_specialty("une IRM", ["IRM"]), "IRM")

    def test_doctor_name_boundary(self):
        self.assertEqual(nlp.parse_doctor("Dr Demo 10", ["Dr Demo 1", "Dr Demo 10"]), "Dr Demo 10")

    def test_today_and_no_patient(self):
        today = date(2026, 12, 31)
        self.assertEqual(nlp.parse_date("aujourd’hui", today), today)
        self.assertIsNone(nlp.parse_patient_name("rendez-vous pour demain"))
        self.assertIsNone(nlp.parse_patient_name("pour un généraliste"))

    def test_calendar(self):
        today = date(2026, 12, 31)
        for value, expected in [
            ("", None), ("2027-01-14", date(2027, 1, 14)), ("2027-02-29", None),
            ("01/01", date(2027, 1, 1)), ("1er février", None),
            ("1 février", date(2027, 2, 1)), ("31 avril", None),
            ("12/02/27", date(2027, 2, 12)), ("demain", date(2027, 1, 1)),
        ]:
            with self.subTest(value=value):
                self.assertEqual(nlp.parse_date(value, today), expected)

    def test_values_and_aliases(self):
        self.assertEqual(_as_date(datetime(2027, 1, 4)), date(2027, 1, 4))
        self.assertEqual(_as_date("2027-01-04"), date(2027, 1, 4))
        self.assertEqual(_as_date("04/01/2027"), date(2027, 1, 4))
        self.assertEqual(_as_time("14h"), time(14))
        self.assertEqual(nlp.parse_specialty("pédiatre", ["Pédiatrie"]), "Pédiatrie")
        self.assertEqual(nlp.parse_contact("a@example.org"), "a@example.org")
        for parser in (nlp.parse_patient_name, nlp.parse_contact, nlp.parse_time):
            self.assertIsNone(parser(""))

    def test_missing_information(self):
        params = dict(specialty=None, doctor_requested=True, doctor=None,
                      preferred_date=None, patient_name=None, contact=None)
        self.assertEqual(_missing_fields(params), ["specialty", "doctor", "preferred_date",
                                                   "patient_name", "contact"])


class BusinessRuleTests(SimpleTestCase):
    def setUp(self):
        specialty = Specialty(name="IRM")
        doctor = Doctor(name="Dr Exemple", specialty=specialty)
        self.day = DoctorDay(pk=1, doctor=doctor, day_date=date(2027, 1, 4),
                             capacity=4, start_time=time(9), delay_minutes=20)

    def test_estimate_with_and_without_frozen_delay(self):
        self.assertEqual(_slot_dict(self.day, 3)["start"][11:16], "10:20")
        self.assertEqual(_slot_dict(self.day, 3, 0)["start"][11:16], "10:00")
        self.assertEqual(_slot_dict(self.day, 3, 5)["end"][11:16], "10:35")

    def test_model_capacity_and_labels(self):
        apt = Appointment(doctor_day=self.day, order_number=5)
        with self.assertRaises(ValidationError):
            apt.clean()
        self.assertEqual(str(self.day.doctor.specialty), "IRM")
        self.assertIn("Dr Exemple", str(apt))
        apt.order_number = 4
        apt.clean()

    def test_midnight_rejected_without_write(self):
        self.day.start_time = time(19)
        with self.assertRaises(ApiError):
            delay(self.day, [], 180)

    def test_no_priority_after_full_queue(self):
        items = [Appointment(order_number=i) for i in range(1, 5)]
        with self.assertRaises(ApiError):
            emergency(self.day, items, "Exemple")

    def test_delay_only_waiting(self):
        self.day.save = Mock()
        delay(self.day, [Appointment(status="completed")], 15)
        self.assertEqual(self.day.start_time, time(9))
        self.assertEqual(self.day.delay_minutes, 35)

    def test_import_helpers(self):
        self.assertEqual(_date("04/01/2027", 2), self.day.day_date)
        self.assertEqual(_date(self.day.day_date, 2), self.day.day_date)
        self.assertEqual(_booked_via("WhatsApp:123456"), "whatsapp")
        self.assertEqual(_booked_via("contact@example.org"), "other")
        for slot in ("25:00-25:30", "09:00-10:00", "09:30-09:00"):
            with self.assertRaisesRegex(ImportScheduleError, "Ligne 3"):
                _parse_slot(slot, 3)
