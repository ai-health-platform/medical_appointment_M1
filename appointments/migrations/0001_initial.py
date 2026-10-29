# Initial schema for the ordinal appointment schedule.
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="Specialty",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=100, unique=True)),
            ],
            options={"ordering": ("name",), "verbose_name_plural": "specialties"},
        ),
        migrations.CreateModel(
            name="Doctor",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=150, unique=True)),
                (
                    "specialty",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="doctors",
                        to="appointments.specialty",
                    ),
                ),
            ],
            options={"ordering": ("name",)},
        ),
        migrations.CreateModel(
            name="DoctorDay",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("day_date", models.DateField()),
                ("start_time", models.TimeField()),
                ("slot_duration_minutes", models.PositiveSmallIntegerField(default=30)),
                ("capacity", models.PositiveSmallIntegerField()),
                (
                    "doctor",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="consultation_days",
                        to="appointments.doctor",
                    ),
                ),
            ],
            options={"ordering": ("day_date", "start_time", "doctor__name")},
        ),
        migrations.CreateModel(
            name="Appointment",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("order_number", models.PositiveSmallIntegerField()),
                ("patient_name", models.CharField(max_length=150)),
                ("contact", models.CharField(blank=True, max_length=254)),
                ("reason", models.CharField(blank=True, max_length=500)),
                ("booked_via", models.CharField(blank=True, max_length=40)),
                (
                    "status",
                    models.CharField(
                        choices=[("confirmed", "Confirmed"), ("cancelled", "Cancelled"), ("completed", "Completed")],
                        default="confirmed",
                        max_length=12,
                    ),
                ),
                ("request_id", models.CharField(blank=True, max_length=100, null=True, unique=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "doctor_day",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="appointments",
                        to="appointments.doctorday",
                    ),
                ),
            ],
            options={"ordering": ("doctor_day__day_date", "doctor_day__doctor__name", "order_number")},
        ),
        migrations.AddConstraint(
            model_name="doctorday",
            constraint=models.UniqueConstraint(fields=("doctor", "day_date"), name="uniq_doctor_consultation_day"),
        ),
        migrations.AddConstraint(
            model_name="doctorday",
            constraint=models.CheckConstraint(condition=models.Q(("slot_duration_minutes__gt", 0)), name="doctor_day_duration_positive"),
        ),
        migrations.AddConstraint(
            model_name="doctorday",
            constraint=models.CheckConstraint(condition=models.Q(("capacity__gt", 0)), name="doctor_day_capacity_positive"),
        ),
        migrations.AddConstraint(
            model_name="appointment",
            constraint=models.UniqueConstraint(fields=("doctor_day", "order_number"), name="uniq_appointment_order_per_doctor_day"),
        ),
        migrations.AddConstraint(
            model_name="appointment",
            constraint=models.CheckConstraint(condition=models.Q(("order_number__gt", 0)), name="appointment_order_positive"),
        ),
        migrations.AddConstraint(
            model_name="appointment",
            constraint=models.CheckConstraint(condition=models.Q(("status__in", ("confirmed", "cancelled", "completed"))), name="appointment_status_valid"),
        ),
        migrations.AddIndex(
            model_name="appointment",
            index=models.Index(fields=["status", "doctor_day"], name="apt_status_day_idx"),
        ),
    ]
