from django.db import migrations


def backfill_consent(apps, schema_editor):
    """
    Backfill consent_status from the old consent_given boolean.
    At this point, consent_given still exists on the table (it's dropped in 0004).
    """
    Patient = apps.get_model("patients", "Patient")

    # Given -> status=given, reason cleared, keep consent_date if any
    Patient.objects.filter(consent_given=True).update(
        consent_status="given",
        consent_cannot_reason="",
    )
    # Not given -> status=pending, reason='other'
    Patient.objects.filter(consent_given=False).update(
        consent_status="pending",
        consent_cannot_reason="other",
    )


def reverse_backfill(apps, schema_editor):
    Patient = apps.get_model("patients", "Patient")
    Patient.objects.filter(consent_status="given").update(consent_given=True)
    Patient.objects.exclude(consent_status="given").update(consent_given=False)


class Migration(migrations.Migration):
    dependencies = [
        ("patients", "0002_consent_status_upgrade"),
    ]

    operations = [
        migrations.RunPython(backfill_consent, reverse_backfill),
    ]
