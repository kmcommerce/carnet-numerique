"""Compute internal, scoped evaluation aggregates; no persistent KPI tables."""
from collections import defaultdict
from statistics import mean, median

from patients.models import Patient
from visits.models import Visit
from prescriptions.models import Prescription
from labs.models import LabResult
from vaccinations.models import Vaccination
from accounts.models import Staff
from common.permissions import active_staff
from accounts.policy import CLINICIANS
from .models import EvaluationEntry as Entry
from .mefs_forms import WORKFLOWS, METRICS


def summaries(entries, start=None, end=None):
    grouped = defaultdict(list)
    for entry in entries:
        grouped[entry.kind].append(entry)
    timing, clinical, satisfaction, willingness, expenses, savings = [], [], [], [], [], []
    expense_categories, interview_budgets, facility_costs = [], [], []
    commitments, financial = [], []
    obs = grouped[Entry.Kind.OBSERVATION]
    for key, label in WORKFLOWS:
        sets = [[e.payload for e in obs if e.payload["workflow"] == key and e.phase == phase]
                for phase in ("baseline", "digital")]
        if not any(sets):
            continue
        complete = [[p["seconds"] for p in values if p["successful"]] for values in sets]
        means = [mean(x) / 60 if x else None for x in complete]
        medians = [median(x) / 60 if x else None for x in complete]
        delta = means[0] - means[1] if None not in means else None
        timing.append((label, len(sets[0]), len(complete[0]), medians[0], means[0],
                       len(sets[1]), len(complete[1]), medians[1], means[1],
                       delta, (delta / means[0] * 100 if delta is not None else None)))
    for key, label in METRICS:
        for phase in ("baseline", "digital"):
            values = [e.payload for e in grouped[Entry.Kind.CLINICAL] if e.phase == phase and e.payload["metric"] == key]
            if values:
                n, d = sum(x["numerator"] for x in values), sum(x["denominator"] for x in values)
                clinical.append((label, phase, n, d, d - n, 100 * n / d))
    for respondent in ("staff", "patient"):
        for phase in ("baseline", "digital"):
            values = [e.payload for e in grouped[Entry.Kind.SATISFACTION] if e.phase == phase and e.payload["respondent"] == respondent]
            if values:
                satisfaction.append((respondent, phase, len(values), *[mean(v[k] for v in values) for k in ("usefulness", "ease", "continue_using")]))
    for stage in ("before", "after"):
        values = [e.payload for e in grouped[Entry.Kind.INTERVIEW] if e.payload["stage"] == stage and e.payload["decision_maker"]]
        prices = [v["max_price"] for v in values if v["max_price"] is not None]
        if values:
            for key in ("consultation_fee", "monthly_consultations", "existing_software_cost", "paper_printing_cost", "open_budget", "max_price"):
                nums = [v[key] for v in values if v.get(key) is not None]
                if nums:
                    interview_budgets.append((stage, key, len(nums), median(nums)))
            for status in ("none", "interest", "conditional", "written", "paid"):
                commitments.append((stage, status, sum(v["commitment"] == status for v in values), len(values)))
            for price in (15000, 25000, 35000, 50000, 75000, 100000):
                willingness.append((stage, price, sum(p >= price for p in prices), len(prices), len(values)))
    for typ in ("fixed", "variable", "setup", "expansion"):
        for evidence in ("documented", "estimate"):
            values = [e.payload for e in grouped[Entry.Kind.EXPENSE] if e.payload["cost_type"] == typ and
                      (e.payload["evidence"] == "estimate") == (evidence == "estimate")]
            if values:
                cash, inkind = sum(v["cash"] for v in values), sum(v["in_kind"] for v in values)
                expenses.append((typ, evidence, cash, inkind, cash + inkind))
    from .mefs_forms import COST_CATEGORIES
    for category, label in COST_CATEGORIES:
        for evidence in ("documented", "estimate"):
            values = [e.payload for e in grouped[Entry.Kind.EXPENSE] if e.payload["category"] == category
                      and (e.payload["evidence"] == "estimate") == (evidence == "estimate")]
            if values:
                cash, inkind = sum(v["cash"] for v in values), sum(v["in_kind"] for v in values)
                expense_categories.append((label, evidence, cash, inkind, cash + inkind))
    # Do not sum comparisons: repeated/overlapping periods might double count.
    for entry in grouped[Entry.Kind.SAVINGS]:
        p = entry.payload
        categories = ("paper", "printing", "overtime", "storage", "other")
        for category in categories:
            a, b = p["baseline_" + category], p["digital_" + category]
            facility_costs.append((entry.facility.code, p["baseline_start"], p["baseline_end"],
                                   p["digital_start"], str(entry.observed_on), p["evidence"],
                                   category, a, b, a - b))
        before = sum(p["baseline_" + k] for k in categories)
        after = sum(p["digital_" + k] for k in categories)
        net = before - after - p["additional_digital"] - p["actual_subscription"]
        simulated = before - after - p["additional_digital"] - p["proposed_subscription"]
        productivity = (p["staff_minutes_saved"] / 60 * p["staff_hourly_cost"]
                        if p["staff_minutes_saved"] is not None else None)
        savings.append((str(entry.observed_on), entry.facility.code, p["evidence"],
                        p["baseline_consultations"], p["digital_consultations"],
                        before, after, before - after, p["additional_digital"], p["actual_subscription"],
                        net, p["proposed_subscription"], simulated,
                        before / p["baseline_consultations"],
                        (after + p["additional_digital"] + p["actual_subscription"]) / p["digital_consultations"],
                        productivity))
    # A single explicitly matching period total is required; no mixing samples or
    # deriving project-wide cost denominators from consented clinical records.
    volumes = [e.payload for e in grouped[Entry.Kind.VOLUME]
               if e.payload["period_start"] == str(start) and e.observed_on == end and e.payload.get("ledger_complete")]
    if len(volumes) == 1:
        v = volumes[0]
        documented = [e.payload for e in grouped[Entry.Kind.EXPENSE] if e.payload["evidence"] != "estimate"]
        if documented:
            recurring = [p for p in documented if p["cost_type"] in ("fixed", "variable")]
            cash = sum(p["cash"] for p in documented)
            operating = sum(p["cash"] + p["in_kind"] for p in recurring)
            variable = sum(p["cash"] + p["in_kind"] for p in recurring if p["cost_type"] == "variable")
            sms = sum(p["cash"] + p["in_kind"] for p in recurring if p["category"] == "sms")
            def ratio(a, b):
                return a / b if b else None
            financial = [
                ("Cash paid, all classifications", cash),
                ("Recurring economic operating cost", operating),
                ("Cost per active patient", ratio(operating, v["active_patients"])),
                ("Cost per consultation", ratio(operating, v["consultations"])),
                ("Cost per active facility", ratio(operating, v["active_facilities"])),
                ("SMS cost per consultation", ratio(sms, v["consultations"])),
                ("Facility acquisition cost", ratio(v["acquisition_cost"], v["new_facilities"])),
                ("Contribution margin (FCFA)", v["earned_revenue"] - variable),
                ("Cash burn (positive = cash outflow)", cash - v["collected_revenue"]),
                ("Operating surplus before tax, setup and expansion", v["earned_revenue"] - operating),
            ]
    reports = [
        ("Time and motion (minutes)", ["Workflow", "Paper attempts", "Paper completed", "Paper median", "Paper mean", "Digital attempts", "Digital completed", "Digital median", "Digital mean", "Minutes saved", "% reduction"], timing),
        ("Clinical indicators (observed)", ["Indicator", "Phase", "Numerator", "Denominator", "Not successful / missing", "%"], clinical),
        ("Satisfaction", ["Respondent", "Phase", "Responses", "Usefulness /5", "Ease /5", "Continue /5"], satisfaction),
        ("Willingness to pay (decision-maker interviews, not unique facilities)", ["Stage", "Price FCFA", "Acceptable", "Price answers", "Interviews"], willingness),
        ("Interview reported budgets (medians)", ["Stage", "Question", "Answers", "Median"], interview_budgets),
        ("Commercial commitment (interviews, not unique facilities)", ["Stage", "Status", "Count", "Interviews"], commitments),
        ("Project expense ledger (FCFA)", ["Cost type", "Evidence", "Cash", "Additional in-kind", "Economic total"], expenses),
        ("Project expense breakdown by category (FCFA)", ["Category", "Evidence", "Cash", "Additional in-kind", "Economic total"], expense_categories),
        ("Facility expense breakdown (FCFA, not additive across periods)", ["Facility", "Paper start", "Paper end", "Digital start", "Digital end", "Evidence", "Category", "Paper cash", "Digital cash", "Difference"], facility_costs),
        ("Project financial KPIs (matching period required, documented costs only)", ["Metric", "FCFA"], financial),
        ("Facility cash comparisons (FCFA, not additive)", ["Digital end", "Facility", "Evidence", "Paper visits", "Digital visits", "Paper cash", "Digital cash", "Gross difference", "New digital cost", "Paid subscription", "Actual net savings", "Proposed subscription", "Modeled net savings", "Paper / visit", "Digital / visit", "Productivity value (separate)"], savings),
    ]
    return [(title, headers, [tuple(round(v, 2) if isinstance(v, float) else v for v in row) for row in rows]) for title, headers, rows in reports]


def usage(facility, start, end, is_test_data):
    if facility is None:
        return []
    visits = Visit.objects.filter(facility=facility, visit_date__date__range=(start, end),
                                  is_test_data=is_test_data, patient__is_test_data=is_test_data,
                                  patient__data_sharing_consent=True)
    patients = Patient.objects.filter(pk__in=visits.values("patient_id"))
    clinicians = [staff for staff in Staff.objects.filter(facility=facility, is_test_data=is_test_data,
                  role__in=CLINICIANS).select_related("user") if active_staff(staff.user)]
    return [
        ("Current eligible clinicians (not historical)", len(clinicians)),
        ("Visit-linked vaccination records", Vaccination.objects.filter(visit__in=visits,
            patient__is_test_data=is_test_data, patient__data_sharing_consent=True, is_test_data=is_test_data).count()),
        ("Consented documented visits", visits.count()),
        ("Unique consented patients seen", patients.count()),
        ("Prescription lines", Prescription.objects.filter(visit__in=visits, is_test_data=is_test_data).count()),
        ("Recorded lab results", LabResult.objects.filter(visit__in=visits, is_test_data=is_test_data).count()),
        ("Patients seen with verified portal", patients.filter(portal_verified_at__isnull=False).count()),
    ]
