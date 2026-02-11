from __future__ import annotations

import logging
import time
from typing import List

from .config import VECTOR_SIZE, mistral_client

logger = logging.getLogger(__name__)

EMBED_BATCH_SIZE = 10
MAX_RETRIES = 3
RETRY_DELAYS = [1, 2, 4]  # seconds


def _embed_batch(texts: list[str]) -> list[list[float]]:
    """Call Mistral embeddings API for a batch of texts with retries. Returns [] on failure."""
    if not texts:
        return []

    last_error: Exception | None = None

    for attempt in range(MAX_RETRIES):
        try:
            resp = mistral_client.embeddings.create(
                model="mistral-embed",
                inputs=texts,
            )
            return [item.embedding for item in resp.data]
        except Exception as e:
            last_error = e
            if attempt < MAX_RETRIES - 1:
                delay = RETRY_DELAYS[min(attempt, len(RETRY_DELAYS) - 1)]
                time.sleep(delay)
            else:
                break

    if last_error:
        logger.warning("embed_batch failed after %d retries: %s", MAX_RETRIES, last_error)
    return []


def embed_text(text: str) -> List[float]:
    """Embed a single piece of text."""
    vectors = _embed_batch([text])
    if not vectors:
        raise RuntimeError("Failed to embed text.")
    return vectors[0]


def embed_chunks_batched(
    chunks: list[tuple[str, dict]],
) -> list[tuple[list[float], dict]]:
    """
    Embed many chunks with batching. Skips empty content, logs failures, never raises.
    Returns a list of (vector, payload). Failed batches are skipped.
    """
    results: list[tuple[list[float], dict]] = []

    # Filter out empty or whitespace-only content to avoid API issues
    non_empty: list[tuple[str, dict]] = [
        (text, payload)
        for text, payload in chunks
        if text and isinstance(text, str) and text.strip()
    ]
    skipped = len(chunks) - len(non_empty)
    if skipped:
        logger.debug("embed_chunks_batched: skipped %d empty chunks", skipped)

    for i in range(0, len(non_empty), EMBED_BATCH_SIZE):
        batch = non_empty[i : i + EMBED_BATCH_SIZE]
        texts = [c[0] for c in batch]
        payloads = [c[1] for c in batch]

        vectors = _embed_batch(texts)
        if not vectors:
            logger.warning(
                "embed_chunks_batched: batch failed (size=%d), skipping",
                len(batch),
            )
            continue

        for vec, payload in zip(vectors, payloads):
            if len(vec) != VECTOR_SIZE:
                logger.debug("embed_chunks_batched: skipping vector with wrong size %d", len(vec))
                continue
            results.append((vec, payload))

    return results

