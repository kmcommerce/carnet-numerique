from common.idempotency import receipt
from django.db import IntegrityError, transaction

from .forms import PatientForm
from .models import Patient, PatientAccess
from common.permissions import role_allows, active_staff, test_mode, registration_queryset


@receipt("patient", Patient)
def create_patient_idempotent(user, payload, client_uuid=None):
    """
    Create a Patient idempotently from an offline outbox payload.

    Returns:
        {"status": "created"|"replayed"|"error", "patient": Patient|None, "errors": dict|None}
    """
    if not role_allows(user, "patient"):
        return {"status": "error", "patient": None, "errors": {"_": ["Clinical access required."]}}
    if client_uuid is not None:
        existing = registration_queryset(user).filter(client_uuid=client_uuid).first()
        if existing:
            return {"status": "replayed", "patient": existing, "errors": None}

    form = PatientForm(payload, request_user=user)
    if not form.is_valid():
        return {"status": "error", "patient": None, "errors": form.errors}

    try:
        with transaction.atomic():
            patient = form.save(commit=False)
            patient.client_uuid = client_uuid
            if user is not None and getattr(user, "is_authenticated", False):
                try:
                    if user.user_profile.test_mode:
                        patient.is_test_data = True
                except Exception:
                    pass
            patient.is_test_data = test_mode(user)
            patient.save()
            staff = active_staff(user)
            if staff:
                PatientAccess.objects.create(patient=patient, facility=staff.facility)
    except IntegrityError:
        existing = registration_queryset(user).filter(client_uuid=client_uuid).first()
        if existing:
            return {"status": "replayed", "patient": existing, "errors": None}
        return {"status": "error", "patient": None,
                "errors": {"_": ["Could not save patient."]}}

    return {"status": "created", "patient": patient, "errors": None}
