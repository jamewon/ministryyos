"""
followups.py

Same pattern as birthdays.py, different question: who haven't I
contacted in a while?

Run with:
    python3 followups.py
"""

import sqlite3
from datetime import date, datetime

DB_FILE = "members.db"
DAYS_THRESHOLD = 30


def get_overdue_followups(cursor, days_threshold=DAYS_THRESHOLD):
    cursor.execute("SELECT name, phone, last_contacted_date FROM members")
    rows = cursor.fetchall()

    today = date.today()
    overdue = []
    for name, phone, last_contacted in rows:
        if not last_contacted:
            overdue.append((name, phone, "never recorded"))
            continue
        last_date = datetime.strptime(last_contacted, "%Y-%m-%d").date()
        days_since = (today - last_date).days
        if days_since >= days_threshold:
            overdue.append((name, phone, f"{days_since} days ago"))

    return overdue


def main():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()

    overdue = get_overdue_followups(cursor)

    if not overdue:
        print(f"No one is overdue for contact ({DAYS_THRESHOLD}+ days).")
    else:
        print(f"Overdue for follow-up ({DAYS_THRESHOLD}+ days since last contact):")
        for name, phone, last_contacted in overdue:
            print(f"  - {name} — last contacted {last_contacted} — {phone}")

    conn.close()


if __name__ == "__main__":
    main()
