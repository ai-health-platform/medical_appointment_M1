from django.db import connection
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView


class HealthView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        request_id = getattr(request, "request_id", "")
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1 FROM appointments_scheduleevent LIMIT 1")
        except Exception:
            return Response(
                {
                    "status": "error",
                    "request_id": request_id,
                    "error": {
                        "code": "DATABASE_UNAVAILABLE",
                        "message": "La base de données est indisponible.",
                        "retryable": True,
                        "details": {"components": {"database": "unavailable"}},
                    },
                },
                status=503,
            )
        return Response(
            {
                "status": "success",
                "request_id": request_id,
                "data": {"status": "ok", "components": {"database": "ok"}},
            }
        )
