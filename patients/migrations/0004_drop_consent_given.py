from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("patients", "0003_backfill_consent"),
    ]

    operations = [
        migrations.RemoveField(
            model_name="patient",
            name="consent_given",
        ),
    ]
