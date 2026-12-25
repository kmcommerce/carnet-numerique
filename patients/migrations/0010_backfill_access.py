from django.db import migrations


def backfill(apps, schema_editor):
    Visit = apps.get_model("visits", "Visit")
    Grant = apps.get_model("patients", "PatientAccess")
    for patient, facility in Visit.objects.values_list("patient_id", "facility_id").distinct().iterator():
        Grant.objects.get_or_create(patient_id=patient, facility_id=facility)


class Migration(migrations.Migration):
    dependencies = [("patients", "0009_patient_portal_auth_version_and_more"), ("visits", "0002_visit_client_uuid")]
    operations = [migrations.RunPython(backfill, migrations.RunPython.noop)]
