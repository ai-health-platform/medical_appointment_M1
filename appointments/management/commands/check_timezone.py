from django.core.management.base import BaseCommand
from django.utils import timezone


class Command(BaseCommand):
    help = "Affiche le fuseau du planning avec le décalage UTC actuel."

    def handle(self, *args, **options):
        zone = timezone.get_default_timezone()
        self.stdout.write(f"{zone} {timezone.localtime(timezone=zone).isoformat()}")
