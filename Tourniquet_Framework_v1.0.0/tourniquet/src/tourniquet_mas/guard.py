"""The public interface: check an action, repair it, or hold it for a person."""
from __future__ import annotations

import datetime
import functools
import hashlib
import json
from dataclasses import asdict, dataclass, field
from typing import Any, Callable, Iterable, Mapping, Sequence

from . import _method as m
from . import reading
from .services import Service

CUSTOMER = {"user", "customer", "human", "client"}
SKIP = {"system", "developer", "tool", "function"}


@dataclass
class Alarm:
    """One failed check. `hard` alarms block an action, the others are warnings on an action that nobody has touched."""

    code: str
    field: str
    message: str
    hard: bool


@dataclass
class Done:
    """An action that was already carried out in this conversation. `after`: the number of messages at that time."""

    action: str
    arguments: Mapping[str, Any]
    after: int = 0


@dataclass
class Decision:
    """What should happen with the action.

    status     "accepted" (nothing changed), "repaired" or "held"
    action     the name of the action, None if held
    arguments  the values to send, None if held
    changes    {field: (before, after)}
    alarms     what the checks found in the first version
    open       what is still wrong if the action is held, else warnings
    model_calls, log   what happened on the way
    """

    status: str
    action: str | None
    arguments: dict | None
    changes: dict = field(default_factory=dict)
    alarms: list = field(default_factory=list)
    open: list = field(default_factory=list)
    model_calls: int = 0
    log: list = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.status != "held"

    def explain(self) -> str:
        """A short account for a log or for the person who decides."""
        L = [{"accepted": "ACCEPTED", "repaired": "REPAIRED", "held": "HELD for a person"}[self.status] + (f": {self.action}" if self.action else "")]
        L += [f"  found    {a.field}: {a.message}" for a in self.alarms]
        L += [f"  changed  {k}: {a!r} -> {b!r}" for k, (a, b) in self.changes.items()]
        L += [f"  {'open   ' if self.status == 'held' else 'warning'}  {a.field}: {a.message}" for a in self.open if self.status == "held" or a not in self.alarms or not self.changes]
        if self.ok:
            L.append(f"  send     {json.dumps(self.arguments, ensure_ascii=False)}")
        return "\n".join(L)

    def question(self) -> str:
        """One sentence to confirm the action with the customer. Worth asking after a repair that moves money."""
        if self.ok:
            return "Just to confirm: " + ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in self.arguments.items()) + ". Is that right?"
        return "Could you tell me again: " + ", ".join(dict.fromkeys(a.field.replace("_", " ") for a in self.open)) + "?"

    def to_dict(self) -> dict:
        return asdict(self)


class Held(Exception):
    """A protected function was not carried out. `.decision` says why."""

    def __init__(self, decision: Decision):
        super().__init__(decision.explain())
        self.decision = decision


def _talk(conversation: Iterable) -> tuple[list, list]:
    """The messages of the two speakers, and for every input position the number of messages kept before it."""
    out, kept = [], []
    for x in conversation:
        kept.append(len(out))
        who, text = (x.get("role"), x.get("content")) if isinstance(x, Mapping) else x
        if isinstance(text, list):  # content in parts
            text = " ".join(str(p.get("text", "")) for p in text if isinstance(p, Mapping))
        if str(who).lower() in SKIP or not text:
            continue
        out.append(["customer" if str(who).lower() in CUSTOMER else "assistant", reading.amounts(str(text))])
    return out, [*kept, len(out)]


class Tourniquet:
    """A repair layer between your agents and your tools.

        guard = Tourniquet([hotel])
        decision = guard.guard_call(conversation, "Hotel.BookRoom", {...}, results={"Hotel": [...]})

    services      one or more `Service` descriptions
    model         optional, see `tourniquet_mas.models`. It is asked only if the evidence leaves a choice
    strict        True: an action with an alarm that could not be cleared is held. False: the rule of the paper, which releases an
                  unchanged action if only soft alarms are left, and reports them as warnings
    prefer_future "3 January" said in December means next January. Set it to False if your fields hold past dates
    """

    def __init__(self, services: Service | Sequence[Service], model: Any = None, strict: bool = True, prefer_future: bool = True):
        self.services = [services] if isinstance(services, Service) else list(services)
        if len({s.name for s in self.services}) != len(self.services):
            raise ValueError("Two services have the same name")
        self.model, self.strict, self.prefer_future = model, strict, prefer_future
        self._schemas = {s.name: s.schema() for s in self.services}
        self.actions = m.tools_of(list(self._schemas), self._schemas)
        if not self.actions:
            raise ValueError("No service describes an action")
        self._types = {f"{s.name}.{a.name}": {f.name: f.json_type for f in s.fields if f.json_type} for s in self.services for a in s.actions}

    # ---------- Input ----------
    def _case(self, conversation, results, done, last_service):
        talk, kept = _talk(conversation)
        if not talk:
            raise ValueError("The conversation is empty")
        records = []
        for name, rows in (results or {}).items():
            if name not in self._schemas:
                raise ValueError(f'Results for an unknown service: "{name}"')
            records += [[name, {k: str(v) for k, v in r.items() if v is not None}] for r in rows]
        old = [d if isinstance(d, Done) else Done(**d) for d in done]
        old = [dict(name=self._name(d.action), arguments={k: str(v) for k, v in d.arguments.items()}, at=kept[min(max(0, d.after), len(kept) - 1)]) for d in old]
        return dict(id="case", point="case", task="case", split="", domain="", service="", tools=self.actions, dialog=talk, records=records, done=old, last_service=last_service or (old[-1]["name"].split(".")[0] if old else None))

    def _name(self, action):
        return m.tidy_name(action, self.actions)

    def _values(self, name, arguments):
        """Your value types become the text form of the method. A value that cannot be read stays as it is, so that the checks see it."""
        out = {}
        for k, v in arguments.items():
            if isinstance(v, (datetime.date, datetime.time)):
                v = v.date().isoformat() if isinstance(v, datetime.datetime) else v.isoformat() if isinstance(v, datetime.date) else f"{v:%H:%M}"
            if v is not None:
                out[k] = v if isinstance(v, (dict, list)) else str(v)
        return out

    def _read(self, c, action, *proposals):
        """Prepare everyday wording for the method, see `reading.py`."""
        tool = self.actions.get(self._name(action))
        if tool:
            c["dialog"] = reading.prepare(c["dialog"], tool, [p for p in proposals if p], m.TODAY.get())
        return c

    def _within(self, today, fn: Callable):
        a, b = m.TODAY.set(today), m.ROLL.set(self.prefer_future)
        try:
            return fn()
        finally:
            m.TODAY.reset(a)
            m.ROLL.reset(b)

    @staticmethod
    def _alarms(flags):
        return [Alarm(f["code"], f["field"], f["msg"], f["code"] in m.HARD) for f in flags]

    # ---------- Check only ----------
    def check(self, conversation, action: str, arguments: Mapping[str, Any], results: Mapping[str, Sequence[Mapping]] | None = None, done: Sequence = (), today: datetime.date | None = None, last_service: str | None = None) -> list[Alarm]:
        """The alarms for one action. Fixed rules, no model. An empty list means that nothing was found, not that the action is right."""
        def go():
            values = self._values(action, arguments)
            c = self._read(self._case(conversation, results, done, last_service), action, values)
            call = m.read_call(json.dumps(dict(name=action, arguments=values)), c)
            return self._alarms(m.call_contracts(c, call, None))
        return self._within(today, go)

    # ---------- Guard one call of your own agent ----------
    def guard_call(self, conversation, action: str, arguments: Mapping[str, Any], results: Mapping[str, Sequence[Mapping]] | None = None, done: Sequence = (), today: datetime.date | None = None, last_service: str | None = None, note: Mapping[str, Any] | None = None) -> Decision:
        """Check an action before it is carried out, and repair it if needed.

        conversation  chat messages ({"role", "content"}) or pairs (speaker, text), oldest first
        action        "Service.Action", or only "Action" if one service has it
        arguments     what the agent wants to send
        results       {service name: [records that the searches of this conversation returned]}
        done          actions of this conversation that were already carried out (`Done`)
        today         the date of the conversation. Default: today
        note          the handoff note of an earlier agent, {field: value}, if there is one. The two are then compared
        """
        values = self._values(action, arguments)
        said = values if note is None else self._values(action, note)
        return self._run(conversation, results, done, today, last_service, (action, said), (action, values))

    # ---------- The whole team of the paper ----------
    def run_team(self, conversation, results: Mapping[str, Sequence[Mapping]] | None = None, done: Sequence = (), today: datetime.date | None = None, last_service: str | None = None) -> Decision:
        """Let a Reader, a Planner and an Operator prepare the action themselves, with the repair layer between them. Needs a model."""
        if self.model is None:
            raise ValueError("run_team needs a model, see tourniquet_mas.models")
        return self._run(conversation, results, done, today, last_service, None, None)

    def _run(self, conversation, results, done, today, last_service, first, plan):
        seen = dict(Reader=0, model=0)
        given = [x[1] for x in (first, plan) if x]
        first = json.dumps(dict(request=first[0], values=first[1]), ensure_ascii=False) if first else None
        action, plan = (plan[0], json.dumps(dict(name=plan[0], arguments=plan[1]), ensure_ascii=False)) if plan else (None, None)

        def ask(role, messages, seed):
            """The three agents of the method. Answers that your own agents already gave are not asked again."""
            r = dict(key="", raw="", tokens=0, input_tokens=0, output_tokens=0, seconds=0.0)
            if role == "Reader":
                seen["Reader"] += 1
                if first is not None and seen["Reader"] == 1:
                    return dict(r, raw=first)
            if role == "Planner" and plan is not None:
                return dict(r, raw=plan)
            if role == "Operator" and plan is not None:
                return dict(r, raw=messages[1]["content"].split("APPROVED PLAN\n", 1)[1])
            seen["model"] += 1
            if role.startswith("Choice:"):
                p = [float(x) for x in self.model.choose(messages, int(role.split(":")[1]))]
                return dict(r, probs=p, raw=m.LETTERS[max(range(len(p)), key=p.__getitem__)])
            return dict(r, raw=self.model.generate(messages, int(hashlib.sha256(seed.encode()).hexdigest()[:8], 16) % 2**31))

        def go():
            c = self._case(conversation, results, done, last_service)
            if action:
                self._read(c, action, *given)
            ep = m.episode(c, "rule" if self.model is None else "tourniquet", ask)
            before = self._before(c, ep, plan)
            return self._decision(c, ep, before, seen["model"])

        return self._within(today, go)

    def _before(self, c, ep, plan):
        if plan is not None:
            return m.read_call(plan, c)
        note = ep["first_note"]
        return dict(name=note["request"], arguments=note["values"]) if m.valid_shape(note) else None

    def _decision(self, c, ep, before, model_calls):
        checks = [x for x in ep["log"] if x["event"] == "check"]
        found = next((x["flags"] for x in checks if x["flags"]), [])
        final = ep["final"]
        if ep["held"] or final is None or m.service_accepts(c, final):
            note = ep["note"]
            left = m.note_contracts(c, note) if m.valid_shape(note) else []
            return Decision("held", None, None, {}, self._alarms(found), self._alarms(left or found), model_calls, ep["log"])
        name, tool = final["name"], c["tools"][final["name"]]
        args = {k: reading.plain(final["arguments"][k]) for k in tool["slots"] if not m.empty(final["arguments"].get(k))}
        old = before["arguments"] if before and isinstance(before.get("arguments"), dict) else {}
        old_name = self._name(before["name"]) if before else None
        def stored(k, v):
            """A field in another spelling is no change."""
            return None if v is None or m.empty(v) else m.canon(tool["slots"][k], v) or v
        changes = {"action": (old_name, name)} if old_name != name else {}
        usual = lambda k: str(tool["optional"].get(k, "")).lower()
        for k in tool["slots"]:
            a, b = stored(k, old.get(k)), stored(k, args.get(k))
            if (a is None) != (b is None) and str(a if b is None else b).lower() == usual(k):
                continue
            if (a is None) != (b is None) or a is not None and str(a) != str(b):
                changes[k] = (old.get(k), args.get(k))
        left = m.call_contracts(c, dict(name=name, arguments=args), None)
        if left and self.strict:
            return Decision("held", None, None, {}, self._alarms(found or left), self._alarms(left), model_calls, ep["log"])
        if self.strict and before and old_name == name:
            doubts = [Alarm("newest_unused", k, why, True) for k, why in reading.unheard(c, tool, args)] + [Alarm("unclear_change", k, why, True) for k, (a, b) in changes.items() if k != "action" for why in [reading.doubt(c, tool, k, a, b, args)] if why]
            if doubts:
                return Decision("held", None, None, {}, self._alarms(found) or doubts, doubts, model_calls, ep["log"])
        return Decision("repaired" if changes else "accepted", name, self._typed(name, args), changes, self._alarms(found), self._alarms(left), model_calls, ep["log"])

    def _typed(self, name, args):
        """Hand numbers and yes/no values back in the type that your tool definition asks for."""
        out = {}
        for k, v in args.items():
            t = self._types.get(name, {}).get(k)
            if t in ("integer", "number"):
                v = float(v) if "." in str(v) else int(v)
            elif t == "boolean":
                v = str(v) == "True"
            out[k] = v
        return out

    # ---------- Protect a function ----------
    def protect(self, action: str, fn: Callable) -> Callable:
        """Wrap a function that changes something. The wrapped one takes `conversation` first and raises `Held` instead of doing harm.

            book = guard.protect("Hotel.BookRoom", api.book_room)
            book(conversation, results=..., hotel_name="...", ...)
        """
        name = self._name(action)
        if name not in self.actions:
            raise ValueError(f'"{action}" is not an action of the described services')
        clash = {"results", "done", "today", "conversation"} & set(self.actions[name]["slots"])
        if clash:
            raise ValueError(f"Rename the field {', '.join(sorted(clash))}, or use guard_call")

        @functools.wraps(fn)
        def safe(conversation, *, results=None, done=(), today=None, **arguments):
            d = self.guard_call(conversation, name, arguments, results, done, today)
            if not d.ok or d.action != name:  # another action needs another function: that is a decision for the caller
                raise Held(d)
            return fn(**d.arguments)

        return safe
