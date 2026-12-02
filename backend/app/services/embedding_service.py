import hashlib
import math
import re
from functools import lru_cache

import numpy as np

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_TOKEN_RE = re.compile(r"[a-z0-9]{2,}")


def _tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


def _deterministic_local_embedding(text: str, dim: int = 384) -> list[float]:
    """Deterministic 384-d signed random projection over word unigrams, bigrams, and char 4-grams."""
    vec = np.zeros(dim, dtype=np.float32)
    tokens = _tokenize(text)
    if not tokens:
        vec[0] = 1.0
        return vec.tolist()

    features: list[tuple[str, float]] = []
    for tok in tokens:
        features.append((f"w:{tok}", 1.0))
    for i in range(len(tokens) - 1):
        features.append((f"b:{tokens[i]}_{tokens[i + 1]}", 1.3))
    compact = " ".join(tokens)
    for i in range(max(0, len(compact) - 3)):
        features.append((f"c:{compact[i:i + 4]}", 0.35))

    for feat, weight in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        val = int.from_bytes(digest, "little")
        idx = val % dim
        sign = 1.0 if ((val >> 17) & 1) == 0 else -1.0
        vec[idx] += sign * weight

    norm = float(math.sqrt(float(np.dot(vec, vec))))
    if norm > 0:
        vec /= norm
    return [round(float(x), 6) for x in vec]


@lru_cache(maxsize=1)
def _get_genai_client():
    settings = get_settings()
    if settings.llm_provider.lower() != "gemini" or not settings.gemini_api_key:
        return None
    from google import genai

    return genai.Client(api_key=settings.gemini_api_key)


def embed_texts(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []
    settings = get_settings()
    client = _get_genai_client()
    if client is not None:
        try:
            from google.genai import types

            response = client.models.embed_content(
                model=settings.gemini_embed_model,
                contents=texts,
                config=types.EmbedContentConfig(output_dimensionality=settings.embedding_dim),
            )
            embeddings = [list(item.values) for item in response.embeddings]
            if len(embeddings) == len(texts):
                return embeddings
        except Exception as exc:
            logger.warning("Gemini embed_content failed, falling back to local embedding: %s", exc)

    return [_deterministic_local_embedding(t, dim=settings.embedding_dim) for t in texts]


def embed_query(query: str) -> list[float]:
    return embed_texts([query])[0]
