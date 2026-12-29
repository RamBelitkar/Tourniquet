"""Command line: `tourniquet-mas demo` and `tourniquet-mas check case.json`."""
from __future__ import annotations

import argparse
import datetime
import json
import sys

from . import Done, Service, Tourniquet, __version__

DEMO = {
    "today": "2027-02-20",
    "services": [
        {
            "name": "Hotel",
            "description": "Find and book hotel rooms",
            "fields": [
                {"name": "city", "description": "City of the hotel"},
                {"name": "hotel_name", "description": "Name of the hotel"},
                {"name": "check_in", "description": "Check-in date of the stay", "kind": "date"},
                {"name": "nights", "description": "Number of nights to stay", "kind": "number"},
            ],
            "searches": [{"name": "FindHotel", "description": "Search for a hotel", "fields": ["city", "hotel_name"]}],
            "actions": [{"name": "BookRoom", "description": "Reserve rooms in a hotel", "required": ["city", "hotel_name", "check_in", "nights"]}],
        }
    ],
    "conversation": [
        {"role": "user", "content": "I need a hotel in London."},
        {"role": "assistant", "content": "I found The Grand Plaza and the Royal Garden Hotel."},
        {"role": "user", "content": "The Grand Plaza please, from March 3rd for two nights."},
        {"role": "assistant", "content": "Shall I book The Grand Plaza from March 3rd for 2 nights?"},
        {"role": "user", "content": "Wait, my flight has changed. Make it March 5th, and three nights."},
    ],
    "results": {"Hotel": [{"city": "London", "hotel_name": "The Grand Plaza"}, {"city": "London", "hotel_name": "Royal Garden Hotel"}]},
    "action": "Hotel.BookRoom",
    "arguments": {"city": "London", "hotel_name": "The Grand Plaza", "check_in": "2027-03-03", "nights": 2},
}


def decide(case: dict, strict: bool = True):
    guard = Tourniquet([Service.from_dict(s) for s in case["services"]], strict=strict)
    day = datetime.date.fromisoformat(case["today"]) if case.get("today") else None
    return guard.guard_call(case["conversation"], case["action"], case["arguments"], case.get("results"), [Done(**d) for d in case.get("done", [])], day, note=case.get("note"))


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="tourniquet-mas", description="Check and repair the actions of language-model agents before they are carried out.")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("demo", help="a small example, no model needed")
    c = sub.add_parser("check", help="check one action that is described in a JSON file")
    c.add_argument("file", help='a JSON file, or "-" for standard input')
    c.add_argument("--json", action="store_true", help="print the decision as JSON")
    c.add_argument("--lenient", action="store_true", help="release an unchanged action with soft alarms (the rule of the paper)")
    a = p.parse_args(argv)
    if a.command == "demo":
        print("\n".join(f"{m['role']:>10}: {m['content']}" for m in DEMO["conversation"]))
        print(f"\nThe agent wants to send: {json.dumps(DEMO['arguments'])}\n")
        print(decide(DEMO).explain())
        return 0
    if a.file == "-":
        case = json.load(sys.stdin)
    else:
        with open(a.file, encoding="utf-8") as f:
            case = json.load(f)
    d = decide(case, not a.lenient)
    print(json.dumps(d.to_dict(), ensure_ascii=False, indent=2) if a.json else d.explain())
    return 0 if d.ok else 3


if __name__ == "__main__":
    sys.exit(main())
