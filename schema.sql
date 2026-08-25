DROP TABLE IF EXISTS maintenance_tickets;
DROP TABLE IF EXISTS leave_requests;
DROP TABLE IF EXISTS room_change_requests;
DROP TABLE IF EXISTS waiting_list;
DROP TABLE IF EXISTS users;
DROP TABLE IF EXISTS students;
DROP TABLE IF EXISTS rooms;
DROP TABLE IF EXISTS floors;
DROP TABLE IF EXISTS hostels;

CREATE TABLE hostels (
    hostel_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    code TEXT NOT NULL,
    gender TEXT NOT NULL CHECK(gender IN ('Male', 'Female')),
    total_floors INTEGER NOT NULL DEFAULT 4,
    mess_type TEXT NOT NULL DEFAULT 'Pure Veg', -- 'Pure Veg', 'Non-Veg', 'Flexi'
    warden_name TEXT,
    warden_phone TEXT,
    warden_email TEXT
);

CREATE TABLE floors (
    floor_id INTEGER PRIMARY KEY AUTOINCREMENT,
    hostel_id INTEGER NOT NULL,
    floor_number INTEGER NOT NULL, -- 0 for Ground Floor, 1 for 1st Floor, etc.
    allowed_year INTEGER, -- 1, 2, 3, 4 or NULL for Any Year
    is_ground_floor INTEGER DEFAULT 0,
    FOREIGN KEY(hostel_id) REFERENCES hostels(hostel_id) ON DELETE CASCADE
);

CREATE TABLE rooms (
    room_id INTEGER PRIMARY KEY AUTOINCREMENT,
    hostel_id INTEGER NOT NULL,
    floor_id INTEGER NOT NULL,
    room_number TEXT NOT NULL,
    room_type TEXT NOT NULL CHECK(room_type IN ('Single', 'Duo', 'Trio', 'Quad')),
    ac_type TEXT NOT NULL DEFAULT 'Non-AC' CHECK(ac_type IN ('AC', 'Non-AC')),
    bathroom_type TEXT NOT NULL DEFAULT 'Common' CHECK(bathroom_type IN ('Attached', 'Common')),
    capacity INTEGER NOT NULL,
    occupancy INTEGER NOT NULL DEFAULT 0,
    fee_per_semester INTEGER NOT NULL DEFAULT 35000,
    FOREIGN KEY(hostel_id) REFERENCES hostels(hostel_id) ON DELETE CASCADE,
    FOREIGN KEY(floor_id) REFERENCES floors(floor_id) ON DELETE CASCADE
);

CREATE TABLE students (
    student_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    name TEXT NOT NULL,
    gender TEXT NOT NULL CHECK(gender IN ('Male', 'Female')),
    department TEXT NOT NULL,
    year INTEGER NOT NULL DEFAULT 1 CHECK(year BETWEEN 1 AND 4),
    gpa REAL NOT NULL DEFAULT 7.5,
    is_medical_priority INTEGER NOT NULL DEFAULT 0,
    is_outstation INTEGER NOT NULL DEFAULT 1,
    buddy_student_id INTEGER,
    pref_hostel_id INTEGER,
    pref_room_type TEXT DEFAULT 'Duo',
    pref_ac TEXT DEFAULT 'Non-AC',
    pref_bathroom TEXT DEFAULT 'Attached',
    pref_mess TEXT DEFAULT 'Pure Veg',
    budget_tier TEXT DEFAULT 'Standard',
    allocated_room_id INTEGER,
    status TEXT NOT NULL DEFAULT 'Pending', -- Pending / Allocated / Waiting
    FOREIGN KEY(user_id) REFERENCES users(user_id),
    FOREIGN KEY(pref_hostel_id) REFERENCES hostels(hostel_id),
    FOREIGN KEY(allocated_room_id) REFERENCES rooms(room_id)
);

CREATE TABLE users (
    user_id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('admin', 'student')),
    student_id INTEGER,
    FOREIGN KEY(student_id) REFERENCES students(student_id) ON DELETE CASCADE
);

CREATE TABLE waiting_list (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL,
    request_time TEXT NOT NULL,
    priority INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY(student_id) REFERENCES students(student_id)
);

CREATE TABLE room_change_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL,
    current_room_id INTEGER,
    requested_room_id INTEGER NOT NULL,
    reason TEXT,
    status TEXT NOT NULL DEFAULT 'Pending', -- Pending / Approved / Rejected
    FOREIGN KEY(student_id) REFERENCES students(student_id),
    FOREIGN KEY(current_room_id) REFERENCES rooms(room_id),
    FOREIGN KEY(requested_room_id) REFERENCES rooms(room_id)
);

CREATE TABLE leave_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL,
    leave_type TEXT NOT NULL DEFAULT 'Weekend Outpass',
    from_date TEXT NOT NULL,
    to_date TEXT NOT NULL,
    destination TEXT NOT NULL,
    parent_phone TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'Pending', -- Pending / Approved / Rejected
    FOREIGN KEY(student_id) REFERENCES students(student_id)
);

CREATE TABLE maintenance_tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL,
    room_id INTEGER,
    category TEXT NOT NULL CHECK(category IN ('Electrical', 'Plumbing', 'Wi-Fi', 'Furniture', 'Other')),
    description TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'Open', -- Open / In Progress / Resolved
    created_at TEXT NOT NULL,
    FOREIGN KEY(student_id) REFERENCES students(student_id),
    FOREIGN KEY(room_id) REFERENCES rooms(room_id)
);

CREATE INDEX IF NOT EXISTS idx_students_status ON students(status);
CREATE INDEX IF NOT EXISTS idx_students_year ON students(year DESC);
CREATE INDEX IF NOT EXISTS idx_rooms_floor ON rooms(floor_id);
CREATE INDEX IF NOT EXISTS idx_floors_hostel ON floors(hostel_id);
