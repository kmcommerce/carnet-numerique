from common.idempotency import receipt
"""Independent append-only clinical records associated with an existing visit."""
from django.db import IntegrityError, transaction
from rest_framework import serializers

from common.permissions import can_access_visit, role_allows, work_visit_queryset
from labs.models import LabResult
from labs.serializers import LabResultWriteSerializer
from prescriptions.models import Prescription
from vaccinations.models import Vaccination
from vaccinations.serializers import VaccinationWriteSerializer
from visits.models import Visit
from visits.serializers import PrescriptionWriteSerializer


class LabSyncSerializer(LabResultWriteSerializer):
    visit_id = serializers.IntegerField(min_value=1)


class PrescriptionSyncSerializer(PrescriptionWriteSerializer):
    visit_id = serializers.IntegerField(min_value=1)


class VaccinationSyncSerializer(VaccinationWriteSerializer):
    visit_id = serializers.IntegerField(min_value=1)
    patient_id = serializers.IntegerField(min_value=1, required=False)


def _create(user, payload, client_uuid, model, serializer_cls, key):
    def error(field, message):
        return {"status": "error", key: None, "errors": {field: [message]}}

    serializer = serializer_cls(data=payload)
    if not serializer.is_valid():
        return {"status": "error", key: None, "errors": serializer.errors}
    values = dict(serializer.validated_data)
    optional = {LabResult: "result_date", Prescription: "duration_days", Vaccination: "dose_number"}[model]
    values.setdefault(optional, None)
    visit = Visit.objects.select_related("facility", "patient").filter(pk=values.pop("visit_id")).first()
    if not role_allows(user, key) or not visit or not (can_access_visit(user, visit) or (key == "lab_result" and work_visit_queryset(user).filter(pk=visit.pk).exists())):
        return error("visit_id", "Visit unavailable.")
    if model is Vaccination:
        if values.pop("patient_id", visit.patient_id) != visit.patient_id:
            return error("patient_id", "Patient does not match the visit.")
        values["patient_id"] = visit.patient_id

    def replay(existing):
        if existing.visit_id != visit.id or any(getattr(existing, field) != value for field, value in values.items()):
            return error("client_uuid", "Idempotency conflict: this UUID is already in use.")
        return {"status": "replayed", key: existing, "errors": None}

    existing = model.objects.filter(client_uuid=client_uuid).first()
    if existing:
        return replay(existing)
    try:
        with transaction.atomic():
            obj = model.objects.create(visit=visit, client_uuid=client_uuid,
                                       is_test_data=visit.is_test_data, **values)
    except IntegrityError:
        existing = model.objects.filter(client_uuid=client_uuid).first()
        if existing:
            return replay(existing)
        return error("_", "Could not save the clinical record.")
    return {"status": "created", key: obj, "errors": None}


@receipt("lab_result", LabResult)
def create_lab_result(user, payload, client_uuid):
    return _create(user, payload, client_uuid, LabResult, LabSyncSerializer, "lab_result")


@receipt("prescription", Prescription)
def create_prescription(user, payload, client_uuid):
    return _create(user, payload, client_uuid, Prescription, PrescriptionSyncSerializer, "prescription")


@receipt("vaccination", Vaccination)
def create_vaccination(user, payload, client_uuid):
    return _create(user, payload, client_uuid, Vaccination, VaccinationSyncSerializer, "vaccination")
