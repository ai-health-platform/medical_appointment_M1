from django.db import migrations


CREATE_VIEW = """
CREATE OR REPLACE VIEW appointment_schedule AS
SELECT
    a.id AS appointment_id,
    d.doctor_id,
    d.day_date,
    a.order_number,
    a.patient_name,
    a.status,
    d.start_time
      + ((a.order_number - 1) * d.slot_duration_minutes) * INTERVAL '1 minute'
      AS estimated_time
FROM appointments_appointment AS a
JOIN appointments_doctorday AS d ON d.id = a.doctor_day_id;
"""

DROP_VIEW = "DROP VIEW IF EXISTS appointment_schedule;"


class Migration(migrations.Migration):
    dependencies = [("appointments", "0002_appointment_source_key")]

    operations = [migrations.RunSQL(CREATE_VIEW, reverse_sql=DROP_VIEW)]
