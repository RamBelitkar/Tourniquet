"""Describe a service once. The checks, the repair and the questions are built from this description."""
from __future__ import annotations

from dataclasses import dataclass, field as _field
from typing import Any, Iterable, Mapping, Sequence

KINDS = ("text", "date", "time", "number", "list", "yes_no")


@dataclass
class Field:
    """One field of an action.

    kind: "text", "date", "time", "number", "list" or "yes_no". Left out, it is read from `choices`, the name and the description.
    choices: the allowed values of a "list" field.
    """

    name: str
    description: str
    kind: str | None = None
    choices: Sequence[Any] = ()
    json_type: str | None = None  # "integer", "number" or "boolean": the type in which the value is handed back

    def __post_init__(self):
        self.choices = [str(x) for x in self.choices]
        if self.kind is None and self.choices:
            self.kind = "yes_no" if {x.lower() for x in self.choices} == {"true", "false"} else "list"
        if self.kind is not None and self.kind not in KINDS:
            raise ValueError(f'Field "{self.name}": kind must be one of {", ".join(KINDS)}, not "{self.kind}"')
        if self.kind == "list" and not self.choices:
            raise ValueError(f'Field "{self.name}": a list field needs choices')

    def _slot(self) -> dict:
        values = ["True", "False"] if self.kind == "yes_no" else list(self.choices)
        slot = dict(name=self.name, description=self.description, is_categorical=self.kind in ("list", "yes_no"), possible_values=values)
        return dict(slot, kind=self.kind) if self.kind else slot


@dataclass
class Action:
    """Something the agents can really do: book, pay, send, cancel.

    required: names of the fields that every call needs.
    optional: names of the other fields, or {name: usual value}.
    """

    name: str
    description: str
    required: Sequence[str] = ()
    optional: Mapping[str, Any] | Sequence[str] = ()

    def _intent(self) -> dict:
        optional = dict(self.optional) if isinstance(self.optional, Mapping) else {k: None for k in self.optional}
        return dict(name=self.name, description=self.description, is_transactional=True, required_slots=list(self.required), optional_slots={k: "dontcare" if v is None else str(v) for k, v in optional.items()}, result_slots=[])


@dataclass
class Search:
    """A lookup without side effects. It tells the framework which fields its records hold."""

    name: str
    description: str
    fields: Sequence[str] = ()

    def _intent(self) -> dict:
        return dict(name=self.name, description=self.description, is_transactional=False, required_slots=[], optional_slots={}, result_slots=list(self.fields))


@dataclass
class Service:
    """A service: its fields, its actions and its searches. A service that can only be searched is fine too: its records serve as evidence."""

    name: str
    description: str
    fields: Sequence[Field]
    actions: Sequence[Action] = _field(default_factory=list)
    searches: Sequence[Search] = _field(default_factory=list)
    _raw: dict | None = _field(default=None, repr=False)

    def __post_init__(self):
        if "." in self.name:
            raise ValueError(f'Service name "{self.name}": a dot is not allowed')
        known = [f.name for f in self.fields]
        if len(known) != len(set(known)):
            raise ValueError(f'Service "{self.name}": a field is described twice')
        for a in self.actions:
            missing = [k for k in [*a.required, *a.optional] if k not in known]
            if missing:
                raise ValueError(f'Action "{a.name}": no description for {", ".join(missing)}')
        for s in self.searches:
            missing = [k for k in s.fields if k not in known]
            if missing:
                raise ValueError(f'Search "{s.name}": no description for {", ".join(missing)}')

    def schema(self) -> dict:
        """The description in the layout of the Schema-Guided Dialogue dataset, which the method reads."""
        if self._raw is not None:
            return self._raw
        return dict(service_name=self.name, description=self.description, slots=[f._slot() for f in self.fields], intents=[x._intent() for x in [*self.searches, *self.actions]])

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "Service":
        """Read a description from plain data, such as a JSON file. Also takes the layout of `from_sgd`."""
        if "service_name" in raw:
            return cls.from_sgd(raw)
        return cls(raw["name"], raw["description"], [Field(**f) for f in raw["fields"]], [Action(**a) for a in raw.get("actions", [])], [Search(**x) for x in raw.get("searches", [])])

    @classmethod
    def from_sgd(cls, raw: Mapping[str, Any]) -> "Service":
        """Read one entry of a `schema.json` of the Schema-Guided Dialogue dataset."""
        fields = [Field(s["name"], s["description"], None, s["possible_values"] if s["is_categorical"] else ()) for s in raw["slots"]]
        actions = [Action(i["name"], i["description"], i["required_slots"], {k: v for k, v in i["optional_slots"].items()}) for i in raw["intents"] if i["is_transactional"]]
        searches = [Search(i["name"], i["description"], i.get("result_slots", [])) for i in raw["intents"] if not i["is_transactional"]]
        return cls(raw["service_name"], raw["description"], fields, actions, searches, dict(raw))

    @classmethod
    def from_tools(cls, name: str, description: str, tools: Iterable[Mapping[str, Any]], searches: Sequence[Search] = ()) -> "Service":
        """Build a service from tool definitions in the function-calling format that most model APIs use.

        Give only the tools that change something (book, pay, send). An `enum` becomes a list field, a `boolean` a yes/no field,
        `integer` and `number` a number, and `format: date` or `format: time` a date or a time.
        """
        fields, actions = {}, []
        for t in tools:
            t = t.get("function", t)
            params = t.get("parameters") or t.get("input_schema") or {}
            need, optional = list(params.get("required", [])), {}
            for k, p in params.get("properties", {}).items():
                kind_, type_ = None, p.get("type")
                type_ = next((x for x in type_ if x != "null"), None) if isinstance(type_, list) else type_
                if type_ in ("object", "array"):
                    raise ValueError(f'{t["name"]}.{k}: fields of type {type_} are not supported')
                if p.get("enum"):
                    kind_ = "list"
                elif type_ == "boolean":
                    kind_ = "yes_no"
                elif type_ in ("integer", "number"):
                    kind_ = "number"
                elif p.get("format") in ("date", "time"):
                    kind_ = p["format"]
                f = Field(k, p.get("description", k.replace("_", " ")), kind_, p.get("enum", ()), type_ if type_ in ("integer", "number", "boolean") else None)
                if k in fields and (fields[k].kind, fields[k].choices) != (f.kind, f.choices):
                    raise ValueError(f'Field "{k}" has two different types. Put the tools into two services.')
                fields.setdefault(k, f)
                if k not in need:
                    optional[k] = p.get("default")
            actions.append(Action(t["name"], t.get("description", t["name"]), need, optional))
        for s in searches:
            for k in s.fields:
                fields.setdefault(k, Field(k, k.replace("_", " ")))
        return cls(name, description, list(fields.values()), actions, list(searches))
