"""Simulateur HTTP de M4 pour compose.demo.yaml. Aucun accès à la base."""
from datetime import datetime, timedelta, timezone
from http.client import HTTPConnection, HTTPException
import json
import os
from urllib.parse import urlencode
from uuid import uuid4


def call(path, body=None, *, staff=False):
    key = body["request_id"] if body else str(uuid4())
    headers = {"X-Request-ID": key, "X-Internal-Token": os.environ["INTERNAL_TOKEN"],
               "Content-Type": "application/json"}
    if staff:
        headers["X-Staff-Token"] = os.environ["STAFF_TOKEN"]
    for attempt in range(2):
        conn = HTTPConnection("m1", 8001, timeout=10)
        try:
            conn.request("POST" if body else "GET", path, json.dumps(body) if body else None, headers)
            response = conn.getresponse()
            result = json.load(response)
            if result.get("request_id") != key or response.getheader("X-Request-ID") != key:
                raise RuntimeError("Corrélation perdue")
            if response.status == 200:
                return result["data"]
            if attempt or response.status not in (503, 504):
                raise RuntimeError(result["error"]["code"])
        except (OSError, HTTPException):
            if attempt:
                raise
        finally:
            conn.close()


def main():
    today = datetime.now(timezone.utc).date()
    query = urlencode({"date_from": today - timedelta(days=1), "date_to": today + timedelta(days=1)})
    slots = call("/v2/appointments/availability?" + query)["slots"]
    slot = slots[0]
    day = f"/v1/doctor-days/{slot['doctor_day_id']}/"
    print("Journée fictive", slot["date"], slot["doctor"])
    payload = {"message": "Je souhaite un rendez-vous", "request_id": "information"}
    print("Demande incomplète", call("/v1/appointments/requests", payload)["outcome"])
    unavailable = {"request_id": "unavailable", "message": "Rendez-vous",
                   "parameters": {"preferred_date": str(today + timedelta(days=7)),
                                  "doctor": slot["doctor"], "specialty": slot["specialty"],
                                  "patient_name": "Exemple", "contact": "demo@example.org"}}
    print("Journée sans planning", call("/v2/appointments/requests", unavailable)["outcome"])
    for number in (1, 2):
        payload.update(request_id=f"booking-{number}", parameters={
            "preferred_date": slot["date"], "doctor": slot["doctor"],
            "specialty": slot["specialty"], "patient_name": f"Exemple {number}",
            "contact": f"demo{number}@example.org",
        })
        booking = call("/v2/appointments/requests", payload)["appointment"]
        print("Confirmation", booking["id"], "rang", booking["order_number"])
    print("Rejeu de la seconde demande", call("/v2/appointments/requests", payload)["appointment"]["id"])
    for action, key, args in (
        ("delay", "late", {"minutes": 45}), ("next", "first", {}),
        ("delay", "running", {"minutes": 15}),
        ("emergency", "priority", {"patient_name": "Priorité fictive"}),
    ):
        print(action, call(day + action, {"request_id": key, **args}, staff=True))
    updated = call("/v2/appointments/" + booking["id"])["appointment"]
    print("Rang actualisé", updated["id"], updated["order_number"], "estimation", updated["start"])
    print("File", [item["id"] for item in call(day + "queue", staff=True)["queue"]])
    for number in range(3):
        print("Avancement", call(day + "next", {"request_id": f"next-{number}"}, staff=True))


if __name__ == "__main__":
    main()
