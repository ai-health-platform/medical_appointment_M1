from pathlib import Path
from tempfile import TemporaryDirectory

from django.core.management import call_command
from django.core.management.base import BaseCommand



class Command(BaseCommand):
    help = "Initialise une démonstration sur des journées inédites."

    def add_arguments(self, parser):
        parser.add_argument("--include-today", action="store_true")
        parser.add_argument("--days", type=int, default=14)

    def handle(self, *args, **options):
        with TemporaryDirectory() as folder:
            path = str(Path(folder) / "demo.xlsx")
            call_command("make_sample_excel", path, days=options["days"], include_today=options["include_today"])
            call_command("import_schedule", path)
