"""
birthdays.py

Step 3 of the Ministry OS build: read from the database and print
something useful — upcoming birthdays in the next 7 days.

Run with:
    python3 birthdays.py

Make sure you've run init_db.py at least once first.
"""

import sqlite3
from datetime import date, timedelta

DB_FILE = "members.db"
DAYS_AHEAD = 7


def get_upcoming_birthdays(cursor, days_ahead=DAYS_AHEAD):
    today = date.today()
    upcoming_dates = [
        (today + timedelta(days=i)).strftime("%m-%d")
        for i in range(days_ahead + 1)
    ]

    cursor.execute("SELECT name, phone, birthday FROM members")
    rows = cursor.fetchall()

    matches = [row for row in rows if row[2] in upcoming_dates]
    return matches


def main():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()

    upcoming = get_upcoming_birthdays(cursor)

    if not upcoming:
        print("No birthdays in the next 7 days.")
    else:
        print(f"Birthdays in the next {DAYS_AHEAD} days:")
        for name, phone, birthday in upcoming:
            print(f"  - {name} ({birthday}) — {phone}")

    conn.close()


if __name__ == "__main__":
    main()
