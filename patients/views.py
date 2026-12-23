from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from django.db.models import Q

from .models import Patient
from common.idempotency import extract_client_uuid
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
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        qs = super().get_queryset()
        q = (self.request.query_params.get("q") or "").strip()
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
        data = request.data
        missing = [f for f in ("first_name", "last_name") if not str(data.get(f, "")).strip()]
        if missing:
            return Response(
                {"detail": f"Missing required fields: {', '.join(missing)}"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        consent_given = data.get("consent_given")
        if isinstance(consent_given, str):
            consent_given = consent_given.strip().lower() in ("1", "true", "yes", "on")
        if not consent_given:
            return Response(
                {"detail": "Patient consent must be recorded before registration (consent_given=true)."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        client_uuid = extract_client_uuid(request)
        if client_uuid is not None:
            existing = Patient.objects.filter(client_uuid=client_uuid).first()
            if existing is not None:
                serializer = self.get_serializer(existing)
                return Response(
                    serializer.data,
                    status=status.HTTP_200_OK,
                    headers={"X-Idempotent-Replay": "true"},
                )

        serializer = self.get_serializer(data=data)
        serializer.is_valid(raise_exception=True)
        serializer.save(client_uuid=client_uuid)
        headers = self.get_success_headers(serializer.data)
        return Response(serializer.data, status=status.HTTP_201_CREATED, headers=headers)


    @action(detail=True, methods=["get"], url_path="snapshot")
    def snapshot(self, request, pk=None):
        """Read-only snapshot for offline patient cache: patient + visits + vaccinations."""
        from visits.models import Visit
        from visits.serializers import VisitReadSerializer
        from vaccinations.models import Vaccination

        patient = self.get_object()
        visits = (
            Visit.objects.filter(patient=patient)
            .select_related("facility", "staff")
            .prefetch_related("prescriptions", "lab_results")
            .order_by("-visit_date")[:30]
        )
        vaccinations = (
            Vaccination.objects.filter(patient=patient)
            .order_by("-date_given")
            .values("id", "vaccine_name", "date_given", "dose_number")
        )
        return Response({
            "patient": PatientSerializer(patient).data,
            "visits": VisitReadSerializer(visits, many=True).data,
            "vaccinations": list(vaccinations),
        })
