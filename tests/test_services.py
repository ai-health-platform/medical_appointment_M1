from datetime import time, timedelta

from django.test import TestCase
from django.utils import timezone

from appointments.models import Appointment
from appointments.queue import operate
from appointments.services import _available_candidates, _reserve, process_request, resolve_params
from tests.base import ScheduleFactoryMixin


class BookingRulesTests(ScheduleFactoryMixin, TestCase):
    def setUp(self):
        self.day = self.make_day(start_time=time(9), capacity=22)
        self.params = self.appointment_payload()["parameters"]

    def candidates(self):
        return _available_candidates(date_from=self.day.day_date, date_to=self.day.day_date)

    def test_periods_v1(self):
        for period, rank in (("morning", 1), ("afternoon", 7), ("evening", 19)):
            with self.subTest(period=period):
                data = process_request(period, "RDV", dict(self.params, preferred_period=period))
                self.assertEqual(data["appointment"]["order_number"], rank)

    def test_doctor_without_specialty(self):
        doctor = self.make_doctor("Dr Radio", "Radiologie")
        self.make_day(doctor=doctor)
        params = {k: v for k, v in self.params.items() if k != "specialty"}
        result = process_request("radio", "RDV", dict(params, doctor="Dr Radio"))
        self.assertEqual(result["appointment"]["specialty"], "Radiologie")
        self.assertIsNone(resolve_params("RDV", {"preferred_period": "invalid"})["preferred_period"])

    def test_unavailable_legacy_slot_after_delay(self):
        first = self.candidates()[0]
        params = resolve_params("RDV", dict(self.params, preferred_time=time(9)))
        operate(self.day.pk, "delay", "delay", minutes=30)
        self.assertIsNone(_reserve("stale", first, params))
        self.assertFalse(Appointment.objects.exists())

    def test_stale_rank_after_priority(self):
        first = self.candidates()[0]
        operate(self.day.pk, "emergency", "emergency", patient_name="Test")
        self.assertIsNone(_reserve("stale", first, resolve_params("RDV", self.params)))
        self.assertEqual(Appointment.objects.count(), 1)

    def test_stale_rank_after_closing(self):
        first = self.candidates()[0]
        self.day.closed = True
        self.day.save(update_fields=["closed"])
        self.assertIsNone(_reserve("stale", first, resolve_params("RDV", self.params)))
        self.assertFalse(Appointment.objects.exists())

    def test_no_legacy_reservation_at_elapsed_time(self):
        self.make_day(doctor=self.day.doctor, day_date=timezone.localdate(), start_time=time(0))
        params = dict(self.params, preferred_date=timezone.localdate(), preferred_time=time(0))
        self.assertEqual(process_request("elapsed", "RDV", params)["outcome"], "slot_unavailable")

    def test_priority_and_closed_days_ignored_for_alternatives(self):
        operate(self.day.pk, "emergency", "priority", patient_name="Test")
        self.assertEqual(self.candidates()[0]["order_number"], 2)
        self.day.closed = True
        self.day.save(update_fields=["closed"])
        later = self.make_day(doctor=self.day.doctor, day_date=self.day.day_date + timedelta(days=1))
        result = process_request("alternatives", "RDV", self.params)
        self.assertEqual({s["doctor_day_id"] for s in result["suggested_slots"]}, {later.pk})
