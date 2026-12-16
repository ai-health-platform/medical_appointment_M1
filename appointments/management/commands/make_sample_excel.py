from django.core.management.base import BaseCommand, CommandError

from appointments.sample import make_sample


class Command(BaseCommand):
    help = "Génère un planning fictif futur sans écraser un fichier existant."

    def add_arguments(self, parser):
        parser.add_argument("file")
        parser.add_argument("--include-today", action="store_true")
        parser.add_argument("--days", type=int, default=14)

    def handle(self, *args, **options):
        if not 1 <= options["days"] <= 366:
            raise CommandError("Choisir entre 1 et 366 jours.")
        try:
            with open(options["file"], "xb") as output:
                make_sample(output, options["days"], include_today=options["include_today"])
        except (OSError, ValueError) as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write("Planning fictif généré.")
