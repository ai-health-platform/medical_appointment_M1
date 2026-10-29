from rest_framework.parsers import JSONParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import AppointmentRequestSerializer, AvailabilityQuerySerializer
from .services import list_availability, process_request


class AppointmentRequestView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]  # X-Internal-Token est contrôlé par le middleware.
    parser_classes = [JSONParser]

    def post(self, request):
        serializer = AppointmentRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        payload = serializer.validated_data
        result = process_request(
            request_id=payload["request_id"],
            message=payload["message"],
            parameters=payload.get("parameters", {}),
        )
        return Response(
            {
                "status": "success",
                "request_id": getattr(request, "request_id", ""),
                "data": result,
            }
        )


class AvailabilityView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    parser_classes = [JSONParser]

    def get(self, request):
        serializer = AvailabilityQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        slots = list_availability(**serializer.validated_data)
        return Response(
            {
                "status": "success",
                "request_id": getattr(request, "request_id", ""),
                "data": {"slots": slots},
            }
        )
