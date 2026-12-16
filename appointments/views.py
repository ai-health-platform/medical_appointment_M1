import hmac

from django.conf import settings
from django.shortcuts import get_object_or_404
from core.errors import ApiError
from .models import Appointment, DoctorDay
from .queue import operate, public_record, snapshot
from .serializers import (OrdinalRequestSerializer, DelaySerializer, EmergencySerializer,
                          OperationSerializer, DayQuerySerializer)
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

    ordinal = False

    def post(self, request):
        schema = OrdinalRequestSerializer if self.ordinal else AppointmentRequestSerializer
        serializer = schema(data=request.data)
        serializer.is_valid(raise_exception=True)
        payload = serializer.validated_data
        result = process_request(
            ordinal=self.ordinal,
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


class AppointmentDetailView(APIView):
    def get(self, request, pk):
        item = get_object_or_404(
            Appointment.objects.select_related("doctor_day__doctor__specialty"), pk=pk
        )
        return Response({"status": "success", "request_id": request.request_id,
                         "data": {"appointment": public_record(item)}})


class StaffView(APIView):
    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        token = request.headers.get("X-Staff-Token", "")
        if not settings.STAFF_TOKEN or not hmac.compare_digest(
            token.encode(), settings.STAFF_TOKEN.encode()
        ):
            raise ApiError("FORBIDDEN", "Accès réservé au personnel.", status_code=403)


class QueueView(StaffView):
    def get(self, request, pk):
        return Response({"status": "success", "request_id": request.request_id,
                         "data": snapshot(pk)})


class OperationView(StaffView):
    def post(self, request, pk, action):
        schema = {"next": OperationSerializer, "delay": DelaySerializer,
                  "emergency": EmergencySerializer}[action]
        serializer = schema(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = operate(pk, action, **serializer.validated_data)
        return Response({"status": "success", "request_id": request.request_id, "data": result})


class DayListView(StaffView):
    def get(self, request):
        serializer = DayQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        query = serializer.validated_data
        days = DoctorDay.objects.filter(day_date=query["date"]).select_related("doctor")
        if "doctor" in query:
            days = days.filter(doctor__name__iexact=query["doctor"])
        data = [{"doctor_day_id": day.pk, "doctor": day.doctor.name,
                 "date": day.day_date.isoformat(), "closed": day.closed,
                 "capacity": day.capacity} for day in days]
        return Response({"status": "success", "request_id": request.request_id,
                         "data": {"days": data}})
