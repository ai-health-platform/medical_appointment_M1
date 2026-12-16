import json
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

import yaml
from openapi_schema_validator import OAS30Validator
from openapi_spec_validator import validate
from django.db import OperationalError, connection, transaction
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from appointments.models import Appointment
from tests.base import ScheduleFactoryMixin


@override_settings(INTERNAL_TOKEN="m4-unit", STAFF_TOKEN="staff-unit")
class ContractTests(ScheduleFactoryMixin, TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.spec = yaml.safe_load((Path(__file__).resolve().parents[1] /
                                   "docs/openapi.yaml").read_text(encoding="utf8"))
        validate(cls.spec)

    def setUp(self):
        self.client = APIClient()
        self.client.credentials(HTTP_X_INTERNAL_TOKEN="m4-unit", HTTP_X_STAFF_TOKEN="staff-unit")
        self.day = self.make_day(day_date=timezone.localdate())
        self.date = self.day.day_date.isoformat()

    def check_response(self, response, template, status=200):
        self.assertEqual(response.status_code, status, template)
        method = response.wsgi_request.method.lower()
        data = response.json()
        self.assertEqual(data["request_id"], response["X-Request-ID"])
        self.assertEqual(response["Cache-Control"], "no-store")
        entry = self.spec["paths"][template][method]["responses"][str(status)]
        if "$ref" in entry:
            entry = self.spec["components"]["responses"][entry["$ref"].split("/")[-1]]
        schema = entry["content"]["application/json"]["schema"]
        OAS30Validator({**schema, "components": self.spec["components"]}).validate(data)
        return data.get("data", data.get("error"))

    def test_public_and_booking_contracts(self):
        self.check_response(self.client.get("/health"), "/health")
        for version in ("v1", "v2"):
            base = f"/{version}/appointments/"
            url = base + "requests"
            self.check_response(self.client.post(url, {}, format="json"), url, 400)
            for date, outcome in ((self.date, "confirmed"), ("2001-02-01", "slot_unavailable"),
                                  (None, "needs_information")):
                body = self.appointment_payload(version + outcome, preferred_date=date)
                body["message"] = "RDV"
                result = self.check_response(self.client.post(url, body, format="json"), url)
                self.assertEqual(result["outcome"], outcome)
                if outcome == "confirmed":
                    detail = self.client.get(base + result["appointment"]["id"])
                    self.check_response(detail, base + "{id}")
            url = base + "availability"
            query = {"date_from": self.date, "date_to": self.date, "doctor": "Dr Test"}
            self.check_response(self.client.get(url, query), url)
            self.check_response(self.client.get(url), url, 400)

    def test_staff_contracts(self):
        path = "/v1/doctor-days"
        self.check_response(self.client.get(path, {"date": self.date, "doctor": "Dr Test"}), path)
        url = path + f"/{self.day.pk}/"
        for action, args in [("emergency", {"patient_name": "Test"}), ("delay", {"minutes": 10}),
                             ("next", {}), ("queue", None)]:
            if args is None:
                response = self.client.get(url + action)
            else:
                response = self.client.post(url + action, {"request_id": action, **args}, format="json")
            self.check_response(response, path + "/{day}/" + action)

    def test_authentication_all_routes(self):
        self.client.credentials(HTTP_X_INTERNAL_TOKEN="wrong", HTTP_X_STAFF_TOKEN="staff-unit")
        for template, operations in self.spec["paths"].items():
            if template == "/health":
                continue
            for method in operations:
                with self.subTest(template=template):
                    path = template.format(day=self.day.pk, id="apt-0001")
                    response = getattr(self.client, method)(path)
                    self.check_response(response, template, 401)
        self.assertFalse(Appointment.objects.exists())

    def test_bad_json_and_invalid_correlation(self):
        url = "/v2/appointments/requests"
        response = self.client.post(url, b"{", content_type="application/json",
                                    HTTP_X_REQUEST_ID="invalid id")
        self.check_response(response, url, 400)
        self.assertTrue(response["X-Request-ID"].startswith("req-"))
        self.check_response(self.client.post(url, b"{", content_type="application/json"), url, 400)

    def test_log_redaction(self):
        url = "/v2/appointments/requests"
        body = self.appointment_payload("opaque-id", preferred_date=self.date,
                                        patient_name="PrivateName", contact="private@example.org")
        body["message"] = "SecretMessage"
        with self.assertLogs("m1.http", level="INFO") as captured:
            self.client.post(url, body, format="json")
        logged = captured.records[0].getMessage()
        self.assertEqual(json.loads(logged)["request_id"], "opaque-id")
        for secret in ("SecretMessage", "PrivateName", "private@example.org", "m4-unit", "staff-unit"):
            self.assertNotIn(secret, logged)

    def test_no_contact_from_date(self):
        url = "/v2/appointments/requests"
        body = self.appointment_payload("date", preferred_date=None, contact="")
        body["message"] = f"Je veux confirmer le {self.date}"
        result = self.check_response(self.client.post(url, body, format="json"), url)
        self.assertEqual(result["missing_fields"], ["contact"])
        self.assertFalse(Appointment.objects.exists())

    def test_health_offline(self):
        with patch("core.views.connection.cursor", side_effect=OperationalError("private")):
            result = self.client.get("/health")
        self.assertEqual(result.status_code, 503)
        self.assertNotIn("private", result.content.decode())

    def test_errors_hide_details(self):
        url = "/v2/appointments/availability"
        for exception, code in ((RuntimeError("private"), 500), (OperationalError("private"), 503)):
            with patch("appointments.views.list_availability", side_effect=exception):
                response = self.client.get(url, {"date_from": self.date, "date_to": self.date})
            self.assertEqual(response.status_code, code)
            self.assertNotIn("private", response.content.decode())
            self.assertTrue(response.json()["error"]["retryable"])

    def test_actual_postgresql_timeout(self):
        def slow(**kwargs):
            with transaction.atomic(), connection.cursor() as cursor:
                cursor.execute("SET LOCAL statement_timeout = 20")
                cursor.execute("SELECT pg_sleep(0.15)")

        url = "/v2/appointments/availability"
        with patch("appointments.views.list_availability", side_effect=slow):
            response = self.client.get(url, {"date_from": self.date, "date_to": self.date})
        error = self.check_response(response, url, 504)
        self.assertEqual(error["code"], "SERVICE_TIMEOUT")
        self.assertTrue(error["retryable"])

    def test_dates_and_availability_limit(self):
        url = "/v2/appointments/availability"
        past = (self.day.day_date - timedelta(days=1)).isoformat()
        self.check_response(self.client.get(url, {"date_from": self.date, "date_to": past}), url, 400)
        self.make_day(doctor=self.day.doctor, day_date=self.day.day_date - timedelta(days=1))
        result = self.check_response(self.client.get(url, {"date_from": past, "date_to": self.date,
                                                            "limit": 2}), url)
        self.assertEqual([row["date"] for row in result["slots"]], [self.date] * 2)
