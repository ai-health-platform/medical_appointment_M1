"""Validation et import rejouable du planning Excel."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time
from pathlib import Path

from django.db import IntegrityError, transaction
from django.db.models import Q
from openpyxl import load_workbook

from .models import Appointment, Doctor, DoctorDay, Specialty


REQUIRED_COLUMNS = (
    "Date",
    "Day",
    "Time Slot",
    "Specialty",
    "Doctor Name",
    "Patient Name",
    "Patient ID",
    "Booked By",
    "Status",
)
SOURCE_KEY_PREFIX = "doctor_schedule:"
SLOT_PATTERN = re.compile(
    r"^(?P<start>(?:[01]\d|2[0-3]):[0-5]\d)-(?P<end>(?:[01]\d|2[0-3]):[0-5]\d)$"
)
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


class ImportScheduleError(ValueError):
    """Fichier invalide ou import incompatible avec des réservations existantes."""


@dataclass(frozen=True)
class SourceRow:
    line_number: int
    day_key: tuple[str, date]
    doctor_name: str
    specialty_name: str
    start_time: time
    end_time: time
    status: str
    patient_name: str
    booked_via: str


@dataclass(frozen=True)
class ImportSummary:
    rows_read: int
    doctor_days: int
    appointments_created: int
    available_slots: int


def _text(value, column: str, line_number: int, *, required: bool = True) -> str:
    if value is None:
        value = ""
    result = unicodedata.normalize("NFC", " ".join(str(value).split()))
    if required and not result:
        raise ImportScheduleError(f"Ligne {line_number} : la colonne {column} est obligatoire.")
    return result


def _date(value, line_number: int) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        raw = value.strip()
        for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
            try:
                return datetime.strptime(raw, fmt).date()
            except ValueError:
                continue
    raise ImportScheduleError(f"Ligne {line_number} : date invalide.")


def _parse_slot(value, line_number: int) -> tuple[time, time]:
    raw = _text(value, "Time Slot", line_number)
    match = SLOT_PATTERN.fullmatch(raw)
    if not match:
        raise ImportScheduleError(
            f"Ligne {line_number} : format Time Slot invalide (attendu HH:MM-HH:MM)."
        )
    start = time.fromisoformat(match.group("start"))
    end = time.fromisoformat(match.group("end"))
    start_minutes = start.hour * 60 + start.minute
    end_minutes = end.hour * 60 + end.minute
    if end_minutes - start_minutes != 30:
        raise ImportScheduleError(f"Ligne {line_number} : le créneau doit durer 30 minutes.")
    return start, end


def _booked_via(value) -> str:
    """Ne conserve que le canal précédant un éventuel numéro/identifiant."""
    raw = _text(value, "Booked By", 0, required=False)
    if not raw:
        return ""
    channel = raw.split(":", 1)[0].strip().lower()
    if not channel or any(char.isdigit() for char in channel):
        return "other"
    return channel[:40]


def _source_key(row: SourceRow) -> str:
    # Le hash donne une clé de rejeu sans stocker l'heure du créneau d'origine.
    raw = "|".join(
        (
            row.doctor_name.casefold(),
            row.day_key[1].isoformat(),
            row.start_time.strftime("%H:%M"),
        )
    )
    return SOURCE_KEY_PREFIX + hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _read_and_validate(path: str | Path) -> tuple[list[SourceRow], dict[tuple[str, date], list[SourceRow]]]:
    file_path = Path(path)
    if not file_path.is_file():
        raise ImportScheduleError("Fichier Excel introuvable.")

    try:
        workbook = load_workbook(file_path, read_only=True, data_only=True)
    except Exception as exc:
        raise ImportScheduleError("Le fichier Excel ne peut pas être ouvert.") from exc

    try:
        worksheet = workbook.active
        iterator = worksheet.iter_rows(values_only=True)
        header_row = next(iterator, None)
        if not header_row:
            raise ImportScheduleError("Le fichier Excel est vide.")
        headers = [_text(value, "en-tête", 1) for value in header_row]
        if len(headers) != len(set(headers)):
            raise ImportScheduleError("La ligne 1 contient des en-têtes en double.")
        missing = [column for column in REQUIRED_COLUMNS if column not in headers]
        if missing:
            raise ImportScheduleError("Colonnes obligatoires absentes : " + ", ".join(missing))
        positions = {name: headers.index(name) for name in REQUIRED_COLUMNS}

        records: list[SourceRow] = []
        groups: dict[tuple[str, date], list[SourceRow]] = defaultdict(list)
        specialty_by_doctor: dict[str, str] = {}
        slot_keys: set[tuple[str, date, time]] = set()

        for line_number, values in enumerate(iterator, start=2):
            if not any(value is not None and str(value).strip() for value in values):
                continue

            def cell(column: str):
                index = positions[column]
                return values[index] if index < len(values) else None

            day_date = _date(cell("Date"), line_number)
            day_name = _text(cell("Day"), "Day", line_number).casefold()
            if day_name != WEEKDAYS[day_date.weekday()]:
                raise ImportScheduleError(f"Ligne {line_number} : Day ne correspond pas à Date.")

            doctor_name = _text(cell("Doctor Name"), "Doctor Name", line_number)
            specialty_name = _text(cell("Specialty"), "Specialty", line_number)
            doctor_key = doctor_name.casefold()
            specialty_key = specialty_name.casefold()
            prior_specialty = specialty_by_doctor.setdefault(doctor_key, specialty_key)
            if prior_specialty != specialty_key:
                raise ImportScheduleError(
                    f"Ligne {line_number} : spécialité incohérente pour ce médecin."
                )

            start_time, end_time = _parse_slot(cell("Time Slot"), line_number)
            key = (doctor_key, day_date, start_time)
            if key in slot_keys:
                raise ImportScheduleError(
                    f"Ligne {line_number} : créneau en double pour ce médecin et cette date."
                )
            slot_keys.add(key)

            status = _text(cell("Status"), "Status", line_number).casefold()
            if status not in {"booked", "available"}:
                raise ImportScheduleError(f"Ligne {line_number} : Status invalide.")
            patient_name = _text(
                cell("Patient Name"), "Patient Name", line_number, required=status == "booked"
            )
            booked_via = _booked_via(cell("Booked By"))
            # Patient ID est volontairement lu comme colonne requise du format,
            # mais n'est ni validé ni conservé en base.
            _ = cell("Patient ID")

            row = SourceRow(
                line_number=line_number,
                day_key=(doctor_key, day_date),
                doctor_name=doctor_name,
                specialty_name=specialty_name,
                start_time=start_time,
                end_time=end_time,
                status=status,
                patient_name=patient_name,
                booked_via=booked_via,
            )
            records.append(row)
            groups[row.day_key].append(row)

        if not records:
            raise ImportScheduleError("Le fichier ne contient aucune ligne de planning.")

        for key, group in groups.items():
            ordered = sorted(group, key=lambda row: row.start_time)
            for previous, current in zip(ordered, ordered[1:]):
                if current.start_time < previous.end_time:
                    raise ImportScheduleError(
                        f"Ligne {current.line_number} : chevauchement de créneaux pour un médecin."
                    )

        return records, groups
    finally:
        workbook.close()


def import_schedule(path: str | Path) -> ImportSummary:
    """Valide tout le fichier puis remplace ses rendez-vous importés en transaction."""
    _, groups = _read_and_validate(path)
    ordered_groups = {
        key: sorted(rows, key=lambda row: row.start_time)
        for key, rows in groups.items()
    }
    booked_counts = {
        key: sum(row.status == "booked" for row in rows)
        for key, rows in ordered_groups.items()
    }

    try:
        with transaction.atomic():
            incoming_days: dict[tuple[str, date], DoctorDay] = {}
            doctors: dict[str, Doctor] = {}
            specialties: dict[str, Specialty] = {}

            for rows in ordered_groups.values():
                first = rows[0]
                specialty_key = first.specialty_name.casefold()
                if specialty_key not in specialties:
                    specialty, _ = Specialty.objects.get_or_create(name=first.specialty_name)
                    specialties[specialty_key] = specialty
                doctor_key = first.doctor_name.casefold()
                if doctor_key not in doctors:
                    doctor, _ = Doctor.objects.get_or_create(
                        name=first.doctor_name,
                        defaults={"specialty": specialties[specialty_key]},
                    )
                    if doctor.specialty_id != specialties[specialty_key].id:
                        doctor.specialty = specialties[specialty_key]
                        doctor.save(update_fields=("specialty",))
                    doctors[doctor_key] = doctor

                day_date = first.day_key[1]
                start_time = min(row.start_time for row in rows)
                capacity = len({row.start_time for row in rows})
                doctor_day, _ = DoctorDay.objects.get_or_create(
                    doctor=doctors[doctor_key],
                    day_date=day_date,
                    defaults={
                        "start_time": start_time,
                        "slot_duration_minutes": 30,
                        "capacity": capacity,
                    },
                )
                if (
                    doctor_day.start_time != start_time
                    or doctor_day.slot_duration_minutes != 30
                    or doctor_day.capacity != capacity
                ):
                    doctor_day.start_time = start_time
                    doctor_day.slot_duration_minutes = 30
                    doctor_day.capacity = capacity
                    doctor_day.save(
                        update_fields=("start_time", "slot_duration_minutes", "capacity")
                    )
                incoming_days[first.day_key] = doctor_day

            # Ne pas écraser les réservations créées par l'API (request_id non
            # NULL) ni d'autres rendez-vous manuels sans source_key.
            for key, doctor_day in incoming_days.items():
                incoming_count = booked_counts[key]
                conflict = Appointment.objects.filter(
                    doctor_day=doctor_day,
                    order_number__lte=incoming_count,
                ).filter(Q(request_id__isnull=False) | Q(source_key__isnull=True))
                if conflict.exists():
                    raise ImportScheduleError(
                        "L'import entrerait en conflit avec un rendez-vous existant. "
                        "Aucune donnée n'a été modifiée."
                    )

            Appointment.objects.filter(source_key__startswith=SOURCE_KEY_PREFIX).delete()

            appointment_rows = []
            available_count = 0
            for key, rows in ordered_groups.items():
                order_number = 0
                doctor_day = incoming_days[key]
                for row in rows:
                    if row.status == "available":
                        available_count += 1
                        continue
                    order_number += 1
                    if order_number > doctor_day.capacity:
                        raise ImportScheduleError(
                            f"Ligne {row.line_number} : réservations supérieures à la capacité."
                        )
                    appointment_rows.append(
                        Appointment(
                            doctor_day=doctor_day,
                            order_number=order_number,
                            patient_name=row.patient_name,
                            booked_via=row.booked_via,
                            status=Appointment.Status.CONFIRMED,
                            source_key=_source_key(row),
                        )
                    )

            Appointment.objects.bulk_create(appointment_rows, batch_size=500)
    except IntegrityError as exc:
        raise ImportScheduleError(
            "Conflit d'unicité dans les données en base ; l'import a été annulé."
        ) from exc

    return ImportSummary(
        rows_read=sum(len(rows) for rows in ordered_groups.values()),
        doctor_days=len(ordered_groups),
        appointments_created=sum(booked_counts.values()),
        available_slots=sum(
            sum(row.status == "available" for row in rows)
            for rows in ordered_groups.values()
        ),
    )
