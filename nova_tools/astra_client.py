"""Optional OpenAI Responses API adapter for NOVA.

The adapter is deliberately stateless: NOVA owns its memory and journal, while
Astra supplies an external reasoning response for a specific prompt.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


DEFAULT_MODEL = "gpt-6.3-astra"
DEFAULT_ENDPOINT = "https://api.openai.com/v1/responses"


class AstraError(RuntimeError):
    """Raised when the Responses API cannot produce a usable answer."""


def respond(prompt: str, *, model: str = DEFAULT_MODEL, api_key: str | None = None,
            endpoint: str = DEFAULT_ENDPOINT, timeout: float = 180.0) -> str:
    """Send one prompt to Astra and return its text, without storing secrets."""
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("prompt must be a non-empty string")
    key = api_key or os.environ.get("OPENAI_API_KEY", "")
    if not key:
        raise ValueError("OPENAI_API_KEY is required; set it in the runtime environment")
    if not endpoint.startswith("https://"):
        raise ValueError("Responses API endpoint must use HTTPS")

    payload = json.dumps({"model": model, "input": prompt, "store": False}).encode("utf-8")
    request = Request(
        endpoint,
        data=payload,
        headers={
            "Authorization": "Bearer " + key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            body = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        detail = exc.read(4000).decode("utf-8", errors="replace")
        raise AstraError(f"OpenAI API HTTP {exc.code}: {detail}") from exc
    except (URLError, TimeoutError) as exc:
        raise AstraError(f"OpenAI API connection failed: {exc}") from exc
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise AstraError("OpenAI API returned invalid JSON") from exc

    if not isinstance(body, dict):
        raise AstraError("OpenAI API returned a non-object response")
    if body.get("error"):
        raise AstraError(str(body["error"]))

    # Responses API exposes output_text in SDKs; raw REST responses contain
    # output message items with content parts of type output_text.
    parts = []
    for item in body.get("output", []):
        if not isinstance(item, dict) or item.get("type") != "message":
            continue
        for part in item.get("content", []):
            if isinstance(part, dict) and part.get("type") == "output_text":
                text = part.get("text")
                if isinstance(text, str):
                    parts.append(text)
    answer = "\n".join(parts).strip()
    if not answer:
        raise AstraError("OpenAI API response contained no output text")
    return answer


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ask the configured OpenAI Astra model")
    parser.add_argument("prompt", help="Prompt to send to the external reasoning model")
    parser.add_argument("--model", default=os.environ.get("NOVA_ASTRA_MODEL", DEFAULT_MODEL))
    args = parser.parse_args(argv)
    try:
        print(respond(args.prompt, model=args.model))
        return 0
    except (ValueError, AstraError) as exc:
        print(json.dumps({"status": "ERROR", "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
