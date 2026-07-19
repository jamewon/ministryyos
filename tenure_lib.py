"""
tenure_lib.py

Shared "how long has this person been in church" calculation.
"""

from datetime import date, datetime


def tenure_years_months(date_added):
    """Returns (years, months) since date_added, or None if unparseable."""
    if not date_added:
        return None
    try:
        added = datetime.strptime(date_added, "%Y-%m-%d").date()
    except ValueError:
        return None
    today = date.today()
    total_months = (today.year - added.year) * 12 + (today.month - added.month)
    if today.day < added.day:
        total_months -= 1
    total_months = max(total_months, 0)
    return divmod(total_months, 12)


def tenure_string(date_added):
    result = tenure_years_months(date_added)
    if result is None:
        return "unknown"
    years, months = result
    parts = []
    if years:
        parts.append(f"{years} year{'s' if years != 1 else ''}")
    if months or not years:
        parts.append(f"{months} month{'s' if months != 1 else ''}")
    return ", ".join(parts)
