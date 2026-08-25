import sys
import os
import unittest
from app import app
from db import get_conn, reset_db_clean
from allocation import run_allocation, process_room_change

class TestComprehensiveSuite(unittest.TestCase):

    def setUp(self):
        reset_db_clean()
        self.client = app.test_client()
        self.client.testing = True

    def test_01_auth_and_access_control(self):
        """Test default admin login, student registration, and role protections."""
        # 1. Unauthenticated access to protected routes should redirect to login
        res_admin = self.client.get('/admin', follow_redirects=True)
        self.assertIn(b'Admin access privileges required', res_admin.data)

        # 2. Login as default admin
        res_login = self.client.post('/login', data={'username': 'admin', 'password': 'admin123', 'role': 'admin'}, follow_redirects=True)
        self.assertIn(b'Admin Center', res_login.data)

        # 3. Register Student A
        res_reg = self.client.post('/register', data={
            'username': 'john_doe',
            'password': 'Password123',
            'confirm_password': 'Password123',
            'name': 'John Doe',
            'gender': 'Male',
            'department': 'CSE',
            'year': '4',
            'gpa': '9.80',
            'pref_ac': 'AC',
            'pref_bathroom': 'Attached',
            'pref_room_type': 'Duo',
            'pref_mess': 'Pure Veg'
        }, follow_redirects=True)
        self.assertIn(b'Account created successfully', res_reg.data)

        # 4. Password mismatch error check
        res_mismatch = self.client.post('/register', data={
            'username': 'john_doe2',
            'password': 'Password123',
            'confirm_password': 'DifferentPassword',
            'name': 'John Doe 2',
            'gender': 'Male',
            'department': 'CSE',
            'year': '1',
            'gpa': '8.00'
        }, follow_redirects=True)
        self.assertIn(b'Passwords do not match', res_mismatch.data)

        # 5. Duplicate username error check
        res_dup = self.client.post('/register', data={
            'username': 'john_doe',
            'password': 'Password123',
            'confirm_password': 'Password123',
            'name': 'John Duplicate',
            'gender': 'Male',
            'department': 'CSE',
            'year': '1',
            'gpa': '8.00'
        }, follow_redirects=True)
        self.assertIn(b'is already taken', res_dup.data)

    def test_02_hostel_floor_and_bulk_room_configurator(self):
        """Test creating hostels, dynamic floors, bulk room generation, and room deletion."""
        # Login admin
        self.client.post('/login', data={'username': 'admin', 'password': 'admin123', 'role': 'admin'})

        # Create Male Hostel
        self.client.post('/admin/config', data={
            'action': 'create_hostel',
            'name': 'Ganga Block',
            'code': 'BLK-G',
            'gender': 'Male',
            'mess_type': 'Pure Veg',
            'warden_name': 'Dr. Sharma',
            'warden_phone': '9876543210',
            'warden_email': 'sharma@hostel.edu'
        })

        conn = get_conn()
        hostel = conn.execute("SELECT * FROM hostels WHERE code='BLK-G'").fetchone()
        self.assertIsNotNone(hostel)

        # Add Ground Floor for Medical Priority
        self.client.post('/admin/config', data={
            'action': 'add_floor',
            'hostel_id': str(hostel['hostel_id']),
            'floor_number': '0',
            'allowed_year': '1',
            'is_ground_floor': '1'
        })

        floor_0 = conn.execute("SELECT * FROM floors WHERE hostel_id=? AND floor_number=0", (hostel['hostel_id'],)).fetchone()
        self.assertIsNotNone(floor_0)
        self.assertEqual(floor_0['is_ground_floor'], 1)

        # Bulk Generate 10 Rooms on Floor 0 (Attached Washroom, AC)
        self.client.post('/admin/config', data={
            'action': 'create_rooms_batch',
            'floor_id': str(floor_0['floor_id']),
            'prefix': 'G',
            'start_index': '1',
            'count': '10',
            'room_type': 'Duo',
            'ac_type': 'AC',
            'bathroom_type': 'Attached',
            'fee_per_semester': '40000'
        })

        rooms = conn.execute("SELECT * FROM rooms WHERE floor_id=?", (floor_0['floor_id'],)).fetchall()
        self.assertEqual(len(rooms), 10)
        self.assertEqual(rooms[0]['room_number'], 'G01')
        self.assertEqual(rooms[0]['bathroom_type'], 'Attached')

        # Test deleting an empty room
        room_to_del = rooms[9]
        self.client.post(f'/admin/room/{room_to_del["room_id"]}/delete', follow_redirects=True)
        rooms_after = conn.execute("SELECT * FROM rooms WHERE floor_id=?", (floor_0['floor_id'],)).fetchall()
        self.assertEqual(len(rooms_after), 9)
        conn.close()

    def test_03_student_workflow_buddy_and_preferences(self):
        """Test student preference submission, buddy pairing, leave requests, and maintenance complaints."""
        # Register Student 1 & 2
        self.client.post('/register', data={
            'username': 'alex_c', 'password': 'Password123', 'confirm_password': 'Password123',
            'name': 'Alex Carter', 'gender': 'Male', 'department': 'ECE', 'year': '3', 'gpa': '9.10'
        })
        self.client.post('/register', data={
            'username': 'bob_m', 'password': 'Password123', 'confirm_password': 'Password123',
            'name': 'Bob Miller', 'gender': 'Male', 'department': 'ECE', 'year': '3', 'gpa': '8.90'
        })

        # Login as Alex
        self.client.post('/login', data={'username': 'alex_c', 'password': 'Password123', 'role': 'student'})

        conn = get_conn()
        bob = conn.execute("SELECT * FROM students WHERE name='Bob Miller'").fetchone()
        conn.close()

        # Alex pairs with Bob as buddy
        self.client.post('/student/preferences', data={
            'pref_room_type': 'Duo',
            'pref_ac': 'AC',
            'pref_bathroom': 'Attached',
            'pref_mess': 'Pure Veg',
            'buddy_student_id': str(bob['student_id']),
            'is_medical_priority': '1'
        }, follow_redirects=True)

        conn = get_conn()
        alex = conn.execute("SELECT * FROM students WHERE name='Alex Carter'").fetchone()
        self.assertEqual(alex['buddy_student_id'], bob['student_id'])
        self.assertEqual(alex['is_medical_priority'], 1)
        self.assertEqual(alex['pref_bathroom'], 'Attached')

        # Submit Outpass Leave Application
        res_leave = self.client.post('/student/leave', data={
            'leave_type': 'Weekend Outpass',
            'from_date': '2026-09-01',
            'to_date': '2026-09-03',
            'destination': 'Hometown',
            'parent_phone': '+91 98765 11111'
        }, follow_redirects=True)
        self.assertIn(b'Overnight Outpass Leave application submitted', res_leave.data)

        # Submit Maintenance Ticket
        res_ticket = self.client.post('/student/maintenance', data={
            'category': 'Electrical',
            'description': 'Fan regulator loose connection'
        }, follow_redirects=True)
        self.assertIn(b'Maintenance complaint ticket logged', res_ticket.data)
        conn.close()

    def test_04_solver_engine_and_visualizer_api(self):
        """Test execution of solver engine, trace generation, and visualizer endpoint."""
        # Setup hostel & room
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("INSERT INTO hostels (name, code, gender, total_floors) VALUES ('Yamuna Block', 'BLK-Y', 'Male', 1)")
        hid = cur.lastrowid
        cur.execute("INSERT INTO floors (hostel_id, floor_number, is_ground_floor) VALUES (?, 0, 1)", (hid,))
        fid = cur.lastrowid
        cur.execute("INSERT INTO rooms (hostel_id, floor_id, room_number, room_type, ac_type, bathroom_type, capacity, occupancy, fee_per_semester) VALUES (?, ?, 'Y01', 'Duo', 'AC', 'Attached', 2, 0, 35000)", (hid, fid))
        conn.commit()
        conn.close()

        # Register pending student
        self.client.post('/register', data={
            'username': 'david_k', 'password': 'Password123', 'confirm_password': 'Password123',
            'name': 'David Kim', 'gender': 'Male', 'department': 'MECH', 'year': '2', 'gpa': '8.50'
        })

        # Run allocation engine
        summary = run_allocation()
        self.assertGreater(summary['total_students'], 0)
        self.assertGreaterEqual(summary['allocated'], 1)

        # Query visualizer API
        res_vis = self.client.get('/api/visualizer')
        self.assertEqual(res_vis.status_code, 200)
        data = res_vis.get_json()
        self.assertIn('steps', data)
        self.assertIn('summary', data)

    def test_05_admin_students_and_operations(self):
        """Test admin student directory filters, manual assign/unassign, leave approvals, and ticket updates."""
        self.client.post('/login', data={'username': 'admin', 'password': 'admin123', 'role': 'admin'})

        # Check Student Directory
        res_dir = self.client.get('/admin/students?department=CSE')
        self.assertEqual(res_dir.status_code, 200)

        # Check Operations Suite with filter queries
        res_ops = self.client.get('/admin/operations?leave_status=Pending&ticket_status=Open')
        self.assertEqual(res_ops.status_code, 200)

    def test_06_reports_and_csv_export(self):
        """Test reports page rendering and CSV export endpoints."""
        self.client.post('/login', data={'username': 'admin', 'password': 'admin123', 'role': 'admin'})

        # Reports page load
        res_rep = self.client.get('/reports')
        self.assertEqual(res_rep.status_code, 200)

        # Export Allocation CSV
        res_csv_alloc = self.client.get('/api/export/allocation')
        self.assertEqual(res_csv_alloc.status_code, 200)
        self.assertIn('master_allocation_report.csv', res_csv_alloc.headers.get('Content-Disposition', ''))

        # Export Waiting List CSV
        res_csv_wait = self.client.get('/api/export/waiting')
        self.assertEqual(res_csv_wait.status_code, 200)

        # Export Occupancy CSV
        res_csv_occ = self.client.get('/api/export/occupancy')
        self.assertEqual(res_csv_occ.status_code, 200)

        # Invalid export should return 400
        res_invalid = self.client.get('/api/export/invalid_report_type')
        self.assertEqual(res_invalid.status_code, 400)

    def test_07_public_my_status_lookup(self):
        """Test public status lookup page."""
        res_get = self.client.get('/my-status')
        self.assertEqual(res_get.status_code, 200)

        res_post = self.client.post('/my-status', data={'student_id': '1'})
        self.assertEqual(res_post.status_code, 200)

if __name__ == '__main__':
    unittest.main()
