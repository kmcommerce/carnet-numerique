"""Clinical dates refer to completed events, not future appointments or expiry dates."""
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.utils import timezone

from common.i18n import t

CLOCK_TOLERANCE = timedelta(minutes=15)


def validate_not_future_date(value):
    if value is not None and value > timezone.localdate():
        raise ValidationError(t("err.future_date"), code="future_date")


def validate_completed_datetime(value):
    if value is None:
        return
    if timezone.is_naive(value):
        value = timezone.make_aware(value, timezone.get_default_timezone())
    if value > timezone.now() + CLOCK_TOLERANCE:
        raise ValidationError(t("err.future_datetime"), code="future_datetime")


def max_completed_datetime():
    return timezone.localtime(timezone.now() + CLOCK_TOLERANCE).strftime("%Y-%m-%dT%H:%M")
