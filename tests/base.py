from datetime import time, timedelta

from django.utils import timezone

from appointments.models import Appointment, Doctor, DoctorDay, Specialty


class ScheduleFactoryMixin:
    def make_doctor(self, name="Dr Test", specialty_name="Généraliste"):
        specialty, _ = Specialty.objects.get_or_create(name=specialty_name)
        return Doctor.objects.create(name=name, specialty=specialty)

    def make_day(self, *, doctor=None, day_date=None, start_time=time(9, 0), capacity=4):
        doctor = doctor or self.make_doctor()
        day_date = day_date or (timezone.localdate() + timedelta(days=3))
        return DoctorDay.objects.create(
            doctor=doctor,
            day_date=day_date,
            start_time=start_time,
            slot_duration_minutes=30,
            capacity=capacity,
        )

    def make_appointment(self, doctor_day, order_number=1, **kwargs):
        return Appointment.objects.create(
            doctor_day=doctor_day,
            order_number=order_number,
            patient_name=kwargs.pop("patient_name", "Patient Test"),
            contact=kwargs.pop("contact", "+212600000001"),
            **kwargs,
        )

    def appointment_payload(self, request_id="request-test", **parameters):
        defaults = {
            "specialty": "Généraliste",
            "preferred_date": (timezone.localdate() + timedelta(days=3)).isoformat(),
            "patient_name": "Patient Test",
            "contact": "+212600000001",
        }
        defaults.update(parameters)
        return {
            "request_id": request_id,
            "message": "Je souhaite un rendez-vous.",
            "parameters": defaults,
        }
