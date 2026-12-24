from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("accounts", "0006_alter_staff_role")]
    operations = [
        migrations.AddField(
            model_name="staff", name="approval_pending",
            field=models.BooleanField(default=False, db_index=True,
                help_text="Owner-submitted personnel must be approved by a platform administrator."),
        ),
    ]
