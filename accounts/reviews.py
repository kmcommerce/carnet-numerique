from accounts.models import CredentialReview

def record_review(staff, actor, decision, reason, reference=""):
    return CredentialReview.objects.create(
        staff=staff, actor=actor, decision=decision, reason=reason[:500], reference=reference[:200],
        role=staff.role, credential_number=staff.credential_number, credential_authority=staff.credential_authority,
        expires_on=staff.credential_expires_on, review_due=staff.credential_review_due,
    )
