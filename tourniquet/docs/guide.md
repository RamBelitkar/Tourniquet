# Guide

## Describe a service

A `Service` has fields, actions and searches. An **action** changes something (book, pay, send). A **search** only looks something up; name the fields that its records hold, so that the records count as evidence.

| `kind` | Meaning | You may send |
|---|---|---|
| `text` | a name, a place, an address | text |
| `date` | one day | `"2027-03-05"`, `"March 5"`, `datetime.date` |
| `time` | time of day | `"16:30"`, `"4:30 pm"`, `datetime.time` |
| `number` | an amount or a count | `3`, `"3"`, `"three"` |
| `list` | one of `choices` | the choice |
| `yes_no` | true or false | `True`, `"yes"` |

Without `kind`, it is read from the choices, the name and the description. State it if you can.

**Descriptions matter.** The rules read them. "Check-in date of the stay" is better than "date", and "Amount of money to send" is better than "value".

Optional fields can have a usual value: `optional={"rooms": 1, "remark": None}`. A usual value is used if the conversation says nothing.

Other ways: `Service.from_tools(...)` for function-calling definitions, `Service.from_dict(...)` for JSON, `Service.from_sgd(...)` for the dataset of the paper.

## Guard a call

```python
decision = guard.guard_call(conversation, action, arguments, results=None, done=(), today=None, note=None)
```

| Argument | Meaning |
|---|---|
| `conversation` | chat messages or `(speaker, text)` pairs, oldest first. System and tool messages are skipped |
| `results` | `{service name: [records]}` from the searches of this conversation. **Give them if you have them**, they are the best evidence |
| `done` | actions already carried out: `Done("Hotel.BookRoom", {...}, after=6)`, where `after` is the number of messages at that time. Prevents double bookings |
| `today` | the date of the conversation. Default: today. "Tomorrow" and "Friday" are counted from it |
| `note` | the note of an earlier agent `{field: value}`. The call is then compared with it |

The `Decision`:

| | |
|---|---|
| `status`, `ok` | `accepted`, `repaired` or `held`; `ok` is False if held |
| `action`, `arguments` | what to send. `None` if held |
| `changes` | `{field: (before, after)}` |
| `alarms` | what the checks found |
| `open` | what is still unclear |
| `question()` | one sentence to ask the customer |
| `explain()`, `to_dict()` | for people and for logs |

Values are handed back as text: dates as `YYYY-MM-DD`, times as `HH:MM`. Fields from tool definitions of type `integer`, `number` and `boolean`, and fields with `json_type`, come back in that type.

`guard.check(...)` takes the same arguments and only returns the alarms.

## Settings

| `Tourniquet(...)` | |
|---|---|
| `model=None` | without a model, a choice that the evidence leaves open is held |
| `strict=True` | an alarm that cannot be cleared holds the action. `False` is the rule of the paper: an unchanged action is released if only soft alarms are left, and they are reported as warnings |
| `prefer_future=True` | "3 January" said in December means next January. Set it to `False` for services about the past |

## Your own model

Any object with these two methods works:

```python
class MyModel:
    def generate(self, messages, seed): ...   # -> text
    def choose(self, messages, count): ...    # -> probabilities of the letters A, B, C ...
```

An answer below an average probability of 0.80 is asked again with the whole conversation, and below 0.50 the value is not taken. If your model gives no probabilities, `FunctionModel` counts the written letter as a vote. The question is asked in two orders, and if the votes differ, the action is held.

## Command line

```bash
tourniquet-mas demo
tourniquet-mas check examples/case.json          # exit code 0: send it, 3: held
tourniquet-mas check examples/case.json --json
```

## Privacy

The package sends nothing anywhere, unless you give it a model. It then sends the conversation, the options and the field descriptions to that model. `explain()`, `to_dict()` and `log` hold values from the conversation, so treat your logs accordingly.
