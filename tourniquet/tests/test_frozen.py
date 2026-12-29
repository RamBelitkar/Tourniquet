"""The package must stay the method of the paper. `reproduce/replay.py` repeats all 510 conversations, this file the first 60."""
import ast
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "reproduce"))
import replay  # noqa: E402


def functions(text):
    out = {}
    for n in ast.parse(text).body:
        if isinstance(n, ast.FunctionDef):
            out.setdefault(n.name, ast.dump(n))  # the first definition is the tested one
    return out


def test_every_function_is_the_tested_one():
    old = functions("\n".join((ROOT / "reproduce" / "frozen" / f).read_text(encoding="utf-8") for f in ("values.py", "engine.py")))
    new = functions((ROOT / "src" / "tourniquet_mas" / "_method.py").read_text(encoding="utf-8"))
    scoring = {"value_right", "note_errors", "score", "method_hash"}
    assert [k for k in old if k not in scoring and old[k] != new.get(k)] == []
    assert not {"score", "value_right"} & set(new)


@pytest.mark.parametrize("model", ["qwen", "mistral"])
def test_replay_gives_the_stored_outcomes(model):
    episodes, diff = replay.replay(model, limit=60)
    assert len(episodes) == 180 and diff == []
