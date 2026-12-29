import datetime
import json

import pytest
from everyday import RESULTS, RIGHT, T, WRONG, talk

from tourniquet_mas import Action, Done, Field, FunctionModel, Held, Search, Service, Tourniquet

HOTEL = Service(
    "Hotel",
    "Find and book hotel rooms",
    [Field("hotel_name", "Name of the hotel"), Field("check_in", "Check-in date", kind="date"), Field("nights", "Number of nights to stay", kind="number")],
    [Action("BookRoom", "Reserve rooms in a hotel", ["hotel_name", "check_in", "nights"])],
    [Search("FindHotel", "Search for a hotel", ["hotel_name"])],
)
ROWS = {"Hotel": [{"hotel_name": "Palm Inn"}, {"hotel_name": "Sea View Resort"}]}
TALK = talk("Palm Inn from 10 January for 2 nights, please.")
GOOD = {"hotel_name": "Palm Inn", "check_in": "2027-01-10", "nights": 2}


def results(service):
    return {service.name: RESULTS[service.name]} if service.name in RESULTS else None


@pytest.mark.parametrize("service,conversation,action,right", RIGHT)
def test_a_right_call_is_never_changed(service, conversation, action, right):
    d = Tourniquet(service).guard_call(conversation, action, right, results(service), today=T)
    assert d.status in ("accepted", "held"), d.explain()


def test_most_right_calls_pass():
    n = sum(Tourniquet(s).guard_call(c, a, g, results(s), today=T).status == "accepted" for s, c, a, g in RIGHT)
    assert n >= 46, n


@pytest.mark.parametrize("service,conversation,action,wrong,right", WRONG)
def test_a_wrong_call_never_becomes_another_wrong_call(service, conversation, action, wrong, right):
    d = Tourniquet(service).guard_call(conversation, action, wrong, results(service), today=T)
    assert d.status != "repaired" or d.arguments == {k: str(v) for k, v in right.items()}, d.explain()


def test_most_wrong_calls_are_stopped():
    missed = [c for s, c, a, w, _ in WRONG if Tourniquet(s).guard_call(c, a, w, results(s), today=T).status == "accepted"]
    assert len(missed) <= 2, missed  # two known limits: swapped cities, and a word choice that the rules cannot judge


def test_no_call_that_cannot_be_read_is_released():
    g = Tourniquet(HOTEL)
    for action, args in (("Fly", GOOD), ("BookRoom", {}), ("BookRoom", {"hotel_name": {"x": 1}}), ("BookRoom", {"hotel_name": "Palm Inn", "check_in": "soon", "nights": "many"})):
        d = g.guard_call([("user", "hello")], action, args, ROWS, today=T)
        assert d.status == "held" and d.arguments is None and d.open and d.question()


def test_the_same_booking_is_not_made_twice():
    d = Tourniquet(HOTEL).guard_call([*TALK, ("assistant", "Booked."), ("user", "Great, thanks.")], "BookRoom", GOOD, ROWS, done=[Done("Hotel.BookRoom", GOOD, after=2)], today=T)
    assert d.status == "held" and {a.code for a in d.alarms} == {"already_done"}


def test_check_only_reports():
    g = Tourniquet(HOTEL)
    assert g.check(TALK, "BookRoom", GOOD, ROWS, today=T) == []
    assert [a.field for a in g.check(TALK, "BookRoom", {**GOOD, "nights": 4}, ROWS, today=T)] == ["nights"]


def test_message_formats_give_the_same_decision():
    g = Tourniquet(HOTEL)
    a = g.guard_call(TALK, "Hotel.BookRoom", GOOD, ROWS, today=T)
    b = g.guard_call([{"role": "system", "content": "Be kind."}, {"role": "user", "content": [{"type": "text", "text": TALK[0][1]}]}, {"role": "assistant", "content": None}], "BookRoom", {**GOOD, "check_in": datetime.date(2027, 1, 10)}, ROWS, today=T)
    assert (a.status, a.arguments) == (b.status, b.arguments) and a.status == "accepted"
    json.dumps(a.to_dict())


def test_a_done_action_keeps_its_place_when_messages_are_skipped():
    g = Tourniquet(HOTEL)
    c = g._case([("system", "x"), *TALK, ("tool", "y"), ("user", "thanks")], None, [Done("BookRoom", GOOD, after=3)], None)
    assert c["done"][0]["at"] == 1 and len(c["dialog"]) == 2


def test_strict_and_lenient():
    args = {**GOOD, "hotel_name": "Grand Budapest"}
    c = talk("I need a room from 10 January for 2 nights.")
    assert Tourniquet(HOTEL).guard_call(c, "BookRoom", args, ROWS, today=T).status == "held"
    d = Tourniquet(HOTEL, strict=False).guard_call(c, "BookRoom", args, ROWS, today=T)
    assert d.status == "accepted" and [a.field for a in d.open] == ["hotel_name"]


def test_a_model_is_asked_only_when_needed_and_a_split_vote_holds():
    asked = []

    def always_a(messages):
        asked.append(messages)
        return "A"

    g = Tourniquet(HOTEL, model=FunctionModel(always_a))
    assert g.guard_call(TALK, "BookRoom", GOOD, ROWS, today=T).status == "accepted" and not asked
    d = g.guard_call(talk("I need a room from 10 January for 2 nights."), "BookRoom", {**GOOD, "hotel_name": "Grand Budapest"}, ROWS, today=T)
    assert d.status == "held" and asked  # "A" in both orders means two different values


def test_run_team():
    note = json.dumps({"request": "Hotel.BookRoom", "values": {"hotel_name": "Palm Inn", "check_in": "2027-01-10", "nights": "2"}})

    def model(messages):
        role = messages[0]["content"].split(" in ")[0]
        call = json.dumps({"name": "Hotel.BookRoom", "arguments": {"hotel_name": "Palm Inn", "check_in": "2027-01-10", "nights": "2"}})
        return note if role == "You are the Reader" else call

    d = Tourniquet(HOTEL, model=FunctionModel(model)).run_team(TALK, ROWS, today=T)
    assert d.status == "accepted" and d.arguments["hotel_name"] == "Palm Inn" and d.model_calls == 3
    with pytest.raises(ValueError):
        Tourniquet(HOTEL).run_team(TALK, ROWS)


def test_protect():
    booked = []
    book = Tourniquet(HOTEL).protect("BookRoom", lambda **a: booked.append(a) or "ok")
    assert book(TALK, results=ROWS, today=T, **{**GOOD, "nights": 3}) == "ok"
    assert booked == [{"hotel_name": "Palm Inn", "check_in": "2027-01-10", "nights": "2"}]
    with pytest.raises(Held) as e:
        book([("user", "hello")], results=ROWS, today=T, **GOOD)
    assert e.value.decision.status == "held" and len(booked) == 1


def test_the_date_is_not_shared_between_calls():
    from tourniquet_mas import _method as m

    Tourniquet(HOTEL).guard_call(TALK, "BookRoom", GOOD, ROWS, today=T)
    assert m.TODAY.get() == datetime.date.today()


@pytest.mark.parametrize("today,text,want", [
    ((2026, 12, 29), "on 3 January", "2027-01-03"),
    ((2026, 12, 29), "January 3, 2028", "2028-01-03"),
    ((2026, 12, 29), "the 3rd", "2027-01-03"),
    ((2026, 6, 10), "on the 3rd", "2026-07-03"),
    ((2026, 6, 10), "tomorrow", "2026-06-11"),
    ((2026, 6, 10), "2026-06-12", "2026-06-12"),
])
def test_dates(today, text, want):
    from tourniquet_mas import _method as m

    token = m.TODAY.set(datetime.date(*today))
    try:
        assert [d[1] for d in m.dates_in(text)] == [want]
    finally:
        m.TODAY.reset(token)
