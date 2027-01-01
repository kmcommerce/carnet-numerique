"""
CSV import helpers for bulk staff creation.

All imported personnel are inactive pending an individual administrator review.
"""
import csv
import io
import secrets

from django.contrib.auth import get_user_model
from accounts.models import Staff, UserProfile
from accounts.policy import ADMIN_ASSIGNABLE_ROLES, PROFESSIONAL_ROLES, enabled_roles
from accounts.reviews import record_review
from django.core.validators import validate_email
from django.core.exceptions import ValidationError
from django.db import transaction
from facilities.models import Facility


REQUIRED_COLUMNS = ["username", "first_name", "last_name", "facility_code", "role"]



def parse_csv(file):
    """Parse an uploaded CSV file. Returns (rows, errors)."""
    errors = []
    rows = []

    try:
        content = file.read().decode("utf-8-sig")
    except Exception as e:
        errors.append(f"Could not read file: {e}")
        return rows, errors

    reader = csv.DictReader(io.StringIO(content))

    if reader.fieldnames is None:
        errors.append("CSV has no header row.")
        return rows, errors

    headers = [h.strip() for h in reader.fieldnames]
    missing = [c for c in REQUIRED_COLUMNS if c not in headers]
    if missing:
        errors.append(f"Missing required columns: {', '.join(missing)}")
        return rows, errors

    for i, raw_row in enumerate(reader, start=2):
        row = {k.strip(): (v or "").strip() for k, v in raw_row.items() if k is not None}
        row["_row_number"] = i
        rows.append(row)

    return rows, errors


def validate_row(row, existing_usernames, facility_map):
    """Validate a single row. Returns list of error strings."""
    errors = []

    if not row.get("username"):
        errors.append("username is required")
    elif row["username"] in existing_usernames:
        errors.append(f"username '{row['username']}' already exists")

    if not row.get("first_name"):
        errors.append("first_name is required")
    if not row.get("last_name"):
        errors.append("last_name is required")

    fac_code = row.get("facility_code", "")
    if not fac_code:
        errors.append("facility_code is required")
    elif fac_code not in facility_map:
        errors.append(f"facility_code '{fac_code}' not found")
    elif not facility_map[fac_code].is_active or not facility_map[fac_code].approved_at:
        errors.append(f"facility_code '{fac_code}' is not active")

    role = row.get("role", "")
    VALID_ROLES = enabled_roles(ADMIN_ASSIGNABLE_ROLES)
    if not role:
        errors.append("role is required")
    elif role not in VALID_ROLES:
        errors.append(f"role '{role}' invalid — must be one of: {', '.join(sorted(VALID_ROLES))}")

    email = row.get("email", "")
    try:
        validate_email(email)
    except ValidationError:
        errors.append("Personal email required for invitation.")
    if email and get_user_model().objects.filter(email__iexact=email).exists():
        errors.append("Email already registered.")

    return errors


def create_staff_from_rows(rows, actor=None):
    """Create pending personnel for validated rows; no admin permissions."""
    User = get_user_model()

    existing_usernames = set(User.objects.values_list("username", flat=True))
    facility_map = {f.code: f for f in Facility.objects.all()}

    created = []
    skipped = []

    for row in rows:
        errors = validate_row(row, existing_usernames, facility_map)

        if errors:
            skipped.append({
                "row_number": row.get("_row_number"),
                "username": row.get("username", ""),
                "errors": errors,
            })
            continue

        facility = facility_map[row["facility_code"]]
        try:
            with transaction.atomic():
                user = User.objects.create_user(
                    username=row["username"], email=row.get("email", ""), password=None,
                    first_name=row["first_name"], last_name=row["last_name"],
                    is_staff=False, is_active=False,
                )
                if facility.is_test_data:
                    UserProfile.objects.create(user=user, test_mode=True)
                staff = Staff.objects.create(
                    user=user, full_name=f"{row['first_name']} {row['last_name']}",
                    facility=facility, role=row["role"], is_test_data=facility.is_test_data,
                    approval_pending=True, credential_review_required=row["role"] in PROFESSIONAL_ROLES, activation_required=True,
                )
                record_review(staff, actor, "submitted", "CSV personnel registration")
        except Exception:
            skipped.append({"row_number": row.get("_row_number"), "username": row.get("username", ""), "errors": ["Could not create personnel"]})
            continue

        existing_usernames.add(row["username"])

        created.append({
            "row_number": row.get("_row_number"),
            "username": row["username"],
            "full_name": f"{row['first_name']} {row['last_name']}",
            "facility_code": row["facility_code"],
            "role": row["role"],
            "is_staff": False,
        })

    return created, skipped


def to_results_csv(created):
    """Convert created staff list to CSV string."""
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["row", "username", "full_name", "facility_code", "role", "status", "can_access_admin"])
    for c in created:
        writer.writerow([
            c.get("row_number", ""),
            c["username"],
            c["full_name"],
            c["facility_code"],
            c["role"],
            "pending approval",
            "yes" if c.get("is_staff") else "no",
        ])
    return output.getvalue()
