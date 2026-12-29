"""A clinic assistant. One wrong time is repaired. One doctor that nobody asked for is not guessed: a person decides."""
import datetime

from tourniquet_mas import Action, Field, Search, Service, Tourniquet

clinic = Service(
    "Clinic",
    "Find doctors and book appointments with them",
    fields=[
        Field("doctor_name", "Name of the doctor"),
        Field("speciality", "Speciality of the doctor", choices=["Dentist", "Dermatologist", "General Practitioner"]),
        Field("appointment_date", "Date of the appointment", kind="date"),
        Field("appointment_time", "Time of the appointment", kind="time"),
    ],
    searches=[Search("FindDoctor", "Search for a doctor", ["doctor_name", "speciality"])],
    actions=[Action("BookAppointment", "Book an appointment with a doctor", required=["doctor_name", "appointment_date", "appointment_time"])],
)
results = {"Clinic": [{"doctor_name": "Dr. Asha Rao", "speciality": "Dentist"}, {"doctor_name": "Dr. Vikram Shah", "speciality": "Dentist"}]}
today = datetime.date(2027, 1, 11)  # a Monday
guard = Tourniquet(clinic)

print("A. The time was changed at the end")
a = guard.guard_call(
    [
        ("user", "I need a dentist this Thursday at 10 am."),
        ("assistant", "Dr. Asha Rao and Dr. Vikram Shah are available."),
        ("user", "Dr. Asha Rao, please."),
        ("assistant", "Thursday at 10 am with Dr. Asha Rao. Shall I book it?"),
        ("user", "Can we make it half past four in the afternoon instead?"),
    ],
    "BookAppointment",
    {"doctor_name": "Dr. Asha Rao", "appointment_date": "2027-01-14", "appointment_time": "10:00"},
    results,
    today=today,
)
print(a.explain())

print("\nB. The patient has not chosen a doctor, and the agent made one up")
b = guard.guard_call(
    [("user", "I need a dentist this Thursday at 10 am."), ("assistant", "Dr. Asha Rao and Dr. Vikram Shah are available."), ("user", "Fine, just book it.")],
    "BookAppointment",
    {"doctor_name": "Dr. John Smith", "appointment_date": "2027-01-14", "appointment_time": "10:00"},
    results,
    today=today,
)
print(b.explain())

if __name__ == "__main__":
    assert a.status == "repaired" and a.arguments["appointment_time"] == "16:30"
    assert b.status == "held" and b.arguments is None
