"""
app.py

Ministry OS — Web (Phase 1)

The hosted version of the core, day-to-day tools: log in from any
device, search/view members, add new members (first timer / returning
/ existing-omitted), and mark Sunday or Wednesday attendance — all
without needing your PC.

NOT in this phase (still local-only for now): Financial Dashboard,
Foundation School weekly class tracking, Leadership Intelligence
scorecards, evaluations/nominations, the Cell Reporting web app. See
README.md for the phased plan.

Run locally with:
    python3 app.py
See README.md for Render deployment.
"""

import os
import secrets
import sqlite3
from datetime import date, datetime, timedelta
from functools import wraps

import requests
from flask import Flask, request, render_template, redirect, url_for, session, g, flash
from werkzeug.security import generate_password_hash, check_password_hash

from init_db import main as init_db_main, DB_FILE, PARTNERSHIP_TYPES
from tenure_lib import tenure_string
from foundation_school_lib import TOTAL_WEEKS, enroll, is_enrolled
from leadership_lib import (
    get_all_cells, get_all_senior_cells, compute_scorecard,
    cell_numerical_strength, CELL_TARGET_SIZE, SENIOR_CELL_TARGET_SIZE,
)
from attendance_trends_lib import get_recent_dates, find_declining_cells, find_absence_streaks

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")
CRON_SECRET = os.environ.get("CRON_SECRET", "")

ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "changeme")
SECRET_KEY = os.environ.get("FLASK_SECRET_KEY", secrets.token_hex(32))
BIRTHDAY_DAYS_AHEAD = 7
FOLLOWUP_DAYS_THRESHOLD = 30

app = Flask(__name__)
app.secret_key = SECRET_KEY


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_FILE)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login"))
        if session.get("role") != "admin":
            flash("That page needs an admin account.")
            return redirect(url_for("dashboard"))
        return view(*args, **kwargs)
    return wrapped


# ---------- Auth ----------

@app.route("/health")
def health():
    return {"status": "ok"}, 200


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        db = get_db()
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = db.execute("SELECT id, password_hash, role FROM users WHERE username = ?", (username,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            session["username"] = username
            session["role"] = user["role"]
            return redirect(url_for("dashboard"))
        flash("Incorrect username or password.")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/")
def index():
    return redirect(url_for("dashboard") if session.get("user_id") else url_for("login"))


# ---------- User management (admin only) ----------

@app.route("/users")
@admin_required
def users():
    db = get_db()
    rows = db.execute("SELECT id, username, role, created_at FROM users ORDER BY username").fetchall()
    return render_template("users.html", users=rows)


@app.route("/users/add", methods=["POST"])
@admin_required
def add_user():
    db = get_db()
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")
    role = request.form.get("role", "leader")

    if not username or not password:
        flash("Username and password are both required.")
        return redirect(url_for("users"))

    existing = db.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
    if existing:
        flash(f"'{username}' already exists.")
        return redirect(url_for("users"))

    db.execute(
        "INSERT INTO users (username, password_hash, role, created_at) VALUES (?, ?, ?, ?)",
        (username, generate_password_hash(password), role, date.today().isoformat()),
    )
    db.commit()
    flash(f"Added user '{username}' ({role}).")
    return redirect(url_for("users"))


@app.route("/users/<int:user_id>/delete", methods=["POST"])
@admin_required
def delete_user(user_id):
    db = get_db()
    if user_id == session.get("user_id"):
        flash("You can't delete your own account while logged in as it.")
        return redirect(url_for("users"))
    db.execute("DELETE FROM users WHERE id = ?", (user_id,))
    db.commit()
    flash("User removed.")
    return redirect(url_for("users"))


# ---------- Dashboard ----------

@app.route("/dashboard")
@login_required
def dashboard():
    db = get_db()
    today = date.today()

    upcoming_dates = [
        (today + timedelta(days=i)).strftime("%m-%d")
        for i in range(BIRTHDAY_DAYS_AHEAD + 1)
    ]
    all_members = db.execute("SELECT name, phone, birthday, date_added FROM members").fetchall()
    birthdays = [m for m in all_members if m["birthday"] in upcoming_dates]

    followups = []
    for m in db.execute("SELECT name, phone, last_contacted_date FROM members").fetchall():
        if not m["last_contacted_date"]:
            followups.append(m)
            continue
        try:
            last_date = datetime.strptime(m["last_contacted_date"], "%Y-%m-%d").date()
            if (today - last_date).days >= FOLLOWUP_DAYS_THRESHOLD:
                followups.append(m)
        except ValueError:
            continue

    total_members = db.execute("SELECT COUNT(*) c FROM members").fetchone()["c"]
    first_timers_pending = db.execute(
        "SELECT COUNT(*) c FROM members WHERE first_timer = 1 AND migrated_date IS NULL"
    ).fetchone()["c"]

    return render_template(
        "dashboard.html",
        birthdays=birthdays[:10],
        followups_count=len(followups),
        total_members=total_members,
        first_timers_pending=first_timers_pending,
        today=today.isoformat(),
    )


# ---------- Member search / profile ----------

@app.route("/members", methods=["GET"])
@login_required
def member_search():
    db = get_db()
    query = request.args.get("q", "").strip()
    results = []
    if query:
        results = db.execute(
            "SELECT id, name, group_name, cell_number, phone FROM members WHERE name LIKE ? ORDER BY name",
            (f"%{query}%",),
        ).fetchall()
    return render_template("member_search.html", results=results, query=query)


@app.route("/members/<int:member_id>")
@login_required
def member_profile(member_id):
    db = get_db()
    member = db.execute("SELECT * FROM members WHERE id = ?", (member_id,)).fetchone()
    if not member:
        return "Member not found", 404

    inviter = None
    if member["invited_by_member_id"]:
        inviter = db.execute(
            "SELECT name FROM members WHERE id = ?", (member["invited_by_member_id"],)
        ).fetchone()

    attendance_summary = db.execute("""
        SELECT service_type, COUNT(*) total, SUM(present) present
        FROM attendance WHERE member_id = ? GROUP BY service_type
    """, (member_id,)).fetchall()

    fs = db.execute(
        "SELECT * FROM foundation_school WHERE member_id = ?", (member_id,)
    ).fetchone()

    return render_template(
        "member_profile.html",
        member=member,
        inviter=inviter,
        attendance_summary=attendance_summary,
        fs=fs,
        tenure=tenure_string(member["date_added"]),
    )


# ---------- Add member ----------

@app.route("/members/add", methods=["GET", "POST"])
@login_required
def add_member():
    db = get_db()

    if request.method == "POST":
        category = request.form.get("category")
        name = request.form.get("name", "").strip()
        if not name:
            flash("Name is required.")
            return redirect(url_for("add_member"))

        phone = request.form.get("phone") or None
        group_name = request.form.get("group_name") or None
        cell_number = request.form.get("cell_number") or None
        cell_number = int(cell_number) if cell_number and cell_number.isdigit() else None
        address = request.form.get("address") or None
        birthday = request.form.get("birthday") or None
        mark_present = request.form.get("mark_present") == "on"
        service_type = request.form.get("service_type", "sunday")

        if category == "first_timer":
            invited_by_id = request.form.get("invited_by_id") or None
            invited_by_id = int(invited_by_id) if invited_by_id else None
            cursor = db.execute("""
                INSERT INTO members (name, phone, group_name, cell_number, address, birthday,
                                      first_timer, member_category, invited_by_member_id, date_added)
                VALUES (?, ?, ?, ?, ?, ?, 1, 'first_timer', ?, ?)
            """, (name, phone, group_name, cell_number, address, birthday,
                  invited_by_id, date.today().isoformat()))
            member_id = cursor.lastrowid
            db.execute(
                "INSERT INTO foundation_school (member_id, enrollment_date, current_week, status) VALUES (?, ?, 0, 'in_progress')",
                (member_id, date.today().isoformat()),
            )
        else:
            member_category = "existing_omitted" if category == "existing_omitted" else "returning_member"
            cursor = db.execute("""
                INSERT INTO members (name, phone, group_name, cell_number, address, birthday,
                                      first_timer, member_category, date_added)
                VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?)
            """, (name, phone, group_name, cell_number, address, birthday,
                  member_category, date.today().isoformat()))
            member_id = cursor.lastrowid

        if mark_present:
            db.execute(
                "INSERT INTO attendance (member_id, service_date, present, service_type) VALUES (?, ?, 1, ?)",
                (member_id, date.today().isoformat(), service_type),
            )

        db.commit()
        flash(f"Saved {name}.")
        return redirect(url_for("member_profile", member_id=member_id))

    groups = [row["group_name"] for row in db.execute(
        "SELECT DISTINCT group_name FROM members WHERE group_name IS NOT NULL ORDER BY group_name"
    ).fetchall()]
    return render_template("add_member.html", groups=groups, today=date.today().isoformat())


@app.route("/api/member_search")
@login_required
def api_member_search():
    """Used by the 'who invited them' lookup on the add-member form."""
    db = get_db()
    q = request.args.get("q", "").strip()
    if len(q) < 2:
        return {"results": []}
    rows = db.execute(
        "SELECT id, name, group_name, cell_number FROM members WHERE name LIKE ? ORDER BY name LIMIT 10",
        (f"%{q}%",),
    ).fetchall()
    return {"results": [dict(r) for r in rows]}


# ---------- Mark attendance ----------

@app.route("/attendance", methods=["GET", "POST"])
@login_required
def mark_attendance():
    db = get_db()

    if request.method == "POST":
        service_date = request.form.get("service_date") or date.today().isoformat()
        service_type = request.form.get("service_type", "sunday")
        present_ids = set(int(x) for x in request.form.getlist("present"))

        members = db.execute("SELECT id FROM members").fetchall()
        for m in members:
            present = 1 if m["id"] in present_ids else 0
            existing = db.execute(
                "SELECT id FROM attendance WHERE member_id = ? AND service_date = ? AND service_type = ?",
                (m["id"], service_date, service_type),
            ).fetchone()
            if existing:
                db.execute("UPDATE attendance SET present = ? WHERE id = ?", (present, existing["id"]))
            else:
                db.execute(
                    "INSERT INTO attendance (member_id, service_date, present, service_type) VALUES (?, ?, ?, ?)",
                    (m["id"], service_date, present, service_type),
                )
        db.commit()
        flash(f"Attendance saved for {service_date} ({service_type}): {len(present_ids)} present.")
        return redirect(url_for("dashboard"))

    service_type = request.args.get("service_type", "sunday")
    service_date = request.args.get("service_date", date.today().isoformat())

    members = db.execute(
        "SELECT id, name, group_name, cell_number FROM members ORDER BY group_name, cell_number, name"
    ).fetchall()

    existing_presence = {}
    for row in db.execute(
        "SELECT member_id, present FROM attendance WHERE service_date = ? AND service_type = ?",
        (service_date, service_type),
    ).fetchall():
        existing_presence[row["member_id"]] = row["present"]

    default_present = service_type == "sunday"

    groups = {}
    for m in members:
        key = (m["group_name"] or "(no group)", m["cell_number"] or 0)
        groups.setdefault(key, []).append({
            "id": m["id"],
            "name": m["name"],
            "checked": existing_presence.get(m["id"], 1 if default_present else 0) == 1,
        })

    return render_template(
        "mark_attendance.html",
        groups=groups,
        service_type=service_type,
        service_date=service_date,
        total_members=len(members),
    )


# ---------- Contact logging ----------

@app.route("/members/<int:member_id>/contact", methods=["GET", "POST"])
@login_required
def log_contact(member_id):
    db = get_db()
    member = db.execute("SELECT id, name FROM members WHERE id = ?", (member_id,)).fetchone()
    if not member:
        return "Member not found", 404

    if request.method == "POST":
        contact_date = request.form.get("contact_date") or date.today().isoformat()
        method = request.form.get("method") or None
        notes = request.form.get("notes", "").strip() or None

        db.execute(
            "INSERT INTO contact_log (member_id, contact_date, method, notes) VALUES (?, ?, ?, ?)",
            (member_id, contact_date, method, notes),
        )

        existing = db.execute(
            "SELECT last_contacted_date FROM members WHERE id = ?", (member_id,)
        ).fetchone()["last_contacted_date"]
        if not existing or contact_date > existing:
            db.execute("UPDATE members SET last_contacted_date = ? WHERE id = ?", (contact_date, member_id))

        db.commit()
        flash(f"Logged contact with {member['name']}.")
        return redirect(url_for("member_profile", member_id=member_id))

    return render_template("log_contact.html", member=member, today=date.today().isoformat())


# ---------- Follow-ups ----------

@app.route("/followups")
@login_required
def followups():
    db = get_db()
    today = date.today()
    rows = db.execute(
        "SELECT id, name, phone, group_name, cell_number, last_contacted_date FROM members ORDER BY name"
    ).fetchall()

    overdue = []
    for m in rows:
        if not m["last_contacted_date"]:
            overdue.append((m, "never contacted"))
            continue
        try:
            last_date = datetime.strptime(m["last_contacted_date"], "%Y-%m-%d").date()
            days_since = (today - last_date).days
            if days_since >= FOLLOWUP_DAYS_THRESHOLD:
                overdue.append((m, f"{days_since} days ago"))
        except ValueError:
            continue

    return render_template("followups.html", overdue=overdue)


# ---------- Attendance trends ----------

@app.route("/trends")
@login_required
def trends():
    db = get_db()
    cursor = db.cursor()
    dates_desc = get_recent_dates(cursor)

    declining, down_this_week, streaks = [], [], []
    if len(dates_desc) >= 2:
        declining, down_this_week = find_declining_cells(cursor, dates_desc)
        streaks = find_absence_streaks(cursor, dates_desc)

    return render_template(
        "trends.html",
        dates_desc=dates_desc,
        declining=declining,
        down_this_week=down_this_week,
        streaks=streaks,
    )


# ---------- Foundation School ----------

@app.route("/foundation-school", methods=["GET"])
@login_required
def foundation_school():
    db = get_db()
    students = db.execute("""
        SELECT fs.id as fs_id, fs.current_week, fs.teacher, fs.status, fs.graduation_date,
               m.id as member_id, m.name
        FROM foundation_school fs
        JOIN members m ON m.id = fs.member_id
        ORDER BY fs.status, fs.current_week DESC, m.name
    """).fetchall()
    in_progress = [s for s in students if s["status"] == "in_progress"]
    completed = [s for s in students if s["status"] == "completed"]
    return render_template(
        "foundation_school.html",
        in_progress=in_progress, completed=completed,
        total_weeks=TOTAL_WEEKS, today=date.today().isoformat(),
    )


@app.route("/foundation-school/assign-teacher", methods=["POST"])
@login_required
def assign_teacher():
    db = get_db()
    fs_id = request.form.get("fs_id", type=int)
    teacher = request.form.get("teacher", "").strip() or None
    db.execute("UPDATE foundation_school SET teacher = ? WHERE id = ?", (teacher, fs_id))
    db.commit()
    flash("Teacher updated.")
    return redirect(url_for("foundation_school"))


@app.route("/foundation-school/mark-class", methods=["POST"])
@login_required
def mark_foundation_class():
    db = get_db()
    class_date = request.form.get("class_date") or date.today().isoformat()
    present_fs_ids = set(int(x) for x in request.form.getlist("present"))

    in_progress = db.execute(
        "SELECT id, current_week FROM foundation_school WHERE status = 'in_progress'"
    ).fetchall()

    graduated = []
    for row in in_progress:
        fs_id, current_week = row["id"], row["current_week"]

        already_logged = db.execute(
            "SELECT id FROM foundation_school_classes WHERE foundation_school_id = ? AND class_date = ?",
            (fs_id, class_date),
        ).fetchone()
        if already_logged:
            continue

        attended = fs_id in present_fs_ids
        if attended:
            new_week = current_week + 1
            db.execute(
                "INSERT INTO foundation_school_classes (foundation_school_id, week_number, class_date, attended) VALUES (?, ?, ?, 1)",
                (fs_id, new_week, class_date),
            )
            if new_week >= TOTAL_WEEKS:
                db.execute(
                    "UPDATE foundation_school SET current_week = ?, status = 'completed', graduation_date = ? WHERE id = ?",
                    (new_week, class_date, fs_id),
                )
                name_row = db.execute("SELECT m.name FROM foundation_school fs JOIN members m ON m.id=fs.member_id WHERE fs.id=?", (fs_id,)).fetchone()
                graduated.append(name_row["name"])
            else:
                db.execute("UPDATE foundation_school SET current_week = ? WHERE id = ?", (new_week, fs_id))
        else:
            db.execute(
                "INSERT INTO foundation_school_classes (foundation_school_id, week_number, class_date, attended) VALUES (?, ?, ?, 0)",
                (fs_id, current_week, class_date),
            )

    db.commit()
    if graduated:
        flash(f"Class logged for {class_date}. Graduating this week: " + ", ".join(graduated))
    else:
        flash(f"Class logged for {class_date}.")
    return redirect(url_for("foundation_school"))


# ---------- Leadership Intelligence ----------

@app.route("/leadership")
@login_required
def leadership():
    db = get_db()
    cursor = db.cursor()
    most_recent = cursor.execute(
        "SELECT MAX(service_date) FROM attendance WHERE service_type = 'sunday'"
    ).fetchone()[0]

    if not most_recent:
        return render_template("leadership.html", ready=False)

    senior_cells = get_all_senior_cells(cursor)
    senior_scorecards = [(g, compute_scorecard(cursor, g, None, most_recent)) for g in senior_cells]

    cells = get_all_cells(cursor)
    cell_scorecards = [(g, c, compute_scorecard(cursor, g, c, most_recent)) for g, c in cells]
    cell_scorecards.sort(key=lambda row: row[2]["score"] if row[2] else -1)

    numerical = []
    for g in senior_cells:
        current, target, pct = cell_numerical_strength(cursor, g, None)
        numerical.append((g, None, current, target, pct))
    for g, c in cells:
        current, target, pct = cell_numerical_strength(cursor, g, c)
        numerical.append((g, c, current, target, pct))

    return render_template(
        "leadership.html", ready=True, most_recent=most_recent,
        senior_scorecards=senior_scorecards, cell_scorecards=cell_scorecards,
        numerical=numerical,
    )


with app.app_context():
    init_db_main()

# ---------- Briefing: data gathering ----------

BIRTHDAY_LOOKAHEAD = 7


def briefing_birthdays(cursor):
    today = date.today()
    upcoming_dates = [(today + timedelta(days=i)).strftime("%m-%d") for i in range(BIRTHDAY_LOOKAHEAD + 1)]
    rows = cursor.execute("SELECT name, phone, birthday FROM members").fetchall()
    return [r for r in rows if r["birthday"] in upcoming_dates]


def briefing_followups(cursor):
    today = date.today()
    rows = cursor.execute("SELECT name, phone, last_contacted_date FROM members").fetchall()
    overdue = []
    for m in rows:
        if not m["last_contacted_date"]:
            overdue.append((m["name"], m["phone"], "never"))
            continue
        try:
            last_date = datetime.strptime(m["last_contacted_date"], "%Y-%m-%d").date()
            if (today - last_date).days >= FOLLOWUP_DAYS_THRESHOLD:
                overdue.append((m["name"], m["phone"], f"{(today - last_date).days} days ago"))
        except ValueError:
            continue
    return overdue


def briefing_trends(cursor):
    dates_desc = get_recent_dates(cursor)
    if len(dates_desc) < 2:
        return [], [], []
    declining, down_this_week = find_declining_cells(cursor, dates_desc)
    streaks = find_absence_streaks(cursor, dates_desc)
    return declining, down_this_week, streaks


def briefing_foundation_school(cursor):
    unassigned = [r["name"] for r in cursor.execute("""
        SELECT m.name FROM foundation_school fs JOIN members m ON m.id = fs.member_id
        WHERE fs.status = 'in_progress' AND fs.teacher IS NULL ORDER BY m.name
    """).fetchall()]
    near_graduation = [r["name"] for r in cursor.execute("""
        SELECT m.name FROM foundation_school fs JOIN members m ON m.id = fs.member_id
        WHERE fs.status = 'in_progress' AND fs.current_week = ? ORDER BY m.name
    """, (TOTAL_WEEKS - 1,)).fetchall()]
    return unassigned, near_graduation


def briefing_weekly_partnership(cursor):
    """Only meaningful on Mondays, covering the past 7 days."""
    if date.today().weekday() != 0:
        return None
    since_date = (date.today() - timedelta(days=7)).isoformat()

    week_total = cursor.execute(
        "SELECT SUM(amount) FROM finance_log WHERE category = 'partnership' AND entry_date >= ?",
        (since_date,),
    ).fetchone()[0] or 0

    top_partners = cursor.execute("""
        SELECT m.name, SUM(fl.amount) as total FROM finance_log fl
        JOIN members m ON m.id = fl.member_id
        WHERE fl.category = 'partnership' AND fl.entry_date >= ?
        GROUP BY m.id ORDER BY total DESC LIMIT 3
    """, (since_date,)).fetchall()

    top_cell = cursor.execute("""
        SELECT m.group_name, m.cell_number, SUM(fl.amount) as total FROM finance_log fl
        JOIN members m ON m.id = fl.member_id
        WHERE fl.category = 'partnership' AND fl.entry_date >= ?
        GROUP BY m.group_name, m.cell_number ORDER BY total DESC LIMIT 1
    """, (since_date,)).fetchone()

    top_senior_cell = cursor.execute("""
        SELECT m.group_name, SUM(fl.amount) as total FROM finance_log fl
        JOIN members m ON m.id = fl.member_id
        WHERE fl.category = 'partnership' AND fl.entry_date >= ?
        GROUP BY m.group_name ORDER BY total DESC LIMIT 1
    """, (since_date,)).fetchone()

    return week_total, top_partners, top_cell, top_senior_cell


def briefing_upcoming_programs(cursor):
    """Ministry calendar events starting within the next 7 days."""
    today = date.today()
    cutoff = (today + timedelta(days=7)).isoformat()
    rows = cursor.execute("""
        SELECT name, event_date, priority, mobilization_notes, personal_prep_notes
        FROM calendar_events
        WHERE status = 'upcoming' AND event_date >= ? AND event_date <= ?
        ORDER BY event_date
    """, (today.isoformat(), cutoff)).fetchall()
    return rows


def build_raw_summary(cursor):
    lines = ["BIRTHDAYS THIS WEEK:"]
    birthdays = briefing_birthdays(cursor)
    if birthdays:
        for m in birthdays:
            lines.append(f"- {m['name']} ({m['birthday']}), phone {m['phone']}")
    else:
        lines.append("- none")

    lines.append("\nOVERDUE FOLLOW-UPS (30+ days):")
    followups_list = briefing_followups(cursor)
    if followups_list:
        for name, phone, label in followups_list:
            lines.append(f"- {name}, last contacted {label}, phone {phone}")
    else:
        lines.append("- none")

    lines.append("\nCELL ATTENDANCE TRENDS:")
    declining, down_this_week, streaks = briefing_trends(cursor)
    if declining:
        for (g, c), oldest, mid, newest in declining:
            lines.append(f"- {g} Cell {c}: {oldest} -> {mid} -> {newest} (falling)")
    elif down_this_week:
        for (g, c), prev, newest in down_this_week:
            lines.append(f"- {g} Cell {c}: down this week ({prev} -> {newest})")
    else:
        lines.append("- no cells currently declining")

    lines.append("\nMEMBERS ABSENT 2+ SUNDAYS IN A ROW:")
    if streaks:
        for name, g, c, streak in streaks:
            lines.append(f"- {name} ({g or '?'} Cell {c or '?'}), absent {streak} weeks running")
    else:
        lines.append("- none")

    lines.append("\nFOUNDATION SCHOOL:")
    unassigned, near_graduation = briefing_foundation_school(cursor)
    lines.append(f"- Needs a teacher: {', '.join(unassigned)}" if unassigned else "- Everyone has a teacher assigned")
    if near_graduation:
        lines.append(f"- One class from graduating: {', '.join(near_graduation)}")

    upcoming_programs = briefing_upcoming_programs(cursor)
    if upcoming_programs:
        lines.append("\nMINISTRY PROGRAMS STARTING WITHIN 7 DAYS:")
        for p in upcoming_programs:
            lines.append(f"- [{(p['priority'] or 'medium').upper()}] {p['name']} on {p['event_date']}")
            if p["mobilization_notes"]:
                lines.append(f"  Mobilization: {p['mobilization_notes']}")
            if p["personal_prep_notes"]:
                lines.append(f"  Personal prep: {p['personal_prep_notes']}")

    weekly_partnership = briefing_weekly_partnership(cursor)
    if weekly_partnership:
        week_total, top_partners, top_cell, top_senior_cell = weekly_partnership
        lines.append("\nWEEKLY PARTNERSHIP SUMMARY (past 7 days, Monday review):")
        lines.append(f"- Total partnership giving this week: \u20a6{week_total:,.2f}")
        if top_partners:
            lines.append("- Top partners: " + ", ".join(f"{r['name']} (\u20a6{r['total']:,.0f})" for r in top_partners))
        if top_cell:
            lines.append(f"- Top cell: {top_cell['group_name']} Cell {top_cell['cell_number']} (\u20a6{top_cell['total']:,.0f})")
        if top_senior_cell:
            lines.append(f"- Top Senior Cell: {top_senior_cell['group_name']} (\u20a6{top_senior_cell['total']:,.0f})")

    return "\n".join(lines)


# ---------- Briefing: AI text + Telegram delivery ----------

def generate_ai_briefing(raw_summary):
    if not ANTHROPIC_API_KEY:
        return None, "ANTHROPIC_API_KEY not set"

    try:
        resp = requests.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": ANTHROPIC_API_KEY,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": "claude-sonnet-4-6",
                "max_tokens": 500,
                "messages": [{
                    "role": "user",
                    "content": (
                        "You are a Chief of Staff writing a short morning briefing for a busy "
                        "pastor. Turn the raw data below into a warm, direct briefing with a "
                        "'Today's priorities' section and a 'People to reach out to' section. "
                        "If any cell trends or absence streaks are flagged, treat those as urgent "
                        "and mention them first. Include a short Foundation School note if anyone "
                        "needs a teacher or is close to graduating. If a MINISTRY PROGRAMS section "
                        "is present, include it as its own section — lead with any HIGH priority "
                        "program, and summarize the mobilization and personal prep guidance briefly "
                        "rather than repeating it verbatim. If a WEEKLY PARTNERSHIP SUMMARY "
                        "section is present, frame it around gratitude and prayer for continued "
                        "support, never as a ranking. Keep it under 260 words.\n\n" + raw_summary
                    ),
                }],
            },
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()
        text = "".join(block.get("text", "") for block in data.get("content", []))
        return text, None
    except requests.exceptions.RequestException as e:
        return None, f"Claude API error: {e}"


def send_telegram(text):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return False, "TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID not set"
    try:
        resp = requests.post(
            f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage",
            json={"chat_id": TELEGRAM_CHAT_ID, "text": text},
            timeout=15,
        )
        resp.raise_for_status()
        return True, None
    except requests.exceptions.RequestException as e:
        return False, f"Telegram error: {e}"


@app.route("/briefing/preview")
@login_required
def briefing_preview():
    db = get_db()
    cursor = db.cursor()
    raw_summary = build_raw_summary(cursor)
    ai_text, ai_error = generate_ai_briefing(raw_summary)
    return render_template(
        "briefing_preview.html", raw_summary=raw_summary, ai_text=ai_text, ai_error=ai_error,
        telegram_configured=bool(TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID),
    )


@app.route("/briefing/send", methods=["POST"])
@login_required
def briefing_send():
    db = get_db()
    cursor = db.cursor()
    raw_summary = build_raw_summary(cursor)
    ai_text, ai_error = generate_ai_briefing(raw_summary)
    if ai_error:
        flash(f"Could not generate briefing: {ai_error}")
        return redirect(url_for("briefing_preview"))

    ok, send_error = send_telegram(ai_text)
    flash("Sent to Telegram." if ok else f"Could not send: {send_error}")
    return redirect(url_for("briefing_preview"))


@app.route("/briefing/run", methods=["POST"])
def briefing_run():
    """Machine-to-machine endpoint for a Render Cron Job — protected by
    CRON_SECRET rather than the admin login session."""
    if not CRON_SECRET or request.args.get("secret") != CRON_SECRET:
        return {"error": "unauthorized"}, 401

    with app.app_context():
        db = sqlite3.connect(DB_FILE)
        db.row_factory = sqlite3.Row
        cursor = db.cursor()
        raw_summary = build_raw_summary(cursor)
        db.close()

    ai_text, ai_error = generate_ai_briefing(raw_summary)
    if ai_error:
        return {"sent": False, "error": ai_error}, 500

    ok, send_error = send_telegram(ai_text)
    if not ok:
        return {"sent": False, "error": send_error}, 500

    return {"sent": True}, 200

# ---------- Wednesday-attendance migration ----------

WEDNESDAY_THRESHOLD = 2


@app.route("/migrations")
@login_required
def migrations():
    db = get_db()
    cursor = db.cursor()

    pending = cursor.execute("""
        SELECT id, name, group_name, cell_number, invited_by_member_id
        FROM members WHERE first_timer = 1 AND migrated_date IS NULL
        ORDER BY name
    """).fetchall()

    eligible, not_yet, no_inviter = [], [], []
    for m in pending:
        wed_count = cursor.execute(
            "SELECT COUNT(*) FROM attendance WHERE member_id = ? AND service_type = 'wednesday' AND present = 1",
            (m["id"],),
        ).fetchone()[0]
        if not m["invited_by_member_id"]:
            no_inviter.append((m, wed_count))
        elif wed_count >= WEDNESDAY_THRESHOLD:
            inviter = cursor.execute(
                "SELECT id, name, group_name, cell_number FROM members WHERE id = ?",
                (m["invited_by_member_id"],),
            ).fetchone()
            eligible.append((m, wed_count, inviter))
        else:
            not_yet.append((m, wed_count))

    return render_template(
        "migrations.html", eligible=eligible, not_yet=not_yet, no_inviter=no_inviter,
        threshold=WEDNESDAY_THRESHOLD,
    )


@app.route("/migrations/migrate", methods=["POST"])
@login_required
def migrate_member():
    db = get_db()
    member_id = request.form.get("member_id", type=int)
    group_name = request.form.get("group_name") or None
    cell_number = request.form.get("cell_number") or None
    cell_number = int(cell_number) if cell_number and str(cell_number).isdigit() else None

    db.execute(
        "UPDATE members SET group_name = ?, cell_number = ?, migrated_date = ? WHERE id = ?",
        (group_name, cell_number, date.today().isoformat(), member_id),
    )
    db.commit()
    flash(f"Migrated into {group_name or '?'} Cell {cell_number or '?'}.")
    return redirect(url_for("migrations"))


# ---------- Evaluations ----------

EVAL_CRITERIA = [
    ("faithfulness", "Faithfulness (attendance & consistency)"),
    ("character", "Character (conduct & integrity)"),
    ("teachability", "Teachability (receptive to correction/growth)"),
    ("leadership_potential", "Leadership potential"),
    ("availability", "Availability (willingness & capacity to serve)"),
]


@app.route("/members/<int:member_id>/evaluate", methods=["GET", "POST"])
@login_required
def evaluate_member(member_id):
    db = get_db()
    member = db.execute("SELECT id, name FROM members WHERE id = ?", (member_id,)).fetchone()
    if not member:
        return "Member not found", 404

    if request.method == "POST":
        scores = {key: request.form.get(key, type=int) for key, _ in EVAL_CRITERIA}
        if any(v is None or not (1 <= v <= 5) for v in scores.values()):
            flash("All five scores must be between 1 and 5.")
            return redirect(url_for("evaluate_member", member_id=member_id))

        evaluator = request.form.get("evaluator") or None
        notes = request.form.get("notes", "").strip() or None

        db.execute("""
            INSERT INTO member_evaluations
            (member_id, evaluation_date, evaluator, faithfulness, character,
             teachability, leadership_potential, availability, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            member_id, date.today().isoformat(), evaluator,
            scores["faithfulness"], scores["character"], scores["teachability"],
            scores["leadership_potential"], scores["availability"], notes,
        ))
        db.commit()
        flash(f"Evaluation saved for {member['name']}.")
        return redirect(url_for("member_profile", member_id=member_id))

    return render_template("evaluate_member.html", member=member, criteria=EVAL_CRITERIA)


# ---------- Departments & nominations ----------

@app.route("/departments")
@login_required
def departments():
    db = get_db()
    depts = db.execute("SELECT id, name FROM departments ORDER BY name").fetchall()
    return render_template("departments.html", departments=depts)


@app.route("/departments/add", methods=["POST"])
@login_required
def add_department():
    db = get_db()
    name = request.form.get("name", "").strip()
    if name:
        db.execute("INSERT OR IGNORE INTO departments (name) VALUES (?)", (name,))
        db.commit()
        flash(f"Added department: {name}")
    return redirect(url_for("departments"))


@app.route("/departments/<int:department_id>")
@login_required
def department_nominations(department_id):
    db = get_db()
    dept = db.execute("SELECT id, name FROM departments WHERE id = ?", (department_id,)).fetchone()
    if not dept:
        return "Department not found", 404

    active_ids = {row["member_id"] for row in db.execute(
        "SELECT member_id FROM department_assignments WHERE department_id = ? AND status = 'active'",
        (department_id,),
    ).fetchall()}

    rows = db.execute("""
        SELECT member_id,
               AVG(faithfulness + character + teachability + leadership_potential + availability) / 5.0 as avg_score,
               COUNT(*) as eval_count, MAX(evaluation_date) as last_eval
        FROM member_evaluations GROUP BY member_id ORDER BY avg_score DESC
    """).fetchall()

    candidates = []
    for row in rows:
        if row["member_id"] in active_ids:
            continue
        m = db.execute("SELECT name, group_name, cell_number FROM members WHERE id = ?", (row["member_id"],)).fetchone()
        if not m:
            continue
        candidates.append((row["member_id"], m["name"], m["group_name"], m["cell_number"],
                            row["avg_score"], row["eval_count"], row["last_eval"]))

    active_members = db.execute("""
        SELECT m.name, da.role FROM department_assignments da
        JOIN members m ON m.id = da.member_id
        WHERE da.department_id = ? AND da.status = 'active'
    """, (department_id,)).fetchall()

    return render_template(
        "department_nominations.html", department=dept, candidates=candidates[:10],
        active_members=active_members,
    )


@app.route("/departments/<int:department_id>/assign", methods=["POST"])
@login_required
def assign_department(department_id):
    db = get_db()
    member_id = request.form.get("member_id", type=int)
    role = request.form.get("role", "").strip() or "member"

    db.execute(
        "INSERT INTO department_assignments (member_id, department_id, role, date_assigned, status) VALUES (?, ?, ?, ?, 'active')",
        (member_id, department_id, role, date.today().isoformat()),
    )
    db.commit()
    flash("Assigned.")
    return redirect(url_for("department_nominations", department_id=department_id))


# ---------- Finance ----------

FINANCE_CATEGORIES = ["tithe", "offering", "partnership", "special_project", "other"]


@app.route("/finance/log", methods=["GET", "POST"])
@login_required
def log_giving():
    db = get_db()

    if request.method == "POST":
        category = request.form.get("category")
        amount = request.form.get("amount", type=float)
        entry_date = request.form.get("entry_date") or date.today().isoformat()
        member_id = request.form.get("member_id") or None
        member_id = int(member_id) if member_id else None
        partnership_type = request.form.get("partnership_type") or None
        project_name = request.form.get("project_name", "").strip() or None
        notes = request.form.get("notes", "").strip() or None

        if not amount:
            flash("Amount is required.")
            return redirect(url_for("log_giving"))

        if category == "special_project" and project_name:
            existing = db.execute("SELECT id FROM projects WHERE name = ?", (project_name,)).fetchone()
            if not existing:
                budget_target = request.form.get("budget_target", type=float)
                db.execute(
                    "INSERT INTO projects (name, budget_target, start_date, status) VALUES (?, ?, ?, 'active')",
                    (project_name, budget_target, date.today().isoformat()),
                )

        db.execute("""
            INSERT INTO finance_log (entry_date, category, amount, member_id, project_name, partnership_type, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (entry_date, category, amount, member_id, project_name, partnership_type, notes))
        db.commit()
        flash(f"Logged \u20a6{amount:,.2f} ({category}).")
        return redirect(url_for("log_giving"))

    active_projects = db.execute("SELECT name FROM projects WHERE status = 'active' ORDER BY name").fetchall()
    return render_template(
        "log_giving.html", categories=FINANCE_CATEGORIES, partnership_types=PARTNERSHIP_TYPES,
        active_projects=active_projects, today=date.today().isoformat(),
    )


@app.route("/finance/dashboard")
@login_required
def finance_dashboard():
    db = get_db()
    today = date.today()
    month_start = today.replace(day=1).isoformat()

    def totals(since_date=None):
        q = "SELECT category, SUM(amount), COUNT(*) FROM finance_log"
        params = []
        if since_date:
            q += " WHERE entry_date >= ?"
            params.append(since_date)
        q += " GROUP BY category"
        return db.execute(q, params).fetchall()

    month_totals = totals(month_start)
    all_totals = totals()

    top_partners = db.execute("""
        SELECT m.id, m.name, m.group_name, m.cell_number, SUM(fl.amount) as total
        FROM finance_log fl JOIN members m ON m.id = fl.member_id
        WHERE fl.category = 'partnership' GROUP BY m.id ORDER BY total DESC LIMIT 10
    """).fetchall()

    top_cells = db.execute("""
        SELECT m.group_name, m.cell_number, SUM(fl.amount) as total
        FROM finance_log fl JOIN members m ON m.id = fl.member_id
        WHERE fl.category = 'partnership' GROUP BY m.group_name, m.cell_number ORDER BY total DESC LIMIT 10
    """).fetchall()

    top_senior_cells = db.execute("""
        SELECT m.group_name, SUM(fl.amount) as total
        FROM finance_log fl JOIN members m ON m.id = fl.member_id
        WHERE fl.category = 'partnership' GROUP BY m.group_name ORDER BY total DESC LIMIT 10
    """).fetchall()

    projects = db.execute("SELECT id, name, budget_target, status FROM projects ORDER BY status, name").fetchall()
    project_progress = []
    for p in projects:
        raised = db.execute(
            "SELECT SUM(amount) FROM finance_log WHERE project_name = ?", (p["name"],)
        ).fetchone()[0] or 0
        project_progress.append((p["name"], raised, p["budget_target"], p["status"]))

    return render_template(
        "finance_dashboard.html", month_totals=month_totals, all_totals=all_totals,
        top_partners=top_partners, top_cells=top_cells, top_senior_cells=top_senior_cells,
        project_progress=project_progress,
    )


@app.route("/finance/member/<int:member_id>")
@login_required
def member_finance(member_id):
    db = get_db()
    member = db.execute("SELECT id, name, group_name, cell_number FROM members WHERE id = ?", (member_id,)).fetchone()
    if not member:
        return "Member not found", 404

    tithe_total = db.execute(
        "SELECT SUM(amount) FROM finance_log WHERE member_id = ? AND category = 'tithe'", (member_id,)
    ).fetchone()[0] or 0
    partnership_breakdown = db.execute("""
        SELECT COALESCE(partnership_type, 'Unspecified') as ptype, SUM(amount) as total, COUNT(*) as cnt
        FROM finance_log WHERE member_id = ? AND category = 'partnership'
        GROUP BY partnership_type ORDER BY total DESC
    """, (member_id,)).fetchall()

    return render_template(
        "member_finance.html", member=member, tithe_total=tithe_total,
        partnership_breakdown=partnership_breakdown,
    )


@app.route("/api/member_search_finance")
@login_required
def api_member_search_finance():
    db = get_db()
    q = request.args.get("q", "").strip()
    if len(q) < 2:
        return {"results": []}
    rows = db.execute(
        "SELECT id, name, group_name, cell_number FROM members WHERE name LIKE ? ORDER BY name LIMIT 10",
        (f"%{q}%",),
    ).fetchall()
    return {"results": [dict(r) for r in rows]}

VIDEO_BUFFER_TARGET = 14
QUOTE_DEADLINE_HOURS = 24

MEDIA_CONTENT_TYPES = ["video", "quote", "graphic", "social_post", "other"]
MEDIA_STAGES = ["idea", "recording", "editing", "graphics", "ready", "published"]


@app.route("/media")
@login_required
def media_dashboard():
    db = get_db()
    now = datetime.now()

    video_buffer = db.execute(
        "SELECT COUNT(*) c FROM media_items WHERE content_type = 'video' AND stage = 'ready'"
    ).fetchone()["c"]

    quotes = db.execute("""
        SELECT id, title, service_date, published_date FROM media_items
        WHERE content_type = 'quote' ORDER BY service_date DESC LIMIT 20
    """).fetchall()

    overdue_quotes = []
    for q in quotes:
        if q["published_date"]:
            continue
        if not q["service_date"]:
            continue
        try:
            service_dt = datetime.strptime(q["service_date"], "%Y-%m-%d")
        except ValueError:
            continue
        hours_since = (now - service_dt).total_seconds() / 3600
        if hours_since > QUOTE_DEADLINE_HOURS:
            overdue_quotes.append((q, round(hours_since)))

    pipeline = db.execute("""
        SELECT content_type, stage, COUNT(*) c FROM media_items
        WHERE stage != 'published'
        GROUP BY content_type, stage
    """).fetchall()

    recent_published = db.execute("""
        SELECT title, content_type, published_date FROM media_items
        WHERE stage = 'published' ORDER BY published_date DESC LIMIT 10
    """).fetchall()

    return render_template(
        "media_dashboard.html",
        video_buffer=video_buffer, video_target=VIDEO_BUFFER_TARGET,
        buffer_ok=video_buffer >= VIDEO_BUFFER_TARGET,
        overdue_quotes=overdue_quotes, pipeline=pipeline,
        recent_published=recent_published,
    )


@app.route("/media/add", methods=["GET", "POST"])
@login_required
def add_media_item():
    db = get_db()
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        if not title:
            flash("Title is required.")
            return redirect(url_for("add_media_item"))

        db.execute("""
            INSERT INTO media_items
            (title, content_type, stage, service_date, target_publish_date, platform, assigned_to, notes, created_date)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            title, request.form.get("content_type"), request.form.get("stage", "idea"),
            request.form.get("service_date") or None, request.form.get("target_publish_date") or None,
            request.form.get("platform", "").strip() or None,
            request.form.get("assigned_to", "").strip() or None,
            request.form.get("notes", "").strip() or None,
            date.today().isoformat(),
        ))
        db.commit()
        flash(f"Added: {title}")
        return redirect(url_for("media_dashboard"))

    return render_template(
        "add_media_item.html", content_types=MEDIA_CONTENT_TYPES, stages=MEDIA_STAGES,
        today=date.today().isoformat(),
    )


@app.route("/media/pipeline")
@login_required
def media_pipeline():
    db = get_db()
    items = db.execute(
        "SELECT * FROM media_items WHERE stage != 'published' ORDER BY content_type, stage"
    ).fetchall()
    return render_template("media_pipeline.html", items=items, stages=MEDIA_STAGES)


@app.route("/media/<int:item_id>/stage", methods=["POST"])
@login_required
def update_media_stage(item_id):
    db = get_db()
    new_stage = request.form.get("stage")
    if new_stage == "published":
        db.execute(
            "UPDATE media_items SET stage = ?, published_date = ? WHERE id = ?",
            (new_stage, date.today().isoformat(), item_id),
        )
    else:
        db.execute("UPDATE media_items SET stage = ? WHERE id = ?", (new_stage, item_id))
    db.commit()
    flash("Updated.")
    return redirect(request.referrer or url_for("media_pipeline"))
from event_intelligence import classify_event
from loveworld_calendar_data import LOVEWORLD_EVENTS

CELL_REPORTING_URL = os.environ.get("CELL_REPORTING_URL", "")
CELL_REPORTING_ADMIN_PASSWORD = os.environ.get("CELL_REPORTING_ADMIN_PASSWORD", "")
FINANCE_IMPORT_SECRET = os.environ.get("FINANCE_IMPORT_SECRET", "")

EVENT_TYPES = ["Global Communion", "Healing Streams", "IPPC", "Prayerthon",
               "Review Meeting", "Leadership Meeting", "Training Program", "Conference", "Other"]


# ---------- Strategic Calendar ----------

WEEK_AHEAD_DAYS = 7


@app.route("/calendar")
@login_required
def calendar_view():
    db = get_db()
    today = date.today()
    rows = db.execute(
        "SELECT * FROM calendar_events WHERE status = 'upcoming' ORDER BY event_date"
    ).fetchall()

    this_week, later, needs_followup = [], [], []
    for r in rows:
        event_date = datetime.strptime(r["event_date"], "%Y-%m-%d").date()
        prep_weeks = r["prep_weeks"] or 0
        prep_start = event_date - timedelta(weeks=prep_weeks)
        days_until = (event_date - today).days
        needs_prep_now = today >= prep_start and days_until >= 0

        entry = {
            "id": r["id"], "name": r["name"], "event_type": r["event_type"],
            "event_date": r["event_date"], "prep_weeks": prep_weeks,
            "notes": r["notes"], "prep_start": prep_start.isoformat(),
            "days_until": days_until, "needs_prep_now": needs_prep_now,
            "priority": r["priority"] or "medium",
            "mobilization_notes": r["mobilization_notes"],
            "personal_prep_notes": r["personal_prep_notes"],
        }
        if days_until < 0:
            needs_followup.append(entry)
        elif days_until <= WEEK_AHEAD_DAYS:
            this_week.append(entry)
        else:
            later.append(entry)

    past = db.execute(
        "SELECT * FROM calendar_events WHERE status != 'upcoming' ORDER BY event_date DESC LIMIT 20"
    ).fetchall()

    already_imported = db.execute(
        "SELECT COUNT(*) c FROM calendar_events WHERE notes = 'Imported from LoveWorld Ministry Programs Calendar'"
    ).fetchone()["c"]

    return render_template(
        "calendar.html", this_week=this_week, later=later, needs_followup=needs_followup, past=past,
        event_types=EVENT_TYPES, today=today.isoformat(),
        already_imported=already_imported, total_loveworld_events=len(LOVEWORLD_EVENTS),
    )


@app.route("/calendar/add", methods=["POST"])
@login_required
def add_calendar_event():
    db = get_db()
    name = request.form.get("name", "").strip()
    event_date = request.form.get("event_date")
    if not name or not event_date:
        flash("Name and date are both required.")
        return redirect(url_for("calendar_view"))

    # Auto-classify for priority + guidance, but let explicit form input
    # (if given) override the suggestion
    auto_priority, auto_prep_weeks, auto_mobilization, auto_personal = classify_event(name)

    prep_weeks = request.form.get("prep_weeks", type=int) or auto_prep_weeks
    priority = request.form.get("priority") or auto_priority
    mobilization_notes = request.form.get("mobilization_notes", "").strip() or auto_mobilization
    personal_prep_notes = request.form.get("personal_prep_notes", "").strip() or auto_personal

    db.execute("""
        INSERT INTO calendar_events
        (name, event_type, event_date, prep_weeks, notes, status, priority, mobilization_notes, personal_prep_notes)
        VALUES (?, ?, ?, ?, ?, 'upcoming', ?, ?, ?)
    """, (
        name, request.form.get("event_type"), event_date, prep_weeks,
        request.form.get("notes", "").strip() or None,
        priority, mobilization_notes, personal_prep_notes,
    ))
    db.commit()
    flash(f"Added: {name} (auto-classified {priority} priority — you can edit this any time).")
    return redirect(url_for("calendar_view"))


@app.route("/calendar/<int:event_id>/status", methods=["POST"])
@login_required
def update_calendar_status(event_id):
    db = get_db()
    new_status = request.form.get("status", "done")
    db.execute("UPDATE calendar_events SET status = ? WHERE id = ?", (new_status, event_id))
    db.commit()
    return redirect(url_for("calendar_view"))


@app.route("/calendar/import-loveworld", methods=["POST"])
@admin_required
def import_loveworld_calendar():
    db = get_db()
    imported = 0
    for name, event_date in LOVEWORLD_EVENTS:
        existing = db.execute(
            "SELECT id FROM calendar_events WHERE name = ? AND event_date = ?", (name, event_date)
        ).fetchone()
        if existing:
            continue
        priority, prep_weeks, mobilization, personal = classify_event(name)
        db.execute("""
            INSERT INTO calendar_events
            (name, event_type, event_date, prep_weeks, notes, status, priority, mobilization_notes, personal_prep_notes)
            VALUES (?, 'LoveWorld Calendar', ?, ?, ?, 'upcoming', ?, ?, ?)
        """, (
            name, event_date, prep_weeks,
            "Imported from LoveWorld Ministry Programs Calendar",
            priority, mobilization, personal,
        ))
        imported += 1
    db.commit()
    flash(f"Imported {imported} event(s) from the LoveWorld Ministry Programs Calendar "
          f"({len(LOVEWORLD_EVENTS) - imported} were already there).")
    return redirect(url_for("calendar_view"))


# ---------- Cross-app sync: pull cell reports directly from the hosted Cell Reporting app ----------

@app.route("/sync")
@admin_required
def sync_page():
    return render_template(
        "sync.html",
        configured=bool(CELL_REPORTING_URL and CELL_REPORTING_ADMIN_PASSWORD),
        cell_reporting_url=CELL_REPORTING_URL,
    )


@app.route("/sync/cell-reports", methods=["POST"])
@admin_required
def sync_cell_reports_route():
    if not CELL_REPORTING_URL or not CELL_REPORTING_ADMIN_PASSWORD:
        flash("Set CELL_REPORTING_URL and CELL_REPORTING_ADMIN_PASSWORD first.")
        return redirect(url_for("sync_page"))

    try:
        resp = requests.get(
            f"{CELL_REPORTING_URL}/api/reports",
            params={"password": CELL_REPORTING_ADMIN_PASSWORD, "unsynced_only": "1"},
            timeout=15,
        )
        if resp.status_code == 401:
            flash("Rejected — check CELL_REPORTING_ADMIN_PASSWORD matches the Cell Reporting app's ADMIN_PASSWORD.")
            return redirect(url_for("sync_page"))
        resp.raise_for_status()
        reports = resp.json()["reports"]
    except requests.exceptions.RequestException as e:
        flash(f"Could not reach the Cell Reporting app: {e}")
        return redirect(url_for("sync_page"))

    if not reports:
        flash("No new reports to sync.")
        return redirect(url_for("sync_page"))

    db = get_db()
    synced_ids = []
    for r in reports:
        existing = db.execute("SELECT id FROM cell_reports WHERE web_report_id = ?", (r["id"],)).fetchone()
        if existing:
            synced_ids.append(r["id"])
            continue
        db.execute("""
            INSERT INTO cell_reports
            (web_report_id, senior_cell_name, submitted_at, service_date, attendance_count,
             first_timers_count, offering_amount, partnership_amount, prayer_requests,
             victories, challenges, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            r["id"], r["senior_cell_name"], r["submitted_at"], r["service_date"],
            r["attendance_count"], r["first_timers_count"], r["offering_amount"],
            r["partnership_amount"], r["prayer_requests"], r["victories"],
            r["challenges"], r["notes"],
        ))
        synced_ids.append(r["id"])
    db.commit()

    try:
        requests.post(
            f"{CELL_REPORTING_URL}/api/reports/mark_synced",
            json={"password": CELL_REPORTING_ADMIN_PASSWORD, "ids": synced_ids},
            timeout=15,
        )
    except requests.exceptions.RequestException:
        pass  # data is already saved locally; marking synced can be retried next run

    flash(f"Synced {len(synced_ids)} report(s) from the Cell Reporting app.")
    return redirect(url_for("sync_page"))


@app.route("/sync/cell-reports/view")
@login_required
def view_cell_reports():
    db = get_db()
    reports = db.execute(
        "SELECT * FROM cell_reports ORDER BY service_date DESC LIMIT 100"
    ).fetchall()
    return render_template("cell_reports.html", reports=reports)


# ---------- Local-to-web finance import bridge ----------

@app.route("/api/finance/import", methods=["POST"])
def api_finance_import():
    """Accepts finance entries pushed from the local ministry-os
    project's finance_export_to_web.py script. Secured with
    FINANCE_IMPORT_SECRET rather than a user login, since this is a
    machine-to-machine call."""
    payload = request.get_json(silent=True) or {}
    if not FINANCE_IMPORT_SECRET or payload.get("secret") != FINANCE_IMPORT_SECRET:
        return {"error": "unauthorized"}, 401

    entries = payload.get("entries", [])
    db = get_db()
    imported = 0
    for e in entries:
        existing = db.execute(
            "SELECT id FROM finance_log WHERE local_finance_id = ?", (e["local_finance_id"],)
        ).fetchone()
        if existing:
            continue
        db.execute("""
            INSERT INTO finance_log
            (entry_date, category, amount, member_id, project_name, partnership_type, notes, local_finance_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            e["entry_date"], e["category"], e["amount"], e.get("member_id"),
            e.get("project_name"), e.get("partnership_type"), e.get("notes"),
            e["local_finance_id"],
        ))
        imported += 1
    db.commit()
    return {"imported": imported}, 200


if __name__ == "__main__":
    app.run(debug=True, port=5000)
