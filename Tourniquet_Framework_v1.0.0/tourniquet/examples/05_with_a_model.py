"""Use a language model for the questions that the evidence leaves open.

Start any server that speaks the chat-completions protocol first, for example:

    ollama serve                      base_url = http://localhost:11434/v1
    vllm serve Qwen/Qwen2.5-7B-Instruct   base_url = http://localhost:8000/v1

    python examples/05_with_a_model.py Qwen/Qwen2.5-7B-Instruct http://localhost:8000/v1

Without arguments the example runs with a stand-in for a model, so that you can see what is asked.
"""
import sys

from tourniquet_mas import Action, Field, FunctionModel, OpenAICompatible, Search, Service, Tourniquet


def stand_in(messages):
    print("  --- question to the model\n  " + messages[-1]["content"].split("QUESTION\n")[-1].replace("\n", "\n  "))
    lines = messages[-1]["content"].splitlines()
    return next(x[0] for x in lines if x[1:].startswith(". Sana Iqbal"))


model = OpenAICompatible(*sys.argv[1:3]) if len(sys.argv) > 2 else FunctionModel(stand_in)
trainer = Service(
    "Gym",
    "Find a personal trainer and book a session",
    fields=[Field("trainer_name", "Name of the personal trainer"), Field("session_date", "Date of the session", kind="date")],
    searches=[Search("FindTrainer", "Search for a trainer", ["trainer_name"])],
    actions=[Action("BookSession", "Book a training session", required=["trainer_name", "session_date"])],
)
conversation = [
    ("user", "I would like a session with a yoga trainer on 2 March."),
    ("assistant", "Sana Iqbal teaches yoga, and Dev Patil teaches boxing. Who should it be?"),
    ("user", "The yoga one of course."),
]
results = {"Gym": [{"trainer_name": "Sana Iqbal"}, {"trainer_name": "Dev Patil"}]}
call = {"trainer_name": "Personal Trainer", "session_date": "2 March"}

print("Without a model:")
print(Tourniquet(trainer).guard_call(conversation, "BookSession", call, results).explain())
print("\nWith a model:")
decision = Tourniquet(trainer, model=model).guard_call(conversation, "BookSession", call, results)
print(decision.explain())

if __name__ == "__main__" and len(sys.argv) < 3:
    assert decision.status == "repaired" and decision.arguments["trainer_name"] == "Sana Iqbal"
