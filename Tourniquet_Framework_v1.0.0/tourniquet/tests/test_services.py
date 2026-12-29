import json
import pathlib
import subprocess
import sys

import pytest

from tourniquet_mas import Action, Field, Service, Tourniquet

ROOT = pathlib.Path(__file__).resolve().parent.parent
TOOL = {"name": "pay", "description": "Send money", "parameters": {"type": "object", "properties": {"to": {"type": "string", "description": "Name of the receiver"}, "amount": {"type": "number", "description": "Amount of money"}, "count": {"type": ["integer", "null"], "description": "Number of payments", "default": 1}, "urgent": {"type": "boolean", "description": "Whether it is urgent"}, "on": {"type": "string", "format": "date", "description": "Date of the payment"}, "speed": {"enum": ["slow", "fast"], "description": "Speed"}}, "required": ["to", "amount"]}}


def test_tool_definitions():
    s = Service.from_tools("Bank", "Pay people", [TOOL, {"type": "function", "function": {**TOOL, "name": "pay_again"}}])
    assert {f.name: f.kind for f in s.fields} == {"to": None, "amount": "number", "count": "number", "urgent": "yes_no", "on": "date", "speed": "list"}
    d = Tourniquet(s).guard_call([("user", "Send 12.5 dollars to Meera Nair")], "pay", {"to": "Meera Nair", "amount": 12.5, "count": 1})
    assert d.status == "accepted" and d.arguments == {"to": "Meera Nair", "amount": 12.5, "count": 1}


def test_mistakes_in_a_description_are_reported():
    f = [Field("a", "A")]
    for bad in (lambda: Field("a", "A", kind="colour"), lambda: Field("a", "A", kind="list"), lambda: Service("X", "x", f, [Action("Do", "do", ["b"])]), lambda: Service("X.Y", "x", f), lambda: Service("X", "x", f * 2), lambda: Tourniquet(Service("X", "x", f)), lambda: Tourniquet(Service("X", "x", f, [Action("Do", "do", ["a"])])).guard_call([], "Do", {"a": "1"})):
        with pytest.raises(ValueError):
            bad()
    with pytest.raises(ValueError):
        Service.from_tools("X", "x", [{"name": "t", "parameters": {"properties": {"a": {"type": "object"}}}}])


@pytest.mark.parametrize("path", sorted((ROOT / "examples").glob("0*.py")), ids=lambda p: p.stem)
def test_examples_run(path):
    r = subprocess.run([sys.executable, str(path)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_command_line():
    run = lambda *a, **k: subprocess.run([sys.executable, "-m", "tourniquet_mas", *a], capture_output=True, text=True, **k)
    case = (ROOT / "examples" / "case.json").read_text()
    assert run("demo").returncode == 0
    assert json.loads(run("check", "-", "--json", input=case).stdout)["status"] == "repaired"
    bad = json.dumps({**json.loads(case), "conversation": [{"role": "user", "content": "hello"}]})
    assert run("check", "-", input=bad).returncode == 3
