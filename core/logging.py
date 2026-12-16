"""Journal HTTP à champs autorisés, sans corps, paramètres, chemins bruts ni en-têtes."""
import json
import logging
from datetime import datetime, timezone
from time import monotonic

logger = logging.getLogger("m1.http")


def log_response(request, response, started):
    route = getattr(getattr(request, "resolver_match", None), "route", None)
    if route == "health" and response.status_code == 200:
        return
    payload = getattr(response, "data", None) or {}
    outcome = payload.get("data", {}).get("outcome") if isinstance(payload, dict) else None
    error = payload.get("error", {}).get("code") if isinstance(payload, dict) else None
    event = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "request_id": request.request_id,
        "route": route or "unresolved",
        "method": request.method,
        "status": response.status_code,
        "duration_ms": round((monotonic() - started) * 1000, 1),
        "outcome": outcome or error,
    }
    logger.log(logging.WARNING if response.status_code >= 400 else logging.INFO,
               json.dumps(event, ensure_ascii=False))
