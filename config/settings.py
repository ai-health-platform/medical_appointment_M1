"""Configuration minimale du service et de ses bases de données."""

import os
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent

# Charge le .env local s'il existe sans écraser les variables déjà injectées
# par le shell ou par Docker Compose.
env_file = BASE_DIR / ".env"
if env_file.is_file():
    for line in env_file.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("\"'").strip())

DEBUG = os.getenv("DJANGO_DEBUG", "0") == "1"
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY")
if not SECRET_KEY:
    if not DEBUG:
        raise RuntimeError("DJANGO_SECRET_KEY doit être défini hors mode DEBUG.")
    SECRET_KEY = "local-development-only-do-not-use-in-production"

ALLOWED_HOSTS = [
    host.strip()
    for host in os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
    if host.strip()
]

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "rest_framework",
    "appointments.apps.AppointmentsConfig",
]

MIDDLEWARE = [
    "core.middleware.RequestIdMiddleware",
    "core.middleware.InternalTokenMiddleware",
]
ROOT_URLCONF = "config.urls"
TEMPLATES = []
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"
INTERNAL_TOKEN = os.getenv("INTERNAL_TOKEN", "")
DEFAULT_SPECIALTY = os.getenv("DEFAULT_SPECIALTY", "Généraliste")
MIN_LEAD_MINUTES = int(os.getenv("MIN_LEAD_MINUTES", "0"))
MAX_AVAILABILITY_DAYS = int(os.getenv("MAX_AVAILABILITY_DAYS", "31"))
REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
    "EXCEPTION_HANDLER": "core.errors.api_exception_handler",
}

POSTGRES_HOST = os.getenv("POSTGRES_HOST", "").strip()
if not POSTGRES_HOST:
    raise RuntimeError("POSTGRES_HOST est requis pour la base PostgreSQL de M1.")

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.getenv("POSTGRES_DB", "m1"),
        "USER": os.getenv("POSTGRES_USER", "m1"),
        "PASSWORD": os.getenv("POSTGRES_PASSWORD", ""),
        "HOST": POSTGRES_HOST,
        "PORT": os.getenv("POSTGRES_PORT", "5432"),
        "CONN_MAX_AGE": 60,
        "CONN_HEALTH_CHECKS": True,
        "OPTIONS": {
            "connect_timeout": int(os.getenv("DB_CONNECT_TIMEOUT", "3")),
            "options": "-c statement_timeout=%d" % int(os.getenv("DB_STATEMENT_TIMEOUT_MS", "5000")),
        },
    }
}

LANGUAGE_CODE = "fr-fr"
TIME_ZONE = os.getenv("TIME_ZONE", "Africa/Casablanca")
USE_I18N = True
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
STAFF_TOKEN = os.getenv("STAFF_TOKEN", "")

if SECRET_KEY == "change-me" or INTERNAL_TOKEN == "change-me":
    raise RuntimeError("Remplacer les secrets d'exemple dans .env.")
if STAFF_TOKEN and STAFF_TOKEN in (INTERNAL_TOKEN, "change-me"):
    raise RuntimeError("Le jeton du personnel doit être distinct et privé.")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {
        "stdout": {"class": "logging.StreamHandler", "stream": "ext://sys.stdout"},
        "discard": {"class": "logging.NullHandler"},
    },
    "loggers": {
        "m1.http": {"handlers": ["stdout"], "level": os.getenv("LOG_LEVEL", "INFO"), "propagate": False},
        "django.request": {"handlers": ["discard"], "propagate": False},
        "django.server": {"handlers": ["discard"], "propagate": False},
    },
}
if MAX_AVAILABILITY_DAYS < 1:
    raise RuntimeError("MAX_AVAILABILITY_DAYS doit être positif.")
