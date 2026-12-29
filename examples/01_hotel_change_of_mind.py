"""The customer changes the date and the number of nights. The agent still sends the old ones."""
import datetime

from tourniquet_mas import Action, Field, Search, Service, Tourniquet

hotel = Service(
    "Hotel",
    "Find and book hotel rooms",
    fields=[
        Field("city", "City of the hotel"),
        Field("hotel_name", "Name of the hotel"),
        Field("street_address", "Address of the hotel"),
        Field("check_in", "Check-in date of the stay", kind="date"),
        Field("nights", "Number of nights to stay", kind="number"),
        Field("rooms", "Number of rooms to reserve", choices=[1, 2, 3]),
    ],
    searches=[Search("FindHotel", "Search for a hotel", ["city", "hotel_name", "street_address"])],
    actions=[Action("BookRoom", "Reserve rooms in a hotel", required=["city", "hotel_name", "check_in", "nights"], optional={"rooms": 1})],
)

conversation = [
    {"role": "user", "content": "I need a hotel in London."},
    {"role": "assistant", "content": "I found The Grand Plaza and the Royal Garden Hotel."},
    {"role": "user", "content": "The Grand Plaza please, from March 3rd for two nights."},
    {"role": "assistant", "content": "Shall I book The Grand Plaza from March 3rd for 2 nights?"},
    {"role": "user", "content": "Wait, my flight has changed. Make it March 5th, and three nights."},
]
results = {
    "Hotel": [
        {"city": "London", "hotel_name": "The Grand Plaza", "street_address": "10 High Street"},
        {"city": "London", "hotel_name": "Royal Garden Hotel", "street_address": "2 Park Road"},
    ]
}

guard = Tourniquet(hotel)
decision = guard.guard_call(
    conversation,
    "BookRoom",
    {"city": "London", "hotel_name": "The Grand Plaza", "check_in": "2027-03-03", "nights": 2},
    results=results,
    today=datetime.date(2027, 2, 20),
)
print(decision.explain())

if __name__ == "__main__":
    assert decision.status == "repaired"
    assert decision.arguments == {"city": "London", "hotel_name": "The Grand Plaza", "check_in": "2027-03-05", "nights": "3"}
