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
    except Exception:
        pass

    return conn


def init_db():
    """(Re)creates all tables cleanly and initializes default admin."""
    conn = get_conn()
    with open(SCHEMA_PATH, "r") as f:
        conn.executescript(f.read())
    conn.commit()
    
    # Ensure default Admin account exists
    ensure_default_admin(conn)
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


def reset_db_clean():
    """Wipes all data and re-creates empty tables with default admin account."""
    init_db()


def db_exists():
    return os.path.exists(DB_PATH)


