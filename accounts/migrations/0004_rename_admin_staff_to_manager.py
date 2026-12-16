from django.db import migrations


def rename_admin_to_manager(apps, schema_editor):
    """Update existing staff with role='admin' to role='manager'."""
    Staff = apps.get_model("accounts", "Staff")
    updated = Staff.objects.filter(role="admin").update(role="manager")
    if updated:
        print(f"  Updated {updated} staff from 'admin' to 'manager'")


def reverse_rename(apps, schema_editor):
    """Reverse: manager -> admin."""
    Staff = apps.get_model("accounts", "Staff")
    Staff.objects.filter(role="manager").update(role="admin")


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0003_rename_admin_role_to_manager"),
    ]

    operations = [
        migrations.RunPython(rename_admin_to_manager, reverse_rename),
    ]
