"""Routes de santé et d'API du service M1."""

from django.urls import include, path

from core.views import HealthView


urlpatterns = [
    path("health", HealthView.as_view(), name="health"),
    path("v1/appointments/", include("appointments.urls")),
]
