import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
import sqlite3
import abc
from datetime import datetime, timedelta
import calendar
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart


#      CONFIGURATION & CREDENTIALS

TWILIO_ACCOUNT_SID = "insert own credentials"
TWILIO_AUTH_TOKEN = "insert own credentials"
TWILIO_PHONE_NUMBER = "insert own credentials2"

SENDER_EMAIL = "insert own credentials"
SENDER_PASSWORD = "insert own credentials"
SMTP_SERVER = "smtp.gmail.com"
SMTP_PORT = 587

try:
    from twilio.rest import Client
    from twilio.base.exceptions import TwilioRestException
    TWILIO_AVAILABLE = True
except ImportError:
    TWILIO_AVAILABLE = False


#      EXCEPTIONS 

class HospitalSystemError(Exception): pass

class AuthError(HospitalSystemError):
    """Raised when authentication fails"""
    pass

class BookingError(HospitalSystemError):
    """Raised when booking validation fails"""
    pass


#      DOMAIN MODELS 

class Person(abc.ABC):
    def __init__(self, name: str, phone: str, email: str):
        self.name = name
        self.phone = phone
        self.email = email
    
    @abc.abstractmethod
    def get_role(self) -> str:
        """Get the role of the person"""
        pass
    
    @abc.abstractmethod
    def get_details(self) -> dict:
        """Get all details of the person as a dictionary"""
        pass

class Patient(Person):
    def __init__(self, patient_id: str, name: str, phone: str, email: str, 
                 dob: str, blood_type: str, allergies: str):
        super().__init__(name, phone, email)
        self.patient_id = patient_id
        self.dob = dob
        self.blood_type = blood_type
        self.allergies = allergies
    
    def get_role(self) -> str:
        return "Patient"
    
    def get_details(self) -> dict:
        return {
            "id": self.patient_id,
            "name": self.name,
            "phone": self.phone,
            "email": self.email,
            "dob": self.dob,
            "blood_type": self.blood_type,
            "allergies": self.allergies
        }

class Doctor(Person):
    def __init__(self, doctor_id: str, name: str, phone: str, email: str,
                 specialty: str, license: str, schedule: 'Schedule' = None):
        super().__init__(name, phone, email)
        self.doctor_id = doctor_id
        self.specialty = specialty
        self.license = license
        self.schedule = schedule if schedule else Schedule(self)
    
    def get_role(self) -> str:
        return "Doctor"
    
    def get_details(self) -> dict:
        return {
            "id": self.doctor_id,
            "name": self.name,
            "phone": self.phone,
            "email": self.email,
            "specialty": self.specialty,
            "license": self.license
        }

class Notification(abc.ABC):
    def __init__(self, recipient: str, message: str, sent_date: datetime = None):
        self.recipient = recipient
        self.message = message
        self.sent_date = sent_date or datetime.now()
    
    @abc.abstractmethod
    def send(self):
        """Send the notification to the recipient"""
        pass

class SMSNotification(Notification):
    def __init__(self, recipient: str, message: str, phone_number: str, sent_date: datetime = None):
        super().__init__(recipient, message, sent_date)
        self.phone_number = phone_number
    
    def send(self):
        try:
            client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)
            
            message_obj = client.messages.create(
                body=self.message,
                from_=TWILIO_PHONE_NUMBER,
                to=self.phone_number
            )
            return f"[SMS] Sent to {self.phone_number}. SID: {message_obj.sid}"
        
        except TwilioRestException as e:
            return f"Failed to send SMS: {e}"

class EmailNotification(Notification):
    def __init__(self, recipient: str, message: str, email_address: str, sent_date: datetime = None):
        super().__init__(recipient, message, sent_date)
        self.email_address = email_address
    
    def send(self):
        try:
            msg = MIMEMultipart()
            msg["From"] = SENDER_EMAIL
            msg["To"] = self.email_address
            msg["Subject"] = "Clinic Appointment Notification" 
            msg.attach(MIMEText(self.message, 'plain'))

            server = smtplib.SMTP('smtp.gmail.com', 587)
            server.starttls()
            server.login(SENDER_EMAIL, SENDER_PASSWORD)

            text = msg.as_string()
            server.sendmail(SENDER_EMAIL, self.email_address, text)
            server.quit()

            return f"[EMAIL] Notification sent to {self.email_address} at {self.sent_date}"
        
        except Exception as e:
            return f"Failed to send email notification: {str(e)}"

class Appointment:
    def __init__(self, appt_id: str, patient: Patient, doctor: Doctor, 
                 datetime: datetime, status: str = "Scheduled", reason: str = ""):
        self.appt_id = appt_id
        self.patient = patient
        self.doctor = doctor
        self.datetime = datetime
        self.status = status
        self.reason = reason
    
    def cancel(self):
        """Cancel the appointment"""
        self.status = "Cancelled"
    
    def reschedule(self, new_datetime: datetime):
        """Reschedule the appointment to a new date/time"""
        self.datetime = new_datetime
    
    def get_details(self) -> dict:
        """Get all appointment details as a dictionary"""
        return {
            "id": self.appt_id,
            "patient": self.patient.get_details(),
            "doctor": self.doctor.get_details(),
            "datetime": self.datetime,
            "status": self.status,
            "reason": self.reason
        }

class FollowUpAppointment(Appointment):
    def __init__(self, original_appt: Appointment, followup_reason: str, 
                 interval_days: int, appt_id: str = None):
        if appt_id is None:
            appt_id = f"FU-{original_appt.appt_id}"
        
        # Follow-ups are scheduled 9:00 AM by default
        followup_date = original_appt.datetime + timedelta(days=interval_days)
        followup_datetime = datetime(followup_date.year, followup_date.month, followup_date.day, 9, 0)
        
        super().__init__(
            appt_id=appt_id,
            patient=original_appt.patient,
            doctor=original_appt.doctor,
            datetime=followup_datetime,
            status="Follow-Up",
            reason=followup_reason
        )
        
        self.original_appt = original_appt
        self.followup_reason = followup_reason
        self.interval_days = interval_days
    
    def get_details(self) -> dict:
        """Get all follow-up appointment details as a dictionary"""
        details = super().get_details()
        details.update({
            "original_appt_id": self.original_appt.appt_id,
            "followup_reason": self.followup_reason,
            "interval_days": self.interval_days
        })
        return details
    
    def calculate_date(self) -> datetime:
        """Calculate the follow-up date based on original appointment"""
        return self.datetime

class MedicalRecord:
    def __init__(self, record_id: str, patient: Patient, doctor: Doctor,
                 diagnosis: str, treatment: str, date: datetime = None):
        self.record_id = record_id
        self.patient = patient
        self.doctor = doctor
        self.diagnosis = diagnosis
        self.treatment = treatment
        self.date = date or datetime.now()
    
    def get_details(self) -> dict:
        """Get all medical record details as a dictionary"""
        return {
            "id": self.record_id,
            "patient": self.patient.get_details(),
            "doctor": self.doctor.get_details(),
            "diagnosis": self.diagnosis,
            "treatment": self.treatment,
            "date": self.date
        }

class Schedule:
    def __init__(self, doctor: Doctor, date: datetime = None):
        self.doctor = doctor
        self.date = date or datetime.now().date()
        self.time_slots = ["09:00", "10:00", "11:00", "14:00", "15:00", "16:00"]
        self.booked = []  # List of datetime objects for booked slots
    
    def is_available(self, datetime: datetime) -> bool:
        """Check if a specific datetime is available"""
        return datetime not in self.booked
    
    def book_slot(self, datetime: datetime) -> bool:
        """Book a time slot if available"""
        if self.is_available(datetime):
            self.booked.append(datetime)
            return True
        return False
    
    def get_booked_slots(self) -> list:
        """Get all booked slots as datetime objects"""
        return self.booked


#      NOTIFICATION SERVICE 

class NotificationService:
    def __init__(self, db_conn):
        self.db_conn = db_conn
        self.sms = SMSNotificationService()
        self.email = EmailNotificationService()
    
    def send_notification(self, notification: Notification, user_id: int):
        """Send a notification and save to database"""
        # Save to internal DB
        self.db_conn.execute(
            "INSERT INTO notifications (user_id, message, date) VALUES (?, ?, ?)",
            (user_id, notification.message, notification.sent_date.strftime("%Y-%m-%d %H:%M"))
        )
        self.db_conn.commit()
        
        # Send the notification
        notification.send()

class SMSNotificationService:
    def __init__(self):
        self.enabled = TWILIO_AVAILABLE and "YOUR_AUTH_TOKEN" not in TWILIO_AUTH_TOKEN
        if self.enabled and TWILIO_AVAILABLE:
            self.client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)

    def send(self, recipient: str, message: str):
        """Send SMS notification"""
        if self.enabled:
            try:
                self.client.messages.create(
                    body=message, 
                    from_=TWILIO_PHONE_NUMBER, 
                    to=recipient
                )
                print(f"[SMS SENT] To: {recipient}")
            except Exception as e:
                print(f"[SMS FAIL] {e}")
        else:
            print(f"\n[MOCK SMS] To {recipient}: {message}\n")

class EmailNotificationService:
    def __init__(self):
        self.enabled = "your_email" not in SENDER_EMAIL

    def send(self, recipient: str, message: str):
        """Send email notification"""
        if self.enabled:
            try:
                msg = MIMEMultipart()
                msg['From'] = SENDER_EMAIL
                msg['To'] = recipient
                msg['Subject'] = "Hospital Notification"
                msg.attach(MIMEText(message, 'plain'))
                server = smtplib.SMTP(SMTP_SERVER, SMTP_PORT)
                server.starttls()
                server.login(SENDER_EMAIL, SENDER_PASSWORD)
                server.sendmail(SENDER_EMAIL, recipient, msg.as_string())
                server.quit()
            except Exception as e:
                print(f"[EMAIL FAIL] {e}")
        else:
            print(f"\n[MOCK EMAIL] To {recipient}: {message}\n")


#      DATABASE MANAGER

class DatabaseManager:
    def __init__(self):
        self.conn = sqlite3.connect("hospital_system.db")
        self.setup()
        self.seed()

    def setup(self):
        cur = self.conn.cursor()
        cur.execute("""CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY, name TEXT, phone TEXT, email TEXT, 
            role TEXT, patient_id TEXT, doctor_id TEXT, dob TEXT, 
            blood_type TEXT, allergies TEXT, specialty TEXT, license TEXT)""")
        cur.execute("""CREATE TABLE IF NOT EXISTS appointments (
            id TEXT PRIMARY KEY, patient_id TEXT, doctor_id TEXT,
            datetime TEXT, status TEXT, reason TEXT)""")
        cur.execute("""CREATE TABLE IF NOT EXISTS medical_records (
            id TEXT PRIMARY KEY, patient_id TEXT, doctor_id TEXT,
            diagnosis TEXT, treatment TEXT, date TEXT)""")
        cur.execute("""CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY, user_id INTEGER, message TEXT, date TEXT)""")
        self.conn.commit()

    def seed(self):
        cur = self.conn.cursor()
        # Seed patient
        if not cur.execute("SELECT * FROM users WHERE patient_id='P001'").fetchone():
            cur.execute("""INSERT INTO users (name, phone, email, role, patient_id, dob, blood_type, allergies)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                        ("John Doe", "+1234567890", "john.doe@example.com", "Patient", 
                         "P001", "1985-05-15", "O+", "Penicillin"))
        
        # Seed doctors
        doctors = [
            ("Dr. Smith", "+1987654321", "dr.smith@example.com", "D001", "Cardiology", "MED12345"),
            ("Dr. Johnson", "+1987654322", "dr.johnson@example.com", "D002", "Neurology", "MED12346"),
            ("Dr. Lee", "+1987654323", "dr.lee@example.com", "D003", "Pediatrics", "MED12347"),
            ("Dr. Patel", "+1987654324", "dr.patel@example.com", "D004", "Family Medicine", "MED12348")
        ]
        for name, phone, email, did, specialty, license in doctors:
            if not cur.execute("SELECT * FROM users WHERE doctor_id=?", (did,)).fetchone():
                cur.execute("""INSERT INTO users (name, phone, email, role, doctor_id, specialty, license)
                                VALUES (?, ?, ?, ?, ?, ?, ?)""",
                            (name, phone, email, "Doctor", did, specialty, license))
        
        # Seed admin log
        if not cur.execute("SELECT * FROM users WHERE role='Admin'").fetchone():
            cur.execute("INSERT INTO users (name, phone, email, role) VALUES (?,?,?,?)",
                        ("System Admin", "+1122334455", "admin@example.com", "Admin"))
        
        self.conn.commit()

    def get_user(self, username, password):
        
        row = self.conn.execute("SELECT * FROM users WHERE name=? AND role=?", (username, password)).fetchone()
        if not row:
            return None
            
        role = row[4]  # role is in 5th column (0-indexed)
        
        if role == "Patient":
            return Patient(
                patient_id=row[5],  # patient_id
                name=row[1],  # name
                phone=row[2],  # phone
                email=row[3],  # email
                dob=row[6],  # dob
                blood_type=row[7],  # blood_type
                allergies=row[8]  # allergies
            )
        elif role == "Doctor":
            return Doctor(
                doctor_id=row[6],  # doctor_id
                name=row[1],  # name
                phone=row[2],  # phone
                email=row[3],  # email
                specialty=row[9],  # specialty
                license=row[10]  # license
            )
        elif role == "Admin":
            return Person(
                name=row[1],
                phone=row[2],
                email=row[3]
            )
        return None


#      GUI APPLICATION

class HospitalApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Clinic Management System")
        self.root.geometry("1100x750")
        self.db = DatabaseManager()
        self.notification_service = NotificationService(self.db.conn)
        self.current_user = None

        style = ttk.Style()
        style.theme_use('clam')
        style.configure("Nav.TFrame", background="#2c3e50")
        style.configure("Content.TFrame", background="#ecf0f1")
        style.configure("Title.TLabel", font=("Helvetica", 24, "bold"), background="#ecf0f1", foreground="#2c3e50")
        style.configure("Card.TFrame", background="white", relief="raised")
        style.configure("Menu.TButton", font=("Helvetica", 12), padding=10)

        self.container = ttk.Frame(root)
        self.container.pack(fill="both", expand=True)
        self.show_main_menu()

    def clear(self):
        for widget in self.container.winfo_children(): 
            widget.destroy()


    # SCREEN 1: MAIN MENU
 
    def show_main_menu(self):
        self.clear()
        self.container.configure(style="Content.TFrame")
        
        header = ttk.Frame(self.container, style="Nav.TFrame", height=80)
        header.pack(fill="x")
        ttk.Label(header, text="CLINIC MANAGEMENT SYSTEM", font=("Arial", 20, "bold"), 
                  foreground="white", background="#2c3e50").place(relx=0.5, rely=0.5, anchor="center")

        menu_frame = ttk.Frame(self.container, padding=20)
        menu_frame.place(relx=0.5, rely=0.5, anchor="center")
        
        ttk.Label(menu_frame, text="Select Role / Option", font=("Arial", 16)).pack(pady=20)

        btn_config = {'width': 30}
        ttk.Button(menu_frame, text="1. Patient Portal (Login/Register)", **btn_config,
                   command=lambda: self.show_auth_selection("Patient")).pack(pady=5)
        ttk.Button(menu_frame, text="2. Doctor Login", **btn_config,
                   command=lambda: self.show_login("Doctor")).pack(pady=5)
        ttk.Button(menu_frame, text="3. Admin Functions", **btn_config,
                   command=lambda: self.show_login("Admin")).pack(pady=5)
        ttk.Button(menu_frame, text="4. Exit", **btn_config, command=self.root.quit).pack(pady=5)

    def show_auth_selection(self, role):
        self.clear()
        f = ttk.Frame(self.container); f.place(relx=0.5, rely=0.5, anchor="center")
        ttk.Label(f, text=f"{role} Portal", font=("Arial", 18)).pack(pady=20)
        ttk.Button(f, text="Login", width=20, command=lambda: self.show_login(role)).pack(pady=5)
        ttk.Button(f, text="Register New Account", width=20, command=self.show_register).pack(pady=5)
        ttk.Button(f, text="Back", command=self.show_main_menu).pack(pady=10)

   
    # AUTHENTICATION
   
    def show_login(self, role):
        self.clear()
        f = ttk.Frame(self.container, padding=30, relief="solid")
        f.place(relx=0.5, rely=0.5, anchor="center")

        ttk.Label(f, text=f"{role} Login", font=("Arial", 16, "bold")).pack(pady=20)
        ttk.Label(f, text="Username").pack(anchor="w")
        u_entry = ttk.Entry(f, width=30); u_entry.pack(pady=5)
        ttk.Label(f, text="Password").pack(anchor="w")
        p_entry = ttk.Entry(f, width=30, show="*"); p_entry.pack(pady=5)

        def attempt_login():
            try:
                user = self.db.get_user(u_entry.get(), p_entry.get())
                if not user: 
                    raise AuthError("Invalid username or password.")
                if user.get_role() != role: 
                    raise AuthError(f"Access Denied. You are not a {role}.")
                
                self.current_user = user
                if role == "Patient": 
                    self.patient_dashboard()
                elif role == "Doctor": 
                    self.doctor_dashboard()
                elif role == "Admin": 
                    self.admin_dashboard()
                
            except AuthError as e: 
                messagebox.showerror("Authentication Failed", str(e))

        ttk.Button(f, text="Login", command=attempt_login).pack(pady=20)
        ttk.Button(f, text="Cancel", command=self.show_main_menu).pack()

    def show_register(self):
        self.clear()
        f = ttk.Frame(self.container); f.place(relx=0.5, rely=0.5, anchor="center")
        ttk.Label(f, text="Patient Registration", font=("Arial", 16)).grid(row=0, columnspan=2, pady=20)
        
        entries = {}
        fields = ["Name", "Phone", "Email", "Date of Birth (YYYY-MM-DD)", 
                 "Blood Type", "Allergies"]
        for i, lbl in enumerate(fields):
            ttk.Label(f, text=lbl).grid(row=i+1, column=0, padx=5, sticky="e")
            if lbl == "Blood Type":
                e = ttk.Combobox(f, values=["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"], width=17)
            else:
                e = ttk.Entry(f, width=20)
            e.grid(row=i+1, column=1, padx=5, pady=5)
            entries[lbl] = e

        def do_reg():
            try:
                # to gnerate patient id
                patient_id = "P" + str(datetime.now().timestamp()).split('.')[0][-3:]
                
                self.db.conn.execute("""INSERT INTO users (name, phone, email, role, patient_id, dob, blood_type, allergies) 
                                     VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                                     (entries["Name"].get(), entries["Phone"].get(), entries["Email"].get(),
                                      "Patient", patient_id, entries["Date of Birth (YYYY-MM-DD)"].get(),
                                      entries["Blood Type"].get(), entries["Allergies"].get()))
                self.db.conn.commit()
                messagebox.showinfo("Success", "Registered! Please Login."); self.show_main_menu()
            except sqlite3.IntegrityError: 
                messagebox.showerror("Error", "Username taken or invalid data.")

        ttk.Button(f, text="Register", command=do_reg).grid(row=9, columnspan=2, pady=10)
        ttk.Button(f, text="Back", command=self.show_main_menu).grid(row=10, columnspan=2)

  
    # dashboard
 
    def build_dashboard(self, menu_items):
        self.clear()
        sidebar = ttk.Frame(self.container, style="Nav.TFrame", width=250)
        sidebar.pack(side="left", fill="y")
        
        ttk.Label(sidebar, text=f"Welcome,\n{self.current_user.name}", 
                  background="#2c3e50", foreground="white", font=("Arial", 12)).pack(pady=20, padx=10)
        
        for name, cmd in menu_items:
            ttk.Button(sidebar, text=name, command=cmd).pack(fill="x", padx=10, pady=2)
        
        ttk.Button(sidebar, text="Logout", command=self.show_main_menu).pack(fill="x", padx=10, pady=20)
        
        content = ttk.Frame(self.container, style="Content.TFrame", padding=20)
        content.pack(side="right", fill="both", expand=True)
        return content

    # PATIENT FLOW
   
    def patient_dashboard(self):
        content = self.build_dashboard([
            ("Book Appointment", lambda: self.p_book_ui(content)),
            ("My Appointments", lambda: self.p_view_appts(content)),
            ("Medical Records", lambda: self.p_view_records(content)),
            ("My Notifications", lambda: self.p_view_notifs(content)),
        ])
        self.p_view_appts(content) 

    def p_book_ui(self, parent):
        for w in parent.winfo_children(): w.destroy()
        ttk.Label(parent, text="Book Appointment", style="Title.TLabel").pack(pady=10, anchor="w")

        # Select Doctor
        ttk.Label(parent, text="1. Select Specialist:").pack(anchor="w")
        docs = self.db.conn.execute("SELECT * FROM users WHERE role='Doctor'").fetchall()
        
        # Format doctor information 
        doc_options = []
        for d in docs:
            doc_id = d[6]  # doctor_id
            name = d[1]  
            specialty = d[9]  
            doc_options.append(f"{name} ({specialty}) - ID:{doc_id}")
        
        doc_cb = ttk.Combobox(parent, values=doc_options, width=40)
        doc_cb.pack(pady=5, anchor="w")

        # Select Date - 2026 for demo purps
        ttk.Label(parent, text="2. Select Date:").pack(anchor="w", pady=(10,0))
        cal_frame = ttk.Frame(parent); cal_frame.pack(anchor="w", pady=5)
        today = datetime(2026, 1, 1)  # Set to 2026 for demo
        cal = calendar.monthcalendar(today.year, today.month)
        selected_date = tk.StringVar()
        def set_date(d): 
            selected_date.set(f"{today.year}-{today.month:02d}-{d:02d}")
        
        for r, week in enumerate(cal):
            for c, day in enumerate(week):
                if day != 0: 
                    ttk.Button(cal_frame, text=str(day), width=3, 
                              command=lambda d=day: set_date(d)).grid(row=r, column=c)
        
        ttk.Label(parent, textvariable=selected_date, font=("Arial", 12, "bold"), 
                 foreground="blue").pack(anchor="w", pady=5)

        # Check Availability Button
        def check_avail():
            if not doc_cb.get() or not selected_date.get():
                messagebox.showerror("Error", "Select Doctor and Date first.")
                return
                
            # Get doctor ID from selection
            did = doc_cb.get().split("ID:")[1]
            
            
            all_slots = ["09:00", "10:00", "11:00", "14:00", "15:00", "16:00"]
            booked = []  
            
            avail = [s for s in all_slots if s not in booked]
            if avail:
                messagebox.showinfo("Availability", f"Available Slots:\n{', '.join(avail)}")
            else:
                messagebox.showwarning("Busy", "No slots available for this date.")

        ttk.Button(parent, text="Check Availability", command=check_avail).pack(anchor="w", pady=5)

        # Time & Notification
        ttk.Label(parent, text="3. Time Slot:").pack(anchor="w")
        time_cb = ttk.Combobox(parent, values=["09:00", "10:00", "11:00", "14:00", "15:00", "16:00"])
        time_cb.pack(anchor="w")

        ttk.Label(parent, text="4. Notification Options:").pack(anchor="w", pady=(10,0))
        sms_var = tk.BooleanVar(value=True)
        email_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(parent, text="Send SMS", variable=sms_var).pack(anchor="w")
        ttk.Checkbutton(parent, text="Send Email", variable=email_var).pack(anchor="w")

        def confirm():
            try:
                if not doc_cb.get() or not selected_date.get() or not time_cb.get():
                    raise BookingError("All fields (Doctor, Date, Time) are required.")
                
                # Get doctor ID from selection
                did = doc_cb.get().split("ID:")[1]
                
                # Get patient details from current user
                patient_id = self.current_user.patient_id
                
                # Format datetime
                dt = f"{selected_date.get()} {time_cb.get()}"
                dt_obj = datetime.strptime(dt, "%Y-%m-%d %H:%M")
                
                # Generate appointment ID
                appt_id = f"APPT-{datetime.now().timestamp():.0f}"
                
                # Create appointment object 
                appointment = Appointment(
                    appt_id=appt_id,
                    patient=self.current_user,
                    doctor=Doctor(
                        doctor_id=did,
                        name=doc_cb.get().split(" (")[0],
                        phone="",
                        email="",
                        specialty="",
                        license=""
                    ),
                    datetime=dt_obj,
                    status="Scheduled",
                    reason=""
                )
                
                # Save to database
                self.db.conn.execute("""INSERT INTO appointments (id, patient_id, doctor_id, datetime, status, reason) 
                                     VALUES (?, ?, ?, ?, ?, ?)""",
                                     (appt_id, patient_id, did, dt, "Scheduled", ""))
                self.db.conn.commit()
                
                # Create notification message
                msg = f"Appt Confirmed: {dt} with Dr. {doc_cb.get().split(' (')[0]}"
                
                # Send notifications if selected
                if sms_var.get():
                    sms_notification = SMSNotification(
                        "Patient", msg, self.current_user.phone
                    )
                    self.notification_service.send_notification(sms_notification, patient_id)
                
                if email_var.get():
                    email_notification = EmailNotification(
                        "Patient", msg, self.current_user.email
                    )
                    self.notification_service.send_notification(email_notification, patient_id)
                
                messagebox.showinfo("Success", "Appointment Booked!"); self.p_view_appts(parent)
            
            except BookingError as e: 
                messagebox.showerror("Booking Error", str(e))

        ttk.Button(parent, text="Confirm Booking", command=confirm).pack(pady=20, anchor="w")

    def p_view_appts(self, parent):
        for w in parent.winfo_children(): w.destroy()
        ttk.Label(parent, text="My Appointments", style="Title.TLabel").pack(pady=10, anchor="w")
        tree = ttk.Treeview(parent, columns=("ID", "Doctor", "Date", "Status"), show="headings", height=8)
        for c in ("ID", "Doctor", "Date", "Status"): 
            tree.heading(c, text=c)
        tree.pack(fill="x")
        
        # Fetch appointments from database
        rows = self.db.conn.execute("""
            SELECT a.id, u.name, a.datetime, a.status 
            FROM appointments a 
            JOIN users u ON a.doctor_id=u.doctor_id 
            WHERE a.patient_id=?
        """, (self.current_user.patient_id,)).fetchall()
        
        for r in rows: 
            tree.insert("", "end", values=r)
        
        # CANCEL & RESCHEDULE BUTTONS
        btn_frame = ttk.Frame(parent)
        btn_frame.pack(fill="x", pady=10)

        def cancel_appt():
            sel = tree.selection()
            if sel:
                aid = tree.item(sel[0])['values'][0]
                self.db.conn.execute("UPDATE appointments SET status='Cancelled' WHERE id=?", (aid,))
                self.db.conn.commit()
                messagebox.showinfo("Cancelled", "Appointment cancelled.")
                self.p_view_appts(parent)
        
        def reschedule_appt():
            sel = tree.selection()
            if not sel: return
            aid = tree.item(sel[0])['values'][0]
            curr_status = tree.item(sel[0])['values'][3]
            if curr_status == "Cancelled":
                messagebox.showerror("Error", "Cannot reschedule a cancelled appointment.")
                return

            # Ask for new date/time
            new_date = simpledialog.askstring("Reschedule", "Enter new Date (YYYY-MM-DD):")
            new_time = simpledialog.askstring("Reschedule", "Enter new Time (HH:MM):")
            
            if new_date and new_time:
                # Basic validation
                full_dt = f"{new_date} {new_time}"
                self.db.conn.execute("UPDATE appointments SET datetime=? WHERE id=?", (full_dt, aid))
                self.db.conn.commit()
                messagebox.showinfo("Success", "Appointment Rescheduled!")
                self.p_view_appts(parent)

        ttk.Button(btn_frame, text="Cancel Selected", command=cancel_appt).pack(side="left", padx=5)
        ttk.Button(btn_frame, text="Reschedule Selected", command=reschedule_appt).pack(side="left", padx=5)

    def p_view_records(self, parent):
        for w in parent.winfo_children(): w.destroy()
        ttk.Label(parent, text="Medical Records", style="Title.TLabel").pack(pady=10, anchor="w")
        rows = self.db.conn.execute("""
            SELECT u.name, m.diagnosis, m.treatment, m.date 
            FROM medical_records m 
            JOIN users u ON m.doctor_id=u.doctor_id 
            WHERE m.patient_id=?
        """, (self.current_user.patient_id,)).fetchall()
        
        for doc, diag, rx, date in rows:
            f = ttk.Frame(parent, style="Card.TFrame", padding=10)
            f.pack(fill="x", pady=5)
            ttk.Label(f, text=f"Date: {date} | Doctor: {doc}", font=("Arial", 10, "bold")).pack(anchor="w")
            ttk.Label(f, text=f"Diagnosis: {diag}").pack(anchor="w")
            ttk.Label(f, text=f"Prescription: {rx}", foreground="blue").pack(anchor="w")

    def p_view_notifs(self, parent):
        for w in parent.winfo_children(): w.destroy()
        ttk.Label(parent, text="My Notifications", style="Title.TLabel").pack(pady=10, anchor="w")
        tree = ttk.Treeview(parent, columns=("Date", "Message"), show="headings", height=10)
        tree.column("Date", width=150); tree.column("Message", width=600)
        tree.heading("Date", text="Date"); tree.heading("Message", text="Message")
        tree.pack(fill="both")
        rows = self.db.conn.execute("""
            SELECT date, message 
            FROM notifications 
            WHERE user_id=? 
            ORDER BY id DESC
        """, (self.current_user.patient_id,)).fetchall()
        
        for r in rows: 
            tree.insert("", "end", values=r)

    # DOCTOR FLOW
 
    def doctor_dashboard(self):
        content = self.build_dashboard([
            ("View Schedule", lambda: self.d_view_schedule(content)),
            ("Patient Records", lambda: self.d_manage_patients(content))
        ])
        self.d_view_schedule(content)

    def d_view_schedule(self, parent):
        for w in parent.winfo_children(): w.destroy()
        ttk.Label(parent, text="Daily Schedule", style="Title.TLabel").pack(pady=10, anchor="w")
        tree = ttk.Treeview(parent, columns=("Patient", "Date", "Status"), show="headings")
        for c in ("Patient", "Date", "Status"): 
            tree.heading(c, text=c)
        tree.pack(fill="both", expand=True)
        
        rows = self.db.conn.execute("""
            SELECT u.name, a.datetime, a.status 
            FROM appointments a 
            JOIN users u ON a.patient_id=u.patient_id 
            WHERE a.doctor_id=? 
            ORDER BY a.datetime
        """, (self.current_user.doctor_id,)).fetchall()
        
        for r in rows: 
            tree.insert("", "end", values=r)

    def d_manage_patients(self, parent):
        for w in parent.winfo_children(): w.destroy()
        ttk.Label(parent, text="Consultation & Diagnosis", style="Title.TLabel").pack(pady=10, anchor="w")

        ttk.Label(parent, text="Select Patient:").pack(anchor="w")
        pats = self.db.conn.execute("""
            SELECT DISTINCT u.patient_id, u.name 
            FROM users u 
            JOIN appointments a ON u.patient_id=a.patient_id 
            WHERE a.doctor_id=?
        """, (self.current_user.doctor_id,)).fetchall()
        
        p_cb = ttk.Combobox(parent, values=[f"{p[1]} (ID:{p[0]})" for p in pats], width=30)
        p_cb.pack(anchor="w", pady=5)

        f = ttk.Frame(parent, style="Card.TFrame", padding=15)
        f.pack(fill="x", pady=10)
        ttk.Label(f, text="New Medical Record Entry", font=("Arial", 12, "bold")).pack(anchor="w", pady=5)
        ttk.Label(f, text="Diagnosis:").pack(anchor="w")
        diag_e = ttk.Entry(f, width=50); diag_e.pack(anchor="w")
        ttk.Label(f, text="Prescription:").pack(anchor="w")
        rx_e = ttk.Entry(f, width=50); rx_e.pack(anchor="w")

        def save_rec():
            if not p_cb.get(): 
                return
            pid = p_cb.get().split("ID:")[1].replace(")", "")
            
            # Generate record ID
            record_id = f"REC-{datetime.now().timestamp():.0f}"
            
            # Create medical record object
            medical_record = MedicalRecord(
                record_id=record_id,
                patient=Patient(
                    patient_id=pid,
                    name=p_cb.get().split(" (")[0],
                    phone="",
                    email="",
                    dob="",
                    blood_type="",
                    allergies=""
                ),
                doctor=self.current_user,
                diagnosis=diag_e.get(),
                treatment=rx_e.get()
            )
            
            # Save to database
            self.db.conn.execute("""
                INSERT INTO medical_records (id, patient_id, doctor_id, diagnosis, treatment, date) 
                VALUES (?, ?, ?, ?, ?, ?)
            """, (record_id, pid, self.current_user.doctor_id, diag_e.get(), rx_e.get(), datetime.now().strftime("%Y-%m-%d")))
            self.db.conn.commit()
            messagebox.showinfo("Saved", "Medical Record Updated")
        
        ttk.Button(f, text="Save Record", command=save_rec).pack(pady=10, anchor="w")

        ttk.Separator(parent).pack(fill="x", pady=20)
        ttk.Label(parent, text="Request Follow-Up", font=("Arial", 12, "bold")).pack(anchor="w")
        
        fu_frame = ttk.Frame(parent)
        fu_frame.pack(anchor="w", pady=5)
        ttk.Label(fu_frame, text="Date (YYYY-MM-DD): ").pack(side="left")
        fu_date = ttk.Entry(fu_frame, width=15)
        fu_date.insert(0, (datetime(2026, 1, 8)).strftime("%Y-%m-%d"))  # Set to 2026
        fu_date.pack(side="left")
        
        def book_fu():
            if not p_cb.get(): 
                return
            pid = p_cb.get().split("ID:")[1].replace(")", "")
            
            # Get patient name
            patient_name = p_cb.get().split(" (")[0]
            
            # Generate appointment ID
            appt_id = f"FU-{datetime.now().timestamp():.0f}"
            
            # Create follow-up appointment
            followup = FollowUpAppointment(
                original_appt=Appointment(
                    appt_id="",
                    patient=Patient(
                        patient_id=pid,
                        name=patient_name,
                        phone="",
                        email="",
                        dob="",
                        blood_type="",
                        allergies=""
                    ),
                    doctor=self.current_user,
                    datetime=datetime.now(),
                    status="Scheduled"
                ),
                followup_reason="Routine Follow-up",
                interval_days=7,
                appt_id=appt_id
            )
            
            # Save to database
            self.db.conn.execute("""
                INSERT INTO appointments (id, patient_id, doctor_id, datetime, status, reason) 
                VALUES (?, ?, ?, ?, ?, ?)
            """, (appt_id, pid, self.current_user.doctor_id, fu_date.get() + " 09:00", "Follow-Up", "Routine Follow-up"))
            self.db.conn.commit()
            
            # Send notification
            msg = f"Follow-up scheduled for {fu_date.get()}."
            self.notification_service.send_notification(
                SMSNotification("Patient", msg, self.db.conn.execute(
                    "SELECT phone FROM users WHERE patient_id=?", (pid,)
                ).fetchone()[0]),
                pid
            )
            
            messagebox.showinfo("Success", "Follow-up Scheduled")
        
        ttk.Button(parent, text="Schedule Follow-Up", command=book_fu).pack(anchor="w", pady=10)

   
    # ADMIN FLOW

    def admin_dashboard(self):
        content = self.build_dashboard([("System Config", lambda: messagebox.showinfo("Info", "Config"))])
        ttk.Label(content, text="Admin Dashboard", style="Title.TLabel").pack(pady=10, anchor="w")
        stats = ttk.Frame(content, style="Card.TFrame", padding=20)
        stats.pack(fill="x", pady=10)
        pc = self.db.conn.execute("SELECT count(*) FROM users WHERE role='Patient'").fetchone()[0]
        ac = self.db.conn.execute("SELECT count(*) FROM appointments").fetchone()[0]
        ttk.Label(stats, text=f"Total Patients: {pc}", font=("Arial", 14)).pack(anchor="w")
        ttk.Label(stats, text=f"Total Appointments: {ac}", font=("Arial", 14)).pack(anchor="w")

if __name__ == "__main__":
    root = tk.Tk()
    app = HospitalApp(root)
    root.mainloop()

  