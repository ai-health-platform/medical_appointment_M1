from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from django.core.management import call_command, CommandError
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.utils import timezone
from openpyxl import Workbook

from appointments.importer import ImportScheduleError, import_schedule
from appointments.queue import operate
from appointments.models import Appointment, Doctor, DoctorDay, Specialty


HEADERS = [
    "Date", "Day", "Time Slot", "Specialty", "Doctor Name", "Patient Name",
    "Patient ID", "Booked By", "Status",
]


class ScheduleImportTests(TestCase):
    def write_workbook(self, rows, headers=HEADERS):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        path = Path(temporary.name) / "schedule.xlsx"
        workbook = Workbook()
        worksheet = workbook.active
        if headers is not None:
            worksheet.append(headers)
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

    def test_partial_replay_keeps_other_days_and_identifiers(self):
        rows = self.sample_rows()
        later = self.sample_rows(rows[0][0] + timedelta(days=1))
        import_schedule(self.write_workbook(rows + later))
        ids = list(Appointment.objects.values_list("id", flat=True))
        import_schedule(self.write_workbook(rows))
        self.assertEqual(list(Appointment.objects.values_list("id", flat=True)), ids)
        self.assertFalse(Appointment.objects.filter(patient_name="Amine Test").exists())

    def test_sort_and_compact_with_unknown_channel(self):
        rows = self.sample_rows()
        later = rows[0].copy()
        later[2], later[7] = "10:00-10:30", "somebody@example.org"
        import_schedule(self.write_workbook([later, *rows]))
        self.assertEqual(list(Appointment.objects.values_list("order_number", "booked_via")),
                         [(1, "whatsapp"), (2, "other")])
        self.assertEqual(DoctorDay.objects.get().capacity, 3)

    def test_reduction_and_collision_preserve_api_booking(self):
        rows = self.sample_rows()
        import_schedule(self.write_workbook(rows))
        day = DoctorDay.objects.get()
        api = Appointment.objects.create(doctor_day=day, order_number=2,
                                         patient_name="Test", request_id="req-2")
        rows[1][5], rows[1][-1] = "Test", "Booked"
        for changed in (rows[:1], rows):
            with self.assertRaises(ImportScheduleError):
                import_schedule(self.write_workbook(changed))
        day.refresh_from_db()
        self.assertEqual(day.capacity, 2)
        self.assertEqual(Appointment.objects.get(request_id="req-2").pk, api.pk)

    def test_database_enforces_capacity_in_both_directions(self):
        import_schedule(self.write_workbook(self.sample_rows()))
        day = DoctorDay.objects.get()
        with self.assertRaises(IntegrityError), transaction.atomic():
            Appointment.objects.create(doctor_day=day, order_number=3, patient_name="Test")
        Appointment.objects.create(doctor_day=day, order_number=2, patient_name="Test")
        with self.assertRaises(IntegrityError), transaction.atomic():
            DoctorDay.objects.filter(pk=day.pk).update(capacity=1)

    @override_settings(TIME_ZONE="Europe/Paris")
    def test_invalid_dst_and_status_include_row(self):
        rows = self.sample_rows(date(2026, 3, 29))
        rows[0][2] = "02:00-02:30"
        with self.assertRaisesRegex(ImportScheduleError, "Ligne 2"):
            import_schedule(self.write_workbook(rows))
        rows = self.sample_rows()
        rows[1][-1] = "Unknown"
        with self.assertRaisesRegex(ImportScheduleError, "Ligne 3"):
            import_schedule(self.write_workbook(rows))

    def test_demo_replay(self):
        from django.core.management import call_command
        call_command("seed_demo", days=1)
        count = Appointment.objects.count()
        call_command("seed_demo", days=1)
        self.assertEqual(DoctorDay.objects.count(), 12)
        self.assertGreater(count, 0)
        self.assertEqual(Appointment.objects.count(), count)
        self.assertFalse(DoctorDay.objects.filter(day_date__lte=timezone.localdate()).exists())

    def test_unreadable_or_missing_input(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "absent.xlsx"
            with self.assertRaises(CommandError):
                call_command("import_schedule", str(path))
            path.write_bytes(b"bad workbook")
            with self.assertRaises(ImportScheduleError):
                import_schedule(path)

    def test_invalid_headers_and_empty_files(self):
        for headers in (None, HEADERS, HEADERS[:-1], HEADERS + ["Date"]):
            with self.subTest(headers=headers), self.assertRaises(ImportScheduleError):
                import_schedule(self.write_workbook([], headers))

    def test_invalid_source_reports_exact_line_and_rolls_back(self):
        for row, column, value in ((0, 0, "impossible"), (0, 1, "zzz"), (0, 5, None),
                                   (1, 2, "09:15-09:45"), (1, 3, "IRM"), (0, 2, "10:00")):
            data = self.sample_rows()
            data[row][column] = value
            with self.subTest(value=value), self.assertRaisesRegex(
                    ImportScheduleError, f"Ligne {row + 2}"):
                import_schedule(self.write_workbook(data))
            self.assertFalse(DoctorDay.objects.exists())

    def test_capacity_change_and_empty_rows(self):
        rows = self.sample_rows()
        import_schedule(self.write_workbook(rows[:1]))
        import_schedule(self.write_workbook([[], *rows]))
        self.assertEqual(DoctorDay.objects.get().capacity, 2)
        self.assertEqual(Appointment.objects.count(), 1)

    def test_staff_changes_block_reimport(self):
        path = self.write_workbook(self.sample_rows())
        import_schedule(path)
        day = DoctorDay.objects.get()
        operate(day.pk, "delay", "late", minutes=20)
        with self.assertRaises(ImportScheduleError):
            import_schedule(path)
        day.refresh_from_db()
        self.assertEqual(day.start_time.minute, 20)

    def test_specialty_change_rolls_back(self):
        rows = self.sample_rows()
        import_schedule(self.write_workbook(rows))
        for row in rows:
            row[3] = "IRM"
        with self.assertRaises(ImportScheduleError):
            import_schedule(self.write_workbook(rows))
        self.assertFalse(Specialty.objects.filter(name="IRM").exists())

    def test_completed_entries_protected(self):
        rows = self.sample_rows()
        import_schedule(self.write_workbook(rows))
        Appointment.objects.update(status="completed")
        rows[0][-1] = "Available"
        with self.assertRaises(ImportScheduleError):
            import_schedule(self.write_workbook(rows))
        self.assertEqual(Appointment.objects.get().status, "completed")

    def test_sample_command_non_destructive(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.xlsx"
            with self.assertRaises(CommandError):
                call_command("make_sample_excel", str(path), days=-1)
            self.assertFalse(path.exists())
            path.write_bytes(b"original")
            with self.assertRaises(CommandError):
                call_command("make_sample_excel", str(path))
            self.assertEqual(path.read_bytes(), b"original")

    def test_authorized_workbook_when_supplied(self):
        import os
        from django.db import connection
        source = os.environ.get("M1_REFERENCE_XLSX")
        if not source:
            self.skipTest("Classeur de référence absent de cet environnement")
        first = import_schedule(source)
        ids = list(Appointment.objects.order_by("pk").values_list("pk", flat=True))
        self.assertEqual(import_schedule(source), first)
        self.assertEqual((first.rows_read, first.doctor_days, first.appointments_created,
                          first.available_slots), (2160, 180, 681, 1479))
        self.assertEqual(Doctor.objects.count(), 12)
        self.assertEqual(Specialty.objects.count(), 6)
        self.assertEqual(list(Appointment.objects.order_by("pk").values_list("pk", flat=True)), ids)
        self.assertFalse(Appointment.objects.exclude(contact="", patient_name__startswith="Patient fictif ").exists())
        with connection.cursor() as cursor:
            cursor.execute("SELECT sum(remaining) FROM doctor_day_availability")
            self.assertEqual(cursor.fetchone()[0], 1479)
            cursor.execute("SELECT doctor_day_id FROM appointments_appointment "
                           "GROUP BY doctor_day_id HAVING MAX(order_number) <> COUNT(*)")
            self.assertEqual(cursor.fetchall(), [])
