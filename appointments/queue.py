"""Opérations du personnel, sérialisées par journée de consultation."""
from datetime import datetime, timedelta

from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone

from core.errors import ApiError
from .models import Appointment, DoctorDay, ScheduleEvent
from .services import _appointment_dict, _aware_start


def conflict(message):
    raise ApiError("QUEUE_CONFLICT", message, status_code=409)


def locked_day(pk):
    return get_object_or_404(
        DoctorDay.objects.select_related("doctor__specialty").select_for_update(of=("self",)),
        pk=pk,
    )


def entries(day):
    return list(day.appointments.exclude(status="cancelled").order_by("order_number"))


def public_record(item):
    result = _appointment_dict(item)
    result.pop("patient_name")
    return result


@transaction.atomic
def snapshot(day_id):
    day = locked_day(day_id)
    items = entries(day)
    records = []
    for item in items:
        item.doctor_day = day
        records.append({**public_record(item), "priority": item.priority})
    return {
        "doctor_day_id": day.id, "date": day.day_date.isoformat(),
        "day_start_time": day.start_time.isoformat(timespec="minutes"),
        "delay_minutes": day.delay_minutes, "closed": day.closed,
        "capacity": day.capacity, "queue": records,
    }


def delay(day, items, minutes):
    last = _aware_start(day, day.capacity)
    if (last + timedelta(minutes=minutes + day.slot_duration_minutes)).date() != day.day_date:
        conflict("Ce retard ferait dépasser la journée de consultation.")
    if any(item.started_at or item.status == "completed" for item in items):
        day.delay_minutes += minutes
    else:
        start = datetime.combine(day.day_date, day.start_time)
        day.start_time = (start + timedelta(minutes=minutes)).time()
    day.save(update_fields=["delay_minutes", "start_time"])
    return {"day_start_time": day.start_time.isoformat(timespec="minutes"),
            "delay_minutes": day.delay_minutes}


def emergency(day, items, patient_name):
    # Les urgences de même priorité restent dans leur ordre d'arrivée.
    boundary = max((item.order_number for item in items
                    if item.started_at or item.status == "completed" or item.priority), default=0)
    target = boundary + 1
    occupied = {item.order_number: item for item in items}
    gap = target
    while gap in occupied:
        gap += 1
    if gap > day.capacity:
        conflict("Aucune place après les passages déjà engagés.")
    # Libérer les rangs en ordre décroissant pour respecter UNIQUE à chaque écriture.
    for rank in range(gap - 1, target - 1, -1):
        item = occupied[rank]
        item.order_number += 1
        item.save(update_fields=["order_number"])
    urgent = Appointment.objects.create(
        doctor_day=day, order_number=target, patient_name=patient_name,
        priority=True, booked_via="staff",
    )
    return {"appointment_id": f"apt-{urgent.pk:04d}", "order_number": target,
            "shifted": gap - target}


def advance(day, items):
    if day.day_date != timezone.localdate():
        conflict("L'appel est réservé à la journée en cours.")
    current = next((item for item in items if item.started_at and item.status == "confirmed"), None)
    waiting = next((item for item in items if not item.started_at and item.status == "confirmed"), None)
    now = timezone.now()
    if current:
        current.status = "completed"
        current.finished_at = now
        current.save(update_fields=["status", "finished_at"])
    if waiting:
        waiting.started_at = now
        waiting.frozen_delay = day.delay_minutes
        waiting.save(update_fields=["started_at", "frozen_delay"])
    elif current:
        day.closed = True
        day.save(update_fields=["closed"])
    else:
        conflict("Aucune consultation à appeler.")
    return {"completed_id": f"apt-{current.pk:04d}" if current else None,
            "current_id": f"apt-{waiting.pk:04d}" if waiting else None,
            "closed": day.closed}


@transaction.atomic
def operate(day_id, action, request_id, minutes=0, patient_name=""):
    day = locked_day(day_id)
    event = ScheduleEvent.objects.filter(request_id=request_id).first()
    if event:
        if (event.doctor_day_id, event.action, event.minutes) != (day_id, action, minutes):
            conflict("Identifiant déjà utilisé pour une autre opération.")
        if action == "emergency" and not day.appointments.filter(
            pk=int(event.result["appointment_id"][4:]), patient_name=patient_name
        ).exists():
            conflict("Identifiant déjà utilisé pour une autre admission.")
        return event.result
    if day.closed or day.day_date < timezone.localdate():
        conflict("Journée terminée.")
    items = entries(day)
    if action == "delay":
        result = delay(day, items, minutes)
    elif action == "emergency":
        result = emergency(day, items, patient_name)
    elif action == "next":
        result = advance(day, items)
    else:
        raise ValueError("Opération inconnue")
    try:
        ScheduleEvent.objects.create(doctor_day=day, action=action, minutes=minutes,
                                     request_id=request_id, result=result)
    except IntegrityError:
        conflict("Identifiant déjà utilisé par une autre journée.")
    return result
