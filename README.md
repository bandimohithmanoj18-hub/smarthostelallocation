# Smart Hostel Room Allocation System — v1 (Minimal Build)

A working two-module implementation:

- **Module 1 — Student & Hostel Room Data Management**: web portal for student
  registration, hostel/room preference submission, and dataset seeding.
- **Module 2 — Room Allocation & Constraint Satisfaction Engine**: a real
  backtracking algorithm that allocates rooms, plus room-change requests,
  waiting list, and vacancy handling.

## Stack
- Backend: Python + Flask
- Database: SQLite (built into Python, zero setup)
- Algorithm: Backtracking / recursive constraint satisfaction
- Frontend: server-rendered HTML/CSS (no build step)

## Setup

```bash
cd hostel_system
pip install -r requirements.txt
python app.py
```

Then open **http://localhost:5000** in your browser.

## Quick Start

1. Go to **Admin** → click **Seed Data** to generate 500 students / 200 rooms
   across 4 hostels (2 male, 2 female), capacities 2–4.
2. Click **Run Allocation** to execute the backtracking engine.
3. Check **Reports** for the allocation report, occupancy report, hostel
   summary, waiting list, and room-change log.
4. Use **Student Registration** to add more students by hand (they'll show
   as "Pending" until you run allocation again).
5. Use **My Status** so a student can look up their own allocation by ID.
6. From **Admin**, you can:
   - **Vacate Seat** on any room — simulates a student leaving; the freed
     seat is automatically offered to the next eligible waiting student.
   - Submit a **Room Change Request** for a student — approved instantly if
     the target room has space and matches gender rules, otherwise the
     student is queued on the waiting list.

## How the Backtracking Engine Works (`allocation.py`)

For each pending student, in order:

1. Try rooms ranked by preference (preferred hostel + preferred room type
   scored first, then partial matches, then anything else).
2. Before assigning, check all constraints:
   - Room has an empty seat
   - Hostel gender matches student gender
   - Room capacity not exceeded
   - Student isn't already allocated
3. If a room passes, tentatively assign and recurse to the next student.
4. If a later student can't be placed under this configuration, the engine
   **backtracks**: it undoes the assignment and tries the next candidate
   room for the earlier student.
5. If a student truly has no valid room, they're placed on the **Waiting
   List** instead of blocking the run, and allocation continues for
   everyone else.

## Project Structure

```
hostel_system/
├── app.py            # Flask routes (both modules)
├── db.py             # SQLite connection helper
├── schema.sql         # Table definitions
├── seed_data.py       # Module 1: dataset generator
├── allocation.py       # Module 2: backtracking engine + room change/vacancy
├── requirements.txt
├── templates/          # Jinja2 HTML templates
└── static/style.css
```

## Notes on this v1 (minimal by design)

- Single SQLite file (`hostel.db`), created automatically on first run.
- No authentication — the Student Registration and My Status pages are
  open. Add login/roles before using this beyond a demo/capstone.
- Seeding is destructive (wipes and regenerates all data) — that's
  intentional for a minimal build/demo loop.
- Room-change/vacancy priority is a simple FIFO with a boolean priority
  flag; extend `waiting_list.priority` for more nuanced rules (e.g. year,
  seniority) later.
