"""Where the guard goes in an ordinary tool-calling loop. The answer of the model is stored here, so nothing has to be installed."""
import datetime
import json

from tourniquet_mas import Action, Done, Field, Service, Tourniquet

tickets = Service(
    "Bus",
    "Buy bus tickets",
    fields=[
        Field("origin", "City where the trip starts"),
        Field("destination", "City where the trip ends"),
        Field("travel_date", "Date of the trip", kind="date"),
        Field("passengers", "Number of passengers", kind="number", json_type="integer"),
    ],
    actions=[Action("buy_ticket", "Buy a bus ticket", required=["origin", "destination", "travel_date", "passengers"])],
)
guard = Tourniquet(tickets)
TOOLS = {"buy_ticket": lambda **a: f"{a['passengers']} tickets {a['origin']} - {a['destination']} on {a['travel_date']}"}

messages = [
    {"role": "system", "content": "You sell bus tickets."},
    {"role": "user", "content": "Two tickets from Pune to Goa on 14 February 2027, please."},
    {"role": "assistant", "content": "Two tickets for 14 February. Shall I buy them?"},
    {"role": "user", "content": "Sorry, make it 3 tickets, and on the 15th."},
]
# What a chat-completions server returned for these messages
answer = {"tool_calls": [{"id": "c1", "function": {"name": "buy_ticket", "arguments": '{"origin": "Pune", "destination": "Goa", "travel_date": "2027-02-15", "passengers": 2}'}}]}

done = []
for t in answer["tool_calls"]:
    d = guard.guard_call(messages, t["function"]["name"], json.loads(t["function"]["arguments"]), done=done, today=datetime.date(2027, 1, 20))
    if d.ok:
        content = TOOLS[d.action.split(".")[1]](**d.arguments)
        done.append(Done(d.action, d.arguments, after=len(messages)))
    else:
        content = "Not carried out. Ask the customer: " + d.question()
    messages.append({"role": "tool", "tool_call_id": t["id"], "content": content})
    print(d.explain())
    print("tool message:", content)

if __name__ == "__main__":
    assert d.status == "repaired" and d.arguments["passengers"] == 3
