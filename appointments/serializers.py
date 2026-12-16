from datetime import time

from django.conf import settings
from rest_framework import serializers


class AppointmentParametersSerializer(serializers.Serializer):
    specialty = serializers.CharField(max_length=100, required=False, allow_blank=True, allow_null=True)
    doctor = serializers.CharField(max_length=150, required=False, allow_blank=True, allow_null=True)
    preferred_date = serializers.DateField(
        required=False,
        input_formats=("%Y-%m-%d", "%d/%m/%Y", "%d/%m/%y"),
        allow_null=True,
    )
    preferred_time = serializers.TimeField(
        required=False,
        input_formats=("%H:%M", "%H:%M:%S"),
        allow_null=True,
    )
    preferred_period = serializers.ChoiceField(
        choices=("morning", "afternoon", "evening"),
        required=False,
        allow_null=True,
    )
    contact = serializers.CharField(max_length=254, required=False, allow_blank=True, allow_null=True)
    patient_name = serializers.CharField(max_length=150, required=False, allow_blank=True, allow_null=True)
    reason = serializers.CharField(max_length=500, required=False, allow_blank=True, allow_null=True)

    def validate_preferred_time(self, value: time | None):
        if value and (value.minute not in (0, 30) or value.second or value.microsecond):
            raise serializers.ValidationError("L'heure doit correspondre à un créneau de 30 minutes.")
        return value


class AppointmentRequestSerializer(serializers.Serializer):
    request_id = serializers.CharField(max_length=100, allow_blank=False, trim_whitespace=True)
    message = serializers.CharField(max_length=2000, allow_blank=False, trim_whitespace=True)
    parameters = AppointmentParametersSerializer(required=False, default=dict)


class AvailabilityQuerySerializer(serializers.Serializer):
    date_from = serializers.DateField(input_formats=("%Y-%m-%d", "%d/%m/%Y"))
    date_to = serializers.DateField(input_formats=("%Y-%m-%d", "%d/%m/%Y"))
    specialty = serializers.CharField(max_length=100, required=False, allow_blank=True)
    doctor = serializers.CharField(max_length=150, required=False, allow_blank=True)
    limit = serializers.IntegerField(required=False, default=20, min_value=1, max_value=100)

    def validate(self, attrs):
        start = attrs["date_from"]
        end = attrs["date_to"]
        if end < start:
            raise serializers.ValidationError({"date_to": "Doit être égale ou postérieure à date_from."})
        if (end - start).days >= settings.MAX_AVAILABILITY_DAYS:
            raise serializers.ValidationError({"date_to": f"La période ne peut pas dépasser {settings.MAX_AVAILABILITY_DAYS} jours."})
        return attrs


class OrdinalParametersSerializer(AppointmentParametersSerializer):
    preferred_time = None
    preferred_period = None


class OrdinalRequestSerializer(AppointmentRequestSerializer):
    parameters = OrdinalParametersSerializer(required=False, default=dict)


class OperationSerializer(serializers.Serializer):
    request_id = serializers.RegexField(r"^[A-Za-z0-9._:-]{1,100}$")


class DelaySerializer(OperationSerializer):
    minutes = serializers.IntegerField(min_value=1, max_value=720)


class EmergencySerializer(OperationSerializer):
    patient_name = serializers.CharField(max_length=150)


class DayQuerySerializer(serializers.Serializer):
    date = serializers.DateField()
    doctor = serializers.CharField(max_length=150, required=False)
