"""Rerankers: a second, more careful scoring of the top search results.

Search scores each chunk without reading it together with the question: vectors are
computed separately, and keyword scores only count words. A reranker (a cross-encoder)
reads the question and one chunk together and scores how well the chunk answers it.
That is too slow for every chunk, so ``Index`` reranks only the best candidates of the
normal search.
"""

from __future__ import annotations

import threading
from collections.abc import Sequence
from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class Reranker(Protocol):
    """Scores how well each text answers a query; higher is better.

    ``identifier`` names the model, for logs and traces. Scores must be comparable within
    one call, and across calls if you pass ``history`` to ``context()`` or use
    ``min_score``.
    """

    identifier: str

    def rerank(self, query: str, texts: Sequence[str]) -> list[float]:
        """One score per text, in order; higher means a better answer to ``query``."""
        ...


class SentenceTransformerReranker:
    """Runs a cross-encoder from ``sentence-transformers`` in this process.

    Needs the ``local`` extra. The model downloads on first use; for
    example ``BAAI/bge-reranker-v2-m3`` (multilingual, about 2.3 GB). Models that need
    custom code only load with ``trust_remote_code=True``.
    """

    def __init__(
        self,
        model: str,
        *,
        device: str | None = None,
        batch_size: int = 16,
        max_length: int | None = 1024,
        trust_remote_code: bool = False,
    ) -> None:
        try:
            from sentence_transformers import CrossEncoder
        except ImportError as exc:
            raise ImportError(
                "SentenceTransformerReranker needs sentence-transformers: "
                'pip install "headingway[local]"'
            ) from exc

        self.identifier = model
        self.batch_size = batch_size
        self._model: Any = CrossEncoder(
            model, device=device, max_length=max_length, trust_remote_code=trust_remote_code
        )
        self._lock = threading.Lock()  # one forward pass at a time; searches run in threads

    def rerank(self, query: str, texts: Sequence[str]) -> list[float]:
        """Score each text against ``query``, one forward pass at a time."""
        if not texts:
            return []

        with self._lock:
            scores = self._model.predict(
                [(query, text) for text in texts],
                batch_size=self.batch_size,
                show_progress_bar=False,
            )

        return [float(s) for s in scores]

    def __repr__(self) -> str:
        return f"SentenceTransformerReranker({self.identifier!r})"
