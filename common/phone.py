"""
Cameroon phone number normalization.

Local format: 6XXXXXXXX (9 digits, starts with 6)
International: +237 6XXXXXXXX (12 digits + '+' prefix)

We store the canonical 9-digit form, and display in spaced local form.
Non-Cameroon numbers (e.g. +33..., +1...) are stored as-is.
"""


def normalize_phone(raw):
    """Return a canonical phone string, or '' if empty/invalid."""
    if not raw:
        return ""
    s = str(raw).strip()
    if not s:
        return ""

    # Detect if it's clearly Cameroon by length/prefix
    digits = "".join(ch for ch in s if ch.isdigit())

    # Case: "237677112233" (12 digits, starts with 237) -> strip 237
    if len(digits) == 12 and digits.startswith("237"):
        return digits[3:]

    # Case: "0677112233" (10 digits, starts with 0) -> strip leading 0
    if len(digits) == 10 and digits.startswith("0"):
        return digits[1:]

    # Case: "677112233" (9 digits, starts with 6) -> already canonical
    if len(digits) == 9 and digits.startswith("6"):
        return digits

    # Foreign number: keep the original (with + if present), but strip whitespace
    return s


def format_phone_for_display(canonical):
    """Pretty-print a canonical phone for Cameroonian readers."""
    if not canonical:
        return ""
    # Canonical 9-digit form: 677112233 -> 677 11 22 33
    if len(canonical) == 9 and canonical.isdigit() and canonical.startswith("6"):
        return f"{canonical[:3]} {canonical[3:5]} {canonical[5:7]} {canonical[7:]}"
    return canonical
