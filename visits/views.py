from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404

from rest_framework import status, viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from facilities.models import Facility
from labs.models import LabResult
from patients.models import Patient
from prescriptions.models import Prescription

from .models import Visit
from common.idempotency import extract_client_uuid
from common.permissions import ClinicalStaffPermission
from accounts.models import Staff
from .services import create_visit_idempotent
from .serializers import VisitReadSerializer, VisitWriteSerializer


class VisitViewSet(viewsets.ModelViewSet):
    """
    Visit endpoints:
      GET    /api/v1/visits/                     list (paginated, filtered)
      GET    /api/v1/visits/?patient_id=N        filter by patient
      GET    /api/v1/visits/?facility_id=N       filter by facility
      GET    /api/v1/visits/?q=term              search by patient code/name/diagnosis
      POST   /api/v1/visits/                     create visit + prescriptions (atomic)
      GET    /api/v1/visits/<id>/                retrieve with full detail
    """

    queryset = Visit.objects.all().select_related(
        "patient", "facility", "staff"
    ).order_by("-visit_date")
    permission_classes = [IsAuthenticated, ClinicalStaffPermission]
    http_method_names = ["get", "post", "head", "options"]

    def get_serializer_class(self):
        if self.action in ("create", "update", "partial_update"):
            return VisitWriteSerializer
        return VisitReadSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        if not self.request.user.is_superuser:
            qs = qs.filter(facility_id__in=Staff.objects.filter(user=self.request.user, facility__is_active=True).values("facility_id"))
        patient_id = self.request.query_params.get("patient_id")
        facility_id = self.request.query_params.get("facility_id")
        q = (self.request.query_params.get("q") or "").strip()

        if patient_id:
            try:
                qs = qs.filter(patient_id=int(patient_id))
            except (TypeError, ValueError):
                return qs.none()
        if facility_id:
            try:
                qs = qs.filter(facility_id=int(facility_id))
            except (TypeError, ValueError):
                return qs.none()
        if q:
            qs = qs.filter(
                Q(patient__patient_code__istartswith=q)
                | Q(patient__first_name__istartswith=q)
                | Q(patient__last_name__istartswith=q)
                | Q(diagnosis__icontains=q)
            )
        return qs

    def create(self, request, *args, **kwargs):
        """Idempotent create via shared service (labs + vaccinations nested)."""
        client_uuid = extract_client_uuid(request)
        result = create_visit_idempotent(request.user, request.data, client_uuid=client_uuid)

        if result["status"] == "replayed":
            return Response(
                VisitReadSerializer(result["visit"]).data,
                status=status.HTTP_200_OK,
                headers={"X-Idempotent-Replay": "true"},
            )
        if result["status"] == "error":
            code = result.get("http_status", status.HTTP_400_BAD_REQUEST)
            return Response(result["errors"], status=code)

        return Response(VisitReadSerializer(result["visit"]).data,
                        status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        # Medical records are append-only. Amend by creating a new visit, not editing this one.
        return Response(
            {"detail": "Visits cannot be edited. Create a new visit to correct or amend."},
            status=status.HTTP_405_METHOD_NOT_ALLOWED,
        )

    def partial_update(self, request, *args, **kwargs):
        return self.update(request, *args, **kwargs)
