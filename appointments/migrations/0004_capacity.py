from django.db import migrations


SQL = """
CREATE FUNCTION m1_check_rank() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE max_rank integer;
BEGIN
    SELECT capacity INTO max_rank FROM appointments_doctorday
    WHERE id = NEW.doctor_day_id FOR UPDATE;
    IF max_rank IS NULL OR NEW.order_number > max_rank THEN
        RAISE EXCEPTION 'Rang hors capacité' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER m1_rank_guard BEFORE INSERT OR UPDATE OF doctor_day_id, order_number
ON appointments_appointment FOR EACH ROW EXECUTE FUNCTION m1_check_rank();

CREATE FUNCTION m1_check_capacity() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF EXISTS (SELECT 1 FROM appointments_appointment
               WHERE doctor_day_id = NEW.id AND order_number > NEW.capacity) THEN
        RAISE EXCEPTION 'Capacité inférieure à un rang existant' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER m1_capacity_guard BEFORE UPDATE OF capacity ON appointments_doctorday
FOR EACH ROW EXECUTE FUNCTION m1_check_capacity();

CREATE VIEW doctor_day_availability AS
SELECT d.id AS doctor_day_id, d.doctor_id, d.day_date, d.capacity,
       count(a.id) AS occupied, d.capacity - count(a.id) AS remaining
FROM appointments_doctorday d LEFT JOIN appointments_appointment a
ON a.doctor_day_id = d.id AND a.status IN ('confirmed', 'completed')
GROUP BY d.id;
"""

REVERSE = """
DROP VIEW doctor_day_availability;
DROP TRIGGER m1_capacity_guard ON appointments_doctorday;
DROP TRIGGER m1_rank_guard ON appointments_appointment;
DROP FUNCTION m1_check_capacity();
DROP FUNCTION m1_check_rank();
"""


class Migration(migrations.Migration):
    dependencies = [("appointments", "0003_appointment_schedule_view")]
    operations = [migrations.RunSQL(SQL, reverse_sql=REVERSE)]
