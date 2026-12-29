"""Connections to language models. The package itself needs none: without a model it repairs from evidence or holds the action.

A model is any object with two methods:

    generate(messages, seed) -> str            the written answer
    choose(messages, count) -> list[float]     the probability of the letters A, B, C ... as the answer
"""
from __future__ import annotations

import json
import math
import os
import re
import urllib.error
import urllib.request
from typing import Any, Callable, Sequence

LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
Messages = Sequence[dict]
UNSCORED = 0.9  # a letter without a probability. Two orders that disagree then stay below 0.50, and the action is held


def letter_vote(text: str, count: int) -> list[float]:
    """Turn a written answer such as "B" or "Answer: B" into a vote. An unclear answer gives no vote."""
    t = text.strip()
    hit = re.match(r"\W*([A-Z])\b(?!')", t) or re.search(r"\b(?:answer|option|choice)\b\W*(?:is\W+)?([A-Z])\b", t, re.I)
    i = LETTERS.index(hit[1].upper()) if hit else count
    return [UNSCORED if k == i else 0.0 for k in range(count)]


class FunctionModel:
    """Any function that takes chat messages and returns text. Without `choose`, the letter it writes counts as a vote."""

    def __init__(self, generate: Callable[[Messages], str], choose: Callable[[Messages, int], Sequence[float]] | None = None):
        self._generate, self._choose = generate, choose

    def generate(self, messages: Messages, seed: int = 0) -> str:
        return str(self._generate(messages))

    def choose(self, messages: Messages, count: int) -> list[float]:
        return list(self._choose(messages, count)) if self._choose else letter_vote(self.generate(messages), count)


class OpenAICompatible:
    """A server that speaks the chat-completions protocol: vLLM, Ollama, LM Studio, llama.cpp and many hosted services.

    The key is read from the environment variable named by `key_env` and is sent only to `base_url`.
    If the server returns no token probabilities, the letter it writes counts as a vote.
    """

    def __init__(self, model: str, base_url: str = "http://localhost:8000/v1", key_env: str = "OPENAI_API_KEY", temperature: float = 0.7, max_tokens: int = 512, timeout: float = 120):
        self.model, self.url, self.key_env = model, base_url.rstrip("/") + "/chat/completions", key_env
        self.temperature, self.max_tokens, self.timeout = temperature, max_tokens, timeout
        self._scores = True

    def _post(self, body: dict) -> dict:
        head = {"Content-Type": "application/json"}
        if os.environ.get(self.key_env):
            head["Authorization"] = "Bearer " + os.environ[self.key_env]
        r = urllib.request.Request(self.url, json.dumps(dict(body, model=self.model)).encode(), head)
        with urllib.request.urlopen(r, timeout=self.timeout) as f:
            return json.load(f)["choices"][0]

    def generate(self, messages: Messages, seed: int = 0) -> str:
        return self._post(dict(messages=list(messages), temperature=self.temperature, max_tokens=self.max_tokens, seed=seed))["message"]["content"] or ""

    def choose(self, messages: Messages, count: int) -> list[float]:
        body = dict(messages=list(messages), temperature=0, max_tokens=4)
        if self._scores:
            try:
                r = self._post(dict(body, logprobs=True, top_logprobs=20))
            except urllib.error.HTTPError as e:
                if e.code not in (400, 422):
                    raise
                self._scores = False
            else:
                tokens = (r.get("logprobs") or {}).get("content") or []
                mass = [0.0] * count
                for x in (tokens[0].get("top_logprobs") or []) if tokens else []:
                    t = x["token"].strip()
                    if len(t) == 1 and t in LETTERS[:count]:
                        mass[LETTERS.index(t)] += math.exp(x["logprob"])
                return [m / sum(mass) for m in mass] if sum(mass) > 0 else letter_vote(r["message"].get("content") or "", count)
        return letter_vote(self._post(body)["message"].get("content") or "", count)


class HuggingFace:
    """A local model of the `transformers` library. The letters are scored as in the paper: by the probability of the next token.

    model, tokenizer: loaded objects. Use `HuggingFace.load(name)` to load them, in 4 bits if a GPU is there.
    """

    def __init__(self, model: Any, tokenizer: Any, max_new_tokens: int = 512, temperature: float = 0.7):
        self.net, self.tok, self.max_new_tokens, self.temperature = model, tokenizer, max_new_tokens, temperature
        unk, self._letters = tokenizer.unk_token_id, []
        for x in LETTERS:
            ways = {tuple(tokenizer(w, add_special_tokens=False)["input_ids"]) for w in (x, " " + x)}
            ways |= {(tokenizer.convert_tokens_to_ids(w),) for w in (x, "\u2581" + x, "\u0120" + x)}
            self._letters.append(sorted({w[0] for w in ways if len(w) == 1 and w[0] is not None and w[0] != unk}))
        if not all(self._letters):
            raise ValueError("This tokenizer does not write every letter as one token")

    @classmethod
    def load(cls, name: str, four_bit: bool | None = None, **kwargs) -> "HuggingFace":
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

        four_bit = torch.cuda.is_available() if four_bit is None else four_bit
        opts: dict = dict(device_map="auto") if torch.cuda.is_available() else {}
        if four_bit:
            opts["quantization_config"] = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_use_double_quant=True, bnb_4bit_compute_dtype=torch.float32)
        return cls(AutoModelForCausalLM.from_pretrained(name, **opts).eval(), AutoTokenizer.from_pretrained(name), **kwargs)

    def _ids(self, messages: Messages):
        text = self.tok.apply_chat_template(list(messages), tokenize=False, add_generation_prompt=True)
        return self.tok(text, return_tensors="pt", add_special_tokens=False).to(self.net.device)

    def generate(self, messages: Messages, seed: int = 0) -> str:
        import torch

        batch = self._ids(messages)
        torch.manual_seed(seed)
        pad = self.tok.pad_token_id if self.tok.pad_token_id is not None else self.tok.eos_token_id
        with torch.inference_mode():
            out = self.net.generate(**batch, do_sample=True, temperature=self.temperature, top_p=0.8, top_k=20, max_new_tokens=self.max_new_tokens, pad_token_id=pad)
        return self.tok.decode(out[0, batch["input_ids"].shape[1]:], skip_special_tokens=True)

    def choose(self, messages: Messages, count: int) -> list[float]:
        import torch

        with torch.inference_mode():
            z = self.net(**self._ids(messages)).logits[0, -1].float()
        return torch.softmax(torch.stack([torch.logsumexp(z[w], 0) for w in self._letters[:count]]), 0).tolist()
