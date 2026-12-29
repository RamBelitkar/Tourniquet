import json
import math
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from tourniquet_mas import FunctionModel, OpenAICompatible
from tourniquet_mas.models import letter_vote

ASK = [{"role": "user", "content": "Which one?"}]


@pytest.mark.parametrize("text,want", [("B", 1), (" b", None), ("B.", 1), ("(C) because", 2), ("The answer is B", 1), ("Answer: C", 2), ("I'm not sure", None), ("D", None), ("", None)])
def test_letter_vote(text, want):
    p = letter_vote(text, 3)
    assert p == [0.9 if i == want else 0.0 for i in range(3)]


def test_function_model():
    assert FunctionModel(lambda m: "B").choose(ASK, 2) == [0.0, 0.9]
    assert FunctionModel(lambda m: "", lambda m, n: [0.2, 0.8]).choose(ASK, 2) == [0.2, 0.8]


@pytest.fixture
def server():
    seen, mode = [], {}

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append((self.path, self.headers.get("Authorization"), body))
            if mode.get("refuse") and "logprobs" in body:
                self.send_response(400)
                self.end_headers()
                return
            c = {"message": {"content": "A"}}
            if "logprobs" in body and not mode.get("silent"):
                c["logprobs"] = {"content": [{"token": "A", "top_logprobs": [{"token": "A", "logprob": math.log(0.6)}, {"token": " B", "logprob": math.log(0.2)}, {"token": "Z", "logprob": math.log(0.1)}]}]}
            data = json.dumps({"choices": [c]}).encode()
            self.send_response(200)
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *a):
            pass

    s = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_port}/v1", seen, mode
    s.shutdown()


def test_chat_completions(server, monkeypatch):
    url, seen, mode = server
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    monkeypatch.setenv("MY_KEY", "k1")
    m = OpenAICompatible("m", url, key_env="MY_KEY")
    assert m.generate(ASK) == "A" and seen[-1][:2] == ("/v1/chat/completions", "Bearer k1")
    assert m.choose(ASK, 2) == pytest.approx([0.75, 0.25])
    mode["silent"] = True
    assert m.choose(ASK, 2) == [0.9, 0.0]
    mode["refuse"] = True
    assert m.choose(ASK, 2) == [0.9, 0.0] and m.choose(ASK, 2) == [0.9, 0.0]
    assert "logprobs" not in seen[-1][2]


def test_hugging_face():
    torch = pytest.importorskip("torch")
    tr = pytest.importorskip("transformers")
    from tokenizers import Tokenizer, models, pre_tokenizers

    from tourniquet_mas import HuggingFace

    words = ["<unk>", "<s>", "</s>", *"ABCDEFGHIJKLMNOPQRSTUVWXYZ", "Which", "one", "?"]
    t = Tokenizer(models.WordLevel({w: i for i, w in enumerate(words)}, unk_token="<unk>"))
    t.pre_tokenizer = pre_tokenizers.Whitespace()
    tok = tr.PreTrainedTokenizerFast(tokenizer_object=t, unk_token="<unk>", bos_token="<s>", eos_token="</s>")
    tok.chat_template = "{% for m in messages %}{{ m['content'] }} {% endfor %}"
    torch.manual_seed(0)
    net = tr.LlamaForCausalLM(tr.LlamaConfig(vocab_size=len(words), hidden_size=16, intermediate_size=16, num_hidden_layers=1, num_attention_heads=2, bos_token_id=1, eos_token_id=2)).eval()
    m = HuggingFace(net, tok, max_new_tokens=3)
    p = m.choose(ASK, 4)
    assert len(p) == 4 and sum(p) == pytest.approx(1, abs=1e-5) and m.choose(ASK, 4) == p
    assert isinstance(m.generate(ASK, 1), str) and m.generate(ASK, 1) == m.generate(ASK, 1)
