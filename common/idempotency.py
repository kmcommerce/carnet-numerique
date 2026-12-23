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
