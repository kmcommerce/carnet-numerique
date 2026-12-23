import uuid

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
}

RESULT_SERIALIZERS = {
    "visit": (VisitReadSerializer, "visit"),
    "patient": (PatientSerializer, "patient"),
}


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def sync_batch(request):
    data = request.data or {}
    items = data.get("items")
    if not isinstance(items, list):
        return Response({"detail": "Expected JSON body with 'items' list."},
                        status=status.HTTP_400_BAD_REQUEST)
    results = [_process_item(request.user, item) for item in items]
    return Response({"results": results}, status=status.HTTP_200_OK)


def _process_item(user, item):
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

    handler = HANDLERS.get(item_type)
    if handler is None:
        return {"client_uuid": str(client_uuid), "type": item_type, "status": "error",
                "errors": {"type": [f"Unsupported item type: {item_type!r}"]}}

    if not isinstance(payload, dict):
        return {"client_uuid": str(client_uuid), "type": item_type, "status": "error",
                "errors": {"payload": ["Payload must be an object."]}}

    result = handler(user, payload, client_uuid=client_uuid)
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
