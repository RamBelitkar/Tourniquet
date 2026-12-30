# Tourniquet

**Check what an AI agent wants to do. Repair it if the evidence allows it. Stop it if not.**

An agent that books, pays or cancels can send one wrong value: the old date, the wrong name, an amount that nobody said. Tourniquet stands between the agent and the tool. It compares the call with the conversation and the search results, repairs only the wrong field, checks again, and holds the action for a person if the evidence is not clear.

- **No training.** You describe your service, and the checks are built from that description.
- **No model needed.** Fixed rules find and repair most errors. A model is optional and answers one short multiple-choice question when a choice is left.
- **No dependencies.** Plain Python 3.10 or newer.

## Install

```bash
pip install tourniquet-mas
tourniquet-mas demo
```

Or clone the repository and run `pip install .` in its folder.

> The package is called `tourniquet-mas`. The `tourniquet` on PyPI is another project.

## Quick start

```python
import datetime

from tourniquet_mas import Action, Field, Search, Service, Tourniquet

hotel = Service(
    "Hotel", "Find and book hotel rooms",
    fields=[
        Field("city", "City of the hotel"),
        Field("hotel_name", "Name of the hotel"),
        Field("check_in", "Check-in date of the stay", kind="date"),
        Field("nights", "Number of nights to stay", kind="number"),
    ],
    searches=[Search("FindHotel", "Search for a hotel", ["city", "hotel_name"])],
    actions=[Action("BookRoom", "Reserve rooms in a hotel", required=["city", "hotel_name", "check_in", "nights"])],
)

decision = Tourniquet(hotel).guard_call(
    conversation=[
        {"role": "user", "content": "The Grand Plaza in London, from March 3rd for two nights."},
        {"role": "assistant", "content": "Shall I book it?"},
        {"role": "user", "content": "Wait, my flight has changed. Make it March 5th, and three nights."},
    ],
    action="BookRoom",
    arguments={"city": "London", "hotel_name": "The Grand Plaza", "check_in": "2027-03-03", "nights": 2},  # what your agent wants to send
    results={"Hotel": [{"city": "London", "hotel_name": "The Grand Plaza"}]},                              # what your searches returned
    today=datetime.date(2027, 2, 20),                                                                      # leave it out for a live conversation
)
print(decision.explain())
```

```text
REPAIRED: Hotel.BookRoom
  found    check_in: The latest value said for check_in is "2027-03-05", not "2027-03-03".
  found    nights: The latest value said for nights is "3", not "2".
  changed  check_in: '2027-03-03' -> '2027-03-05'
  changed  nights: '2' -> '3'
  send     {"city": "London", "hotel_name": "The Grand Plaza", "check_in": "2027-03-05", "nights": "3"}
```

Then act on the answer:

```python
if decision.ok:                    # "accepted" or "repaired"
    book_room(**decision.arguments)
else:                              # "held"
    ask_a_person(decision.question(), decision.explain())
```

## Use cases

| Example | What goes wrong | What Tourniquet does |
|---|---|---|
| [Hotel](https://github.com/RamBelitkar/Tourniquet/blob/main/examples/01_hotel_change_of_mind.py) | The customer changed the date, the agent sends the old one | repairs the date and the nights |
| [Clinic](https://github.com/RamBelitkar/Tourniquet/blob/main/examples/02_clinic_appointment.py) | The time was changed; in another call the agent invented a doctor | repairs the time; holds the invented doctor |
| [Payment](https://github.com/RamBelitkar/Tourniquet/blob/main/examples/03_payment_with_tool_schema.py) | 500 was corrected to 50; a receiver was never named | sends 50; stops the second payment |
| [Two agents](https://github.com/RamBelitkar/Tourniquet/blob/main/examples/04_two_agents_handoff.py) | A detail was lost between the first and the second agent | restores it from the note |
| [With a model](https://github.com/RamBelitkar/Tourniquet/blob/main/examples/05_with_a_model.py) | "The yoga one": the rules cannot know who that is | asks a model one multiple-choice question |
| [Tool-calling loop](https://github.com/RamBelitkar/Tourniquet/blob/main/examples/06_tool_calling_loop.py) | Shows where the guard goes in your own agent | |

All examples run without a model and without a network.

### You already have tool definitions

```python
service = Service.from_tools("Wallet", "Send money to friends", TOOLS)   # function-calling format
guard = Tourniquet(service)
safe_payment = guard.protect("send_payment", send_payment)               # raises Held instead of doing harm
safe_payment(conversation, receiver="Meera Nair", amount=500)
```

### Add a model

```python
from tourniquet_mas import HuggingFace, OpenAICompatible

guard = Tourniquet(hotel, model=OpenAICompatible("Qwen/Qwen2.5-7B-Instruct", "http://localhost:8000/v1"))  # vLLM, Ollama, LM Studio ...
guard = Tourniquet(hotel, model=HuggingFace.load("Qwen/Qwen2.5-7B-Instruct"))                              # local, pip install "tourniquet-mas[huggingface]"
```

`FunctionModel(my_function)` connects anything else. With a model you can also let the whole team of the paper prepare the action: `guard.run_team(conversation, results)`.

More in [docs/guide.md](https://github.com/RamBelitkar/Tourniquet/blob/main/docs/guide.md).

## How it works

![The framework around a team of agents](https://raw.githubusercontent.com/RamBelitkar/Tourniquet/main/docs/how_it_works.png)

1. **Locate.** Every alarm names one field. All other fields are locked.
2. **Take.** The value comes from the search results, then from the conversation, then from the usual value in the service description.
3. **Ask.** Only if a choice is left, a model answers a multiple-choice question. It is asked in two orders, and an unsure answer does not count.
4. **Check again.** The same rules read the repaired action. If they still object after two rounds, a person decides.

## Results

510 conversations about 17 services of the public Schema-Guided Dialogue dataset. None of these conversations was used to build the method. The numbers are correct final actions.

| Model of the team | Without repair | Generic retry | **Tourniquet** | Tokens against no repair |
|---|---|---|---|---|
| Qwen2.5-7B-Instruct | 368 (72.2%) | 377 (73.9%) | **448 (87.8%)** | ×0.88 (retry ×1.50) |
| Mistral-7B-Instruct-v0.3 | 304 (59.6%) | 302 (59.2%) | **447 (87.6%)** | ×0.84 (retry ×1.82) |

These are 306 randomly drawn conversations and 204 in which the customer changes something. On the 306 alone: 71.2% → 88.6% and 59.5% → 87.6%.

You can repeat this table on a laptop in one minute, without a GPU, from the stored replies of the models:

```bash
python reproduce/replay.py
```

**`guard_call` without any model** on the calls that the unprotected teams wanted to send (`python reproduce/guard_mode.py`). This was measured after the study, on the same conversations, and the wording layer was adjusted with them in view, so it is not a new test:

| Calls of | Right before | Right after | Held for a person | Still sent although wrong |
|---|---|---|---|---|
| Qwen2.5-7B-Instruct | 72.2% | **85.7%** | 3.1% | 11.2% (before 27.8%) |
| Mistral-7B-Instruct-v0.3 | 59.6% | **80.4%** | 8.2% | 11.4% (before 40.4%) |

## Limits

Please read this before you use it for anything that matters.

- **It is not a guarantee.** About one action in eight was still wrong after the repair in the tests above. "Accepted" means that no rule objected, not that the action is right.
- **It can break a right call.** This happened to 7 of 368 and 10 of 304 right calls in guard mode. For payments and other actions that cannot be undone, show `decision.question()` to the customer after a repair.
- **Tested with two models of 7 billion parameters, in English, on booking-style services.** Conversations of the dataset are partly scripted. Other languages, larger models and long free conversations were not tested.
- **On services that appear only in the test part of the dataset, the gain over a simple retry was proven for Mistral, not for Qwen.**
- **Known blind spots.** Two fields of the same free kind that are swapped (Pune → Goa sent as Goa → Pune), a category that is a matter of words ("late" sent as "damaged"), and relative wording such as "three days after that" or "New Year's Day". The last kind is held, the first two are not noticed.
- **It checks values, not permissions.** Keep your own access control, spending limits and logs.

## What is in this repository

| Folder | Content |
|---|---|
| `src/tourniquet_mas` | the package. `_method.py` is the method of the paper, unchanged; `reading.py` adds everyday wording such as "2.5k" or "05/01/2027" |
| `examples` | the use cases above |
| `reproduce` | stored conversations and model replies to repeat the results of the paper |
| `tests` | `pip install ".[test]" && pytest` |

## Citation

The paper is in preparation. Until then, please cite the software, see [CITATION.cff](https://github.com/RamBelitkar/Tourniquet/blob/main/CITATION.cff).

## Licence

Code: [MIT](https://github.com/RamBelitkar/Tourniquet/blob/main/LICENSE). The conversations in `reproduce/data` come from the Schema-Guided Dialogue dataset and stay under [CC BY-SA 4.0](https://github.com/RamBelitkar/Tourniquet/blob/main/reproduce/data/LICENSE.md).
