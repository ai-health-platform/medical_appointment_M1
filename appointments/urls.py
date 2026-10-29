from django.urls import path

from .views import AppointmentRequestView, AvailabilityView


urlpatterns = [
    path("requests", AppointmentRequestView.as_view(), name="appointment-requests"),
    path("availability", AvailabilityView.as_view(), name="appointment-availability"),
]
