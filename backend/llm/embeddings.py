"""Embeddings. C# comparison: a function that turns a string into a float[] (the 'vector' column value)."""
import hashlib
import math
import re

from backend.config import settings

HASH_DIMS = 384
_STOP = {"the", "a", "an", "and", "or", "of", "to", "in", "is", "are", "was", "were", "it", "that", "this",
         "for", "on", "with", "as", "by", "be", "at", "what", "which", "who", "how", "does", "do", "i", "you"}


def _hash_embed(text: str) -> list[float]:
    """Offline bag-of-words embedding. Only for tests/demos - real quality needs a real embedding model."""
    vec = [0.0] * HASH_DIMS
    for tok in re.findall(r"[a-z0-9]+", text.lower()):
        if tok in _STOP or len(tok) < 2:
            continue
        h = int(hashlib.md5(tok.encode()).hexdigest(), 16)
        vec[h % HASH_DIMS] += 1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def embed(texts: list[str], provider: str | None = None) -> list[list[float]]:
    provider = (provider or settings.embedding_provider).lower()
    if provider == "hash":
        return [_hash_embed(t) for t in texts]
    from openai import OpenAI
    if provider == "openai":
        if not settings.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY missing for OpenAI embeddings")
        client, model = OpenAI(api_key=settings.openai_api_key), settings.openai_embedding_model
    else:
        client = OpenAI(base_url=settings.local_base_url, api_key=settings.local_api_key)
        model = settings.local_embedding_model
    out: list[list[float]] = []
    for i in range(0, len(texts), 32):
        resp = client.embeddings.create(model=model, input=texts[i:i + 32])
        out.extend(d.embedding for d in resp.data)
    return out
