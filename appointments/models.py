"""Données du planning et des rendez-vous.

L'heure d'un rendez-vous est dérivée de sa journée et de son ordre ; elle n'est
pas stockée sur Appointment.
"""

from django.db import models
from django.db.models import Q
from django.core.exceptions import ValidationError


class Specialty(models.Model):
    name = models.CharField(max_length=100, unique=True)

    class Meta:
        ordering = ("name",)
        verbose_name_plural = "specialties"

    def __str__(self):
        return self.name


class Doctor(models.Model):
    name = models.CharField(max_length=150, unique=True)
    specialty = models.ForeignKey(
        Specialty,
        on_delete=models.PROTECT,
        related_name="doctors",
    )

    class Meta:
        ordering = ("name",)

    def __str__(self):
        return self.name


class DoctorDay(models.Model):
    doctor = models.ForeignKey(
        Doctor,
        on_delete=models.PROTECT,
        related_name="consultation_days",
    )
    day_date = models.DateField()
    start_time = models.TimeField()
    slot_duration_minutes = models.PositiveSmallIntegerField(default=30)
    delay_minutes = models.PositiveSmallIntegerField(default=0)
    closed = models.BooleanField(default=False)
    capacity = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ("day_date", "start_time", "doctor__name")
        constraints = [
            models.UniqueConstraint(
                fields=("doctor", "day_date"),
                name="uniq_doctor_consultation_day",
            ),
            models.CheckConstraint(
                condition=Q(slot_duration_minutes__gt=0),
                name="doctor_day_duration_positive",
            ),
            models.CheckConstraint(
                condition=Q(capacity__gt=0),
                name="doctor_day_capacity_positive",
            ),
        ]

    def __str__(self):
        return f"{self.doctor} — {self.day_date}"


class Appointment(models.Model):
    class Status(models.TextChoices):
        CONFIRMED = "confirmed", "Confirmed"
        CANCELLED = "cancelled", "Cancelled"
        COMPLETED = "completed", "Completed"

    doctor_day = models.ForeignKey(
        DoctorDay,
        on_delete=models.PROTECT,
        related_name="appointments",
    )
    order_number = models.PositiveSmallIntegerField()
    priority = models.BooleanField(default=False)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    frozen_delay = models.PositiveSmallIntegerField(null=True, blank=True)
    patient_name = models.CharField(max_length=150)
    contact = models.CharField(max_length=254, blank=True)
    reason = models.CharField(max_length=500, blank=True)
    booked_via = models.CharField(max_length=40, blank=True)
    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.CONFIRMED,
    )
    # Null pour les rendez-vous importés depuis le fichier source ; renseigné
    # pour les demandes faites via l'API. PostgreSQL autorise plusieurs NULL
    # dans cette contrainte UNIQUE.
    request_id = models.CharField(max_length=100, unique=True, null=True, blank=True)
    # Clé technique déterministe pour rejouer l'import sans persister l'ancien
    # horaire du créneau source ni le Patient ID du classeur.
    source_key = models.CharField(max_length=100, unique=True, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("doctor_day__day_date", "doctor_day__doctor__name", "order_number")
        constraints = [
            models.UniqueConstraint(
                fields=("doctor_day",),
                condition=Q(started_at__isnull=False, status="confirmed"),
                name="one_current_consultation",
            ),
            models.UniqueConstraint(
                fields=("doctor_day", "order_number"),
                condition=~Q(status="cancelled"),
                name="uniq_active_order_per_doctor_day",
            ),
            models.CheckConstraint(
                condition=Q(order_number__gt=0),
                name="appointment_order_positive",
            ),
            models.CheckConstraint(
                condition=Q(status__in=("confirmed", "cancelled", "completed")),
                name="appointment_status_valid",
            ),
        ]
        indexes = [
            models.Index(fields=("status", "doctor_day"), name="apt_status_day_idx"),
        ]

    def __str__(self):
        return f"{self.doctor_day} — patient {self.order_number}"

    def clean(self):
        super().clean()
        if self.doctor_day_id and self.order_number > self.doctor_day.capacity:
            raise ValidationError(
                {"order_number": "L'ordre de passage dépasse la capacité de la journée."}
            )


class ScheduleEvent(models.Model):
    doctor_day = models.ForeignKey(DoctorDay, on_delete=models.PROTECT, related_name="events")
    request_id = models.CharField(max_length=100, unique=True)
    action = models.CharField(max_length=20)
    minutes = models.PositiveSmallIntegerField(default=0)
    result = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)
