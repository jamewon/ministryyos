"""
attendance_trends.py

A different signal from followups.py: this looks at Sunday
attendance specifically, and flags two things:

    1. Cells whose attendance has been dropping for 2+ Sundays
       running (a leadership/cell-health signal).
    2. Members who've missed 2+ Sundays in a row (an immediate
       pastoral care signal — separate from "haven't been contacted
       in 30 days", since someone could be contacted regularly by
       phone but still stop physically attending).

Run with:
    python3 attendance_trends.py

Needs at least 2-3 Sundays of data logged via mark_attendance.py to
say anything useful — it'll tell you if there isn't enough yet.
"""

import sqlite3

DB_FILE = "members.db"
LOOKBACK_WEEKS = 4          # how many recent Sundays to consider
STREAK_THRESHOLD = 2        # flag members absent this many Sundays in a row


def get_recent_dates(cursor, limit=LOOKBACK_WEEKS):
    cursor.execute("""
        SELECT DISTINCT service_date FROM attendance
        WHERE service_type = 'sunday'
        ORDER BY service_date DESC
        LIMIT ?
    """, (limit,))
    # returned newest-first; we'll want both orderings depending on use
    return [row[0] for row in cursor.fetchall()]


def cell_attendance_counts(cursor, dates):
    """Returns {(group_name, cell_number): {date: present_count}}"""
    result = {}
    for d in dates:
        cursor.execute("""
            SELECT m.group_name, m.cell_number, COUNT(*)
            FROM attendance a
            JOIN members m ON m.id = a.member_id
            WHERE a.service_date = ? AND a.present = 1 AND a.service_type = 'sunday'
            GROUP BY m.group_name, m.cell_number
        """, (d,))
        for group_name, cell_number, count in cursor.fetchall():
            key = (group_name, cell_number)
            result.setdefault(key, {})[d] = count
    return result


def find_declining_cells(cursor, dates_desc):
    """dates_desc is newest-first. Need at least 3 to call a real trend;
    with exactly 2, flag a softer 'down this week' signal."""
    counts = cell_attendance_counts(cursor, dates_desc)
    declining = []
    down_this_week = []

    if len(dates_desc) >= 3:
        newest, mid, oldest = dates_desc[0], dates_desc[1], dates_desc[2]
        for cell_key, by_date in counts.items():
            if newest in by_date and mid in by_date and oldest in by_date:
                if by_date[newest] < by_date[mid] < by_date[oldest]:
                    declining.append((cell_key, by_date[oldest], by_date[mid], by_date[newest]))
    elif len(dates_desc) == 2:
        newest, prev = dates_desc[0], dates_desc[1]
        for cell_key, by_date in counts.items():
            if newest in by_date and prev in by_date and by_date[newest] < by_date[prev]:
                down_this_week.append((cell_key, by_date[prev], by_date[newest]))

    return declining, down_this_week


def find_absence_streaks(cursor, dates_desc, threshold=STREAK_THRESHOLD):
    cursor.execute("SELECT id, name, group_name, cell_number FROM members")
    all_members = cursor.fetchall()

    flagged = []
    for member_id, name, group_name, cell_number in all_members:
        cursor.execute("""
            SELECT service_date, present FROM attendance
            WHERE member_id = ? AND service_type = 'sunday'
            ORDER BY service_date DESC
            LIMIT ?
        """, (member_id, len(dates_desc)))
        records = cursor.fetchall()

        if len(records) < threshold:
            continue  # not enough history yet to call a streak

        streak = 0
        for _, present in records:
            if present == 0:
                streak += 1
            else:
                break

        if streak >= threshold:
            flagged.append((name, group_name, cell_number, streak))

    return flagged


def main():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()

    dates_desc = get_recent_dates(cursor)

    if len(dates_desc) < 2:
        print("Not enough Sundays logged yet to spot trends (need at least 2).")
        print("Keep using mark_attendance.py each week, then run this again.")
        conn.close()
        return

    print(f"Looking at the last {len(dates_desc)} Sunday(s): {', '.join(dates_desc)}\n")

    declining, down_this_week = find_declining_cells(cursor, dates_desc)

    print("=== Cell attendance trend ===")
    if declining:
        for (group_name, cell_number), oldest_c, mid_c, newest_c in declining:
            print(f"  \u26a0 {group_name} Cell {cell_number}: declining 2 weeks running "
                  f"({oldest_c} -> {mid_c} -> {newest_c})")
    elif down_this_week:
        for (group_name, cell_number), prev_c, newest_c in down_this_week:
            print(f"  \u2193 {group_name} Cell {cell_number}: down this week ({prev_c} -> {newest_c})")
    else:
        print("  No cells showing a decline right now.")

    print("\n=== Members who missed 2+ Sundays in a row ===")
    streaks = find_absence_streaks(cursor, dates_desc)
    if streaks:
        for name, group_name, cell_number, streak in streaks:
            print(f"  {name} — {group_name or '?'} Cell {cell_number or '?'} — absent {streak} Sundays in a row")
    else:
        print("  Nobody currently on a 2+ week absence streak.")

    conn.close()


if __name__ == "__main__":
    main()
