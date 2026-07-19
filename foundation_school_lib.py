"""
foundation_school_lib.py

Shared logic for enrolling someone in Foundation School. Imported by
add_member.py and backfill_foundation_school.py so there's only one
place that defines what "enrolled" means.
"""

from datetime import date

TOTAL_WEEKS = 6


def is_enrolled(cursor, member_id):
    cursor.execute("SELECT id FROM foundation_school WHERE member_id = ?", (member_id,))
    return cursor.fetchone() is not None


def enroll(cursor, member_id, enrollment_date=None):
    """Creates a Foundation School record for this member, if they
    don't already have one. Returns the foundation_school row id."""
    if is_enrolled(cursor, member_id):
        cursor.execute("SELECT id FROM foundation_school WHERE member_id = ?", (member_id,))
        return cursor.fetchone()[0]

    enrollment_date = enrollment_date or date.today().isoformat()
    cursor.execute(
        """INSERT INTO foundation_school (member_id, enrollment_date, current_week, status)
           VALUES (?, ?, 0, 'in_progress')""",
        (member_id, enrollment_date),
    )
    return cursor.lastrowid
