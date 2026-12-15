# OpenAI Astra adapter

NOVA can call an external OpenAI reasoning model through the Responses API.
The adapter is optional and does not replace NOVA's journal, memory, planning,
or deterministic execution. It supplies a model response for a prompt selected
by the operator or by a future, explicitly wired orchestration step.

## Configure

Set the API key only in the process environment or a secret manager. Never
commit it to Git or place it in a source file:

```bash
export OPENAI_API_KEY="..."
python -m pip install .
nova-astra "Independently analyze this proposed relation-space model."
```

The default model is `gpt-6.3-astra`. Override it with
`NOVA_ASTRA_MODEL` or `--model`. The adapter sends one stateless request to
`POST https://api.openai.com/v1/responses` with `store: false`.

## Python interface

```python
from nova_tools.astra_client import respond

answer = respond("Review this hypothesis and identify falsifiable predictions.")
```

## Boundary

This adds a callable model adapter and CLI, not autonomous model-driven
decision-making inside the NOVA kernel. A kernel policy must explicitly decide
when to call Astra, what context to provide, how to validate its response, and
whether any proposed action is permitted. API usage is billed separately by
OpenAI. The adapter has no access to NOVA state unless the caller includes
selected context in the prompt.
