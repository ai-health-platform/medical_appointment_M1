"""Request correlation and shared-secret protection for internal routes."""

import hmac
import json
import re
import uuid
from time import monotonic
from .logging import log_response

from django.conf import settings
from django.http import JsonResponse

from .errors import _error_payload


REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._:-]{1,100}$")


class RequestIdMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        started = monotonic()
        candidate = request.headers.get("X-Request-ID", "").strip()
        if not candidate and request.method in {"POST", "PUT", "PATCH"}:
            try:
                size = int(request.META.get("CONTENT_LENGTH") or 0)
                body = request.body if 0 < size <= 8192 else b""
                if len(body) <= 8192:
                    payload = json.loads(body.decode("utf-8")) if body else {}
                    if isinstance(payload, dict):
                        candidate = str(payload.get("request_id", "")).strip()
            except (ValueError, AttributeError, RecursionError):
                candidate = ""
        if not REQUEST_ID_RE.fullmatch(candidate):
            candidate = f"req-{uuid.uuid4().hex[:8]}"
        request.request_id = candidate
        response = self.get_response(request)
        response["X-Request-ID"] = candidate
        response["Cache-Control"] = "no-store"
        response["X-Content-Type-Options"] = "nosniff"
        log_response(request, response, started)
        return response


class InternalTokenMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path.startswith(("/v1/", "/v2/")):
            expected = str(getattr(settings, "INTERNAL_TOKEN", ""))
            supplied = request.headers.get("X-Internal-Token", "")
            if not expected or not supplied or not hmac.compare_digest(supplied.encode(), expected.encode()):
                response = JsonResponse(
                    _error_payload(
                        getattr(request, "request_id", ""),
                        "UNAUTHORIZED",
                        "Authentification requise.",
                    ),
                    status=401,
                )
                response["X-Request-ID"] = getattr(request, "request_id", "")
                return response
        return self.get_response(request)
