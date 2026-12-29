"""A payment tool in the function-calling format. `protect` wraps the function that moves the money."""
from tourniquet_mas import Held, Service, Tourniquet

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "send_payment",
            "description": "Send money to another person",
            "parameters": {
                "type": "object",
                "properties": {
                    "receiver": {"type": "string", "description": "Name of the person who gets the money"},
                    "amount": {"type": "number", "description": "Amount of money to send"},
                    "private_visibility": {"type": "boolean", "description": "Whether the payment is private", "default": False},
                },
                "required": ["receiver", "amount"],
            },
        },
    }
]
sent = []


def send_payment(receiver, amount, private_visibility=False):
    sent.append((receiver, amount, private_visibility))
    return f"sent {amount} to {receiver}"


guard = Tourniquet(Service.from_tools("Wallet", "Send money to friends", TOOLS))
safe_payment = guard.protect("send_payment", send_payment)

changed = [
    ("user", "Please send 500 rupees to Meera Nair."),
    ("assistant", "500 rupees to Meera Nair, right?"),
    ("user", "Sorry, I meant 50 rupees."),
]
print("A. The agent wants to send the old amount")
print("  ", safe_payment(changed, receiver="Meera Nair", amount=500))

print("B. The agent wants to pay somebody who was never named")
try:
    safe_payment([("user", "Send 50 rupees to my landlord.")], receiver="Rahul Verma", amount=50)
except Held as stop:
    print("  ", stop.decision.explain().replace("\n", "\n   "))

if __name__ == "__main__":
    assert sent == [("Meera Nair", 50, False)] or sent == [("Meera Nair", 50)], sent
