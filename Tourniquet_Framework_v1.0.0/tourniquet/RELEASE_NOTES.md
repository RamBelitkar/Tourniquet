# Tourniquet 1.0.0

Tourniquet checks what an AI agent wants to do before it happens. It repairs a wrong value if the conversation or the search results show the right one, and stops the action if they do not.

**Try it**

```bash
pip install tourniquet_mas-1.0.0-py3-none-any.whl
tourniquet-mas demo
```

**In this release**

- Guard the calls of your own agent with `guard_call` or `protect`. No training, no dependencies, and no model needed
- Six runnable use cases: hotel, clinic, payment, two agents, a model for open questions, a tool-calling loop
- Works with function-calling definitions, chat-completions servers and Hugging Face models
- The results of the paper can be repeated in one minute without a GPU: 72.2% → 87.8% correct actions with Qwen2.5-7B and 59.6% → 87.6% with Mistral-7B, on 510 conversations

**Please note**

About one action in eight was still wrong after the repair. It was tested with two 7B models, in English, on booking-style services. Read the section *Limits* in the README before you use it for payments or other actions that cannot be undone.
