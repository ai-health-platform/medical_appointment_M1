"""Erreur HTTP commune et format de réponse d'erreur de l'API."""

from django.db import OperationalError, InterfaceError
from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework.views import exception_handler
from rest_framework.response import Response


class ApiError(APIException):
    def __init__(self, code="INVALID_REQUEST", message="Requête invalide.", *, status_code=400, details=None, retryable=False):
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details or {}
        self.retryable = retryable
        super().__init__(detail=message, code=code)


def _error_payload(request_id, code, message, details=None, retryable=False):
    return {
        "status": "error",
        "request_id": request_id,
        "error": {
            "code": code,
            "message": message,
            "retryable": bool(retryable),
            "details": details or {},
        },
    }


def api_exception_handler(exc, context):
    request = context.get("request")
    request_id = getattr(request, "request_id", "")
    if isinstance(exc, (OperationalError, InterfaceError)):
        timed_out = getattr(exc.__cause__, "pgcode", None) == "57014"
        return Response(_error_payload(
            request_id, "SERVICE_TIMEOUT" if timed_out else "DATABASE_UNAVAILABLE",
            "Délai dépassé." if timed_out else "Base de données indisponible.",
            retryable=True,
        ), status=504 if timed_out else 503)
    if isinstance(exc, ApiError):
        return Response(
            _error_payload(request_id, exc.code, exc.message, exc.details, exc.retryable),
            status=exc.status_code,
        )

    response = exception_handler(exc, context)
    if response is None:
        return Response(
            _error_payload(request_id, "INTERNAL_ERROR", "Une erreur interne est survenue.", retryable=True),
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    if response.status_code == status.HTTP_401_UNAUTHORIZED:
        code, message = "UNAUTHORIZED", "Authentification requise."
    elif response.status_code == status.HTTP_404_NOT_FOUND:
        code, message = "NOT_FOUND", "Ressource introuvable."
    elif response.status_code >= 500:
        code, message = "INTERNAL_ERROR", "Une erreur interne est survenue."
    else:
        code, message = "INVALID_REQUEST", "Requête invalide."
    # Les détails contiennent les noms de champs et messages de validation,
    # jamais la valeur envoyée par le client.
    response.data = _error_payload(request_id, code, message, response.data)
    return response
