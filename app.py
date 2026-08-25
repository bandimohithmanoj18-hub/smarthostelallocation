import csv
import io
import datetime
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, Response, session
from werkzeug.security import generate_password_hash, check_password_hash

from db import get_conn, db_exists, init_db, reset_db_clean
from seed_data import seed
from allocation import run_allocation, process_room_change, fill_vacancy, get_last_allocation_trace

app = Flask(__name__)
app.secret_key = "smart-hostel-industry-grade-key"


@app.before_request
def ensure_db():
    if not db_exists():
        init_db()


# ------------------------------------------------------ SESSION & ROLE DECORATORS
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to access this page.", "info")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated_function


def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session or session.get("role") != "admin":
            flash("Admin access privileges required.", "error")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated_function


def student_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session or session.get("role") != "student":
            flash("Student portal access required.", "error")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated_function


# ------------------------------------------------------ AUTHENTICATION & REGISTRATION
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()
        role = request.form.get("role", "student")

        conn = get_conn()
        user = conn.execute(
            "SELECT * FROM users WHERE LOWER(username) = LOWER(?) AND role = ?",
            (username, role)
        ).fetchone()
        conn.close()

        if user and (check_password_hash(user["password"], password) or user["password"] == password):
            session["user_id"] = user["user_id"]
            session["username"] = user["username"]
            session["role"] = user["role"]
            session["student_id"] = user["student_id"]

            flash(f"Welcome back, {user['username']}!", "success")
            if user["role"] == "admin":
                return redirect(url_for("admin"))
            else:
                return redirect(url_for("student_dashboard"))
        else:
            flash("Invalid username, password, or role selected.", "error")

    return render_template("login.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    conn = get_conn()
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()
        confirm_password = request.form.get("confirm_password", "").strip()
        name = request.form.get("name", "").strip()
        gender = request.form.get("gender", "Male")
        department = request.form.get("department", "").strip()
        year = int(request.form.get("year", 1))
        gpa = float(request.form.get("gpa", 7.5))
        is_medical = 1 if "is_medical_priority" in request.form else 0
        is_outstation = 1 if "is_outstation" in request.form else 0
        pref_hostel_id = request.form.get("pref_hostel_id")
        pref_hostel_id = int(pref_hostel_id) if pref_hostel_id and pref_hostel_id.isdigit() else None
        pref_room_type = request.form.get("pref_room_type", "Duo")
        pref_ac = request.form.get("pref_ac", "Non-AC")
        pref_bathroom = request.form.get("pref_bathroom", "Attached")
        pref_mess = request.form.get("pref_mess", "Pure Veg")

        if not username or not password or not name or not department:
            flash("Please fill in all required fields.", "error")
        elif len(password) < 4:
            flash("Password must be at least 4 characters long.", "error")
        elif password != confirm_password:
            flash("Passwords do not match.", "error")
        else:
            existing_user = conn.execute("SELECT user_id FROM users WHERE LOWER(username) = LOWER(?)", (username,)).fetchone()
            if existing_user:
                flash(f"Username '{username}' is already taken. Please choose another handle.", "error")
            else:
                cur = conn.cursor()
                cur.execute(
                    "INSERT INTO students (name, gender, department, year, gpa, is_medical_priority, is_outstation, "
                    "pref_hostel_id, pref_room_type, pref_ac, pref_bathroom, pref_mess, status) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Pending')",
                    (name, gender, department, year, gpa, is_medical, is_outstation, pref_hostel_id, pref_room_type, pref_ac, pref_bathroom, pref_mess)
                )
                student_id = cur.lastrowid

                hashed_pwd = generate_password_hash(password)
                cur.execute(
                    "INSERT INTO users (username, password, role, student_id) VALUES (?, ?, 'student', ?)",
                    (username, hashed_pwd, student_id)
                )
                user_id = cur.lastrowid
                conn.commit()

                # Automatically log student in
                session["user_id"] = user_id
                session["username"] = username
                session["role"] = "student"
                session["student_id"] = student_id

                conn.close()
                flash(f"Account created successfully! Welcome to HostelMatrix, {name}.", "success")
                return redirect(url_for("student_dashboard"))

    hostels = conn.execute("SELECT * FROM hostels ORDER BY name").fetchall()
    students = conn.execute("SELECT student_id, name, department, year, gender FROM students ORDER BY name").fetchall()
    conn.close()
    return render_template("register.html", hostels=hostels, students=students)


@app.route("/logout")
def logout():
    session.clear()
    flash("Logged out successfully.", "info")
    return redirect(url_for("login"))


# ------------------------------------------------------ HOME & COMMAND CENTER
@app.route("/")
def index():
    conn = get_conn()
    stats = {
        "students": conn.execute("SELECT COUNT(*) c FROM students").fetchone()["c"],
        "allocated": conn.execute("SELECT COUNT(*) c FROM students WHERE status='Allocated'").fetchone()["c"],
        "waiting": conn.execute("SELECT COUNT(*) c FROM students WHERE status='Waiting'").fetchone()["c"],
        "pending": conn.execute("SELECT COUNT(*) c FROM students WHERE status='Pending'").fetchone()["c"],
        "rooms": conn.execute("SELECT COUNT(*) c FROM rooms").fetchone()["c"],
        "hostels": conn.execute("SELECT COUNT(*) c FROM hostels").fetchone()["c"],
        "total_capacity": conn.execute("SELECT SUM(capacity) c FROM rooms").fetchone()["c"] or 0,
        "total_occupancy": conn.execute("SELECT SUM(occupancy) c FROM rooms").fetchone()["c"] or 0,
    }
    trace = get_last_allocation_trace()
    conn.close()
    return render_template("index.html", stats=stats, trace_summary=trace.get("summary"))


# ------------------------------------------------------ STUDENT PORTAL
@app.route("/student/dashboard")
@student_required
def student_dashboard():
    student_id = session.get("student_id")
    conn = get_conn()

    student = conn.execute("SELECT * FROM students WHERE student_id = ?", (student_id,)).fetchone()
    pref_hostel = conn.execute("SELECT name FROM hostels WHERE hostel_id = ?", (student["pref_hostel_id"],)).fetchone() if student and student["pref_hostel_id"] else None

    room = None
    hostel = None
    floor = None
    roommates = []

    if student and student["allocated_room_id"]:
        room = conn.execute("SELECT * FROM rooms WHERE room_id = ?", (student["allocated_room_id"],)).fetchone()
        if room:
            hostel = conn.execute("SELECT * FROM hostels WHERE hostel_id = ?", (room["hostel_id"],)).fetchone()
            floor = conn.execute("SELECT * FROM floors WHERE floor_id = ?", (room["floor_id"],)).fetchone()
            roommates = conn.execute(
                "SELECT student_id, name, department, year, gpa FROM students "
                "WHERE allocated_room_id = ? AND student_id != ?",
                (room["room_id"], student_id)
            ).fetchall()

    buddy = conn.execute("SELECT student_id, name FROM students WHERE student_id = ?", (student["buddy_student_id"],)).fetchone() if student and student["buddy_student_id"] else None

    leaves = conn.execute("SELECT * FROM leave_requests WHERE student_id = ? ORDER BY id DESC", (student_id,)).fetchall()
    tickets = conn.execute("SELECT * FROM maintenance_tickets WHERE student_id = ? ORDER BY id DESC", (student_id,)).fetchall()

    conn.close()
    return render_template(
        "student_dashboard.html",
        student=student,
        room=room,
        hostel=hostel,
        floor=floor,
        roommates=roommates,
        pref_hostel=pref_hostel,
        buddy=buddy,
        leaves=leaves,
        tickets=tickets
    )


@app.route("/student/preferences", methods=["GET", "POST"])
@student_required
def student_preferences():
    student_id = session.get("student_id")
    conn = get_conn()

    if request.method == "POST":
        pref_room_type = request.form["pref_room_type"]
        pref_ac = request.form["pref_ac"]
        pref_bathroom = request.form.get("pref_bathroom", "Attached")
        pref_mess = request.form["pref_mess"]
        pref_hostel_id = request.form.get("pref_hostel_id")
        pref_hostel_id = int(pref_hostel_id) if pref_hostel_id and pref_hostel_id.isdigit() else None
        buddy_id_raw = request.form.get("buddy_student_id", "").strip()
        buddy_student_id = int(buddy_id_raw) if buddy_id_raw.isdigit() else None
        is_medical = 1 if "is_medical_priority" in request.form else 0

        conn.execute(
            "UPDATE students SET pref_room_type = ?, pref_ac = ?, pref_bathroom = ?, pref_mess = ?, "
            "pref_hostel_id = ?, buddy_student_id = ?, is_medical_priority = ? "
            "WHERE student_id = ?",
            (pref_room_type, pref_ac, pref_bathroom, pref_mess, pref_hostel_id, buddy_student_id, is_medical, student_id)
        )

        # If buddy specified, update mutual link
        if buddy_student_id:
            conn.execute("UPDATE students SET buddy_student_id = ? WHERE student_id = ?", (student_id, buddy_student_id))

        conn.commit()
        conn.close()
        flash("Hostel preferences and buddy pairing updated successfully!", "success")
        return redirect(url_for("student_dashboard"))

    student = conn.execute("SELECT * FROM students WHERE student_id = ?", (student_id,)).fetchone()
    hostels = conn.execute("SELECT * FROM hostels WHERE gender = ?", (student["gender"],)).fetchall() if student else []
    eligible_buddies = conn.execute(
        "SELECT student_id, name, department, year FROM students WHERE gender = ? AND student_id != ? ORDER BY name",
        (student["gender"], student_id)
    ).fetchall() if student else []
    conn.close()

    return render_template("student_preferences.html", student=student, hostels=hostels, eligible_buddies=eligible_buddies)


@app.route("/student/leave", methods=["POST"])
@student_required
def student_leave_submit():
    student_id = session.get("student_id")
    leave_type = request.form["leave_type"]
    from_date = request.form["from_date"]
    to_date = request.form["to_date"]
    destination = request.form["destination"].strip()
    parent_phone = request.form["parent_phone"].strip()

    conn = get_conn()
    conn.execute(
        "INSERT INTO leave_requests (student_id, leave_type, from_date, to_date, destination, parent_phone, status) "
        "VALUES (?, ?, ?, ?, ?, ?, 'Pending')",
        (student_id, leave_type, from_date, to_date, destination, parent_phone)
    )
    conn.commit()
    conn.close()

    flash("Overnight Outpass Leave application submitted for Warden approval.", "success")
    return redirect(url_for("student_dashboard"))


@app.route("/student/maintenance", methods=["POST"])
@student_required
def student_maintenance_submit():
    student_id = session.get("student_id")
    category = request.form["category"]
    description = request.form["description"].strip()

    conn = get_conn()
    student = conn.execute("SELECT allocated_room_id FROM students WHERE student_id = ?", (student_id,)).fetchone()
    room_id = student["allocated_room_id"] if student and student["allocated_room_id"] else None

    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    conn.execute(
        "INSERT INTO maintenance_tickets (student_id, room_id, category, description, status, created_at) "
        "VALUES (?, ?, ?, ?, 'Open', ?)",
        (student_id, room_id, category, description, now)
    )
    conn.commit()
    conn.close()

    flash("Maintenance complaint ticket logged successfully.", "success")
    return redirect(url_for("student_dashboard"))


# ------------------------------------------------------ ADMIN CONFIG & OPERATIONS
@app.route("/admin")
@admin_required
def admin():
    conn = get_conn()
    rooms = conn.execute(
        "SELECT r.*, h.name as hostel_name, f.floor_number FROM rooms r "
        "JOIN hostels h ON h.hostel_id = r.hostel_id "
        "JOIN floors f ON f.floor_id = r.floor_id "
        "ORDER BY h.name, f.floor_number, r.room_number"
    ).fetchall()
    waiting = conn.execute(
        "SELECT s.*, w.priority, w.request_time FROM waiting_list w JOIN students s ON s.student_id = w.student_id "
        "ORDER BY w.priority DESC, s.year DESC, s.gpa DESC, w.request_time ASC"
    ).fetchall()
    conn.close()
    return render_template("admin.html", rooms=rooms, waiting=waiting)


@app.route("/admin/config", methods=["GET", "POST"])
@admin_required
def admin_config():
    conn = get_conn()
    if request.method == "POST":
        action = request.form.get("action")

        if action == "create_hostel":
            name = request.form["name"].strip()
            code = request.form["code"].strip()
            gender = request.form["gender"]
            mess_type = request.form["mess_type"]
            warden_name = request.form["warden_name"].strip()
            warden_phone = request.form["warden_phone"].strip()
            warden_email = request.form["warden_email"].strip()

            cur = conn.cursor()
            cur.execute(
                "INSERT INTO hostels (name, code, gender, total_floors, mess_type, warden_name, warden_phone, warden_email) "
                "VALUES (?, ?, ?, 4, ?, ?, ?, ?)",
                (name, code, gender, mess_type, warden_name, warden_phone, warden_email)
            )
            hid = cur.lastrowid
            # Default 4 floors
            for fl_num in range(1, 5):
                cur.execute(
                    "INSERT INTO floors (hostel_id, floor_number, allowed_year, is_ground_floor) VALUES (?, ?, ?, ?)",
                    (hid, fl_num, fl_num, 1 if fl_num == 1 else 0)
                )
            conn.commit()
            flash(f"Hostel Block '{name}' ({gender}) created with 4 Floors and Warden details.", "success")

        elif action == "add_floor":
            hostel_id = int(request.form["hostel_id"])
            floor_number = int(request.form["floor_number"])
            allowed_year = request.form.get("allowed_year")
            allowed_year = int(allowed_year) if allowed_year and allowed_year.isdigit() else None
            is_ground = 1 if "is_ground_floor" in request.form or floor_number == 0 else 0

            cur = conn.cursor()
            cur.execute(
                "INSERT INTO floors (hostel_id, floor_number, allowed_year, is_ground_floor) VALUES (?, ?, ?, ?)",
                (hostel_id, floor_number, allowed_year, is_ground)
            )
            cur.execute("UPDATE hostels SET total_floors = MAX(total_floors, ?) WHERE hostel_id = ?", (floor_number, hostel_id))
            conn.commit()
            flash(f"Floor {floor_number} added to Hostel Block successfully.", "success")

        elif action == "create_room":
            hostel_id = int(request.form["hostel_id"])
            floor_id = int(request.form["floor_id"])
            room_number = request.form["room_number"].strip()
            room_type = request.form["room_type"]
            ac_type = request.form.get("ac_type", "Non-AC")
            bathroom_type = request.form.get("bathroom_type", "Common")
            capacity = {"Single": 1, "Duo": 2, "Trio": 3, "Quad": 4}[room_type]
            fee = int(request.form.get("fee_per_semester", 35000))

            conn.execute(
                "INSERT INTO rooms (hostel_id, floor_id, room_number, room_type, ac_type, bathroom_type, capacity, occupancy, fee_per_semester) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?)",
                (hostel_id, floor_id, room_number, room_type, ac_type, bathroom_type, capacity, fee)
            )
            conn.commit()
            flash(f"Room {room_number} ({room_type}, {ac_type}, {bathroom_type} Washroom) added successfully.", "success")

        elif action == "create_rooms_batch":
            floor_id = int(request.form["floor_id"])
            floor = conn.execute("SELECT hostel_id, floor_number FROM floors WHERE floor_id = ?", (floor_id,)).fetchone()
            if floor:
                hostel_id = floor["hostel_id"]
                prefix = request.form.get("prefix", "").strip() or str(floor["floor_number"])
                start_index = int(request.form.get("start_index", 1))
                count = int(request.form.get("count", 10))
                room_type = request.form["room_type"]
                ac_type = request.form.get("ac_type", "Non-AC")
                bathroom_type = request.form.get("bathroom_type", "Common")
                capacity = {"Single": 1, "Duo": 2, "Trio": 3, "Quad": 4}[room_type]
                fee = int(request.form.get("fee_per_semester", 35000))

                batch_tuples = []
                for i in range(count):
                    r_num = f"{prefix}{str(start_index + i).zfill(2)}"
                    batch_tuples.append((hostel_id, floor_id, r_num, room_type, ac_type, bathroom_type, capacity, fee))

                conn.executemany(
                    "INSERT INTO rooms (hostel_id, floor_id, room_number, room_type, ac_type, bathroom_type, capacity, occupancy, fee_per_semester) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?)",
                    batch_tuples
                )
                conn.commit()
                flash(f"Batch generated {count} rooms ({room_type}, {ac_type}, {bathroom_type}) on Floor {floor['floor_number']}.", "success")

        conn.close()
        return redirect(url_for("admin_config"))

    hostels = conn.execute("SELECT * FROM hostels ORDER BY name").fetchall()
    floors = conn.execute("SELECT f.*, h.name as hostel_name FROM floors f JOIN hostels h ON h.hostel_id = f.hostel_id ORDER BY h.name, f.floor_number").fetchall()
    rooms = conn.execute("SELECT r.*, h.name as hostel_name, f.floor_number FROM rooms r JOIN hostels h ON h.hostel_id = r.hostel_id JOIN floors f ON f.floor_id = r.floor_id ORDER BY h.name, f.floor_number, r.room_number").fetchall()
    conn.close()

    return render_template("admin_config.html", hostels=hostels, floors=floors, rooms=rooms)


@app.route("/admin/room/<int:room_id>/delete", methods=["POST"])
@admin_required
def admin_room_delete(room_id):
    conn = get_conn()
    room = conn.execute("SELECT * FROM rooms WHERE room_id = ?", (room_id,)).fetchone()
    if room and room["occupancy"] > 0:
        conn.close()
        flash(f"Cannot delete Room {room['room_number']} because it currently has {room['occupancy']} occupant(s). Vacate room first.", "error")
        return redirect(url_for("admin_config"))

    conn.execute("DELETE FROM rooms WHERE room_id = ?", (room_id,))
    conn.commit()
    conn.close()
    flash(f"Room deleted successfully.", "success")
    return redirect(url_for("admin_config"))


@app.route("/admin/hostel/<int:hostel_id>/delete", methods=["POST"])
@admin_required
def admin_hostel_delete(hostel_id):
    conn = get_conn()
    hostel = conn.execute("SELECT * FROM hostels WHERE hostel_id = ?", (hostel_id,)).fetchone()
    if hostel:
        conn.execute("DELETE FROM hostels WHERE hostel_id = ?", (hostel_id,))
        conn.commit()
        flash(f"Hostel Block '{hostel['name']}' deleted.", "success")
    conn.close()
    return redirect(url_for("admin_config"))


# ------------------------------------------------------ ADMIN STUDENT DIRECTORY
@app.route("/admin/students")
@admin_required
def admin_students():
    conn = get_conn()
    dept_filter = request.args.get("department", "").strip()
    year_filter = request.args.get("year", "").strip()

    query = (
        "SELECT s.*, r.room_number, h.name as hostel_name, u.username "
        "FROM students s "
        "LEFT JOIN rooms r ON r.room_id = s.allocated_room_id "
        "LEFT JOIN hostels h ON h.hostel_id = r.hostel_id "
        "LEFT JOIN users u ON u.student_id = s.student_id "
        "WHERE 1=1 "
    )
    params = []
    if dept_filter:
        query += " AND s.department = ? "
        params.append(dept_filter)
    if year_filter and year_filter.isdigit():
        query += " AND s.year = ? "
        params.append(int(year_filter))

    query += " ORDER BY s.student_id DESC"

    students_list = conn.execute(query, params).fetchall()
    available_rooms = conn.execute(
        "SELECT r.*, h.name as hostel_name, h.gender as hostel_gender FROM rooms r "
        "JOIN hostels h ON h.hostel_id = r.hostel_id "
        "WHERE r.occupancy < r.capacity ORDER BY h.name, r.room_number"
    ).fetchall()
    departments = [r[0] for r in conn.execute("SELECT DISTINCT department FROM students WHERE department IS NOT NULL ORDER BY department").fetchall()]

    conn.close()
    return render_template("admin_students.html", students=students_list, available_rooms=available_rooms, departments=departments, selected_dept=dept_filter, selected_year=year_filter)


@app.route("/admin/students/<int:student_id>/assign", methods=["POST"])
@admin_required
def admin_student_assign(student_id):
    target_room_id = int(request.form["allocated_room_id"])
    conn = get_conn()
    cur = conn.cursor()

    student = cur.execute("SELECT * FROM students WHERE student_id = ?", (student_id,)).fetchone()
    room = cur.execute("SELECT * FROM rooms WHERE room_id = ?", (target_room_id,)).fetchone()
    hostel = cur.execute("SELECT * FROM hostels WHERE hostel_id = ?", (room["hostel_id"],)).fetchone() if room else None

    if not student or not room or not hostel:
        conn.close()
        flash("Invalid student or room selection.", "error")
        return redirect(url_for("admin_students"))

    if room["occupancy"] >= room["capacity"]:
        conn.close()
        flash(f"Room {room['room_number']} is already at full capacity.", "error")
        return redirect(url_for("admin_students"))

    if hostel["gender"] != student["gender"]:
        conn.close()
        flash(f"Gender mismatch! Student is {student['gender']} but {hostel['name']} is a {hostel['gender']} hostel.", "error")
        return redirect(url_for("admin_students"))

    old_room_id = student["allocated_room_id"]
    if old_room_id:
        cur.execute("UPDATE rooms SET occupancy = MAX(occupancy - 1, 0) WHERE room_id = ?", (old_room_id,))

    cur.execute("UPDATE rooms SET occupancy = occupancy + 1 WHERE room_id = ?", (target_room_id,))
    cur.execute("UPDATE students SET allocated_room_id = ?, status = 'Allocated' WHERE student_id = ?", (target_room_id, student_id))
    cur.execute("DELETE FROM waiting_list WHERE student_id = ?", (student_id,))
    conn.commit()
    conn.close()

    flash(f"Manually assigned Student #{student_id} ({student['name']}) to Room {room['room_number']}.", "success")
    return redirect(url_for("admin_students"))


@app.route("/admin/students/<int:student_id>/unassign", methods=["POST"])
@admin_required
def admin_student_unassign(student_id):
    conn = get_conn()
    cur = conn.cursor()

    student = cur.execute("SELECT * FROM students WHERE student_id = ?", (student_id,)).fetchone()
    if student and student["allocated_room_id"]:
        room_id = student["allocated_room_id"]
        cur.execute("UPDATE rooms SET occupancy = MAX(occupancy - 1, 0) WHERE room_id = ?", (room_id,))
        cur.execute("UPDATE students SET allocated_room_id = NULL, status = 'Pending' WHERE student_id = ?", (student_id,))
        conn.commit()
        flash(f"Vacated room allocation for Student #{student_id} ({student['name']}).", "success")

    conn.close()
    return redirect(url_for("admin_students"))


@app.route("/admin/students/<int:student_id>/delete", methods=["POST"])
@admin_required
def admin_student_delete(student_id):
    conn = get_conn()
    cur = conn.cursor()

    student = cur.execute("SELECT * FROM students WHERE student_id = ?", (student_id,)).fetchone()
    if student:
        if student["allocated_room_id"]:
            cur.execute("UPDATE rooms SET occupancy = MAX(occupancy - 1, 0) WHERE room_id = ?", (student["allocated_room_id"],))
        cur.execute("DELETE FROM users WHERE student_id = ?", (student_id,))
        cur.execute("DELETE FROM students WHERE student_id = ?", (student_id,))
        conn.commit()
        flash(f"Student #{student_id} ({student['name']}) deleted.", "success")

    conn.close()
    return redirect(url_for("admin_students"))


@app.route("/admin/operations")
@admin_required
def admin_operations():
    conn = get_conn()
    leave_status = request.args.get("leave_status", "").strip()
    ticket_status = request.args.get("ticket_status", "").strip()

    leave_query = "SELECT l.*, s.name as student_name, s.department FROM leave_requests l JOIN students s ON s.student_id = l.student_id "
    leave_params = []
    if leave_status:
        leave_query += " WHERE l.status = ? "
        leave_params.append(leave_status)
    leave_query += " ORDER BY l.id DESC"
    leaves = conn.execute(leave_query, leave_params).fetchall()

    ticket_query = "SELECT t.*, s.name as student_name, r.room_number FROM maintenance_tickets t JOIN students s ON s.student_id = t.student_id LEFT JOIN rooms r ON r.room_id = t.room_id "
    ticket_params = []
    if ticket_status:
        ticket_query += " WHERE t.status = ? "
        ticket_params.append(ticket_status)
    ticket_query += " ORDER BY t.id DESC"
    tickets = conn.execute(ticket_query, ticket_params).fetchall()

    conn.close()
    return render_template("admin_operations.html", leaves=leaves, tickets=tickets, selected_leave_status=leave_status, selected_ticket_status=ticket_status)


@app.route("/admin/leave/<int:leave_id>/<status>", methods=["POST"])
@admin_required
def admin_leave_status(leave_id, status):
    conn = get_conn()
    conn.execute("UPDATE leave_requests SET status = ? WHERE id = ?", (status, leave_id))
    conn.commit()
    conn.close()
    flash(f"Leave Outpass #{leave_id} set to '{status}'.", "success")
    return redirect(url_for("admin_operations"))


@app.route("/admin/ticket/<int:ticket_id>/<status>", methods=["POST"])
@admin_required
def admin_ticket_status(ticket_id, status):
    conn = get_conn()
    conn.execute("UPDATE maintenance_tickets SET status = ? WHERE id = ?", (status, ticket_id))
    conn.commit()
    conn.close()
    flash(f"Maintenance Ticket #{ticket_id} updated to '{status}'.", "success")
    return redirect(url_for("admin_operations"))


@app.route("/admin/reset-db", methods=["POST"])
@admin_required
def admin_reset_db():
    reset_db_clean()
    flash("Database wiped and reset to clean slate. Default admin account ready: admin / admin123", "success")
    return redirect(url_for("admin"))


@app.route("/admin/seed", methods=["POST"])
@admin_required
def admin_seed():
    n_students = int(request.form.get("n_students", 500))
    n_rooms = int(request.form.get("n_rooms", 200))
    result = seed(n_students=n_students, n_rooms=n_rooms, reset=True)
    flash(f"Loaded demo dataset: {result['students']} students, {result['rooms']} rooms, {result['floors']} floors across {result['hostels']} hostels.", "success")
    return redirect(url_for("admin"))


@app.route("/admin/allocate", methods=["POST"])
@admin_required
def admin_allocate():
    result = run_allocation()
    flash(
        f"Multi-Constraint Allocation complete in {result['elapsed_ms']} ms! "
        f"Allocated: {result['allocated']}/{result['total_students']} | Waiting: {result['waiting']} | "
        f"Buddy Co-Allocations: {result['buddy_co_allocations']} | Medical Ground Floor Placements: {result['medical_ground_matches']}.",
        "success",
    )
    return redirect(url_for("visualizer"))


@app.route("/admin/vacate/<int:room_id>", methods=["POST"])
@admin_required
def admin_vacate(room_id):
    conn = get_conn()
    conn.execute("UPDATE rooms SET occupancy = MAX(occupancy - 1, 0) WHERE room_id = ?", (room_id,))
    conn.commit()
    conn.close()

    result = fill_vacancy(room_id)
    if result["status"] == "filled":
        flash(f"Seat vacated! Automatically refilled from waiting list by student {result['name']} (#{result['student_id']}).", "success")
    else:
        flash("Seat vacated. No eligible waiting student matching hostel gender found.", "info")
    return redirect(url_for("admin"))


@app.route("/admin/room-change", methods=["POST"])
@admin_required
def admin_room_change():
    student_id = int(request.form["student_id"])
    requested_room_id = int(request.form["requested_room_id"])
    result = process_room_change(student_id, requested_room_id)

    if result["status"] == "approved":
        flash(result["message"], "success")
    elif result["status"] == "waiting":
        flash(result["message"], "info")
    else:
        flash(result.get("message", "Error processing room change."), "error")
    return redirect(url_for("admin"))


# ------------------------------------------------------ VISUALIZER & ROOM MAP
@app.route("/visualizer")
def visualizer():
    return render_template("visualizer.html")


@app.route("/room-map")
def room_map():
    conn = get_conn()
    hostels = conn.execute("SELECT * FROM hostels ORDER BY name").fetchall()
    conn.close()
    return render_template("room_map.html", hostels=hostels)


# ------------------------------------------------------ API ENDPOINTS
@app.route("/api/visualizer")
def api_visualizer():
    trace = get_last_allocation_trace()
    return jsonify(trace)


@app.route("/api/rooms/grid")
def api_rooms_grid():
    conn = get_conn()
    hostels_rows = conn.execute("SELECT * FROM hostels ORDER BY name").fetchall()
    result = []

    for h in hostels_rows:
        floors_rows = conn.execute(
            "SELECT * FROM floors WHERE hostel_id = ? ORDER BY floor_number", (h["hostel_id"],)
        ).fetchall()

        floors_data = []
        for f in floors_rows:
            rooms_rows = conn.execute(
                "SELECT * FROM rooms WHERE floor_id = ? ORDER BY room_number", (f["floor_id"],)
            ).fetchall()

            rooms_data = []
            for r in rooms_rows:
                students_in_room = conn.execute(
                    "SELECT student_id, name, department, year, gpa, is_medical_priority FROM students WHERE allocated_room_id = ?",
                    (r["room_id"],)
                ).fetchall()

                rooms_data.append({
                    "room_id": r["room_id"],
                    "room_number": r["room_number"],
                    "room_type": r["room_type"],
                    "ac_type": r["ac_type"],
                    "bathroom_type": r["bathroom_type"],
                    "fee": r["fee_per_semester"],
                    "capacity": r["capacity"],
                    "occupancy": r["occupancy"],
                    "is_full": r["occupancy"] >= r["capacity"],
                    "students": [dict(s) for s in students_in_room]
                })

            floors_data.append({
                "floor_id": f["floor_id"],
                "floor_number": f["floor_number"],
                "allowed_year": f["allowed_year"],
                "is_ground_floor": bool(f["is_ground_floor"]),
                "rooms": rooms_data
            })

        result.append({
            "hostel_id": h["hostel_id"],
            "name": h["name"],
            "code": h["code"],
            "gender": h["gender"],
            "mess_type": h["mess_type"],
            "warden_name": h["warden_name"],
            "warden_phone": h["warden_phone"],
            "floors": floors_data
        })

    conn.close()
    return jsonify(result)


@app.route("/api/analytics")
def api_analytics():
    conn = get_conn()

    hostel_stats = conn.execute(
        "SELECT h.name, SUM(r.capacity) as capacity, SUM(r.occupancy) as occupancy "
        "FROM hostels h JOIN rooms r ON r.hostel_id = h.hostel_id GROUP BY h.hostel_id"
    ).fetchall()

    dept_stats = conn.execute(
        "SELECT department, COUNT(*) as total, "
        "SUM(CASE WHEN status='Allocated' THEN 1 ELSE 0 END) as allocated, "
        "SUM(CASE WHEN status='Waiting' THEN 1 ELSE 0 END) as waiting "
        "FROM students GROUP BY department"
    ).fetchall()

    room_type_stats = conn.execute(
        "SELECT room_type, COUNT(*) as count, SUM(capacity) as total_seats, SUM(occupancy) as occupied_seats "
        "FROM rooms GROUP BY room_type"
    ).fetchall()

    ac_stats = conn.execute(
        "SELECT ac_type, COUNT(*) as count, SUM(occupancy) as occupied_seats FROM rooms GROUP BY ac_type"
    ).fetchall()

    conn.close()
    trace = get_last_allocation_trace()

    return jsonify({
        "hostels": [dict(row) for row in hostel_stats],
        "departments": [dict(row) for row in dept_stats],
        "room_types": [dict(row) for row in room_type_stats],
        "ac_amenities": [dict(row) for row in ac_stats],
        "summary": trace.get("summary", {})
    })


@app.route("/api/export/<report_type>")
@admin_required
def api_export(report_type):
    conn = get_conn()
    output = io.StringIO()
    writer = csv.writer(output)

    if report_type == "allocation":
        writer.writerow(["Student ID", "Name", "Gender", "Dept", "Year", "GPA", "Medical", "Buddy ID", "Hostel", "Room", "Type", "AC", "Washroom", "Status"])
        rows = conn.execute(
            "SELECT s.student_id, s.name, s.gender, s.department, s.year, s.gpa, s.is_medical_priority, s.buddy_student_id, "
            "h.name as hostel_name, r.room_number, r.room_type, r.ac_type, r.bathroom_type, s.status "
            "FROM students s "
            "LEFT JOIN rooms r ON r.room_id = s.allocated_room_id "
            "LEFT JOIN hostels h ON h.hostel_id = r.hostel_id "
            "ORDER BY s.student_id"
        ).fetchall()
        for r in rows:
            writer.writerow([
                r["student_id"], r["name"], r["gender"], r["department"], r["year"], r["gpa"],
                "Yes" if r["is_medical_priority"] else "No", r["buddy_student_id"] or "None",
                r["hostel_name"] or "N/A", r["room_number"] or "N/A", r["room_type"] or "N/A", r["ac_type"] or "N/A", r["bathroom_type"] or "N/A", r["status"]
            ])
        filename = "master_allocation_report.csv"

    elif report_type == "waiting":
        writer.writerow(["Queue Pos", "Student ID", "Name", "Gender", "Dept", "Year", "GPA", "Medical", "Queued Time"])
        rows = conn.execute(
            "SELECT s.student_id, s.name, s.gender, s.department, s.year, s.gpa, s.is_medical_priority, w.request_time "
            "FROM waiting_list w JOIN students s ON s.student_id = w.student_id "
            "ORDER BY w.priority DESC, s.year DESC, s.gpa DESC, w.request_time ASC"
        ).fetchall()
        for idx, r in enumerate(rows, 1):
            writer.writerow([idx, r["student_id"], r["name"], r["gender"], r["department"], r["year"], r["gpa"], "Yes" if r["is_medical_priority"] else "No", r["request_time"]])
        filename = "waiting_list_queue.csv"

    elif report_type == "occupancy":
        writer.writerow(["Hostel Block", "Gender Isolation", "Total Capacity", "Total Occupancy", "Available Vacancies"])
        rows = conn.execute(
            "SELECT h.name as hostel_name, h.gender, SUM(r.capacity) as total_capacity, SUM(r.occupancy) as total_occupancy "
            "FROM hostels h LEFT JOIN rooms r ON r.hostel_id = h.hostel_id GROUP BY h.hostel_id"
        ).fetchall()
        for r in rows:
            cap = r["total_capacity"] or 0
            occ = r["total_occupancy"] or 0
            writer.writerow([r["hostel_name"], r["gender"], cap, occ, cap - occ])
        filename = "hostel_occupancy_report.csv"

    else:
        conn.close()
        return "Invalid report type", 400

    conn.close()
    output.seek(0)
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


# ------------------------------------------------------ REPORTS PAGE
@app.route("/reports")
def reports():
    conn = get_conn()
    allocation_report = conn.execute(
        "SELECT s.student_id, s.name, s.gender, s.department, s.year, s.gpa, s.is_medical_priority, "
        "h.name as hostel_name, r.room_number, r.room_type, r.ac_type, r.bathroom_type, s.status "
        "FROM students s "
        "LEFT JOIN rooms r ON r.room_id = s.allocated_room_id "
        "LEFT JOIN hostels h ON h.hostel_id = r.hostel_id "
        "ORDER BY s.student_id"
    ).fetchall()

    hostel_summary = conn.execute(
        "SELECT h.name as hostel_name, h.gender, h.warden_name, SUM(r.capacity) as total_capacity, SUM(r.occupancy) as total_occupancy "
        "FROM rooms r JOIN hostels h ON h.hostel_id = r.hostel_id GROUP BY h.hostel_id"
    ).fetchall()

    waiting_report = conn.execute(
        "SELECT s.student_id, s.name, s.gender, s.department, s.year, s.gpa, w.request_time, w.priority "
        "FROM waiting_list w JOIN students s ON s.student_id = w.student_id "
        "ORDER BY w.priority DESC, s.year DESC, s.gpa DESC, w.request_time ASC"
    ).fetchall()

    change_report = conn.execute(
        "SELECT c.*, s.name, r.room_number as req_room_number "
        "FROM room_change_requests c "
        "JOIN students s ON s.student_id = c.student_id "
        "LEFT JOIN rooms r ON r.room_id = c.requested_room_id "
        "ORDER BY c.id DESC"
    ).fetchall()

    departments = [row[0] for row in conn.execute("SELECT DISTINCT department FROM students WHERE department IS NOT NULL ORDER BY department").fetchall()]

    conn.close()
    return render_template(
        "reports.html",
        allocation_report=allocation_report,
        hostel_summary=hostel_summary,
        waiting_report=waiting_report,
        change_report=change_report,
        departments=departments,
    )


@app.route("/my-status", methods=["GET", "POST"])
def my_status():
    student = None
    room = None
    pref_hostel = None

    if request.method == "POST":
        student_id_str = request.form.get("student_id", "").strip()
        if student_id_str.isdigit():
            sid = int(student_id_str)
            conn = get_conn()
            student = conn.execute("SELECT * FROM students WHERE student_id = ?", (sid,)).fetchone()
            if student:
                if student["allocated_room_id"]:
                    room = conn.execute(
                        "SELECT r.*, h.name as hostel_name FROM rooms r JOIN hostels h ON h.hostel_id = r.hostel_id WHERE r.room_id = ?",
                        (student["allocated_room_id"],)
                    ).fetchone()
                if student["pref_hostel_id"]:
                    pref_hostel = conn.execute("SELECT * FROM hostels WHERE hostel_id = ?", (student["pref_hostel_id"],)).fetchone()
            conn.close()

    return render_template("my_status.html", student=student, room=room, pref_hostel=pref_hostel)


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)
