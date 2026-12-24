from django.core.management.base import BaseCommand, CommandError
from django.contrib.auth import get_user_model
from accounts.mfa import provision
from audit.models import AuditLog

class Command(BaseCommand):
    help = "Enroll or rotate an administrator authenticator secret from a trusted terminal."
    def add_arguments(self, parser):
        parser.add_argument("username")
        parser.add_argument("--rotate", action="store_true")
    def handle(self, *args, **options):
        user = get_user_model().objects.filter(username=options["username"], is_active=True).first()
        if not user or not (user.is_superuser or user.is_staff):
            raise CommandError("Active administrator not found.")
        if hasattr(user, "administrator_mfa") and not options["rotate"]:
            raise CommandError("Already enrolled. Use --rotate only after verifying identity.")
        secret = provision(user)
        AuditLog.objects.create(actor=user, action=AuditLog.Action.UPDATE, description="Administrator authenticator enrolled/rotated by trusted operator")
        self.stdout.write("Confidential: enter this setup key into an authenticator (time-based, six digits, 30 seconds). Do not log or share publicly.")
        self.stdout.write(secret)
