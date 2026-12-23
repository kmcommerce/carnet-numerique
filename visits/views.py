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
    permission_classes = [IsAuthenticated]

    def get_serializer_class(self):
        if self.action in ("create", "update", "partial_update"):
            return VisitWriteSerializer
        return VisitReadSerializer

    def get_queryset(self):
        qs = super().get_queryset()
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
        """Atomic create of Visit + nested Prescriptions. Staff = logged-in user."""
        client_uuid = extract_client_uuid(request)
        if client_uuid is not None:
            existing = Visit.objects.filter(client_uuid=client_uuid).first()
            if existing is not None:
                return Response(
                    VisitReadSerializer(existing).data,
                    status=status.HTTP_200_OK,
                    headers={"X-Idempotent-Replay": "true"},
                )

        write = VisitWriteSerializer(data=request.data)
        write.is_valid(raise_exception=True)
        data = write.validated_data

        patient = get_object_or_404(Patient, pk=data["patient_id"])
        facility = get_object_or_404(Facility, pk=data["facility_id"])

        if not facility.is_active:
            return Response(
                {"detail": "This facility is not yet approved for visit recording. "
                           "Please contact the administrator."},
                status=status.HTTP_403_FORBIDDEN,
            )

        with transaction.atomic():
            visit = Visit.objects.create(
                client_uuid=client_uuid,
                patient=patient,
                facility=facility,
                staff=request.user,
                visit_date=data["visit_date"],
                notes=data.get("notes", ""),
                diagnosis=data.get("diagnosis", ""),
                is_test_data=patient.is_test_data or facility.is_test_data,
            )
            for p in data.get("prescriptions", []) or []:
                Prescription.objects.create(
                    visit=visit,
                    drug_name=p["drug_name"],
                    dosage=p.get("dosage", ""),
                    duration_days=p.get("duration_days"),
                    notes=p.get("notes", ""),
                    is_test_data=visit.is_test_data,
                )

        # Return the rich read serializer so the client gets patient/facility names back
        read = VisitReadSerializer(visit)
        return Response(read.data, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        # Medical records are append-only. Amend by creating a new visit, not editing this one.
        return Response(
            {"detail": "Visits cannot be edited. Create a new visit to correct or amend."},
            status=status.HTTP_405_METHOD_NOT_ALLOWED,
        )

    def partial_update(self, request, *args, **kwargs):
        return self.update(request, *args, **kwargs)
