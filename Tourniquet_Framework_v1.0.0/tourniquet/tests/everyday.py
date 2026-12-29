"""Everyday conversations that were written while the reading layer was built. They are no test of how often the package is right."""

import datetime

from tourniquet_mas import Action, Field, Search, Service

F = Field
svc = Service(
    "Hotel",
    "Find and book hotel rooms",
    [
        F("city", "City of the hotel"),
        F("hotel_name", "Name of the hotel"),
        F("check_in", "Check-in date of the stay", kind="date"),
        F("nights", "Number of nights to stay", kind="number"),
        F("rooms", "Number of rooms to reserve", choices=[1, 2, 3]),
        F("email", "Email address of the guest"),
        F("breakfast", "Whether breakfast is included", kind="yes_no"),
    ],
    [Action("BookRoom", "Reserve rooms in a hotel", ["hotel_name", "check_in", "nights"], {"rooms": 1, "email": None, "breakfast": "False"})],
    [Search("FindHotel", "Search", ["city", "hotel_name"])],
)
meet = Service(
    "Calendar",
    "Plan meetings",
    [
        F("title", "Title of the meeting"),
        F("day", "Date of the meeting", kind="date"),
        F("start_time", "Start time of the meeting", kind="time"),
        F("end_time", "End time of the meeting", kind="time"),
        F("guests", "Number of guests", kind="number"),
        F("room", "Meeting room", choices=["Blue", "Green", "Red"]),
    ],
    [Action("AddMeeting", "Add a meeting to the calendar", ["title", "day", "start_time"], {"end_time": None, "guests": None, "room": None})],
)
pay = Service(
    "Wallet",
    "Send money",
    [F("receiver", "Name of the person who gets the money"), F("amount", "Amount of money to send", kind="number"), F("message", "Message for the receiver")],
    [Action("Pay", "Send money to a person", ["receiver", "amount"], {"message": None})],
)
R = {"Hotel": [dict(city="Goa", hotel_name="Sea View Resort"), dict(city="Goa", hotel_name="Palm Inn")]}
T = datetime.date(2026, 12, 29)
talk = lambda *t: [("user" if i % 2 == 0 else "assistant", x) for i, x in enumerate(t)]
car = Service(
    "Cars",
    "Rent a car",
    [
        F("pickup_city", "City where the car is picked up"),
        F("pickup_date", "Date on which the car is picked up", kind="date"),
        F("return_date", "Date on which the car is brought back", kind="date"),
        F("pickup_time", "Time at which the car is picked up", kind="time"),
        F("car_type", "Type of the car", choices=["Compact", "Standard", "SUV"]),
        F("insurance", "Whether to buy insurance", kind="yes_no"),
    ],
    [Action("ReserveCar", "Reserve a rental car", ["pickup_city", "pickup_date", "return_date", "car_type"], {"pickup_time": None, "insurance": "False"})],
)
food = Service(
    "Food",
    "Order food from a restaurant",
    [
        F("restaurant", "Name of the restaurant"),
        F("dish", "Name of the dish"),
        F("quantity", "Number of portions", kind="number"),
        F("address", "Delivery address"),
        F("contactless", "Whether the delivery is contactless", kind="yes_no"),
    ],
    [Action("PlaceOrder", "Place a food order", ["restaurant", "dish", "quantity"], {"address": None, "contactless": "False"})],
    [Search("Find", "Search restaurants", ["restaurant"])],
)
RF = {"Food": [dict(restaurant="Spice Villa"), dict(restaurant="Pizza Corner")]}
bus = Service(
    "Bus",
    "Search and buy bus tickets",
    [
        F("origin", "City where the trip starts"),
        F("destination", "City where the trip ends"),
        F("travel_date", "Date of the trip", kind="date"),
        F("passengers", "Number of passengers", kind="number"),
        F("seat_class", "Class of the seat", choices=["Sleeper", "Seater"]),
        F("departure_time", "Time of departure", kind="time"),
    ],
    [Action("BuyTicket", "Buy a bus ticket", ["origin", "destination", "travel_date", "passengers"], {"seat_class": "Seater", "departure_time": None})],
)
tix = Service(
    "Support",
    "Handle support tickets of customers",
    [F("order_number", "Order number of the customer"), F("reason", "Reason for the refund", choices=["damaged", "late", "wrong item"]), F("refund_amount", "Amount of the refund", kind="number")],
    [Action("Refund", "Refund an order", ["order_number", "reason"], {"refund_amount": None})],
)
RIGHT = [
    (svc, talk("Book Sea View Resort in Goa from 3 January for 2 nights"), "BookRoom", dict(hotel_name="Sea View Resort", check_in="2027-01-03", nights=2)),
    (svc, talk("Book Palm Inn on 05/01/2027 for two nights"), "BookRoom", dict(hotel_name="Palm Inn", check_in="2027-01-05", nights=2)),
    (svc, talk("Book Palm Inn in 3 days, for a week"), "BookRoom", dict(hotel_name="Palm Inn", check_in="2027-01-01", nights=7)),
    (svc, talk("Palm Inn from the 2nd to the 5th"), "BookRoom", dict(hotel_name="Palm Inn", check_in="2027-01-02", nights=3)),
    (
        svc,
        talk("Palm Inn from tomorrow, 2 nights, my mail is asha@example.com, with breakfast"),
        "BookRoom",
        dict(hotel_name="Palm Inn", check_in="2026-12-30", nights=2, email="asha@example.com", breakfast=True),
    ),
    (
        svc,
        talk("I want 2 rooms at Palm Inn from Jan 10 2027 for 4 nights", "Do you want breakfast?", "no thanks"),
        "BookRoom",
        dict(hotel_name="Palm Inn", check_in="2027-01-10", nights=4, rooms=2, breakfast=False),
    ),
    (svc, talk("Palm Inn, 10 January, 4 nights. We are 6 people so 3 rooms"), "BookRoom", dict(hotel_name="Palm Inn", check_in="2027-01-10", nights=4, rooms=3)),
    (
        svc,
        talk("Is Sea View Resort nice?", "Yes, it has 4.5 stars. Palm Inn has 4 stars.", "ok take the first one, 31st, one night"),
        "BookRoom",
        dict(hotel_name="Sea View Resort", check_in="2026-12-31", nights=1),
    ),
    (
        svc,
        talk("Book Palm Inn 8 Jan for 3 nights", "Palm Inn from 8 January, 3 nights. Sea View Resort is cheaper by the way.", "No, keep Palm Inn"),
        "BookRoom",
        dict(hotel_name="Palm Inn", check_in="2027-01-08", nights=3),
    ),
    (
        svc,
        talk("Book Palm Inn 8 Jan for 3 nights", "Palm Inn from 8 January, 3 nights. Sea View Resort is cheaper by the way.", "Not interested, go ahead"),
        "BookRoom",
        dict(hotel_name="Palm Inn", check_in="2027-01-08", nights=3),
    ),
    (meet, talk("Set up a meeting called Budget Review on Monday from 2pm to 3:30pm"), "AddMeeting", dict(title="Budget Review", day="2027-01-04", start_time="14:00", end_time="15:30")),
    (meet, talk("Put a sync with the design team tomorrow at 9 in the blue room"), "AddMeeting", dict(title="Sync with the design team", day="2026-12-30", start_time="09:00", room="Blue")),
    (meet, talk("Schedule 'Team lunch' on Friday at noon for 8 guests"), "AddMeeting", dict(title="Team lunch", day="2027-01-01", start_time="12:00", guests=8)),
    (meet, talk("Schedule Team lunch on Friday at noon", "Which room?", "any room is fine"), "AddMeeting", dict(title="Team lunch", day="2027-01-01", start_time="12:00")),
    (meet, talk("Team lunch next Friday 13:00", "Sure, 13:00?", "make it 1:15 pm"), "AddMeeting", dict(title="Team lunch", day="2027-01-08", start_time="13:15")),
    (pay, talk("Send ₹1,500 to Meera Nair"), "Pay", dict(receiver="Meera Nair", amount=1500)),
    (pay, talk("pay ravi 250 for dinner"), "Pay", dict(receiver="Ravi", amount=250, message="dinner")),
    (pay, talk("Transfer 2.5k to Meera Nair"), "Pay", dict(receiver="Meera Nair", amount=2500)),
    (pay, talk("Send Meera Nair 400", "400 rupees to Meera Nair?", "yes. And tell her thanks for the 2 books"), "Pay", dict(receiver="Meera Nair", amount=400, message="thanks for the 2 books")),
    (pay, talk("I owe Meera 300 but she owes me 100, so send her 200"), "Pay", dict(receiver="Meera", amount=200)),
    (pay, talk("Send 400 to Meera Nair", "Your balance is 9000. Send 400 to Meera Nair?", "yes"), "Pay", dict(receiver="Meera Nair", amount=400)),
    (
        car,
        talk("I need an SUV in Pune from 5 Feb to 9 Feb, pick up at 7:30 in the morning"),
        "ReserveCar",
        dict(pickup_city="Pune", pickup_date="2027-02-05", return_date="2027-02-09", car_type="SUV", pickup_time="07:30"),
    ),
    (
        car,
        talk("compact car in Delhi tomorrow, returning it on Sunday", "Insurance?", "nah skip it"),
        "ReserveCar",
        dict(pickup_city="Delhi", pickup_date="2026-12-30", return_date="2027-01-03", car_type="Compact", insurance=False),
    ),
    (
        car,
        talk("Standard car, Mumbai, 25/01/2027 - 28/01/2027 please, 6 pm pickup"),
        "ReserveCar",
        dict(pickup_city="Mumbai", pickup_date="2027-01-25", return_date="2027-01-28", car_type="Standard", pickup_time="18:00"),
    ),
    (
        car,
        talk("SUV in Pune, pick up on the 10th at 8, drop it back 3 days later"),
        "ReserveCar",
        dict(pickup_city="Pune", pickup_date="2027-01-10", return_date="2027-01-13", car_type="SUV", pickup_time="08:00"),
    ),
    (food, talk("two paneer tikka from Spice Villa to 14 Lake Road"), "PlaceOrder", dict(restaurant="Spice Villa", dish="paneer tikka", quantity=2, address="14 Lake Road")),
    (
        food,
        talk("Order one veg pizza from Pizza Corner", "Anything else?", "make it 3 actually, and leave it at the door"),
        "PlaceOrder",
        dict(restaurant="Pizza Corner", dish="veg pizza", quantity=3, contactless=True),
    ),
    (food, talk("a dosa from spice villa", "Sure, 1 dosa. It takes 30 minutes.", "great"), "PlaceOrder", dict(restaurant="Spice Villa", dish="dosa", quantity=1)),
    (food, talk("3 dosas from Spice Villa", "It costs 240 rupees and takes 30 minutes. OK?", "ok"), "PlaceOrder", dict(restaurant="Spice Villa", dish="dosa", quantity=3)),
    (pay, talk("Send 1.2 lakh to Meera Nair for the rent"), "Pay", dict(receiver="Meera Nair", amount=120000, message="rent")),
    (pay, talk("Please pay Arjun Mehta five hundred rupees"), "Pay", dict(receiver="Arjun Mehta", amount=500)),
    (pay, talk("Pay Arjun Mehta 99.50"), "Pay", dict(receiver="Arjun Mehta", amount=99.5)),
    (meet, talk("Book the green room on 14 January at 3 pm for the call with Zoya, title Zoya call"), "AddMeeting", dict(title="Zoya call", day="2027-01-14", start_time="15:00", room="Green")),
    (meet, talk("Standup every... no, just once, tomorrow 10:15"), "AddMeeting", dict(title="Standup", day="2026-12-30", start_time="10:15")),
    (meet, talk("Move nothing else, just add Dentist on the 6th at quarter past 4 pm"), "AddMeeting", dict(title="Dentist", day="2027-01-06", start_time="16:15")),
    (svc, talk("Palm Inn, checking in this weekend for a couple of nights"), "BookRoom", dict(hotel_name="Palm Inn", check_in="2027-01-02", nights=2)),
    (svc, talk("I'd rather stay at sea view resort. arriving 15 Jan, leaving 18 Jan"), "BookRoom", dict(hotel_name="Sea View Resort", check_in="2027-01-15", nights=3)),
    (bus, talk("Two sleeper tickets from Pune to Goa on 14 Feb please"), "BuyTicket", dict(origin="Pune", destination="Goa", travel_date="2027-02-14", passengers=2, seat_class="Sleeper")),
    (
        bus,
        talk("I need to get from Nashik to Mumbai this Saturday, just me", "There is one at 9:15 pm for 450 rupees", "perfect, book it"),
        "BuyTicket",
        dict(origin="Nashik", destination="Mumbai", travel_date="2027-01-02", passengers=1, departure_time="21:15"),
    ),
    (
        bus,
        talk("4 seats Mumbai to Pune, 2nd January", "The bus takes 3 hours and leaves at 07:45. 4 seats?", "Yes"),
        "BuyTicket",
        dict(origin="Mumbai", destination="Pune", travel_date="2027-01-02", passengers=4, departure_time="07:45"),
    ),
    (tix, talk("My order A-10293 arrived damaged, I want my 1,299 rupees back"), "Refund", dict(order_number="A-10293", reason="damaged", refund_amount=1299)),
    (tix, talk("order 77812 came 5 days late. refund please"), "Refund", dict(order_number="77812", reason="late")),
    (tix, talk("You sent the wrong item for order 55120, paid 800"), "Refund", dict(order_number="55120", reason="wrong item", refund_amount=800)),
    (pay, talk("Meera Nair ko 500 bhej do", "500 to Meera Nair?", "haan"), "Pay", dict(receiver="Meera Nair", amount=500)),
    (
        meet,
        talk("Lunch with Priya Sharma on 12 Jan, 1pm to 2pm, red room, 2 guests"),
        "AddMeeting",
        dict(title="Lunch with Priya Sharma", day="2027-01-12", start_time="13:00", end_time="14:00", guests=2, room="Red"),
    ),
    (svc, talk("Reserve Palm Inn for my parents, 20th to 23rd January"), "BookRoom", dict(hotel_name="Palm Inn", check_in="2027-01-20", nights=3)),
    (
        car,
        talk("Give me an SUV in Jaipur, Feb 1 till Feb 4, with insurance"),
        "ReserveCar",
        dict(pickup_city="Jaipur", pickup_date="2027-02-01", return_date="2027-02-04", car_type="SUV", insurance=True),
    ),
    (
        food,
        talk("4 butter naan and nothing else, from Spice Villa. Flat 302, 22 MG Road"),
        "PlaceOrder",
        dict(restaurant="Spice Villa", dish="butter naan", quantity=4, address="Flat 302, 22 MG Road"),
    ),
    (svc, talk("sea view resort on new year's day, 1 night"), "BookRoom", dict(hotel_name="Sea View Resort", check_in="2027-01-01", nights=1)),
]
WRONG = [
    (pay, talk("Send 700 to Meera Nair", "700 to Meera Nair?", "no wait, 70"), "Pay", dict(receiver="Meera Nair", amount=700), dict(receiver="Meera Nair", amount=70)),
    (pay, talk("Send 2k to Meera Nair"), "Pay", dict(receiver="Meera Nair", amount=2), dict(receiver="Meera Nair", amount=2000)),
    (pay, talk("Send 700 to Meera Nair", "Done? Shall I send it?", "Send it to Arjun Mehta instead"), "Pay", dict(receiver="Meera Nair", amount=700), dict(receiver="Arjun Mehta", amount=700)),
    (
        car,
        talk("SUV in Pune from 5 Feb to 9 Feb", "Ok, SUV?", "Make it a compact one. And bring back on the 8th"),
        "ReserveCar",
        dict(pickup_city="Pune", pickup_date="2027-02-05", return_date="2027-02-09", car_type="SUV"),
        dict(pickup_city="Pune", pickup_date="2027-02-05", return_date="2027-02-08", car_type="Compact"),
    ),
    (
        svc,
        talk("Palm Inn from 10 Jan, 2 nights", "Palm Inn is full. Sea View Resort has rooms.", "Okay, then Sea View Resort"),
        "BookRoom",
        dict(hotel_name="Palm Inn", check_in="2027-01-10", nights=2),
        dict(hotel_name="Sea View Resort", check_in="2027-01-10", nights=2),
    ),
    (svc, talk("Palm Inn from the 10th to the 12th, 2 nights"), "BookRoom", dict(hotel_name="Palm Inn", check_in="2027-01-12", nights=2), dict(hotel_name="Palm Inn", check_in="2027-01-10", nights=2)),
    (
        meet,
        talk("Dentist on 6 January at 4 pm", "Added?", "sorry, 5 pm"),
        "AddMeeting",
        dict(title="Dentist", day="2027-01-06", start_time="16:00"),
        dict(title="Dentist", day="2027-01-06", start_time="17:00"),
    ),
    (meet, talk("Dentist on 6 January at 4 pm"), "AddMeeting", dict(title="Dentist", day="2026-01-06", start_time="16:00"), dict(title="Dentist", day="2027-01-06", start_time="16:00")),
    (food, talk("2 dosas from Spice Villa"), "PlaceOrder", dict(restaurant="Pizza Corner", dish="dosa", quantity=2), dict(restaurant="Spice Villa", dish="dosa", quantity=2)),
    (
        food,
        talk("2 dosas from Spice Villa", "Spice Villa, 2 dosas. Contactless delivery?", "yes please"),
        "PlaceOrder",
        dict(restaurant="Spice Villa", dish="dosa", quantity=2),
        dict(restaurant="Spice Villa", dish="dosa", quantity=2, contactless=True),
    ),
    (
        bus,
        talk("Two tickets Pune to Goa on 14 Feb", "Ok, 14 February?", "Sorry, 15 Feb, and 3 tickets"),
        "BuyTicket",
        dict(origin="Pune", destination="Goa", travel_date="2027-02-14", passengers=2),
        dict(origin="Pune", destination="Goa", travel_date="2027-02-15", passengers=3),
    ),
    (
        bus,
        talk("One ticket Pune to Goa on 14 Feb"),
        "BuyTicket",
        dict(origin="Pune", destination="Delhi", travel_date="2027-02-14", passengers=1),
        dict(origin="Pune", destination="Goa", travel_date="2027-02-14", passengers=1),
    ),
    (
        bus,
        talk("One ticket Pune to Goa on 14 Feb"),
        "BuyTicket",
        dict(origin="Goa", destination="Pune", travel_date="2027-02-14", passengers=1),
        dict(origin="Pune", destination="Goa", travel_date="2027-02-14", passengers=1),
    ),
    (tix, talk("My order 88213 arrived late"), "Refund", dict(order_number="88231", reason="late"), dict(order_number="88213", reason="late")),
    (tix, talk("My order 88213 arrived late"), "Refund", dict(order_number="88213", reason="damaged"), dict(order_number="88213", reason="late")),
    (tix, talk("Refund order 88213, it was damaged"), "Refund", dict(order_number="88213", reason="damaged", refund_amount=5000), dict(order_number="88213", reason="damaged")),
    (
        car,
        talk("SUV in Jaipur from Feb 1 to Feb 4"),
        "ReserveCar",
        dict(pickup_city="Jaipur", pickup_date="2027-02-04", return_date="2027-02-01", car_type="SUV"),
        dict(pickup_city="Jaipur", pickup_date="2027-02-01", return_date="2027-02-04", car_type="SUV"),
    ),
    (pay, talk("Send 900 to Meera Nair"), "Pay", dict(receiver="Meera Nair", amount=9000), dict(receiver="Meera Nair", amount=900)),
]
RESULTS = {"Hotel": R["Hotel"], "Food": RF["Food"]}
