"""
view_roster.py

Quick ways to look at the roster without opening the SQLite Viewer.

Run with:
    python3 view_roster.py            -> shows counts per group/cell
    python3 view_roster.py Lighthouse -> lists everyone in that group
    python3 view_roster.py search Joy -> searches names for "Joy"
"""

import sqlite3
import sys

DB_FILE = "members.db"


def show_summary(cursor):
    cursor.execute("""
        SELECT group_name, cell_number, COUNT(*)
        FROM members
        GROUP BY group_name, cell_number
        ORDER BY group_name, cell_number
    """)
    rows = cursor.fetchall()
    print("Group / Cell breakdown:")
    total = 0
    for group_name, cell_number, count in rows:
        label = f"{group_name or '(no group)'} - Cell {cell_number or '?'}"
        print(f"  {label}: {count}")
        total += count
    print(f"\nTotal members: {total}")


def show_group(cursor, group_name):
    cursor.execute(
        "SELECT name, phone, cell_number, first_timer FROM members WHERE group_name = ? ORDER BY cell_number, name",
        (group_name,),
    )
    rows = cursor.fetchall()
    if not rows:
        print(f"No members found in group '{group_name}'.")
        return
    print(f"{group_name} ({len(rows)} members):")
    for name, phone, cell_number, first_timer in rows:
        tag = " [FIRST TIMER]" if first_timer else ""
        print(f"  Cell {cell_number}: {name} — {phone or 'no phone'}{tag}")


def search_name(cursor, query):
    cursor.execute(
        "SELECT name, phone, group_name, cell_number FROM members WHERE name LIKE ? ORDER BY name",
        (f"%{query}%",),
    )
    rows = cursor.fetchall()
    if not rows:
        print(f"No members found matching '{query}'.")
        return
    print(f"Matches for '{query}':")
    for name, phone, group_name, cell_number in rows:
        print(f"  {name} — {phone or 'no phone'} — {group_name or '?'} Cell {cell_number or '?'}")


def main():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()

    args = sys.argv[1:]
    if not args:
        show_summary(cursor)
    elif args[0].lower() == "search" and len(args) > 1:
        search_name(cursor, " ".join(args[1:]))
    else:
        show_group(cursor, " ".join(args))

    conn.close()


if __name__ == "__main__":
    main()
