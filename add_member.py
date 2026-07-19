"""
add_member.py

Your "add more" button. Run this any time someone new joins, a first
timer gives their details, or you just want to fix up the roster.

Run with:
    python3 add_member.py

It asks a few questions, then saves the person straight into
members.db. Press Enter on any question to leave it blank — nothing
is required except the name.
"""

import sqlite3
from datetime import date

DB_FILE = "members.db"


def ask(prompt, required=False):
    while True:
        value = input(prompt).strip()
        if value or not required:
            return value or None
        print("  (this one's required, try again)")


def ask_yes_no(prompt):
    value = input(prompt + " (y/n): ").strip().lower()
    return 1 if value.startswith("y") else 0


def show_groups(cursor):
    cursor.execute("SELECT DISTINCT group_name FROM members WHERE group_name IS NOT NULL ORDER BY group_name")
    groups = [row[0] for row in cursor.fetchall()]
    if groups:
        print("Existing groups: " + ", ".join(groups))


def main():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()

    print("=== Add a new member ===\n")

    name = ask("Full name: ", required=True)
    phone = ask("Phone number (or Enter to skip): ")

    show_groups(cursor)
    group_name = ask("Group (e.g. Lighthouse, Supernaturals) or Enter to skip: ")

    cell_number = None
    if group_name:
        cell_input = ask("Cell number within that group (or Enter to skip): ")
        if cell_input:
            try:
                cell_number = int(cell_input)
            except ValueError:
                print("  (not a number, leaving cell blank)")

    address = ask("Address (or Enter to skip): ")
    birthday = ask("Birthday, any format e.g. 'March 5th' (or Enter to skip): ")
    first_timer = ask_yes_no("Is this a first timer?")
    mark_present_today = ask_yes_no("Mark them present at today's service?")

    cursor.execute(
        """INSERT INTO members
           (name, phone, group_name, cell_number, address, birthday, first_timer, date_added)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (name, phone, group_name, cell_number, address, birthday, first_timer, date.today().isoformat()),
    )
    member_id = cursor.lastrowid

    if mark_present_today:
        cursor.execute(
            "INSERT INTO attendance (member_id, service_date, present) VALUES (?, ?, 1)",
            (member_id, date.today().isoformat()),
        )

    conn.commit()
    conn.close()

    print(f"\nSaved {name} to the roster (member id {member_id}).")


if __name__ == "__main__":
    main()
