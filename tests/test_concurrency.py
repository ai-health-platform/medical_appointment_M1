from concurrent.futures import ThreadPoolExecutor
from datetime import time, timedelta
from unittest import skipUnless

from django.db import close_old_connections, connections, connection
from django.test import TransactionTestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from tests.base import ScheduleFactoryMixin


TOKEN = "test-internal-token"


@skipUnless(connection.vendor == "postgresql", "Ce test de verrouillage requiert PostgreSQL.")
@override_settings(INTERNAL_TOKEN=TOKEN)
class AppointmentConcurrencyTests(ScheduleFactoryMixin, TransactionTestCase):
    reset_sequences = True

    def setUp(self):
        self.day_date = timezone.localdate() + timedelta(days=4)
        self.make_day(day_date=self.day_date, start_time=time(10, 0), capacity=2)

    def send(self, request_id):
        close_old_connections()
        try:
            client = APIClient()
            response = client.post(
                "/v1/appointments/requests",
                self.appointment_payload(
                    request_id,
                    preferred_date=self.day_date.isoformat(),
                    preferred_time="10:00",
                ),
                format="json",
                HTTP_X_INTERNAL_TOKEN=TOKEN,
            )
            return response.status_code, response.json()["data"]["outcome"]
        finally:
            connections.close_all()

    def test_eight_requests_for_one_order_create_only_one_booking(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(self.send, [f"parallel-{i}" for i in range(8)]))
        self.assertTrue(all(status == 200 for status, _ in results))
        outcomes = [outcome for _, outcome in results]
        self.assertEqual(outcomes.count("confirmed"), 1)
        self.assertEqual(outcomes.count("slot_unavailable"), 7)

    def test_same_request_id_replayed_concurrently_is_idempotent(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(self.send, ["same-request"] * 8))
        self.assertTrue(all(status == 200 for status, _ in results))
        self.assertEqual([outcome for _, outcome in results].count("confirmed"), 8)
