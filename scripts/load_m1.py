"""Charge bornée, uniquement dans le réseau du projet compose.demo.yaml."""
import json
import math
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from http.client import HTTPConnection
from time import perf_counter
from urllib.parse import urlencode

from m4_simulator import call


def measure(label, count, operation):
    def timed(i):
        start = perf_counter()
        result = operation(i)
        return (perf_counter() - start) * 1000, result

    start = perf_counter()
    with ThreadPoolExecutor(max_workers=8) as pool:
        samples = list(pool.map(timed, range(count)))
    elapsed = perf_counter() - start
    times = sorted(ms for ms, _ in samples)
    print(json.dumps({"operation": label, "requests": count, "workers": 8,
                      "requests_per_second": round(count / elapsed, 1),
                      "p50_ms": round(times[math.ceil(count * .50) - 1], 1),
                      "p95_ms": round(times[math.ceil(count * .95) - 1], 1),
                      "max_ms": round(times[-1], 1)}))
    return [result for _, result in samples]


def workload():
    now = datetime.now(timezone.utc).date()
    url = "/v2/appointments/availability?" + urlencode(
        {"date_from": now - timedelta(days=1), "date_to": now + timedelta(days=2), "limit": 100})
    rows = call(url)["slots"]
    slot = next(item for item in rows if item["order_number"] == 1)
    reads = measure("availability", 160, lambda _: len(call(url)["slots"]))
    if not all(n == len(rows) for n in reads):
        raise RuntimeError("Disponibilités incohérentes")
    day_path = f"/v1/doctor-days/{slot['doctor_day_id']}/queue"
    before = call(day_path, staff=True)
    capacity = before["capacity"]
    if before["queue"]:
        raise RuntimeError("Journée non vide")

    def book(i):
        return call("/v2/appointments/requests", {
            "request_id": f"load-{i}", "message": "RDV",
            "parameters": {"preferred_date": slot["date"], "doctor": slot["doctor"],
                           "patient_name": f"Simulation {i}", "contact": "load@example.org"}})

    responses = measure("booking", 40, book)
    bookings = [r["appointment"] for r in responses if r["outcome"] == "confirmed"]
    unavailable = sum(r["outcome"] == "slot_unavailable" for r in responses)
    queue = call(day_path, staff=True)["queue"]
    if (len(bookings) != capacity or unavailable != 40 - capacity or
            sorted(b["order_number"] for b in bookings) != list(range(1, capacity + 1)) or
            len(queue) != capacity or {b["id"] for b in bookings} != {b["id"] for b in queue}):
        raise RuntimeError("Écart de capacité ou de rang")
    print(f"confirmed={len(bookings)} unavailable={unavailable} unique={len(queue)}")


def outage():
    for path in ("/health", "/v2/appointments/availability?date_from=2027-01-01&date_to=2027-01-01"):
        import os
        conn = HTTPConnection("m1", 8001, timeout=10)
        conn.request("GET", path, headers={"X-Internal-Token": os.environ["INTERNAL_TOKEN"],
                                           "X-Request-ID": "outage"})
        response = conn.getresponse()
        result = json.load(response)
        conn.close()
        if (response.status != 503 or result["error"]["code"] != "DATABASE_UNAVAILABLE"
                or not result["error"]["retryable"] or result["request_id"] != "outage"):
            raise RuntimeError("Erreur de disponibilité non conforme")
        print(path.split("?")[0], response.status, result["error"]["code"])


if __name__ == "__main__":
    outage() if sys.argv[1:] == ["outage"] else workload()
