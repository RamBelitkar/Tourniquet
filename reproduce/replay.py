"""Repeat Study 3 of the paper from the stored replies of the models. No GPU, about one minute for each model.

    python reproduce/replay.py

The reference answers in data/cases.json.gz are read only by the scorer below, after an action has been released or held.
The agents, the checks and the repair never see them.
"""
import datetime
import gzip
import hashlib
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
from tourniquet_mas import _method as m  # noqa: E402

DAY = datetime.date(2019, 3, 1)  # the day on which all conversations of the dataset take place
HIDDEN = ("gold", "accepted", "part", "stage")
NAMES = {"none": "Team without repair", "generic": "Generic retry", "tourniquet": "Tourniquet"}


def load(name):
    return json.loads(gzip.decompress((HERE / "data" / f"{name}.json.gz").read_bytes()))


def frozen():
    """The files of the final test, unchanged. Only their scorer is used here."""
    g = {}
    for s in ("import datetime,re,json,hashlib,time,os", *((HERE / "frozen" / f).read_text(encoding="utf-8") for f in ("values.py", "engine.py"))):
        exec(compile(s, "frozen", "exec"), g)
    return g


def replay(model, arms=("none", "generic", "tourniquet"), limit=None):
    """Run the package on the stored replies. Returns (episodes, list of differences from the stored outcomes)."""
    data, stored, old = load("cases"), load(model), frozen()
    cases = [dict(c, tools=m.tools_of(c["services"], data["schemas"][c["split"]])) for c in data["cases"]][:limit]
    then = {(e["arm"], e["id"]): e for e in stored["outcomes"]}
    out, diff = [], []

    def ask(role, messages, seed):
        key = hashlib.sha256(json.dumps([role, messages, seed], ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        if key not in stored["replies"]:
            raise KeyError(f"The package asked a question that was not asked in the test: {role}")
        return dict(stored["replies"][key], key=key)

    token = m.TODAY.set(DAY)
    try:
        for c in cases:
            blind = {k: v for k, v in c.items() if k not in HIDDEN}
            for arm in arms:
                e = old["score"](m.episode(blind, arm, ask), c)
                out.append(dict(e, unseen=c["service"] in data["unseen"], part=c["part"]))
                t = then[arm, c["id"]]
                if any(e[k] != t[k] for k in ("held", "final", "correct", "outcome", "tokens")):
                    diff.append((arm, c["id"]))
    finally:
        m.TODAY.reset(token)
    return out, diff


def table(episodes):
    base = {e["id"]: e for e in episodes if e["arm"] == "none"}
    rows = [f"{'':22}{'natural':>16}{'conflict':>16}{'all':>16}{'wrong':>8}{'held':>6}{'tokens':>8}"]
    for arm, name in NAMES.items():
        E = [e for e in episodes if e["arm"] == arm]
        cell = lambda L: f"{sum(e['correct'] for e in L)}/{len(L)} {100 * sum(e['correct'] for e in L) / len(L):.1f}%"
        parts = [cell([e for e in E if e["part"] == p]) for p in ("natural", "conflict")] + [cell(E)]
        wrong = sum(not e["correct"] and not e["held"] for e in E)
        rows.append(f"{name:22}" + "".join(f"{p:>16}" for p in parts) + f"{wrong:>8}{sum(e['held'] for e in E):>6}{sum(e['tokens'] for e in E) / sum(e['tokens'] for e in base.values()):>8.2f}")
    return "\n".join(rows)


if __name__ == "__main__":
    bad = 0
    for model, title in (("qwen", "Qwen2.5-7B-Instruct"), ("mistral", "Mistral-7B-Instruct-v0.3")):
        episodes, diff = replay(model)
        bad += len(diff)
        print(f"\n{title}: {len(episodes)} episodes repeated, {len(diff)} differ from the test on the GPU")
        print(table(episodes))
    print("\nnatural = random conversations, conflict = conversations in which the customer changes something.")
    sys.exit(bool(bad))
