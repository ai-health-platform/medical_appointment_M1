from datetime import time, timedelta
from concurrent.futures import ThreadPoolExecutor

from django.db import connection, connections, close_old_connections
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from appointments.models import Appointment, ScheduleEvent
from tests.base import ScheduleFactoryMixin


@override_settings(INTERNAL_TOKEN="m4", STAFF_TOKEN="staff")
class QueueTests(ScheduleFactoryMixin, TestCase):
    def setUp(self):
        self.day = self.make_day(day_date=timezone.localdate(), capacity=4)
        self.a = self.make_appointment(self.day, 1)
        self.b = self.make_appointment(self.day, 2)
        self.url = f"/v1/doctor-days/{self.day.id}/"
        self.client = APIClient()
        self.client.credentials(HTTP_X_INTERNAL_TOKEN="m4", HTTP_X_STAFF_TOKEN="staff")

    def post(self, action, key, **params):
        return self.client.post(self.url + action, {"request_id": key, **params}, format="json")

    def queue(self):
        return self.client.get(self.url + "queue").json()["data"]["queue"]

    def test_cancelled_history_and_full_day_lookup(self):
        cancelled = self.make_appointment(self.day, 3, status="cancelled")
        self.post("emergency", "priority", patient_name="Example")
        self.make_appointment(self.day, 4)
        cancelled.refresh_from_db()
        self.assertEqual(cancelled.status, "cancelled")
        result = self.client.get("/v1/doctor-days", {"date": self.day.day_date.isoformat()})
        self.assertEqual(result.json()["data"]["days"][0]["doctor_day_id"], self.day.pk)

    def test_future_and_empty_day_reject_next(self):
        day = self.make_day(doctor=self.day.doctor)
        url = f"/v1/doctor-days/{day.pk}/next"
        self.assertEqual(self.client.post(url, {"request_id": "future"}, format="json").status_code, 409)
        self.day.appointments.update(status="cancelled")
        self.assertEqual(self.post("next", "empty").status_code, 409)
        self.assertFalse(ScheduleEvent.objects.exists())

    def test_closed_day_has_no_remaining_places(self):
        for i in range(3):
            self.post("next", f"pass-{i}")
        with connection.cursor() as cursor:
            cursor.execute("SELECT remaining FROM doctor_day_availability WHERE doctor_day_id=%s",
                           [self.day.pk])
            self.assertEqual(cursor.fetchone()[0], 0)
        response = self.client.get("/v2/appointments/availability",
                                   {"date_from": self.day.day_date, "date_to": self.day.day_date})
        self.assertEqual(response.json()["data"]["slots"], [])

    def test_wrong_staff_token(self):
        self.client.credentials(HTTP_X_INTERNAL_TOKEN="m4", HTTP_X_STAFF_TOKEN="wrong")
        self.assertEqual(self.post("delay", "blocked", minutes=30).status_code, 403)
        self.assertFalse(ScheduleEvent.objects.exists())

    def test_access(self):
        self.client.credentials()
        self.assertEqual(self.client.get("/v2/appointments/availability").status_code, 401)
        self.client.credentials(HTTP_X_INTERNAL_TOKEN="m4")
        self.assertEqual(self.post("next", "bad").status_code, 403)
        self.assertEqual(self.client.get(self.url + "queue").status_code, 403)
        self.assertFalse(ScheduleEvent.objects.exists())

    def test_ordinal_booking_detail_and_replay_after_shift(self):
        payload = self.appointment_payload(preferred_time="14:15",
            preferred_date=self.day.day_date.isoformat())
        payload["message"] = "Rendez-vous à 14h15"
        url = "/v2/appointments/requests"
        booked = self.client.post(url, payload, format="json").json()["data"]["appointment"]
        self.assertEqual(booked["order_number"], 3)
        self.assertEqual(booked["doctor_day_id"], self.day.id)
        self.post("emergency", "urgent", patient_name="Test")
        detail = self.client.get("/v2/appointments/" + booked["id"]).json()["data"]["appointment"]
        self.assertEqual(detail["order_number"], 4)
        self.assertNotIn("patient_name", detail)
        replay = self.client.post(url, payload, format="json").json()["data"]["appointment"]
        self.assertEqual(replay["id"], booked["id"])
        self.assertEqual(replay["order_number"], 4)

    def test_delays_and_next_preserve_history(self):
        self.assertEqual(self.post("delay", "d1", minutes=45).status_code, 200)
        self.post("delay", "d1", minutes=45)
        self.assertEqual(self.post("delay", "d1", minutes=50).status_code, 409)
        self.assertEqual(self.queue()[0]["start"][11:16], "09:45")
        self.post("next", "n1")
        self.post("next", "n1")
        self.post("delay", "d2", minutes=20)
        first, second = self.queue()
        self.assertTrue(first["in_progress"])
        self.assertEqual(first["start"][11:16], "09:45")
        self.assertEqual(second["start"][11:16], "10:35")
        self.post("next", "n2")
        self.post("delay", "d3", minutes=10)
        with connection.cursor() as cur:
            cur.execute("SELECT to_char(estimated_time,'HH24:MI') FROM appointment_schedule ORDER BY order_number")
            self.assertEqual(cur.fetchall(), [("09:45",), ("10:35",)])
        self.assertTrue(self.post("next", "n3").json()["data"]["closed"])
        self.assertEqual(self.post("next", "n4").status_code, 409)
        self.assertEqual(self.post("emergency", "late", patient_name="X").status_code, 409)
        self.assertEqual(self.queue()[1]["status"], "completed")

    def test_emergency_fifo_full_and_active_consultation(self):
        self.post("next", "start")
        for key in ("u1", "u1", "u2"):
            self.assertEqual(self.post("emergency", key, patient_name=key).status_code, 200)
        self.assertEqual(self.post("emergency", "u3", patient_name="U").status_code, 409)
        self.assertEqual(self.post("emergency", "u1", patient_name="X").status_code, 409)
        self.assertEqual([r["priority"] for r in self.queue()], [False, True, True, False])
        self.assertEqual(list(Appointment.objects.order_by("order_number").values_list(
            "patient_name", flat=True)), ["Patient Test", "u1", "u2", "Patient Test"])
        self.b.refresh_from_db()
        self.assertEqual(self.b.order_number, 4)

    def test_validation_and_alternatives(self):
        self.assertEqual(self.post("delay", "bad", minutes=-2).status_code, 400)
        self.assertEqual(self.post("emergency", "bad").status_code, 400)
        self.assertEqual(self.client.get("/v1/appointments/apt-99999").status_code, 404)
        self.make_appointment(self.day, 3)
        self.make_appointment(self.day, 4)
        later = self.make_day(doctor=self.day.doctor, day_date=timezone.localdate()+timedelta(days=1))
        payload = self.appointment_payload(preferred_date=self.day.day_date.isoformat())
        data = self.client.post("/v2/appointments/requests", payload, format="json").json()["data"]
        self.assertEqual(data["outcome"], "slot_unavailable")
        self.assertEqual(data["suggested_slots"][0]["doctor_day_id"], later.pk)

    def test_today_does_not_lose_orders_to_elapsed_estimates(self):
        self.day.start_time = time(0)
        self.day.save()
        payload = self.appointment_payload(preferred_date=self.day.day_date.isoformat())
        data = self.client.post("/v2/appointments/requests", payload, format="json").json()["data"]
        self.assertEqual(data["appointment"]["order_number"], 3)


@override_settings(INTERNAL_TOKEN="m4", STAFF_TOKEN="staff")
class QueueConcurrencyTests(ScheduleFactoryMixin, TransactionTestCase):
    def test_parallel_requests_and_repeated_priority(self):
        day = self.make_day(capacity=5)

        def send(i):
            close_old_connections()
            try:
                client = APIClient()
                client.credentials(HTTP_X_INTERNAL_TOKEN="m4", HTTP_X_STAFF_TOKEN="staff")
                if i < 4:
                    return client.post("/v2/appointments/requests",
                                       self.appointment_payload(f"req-{i}"), format="json").status_code
                return client.post(f"/v1/doctor-days/{day.pk}/emergency",
                                   {"request_id": "priority", "patient_name": "Test"},
                                   format="json").status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=8) as workers:
            self.assertEqual(list(workers.map(send, range(8))), [200] * 8)
        self.assertEqual(list(day.appointments.order_by("order_number").values_list(
            "order_number", flat=True)), [1, 2, 3, 4, 5])
        self.assertEqual(day.appointments.get(priority=True).order_number, 1)
        self.assertEqual(day.events.count(), 1)

    def test_simultaneous_next_is_idempotent(self):
        from appointments.queue import operate
        day = self.make_day(day_date=timezone.localdate())
        first = self.make_appointment(day)
        self.make_appointment(day, 2)

        def advance(_):
            close_old_connections()
            try:
                return operate(day.pk, "next", "same-next")
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=8) as workers:
            results = list(workers.map(advance, range(8)))
        self.assertTrue(all(result["current_id"] == f"apt-{first.pk:04d}" for result in results))
        self.assertEqual(day.events.count(), 1)
        self.assertFalse(day.appointments.filter(status="completed").exists())
