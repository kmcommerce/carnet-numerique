from common.clinical_dates import validate_completed_datetime
from rest_framework import serializers

from labs.serializers import LabResultWriteSerializer
from vaccinations.serializers import VaccinationWriteSerializer
from .models import Visit


class VisitReadSerializer(serializers.ModelSerializer):
    patient_name = serializers.SerializerMethodField()
    patient_code = serializers.CharField(source="patient.patient_code", read_only=True)
    facility_name = serializers.CharField(source="facility.name", read_only=True)
    facility_code = serializers.CharField(source="facility.code", read_only=True)
    staff_name = serializers.SerializerMethodField()
    prescriptions = serializers.SerializerMethodField()
    lab_results = serializers.SerializerMethodField()
    vaccinations = serializers.SerializerMethodField()

    class Meta:
        model = Visit
        fields = (
            "id", "patient_id", "patient_code", "patient_name",
            "facility_id", "facility_name", "facility_code",
            "staff_id", "staff_name",
            "visit_date", "notes", "diagnosis",
            "prescriptions", "lab_results", "vaccinations",
            "is_test_data", "created_at", "updated_at",
        )
        read_only_fields = fields

    def get_patient_name(self, obj):
        return f"{obj.patient.first_name} {obj.patient.last_name}".strip()

    def get_staff_name(self, obj):
        if not obj.staff:
            return None
        try:
            return obj.staff.staff_profile.full_name
        except AttributeError:
            return obj.staff.get_full_name() or obj.staff.get_username()

    def get_prescriptions(self, obj):
        return [
            {
                "id": p.id,
                "drug_name": p.drug_name,
                "dosage": p.dosage,
                "duration_days": p.duration_days,
                "notes": p.notes,
            }
            for p in obj.prescriptions.all()
        ]

    def get_vaccinations(self, obj):
        return [
            {
                "id": v.id,
                "vaccine_name": v.vaccine_name,
                "date_given": v.date_given.isoformat() if v.date_given else None,
                "dose_number": v.dose_number,
                "notes": v.notes,
            }
            for v in obj.vaccinations.all()
        ]

    def get_lab_results(self, obj):
        return [
            {
                "id": l.id,
                "test_name": l.test_name,
                "result_value": l.result_value,
                "unit": l.unit,
                "result_date": l.result_date.isoformat() if l.result_date else None,
                "notes": l.notes,
                "reported_source": l.reported_source,
            }
            for l in obj.lab_results.all()
        ]


class PrescriptionWriteSerializer(serializers.Serializer):
    """Accepts one prescription inside a visit creation payload."""
    drug_name = serializers.CharField(max_length=200)
    dosage = serializers.CharField(max_length=100, allow_blank=True, default="")
    duration_days = serializers.IntegerField(required=False, allow_null=True, min_value=1, max_value=2147483647)
    notes = serializers.CharField(allow_blank=True, default="")


class VisitWriteSerializer(serializers.Serializer):
    """Create-visit payload. Patient and facility must exist. Nested prescriptions accepted."""
    patient_id = serializers.IntegerField()
    facility_id = serializers.IntegerField()
    visit_date = serializers.DateTimeField(validators=[validate_completed_datetime])
    notes = serializers.CharField(allow_blank=True, default="")
    diagnosis = serializers.CharField(allow_blank=True, default="")
    prescriptions = PrescriptionWriteSerializer(many=True, required=False, default=list)
    lab_results = LabResultWriteSerializer(many=True, required=False, default=list)
    vaccinations = VaccinationWriteSerializer(many=True, required=False, default=list)
