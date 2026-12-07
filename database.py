"""
database.py - SQLite storage for the Hospital Patient Registration Portal.

All database code lives here, so app.py only deals with the user interface.
SQLite is built into Python, so no database server is needed.
"""

import sqlite3
import uuid
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

import pandas as pd

import config

DB_PATH = Path(__file__).resolve().parent / "data" / "patients.db"
TZ = ZoneInfo(config.TIMEZONE)

# Editable patient fields (patient_id and registered_at are set automatically)
FIELDS = [
    "full_name",
    "gender",
    "dob",
    "phone",
    "email",
    "address",
    "blood_group",
    "department",
    "doctor",
    "visit_type",
    "symptoms",
    "emergency_name",
    "emergency_phone",
]


def now() -> datetime:
    """Current date and time in the hospital's time zone."""
    return datetime.now(TZ)


@contextmanager
def get_connection():
    """Open the database, commit on success, and always close it."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    """Create the patients table if it does not exist yet."""
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS patients (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id      TEXT UNIQUE NOT NULL,
                full_name       TEXT NOT NULL,
                gender          TEXT,
                dob             TEXT,
                phone           TEXT NOT NULL,
                email           TEXT,
                address         TEXT,
                blood_group     TEXT,
                department      TEXT,
                doctor          TEXT,
                visit_type      TEXT,
                symptoms        TEXT,
                emergency_name  TEXT,
                emergency_phone TEXT,
                registered_at   TEXT NOT NULL
            )
            """
        )


def calculate_age(dob_text: Optional[str]) -> Optional[int]:
    """Age in completed years from an ISO date string (YYYY-MM-DD)."""
    if not dob_text:
        return None
    dob = date.fromisoformat(dob_text)
    today = now().date()
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


def _to_dataframe(rows) -> pd.DataFrame:
    if not rows:
        return pd.DataFrame(columns=["patient_id", *FIELDS, "registered_at", "age"])
    df = pd.DataFrame([dict(row) for row in rows]).drop(columns=["id"])
    df["age"] = df["dob"].apply(calculate_age).astype("Int64")
    return df


# ------------------------------------------------------------------ CRUD
def add_patient(data: dict) -> str:
    """Save a new patient and return the generated Patient ID."""
    timestamp = now()
    columns = FIELDS + ["patient_id", "registered_at"]
    values = [data.get(field, "") for field in FIELDS] + [
        f"TMP-{uuid.uuid4().hex}",  # replaced below once the row number is known
        timestamp.strftime("%Y-%m-%d %H:%M:%S"),
    ]
    with get_connection() as conn:
        cursor = conn.execute(
            f"INSERT INTO patients ({', '.join(columns)}) "
            f"VALUES ({', '.join(['?'] * len(columns))})",
            values,
        )
        row_id = cursor.lastrowid
        patient_id = f"{config.PATIENT_ID_PREFIX}-{timestamp.year}-{row_id:05d}"
        conn.execute("UPDATE patients SET patient_id = ? WHERE id = ?", (patient_id, row_id))
    return patient_id


def get_patient(patient_id: str) -> Optional[dict]:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM patients WHERE patient_id = ?", (patient_id,)
        ).fetchone()
    return dict(row) if row else None


def get_all_patients() -> pd.DataFrame:
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM patients ORDER BY id DESC").fetchall()
    return _to_dataframe(rows)


def search_patients(query: str = "", department: str = "All", visit_type: str = "All") -> pd.DataFrame:
    """Search by name, Patient ID or phone, with optional filters."""
    sql = "SELECT * FROM patients WHERE 1 = 1"
    params = []
    if query.strip():
        like = f"%{query.strip()}%"
        sql += " AND (full_name LIKE ? OR patient_id LIKE ? OR phone LIKE ?)"
        params += [like, like, like]
    if department != "All":
        sql += " AND department = ?"
        params.append(department)
    if visit_type != "All":
        sql += " AND visit_type = ?"
        params.append(visit_type)
    sql += " ORDER BY id DESC"
    with get_connection() as conn:
        rows = conn.execute(sql, params).fetchall()
    return _to_dataframe(rows)


def update_patient(patient_id: str, data: dict) -> None:
    assignments = ", ".join(f"{field} = ?" for field in FIELDS)
    values = [data.get(field, "") for field in FIELDS] + [patient_id]
    with get_connection() as conn:
        conn.execute(f"UPDATE patients SET {assignments} WHERE patient_id = ?", values)


def delete_patient(patient_id: str) -> bool:
    with get_connection() as conn:
        cursor = conn.execute("DELETE FROM patients WHERE patient_id = ?", (patient_id,))
    return cursor.rowcount > 0


# ------------------------------------------------------------- demo data
DEMO_PATIENTS = [
    {
        "full_name": "Ravi Kumar", "gender": "Male", "dob": "1985-04-12",
        "phone": "9876543210", "email": "ravi.kumar@example.com",
        "address": "12 MG Road, Bengaluru", "blood_group": "B+",
        "department": "General Medicine", "doctor": "Dr. Mehta",
        "visit_type": "OPD (Outpatient)", "symptoms": "Fever and headache for 3 days",
        "emergency_name": "Sunita Kumar", "emergency_phone": "9876500001",
    },
    {
        "full_name": "Priya Sharma", "gender": "Female", "dob": "1992-09-25",
        "phone": "9123456780", "email": "priya.sharma@example.com",
        "address": "45 Park Street, Kolkata", "blood_group": "O+",
        "department": "Gynecology", "doctor": "Dr. Rao",
        "visit_type": "OPD (Outpatient)", "symptoms": "Routine check-up",
        "emergency_name": "Amit Sharma", "emergency_phone": "9123400002",
    },
    {
        "full_name": "Mohammed Arif", "gender": "Male", "dob": "1958-01-30",
        "phone": "9988776655", "email": "",
        "address": "8 Charminar Road, Hyderabad", "blood_group": "A+",
        "department": "Cardiology", "doctor": "Dr. Iyer",
        "visit_type": "Emergency", "symptoms": "Chest pain",
        "emergency_name": "Ayesha Arif", "emergency_phone": "9988700003",
    },
    {
        "full_name": "Ananya Iyer", "gender": "Female", "dob": "2018-06-14",
        "phone": "9001122334", "email": "",
        "address": "22 Anna Nagar, Chennai", "blood_group": "AB+",
        "department": "Pediatrics", "doctor": "Dr. Nair",
        "visit_type": "OPD (Outpatient)", "symptoms": "Cough and cold",
        "emergency_name": "Lakshmi Iyer", "emergency_phone": "9001100004",
    },
    {
        "full_name": "Harpreet Singh", "gender": "Male", "dob": "1974-11-03",
        "phone": "9812345678", "email": "harpreet.singh@example.com",
        "address": "5 Model Town, Ludhiana", "blood_group": "O-",
        "department": "Orthopedics", "doctor": "Dr. Gupta",
        "visit_type": "IPD (Inpatient)", "symptoms": "Knee replacement follow-up",
        "emergency_name": "Gurpreet Kaur", "emergency_phone": "9812300005",
    },
]


def seed_demo_data() -> int:
    """Add a few fictional patients so the dashboard has something to show."""
    for patient in DEMO_PATIENTS:
        add_patient(patient)
    return len(DEMO_PATIENTS)
