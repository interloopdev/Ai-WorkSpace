"""Vision model client (Ollama qwen2.5vl / OpenAI gpt-4o-mini) through the OpenAI-compatible API.
Images are validated and shrunk with Pillow first (also strips metadata)."""
import base64
import os
from io import BytesIO

from PIL import Image, UnidentifiedImageError

from backend.config import settings
from backend.llm.provider import LLMUnavailable, resolve_provider

MAX_SIDE = 1600
Image.MAX_IMAGE_PIXELS = 50_000_000  # decompression-bomb guard


def vision_model_name(provider: str) -> str:
    return settings.openai_model if provider == "openai" else os.getenv("VISION_MODEL", "qwen2.5vl:3b")


def prepare_image(data: bytes) -> str:
    try:
        img = Image.open(BytesIO(data))
        img.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise ValueError("This file is not a readable image (use PNG, JPG or WEBP).")
    img = img.convert("RGB")
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    buf = BytesIO()
    img.save(buf, "JPEG", quality=90)
    return base64.b64encode(buf.getvalue()).decode()


def chat_image(image_bytes: bytes, prompt: str, provider: str | None = None, max_tokens: int = 1800) -> str:
    provider = resolve_provider(provider)
    b64 = prepare_image(image_bytes)
    from openai import OpenAI
    if provider == "openai":
        if not settings.openai_api_key:
            raise LLMUnavailable("OPENAI_API_KEY is not set. Choose the local provider or add the key to .env.")
        client = OpenAI(api_key=settings.openai_api_key, timeout=180)
    else:
        client = OpenAI(base_url=settings.local_base_url, api_key=settings.local_api_key, timeout=600)
    model = vision_model_name(provider)
    try:
        resp = client.chat.completions.create(
            model=model, temperature=0.0, max_tokens=max_tokens,
            messages=[{"role": "user", "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}}]}])
    except Exception as exc:
        hint = f" Run: ollama pull {model}" if provider == "local" else ""
        raise LLMUnavailable(f"Vision model '{model}' failed: {exc}.{hint}") from exc
    return resp.choices[0].message.content or ""
