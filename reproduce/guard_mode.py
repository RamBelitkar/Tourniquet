"""What `Tourniquet.guard_call` does for an agent that you already have, without any model for the repair.

    python reproduce/guard_mode.py

The calls are the ones that the team without repair wanted to send in Study 3. This was measured after the study was finished,
with the method unchanged. It is an extra look at old conversations and not a new test.
"""
from replay import DAY, frozen, load
from tourniquet_mas import Done, Service, Tourniquet


def measure(model, strict):
    data, stored, old = load("cases"), load(model), frozen()
    then = {e["id"]: e for e in stored["outcomes"] if e["arm"] == "none"}
    n = dict(before=0, correct=0, held=0, wrong=0, repaired=0, broken=0, held_right=0)
    guards = {}
    for c in data["cases"]:
        key = (c["split"], tuple(c["services"]))
        if key not in guards:
            guards[key] = Tourniquet([Service.from_sgd(data["schemas"][c["split"]][s]) for s in c["services"]], strict=strict)
        guard, e = guards[key], then[c["id"]]
        call = e["final"] if isinstance(e["final"], dict) else {}
        args = call.get("arguments")
        results = {}
        for s, r in c["records"]:
            results.setdefault(s, []).append(r)
        d = guard.guard_call(c["dialog"], str(call.get("name")), args if isinstance(args, dict) else {}, results, [Done(x["name"], x["arguments"], x.get("at", 0)) for x in c["done"]], DAY, c["last_service"])
        full = dict(c, tools=guard.actions)
        ep = dict(e, held=not d.ok, final=dict(name=d.action, arguments=d.arguments) if d.ok else None, note=None, first_note=None, calls=[])
        right, was = bool(old["score"](ep, full)["correct"]), bool(e["correct"])
        n["before"] += was
        n["correct"] += right
        n["held"] += not d.ok
        n["wrong"] += d.ok and not right
        n["repaired"] += right and not was
        n["broken"] += was and d.ok and not right
        n["held_right"] += was and not d.ok
    return n, len(data["cases"])


if __name__ == "__main__":
    for model, title in (("qwen", "Qwen2.5-7B-Instruct"), ("mistral", "Mistral-7B-Instruct-v0.3")):
        for strict in (True, False):
            n, total = measure(model, strict)
            pct = lambda k: f"{n[k]}/{total} ({100 * n[k] / total:.1f}%)"
            print(f"{title}, strict={strict}\n  right before            {pct('before')}\n  right after the guard   {pct('correct')}\n  held for a person       {pct('held')}, {n['held_right']} of them were right\n  sent although wrong     {pct('wrong')}, before {total - n['before']}\n  wrong calls repaired    {n['repaired']}\n  right calls made wrong  {n['broken']}\n")
