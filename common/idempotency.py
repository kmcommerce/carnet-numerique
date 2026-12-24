import uuid
from rest_framework.exceptions import ValidationError


def extract_client_uuid(request, body_field="client_uuid"):
    """
    Extract and validate client UUID from the `Idempotency-Key` header
    or request body. Rejects malformed UUIDs and header/body mismatches.
    """
    header_val = (request.headers.get("Idempotency-Key") or "").strip()
    body_val = request.data.get(body_field)
    body_str = str(body_val).strip() if body_val not in (None, "") else ""

    if header_val and body_str and header_val.lower() != body_str.lower():
        raise ValidationError(
            {"client_uuid": "Idempotency-Key header does not match client_uuid in body."}
        )

    raw = header_val or body_str
    if not raw:
        return None

    try:
        return uuid.UUID(raw)
    except ValueError:
        raise ValidationError(
            {"client_uuid": "Invalid UUID format for Idempotency-Key / client_uuid."}
        )


def receipt(kind, model):
    """Atomically bind a UUID to actor, facility, payload and resulting record."""
    from functools import wraps
    import hashlib
    import json
    from django.core.serializers.json import DjangoJSONEncoder
    from django.db import transaction, IntegrityError
    from common.models import OperationReceipt
    from common.permissions import can_use_clinical_api, clinical_staff, test_mode, patient_queryset, can_access_visit
    from audit.models import AuditLog

    def decorate(fn):
        @wraps(fn)
        def wrapped(user, payload, client_uuid=None):
            def conflict():
                return {"status": "error", kind: None, "http_status": 409,
                        "errors": {"client_uuid": ["Operation conflict or unavailable record."]}}
            if not can_use_clinical_api(user):
                return conflict()
            client_uuid = client_uuid or uuid.uuid4()
            staff = clinical_staff(user)
            scope = f"{staff.facility_id if staff else 'platform'}:{test_mode(user)}"
            payload = dict(payload)
            payload.pop("client_uuid", None)
            digest = hashlib.sha256(json.dumps(payload, cls=DjangoJSONEncoder, sort_keys=True,
                                                separators=(",", ":")).encode()).hexdigest()
            with transaction.atomic():
                try:
                    with transaction.atomic():
                        row = OperationReceipt.objects.create(client_uuid=client_uuid, actor=user, scope=scope,
                                                             kind=kind, digest=digest)
                except IntegrityError:
                    row = OperationReceipt.objects.select_for_update().get(pk=client_uuid)
                    if (row.actor_id != user.pk or row.scope != scope or row.kind != kind or row.digest != digest):
                        return conflict()
                    obj = model.objects.filter(pk=row.target_id).first()
                    if not obj:
                        return conflict()
                    allowed = (patient_queryset(user).filter(pk=obj.pk).exists() if kind == "patient"
                               else can_access_visit(user, obj if kind == "visit" else obj.visit))
                    if not allowed:
                        return conflict()
                    return {"status": "replayed", kind: obj, "errors": None}
                # Legacy IDs lack actor/request evidence and must be reconciled rather than replayed.
                if model.objects.filter(client_uuid=client_uuid).exists():
                    transaction.set_rollback(True)
                    return conflict()
                # Resolve offline parent references only through a receipt owned by this actor/scope.
                for field, parent_kind in (("patient", "patient"), ("visit", "visit")):
                    ref = payload.pop(field + "_client_uuid", None)
                    if ref is None:
                        continue
                    try:
                        parent = OperationReceipt.objects.filter(client_uuid=uuid.UUID(str(ref)),
                            actor=user, scope=scope, kind=parent_kind).first()
                    except (ValueError, TypeError):
                        parent = None
                    if not parent or not parent.target_id or (field + "_id" in payload and payload[field + "_id"] != parent.target_id):
                        transaction.set_rollback(True)
                        return {"status": "error", kind: None, "errors": {field + "_client_uuid": ["Parent unavailable; sync parent first."]}}
                    payload[field + "_id"] = parent.target_id
                result = fn(user, payload, client_uuid)
                if result["status"] != "created":
                    transaction.set_rollback(True)
                    return result if result["status"] == "error" else conflict()
                obj = result[kind]
                row.target_id = obj.pk
                row.save(update_fields=["target_id"])
                patient = obj if kind == "patient" else obj.patient if kind in ("visit", "vaccination") else obj.visit.patient
                AuditLog.objects.create(actor=user, patient=patient, action=AuditLog.Action.CREATE,
                                        description=f"create {kind} #{obj.pk}")
                return result
        return wrapped
    return decorate
