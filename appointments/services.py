"""Logique métier des disponibilités et réservations ordonnées."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.db.models import Q

from .models import Appointment, Doctor, DoctorDay, Specialty
from .nlp import (
    parse_contact,
    parse_date,
    parse_doctor,
    parse_patient_name,
    parse_period,
    parse_specialty,
    parse_time,
)


ACTIVE_STATUSES = (Appointment.Status.CONFIRMED, Appointment.Status.COMPLETED)


def _as_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value)
        except ValueError:
            return parse_date(value)
    return None


def _as_time(value):
    if isinstance(value, time):
        return value
    return parse_time(str(value)) if value else None


def _aware_start(doctor_day: DoctorDay, order_number: int, frozen_delay=None) -> datetime:
    naive = datetime.combine(doctor_day.day_date, doctor_day.start_time)
    delay = doctor_day.delay_minutes if frozen_delay is None else frozen_delay
    naive += timedelta(minutes=(order_number - 1) * doctor_day.slot_duration_minutes + delay)
    return timezone.make_aware(naive, timezone.get_current_timezone())


def _slot_dict(doctor_day: DoctorDay, order_number: int, frozen_delay=None) -> dict:
    start = _aware_start(doctor_day, order_number, frozen_delay)
    end = start + timedelta(minutes=doctor_day.slot_duration_minutes)
    return {
        "doctor_day_id": doctor_day.pk,
        "date": doctor_day.day_date.isoformat(),
        "day_start_time": doctor_day.start_time.isoformat(timespec="minutes"),
        "start": start.isoformat(),
        "end": end.isoformat(),
        "doctor": doctor_day.doctor.name,
        "specialty": doctor_day.doctor.specialty.name,
        "order_number": order_number,
    }


def _appointment_dict(appointment: Appointment) -> dict:
    slot = _slot_dict(appointment.doctor_day, appointment.order_number, appointment.frozen_delay)
    return {
        "id": f"apt-{appointment.pk:04d}",
        **slot,
        "patient_name": appointment.patient_name,
        "status": appointment.status,
        "in_progress": appointment.started_at is not None and appointment.finished_at is None,
    }


def _canonical_specialty(value, known):
    value = (value or "").strip()
    if not value:
        return None
    for specialty in known:
        if specialty.casefold() == value.casefold():
            return specialty
    parsed = parse_specialty(value, known)
    if parsed:
        return parsed
    return None


def resolve_params(message: str, parameters: dict | None = None) -> dict:
    """Explicites d'abord, puis extraction déterministe du texte."""
    parameters = parameters or {}
    message = message or ""
    specialties = list(Specialty.objects.values_list("name", flat=True))
    doctors = list(Doctor.objects.values_list("name", flat=True))

    requested_specialty = parameters.get("specialty")
    specialty = _canonical_specialty(requested_specialty, specialties)
    if not specialty and not requested_specialty:
        specialty = parse_specialty(message, specialties)
    if not specialty and not requested_specialty and not parameters.get("doctor"):
        default_name = getattr(settings, "DEFAULT_SPECIALTY", "Généraliste")
        specialty = _canonical_specialty(default_name, specialties)

    requested_doctor = parameters.get("doctor")
    doctor = None
    if requested_doctor:
        doctor = next((name for name in doctors if name.casefold() == str(requested_doctor).strip().casefold()), None)
    else:
        doctor = parse_doctor(message, doctors)

    if doctor and not requested_specialty:
        specialty = Doctor.objects.get(name=doctor).specialty.name
    preferred_date = _as_date(parameters.get("preferred_date"))
    if not preferred_date:
        preferred_date = parse_date(message, today=timezone.localdate())
    preferred_time = _as_time(parameters.get("preferred_time")) or parse_time(message)
    preferred_period = parameters.get("preferred_period") or parse_period(message)
    if preferred_period not in {"morning", "afternoon", "evening"}:
        preferred_period = None

    contact = (parameters.get("contact") or "").strip() or parse_contact(message)
    patient_name = (parameters.get("patient_name") or "").strip() or parse_patient_name(message)
    reason = (parameters.get("reason") or "").strip()

    return {
        "specialty": specialty,
        "specialty_requested": bool(requested_specialty),
        "doctor": doctor,
        "doctor_requested": bool(requested_doctor),
        "preferred_date": preferred_date,
        "preferred_time": preferred_time,
        "preferred_period": preferred_period,
        "contact": contact,
        "patient_name": patient_name,
        "reason": reason,
    }


def _missing_fields(params):
    missing = []
    if not params["specialty"]:
        missing.append("specialty")
    if params["doctor_requested"] and not params["doctor"]:
        missing.append("doctor")
    if not params["preferred_date"]:
        missing.append("preferred_date")
    if not params["patient_name"]:
        missing.append("patient_name")
    if not params["contact"]:
        missing.append("contact")
    return missing


def _available_candidates(
    *,
    date_from: date,
    date_to: date,
    specialty: str | None = None,
    doctor: str | None = None,
    requested_time: time | None = None,
    period: str | None = None,
    limit: int | None = None,
    future_only: bool = True,
) -> list[dict]:
    days = DoctorDay.objects.filter(day_date__range=(date_from, date_to), closed=False).select_related(
        "doctor", "doctor__specialty"
    )
    if specialty:
        days = days.filter(doctor__specialty__name__iexact=specialty)
    if doctor:
        days = days.filter(doctor__name__iexact=doctor)
    days = list(days.order_by("day_date", "start_time", "doctor__name"))
    if not days:
        return []

    ordinal = not requested_time and not period
    active = Appointment.objects.filter(
        doctor_day_id__in=[day.id for day in days], status__in=ACTIVE_STATUSES
    ).values_list("doctor_day_id", "order_number", "started_at", "status", "priority")
    occupied: dict[int, set[int]] = {}
    lower_bound = {}
    for day_id, order_number, started, status, priority in active:
        if started or priority or status == Appointment.Status.COMPLETED:
            lower_bound[day_id] = max(lower_bound.get(day_id, 0), order_number)
        occupied.setdefault(day_id, set()).add(order_number)

    now = timezone.localtime() + timedelta(minutes=getattr(settings, "MIN_LEAD_MINUTES", 0))
    candidates = []
    for doctor_day in days:
        if future_only and doctor_day.day_date < timezone.localdate():
            continue
        for order_number in range(lower_bound.get(doctor_day.pk, 0) + 1, doctor_day.capacity + 1):
            if order_number in occupied.get(doctor_day.id, set()):
                continue
            slot_start = _aware_start(doctor_day, order_number)
            if future_only and not ordinal and slot_start <= now:
                continue
            if requested_time and slot_start.time().replace(tzinfo=None) != requested_time:
                continue
            if period == "morning" and slot_start.hour >= 12:
                continue
            if period == "afternoon" and not 12 <= slot_start.hour < 18:
                continue
            if period == "evening" and slot_start.hour < 18:
                continue
            candidates.append({"doctor_day": doctor_day, "order_number": order_number, "start": slot_start})
    if ordinal:
        candidates.sort(key=lambda item: (
            item["doctor_day"].day_date, item["order_number"], item["doctor_day"].doctor.name
        ))
    else:
        candidates.sort(key=lambda item: (item["start"], item["doctor_day"].doctor.name))
    return candidates[:limit] if limit is not None else candidates


def _suggestions(params, *, limit=3):
    today = timezone.localdate()
    start_date = max(params.get("preferred_date") or today, today)
    end_date = start_date + timedelta(days=min(settings.MAX_AVAILABILITY_DAYS - 1, (date.max - start_date).days))
    candidates = _available_candidates(
        date_from=start_date,
        date_to=end_date,
        specialty=params.get("specialty"),
        doctor=params.get("doctor"),
        future_only=True,
        limit=limit,
    )
    return [
        _slot_dict(item["doctor_day"], item["order_number"])
        for item in candidates
    ]


def _existing_request(request_id):
    appointment = (
        Appointment.objects.filter(request_id=request_id)
        .select_related("doctor_day__doctor__specialty")
        .first()
    )
    if appointment and appointment.status in ACTIVE_STATUSES:
        return {"outcome": "confirmed", "appointment": _appointment_dict(appointment)}
    return None


def _reserve(request_id: str, candidate: dict, params: dict):
    doctor_day_id = candidate["doctor_day"].id
    order_number = candidate["order_number"]
    try:
        with transaction.atomic():
            doctor_day = (
                DoctorDay.objects.select_for_update()
                .select_related("doctor__specialty")
                .get(pk=doctor_day_id)
            )
            if doctor_day.closed or doctor_day.day_date < timezone.localdate() or order_number > doctor_day.capacity:
                return None
            if Appointment.objects.filter(doctor_day=doctor_day, order_number__gte=order_number).filter(
                Q(started_at__isnull=False) | Q(priority=True) | Q(status="completed")
            ).exclude(status="cancelled").exists():
                return None
            if (params["preferred_time"] or params["preferred_period"]) and (
                candidate["start"] != _aware_start(doctor_day, order_number)
            ):
                return None
            existing = Appointment.objects.filter(request_id=request_id).first()
            if existing:
                existing = Appointment.objects.select_related("doctor_day__doctor__specialty").get(pk=existing.pk)
                if existing.status in ACTIVE_STATUSES:
                    return {"outcome": "confirmed", "appointment": _appointment_dict(existing)}
                return None

            if Appointment.objects.filter(
                doctor_day=doctor_day, order_number=order_number, status__in=ACTIVE_STATUSES
            ).exists():
                return None
            appointment = Appointment.objects.create(
                doctor_day=doctor_day, order_number=order_number,
                patient_name=params["patient_name"], contact=params["contact"],
                reason=params["reason"], booked_via="api", request_id=request_id,
            )
            appointment.doctor_day = doctor_day
            return {"outcome": "confirmed", "appointment": _appointment_dict(appointment)}
    except IntegrityError:
        # Les contraintes UNIQUE restent l'arbitre final si deux jours reçoivent
        # simultanément le même request_id.
        replay = _existing_request(request_id)
        if replay:
            return replay
        raise


def process_request(request_id: str, message: str, parameters: dict | None = None, *, ordinal=False) -> dict:
    """Résout une demande, réserve un numéro de passage et renvoie le résultat métier."""
    replay = _existing_request(request_id)
    if replay:
        return replay

    params = resolve_params(message, parameters)
    if ordinal:
        params["preferred_time"] = params["preferred_period"] = None
    missing = _missing_fields(params)
    if missing:
        return {"outcome": "needs_information", "missing_fields": missing}

    preferred_date = params["preferred_date"]
    candidates = _available_candidates(
        date_from=preferred_date,
        date_to=preferred_date,
        specialty=params["specialty"],
        doctor=params["doctor"],
        requested_time=params["preferred_time"],
        period=None if params["preferred_time"] else params["preferred_period"],
        future_only=True,
    )
    for candidate in candidates:
        result = _reserve(request_id, candidate, params)
        if result:
            return result

    replay = _existing_request(request_id)
    if replay:
        return replay

    return {
        "outcome": "slot_unavailable",
        "suggested_slots": _suggestions(params),
    }


def list_availability(*, date_from, date_to, specialty=None, doctor=None, limit=20) -> list[dict]:
    candidates = _available_candidates(
        date_from=date_from,
        date_to=date_to,
        specialty=specialty or None,
        doctor=doctor or None,
        future_only=True,
        limit=limit,
    )
    return [_slot_dict(item["doctor_day"], item["order_number"]) for item in candidates]
