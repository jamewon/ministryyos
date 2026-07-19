"""
briefing.py

Step 4 of the Ministry OS build: combine the data from birthdays.py
and followups.py, then hand it to Claude to write an actual morning
briefing instead of a plain list.

SETUP (one-time):
    1. pip install anthropic
    2. Get an API key from https://console.anthropic.com/
    3. Set it as an environment variable so it's never typed into code:
       - Mac/Linux:   export ANTHROPIC_API_KEY="sk-ant-..."
       - Windows CMD: set ANTHROPIC_API_KEY=sk-ant-...
       - Windows PS:  $env:ANTHROPIC_API_KEY="sk-ant-..."

Run with:
    python3 briefing.py
"""

import os
import sqlite3
from datetime import date, timedelta, datetime

import anthropic

DB_FILE = "members.db"
BIRTHDAY_DAYS_AHEAD = 7
FOLLOWUP_DAYS_THRESHOLD = 30


def get_upcoming_birthdays(cursor, days_ahead=BIRTHDAY_DAYS_AHEAD):
    today = date.today()
    upcoming_dates = [
        (today + timedelta(days=i)).strftime("%m-%d")
        for i in range(days_ahead + 1)
    ]
    cursor.execute("SELECT name, phone, birthday FROM members")
    rows = cursor.fetchall()
    return [row for row in rows if row[2] in upcoming_dates]


def get_overdue_followups(cursor, days_threshold=FOLLOWUP_DAYS_THRESHOLD):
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


def build_raw_summary(birthdays, followups):
    lines = ["BIRTHDAYS THIS WEEK:"]
    if birthdays:
        for name, phone, bday in birthdays:
            lines.append(f"- {name} ({bday}), phone {phone}")
    else:
        lines.append("- none")

    lines.append("")
    lines.append("OVERDUE FOLLOW-UPS (30+ days since last contact):")
    if followups:
        for name, phone, last_contacted in followups:
            lines.append(f"- {name}, last contacted {last_contacted}, phone {phone}")
    else:
        lines.append("- none")

    return "\n".join(lines)


def generate_briefing(raw_summary):
    client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from environment

    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=500,
        messages=[
            {
                "role": "user",
                "content": (
                    "You are a Chief of Staff writing a short morning briefing "
                    "for a busy pastor. Turn the raw data below into a warm, "
                    "direct briefing with a 'Today's priorities' section and "
                    "a 'People to reach out to' section. Keep it under 150 words.\n\n"
                    f"{raw_summary}"
                ),
            }
        ],
    )
    return message.content[0].text


def main():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()

    birthdays = get_upcoming_birthdays(cursor)
    followups = get_overdue_followups(cursor)
    conn.close()

    raw_summary = build_raw_summary(birthdays, followups)
    print("--- Raw data pulled from database ---")
    print(raw_summary)
    print()

    print("--- Claude's written briefing ---")
    briefing = generate_briefing(raw_summary)
    print(briefing)


if __name__ == "__main__":
    main()
