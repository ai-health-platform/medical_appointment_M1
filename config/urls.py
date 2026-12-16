"""Routes de santé et d'API du service M1."""

from django.urls import include, path

from appointments.views import (AppointmentRequestView, AvailabilityView,
                                AppointmentDetailView, DayListView, QueueView, OperationView)
from core.views import HealthView


urlpatterns = [
    path("health", HealthView.as_view(), name="health"),
    path("v1/appointments/", include("appointments.urls")),
    path("v2/appointments/requests", AppointmentRequestView.as_view(ordinal=True)),
    path("v2/appointments/availability", AvailabilityView.as_view()),
    path("v2/appointments/apt-<int:pk>", AppointmentDetailView.as_view()),
    path("v1/doctor-days", DayListView.as_view()),
    path("v1/doctor-days/<int:pk>/queue", QueueView.as_view()),
    *[path(f"v1/doctor-days/<int:pk>/{action}", OperationView.as_view(), {"action": action})
      for action in ("delay", "emergency", "next")],
]
