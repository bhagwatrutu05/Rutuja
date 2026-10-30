from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timedelta
from functools import wraps
import os


# =========================================================
# APPLICATION CONFIGURATION
# =========================================================

app = Flask(__name__)

app.secret_key = "smart_meeting_scheduler_secret_key"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, "meeting_scheduler.db")


# =========================================================
# DATABASE CONNECTION
# =========================================================

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row

    # Enable foreign keys
    conn.execute("PRAGMA foreign_keys = ON")

    return conn


# =========================================================
# CREATE DATABASE
# =========================================================

def create_database():

    conn = get_db_connection()
    cursor = conn.cursor()

    # -----------------------------------------------------
    # USERS
    # -----------------------------------------------------

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)

    # -----------------------------------------------------
    # MEETINGS
    # -----------------------------------------------------

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS meetings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,

            title TEXT NOT NULL,

            description TEXT,

            organizer_id INTEGER NOT NULL,

            meeting_date TEXT NOT NULL,

            start_time TEXT NOT NULL,

            end_time TEXT NOT NULL,

            duration INTEGER NOT NULL DEFAULT 60,

            status TEXT NOT NULL DEFAULT 'Draft',

            created_at TEXT NOT NULL,

            FOREIGN KEY (organizer_id)
                REFERENCES users(id)
                ON DELETE CASCADE
        )
    """)

    # -----------------------------------------------------
    # PARTICIPANTS
    # -----------------------------------------------------

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS participants (
            id INTEGER PRIMARY KEY AUTOINCREMENT,

            meeting_id INTEGER NOT NULL,

            name TEXT NOT NULL,

            email TEXT NOT NULL,

            FOREIGN KEY (meeting_id)
                REFERENCES meetings(id)
                ON DELETE CASCADE
        )
    """)

    # -----------------------------------------------------
    # AVAILABILITY
    # -----------------------------------------------------

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS availability (
            id INTEGER PRIMARY KEY AUTOINCREMENT,

            meeting_id INTEGER NOT NULL,

            participant_name TEXT NOT NULL,

            participant_email TEXT NOT NULL,

            available_date TEXT NOT NULL,

            start_time TEXT NOT NULL,

            end_time TEXT NOT NULL,

            FOREIGN KEY (meeting_id)
                REFERENCES meetings(id)
                ON DELETE CASCADE
        )
    """)

    # -----------------------------------------------------
    # MEETING CONFIRMATIONS
    # -----------------------------------------------------

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS meeting_confirmations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,

            meeting_id INTEGER NOT NULL,

            participant_email TEXT NOT NULL,

            response TEXT NOT NULL DEFAULT 'Pending',

            responded_at TEXT,

            FOREIGN KEY (meeting_id)
                REFERENCES meetings(id)
                ON DELETE CASCADE
        )
    """)

    conn.commit()
    conn.close()


# =========================================================
# LOGIN REQUIRED
# =========================================================

def login_required(function):

    @wraps(function)
    def wrapper(*args, **kwargs):

        if "user_id" not in session:

            flash(
                "Please login to continue.",
                "warning"
            )

            return redirect(
                url_for("login")
            )

        return function(*args, **kwargs)

    return wrapper


# =========================================================
# HOME
# =========================================================

@app.route("/")
def home():

    if "user_id" in session:
        return redirect(
            url_for("dashboard")
        )

    return redirect(
        url_for("login")
    )


# =========================================================
# REGISTER
# =========================================================

@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        name = request.form.get(
            "name",
            ""
        ).strip()

        email = request.form.get(
            "email",
            ""
        ).strip().lower()

        password = request.form.get(
            "password",
            ""
        )

        confirm_password = request.form.get(
            "confirm_password",
            ""
        )

        # Validate fields
        if not name or not email or not password:

            flash(
                "Please fill all required fields.",
                "danger"
            )

            return render_template(
                "register.html"
            )

        # Validate password
        if len(password) < 6:

            flash(
                "Password must contain at least 6 characters.",
                "danger"
            )

            return render_template(
                "register.html"
            )

        if password != confirm_password:

            flash(
                "Passwords do not match.",
                "danger"
            )

            return render_template(
                "register.html"
            )

        conn = get_db_connection()

        # Check duplicate email
        existing_user = conn.execute("""
            SELECT id
            FROM users
            WHERE email = ?
        """, (email,)).fetchone()

        if existing_user:

            conn.close()

            flash(
                "This email is already registered.",
                "danger"
            )

            return render_template(
                "register.html"
            )

        # Hash password
        hashed_password = generate_password_hash(
            password
        )

        conn.execute("""
            INSERT INTO users
            (
                name,
                email,
                password,
                created_at
            )
            VALUES (?, ?, ?, ?)
        """, (
            name,
            email,
            hashed_password,
            datetime.now().strftime(
                "%Y-%m-%d %H:%M:%S"
            )
        ))

        conn.commit()
        conn.close()

        flash(
            "Registration successful. Please login.",
            "success"
        )

        return redirect(
            url_for("login")
        )

    return render_template(
        "register.html"
    )


# =========================================================
# LOGIN
# =========================================================

@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form.get(
            "email",
            ""
        ).strip().lower()

        password = request.form.get(
            "password",
            ""
        )

        if not email or not password:

            flash(
                "Please enter email and password.",
                "danger"
            )

            return render_template(
                "login.html"
            )

        conn = get_db_connection()

        user = conn.execute("""
            SELECT *
            FROM users
            WHERE email = ?
        """, (email,)).fetchone()

        conn.close()

        if user and check_password_hash(
            user["password"],
            password
        ):

            session["user_id"] = user["id"]
            session["user_name"] = user["name"]
            session["user_email"] = user["email"]

            flash(
                "Login successful!",
                "success"
            )

            return redirect(
                url_for("dashboard")
            )

        flash(
            "Invalid email or password.",
            "danger"
        )

    return render_template(
        "login.html"
    )


# =========================================================
# LOGOUT
# =========================================================

@app.route("/logout")
def logout():

    session.clear()

    flash(
        "You have been logged out.",
        "success"
    )

    return redirect(
        url_for("login")
    )


# =========================================================
# DASHBOARD
# =========================================================

@app.route("/dashboard")
@login_required
def dashboard():

    user_id = session["user_id"]

    conn = get_db_connection()

    # Total meetings
    total_meetings = conn.execute("""
        SELECT COUNT(*) AS count
        FROM meetings
        WHERE organizer_id = ?
    """, (user_id,)).fetchone()["count"]

    # Scheduled meetings
    scheduled_meetings = conn.execute("""
        SELECT COUNT(*) AS count
        FROM meetings
        WHERE organizer_id = ?
        AND status = 'Scheduled'
    """, (user_id,)).fetchone()["count"]

    # Completed meetings
    completed_meetings = conn.execute("""
        SELECT COUNT(*) AS count
        FROM meetings
        WHERE organizer_id = ?
        AND status = 'Completed'
    """, (user_id,)).fetchone()["count"]

    # Cancelled meetings
    cancelled_meetings = conn.execute("""
        SELECT COUNT(*) AS count
        FROM meetings
        WHERE organizer_id = ?
        AND status = 'Cancelled'
    """, (user_id,)).fetchone()["count"]

    # Upcoming meetings
    upcoming_meetings = conn.execute("""
        SELECT *
        FROM meetings
        WHERE organizer_id = ?
        AND status = 'Scheduled'
        ORDER BY meeting_date ASC,
                 start_time ASC
        LIMIT 5
    """, (user_id,)).fetchall()

    conn.close()

    return render_template(
        "dashboard.html",

        total_meetings=total_meetings,

        scheduled_meetings=scheduled_meetings,

        completed_meetings=completed_meetings,

        cancelled_meetings=cancelled_meetings,

        upcoming_meetings=upcoming_meetings
    )


# =========================================================
# CREATE MEETING
# =========================================================

@app.route(
    "/create_meeting",
    methods=["GET", "POST"]
)
@login_required
def create_meeting():

    if request.method == "POST":

        title = request.form.get(
            "title",
            ""
        ).strip()

        description = request.form.get(
            "description",
            ""
        ).strip()

        meeting_date = request.form.get(
            "meeting_date",
            ""
        ).strip()

        start_time = request.form.get(
            "start_time",
            ""
        ).strip()

        end_time = request.form.get(
            "end_time",
            ""
        ).strip()

        duration = request.form.get(
            "duration",
            "60"
        ).strip()

        # Title validation
        if not title:

            flash(
                "Meeting title is required.",
                "danger"
            )

            return render_template(
                "create_meeting.html"
            )

        # Date validation
        if not meeting_date:

            meeting_date = datetime.now().strftime(
                "%Y-%m-%d"
            )

        # Duration validation
        try:

            duration = int(duration)

            if duration <= 0:
                raise ValueError

        except ValueError:

            flash(
                "Please select a valid duration.",
                "danger"
            )

            return render_template(
                "create_meeting.html"
            )

        # Time handling
        if not start_time:

            start_time = "09:00"

        if not end_time:

            try:

                start_obj = datetime.strptime(
                    start_time,
                    "%H:%M"
                )

                end_obj = (
                    start_obj
                    + timedelta(minutes=duration)
                )

                end_time = end_obj.strftime(
                    "%H:%M"
                )

            except ValueError:

                flash(
                    "Invalid start time.",
                    "danger"
                )

                return render_template(
                    "create_meeting.html"
                )

        # Validate time
        if start_time >= end_time:

            flash(
                "End time must be after start time.",
                "danger"
            )

            return render_template(
                "create_meeting.html"
            )

        conn = get_db_connection()

        cursor = conn.execute("""
            INSERT INTO meetings
            (
                title,
                description,
                organizer_id,
                meeting_date,
                start_time,
                end_time,
                duration,
                status,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            title,
            description,
            session["user_id"],
            meeting_date,
            start_time,
            end_time,
            duration,
            "Draft",
            datetime.now().strftime(
                "%Y-%m-%d %H:%M:%S"
            )
        ))

        meeting_id = cursor.lastrowid

        conn.commit()
        conn.close()

        flash(
            "Meeting created successfully.",
            "success"
        )

        return redirect(
            url_for(
                "add_participants",
                meeting_id=meeting_id
            )
        )

    return render_template(
        "create_meeting.html"
    )


# =========================================================
# ADD PARTICIPANTS
# =========================================================

@app.route(
    "/meeting/<int:meeting_id>/participants",
    methods=["GET", "POST"]
)
@login_required
def add_participants(meeting_id):

    conn = get_db_connection()

    # Check meeting ownership
    meeting = conn.execute("""
        SELECT *
        FROM meetings
        WHERE id = ?
        AND organizer_id = ?
    """, (
        meeting_id,
        session["user_id"]
    )).fetchone()

    if not meeting:

        conn.close()

        flash(
            "Meeting not found.",
            "danger"
        )

        return redirect(
            url_for("dashboard")
        )

    if request.method == "POST":

        names = request.form.getlist(
            "participant_name"
        )

        emails = request.form.getlist(
            "participant_email"
        )

        added = 0

        for name, email in zip(
            names,
            emails
        ):

            name = name.strip()
            email = email.strip().lower()

            if not name or not email:
                continue

            # Prevent duplicate participant
            existing = conn.execute("""
                SELECT id
                FROM participants
                WHERE meeting_id = ?
                AND email = ?
            """, (
                meeting_id,
                email
            )).fetchone()

            if existing:
                continue

            conn.execute("""
                INSERT INTO participants
                (
                    meeting_id,
                    name,
                    email
                )
                VALUES (?, ?, ?)
            """, (
                meeting_id,
                name,
                email
            ))

            added += 1

        conn.commit()

        conn.close()

        if added == 0:

            flash(
                "Please add at least one new participant.",
                "warning"
            )

            return redirect(
                url_for(
                    "add_participants",
                    meeting_id=meeting_id
                )
            )

        flash(
            f"{added} participant(s) added successfully.",
            "success"
        )

        # Correct workflow:
        # Participants → Availability

        return redirect(
            url_for(
                "add_availability",
                meeting_id=meeting_id
            )
        )

    participants = conn.execute("""
        SELECT *
        FROM participants
        WHERE meeting_id = ?
        ORDER BY id ASC
    """, (meeting_id,)).fetchall()

    conn.close()

    return render_template(
        "participants.html",
        meeting=meeting,
        participants=participants
    )


# =========================================================
# ADD AVAILABILITY
# =========================================================

@app.route(
    "/meeting/<int:meeting_id>/availability",
    methods=["GET", "POST"]
)
@login_required
def add_availability(meeting_id):

    conn = get_db_connection()

    # Check meeting
    meeting = conn.execute("""
        SELECT *
        FROM meetings
        WHERE id = ?
        AND organizer_id = ?
    """, (
        meeting_id,
        session["user_id"]
    )).fetchone()

    if not meeting:

        conn.close()

        flash(
            "Meeting not found.",
            "danger"
        )

        return redirect(
            url_for("dashboard")
        )

    # Get participants
    participants = conn.execute("""
        SELECT *
        FROM participants
        WHERE meeting_id = ?
        ORDER BY name ASC
    """, (meeting_id,)).fetchall()

    if not participants:

        conn.close()

        flash(
            "Please add participants first.",
            "warning"
        )

        return redirect(
            url_for(
                "add_participants",
                meeting_id=meeting_id
            )
        )

    if request.method == "POST":

        participant_name = request.form.get(
            "participant_name",
            ""
        ).strip()

        participant_email = request.form.get(
            "participant_email",
            ""
        ).strip().lower()

        available_date = request.form.get(
            "available_date",
            ""
        ).strip()

        start_time = request.form.get(
            "start_time",
            ""
        ).strip()

        end_time = request.form.get(
            "end_time",
            ""
        ).strip()

        # Validate
        if not all([
            participant_name,
            participant_email,
            available_date,
            start_time,
            end_time
        ]):

            conn.close()

            flash(
                "Please fill all availability fields.",
                "danger"
            )

            return render_template(
                "availability.html",
                meeting=meeting,
                participants=participants,
                availability=[]
            )

        # Validate time
        if start_time >= end_time:

            conn.close()

            flash(
                "End time must be after start time.",
                "danger"
            )

            return render_template(
                "availability.html",
                meeting=meeting,
                participants=participants,
                availability=[]
            )

        # Validate participant
        valid_participant = conn.execute("""
            SELECT id
            FROM participants
            WHERE meeting_id = ?
            AND email = ?
        """, (
            meeting_id,
            participant_email
        )).fetchone()

        if not valid_participant:

            conn.close()

            flash(
                "Selected participant is not part of this meeting.",
                "danger"
            )

            return redirect(
                url_for(
                    "add_availability",
                    meeting_id=meeting_id
                )
            )

        # Insert availability
        conn.execute("""
            INSERT INTO availability
            (
                meeting_id,
                participant_name,
                participant_email,
                available_date,
                start_time,
                end_time
            )
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            meeting_id,
            participant_name,
            participant_email,
            available_date,
            start_time,
            end_time
        ))

        conn.commit()

        flash(
            "Availability added successfully.",
            "success"
        )

    # Fetch availability
    availability_list = conn.execute("""
        SELECT *
        FROM availability
        WHERE meeting_id = ?
        ORDER BY available_date ASC,
                 start_time ASC
    """, (meeting_id,)).fetchall()

    conn.close()

    return render_template(
        "availability.html",
        meeting=meeting,
        participants=participants,
        availability=availability_list
    )


# =========================================================
# SMART SCHEDULING ENGINE
# =========================================================

def calculate_common_slots(
    availability_list,
    duration_minutes
):
    """
    Find all common available meeting slots.

    Every participant must be available
    for the complete meeting duration.
    """

    if not availability_list:
        return []

    # -----------------------------------------------------
    # Get all participants
    # -----------------------------------------------------

    all_participants = set()

    for row in availability_list:

        all_participants.add(
            row["participant_email"]
        )

    # -----------------------------------------------------
    # Group availability by date
    # -----------------------------------------------------

    date_groups = {}

    for row in availability_list:

        date = row["available_date"]

        if date not in date_groups:
            date_groups[date] = []

        date_groups[date].append(row)

    results = []

    # -----------------------------------------------------
    # Process each date
    # -----------------------------------------------------

    for date in sorted(date_groups.keys()):

        slots = date_groups[date]

        # Participants available on this date
        participants_on_date = set(
            row["participant_email"]
            for row in slots
        )

        # If even one participant has no availability
        # on this date, skip the date.
        if participants_on_date != all_participants:
            continue

        # -------------------------------------------------
        # Generate candidate start times
        # -------------------------------------------------

        candidate_times = set()

        for row in slots:

            candidate_times.add(
                row["start_time"]
            )

        candidate_times = sorted(
            candidate_times
        )

        # -------------------------------------------------
        # Test each candidate
        # -------------------------------------------------

        for candidate_start in candidate_times:

            start_obj = datetime.strptime(
                candidate_start,
                "%H:%M"
            )

            end_obj = (
                start_obj
                + timedelta(
                    minutes=duration_minutes
                )
            )

            candidate_end = end_obj.strftime(
                "%H:%M"
            )

            # Do not allow meeting beyond midnight
            if end_obj.day != start_obj.day:
                continue

            everyone_available = True

            # -------------------------------------------------
            # Check every participant
            # -------------------------------------------------

            for participant in all_participants:

                participant_available = False

                for row in slots:

                    if (
                        row["participant_email"]
                        != participant
                    ):
                        continue

                    if (
                        row["start_time"]
                        <= candidate_start
                        and
                        row["end_time"]
                        >= candidate_end
                    ):

                        participant_available = True
                        break

                if not participant_available:

                    everyone_available = False
                    break

            # -------------------------------------------------
            # Common slot found
            # -------------------------------------------------

            if everyone_available:

                latest_start = max(
                    row["start_time"]
                    for row in slots
                )

                earliest_end = min(
                    row["end_time"]
                    for row in slots
                )

                common_start_obj = datetime.strptime(
                    latest_start,
                    "%H:%M"
                )

                common_end_obj = datetime.strptime(
                    earliest_end,
                    "%H:%M"
                )

                common_minutes = int(
                    (
                        common_end_obj
                        - common_start_obj
                    ).total_seconds() / 60
                )

                results.append({

                    "date": date,

                    "latest_start": latest_start,

                    "earliest_end": earliest_end,

                    "recommended_start":
                        candidate_start,

                    "recommended_end":
                        candidate_end,

                    "duration":
                        duration_minutes,

                    "common_minutes":
                        common_minutes

                })

    return results


# =========================================================
# SMART SLOT RANKING
# =========================================================

def rank_slots(slots):

    if not slots:
        return []

    """
    Rank slots using a simple smart scoring system.

    Higher score = better recommendation.
    """

    for slot in slots:

        score = 0

        # Prefer larger common availability
        score += slot["common_minutes"]

        # Prefer morning / normal working hours
        try:

            start_hour = int(
                slot["recommended_start"].split(":")[0]
            )

            if 9 <= start_hour <= 17:
                score += 30

            # Avoid very early meetings
            if start_hour < 8:
                score -= 20

            # Avoid very late meetings
            if start_hour >= 18:
                score -= 20

        except (ValueError, IndexError):
            pass

        slot["score"] = score

    # Highest score first
    slots.sort(
        key=lambda x: (
            -x["score"],
            x["date"],
            x["recommended_start"]
        )
    )

    return slots


# =========================================================
# FIND SLOT PAGE
# =========================================================

@app.route(
    "/meeting/<int:meeting_id>/find_slot",
    methods=["GET", "POST"]
)
@login_required
def find_slot(meeting_id):

    conn = get_db_connection()

    # -----------------------------------------------------
    # Get meeting
    # -----------------------------------------------------

    meeting = conn.execute("""
        SELECT *
        FROM meetings
        WHERE id = ?
        AND organizer_id = ?
    """, (
        meeting_id,
        session["user_id"]
    )).fetchone()

    if not meeting:

        conn.close()

        flash(
            "Meeting not found.",
            "danger"
        )

        return redirect(
            url_for("dashboard")
        )

    # -----------------------------------------------------
    # Get participants
    # -----------------------------------------------------

    participants = conn.execute("""
        SELECT *
        FROM participants
        WHERE meeting_id = ?
    """, (meeting_id,)).fetchall()

    # -----------------------------------------------------
    # Get availability
    # -----------------------------------------------------

    availability_list = conn.execute("""
        SELECT *
        FROM availability
        WHERE meeting_id = ?
        ORDER BY available_date,
                 start_time
    """, (meeting_id,)).fetchall()

    conn.close()

    # -----------------------------------------------------
    # Validate participants
    # -----------------------------------------------------

    if not participants:

        flash(
            "Please add participants first.",
            "warning"
        )

        return redirect(
            url_for(
                "add_participants",
                meeting_id=meeting_id
            )
        )

    # -----------------------------------------------------
    # Validate availability
    # -----------------------------------------------------

    if not availability_list:

        flash(
            "Please add participant availability first.",
            "warning"
        )

        return redirect(
            url_for(
                "add_availability",
                meeting_id=meeting_id
            )
        )

    # -----------------------------------------------------
    # POST = run smart scheduler
    # -----------------------------------------------------

    if request.method == "POST":

        duration = request.form.get(
            "duration",
            str(meeting["duration"])
        )

        try:

            duration = int(duration)

            if duration <= 0:
                raise ValueError

        except ValueError:

            duration = int(
                meeting["duration"]
            )

        # Calculate slots
        slots = calculate_common_slots(
            availability_list,
            duration
        )

        # Rank slots
        slots = rank_slots(slots)

        # Best slot
        recommendation = (
            slots[0]
            if slots
            else None
        )

        return render_template(
            "suggestions.html",

            meeting=meeting,

            participants=participants,

            recommendation=recommendation,

            slots=slots,

            latest_start=(
                recommendation["latest_start"]
                if recommendation
                else None
            ),

            earliest_end=(
                recommendation["earliest_end"]
                if recommendation
                else None
            ),

            recommended_slot=(
                f'{recommendation["recommended_start"]} - '
                f'{recommendation["recommended_end"]}'
                if recommendation
                else None
            )
        )

    return render_template(
        "find_slot.html",

        meeting=meeting,

        participants=participants,

        availability=availability_list
    )


# =========================================================
# CONFIRM MEETING
# =========================================================

@app.route(
    "/meeting/<int:meeting_id>/confirm",
    methods=["POST"]
)
@login_required
def confirm_meeting(meeting_id):

    meeting_date = request.form.get(
        "meeting_date",
        ""
    ).strip()

    start_time = request.form.get(
        "start_time",
        ""
    ).strip()

    end_time = request.form.get(
        "end_time",
        ""
    ).strip()

    # -----------------------------------------------------
    # Validate
    # -----------------------------------------------------

    if not meeting_date or not start_time or not end_time:

        flash(
            "Meeting date and time are required.",
            "danger"
        )

        return redirect(
            url_for(
                "find_slot",
                meeting_id=meeting_id
            )
        )

    if start_time >= end_time:

        flash(
            "Invalid meeting time.",
            "danger"
        )

        return redirect(
            url_for(
                "find_slot",
                meeting_id=meeting_id
            )
        )

    conn = get_db_connection()

    # -----------------------------------------------------
    # Verify meeting owner
    # -----------------------------------------------------

    meeting = conn.execute("""
        SELECT *
        FROM meetings
        WHERE id = ?
        AND organizer_id = ?
    """, (
        meeting_id,
        session["user_id"]
    )).fetchone()

    if not meeting:

        conn.close()

        flash(
            "Meeting not found.",
            "danger"
        )

        return redirect(
            url_for("dashboard")
        )

    # -----------------------------------------------------
    # Calculate duration
    # -----------------------------------------------------

    try:

        start_obj = datetime.strptime(
            start_time,
            "%H:%M"
        )

        end_obj = datetime.strptime(
            end_time,
            "%H:%M"
        )

        duration = int(
            (
                end_obj - start_obj
            ).total_seconds() / 60
        )

    except ValueError:

        duration = meeting["duration"]

    # -----------------------------------------------------
    # Update meeting
    # -----------------------------------------------------

    conn.execute("""
        UPDATE meetings

        SET
            meeting_date = ?,
            start_time = ?,
            end_time = ?,
            duration = ?,
            status = 'Scheduled'

        WHERE id = ?
        AND organizer_id = ?
    """, (
        meeting_date,
        start_time,
        end_time,
        duration,
        meeting_id,
        session["user_id"]
    ))

    # -----------------------------------------------------
    # Create participant confirmations
    # -----------------------------------------------------

    participants = conn.execute("""
        SELECT *
        FROM participants
        WHERE meeting_id = ?
    """, (meeting_id,)).fetchall()

    for participant in participants:

        existing = conn.execute("""
            SELECT id
            FROM meeting_confirmations
            WHERE meeting_id = ?
            AND participant_email = ?
        """, (
            meeting_id,
            participant["email"]
        )).fetchone()

        if not existing:

            conn.execute("""
                INSERT INTO meeting_confirmations
                (
                    meeting_id,
                    participant_email,
                    response
                )
                VALUES (?, ?, 'Pending')
            """, (
                meeting_id,
                participant["email"]
            ))

    conn.commit()
    conn.close()

    flash(
        "🎉 Meeting confirmed successfully!",
        "success"
    )

    return redirect(
        url_for(
            "meeting_details",
            meeting_id=meeting_id
        )
    )


# =========================================================
# MEETING DETAILS
# =========================================================

@app.route(
    "/meeting/<int:meeting_id>"
)
@login_required
def meeting_details(meeting_id):

    conn = get_db_connection()

    meeting = conn.execute("""
        SELECT
            meetings.*,

            users.name AS organizer_name,

            users.email AS organizer_email

        FROM meetings

        JOIN users
        ON meetings.organizer_id = users.id

        WHERE meetings.id = ?

        AND meetings.organizer_id = ?
    """, (
        meeting_id,
        session["user_id"]
    )).fetchone()

    if not meeting:

        conn.close()

        flash(
            "Meeting not found.",
            "danger"
        )

        return redirect(
            url_for("dashboard")
        )

    participants = conn.execute("""
        SELECT *
        FROM participants
        WHERE meeting_id = ?
        ORDER BY name ASC
    """, (meeting_id,)).fetchall()

    confirmations = conn.execute("""
        SELECT *
        FROM meeting_confirmations
        WHERE meeting_id = ?
    """, (meeting_id,)).fetchall()

    conn.close()

    return render_template(
        "meeting_details.html",

        meeting=meeting,

        participants=participants,

        confirmations=confirmations
    )


# =========================================================
# MY MEETINGS
# =========================================================

@app.route("/my_meetings")
@login_required
def my_meetings():

    conn = get_db_connection()

    meetings = conn.execute("""
        SELECT
            meetings.*,

            COUNT(participants.id)
            AS participant_count

        FROM meetings

        LEFT JOIN participants

        ON meetings.id =
           participants.meeting_id

        WHERE meetings.organizer_id = ?

        GROUP BY meetings.id

        ORDER BY
            meetings.meeting_date DESC,
            meetings.start_time DESC
    """, (
        session["user_id"],
    )).fetchall()

    conn.close()

    return render_template(
        "my_meetings.html",
        meetings=meetings
    )


# =========================================================
# CANCEL MEETING
# =========================================================

@app.route(
    "/meeting/<int:meeting_id>/cancel",
    methods=["POST"]
)
@login_required
def cancel_meeting(meeting_id):

    conn = get_db_connection()

    meeting = conn.execute("""
        SELECT id
        FROM meetings
        WHERE id = ?
        AND organizer_id = ?
    """, (
        meeting_id,
        session["user_id"]
    )).fetchone()

    if not meeting:

        conn.close()

        flash(
            "Meeting not found.",
            "danger"
        )

        return redirect(
            url_for("my_meetings")
        )

    conn.execute("""
        UPDATE meetings

        SET status = 'Cancelled'

        WHERE id = ?
        AND organizer_id = ?
    """, (
        meeting_id,
        session["user_id"]
    ))

    conn.commit()
    conn.close()

    flash(
        "Meeting cancelled successfully.",
        "success"
    )

    return redirect(
        url_for("my_meetings")
    )


# =========================================================
# COMPLETE MEETING
# =========================================================

@app.route(
    "/meeting/<int:meeting_id>/complete",
    methods=["POST"]
)
@login_required
def complete_meeting(meeting_id):

    conn = get_db_connection()

    conn.execute("""
        UPDATE meetings

        SET status = 'Completed'

        WHERE id = ?

        AND organizer_id = ?
    """, (
        meeting_id,
        session["user_id"]
    ))

    conn.commit()
    conn.close()

    flash(
        "Meeting marked as completed.",
        "success"
    )

    return redirect(
        url_for("my_meetings")
    )


# =========================================================
# DELETE DRAFT MEETING
# =========================================================

@app.route(
    "/meeting/<int:meeting_id>/delete",
    methods=["POST"]
)
@login_required
def delete_meeting(meeting_id):

    conn = get_db_connection()

    meeting = conn.execute("""
        SELECT id, status
        FROM meetings
        WHERE id = ?
        AND organizer_id = ?
    """, (
        meeting_id,
        session["user_id"]
    )).fetchone()

    if not meeting:

        conn.close()

        flash(
            "Meeting not found.",
            "danger"
        )

        return redirect(
            url_for("my_meetings")
        )

    conn.execute("""
        DELETE FROM meetings
        WHERE id = ?
        AND organizer_id = ?
    """, (
        meeting_id,
        session["user_id"]
    ))

    conn.commit()
    conn.close()

    flash(
        "Meeting deleted successfully.",
        "success"
    )

    return redirect(
        url_for("my_meetings")
    )


# =========================================================
# RUN APPLICATION
# =========================================================

if __name__ == "__main__":

    # Create database automatically
    create_database()

    print("=" * 65)
    print("       SMART MEETING SCHEDULER & COORDINATOR AGENT")
    print("=" * 65)
    print(f"Database : {DATABASE}")
    print("Website  : http://127.0.0.1:5000")
    print("=" * 65)

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=True
    )