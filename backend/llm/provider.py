"""Model provider abstraction.
C# comparison: an ILlmClient interface registered in DI; 'local' and 'openai' are two implementations
selected by configuration. Both speak the OpenAI wire format, so one SDK client is enough.
"""
import json
import re
import time
from typing import Any

from backend.config import settings


class LLMUnavailable(RuntimeError):
    """Raised when the chosen model server cannot be reached or is not configured."""


LAST_USAGE: dict[str, Any] = {"tokens": 0, "provider": None, "duration_ms": 0}


def resolve_provider(provider: str | None) -> str:
    p = (provider or settings.default_provider).lower()
    if p not in ("local", "openai"):
        raise ValueError(f"Unknown provider '{p}'. Use 'local' or 'openai'.")
    return p


def _client(provider: str):
    from openai import OpenAI
    if provider == "openai":
        if not settings.openai_api_key:
            raise LLMUnavailable("OPENAI_API_KEY is not set. Add it to .env or switch provider to 'local'.")
        return OpenAI(api_key=settings.openai_api_key, timeout=120), settings.openai_model
    return OpenAI(base_url=settings.local_base_url, api_key=settings.local_api_key, timeout=300), settings.local_model


def chat(messages: list[dict], provider: str | None = None, json_mode: bool = False,
         temperature: float = 0.2, max_tokens: int | None = None) -> str:
    provider = resolve_provider(provider)
    client, model = _client(provider)
    kwargs: dict[str, Any] = {"model": model, "messages": messages, "temperature": temperature}
    if max_tokens:
        kwargs["max_tokens"] = max_tokens
    # LM Studio rejects response_format=json_object, so we only use it for OpenAI.
    # For local models we ask for JSON in the prompt and parse it ourselves (extract_json).
    if json_mode and provider == "openai":
        kwargs["response_format"] = {"type": "json_object"}
    start = time.perf_counter()
    try:
        resp = client.chat.completions.create(**kwargs)
    except Exception as exc:  # connection refused, model not loaded, auth error ...
        raise LLMUnavailable(f"{provider} model call failed: {exc}") from exc
    LAST_USAGE.update(provider=provider, duration_ms=int((time.perf_counter() - start) * 1000),
                      tokens=getattr(getattr(resp, "usage", None), "total_tokens", 0) or 0)
    return resp.choices[0].message.content or ""


def extract_json(text: str) -> Any:
    """Parse JSON even if the model wraps it in prose or ``` fences."""
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fence:
        text = fence.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    for open_c, close_c in (("{", "}"), ("[", "]")):
        s, e = text.find(open_c), text.rfind(close_c)
        if s != -1 and e > s:
            try:
                return json.loads(text[s:e + 1])
            except json.JSONDecodeError:
                continue
    raise ValueError("No valid JSON found in model output")


def chat_json(messages: list[dict], provider: str | None = None, retries: int = 1) -> Any:
    """Ask for JSON; retry once. Callers must still VALIDATE the result (treat it like user input)."""
    last_err: Exception | None = None
    for _ in range(retries + 1):
        out = chat(messages, provider, json_mode=True, temperature=0.0)
        try:
            return extract_json(out)
        except ValueError as exc:
            last_err = exc
            messages = messages + [{"role": "assistant", "content": out},
                                   {"role": "user", "content": "Return ONLY valid JSON, nothing else."}]
    raise ValueError(f"Model did not return valid JSON: {last_err}")
