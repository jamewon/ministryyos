"""
init_db.py  (v2)

Sets up the real schema for your church roster:
    members     — one row per person, with their group/cell, who
                  invited them (for first timers), and migration status
    attendance  — one row per person per service (Sunday or
                  Wednesday), so attendance builds up over time
                  instead of overwriting last week's data

Run with:
    python3 init_db.py

Safe to re-run any time — it only creates tables that don't exist yet,
it never deletes data.
"""

import os
import sqlite3

DB_FILE = os.environ.get("DB_PATH", "members.db")


def create_tables(cursor):
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS members (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            phone TEXT,
            group_name TEXT,        -- e.g. 'Lighthouse', 'Supernaturals'
            cell_number INTEGER,    -- e.g. 1, 2, 3
            address TEXT,
            birthday TEXT,          -- kept as raw text (formats vary a lot
                                    -- in the original notes) - clean up
                                    -- gradually in the SQLite Viewer
            first_timer INTEGER DEFAULT 0,   -- 1 = yes, 0 = no
            last_contacted_date TEXT,
            date_added TEXT DEFAULT CURRENT_DATE
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS attendance (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            member_id INTEGER NOT NULL,
            service_date TEXT NOT NULL,   -- 'YYYY-MM-DD'
            present INTEGER DEFAULT 1,    -- 1 = present, 0 = absent
            FOREIGN KEY (member_id) REFERENCES members (id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS foundation_school (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            member_id INTEGER NOT NULL UNIQUE,
            enrollment_date TEXT NOT NULL,
            teacher TEXT,                    -- NULL until assigned
            current_week INTEGER DEFAULT 0,  -- 0 to 6; classes completed so far
            status TEXT DEFAULT 'in_progress',  -- 'in_progress' | 'completed' | 'dropped'
            graduation_date TEXT,
            FOREIGN KEY (member_id) REFERENCES members (id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS foundation_school_classes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            foundation_school_id INTEGER NOT NULL,
            week_number INTEGER NOT NULL,   -- 1 to 6
            class_date TEXT NOT NULL,
            attended INTEGER DEFAULT 1,
            FOREIGN KEY (foundation_school_id) REFERENCES foundation_school (id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS contact_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            member_id INTEGER NOT NULL,
            contact_date TEXT NOT NULL,
            method TEXT,       -- 'call' | 'visit' | 'text' | 'other'
            notes TEXT,
            FOREIGN KEY (member_id) REFERENCES members (id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS departments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS department_assignments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            member_id INTEGER NOT NULL,
            department_id INTEGER NOT NULL,
            role TEXT,                          -- e.g. 'member', 'head'
            date_assigned TEXT NOT NULL,
            status TEXT DEFAULT 'active',       -- 'active' | 'former'
            FOREIGN KEY (member_id) REFERENCES members (id),
            FOREIGN KEY (department_id) REFERENCES departments (id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS member_evaluations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            member_id INTEGER NOT NULL,
            evaluation_date TEXT NOT NULL,
            evaluator TEXT,
            faithfulness INTEGER,          -- 1-5: attendance & consistency
            character INTEGER,             -- 1-5: conduct & integrity
            teachability INTEGER,          -- 1-5: receptive to correction/growth
            leadership_potential INTEGER,  -- 1-5
            availability INTEGER,          -- 1-5: willingness/capacity to serve
            notes TEXT,
            FOREIGN KEY (member_id) REFERENCES members (id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS cell_reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            web_report_id INTEGER UNIQUE,   -- the id from the hosted web app, prevents double-sync
            senior_cell_name TEXT NOT NULL,
            submitted_at TEXT,
            service_date TEXT,
            attendance_count INTEGER,
            first_timers_count INTEGER,
            offering_amount REAL,
            partnership_amount REAL,
            prayer_requests TEXT,
            victories TEXT,
            challenges TEXT,
            notes TEXT
        )
    """)

    # NOTE: unlike the local ministry-os project (which keeps finance data
    # in a separate finance.db file for an extra physical safeguard),
    # this web app keeps everything in one database, since the whole
    # app is already gated behind ADMIN_PASSWORD — the login IS the
    # security boundary here, not file separation.
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS finance_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            entry_date TEXT NOT NULL,
            category TEXT NOT NULL,     -- 'tithe' | 'offering' | 'partnership' | 'special_project' | 'other'
            amount REAL NOT NULL,
            member_id INTEGER,
            project_name TEXT,
            partnership_type TEXT,
            notes TEXT
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS projects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            budget_target REAL,
            start_date TEXT,
            status TEXT DEFAULT 'active'
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT DEFAULT 'leader',   -- 'admin' | 'leader'
            created_at TEXT
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS calendar_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            event_type TEXT,             -- e.g. 'Global Communion', 'Healing Streams', 'IPPC', 'Prayerthon', 'Other'
            event_date TEXT NOT NULL,
            prep_weeks INTEGER DEFAULT 2, -- how many weeks of lead time this needs
            notes TEXT,
            status TEXT DEFAULT 'upcoming'  -- 'upcoming' | 'done' | 'cancelled'
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS media_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            content_type TEXT NOT NULL,     -- 'video' | 'quote' | 'graphic' | 'social_post' | 'other'
            stage TEXT DEFAULT 'idea',      -- 'idea' | 'recording' | 'editing' | 'graphics' | 'ready' | 'published'
            service_date TEXT,               -- for quotes: which service this is from (drives the 24h deadline)
            target_publish_date TEXT,
            published_date TEXT,
            platform TEXT,                   -- e.g. YouTube, Instagram, Facebook
            assigned_to TEXT,
            notes TEXT,
            created_date TEXT
        )
    """)


def migrate_columns(cursor):
    """Adds new columns to an already-existing members.db without
    touching any existing data. Safe to run repeatedly."""
    cursor.execute("PRAGMA table_info(members)")
    existing_columns = {row[1] for row in cursor.fetchall()}

    # Defensive: these should always exist from create_tables(), but if an
    # older or mismatched version of this file ever created the table
    # without them, add them now rather than crash every page load.
    if "date_added" not in existing_columns:
        cursor.execute("ALTER TABLE members ADD COLUMN date_added TEXT")
    if "last_contacted_date" not in existing_columns:
        cursor.execute("ALTER TABLE members ADD COLUMN last_contacted_date TEXT")
    if "first_timer" not in existing_columns:
        cursor.execute("ALTER TABLE members ADD COLUMN first_timer INTEGER DEFAULT 0")

    if "member_category" not in existing_columns:
        # 'first_timer' | 'returning_member' | 'existing_omitted' | NULL (unknown/legacy)
        cursor.execute("ALTER TABLE members ADD COLUMN member_category TEXT")

    if "photo_path" not in existing_columns:
        cursor.execute("ALTER TABLE members ADD COLUMN photo_path TEXT")

    if "invited_by_member_id" not in existing_columns:
        # Who invited this first timer — usually a member of a specific
        # cell. Drives the Wednesday-attendance migration rule.
        cursor.execute("ALTER TABLE members ADD COLUMN invited_by_member_id INTEGER")

    if "migrated_date" not in existing_columns:
        # Set once a first timer has been formally migrated into a
        # cell (their inviter's, or a special-request override).
        # NULL means: still provisional, not yet migrated.
        cursor.execute("ALTER TABLE members ADD COLUMN migrated_date TEXT")

    cursor.execute("PRAGMA table_info(attendance)")
    attendance_columns = {row[1] for row in cursor.fetchall()}
    if "service_type" not in attendance_columns:
        # 'sunday' | 'wednesday'. Backfill existing rows as 'sunday'
        # since that's all this project tracked before.
        cursor.execute("ALTER TABLE attendance ADD COLUMN service_type TEXT")
        cursor.execute("UPDATE attendance SET service_type = 'sunday' WHERE service_type IS NULL")


    cursor.execute("PRAGMA table_info(calendar_events)")
    calendar_columns = {row[1] for row in cursor.fetchall()}
    if "priority" not in calendar_columns:
        cursor.execute("ALTER TABLE calendar_events ADD COLUMN priority TEXT DEFAULT 'medium'")
    if "mobilization_notes" not in calendar_columns:
        cursor.execute("ALTER TABLE calendar_events ADD COLUMN mobilization_notes TEXT")
    if "personal_prep_notes" not in calendar_columns:
        cursor.execute("ALTER TABLE calendar_events ADD COLUMN personal_prep_notes TEXT")


    cursor.execute("PRAGMA table_info(finance_log)")
    finance_columns = {row[1] for row in cursor.fetchall()}
    if "local_finance_id" not in finance_columns:
        # Tracks the original ID from the local ministry-os project's
        # finance.db, so importing from there is idempotent (safe to
        # re-run without creating duplicate entries).
        cursor.execute("ALTER TABLE finance_log ADD COLUMN local_finance_id INTEGER")
        cursor.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_finance_log_local_id ON finance_log (local_finance_id)"
        )


DEFAULT_DEPARTMENTS = [
    "Media", "Ushering", "Choir/Music", "Sound & Technical",
    "Protocol", "Children's Church", "Follow-Up/Welfare", "Administration",
]

PARTNERSHIP_TYPES = ["Rhapsody of Realities", "Healing Streams", "InnerCity Missions", "Other"]


def seed_departments(cursor):
    cursor.execute("SELECT COUNT(*) FROM departments")
    if cursor.fetchone()[0] > 0:
        return
    for name in DEFAULT_DEPARTMENTS:
        cursor.execute("INSERT OR IGNORE INTO departments (name) VALUES (?)", (name,))


def seed_admin_user(cursor):
    """Migration path from the old single-shared-password model: if no
    users exist yet and ADMIN_PASSWORD is set, create a real 'admin'
    account with that password so existing deployments don't get
    locked out when this upgrade ships."""
    cursor.execute("SELECT COUNT(*) FROM users")
    if cursor.fetchone()[0] > 0:
        return
    admin_password = os.environ.get("ADMIN_PASSWORD")
    if not admin_password:
        return
    from werkzeug.security import generate_password_hash
    from datetime import date
    cursor.execute(
        "INSERT INTO users (username, password_hash, role, created_at) VALUES (?, ?, 'admin', ?)",
        ("admin", generate_password_hash(admin_password), date.today().isoformat()),
    )


def main():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    create_tables(cursor)
    migrate_columns(cursor)
    seed_departments(cursor)
    seed_admin_user(cursor)
    conn.commit()
    conn.close()
    print(f"Database ready at ./{DB_FILE}")


if __name__ == "__main__":
    main()
