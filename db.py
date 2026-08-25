import sqlite3
import os
import shutil
from werkzeug.security import generate_password_hash

def get_db_path():
    if os.environ.get("VERCEL") or os.environ.get("AWS_LAMBDA_FUNCTION_NAME") or not os.access(os.path.dirname(__file__), os.W_OK):
        tmp_db = "/tmp/hostel.db"
        orig_db = os.path.join(os.path.dirname(__file__), "hostel.db")
        if not os.path.exists(tmp_db) and os.path.exists(orig_db):
            try:
                shutil.copy2(orig_db, tmp_db)
            except Exception:
                pass
        return tmp_db
    return os.path.join(os.path.dirname(__file__), "hostel.db")

DB_PATH = get_db_path()
SCHEMA_PATH = os.path.join(os.path.dirname(__file__), "schema.sql")


def get_conn():
    db_path = get_db_path()
    conn = sqlite3.connect(db_path, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        conn.execute("PRAGMA journal_mode = WAL")
    except Exception:
        pass
    conn.execute("PRAGMA temp_store = MEMORY")

    # Auto init tables if DB is empty
    try:
        table = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='users'").fetchone()
        if not table:
            with open(SCHEMA_PATH, "r") as f:
                conn.executescript(f.read())
            ensure_default_admin(conn)
            ensure_default_structures(conn)
    except Exception:
        pass

    return conn


def init_db():
    """(Re)creates all tables cleanly and initializes default admin and hostel structures."""
    conn = get_conn()
    with open(SCHEMA_PATH, "r") as f:
        conn.executescript(f.read())
    conn.commit()
    
    # Ensure default Admin account & hostel structures exist
    ensure_default_admin(conn)
    ensure_default_structures(conn)
    conn.close()


def ensure_default_admin(conn=None):
    close_conn = False
    if conn is None:
        conn = get_conn()
        close_conn = True

    admin = conn.execute("SELECT * FROM users WHERE role = 'admin'").fetchone()
    if not admin:
        hashed_password = generate_password_hash("admin123")
        conn.execute(
            "INSERT INTO users (username, password, role) VALUES (?, ?, ?)",
            ("admin", hashed_password, "admin")
        )
        conn.commit()

    if close_conn:
        conn.close()


def ensure_default_structures(conn=None):
    close_conn = False
    if conn is None:
        conn = get_conn()
        close_conn = True

    try:
        hostels_count = conn.execute("SELECT COUNT(*) FROM hostels").fetchone()[0]
        if hostels_count == 0:
            hostel_defs = [
                ("A Block", "BLK-A", "Male", "Pure Veg", "Dr. Ramesh Kumar", "+91 98765 43210", "ramesh.a@hostel.edu"),
                ("B Block", "BLK-B", "Male", "Non-Veg", "Prof. Suresh Nair", "+91 98765 43211", "suresh.b@hostel.edu"),
                ("C Block", "BLK-C", "Female", "Pure Veg", "Dr. Meena Sharma", "+91 98765 43212", "meena.c@hostel.edu"),
                ("D Block", "BLK-D", "Female", "Non-Veg", "Prof. Anitha Reddy", "+91 98765 43213", "anitha.d@hostel.edu"),
            ]
            
            cur = conn.cursor()
            for name, code, gender, mess, warden, phone, email in hostel_defs:
                cur.execute(
                    "INSERT INTO hostels (name, code, gender, total_floors, mess_type, warden_name, warden_phone, warden_email) "
                    "VALUES (?, ?, ?, 4, ?, ?, ?, ?)",
                    (name, code, gender, mess, warden, phone, email)
                )
                hid = cur.lastrowid

                for fl_num in range(1, 5):
                    is_ground = 1 if fl_num == 1 else 0
                    cur.execute(
                        "INSERT INTO floors (hostel_id, floor_number, allowed_year, is_ground_floor) "
                        "VALUES (?, ?, ?, ?)",
                        (hid, fl_num, fl_num, is_ground)
                    )
                    fid = cur.lastrowid

                    # 5 Rooms per floor
                    for i in range(1, 6):
                        r_type = "Duo" if i % 2 == 0 else ("Single" if i == 1 else "Trio")
                        capacity = {"Single": 1, "Duo": 2, "Trio": 3, "Quad": 4}[r_type]
                        ac_type = "AC" if i % 2 == 1 else "Non-AC"
                        bath_type = "Attached" if i <= 3 else "Common"
                        fee = 35000 + (10000 if ac_type == "AC" else 0) + (5000 if bath_type == "Attached" else 0)
                        r_num = f"{fl_num}{str(i).zfill(2)}"

                        cur.execute(
                            "INSERT INTO rooms (hostel_id, floor_id, room_number, room_type, ac_type, bathroom_type, capacity, occupancy, fee_per_semester) "
                            "VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?)",
                            (hid, fid, r_num, r_type, ac_type, bath_type, capacity, fee)
                        )
            conn.commit()
    except Exception:
        pass

    if close_conn:
        conn.close()


def reset_db_clean():
    """Wipes all data and re-creates empty tables with default admin account and hostel structures."""
    init_db()


def db_exists():
    return os.path.exists(DB_PATH)


