from datetime import datetime, time, timedelta

from django.test import TestCase, override_settings
from django.db import connection
from django.utils import timezone
from rest_framework.test import APIClient

from appointments.models import Appointment
from tests.base import ScheduleFactoryMixin


TOKEN = "test-internal-token"


@override_settings(INTERNAL_TOKEN=TOKEN)
class AppointmentApiTests(ScheduleFactoryMixin, TestCase):
    def setUp(self):
        self.day_date = timezone.localdate() + timedelta(days=3)
        self.day = self.make_day(day_date=self.day_date, start_time=time(9, 0), capacity=4)
        self.client = APIClient()
        self.headers = {"HTTP_X_INTERNAL_TOKEN": TOKEN}

    def post_request(self, payload, **headers):
        return self.client.post(
            "/v1/appointments/requests",
            payload,
            format="json",
            **(self.headers | headers),
        )

    def test_health_is_public_and_checks_database(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"]["components"]["database"], "ok")

    def test_internal_token_is_required(self):
        response = self.client.get("/v1/appointments/availability")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"]["code"], "UNAUTHORIZED")

    def test_request_id_header_is_echoed(self):
        response = self.post_request(
            self.appointment_payload("request-header"),
            HTTP_X_REQUEST_ID="trace-123",
        )
        self.assertEqual(response["X-Request-ID"], "trace-123")
        self.assertEqual(response.json()["request_id"], "trace-123")

    def test_booking_calculates_time_from_order(self):
        response = self.post_request(
            self.appointment_payload(
                "request-order-2",
                preferred_time="09:30",
            )
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()["data"]
        self.assertEqual(data["outcome"], "confirmed")
        appointment = data["appointment"]
        self.assertEqual(appointment["order_number"], 2)
        self.assertEqual(datetime.fromisoformat(appointment["start"]).time().replace(tzinfo=None), time(9, 30))
        self.assertEqual(Appointment.objects.get(request_id="request-order-2").order_number, 2)

    def test_booking_without_time_preference_assigns_first_free_order(self):
        response = self.post_request(self.appointment_payload("request-order-only"))
        data = response.json()["data"]
        appointment = data["appointment"]
        self.assertEqual(data["outcome"], "confirmed")
        self.assertEqual(appointment["order_number"], 1)
        self.assertEqual(datetime.fromisoformat(appointment["start"]).time().replace(tzinfo=None), time(9, 0))

    def test_missing_information_and_unknown_specialty(self):
        missing = self.post_request(
            {"request_id": "request-missing", "message": "Je voudrais un rendez-vous", "parameters": {}}
        ).json()["data"]
        self.assertEqual(missing["outcome"], "needs_information")
        self.assertIn("preferred_date", missing["missing_fields"])
        self.assertIn("contact", missing["missing_fields"])

        unknown = self.post_request(
            self.appointment_payload("request-unknown", specialty="Neurochirurgie")
        ).json()["data"]
        self.assertEqual(unknown["outcome"], "needs_information")
        self.assertIn("specialty", unknown["missing_fields"])

    def test_idempotent_replay_returns_same_appointment(self):
        payload = self.appointment_payload("request-idempotent")
        first = self.post_request(payload).json()["data"]
        second = self.post_request(payload).json()["data"]
        self.assertEqual(first["outcome"], "confirmed")
        self.assertEqual(second["appointment"]["id"], first["appointment"]["id"])
        self.assertEqual(Appointment.objects.filter(request_id="request-idempotent").count(), 1)

    def test_occupied_time_returns_suggestions(self):
        self.make_appointment(self.day, order_number=1)
        response = self.post_request(self.appointment_payload("request-full", preferred_time="09:00"))
        data = response.json()["data"]
        self.assertEqual(data["outcome"], "slot_unavailable")
        self.assertGreaterEqual(len(data["suggested_slots"]), 1)
        self.assertEqual(data["suggested_slots"][0]["order_number"], 2)

    def test_availability_lists_unoccupied_ordinals_with_estimated_times(self):
        self.make_appointment(self.day, order_number=1)
        response = self.client.get(
            "/v1/appointments/availability",
            {
                "date_from": self.day_date.isoformat(),
                "date_to": self.day_date.isoformat(),
                "specialty": "Généraliste",
                "limit": 10,
            },
            **self.headers,
        )
        self.assertEqual(response.status_code, 200)
        slots = response.json()["data"]["slots"]
        self.assertEqual(len(slots), 3)
        self.assertEqual(slots[0]["order_number"], 2)
        self.assertEqual(datetime.fromisoformat(slots[0]["start"]).time().replace(tzinfo=None), time(9, 30))

    def test_estimated_time_changes_when_day_start_changes_but_order_does_not(self):
        appointment = self.make_appointment(self.day, order_number=3)

        def view_value():
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT order_number, to_char(estimated_time, 'HH24:MI') "
                    "FROM appointment_schedule WHERE appointment_id = %s",
                    [appointment.pk],
                )
                return cursor.fetchone()

        self.assertEqual(view_value(), (3, "10:00"))
        self.day.start_time = time(10, 0)
        self.day.save(update_fields=["start_time"])
        self.assertEqual(view_value(), (3, "11:00"))

    def test_invalid_time_and_long_availability_range_are_rejected(self):
        payload = self.appointment_payload("request-invalid", preferred_time="09:15")
        response = self.post_request(payload)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "INVALID_REQUEST")

        start = timezone.localdate().isoformat()
        end = (timezone.localdate() + timedelta(days=31)).isoformat()
        response = self.client.get(
            "/v1/appointments/availability",
            {"date_from": start, "date_to": end},
            **self.headers,
        )
        self.assertEqual(response.status_code, 400)
