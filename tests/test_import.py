from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from django.test import TestCase
from openpyxl import Workbook

from appointments.importer import ImportScheduleError, import_schedule
from appointments.models import Appointment, Doctor, DoctorDay, Specialty


HEADERS = [
    "Date", "Day", "Time Slot", "Specialty", "Doctor Name", "Patient Name",
    "Patient ID", "Booked By", "Status",
]


class ScheduleImportTests(TestCase):
    def write_workbook(self, rows):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        path = Path(temporary.name) / "schedule.xlsx"
        workbook = Workbook()
        worksheet = workbook.active
        worksheet.append(HEADERS)
        for row in rows:
            worksheet.append(row)
        workbook.save(path)
        return path

    def sample_rows(self, day=None):
        day = day or date.today() + timedelta(days=10)
        weekday = day.strftime("%A")
        return [
            [day, weekday, "09:00-09:30", "Généraliste", "Dr Import", "Amine Test", "PATIENT-SECRET-1", "whatsapp:+212600000001", "Booked"],
            [day, weekday, "09:30-10:00", "Généraliste", "Dr Import", None, None, None, "Available"],
        ]

    def test_import_is_replayable_and_does_not_store_patient_id_or_phone(self):
        path = self.write_workbook(self.sample_rows())
        first = import_schedule(path)
        second = import_schedule(path)

        self.assertEqual(first.rows_read, 2)
        self.assertEqual(first.doctor_days, 1)
        self.assertEqual(first.appointments_created, 1)
        self.assertEqual(first.available_slots, 1)
        self.assertEqual(second.appointments_created, 1)
        self.assertEqual(Doctor.objects.count(), 1)
        self.assertEqual(Specialty.objects.count(), 1)
        self.assertEqual(DoctorDay.objects.get().capacity, 2)
        self.assertEqual(Appointment.objects.count(), 1)

        appointment = Appointment.objects.get()
        self.assertEqual(appointment.order_number, 1)
        self.assertEqual(appointment.booked_via, "whatsapp")
        self.assertEqual(appointment.contact, "")
        self.assertNotIn("PATIENT-SECRET-1", appointment.source_key)

    def test_invalid_file_is_rejected_before_any_database_write(self):
        rows = self.sample_rows()
        rows.append(rows[0].copy())  # même créneau, donc doublon
        path = self.write_workbook(rows)
        with self.assertRaises(ImportScheduleError):
            import_schedule(path)
        self.assertEqual(Doctor.objects.count(), 0)
        self.assertEqual(DoctorDay.objects.count(), 0)
        self.assertEqual(Appointment.objects.count(), 0)
