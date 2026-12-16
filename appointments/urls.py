from django.urls import path

from .views import AppointmentDetailView, AppointmentRequestView, AvailabilityView


urlpatterns = [
    path("apt-<int:pk>", AppointmentDetailView.as_view(), name="appointment-detail"),
    path("requests", AppointmentRequestView.as_view(), name="appointment-requests"),
    path("availability", AvailabilityView.as_view(), name="appointment-availability"),
]
