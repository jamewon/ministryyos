"""
leadership_lib.py

Shared metrics for Leadership Intelligence, computed per cell (and
rolled up per Senior Cell / group). Built only from data this project
actually tracks — attendance, first-timer retention, follow-up
contact, Foundation School, and numerical strength (member count vs.
target: 25 per cell, 60 per Senior Cell) — rather than metrics like
"media productivity" or "report submission rate" that don't have a
real data source yet.
"""

from datetime import date, datetime


def get_all_cells(cursor):
    cursor.execute("""
        SELECT DISTINCT group_name, cell_number FROM members
        WHERE group_name IS NOT NULL
        ORDER BY group_name, cell_number
    """)
    return cursor.fetchall()


def get_all_senior_cells(cursor):
    cursor.execute("""
        SELECT DISTINCT group_name FROM members
        WHERE group_name IS NOT NULL
        ORDER BY group_name
    """)
    return [row[0] for row in cursor.fetchall()]


def cell_member_ids(cursor, group_name, cell_number=None):
    """cell_number=None aggregates every cell under this Senior Cell (group)."""
    if cell_number is None:
        cursor.execute("SELECT id FROM members WHERE group_name = ?", (group_name,))
    else:
        cursor.execute(
            "SELECT id FROM members WHERE group_name = ? AND cell_number = ?",
            (group_name, cell_number),
        )
    return [row[0] for row in cursor.fetchall()]


def cell_attendance_rate(cursor, group_name, cell_number, service_date):
    """Present / total for this cell (or whole Senior Cell if
    cell_number is None) on a given Sunday. Returns None if no
    attendance was logged for that date at all."""
    member_ids = cell_member_ids(cursor, group_name, cell_number)
    if not member_ids:
        return None
    placeholders = ",".join("?" * len(member_ids))
    cursor.execute(f"""
        SELECT COUNT(*), SUM(present) FROM attendance
        WHERE service_date = ? AND service_type = 'sunday' AND member_id IN ({placeholders})
    """, [service_date] + member_ids)
    total, present = cursor.fetchone()
    if not total:
        return None
    return (present or 0) / total


def cell_first_timer_retention(cursor, group_name, cell_number=None):
    """Of everyone CURRENTLY in this cell (or Senior Cell) who was
    ever a first timer, what fraction are still attending as of the
    most recent Sunday? Returns (still_coming, judgeable_first_timers).

    First-timers whose FIRST attendance IS the most recent Sunday are
    excluded from the denominator entirely — there's been no second
    week yet to judge whether they returned, so counting them would
    trivially inflate retention to 100% during their debut week."""
    if cell_number is None:
        cursor.execute(
            "SELECT id FROM members WHERE group_name = ? AND first_timer = 1", (group_name,)
        )
    else:
        cursor.execute(
            "SELECT id FROM members WHERE group_name = ? AND cell_number = ? AND first_timer = 1",
            (group_name, cell_number),
        )
    first_timer_ids = [row[0] for row in cursor.fetchall()]
    if not first_timer_ids:
        return 0, 0

    cursor.execute("SELECT MAX(service_date) FROM attendance WHERE service_type = 'sunday'")
    most_recent = cursor.fetchone()[0]
    if not most_recent:
        return 0, 0

    still_coming = 0
    judgeable = 0
    for member_id in first_timer_ids:
        cursor.execute(
            "SELECT MIN(service_date) FROM attendance WHERE member_id = ? AND present = 1 AND service_type = 'sunday'",
            (member_id,),
        )
        first_date_row = cursor.fetchone()
        first_date = first_date_row[0] if first_date_row else None
        if not first_date or first_date == most_recent:
            continue  # too soon to judge — their debut IS the most recent Sunday

        judgeable += 1
        cursor.execute(
            "SELECT present FROM attendance WHERE member_id = ? AND service_date = ? AND service_type = 'sunday'",
            (member_id, most_recent),
        )
        row = cursor.fetchone()
        if row is None:
            judgeable -= 1  # no attendance data entered yet for this person on this date — skip, don't guess
            continue
        if row[0] == 1:
            still_coming += 1

    return still_coming, judgeable


def cell_followup_rate(cursor, group_name, cell_number=None, days_threshold=30):
    """Fraction of this cell's (or Senior Cell's) members contacted
    within the threshold."""
    if cell_number is None:
        cursor.execute("SELECT last_contacted_date FROM members WHERE group_name = ?", (group_name,))
    else:
        cursor.execute(
            "SELECT last_contacted_date FROM members WHERE group_name = ? AND cell_number = ?",
            (group_name, cell_number),
        )
    rows = cursor.fetchall()
    if not rows:
        return None

    today = date.today()
    contacted = 0
    for (last_contacted,) in rows:
        if not last_contacted:
            continue
        try:
            last_date = datetime.strptime(last_contacted, "%Y-%m-%d").date()
        except ValueError:
            continue
        if (today - last_date).days <= days_threshold:
            contacted += 1

    return contacted / len(rows)


CELL_TARGET_SIZE = 25          # each cell's numerical strength target
SENIOR_CELL_TARGET_SIZE = 60   # each Senior Cell's numerical strength target


def cell_numerical_strength(cursor, group_name, cell_number=None):
    """Current member count vs. target, for a cell or whole Senior Cell.
    Returns (current_count, target, pct_of_target — capped at 100%)."""
    member_ids = cell_member_ids(cursor, group_name, cell_number)
    current = len(member_ids)
    target = SENIOR_CELL_TARGET_SIZE if cell_number is None else CELL_TARGET_SIZE
    pct = min(1.0, current / target) if target else 0
    return current, target, pct


def compute_scorecard(cursor, group_name, cell_number, most_recent_date):
    """Combines whatever metrics have real data into a weighted 0-100
    score. Metrics with no underlying data (e.g. a cell with no
    Foundation School history yet) are excluded rather than counted
    as zero, so a cell isn't penalized for a metric that simply
    doesn't apply yet."""
    metrics = {}
    weights = {}
    detail = {}

    attendance = cell_attendance_rate(cursor, group_name, cell_number, most_recent_date)
    if attendance is not None:
        metrics["attendance"] = attendance
        weights["attendance"] = 25

    still_coming, ever_ft = cell_first_timer_retention(cursor, group_name, cell_number)
    if ever_ft > 0:
        metrics["retention"] = still_coming / ever_ft
        weights["retention"] = 15
        detail["retention"] = (still_coming, ever_ft)

    followup = cell_followup_rate(cursor, group_name, cell_number)
    if followup is not None:
        metrics["followup"] = followup
        weights["followup"] = 20

    completed, ever_enrolled = cell_foundation_school_rate(cursor, group_name, cell_number)
    if ever_enrolled > 0:
        metrics["foundation_school"] = completed / ever_enrolled
        weights["foundation_school"] = 20
        detail["foundation_school"] = (completed, ever_enrolled)

    current_size, target_size, strength_pct = cell_numerical_strength(cursor, group_name, cell_number)
    metrics["numerical_strength"] = strength_pct
    weights["numerical_strength"] = 20
    detail["numerical_strength"] = (current_size, target_size)

    if not weights:
        return None  # no data at all for this cell yet

    total_weight = sum(weights.values())
    score = sum(metrics[k] * weights[k] for k in metrics) / total_weight * 100

    if score >= 75:
        tier = "Healthy"
    elif score >= 50:
        tier = "Watch"
    else:
        tier = "At Risk"

    flags = []
    if "attendance" in metrics and metrics["attendance"] < 0.5:
        flags.append(f"Attendance below 50% ({metrics['attendance']*100:.0f}%)")
    if "retention" in metrics and metrics["retention"] < 0.5:
        sc, ft = detail["retention"]
        flags.append(f"First-timer retention below 50% ({sc}/{ft} still coming)")
    if "followup" in metrics and metrics["followup"] < 0.5:
        flags.append(f"Under half the cell contacted in the last 30 days ({metrics['followup']*100:.0f}%)")
    if "foundation_school" in metrics and metrics["foundation_school"] < 0.5:
        c, e = detail["foundation_school"]
        flags.append(f"Foundation School completion below 50% ({c}/{e})")
    if metrics["numerical_strength"] < 0.5:
        c, t = detail["numerical_strength"]
        flags.append(f"Numerical strength below 50% of target ({c}/{t})")

    return {
        "metrics": metrics,
        "weights": weights,
        "score": score,
        "tier": tier,
        "flags": flags,
    }


def cell_foundation_school_rate(cursor, group_name, cell_number=None):
    """Of everyone from this cell (or Senior Cell) ever enrolled in
    Foundation School, what fraction completed? Returns
    (completed, ever_enrolled)."""
    if cell_number is None:
        cursor.execute("""
            SELECT fs.status
            FROM foundation_school fs
            JOIN members m ON m.id = fs.member_id
            WHERE m.group_name = ?
        """, (group_name,))
    else:
        cursor.execute("""
            SELECT fs.status
            FROM foundation_school fs
            JOIN members m ON m.id = fs.member_id
            WHERE m.group_name = ? AND m.cell_number = ?
        """, (group_name, cell_number))
    rows = cursor.fetchall()
    if not rows:
        return 0, 0
    completed = sum(1 for (status,) in rows if status == "completed")
    return completed, len(rows)
