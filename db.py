import sqlite3
import os
from werkzeug.security import generate_password_hash

DB_PATH = os.path.join(os.path.dirname(__file__), "hostel.db")
SCHEMA_PATH = os.path.join(os.path.dirname(__file__), "schema.sql")


def get_conn():
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    conn.execute("PRAGMA cache_size = -64000") # 64MB Memory Cache
    conn.execute("PRAGMA temp_store = MEMORY")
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


