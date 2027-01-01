import uuid

from django.db import DataError, IntegrityError, transaction
from audit.models import AuditLog
from audit.utils import audit
from common.permissions import ClinicalStaffPermission
from common.clinical_sync import create_lab_result, create_prescription, create_vaccination
from labs.serializers import LabResultSerializer
from prescriptions.serializers import PrescriptionSerializer
from vaccinations.serializers import VaccinationSerializer

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from patients.serializers import PatientSerializer
from patients.services import create_patient_idempotent
from visits.serializers import VisitReadSerializer
from visits.services import create_visit_idempotent

HANDLERS = {
    "visit": create_visit_idempotent,
    "patient": create_patient_idempotent,
    "lab_result": create_lab_result,
    "prescription": create_prescription,
    "vaccination": create_vaccination,
}

RESULT_SERIALIZERS = {
    "visit": (VisitReadSerializer, "visit"),
    "patient": (PatientSerializer, "patient"),
    "lab_result": (LabResultSerializer, "lab_result"),
    "prescription": (PrescriptionSerializer, "prescription"),
    "vaccination": (VaccinationSerializer, "vaccination"),
}


@api_view(["POST"])
@permission_classes([IsAuthenticated, ClinicalStaffPermission])
def sync_batch(request):
    from common.vault import vault_scope
    from django.utils.crypto import constant_time_compare
    scope = request.headers.get("X-Carnet-Scope")
    if scope and not constant_time_compare(scope, vault_scope(request.user, request.COOKIES.get("carnet_device")) or ""):
        return Response({"detail": "Offline account changed."}, status=403)
    data = request.data or {}
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return Response({"detail": "Expected JSON body with 'items' list."},
                        status=status.HTTP_400_BAD_REQUEST)
    if len(items) > 100:
        return Response({"detail": "Maximum 100 items per batch."}, status=status.HTTP_400_BAD_REQUEST)
    results = [_process_item(request, item) for item in items]
    return Response({"results": results}, status=status.HTTP_200_OK, headers={"Cache-Control": "no-store"})


def _process_item(request, item):
    if not isinstance(item, dict):
        return {"client_uuid": None, "type": None, "status": "error",
                "errors": {"_": "Each item must be an object."}}

    item_type = item.get("type")
    client_uuid_raw = item.get("client_uuid")
    payload = item.get("payload")

    if not client_uuid_raw:
        return {"client_uuid": None, "type": item_type, "status": "error",
                "errors": {"client_uuid": ["client_uuid is required."]}}
    try:
        client_uuid = uuid.UUID(str(client_uuid_raw))
    except (ValueError, TypeError):
        return {"client_uuid": str(client_uuid_raw), "type": item_type, "status": "error",
                "errors": {"client_uuid": ["Invalid UUID."]}}

    handler = HANDLERS.get(item_type) if isinstance(item_type, str) else None
    if handler is None:
        return {"client_uuid": str(client_uuid), "type": item_type, "status": "error",
                "errors": {"type": [f"Unsupported item type: {item_type!r}"]}}

    if not isinstance(payload, dict):
        return {"client_uuid": str(client_uuid), "type": item_type, "status": "error",
                "errors": {"payload": ["Payload must be an object."]}}

    try:
        with transaction.atomic():
            result = handler(request.user, payload, client_uuid=client_uuid)
    except (IntegrityError, DataError):
        return {"client_uuid": str(client_uuid), "type": item_type, "status": "error",
                "errors": {"_": ["Could not save record. Review submitted values."]}}
    if result["status"] == "error":
        return {"client_uuid": str(client_uuid), "type": item_type,
                "status": "error", "errors": result["errors"]}

    serializer_cls, key = RESULT_SERIALIZERS[item_type]
    obj = result[key]
    return {
        "client_uuid": str(client_uuid),
        "type": item_type,
        "status": result["status"],
        "id": obj.id,
        "data": serializer_cls(obj).data,
    }
