"""Two agents of your own. The first writes a note, the second turns it into a call and loses a detail on the way."""
import datetime

from tourniquet_mas import Action, Field, Service, Tourniquet

cars = Service(
    "Cars",
    "Rent a car",
    fields=[
        Field("pickup_city", "City where the car is picked up"),
        Field("pickup_date", "Date on which the car is picked up", kind="date"),
        Field("return_date", "Date on which the car is brought back", kind="date"),
        Field("car_type", "Type of the car", choices=["Compact", "Standard", "SUV"]),
        Field("insurance", "Whether to buy insurance", kind="yes_no"),
    ],
    actions=[Action("ReserveCar", "Reserve a rental car", required=["pickup_city", "pickup_date", "return_date", "car_type", "insurance"])],
)
conversation = [
    ("user", "I want to rent an SUV in Pune from the 12th to the 15th of April."),
    ("assistant", "Do you want insurance?"),
    ("user", "Yes, please."),
]
note = {"pickup_city": "Pune", "pickup_date": "2027-04-12", "return_date": "2027-04-15", "car_type": "SUV", "insurance": "True"}
call = {"pickup_city": "Pune", "pickup_date": "2027-04-12", "return_date": "2027-04-12", "car_type": "Standard", "insurance": "True"}

decision = Tourniquet(cars).guard_call(conversation, "ReserveCar", call, note=note, today=datetime.date(2027, 4, 1))
print(decision.explain())

if __name__ == "__main__":
    assert decision.status == "repaired"
    assert decision.arguments == note
