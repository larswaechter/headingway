"""Stores hold the indexed documents, sections and chunks, and run keyword search."""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from collections.abc import Callable
from typing import Any, Protocol, runtime_checkable

from .chunking import ChunkResult
from .models import Chunk, Document, Section
from .search import Query, normalize_phrase, tokenize

ChunkPredicate = Callable[[Chunk], bool]


@runtime_checkable
class Store(Protocol):
    """Storage behind an index. This interface may still change before 0.1."""

    name: str

    def document_hashes(self) -> dict[str, str]: ...

    def add(self, result: ChunkResult) -> None:
        """Add a document's sections and chunks, replacing any earlier version."""
        ...

    def remove(self, document: str) -> None: ...

    def clear(self) -> None: ...

    def get_meta(self, key: str) -> Any: ...

    def set_meta(self, key: str, value: Any) -> None: ...

    def document(self, name: str) -> Document | None: ...

    def sections(self, document: str | None = None) -> list[Section]: ...

    def chunks(self, document: str | None = None) -> list[Chunk]: ...

    def keyword_search(
        self, query: Query, limit: int, predicate: ChunkPredicate | None = None
    ) -> list[tuple[Chunk, float]]: ...

    def size_bytes(self) -> int | None: ...


class MemoryStore:
    """Keeps everything in memory and ranks chunks with BM25. Nothing is written to disk."""

    name = "memory"

    def __init__(self, *, k1: float = 1.2, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        self.clear()
        self._meta: dict[str, Any] = {}

    def clear(self) -> None:
        self._results: dict[str, ChunkResult] = {}
        self._chunks: dict[str, Chunk] = {}
        self._order: dict[str, int] = {}
        self._lengths: dict[str, int] = {}
        self._term_counts: dict[str, Counter[str]] = {}
        self._postings: dict[str, dict[str, int]] = defaultdict(dict)
        self._total_length = 0
        self._next_order = 0

    def document_hashes(self) -> dict[str, str]:
        return {name: r.document.content_hash for name, r in self._results.items()}

    def add(self, result: ChunkResult) -> None:
        self.remove(result.document.name)
        self._results[result.document.name] = result
        for chunk in result.chunks:
            counts = Counter(tokenize(chunk.text))
            self._chunks[chunk.id] = chunk
            self._order[chunk.id] = self._next_order
            self._next_order += 1
            self._term_counts[chunk.id] = counts
            length = sum(counts.values())
            self._lengths[chunk.id] = length
            self._total_length += length
            for term, count in counts.items():
                self._postings[term][chunk.id] = count

    def remove(self, document: str) -> None:
        result = self._results.pop(document, None)
        if result is None:
            return
        for chunk in result.chunks:
            del self._chunks[chunk.id], self._order[chunk.id]
            self._total_length -= self._lengths.pop(chunk.id)
            for term in self._term_counts.pop(chunk.id):
                postings = self._postings[term]
                del postings[chunk.id]
                if not postings:
                    del self._postings[term]

    def get_meta(self, key: str) -> Any:
        return self._meta.get(key)

    def set_meta(self, key: str, value: Any) -> None:
        self._meta[key] = value

    def document(self, name: str) -> Document | None:
        result = self._results.get(name)
        return result.document if result else None

    def sections(self, document: str | None = None) -> list[Section]:
        return [s for r in self._selected(document) for s in r.sections]

    def chunks(self, document: str | None = None) -> list[Chunk]:
        return [c for r in self._selected(document) for c in r.chunks]

    def keyword_search(
        self, query: Query, limit: int, predicate: ChunkPredicate | None = None
    ) -> list[tuple[Chunk, float]]:
        total = len(self._chunks)
        if not total or not query.terms or limit < 1:
            return []
        average = self._total_length / total or 1.0
        scores: dict[str, float] = defaultdict(float)
        for term in set(query.terms):
            postings = self._postings.get(term)
            if not postings:
                continue
            df = len(postings)
            idf = math.log(1 + (total - df + 0.5) / (df + 0.5))
            for chunk_id, tf in postings.items():
                norm = 1 - self.b + self.b * self._lengths[chunk_id] / average
                scores[chunk_id] += idf * tf * (self.k1 + 1) / (tf + self.k1 * norm)

        ranked = sorted(scores.items(), key=lambda item: (-item[1], self._order[item[0]]))
        hits: list[tuple[Chunk, float]] = []
        for chunk_id, score in ranked:
            chunk = self._chunks[chunk_id]
            if query.phrases:
                text = normalize_phrase(chunk.text)
                if not all(phrase in text for phrase in query.phrases):
                    continue
            if predicate is not None and not predicate(chunk):
                continue
            hits.append((chunk, score))
            if len(hits) == limit:
                break
        return hits

    def size_bytes(self) -> int | None:
        return None

    def _selected(self, document: str | None) -> list[ChunkResult]:
        if document is None:
            return list(self._results.values())
        result = self._results.get(document)
        return [result] if result else []

    def __repr__(self) -> str:
        return f"MemoryStore({len(self._results)} documents)"
