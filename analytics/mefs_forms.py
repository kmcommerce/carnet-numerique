"""Explicit allowlists: forms accept counts, amounts and categories, no clinical text."""
import uuid
from django import forms
from django.utils import timezone
from facilities.models import Facility
from .models import EvaluationEntry as Entry

WORKFLOWS = (
    ("registration", "New patient registration"),
    ("returning", "Returning patient registration"),
    ("retrieval", "Medical record retrieval"),
    ("visit", "Visit documentation"),
    ("prescription", "Prescription documentation"),
    ("lab_request", "Laboratory request documentation"),
    ("lab_result", "Laboratory result recording"),
    ("reporting", "Administrative reporting"),
    ("waiting", "Patient waiting time (not staff time)"),
)
METRICS = (
    ("history", "Relevant history available / eligible returning visits"),
    ("retrieval", "Successful record retrievals / attempts"),
    ("completeness", "Completed applicable fields / applicable fields"),
    ("visit_documentation", "Correctly documented visits / eligible visits"),
    ("cross_facility", "Authorized cross-facility retrievals successful / attempts"),
    ("lab_link", "Available results correctly linked / available results"),
    ("sync", "Valid offline submissions reconciled / valid offline submissions"),
    ("no_loss", "Records reconciled without loss / submitted records"),
    ("no_unauthorized", "Access reviews without confirmed unauthorized access / reviews"),
    ("paper_prescription", "Prescription printouts avoided / eligible prescriptions"),
    ("paper_lab", "Lab request printouts avoided / eligible lab requests"),
)
COST_CATEGORIES = (
    ("cloud", "Cloud / backups"), ("sms", "SMS"), ("domain", "Domain"),
    ("development", "Development"), ("administration", "Administration"),
    ("training", "Training / onboarding"), ("support", "Support"),
    ("equipment", "Equipment"), ("security", "Security / compliance"),
    ("other", "Other"),
)



def amount(label, required=True):
    return forms.IntegerField(label=label, min_value=0, max_value=1_000_000_000, required=required)


class EntryForm(forms.Form):
    submission_id = forms.UUIDField(widget=forms.HiddenInput, initial=uuid.uuid4)
    facility = forms.ModelChoiceField(queryset=Facility.objects.none(), required=False)
    observed_on = forms.DateField(initial=timezone.localdate, widget=forms.DateInput(attrs={"type": "date"}))
    phase = forms.ChoiceField(choices=Entry.Phase.choices)

    def __init__(self, *args, is_test_data, **kwargs):
        self.is_test_data = is_test_data
        super().__init__(*args, **kwargs)
        self.fields["facility"].queryset = Facility.objects.filter(
            is_test_data=is_test_data, is_active=True, approved_at__isnull=False)
        if self.kind in (Entry.Kind.EXPENSE, Entry.Kind.INTERVIEW, Entry.Kind.SAVINGS, Entry.Kind.VOLUME):
            self.fields["phase"].choices = [(Entry.Phase.OTHER, "Not phase-specific")]
            self.initial["phase"] = Entry.Phase.OTHER
        else:
            self.fields["phase"].choices = [(Entry.Phase.BASELINE, "Paper baseline"), (Entry.Phase.DIGITAL, "Digital pilot")]
            self.initial["phase"] = Entry.Phase.DIGITAL
        if self.kind not in (Entry.Kind.EXPENSE, Entry.Kind.INTERVIEW, Entry.Kind.VOLUME):
            self.fields["facility"].required = True

    def clean_observed_on(self):
        value = self.cleaned_data["observed_on"]
        if value > timezone.localdate():
            raise forms.ValidationError("Observation date cannot be in the future.")
        return value

    def clean(self):
        data = super().clean()
        if self.kind in (Entry.Kind.EXPENSE, Entry.Kind.VOLUME) and data.get("facility"):
            self.add_error("facility", "Project expenses are tracked separately from facility expenses.")
        return data

    def payload(self):
        return {k: v.isoformat() if hasattr(v, "isoformat") else v for k, v in self.cleaned_data.items()
                if k not in ("submission_id", "facility", "phase", "observed_on")}


class ObservationForm(EntryForm):
    kind = Entry.Kind.OBSERVATION
    workflow = forms.ChoiceField(choices=WORKFLOWS)
    seconds = forms.IntegerField(label="Elapsed seconds", min_value=1, max_value=86400)
    successful = forms.TypedChoiceField(choices=[(1, "Completed"), (0, "Not completed")], coerce=int)
    # Failed observations are retained but not mixed into completed task timing.


class ClinicalForm(EntryForm):
    kind = Entry.Kind.CLINICAL
    metric = forms.ChoiceField(choices=METRICS)
    numerator = forms.IntegerField(min_value=0, max_value=100000)
    denominator = forms.IntegerField(min_value=1, max_value=100000)

    def clean(self):
        data = super().clean()
        if data.get("numerator", 0) > data.get("denominator", 100000):
            self.add_error("numerator", "Cannot exceed denominator.")
        return data


class SatisfactionForm(EntryForm):
    kind = Entry.Kind.SATISFACTION
    respondent = forms.ChoiceField(choices=[("staff", "Healthcare staff"), ("patient", "Patient")])
    usefulness = forms.IntegerField(min_value=1, max_value=5, label="Usefulness (1–5)")
    ease = forms.IntegerField(min_value=1, max_value=5, label="Ease of use (1–5)")
    continue_using = forms.IntegerField(min_value=1, max_value=5, label="Willingness to continue (1–5)")


class InterviewForm(EntryForm):
    kind = Entry.Kind.INTERVIEW
    facility_size = forms.ChoiceField(choices=[("small", "Small"), ("medium", "Medium"), ("large", "Large"), ("nonprofit", "Nonprofit")])
    stage = forms.ChoiceField(choices=[("before", "Before demonstration/pilot"), ("after", "After demonstration/pilot")])
    decision_maker = forms.TypedChoiceField(choices=[(1, "Purchasing authority confirmed"), (0, "Not confirmed")], coerce=int)
    consultation_fee = amount("Typical consultation fee (FCFA)")
    monthly_consultations = forms.IntegerField(min_value=0, max_value=100000)
    existing_software_cost = amount("Current monthly software expense (FCFA)", False)
    paper_printing_cost = amount("Current monthly paper, notebooks, printing (FCFA)", False)
    admin_cost = amount("Current monthly administrative personnel expense (FCFA)", False)
    staff_count = forms.IntegerField(min_value=0, max_value=10000, required=False)
    internet = forms.ChoiceField(choices=[("unknown","Unknown"),("reliable","Generally reliable"),("intermittent","Intermittent"),("none","Unavailable")])
    smartphone_access = forms.ChoiceField(choices=[("unknown","Unknown"),("most","Most patients have access"),("some","Some patients have access"),("few","Few patients have access")])
    purchase_barrier = forms.ChoiceField(choices=[("unknown","Unknown"),("cost","Cost"),("privacy","Privacy / trust"),("internet","Connectivity"),("training","Training / workflow"),("other","Other"),("none","None")], required=False)
    open_budget = amount("Unaided monthly software budget (FCFA)", False)
    max_price = amount("Maximum acceptable monthly subscription (FCFA)", False)
    commitment = forms.ChoiceField(choices=[("none", "Not interested"), ("interest", "Interested"), ("conditional", "Conditional verbal acceptance"), ("written", "Written expression of interest"), ("paid", "Paid invoice verified")])
    payment_frequency = forms.ChoiceField(choices=[("unknown", "Unknown"), ("monthly", "Monthly"), ("quarterly", "Quarterly"), ("annual", "Annual")])


class ExpenseForm(EntryForm):
    kind = Entry.Kind.EXPENSE
    category = forms.ChoiceField(choices=COST_CATEGORIES)
    cost_type = forms.ChoiceField(choices=[("fixed", "Recurring fixed"), ("variable", "Variable"), ("setup", "One-time setup"), ("expansion", "Expansion")])
    cash = amount("Cash actually paid (FCFA)")
    in_kind = amount("Additional non-cash / donated economic cost (FCFA)")
    evidence = forms.ChoiceField(choices=[("invoice", "Invoice / receipt"), ("statement", "Provider statement"), ("timesheet", "Timesheet"), ("estimate", "Estimate")])

    def clean(self):
        data = super().clean()
        if data.get("cash") == 0 and data.get("in_kind") == 0:
            self.add_error("cash", "Enter a non-zero expense.")
        return data


class SavingsForm(EntryForm):
    kind = Entry.Kind.SAVINGS
    baseline_start = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    baseline_end = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    digital_start = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    baseline_consultations = forms.IntegerField(min_value=1, max_value=100000)
    digital_consultations = forms.IntegerField(min_value=1, max_value=100000)
    baseline_paper = amount("Baseline paper and notebooks (FCFA)")
    digital_paper = amount("Digital-period paper and notebooks (FCFA)")
    baseline_printing = amount("Baseline printing / photocopying (FCFA)")
    digital_printing = amount("Digital-period printing / photocopying (FCFA)")
    baseline_overtime = amount("Baseline overtime expense (FCFA)")
    digital_overtime = amount("Digital-period overtime expense (FCFA)")
    baseline_storage = amount("Baseline records storage / replacement (FCFA)")
    digital_storage = amount("Digital-period records storage / replacement (FCFA)")
    baseline_other = amount("Baseline other comparable costs (FCFA)")
    digital_other = amount("Digital-period other comparable costs (FCFA)")
    additional_digital = amount("New digital connectivity/equipment/support cash cost (FCFA)")
    actual_subscription = amount("Actual platform subscription paid in digital period (FCFA)")
    proposed_subscription = amount("Proposed subscription for same period (FCFA)")
    staff_minutes_saved = forms.IntegerField(label="Total non-overlapping staff minutes released (optional)", min_value=0, max_value=1000000, required=False)
    staff_hourly_cost = amount("Loaded staff hourly cost (optional, FCFA)", False)
    evidence = forms.ChoiceField(choices=[("receipts", "Receipts / financial records"), ("estimate", "Estimate only")])

    def clean(self):
        data = super().clean()
        dates = [data.get(k) for k in ("baseline_start", "baseline_end", "digital_start", "observed_on")]
        if all(dates):
            a, b, c, d = dates
            if not a <= b < c <= d or (b - a) != (d - c) or (d - c).days > 366:
                self.add_error("observed_on", "Use non-overlapping equal-length periods; observation date is the digital period end.")
        if (data.get("staff_minutes_saved") is None) != (data.get("staff_hourly_cost") is None):
            self.add_error("staff_hourly_cost", "Provide both productivity inputs or neither.")
        return data


class VolumeForm(EntryForm):
    kind = Entry.Kind.VOLUME
    period_start = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    consultations = forms.IntegerField(label="All documented consultations in this period", min_value=0, max_value=10000000)
    active_patients = forms.IntegerField(min_value=0, max_value=10000000)
    active_facilities = forms.IntegerField(min_value=0, max_value=100000)
    new_facilities = forms.IntegerField(min_value=0, max_value=100000)
    acquisition_cost = amount("Acquisition expenditure, already included in ledger (FCFA)")
    earned_revenue = amount("Revenue earned (FCFA)")
    collected_revenue = amount("Cash received (FCFA)")
    ledger_complete = forms.BooleanField(label="I verified the period totals and reconciled the complete expense ledger", required=True)

    def clean(self):
        data = super().clean()
        start, end = data.get("period_start"), data.get("observed_on")
        if start and end and (start > end or (end - start).days > 366):
            self.add_error("period_start", "Select a valid reporting period; observation date is the period end.")
        if data.get("new_facilities", 0) > data.get("active_facilities", 100000):
            self.add_error("new_facilities", "Cannot exceed active facilities.")
        return data


FORMS = {form.kind: form for form in (ObservationForm, ClinicalForm, SatisfactionForm, InterviewForm, ExpenseForm, SavingsForm, VolumeForm)}
