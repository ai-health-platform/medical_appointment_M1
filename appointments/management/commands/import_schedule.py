"""Import the doctor schedule workbook into the ordinal appointment schema."""

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from appointments.importer import ImportScheduleError, import_schedule


class Command(BaseCommand):
    help = "Valide puis importe un classeur Excel de planning médical."

    def add_arguments(self, parser):
        parser.add_argument("file", help="Chemin du fichier .xlsx")

    def handle(self, *args, **options):
        call_command("check_timezone")
        try:
            summary = import_schedule(options["file"])
        except ImportScheduleError as exc:
            raise CommandError(str(exc)) from exc

        self.stdout.write(
            self.style.SUCCESS(
                "Import terminé : "
                f"{summary.rows_read} lignes, "
                f"{summary.doctor_days} journées médecin, "
                f"{summary.appointments_created} rendez-vous, "
                f"{summary.available_slots} créneaux libres source."
            )
        )
