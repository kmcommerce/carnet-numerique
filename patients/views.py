from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from django.db.models import Q

from .models import Patient
from common.idempotency import extract_client_uuid
from common.permissions import ClinicalStaffPermission, patient_queryset, visit_queryset, vaccination_queryset
from patients.services import create_patient_idempotent
from .serializers import PatientSerializer


class PatientViewSet(viewsets.ModelViewSet):
    """
    Patient endpoints:
      GET    /api/v1/patients/              list (paginated)
      GET    /api/v1/patients/?q=term       search by code / national_id / phone / name
      GET    /api/v1/patients/lookup/?q=..  alias for search
      POST   /api/v1/patients/              register (consent required)
      GET    /api/v1/patients/<id>/         retrieve
      PATCH  /api/v1/patients/<id>/         partial update
      DELETE /api/v1/patients/<id>/         destroy
    """

    queryset = Patient.objects.all().order_by("last_name", "first_name")
    serializer_class = PatientSerializer
    permission_classes = [IsAuthenticated, ClinicalStaffPermission]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        qs = patient_queryset(self.request.user)
        q = (self.request.query_params.get("q", self.request.query_params.get("search", "")) or "").strip()
        if not q:
            return qs

        # Build OR query across the fields a nurse might type
        query = (
            Q(patient_code__istartswith=q)
            | Q(national_id__iexact=q)
            | Q(first_name__istartswith=q)
            | Q(last_name__istartswith=q)
        )

        # Phone matching: strip non-digits, then strip country code / leading 0
        phone_digits = "".join(ch for ch in q if ch.isdigit())
        if phone_digits.startswith("237") and len(phone_digits) > 3:
            phone_digits = phone_digits[3:]
        if phone_digits.startswith("0") and len(phone_digits) > 1:
            phone_digits = phone_digits[1:]
        if phone_digits:
            query |= Q(phone__icontains=phone_digits)

        return qs.filter(query)

    @action(detail=False, methods=["get"], url_path="lookup")
    def lookup(self, request):
        """GET /api/v1/patients/lookup/?q=term — same as list with ?q=."""
        qs = self.get_queryset()
        page = self.paginate_queryset(qs)
        if page is not None:
            return self.get_paginated_response(self.get_serializer(page, many=True).data)
        return Response(self.get_serializer(qs, many=True).data)

    def create(self, request, *args, **kwargs):
        data = request.data.dict() if hasattr(request.data, "dict") else dict(request.data)
        if data.pop("consent_given", None) in (True, "true", "1", "on"):
            data["consent_status"] = "given"
        result = create_patient_idempotent(request.user, data, extract_client_uuid(request))
        if result["status"] == "error":
            return Response(result["errors"], status=result.get("http_status", 400))
        replay = result["status"] == "replayed"
        return Response(self.get_serializer(result["patient"]).data, status=200 if replay else 201,
                        headers={"X-Idempotent-Replay": "true"} if replay else {})

    @action(detail=True, methods=["get"], url_path="snapshot")
    def snapshot(self, request, pk=None):
        """Read-only snapshot for offline patient cache: patient + visits + vaccinations."""
        from visits.models import Visit
        from visits.serializers import VisitReadSerializer
        from vaccinations.models import Vaccination

        patient = self.get_object()
        from audit.models import AuditLog
        from audit.utils import audit
        audit(request, AuditLog.Action.VIEW, patient=patient, description="patient snapshot")
        visits = (
            visit_queryset(request.user).filter(patient=patient)
            .select_related("facility", "staff")
            .prefetch_related("prescriptions", "lab_results")
            .order_by("-visit_date")[:30]
        )
        vaccinations = (
            vaccination_queryset(request.user).filter(patient=patient)
            .order_by("-date_given")
            .values("id", "vaccine_name", "date_given", "dose_number")
        )
        return Response({
            "patient": PatientSerializer(patient).data,
            "visits": VisitReadSerializer(visits, many=True).data,
            "vaccinations": list(vaccinations),
        })
