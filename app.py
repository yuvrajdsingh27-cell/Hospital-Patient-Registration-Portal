"""
app.py - Hospital Patient Registration Portal (Streamlit)

Run locally:
    pip install -r requirements.txt
    streamlit run app.py
"""

import hmac
import re
from datetime import date, datetime

import streamlit as st

import config
import database as db

st.set_page_config(
    page_title=f"{config.HOSPITAL_NAME} | Patient Registration",
    page_icon="🏥",
    layout="wide",
)

db.init_db()

PHONE_PATTERN = re.compile(r"^\d{10}$")
EMAIL_PATTERN = re.compile(r"^[\w.+-]+@[\w-]+(\.[\w-]+)+$")

# Columns shown in tables (database name -> label)
TABLE_COLUMNS = {
    "patient_id": "Patient ID",
    "full_name": "Name",
    "gender": "Gender",
    "age": "Age",
    "phone": "Phone",
    "blood_group": "Blood Group",
    "department": "Department",
    "doctor": "Doctor",
    "visit_type": "Visit Type",
    "registered_at": "Registered On",
}


# =================================================================== login
def get_app_password():
    """Staff password from Streamlit secrets, or None if no password is set."""
    try:
        return st.secrets.get("APP_PASSWORD")
    except Exception:  # no secrets file -> portal is open
        return None


def check_login() -> bool:
    password = get_app_password()
    if not password or st.session_state.get("logged_in"):
        return True

    _, middle, _ = st.columns([1, 2, 1])
    with middle:
        st.title("🏥 Staff Login")
        st.caption(config.HOSPITAL_NAME)
        with st.form("login_form"):
            entered = st.text_input("Password", type="password")
            if st.form_submit_button("Login", type="primary"):
                if hmac.compare_digest(entered.encode(), str(password).encode()):
                    st.session_state.logged_in = True
                    st.rerun()
                else:
                    st.error("Incorrect password. Please try again.")
    return False


# ================================================================= helpers
def format_date(iso_text: str) -> str:
    return date.fromisoformat(iso_text).strftime("%d/%m/%Y") if iso_text else "-"


def format_datetime(text: str) -> str:
    if not text:
        return "-"
    return datetime.strptime(text, "%Y-%m-%d %H:%M:%S").strftime("%d %b %Y, %I:%M %p")


def to_table(df):
    """Pick and rename the columns shown in patient tables."""
    return df[list(TABLE_COLUMNS)].rename(columns=TABLE_COLUMNS)


def patient_label(patient_id: str, name: str, phone: str) -> str:
    return f"{patient_id} — {name} ({phone})"


def validate(data: dict) -> list:
    errors = []
    if len(data["full_name"]) < 2:
        errors.append("Full name is required.")
    if not data["dob"]:
        errors.append("Date of birth is required.")
    if not PHONE_PATTERN.match(data["phone"]):
        errors.append("Mobile number must be exactly 10 digits.")
    if data["email"] and not EMAIL_PATTERN.match(data["email"]):
        errors.append("Email address is not valid.")
    if data["emergency_phone"] and not PHONE_PATTERN.match(data["emergency_phone"]):
        errors.append("Emergency contact number must be exactly 10 digits.")
    return errors


def patient_form_fields(defaults=None, key_prefix: str = "new") -> dict:
    """Form inputs shared by the Register and Update pages.

    Must be called inside st.form(). Returns the entered values as a dict.
    """
    d = defaults or {}

    def index_of(options, value):
        return options.index(value) if value in options else 0

    def key(name):
        return f"{key_prefix}_{name}"

    st.markdown("##### 👤 Personal details")
    c1, c2, c3 = st.columns(3)
    full_name = c1.text_input("Full name *", value=d.get("full_name", ""), key=key("name"))
    gender = c2.selectbox(
        "Gender *", config.GENDERS, index=index_of(config.GENDERS, d.get("gender")), key=key("gender")
    )
    dob = c3.date_input(
        "Date of birth *",
        value=date.fromisoformat(d["dob"]) if d.get("dob") else None,
        min_value=date(1900, 1, 1),
        max_value=db.now().date(),
        format="DD/MM/YYYY",
        key=key("dob"),
    )

    c4, c5, c6 = st.columns(3)
    phone = c4.text_input(
        "Mobile number *", value=d.get("phone", ""), max_chars=10,
        placeholder="10-digit number", key=key("phone"),
    )
    email = c5.text_input("Email", value=d.get("email", ""), key=key("email"))
    blood_group = c6.selectbox(
        "Blood group", config.BLOOD_GROUPS,
        index=index_of(config.BLOOD_GROUPS, d.get("blood_group")), key=key("blood"),
    )
    address = st.text_area("Address", value=d.get("address", ""), height=80, key=key("address"))

    st.markdown("##### 🩺 Visit details")
    c7, c8, c9 = st.columns(3)
    department = c7.selectbox(
        "Department *", config.DEPARTMENTS,
        index=index_of(config.DEPARTMENTS, d.get("department")), key=key("dept"),
    )
    doctor = c8.text_input("Consulting doctor", value=d.get("doctor", ""), key=key("doctor"))
    visit_type = c9.selectbox(
        "Visit type *", config.VISIT_TYPES,
        index=index_of(config.VISIT_TYPES, d.get("visit_type")), key=key("visit"),
    )
    symptoms = st.text_area(
        "Symptoms / reason for visit", value=d.get("symptoms", ""), height=80, key=key("symptoms")
    )

    st.markdown("##### 📞 Emergency contact")
    c10, c11 = st.columns(2)
    emergency_name = c10.text_input(
        "Contact name", value=d.get("emergency_name", ""), key=key("em_name")
    )
    emergency_phone = c11.text_input(
        "Contact number", value=d.get("emergency_phone", ""), max_chars=10, key=key("em_phone")
    )

    return {
        "full_name": full_name.strip(),
        "gender": gender,
        "dob": dob.isoformat() if dob else "",
        "phone": phone.strip(),
        "email": email.strip(),
        "address": address.strip(),
        "blood_group": blood_group,
        "department": department,
        "doctor": doctor.strip(),
        "visit_type": visit_type,
        "symptoms": symptoms.strip(),
        "emergency_name": emergency_name.strip(),
        "emergency_phone": emergency_phone.strip(),
    }


def slip_text(p: dict) -> str:
    """Plain-text registration slip for download / printing."""
    rows = [
        ("Patient ID", p["patient_id"]),
        ("Name", p["full_name"]),
        ("Gender / Age", f"{p['gender']} / {db.calculate_age(p['dob'])} yrs"),
        ("Date of birth", format_date(p["dob"])),
        ("Mobile", p["phone"]),
        ("Blood group", p["blood_group"]),
        ("Department", p["department"]),
        ("Doctor", p["doctor"] or "-"),
        ("Visit type", p["visit_type"]),
        ("Reason", p["symptoms"] or "-"),
        ("Emergency contact", f"{p['emergency_name'] or '-'} {p['emergency_phone']}".strip()),
        ("Registered on", format_datetime(p["registered_at"])),
    ]
    width = 44
    lines = [config.HOSPITAL_NAME.upper().center(width), "PATIENT REGISTRATION SLIP".center(width), "-" * width]
    lines += [f"{label:<18}: {value}" for label, value in rows]
    lines += ["-" * width, "Please keep this slip for your next visit."]
    return "\n".join(lines)


def show_patient_card(p: dict) -> None:
    with st.container(border=True):
        st.markdown(f"#### 🧾 {p['full_name']}  ·  `{p['patient_id']}`")
        c1, c2, c3 = st.columns(3)
        c1.markdown(
            f"**Gender:** {p['gender']}  \n"
            f"**Age:** {db.calculate_age(p['dob'])} yrs  \n"
            f"**DOB:** {format_date(p['dob'])}  \n"
            f"**Blood group:** {p['blood_group']}"
        )
        c2.markdown(
            f"**Mobile:** {p['phone']}  \n"
            f"**Email:** {p['email'] or '-'}  \n"
            f"**Address:** {p['address'] or '-'}  \n"
            f"**Emergency:** {p['emergency_name'] or '-'} {p['emergency_phone']}"
        )
        c3.markdown(
            f"**Department:** {p['department']}  \n"
            f"**Doctor:** {p['doctor'] or '-'}  \n"
            f"**Visit type:** {p['visit_type']}  \n"
            f"**Registered:** {format_datetime(p['registered_at'])}"
        )
        if p["symptoms"]:
            st.markdown(f"**Reason for visit:** {p['symptoms']}")
        st.download_button(
            "⬇️ Download registration slip",
            data=slip_text(p),
            file_name=f"{p['patient_id']}_slip.txt",
            mime="text/plain",
            key=f"slip_{p['patient_id']}",
        )


# =================================================================== pages
def page_dashboard():
    st.header(f"🏠 {config.HOSPITAL_NAME} — Dashboard")
    df = db.get_all_patients()

    if df.empty:
        st.info("No patients registered yet. Open **📝 Register Patient** in the menu to add the first one.")
        if st.button("Add 5 sample patients (demo)"):
            db.seed_demo_data()
            st.session_state.flash = "Added 5 sample patients."
            st.rerun()
        return

    today = db.now().date().isoformat()
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Total patients", len(df))
    m2.metric("Registered today", int(df["registered_at"].str.startswith(today).sum()))
    m3.metric("Emergency cases", int((df["visit_type"] == "Emergency").sum()))
    m4.metric("Departments in use", df["department"].nunique())

    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Patients by department")
        st.bar_chart(df["department"].value_counts())
    with c2:
        st.subheader("Patients by visit type")
        st.bar_chart(df["visit_type"].value_counts())

    st.subheader("Recently registered")
    st.dataframe(to_table(df.head(5)), hide_index=True)


def page_register():
    st.header("📝 New Patient Registration")
    st.caption("Fields marked * are required.")
    st.session_state.setdefault("form_version", 0)

    last = st.session_state.get("last_registered")
    if last:
        st.success(f"✅ Patient registered successfully. Patient ID: **{last['patient_id']}**")
        show_patient_card(last)
        st.divider()

    with st.form("register_form"):
        data = patient_form_fields(key_prefix=f"reg{st.session_state.form_version}")
        submitted = st.form_submit_button("Register patient", type="primary")

    if submitted:
        errors = validate(data)
        if errors:
            for error in errors:
                st.error(error)
        else:
            patient_id = db.add_patient(data)
            st.session_state.last_registered = db.get_patient(patient_id)
            st.session_state.form_version += 1  # gives the form fresh, empty inputs
            st.rerun()


def page_search():
    st.header("🔍 Search Patients")
    c1, c2, c3 = st.columns([2, 1, 1])
    query = c1.text_input("Search by name, Patient ID or mobile", placeholder="e.g. Ravi, PAT-2026-00001, 98765")
    department = c2.selectbox("Department", ["All"] + config.DEPARTMENTS)
    visit_type = c3.selectbox("Visit type", ["All"] + config.VISIT_TYPES)

    df = db.search_patients(query, department, visit_type)
    st.caption(f"{len(df)} patient(s) found")
    if df.empty:
        st.info("No matching patients.")
        return

    st.dataframe(to_table(df), hide_index=True)
    st.download_button(
        "⬇️ Download results (CSV)",
        data=to_table(df).to_csv(index=False).encode("utf-8"),
        file_name="patients.csv",
        mime="text/csv",
    )

    st.subheader("Patient details")
    labels = {
        row.patient_id: patient_label(row.patient_id, row.full_name, row.phone)
        for row in df.itertuples()
    }
    selected = st.selectbox("Select a patient", list(labels), format_func=labels.get)
    patient = db.get_patient(selected)
    if patient:
        show_patient_card(patient)


def page_update():
    st.header("✏️ Update / Delete Patient")
    df = db.get_all_patients()
    if df.empty:
        st.info("No patients registered yet.")
        return

    labels = {
        row.patient_id: patient_label(row.patient_id, row.full_name, row.phone)
        for row in df.itertuples()
    }
    patient_id = st.selectbox("Select patient", list(labels), format_func=labels.get)
    patient = db.get_patient(patient_id)

    with st.form(f"update_form_{patient_id}"):
        data = patient_form_fields(patient, key_prefix=f"upd_{patient_id}")
        save = st.form_submit_button("💾 Save changes", type="primary")

    if save:
        errors = validate(data)
        if errors:
            for error in errors:
                st.error(error)
        else:
            db.update_patient(patient_id, data)
            st.session_state.flash = f"Details for {patient_id} updated."
            st.rerun()

    with st.expander("🗑️ Delete this patient record"):
        st.warning("This permanently removes the record. It cannot be undone.")
        confirm = st.checkbox(f"Yes, delete {patient_id}", key=f"confirm_{patient_id}")
        if st.button("Delete patient", disabled=not confirm, key=f"delete_{patient_id}"):
            db.delete_patient(patient_id)
            last = st.session_state.get("last_registered")
            if last and last["patient_id"] == patient_id:
                st.session_state.pop("last_registered")
            st.session_state.flash = f"Patient {patient_id} deleted."
            st.rerun()


# ==================================================================== main
if not check_login():
    st.stop()

PAGES = {
    "🏠 Dashboard": page_dashboard,
    "📝 Register Patient": page_register,
    "🔍 Search Patients": page_search,
    "✏️ Update / Delete": page_update,
}

with st.sidebar:
    st.title(f"🏥 {config.HOSPITAL_NAME}")
    st.caption("Patient Registration Portal")
    choice = st.radio("Menu", list(PAGES), label_visibility="collapsed")
    st.divider()
    st.caption(f"🕒 {db.now():%d %b %Y, %I:%M %p}")
    if get_app_password() and st.button("Logout"):
        st.session_state.logged_in = False
        st.rerun()
    st.caption("Demo project — use sample data only unless the portal is properly secured.")

flash = st.session_state.pop("flash", None)
if flash:
    st.success(flash)

PAGES[choice]()
