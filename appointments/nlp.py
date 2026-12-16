"""Petites règles déterministes pour extraire les paramètres d'une demande."""

from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime, time, timedelta


MONTHS = {
    "janvier": 1, "january": 1, "fevrier": 2, "february": 2,
    "mars": 3, "march": 3, "avril": 4, "april": 4,
    "mai": 5, "may": 5, "juin": 6, "june": 6,
    "juillet": 7, "july": 7, "aout": 8, "august": 8,
    "septembre": 9, "september": 9, "octobre": 10, "october": 10,
    "novembre": 11, "november": 11, "decembre": 12, "december": 12,
}
WEEKDAYS = {
    "lundi": 0, "monday": 0, "mardi": 1, "tuesday": 1,
    "mercredi": 2, "wednesday": 2, "jeudi": 3, "thursday": 3,
    "vendredi": 4, "friday": 4, "samedi": 5, "saturday": 5,
    "dimanche": 6, "sunday": 6,
}


def _fold(value: str) -> str:
    value = unicodedata.normalize("NFKD", value.casefold())
    return "".join(char for char in value if not unicodedata.combining(char))


def parse_date(text: str, today: date | None = None) -> date | None:
    if not text:
        return None
    today = today or date.today()
    normalized = _fold(text)
    if re.search(r"\b(apres[- ]demain|day after tomorrow)\b", normalized):
        return today + timedelta(days=2)
    if re.search(r"\b(demain|tomorrow)\b", normalized):
        return today + timedelta(days=1)

    if re.search(r"\b(aujourd['’]hui|today)\b", normalized):
        return today

    iso = re.search(r"\b(20\d{2})-(\d{1,2})-(\d{1,2})\b", normalized)
    if iso:
        try:
            return date(int(iso[1]), int(iso[2]), int(iso[3]))
        except ValueError:
            return None

    numeric = re.search(r"\b(\d{1,2})[/.](\d{1,2})(?:[/.](\d{2,4}))?\b", normalized)
    if numeric:
        day, month = int(numeric[1]), int(numeric[2])
        year = int(numeric[3]) if numeric[3] else today.year
        if year < 100:
            year += 2000
        try:
            result = date(year, month, day)
        except ValueError:
            return None
        if not numeric[3] and result < today:
            try:
                result = result.replace(year=result.year + 1)
            except ValueError:
                return None
        return result

    month_pattern = "|".join(sorted(MONTHS, key=len, reverse=True))
    named = re.search(rf"\b(\d{{1,2}})\s+({month_pattern})(?:\s+(20\d{{2}}))?\b", normalized)
    if named:
        day, month = int(named[1]), MONTHS[named[2]]
        year = int(named[3]) if named[3] else today.year
        try:
            result = date(year, month, day)
        except ValueError:
            return None
        if not named[3] and result < today:
            try:
                result = result.replace(year=result.year + 1)
            except ValueError:
                return None
        return result

    for word, weekday in WEEKDAYS.items():
        if re.search(rf"\b{re.escape(word)}\b", normalized):
            delta = (weekday - today.weekday()) % 7
            return today + timedelta(days=delta or 7)
    return None


def parse_time(text: str) -> time | None:
    if not text:
        return None
    match = re.search(r"\b([01]?\d|2[0-3])\s*(?:h|:)\s*([0-5]?\d)?\b", text, re.IGNORECASE)
    if not match:
        return None
    return time(int(match[1]), int(match[2] or 0))


def parse_period(text: str) -> str | None:
    normalized = _fold(text or "")
    if re.search(r"\b(matin|matinee|morning)\b", normalized):
        return "morning"
    if re.search(r"\b(apres[- ]midi|afternoon)\b", normalized):
        return "afternoon"
    if re.search(r"\b(soir|soiree|evening)\b", normalized):
        return "evening"
    return None


def parse_contact(text: str) -> str | None:
    if not text:
        return None
    email = re.search(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", text, re.IGNORECASE)
    if email:
        return email.group(0)
    text = re.sub(r"\b(?:20\d{2}-\d{1,2}-\d{1,2}|\d{1,2}[./-]\d{1,2}[./-]\d{2,4})\b", " ", text)
    phone = re.search(r"(?<!\w)(\+?\d[\d\s().-]{7,}\d)(?!\w)", text)
    if phone:
        candidate = phone.group(1).strip()
        digits = re.sub(r"\D", "", candidate)
        if 8 <= len(digits) <= 15:
            return ("+" if candidate.startswith("+") else "") + digits
    return None


def parse_patient_name(text: str) -> str | None:
    if not text:
        return None
    match = re.search(
        r"\b(?:au nom de|pour|patient(?:e)?\s*:)\s*([A-Za-zÀ-ÖØ-öø-ÿ][A-Za-zÀ-ÖØ-öø-ÿ'’ -]{1,80})",
        text,
        re.IGNORECASE,
    )
    if not match:
        return None
    name = re.split(r"[,.;!?\n]", match.group(1), maxsplit=1)[0].strip()
    name = re.split(r"\b(?:demain|tomorrow|le|la|pour|à|a|at)\b", name, maxsplit=1, flags=re.IGNORECASE)[0].strip()
    if re.match(r"^(?:un|une|des|aujourd|apres-demain|today|lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche)\b", _fold(name)):
        return None
    return name or None


def parse_specialty(text: str, known_specialties=()) -> str | None:
    normalized = _fold(text or "")
    for specialty in sorted(known_specialties, key=len, reverse=True):
        if re.search(rf"(?<!\w){re.escape(_fold(specialty))}(?!\w)", normalized):
            return specialty
    aliases = {
        "generaliste": ("generaliste", "medecin general"),
        "cardiologie": ("cardiologie", "cardiologue"),
        "ophtalmologie": ("ophtalmologie", "ophtalmologue", "yeux"),
        "pediatrie": ("pediatrie", "pediatre", "enfant"),
        "radiologie": ("radiologie", "radiologue"),
        "irm": ("irm", "imagerie par resonance"),
        "scannerie": ("scannerie", "scanner", "tomodensitometrie"),
        "dermatologie": ("dermatologie", "dermatologue"),
    }
    for label, words in aliases.items():
        if any(re.search(rf"\b{re.escape(word)}\b", normalized) for word in words):
            for specialty in known_specialties:
                if _fold(specialty) == label:
                    return specialty
            return label
    return None


def parse_doctor(text: str, known_doctors=()) -> str | None:
    normalized = _fold(text or "")
    for doctor in sorted(known_doctors, key=len, reverse=True):
        if re.search(rf"(?<!\w){re.escape(_fold(doctor))}(?!\w)", normalized):
            return doctor
    return None
