"""Planning fictif à partir de demain, sans dépendance au fichier historique."""
from datetime import datetime, time, timedelta

from django.utils import timezone
from openpyxl import Workbook

from .importer import REQUIRED_COLUMNS, WEEKDAYS

SPECIALTIES = ("Généraliste", "Radiologie", "Scannerie", "IRM", "Pédiatrie", "Ophtalmologie")


def make_sample(path, days=14, *, include_today=False):
    if not 1 <= days <= 366:
        raise ValueError("Le nombre de jours doit être compris entre 1 et 366.")
    book = Workbook(write_only=True)
    sheet = book.create_sheet("Sheet1")
    sheet.append(REQUIRED_COLUMNS)
    today = timezone.localdate() - timedelta(days=int(include_today))
    for offset in range(1, days + 1):
        day = today + timedelta(days=offset)
        for index, specialty in enumerate(SPECIALTIES * 2, 1):
            start = datetime.combine(day, time(9))
            for slot in range(12):
                end = start + timedelta(minutes=30)
                booked = slot < (day.toordinal() + index) % 6
                sheet.append([
                    day, WEEKDAYS[day.weekday()].title(), f"{start:%H:%M}-{end:%H:%M}",
                    specialty, f"Dr Demo {index:02d}",
                    f"Patient fictif {slot + 1}" if booked else None, None,
                    "web" if booked else None, "Booked" if booked else "Available",
                ])
                start = end
    book.save(path)
