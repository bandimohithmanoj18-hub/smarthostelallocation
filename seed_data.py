"""
Module 1: High-Performance Industry-Grade Dataset Seeder
Generates: Hostels with Wardens & Mess link, Floors with Year restrictions,
AC/Non-AC Rooms, Mutual Buddy Pairs, Medical Flags, and Admin/Student Accounts using Batch Transactions.
"""
import random
from werkzeug.security import generate_password_hash
from db import get_conn, init_db, ensure_default_admin

FIRST_NAMES = [
    "Rahul", "Priya", "Arjun", "Sneha", "Vikram", "Anita", "Karthik", "Divya",
    "Suresh", "Meera", "Rajesh", "Kavya", "Aditya", "Pooja", "Manoj", "Ritu",
    "Sanjay", "Neha", "Ganesh", "Lakshmi", "Vijay", "Swathi", "Naveen", "Deepa",
    "Arun", "Shalini", "Kiran", "Anjali", "Ravi", "Sowmya", "Abhinav", "Bhavana",
    "Chaitanya", "Deepika", "Eashwar", "Farhan", "Gautam", "Harini", "Ishaan", "Jyothi"
]
LAST_NAMES = [
    "Kumar", "Sharma", "Reddy", "Iyer", "Nair", "Menon", "Rao", "Gupta",
    "Verma", "Pillai", "Das", "Mishra", "Chatterjee", "Bose", "Patel", "Singh"
]
DEPARTMENTS = ["CSE", "ECE", "EEE", "MECH", "CIVIL", "IT", "AIDS", "BME"]
ROOM_TYPES = ["Single", "Duo", "Trio", "Quad"]
CAPACITY_MAP = {"Single": 1, "Duo": 2, "Trio": 3, "Quad": 4}
FEE_MAP = {"Single": 55000, "Duo": 42000, "Trio": 35000, "Quad": 28000}

HOSTEL_DEFS = [
    ("A Block", "BLK-A", "Male", "Pure Veg", "Dr. Ramesh Kumar", "+91 98765 43210", "ramesh.a@hostel.edu"),
    ("B Block", "BLK-B", "Male", "Non-Veg", "Prof. Suresh Nair", "+91 98765 43211", "suresh.b@hostel.edu"),
    ("C Block", "BLK-C", "Female", "Pure Veg", "Dr. Meena Sharma", "+91 98765 43212", "meena.c@hostel.edu"),
    ("D Block", "BLK-D", "Female", "Non-Veg", "Prof. Anitha Reddy", "+91 98765 43213", "anitha.d@hostel.edu"),
]


def seed(n_students=500, n_rooms=200, reset=True):
    if reset:
        init_db()

    conn = get_conn()
    cur = conn.cursor()

    # --- 1. Admin Account ---
    ensure_default_admin(conn)

    # --- 2. Hostels & Floors ---
    hostel_data = [] # list of (hostel_id, gender, name)
    floors_data = [] # list of (floor_id, hostel_id, floor_number, allowed_year, is_ground_floor)

    for name, code, gender, mess, warden, phone, email in HOSTEL_DEFS:
        cur.execute(
            "INSERT INTO hostels (name, code, gender, total_floors, mess_type, warden_name, warden_phone, warden_email) "
            "VALUES (?, ?, ?, 4, ?, ?, ?, ?)",
            (name, code, gender, mess, warden, phone, email)
        )
        hid = cur.lastrowid
        hostel_data.append((hid, gender, name))

        for fl_num in range(1, 5):
            is_ground = 1 if fl_num == 1 else 0
            cur.execute(
                "INSERT INTO floors (hostel_id, floor_number, allowed_year, is_ground_floor) "
                "VALUES (?, ?, ?, ?)",
                (hid, fl_num, fl_num, is_ground)
            )
            floors_data.append((cur.lastrowid, hid, fl_num, fl_num, is_ground))

    # --- 3. Batch Rooms Generation ---
    rooms_per_floor = n_rooms // len(floors_data)
    room_tuples = []
    room_counter = 0

    for fid, hid, fl_num, allowed_yr, is_ground in floors_data:
        for i in range(rooms_per_floor):
            r_type = random.choice(["Duo", "Trio", "Quad", "Single"])
            capacity = CAPACITY_MAP[r_type]
            ac_type = "AC" if random.random() < 0.35 else "Non-AC"
            bath_type = "Attached" if random.random() < 0.40 else "Common"
            base_fee = FEE_MAP[r_type] + (10000 if ac_type == "AC" else 0) + (5000 if bath_type == "Attached" else 0)
            room_num = f"{fl_num}{str(i + 1).zfill(2)}"

            room_tuples.append((hid, fid, room_num, r_type, ac_type, bath_type, capacity, 0, base_fee))
            room_counter += 1

    cur.executemany(
        "INSERT INTO rooms (hostel_id, floor_id, room_number, room_type, ac_type, bathroom_type, capacity, occupancy, fee_per_semester) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        room_tuples
    )

    # --- 4. Batch Students Generation ---
    student_tuples = []
    for idx in range(1, n_students + 1):
        gender = random.choice(["Male", "Female"])
        name = f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"
        dept = random.choice(DEPARTMENTS)
        year = random.randint(1, 4)
        gpa = round(random.uniform(6.0, 9.8), 2)
        is_med = 1 if random.random() < 0.06 else 0
        is_out = 1 if random.random() < 0.85 else 0

        eligible_hostels = [h[0] for h in hostel_data if h[1] == gender]
        pref_hostel_id = random.choice(eligible_hostels)
        pref_room_type = random.choice(["Single", "Duo", "Trio", "Quad"])
        pref_ac = random.choice(["AC", "Non-AC"])
        pref_bath = random.choice(["Attached", "Common"])
        pref_mess = random.choice(["Pure Veg", "Non-Veg"])

        student_tuples.append((name, gender, dept, year, gpa, is_med, is_out, pref_hostel_id, pref_room_type, pref_ac, pref_bath, pref_mess, 'Pending'))

    cur.executemany(
        "INSERT INTO students (name, gender, department, year, gpa, is_medical_priority, "
        "is_outstation, pref_hostel_id, pref_room_type, pref_ac, pref_bathroom, pref_mess, status) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        student_tuples
    )

    # Retrieve generated student IDs for user account creation
    student_rows = cur.execute("SELECT student_id FROM students ORDER BY student_id").fetchall()
    default_pass_hash = generate_password_hash("pass123")
    user_tuples = [(f"student{idx+1}", default_pass_hash, "student", row["student_id"]) for idx, row in enumerate(student_rows)]
    
    cur.executemany(
        "INSERT INTO users (username, password, role, student_id) VALUES (?, ?, ?, ?)",
        user_tuples
    )

    # --- 5. Generate Mutual Buddy Pairings ---
    student_ids = [r["student_id"] for r in student_rows]
    n_buddies = int(n_students * 0.2)
    sample_students = random.sample(student_ids, k=n_buddies)
    
    buddy_updates = []
    for i in range(0, len(sample_students) - 1, 2):
        s1 = sample_students[i]
        s2 = sample_students[i + 1]
        buddy_updates.append((s2, s1))
        buddy_updates.append((s1, s2))

    cur.executemany("UPDATE students SET buddy_student_id = ? WHERE student_id = ?", buddy_updates)

    conn.commit()
    conn.close()

    return {
        "hostels": len(HOSTEL_DEFS),
        "floors": len(floors_data),
        "rooms": room_counter,
        "students": n_students,
        "admin_user": "admin / admin123"
    }


if __name__ == "__main__":
    res = seed()
    print(f"Seeded: {res}")
