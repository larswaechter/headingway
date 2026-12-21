"""The index: documents from sources, chunked, stored and searchable."""

from __future__ import annotations

import asyncio
import os
import threading
from collections import Counter
from collections.abc import Iterable
from pathlib import Path

from .chunking import Chunker, ChunkResult, MarkdownChunker
from .filters import Filter, FilterSpec
from .models import (
    Chunk,
    Document,
    IndexInfo,
    RefreshReport,
    SearchResult,
    Section,
    SkippedDocument,
)
from .search import Query
from .sources import FileSource, FolderSource, Source
from .stores import MemoryStore, Store
from .tokens import TokenCounter, estimate_tokens

SourceLike = Source | str | os.PathLike[str]

_CHUNKER_KEY = "chunker"


class Index:
    """Markdown documents from one or more sources, ready to search.

    Sources can be ``Source`` objects or paths: a folder path becomes a
    ``FolderSource``, a file path a ``FileSource``. With several folder paths, each
    folder's name becomes its documents' prefix.

    The index refreshes itself on first use. Call ``refresh()`` after files change.
    Chunking settings are ignored when a custom ``chunker`` is given.
    """

    def __init__(
        self,
        *sources: SourceLike,
        chunker: Chunker | None = None,
        chunk_size: int = 500,
        chunk_overlap: int = 50,
        include_headings: bool = True,
        count_tokens: TokenCounter = estimate_tokens,
        store: Store | None = None,
        top_k: int = 5,
    ) -> None:
        if not sources:
            raise ValueError("Index needs at least one source")
        if top_k < 1:
            raise ValueError("top_k must be at least 1")
        self.sources: tuple[Source, ...] = _resolve_sources(sources)
        self.chunker: Chunker = chunker or MarkdownChunker(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            include_headings=include_headings,
            count_tokens=count_tokens,
        )
        self.store: Store = store if store is not None else MemoryStore()
        self.top_k = top_k
        self._lock = threading.RLock()
        self._refreshed = False
        self._skipped: tuple[SkippedDocument, ...] = ()

    # Indexing

    def refresh(self) -> RefreshReport:
        """Load all sources and update changed, new and removed documents."""
        documents, skipped = self._load()
        fingerprint = _fingerprint(self.chunker)
        with self._lock:
            rebuild = self.store.get_meta(_CHUNKER_KEY) != fingerprint
            previous = self.store.document_hashes()
        known = {} if rebuild else previous
        stale = set(previous) - set(documents)

        added, changed, results = [], [], []
        unchanged = 0
        for name, document in documents.items():
            if known.get(name) == document.content_hash:
                unchanged += 1
                continue
            (changed if name in previous else added).append(name)
            results.append(self.chunker.chunk(document))

        with self._lock:
            if rebuild:
                self.store.clear()
            else:
                for name in stale:
                    self.store.remove(name)
            for result in results:
                _check_result(result)
                self.store.add(result)
            self.store.set_meta(_CHUNKER_KEY, fingerprint)
            self._refreshed = True
            self._skipped = tuple(skipped)

        return RefreshReport(
            added=tuple(added),
            changed=tuple(changed),
            removed=tuple(sorted(stale)),
            unchanged=unchanged,
            skipped=tuple(skipped),
        )

    async def arefresh(self) -> RefreshReport:
        return await asyncio.to_thread(self.refresh)

    # Searching

    def search(
        self,
        query: str,
        *,
        limit: int | None = None,
        filters: Filter | FilterSpec | None = None,
    ) -> list[SearchResult]:
        """Keyword search. Quoted phrases must match exactly. Filters apply before ranking."""
        limit = self.top_k if limit is None else limit
        if limit < 1:
            raise ValueError("limit must be at least 1")
        compiled = Filter.of(filters)
        parsed = Query.parse(query)
        self._ensure_refreshed()
        with self._lock:
            hits = self.store.keyword_search(
                parsed, limit, compiled.matches_chunk if compiled else None
            )
        return [
            SearchResult(chunk=chunk, score=score, rank=i, mode="keyword", keyword_score=score)
            for i, (chunk, score) in enumerate(hits, start=1)
        ]

    async def asearch(
        self,
        query: str,
        *,
        limit: int | None = None,
        filters: Filter | FilterSpec | None = None,
    ) -> list[SearchResult]:
        return await asyncio.to_thread(self.search, query, limit=limit, filters=filters)

    # Inspection

    def chunks(self, document: str | None = None) -> list[Chunk]:
        self._ensure_refreshed()
        with self._lock:
            return self.store.chunks(document)

    def sections(self, document: str | None = None) -> list[Section]:
        self._ensure_refreshed()
        with self._lock:
            return self.store.sections(document)

    def info(self, *, max_values: int = 20) -> IndexInfo:
        """Counts, store details and the metadata fields with their most common values."""
        self._ensure_refreshed()
        with self._lock:
            sections = self.store.sections()
            chunks = self.store.chunks()
            documents = len(self.store.document_hashes())
            size = self.store.size_bytes()
        values: dict[str, Counter[str]] = {}
        seen: set[str] = set()
        for chunk in chunks:
            if chunk.document in seen:
                continue
            seen.add(chunk.document)
            for key, value in chunk.metadata.items():
                items = value if isinstance(value, (list, tuple, set)) else [value]
                values.setdefault(key, Counter()).update(str(v) for v in items)
        return IndexInfo(
            documents=documents,
            sections=len(sections),
            chunks=len(chunks),
            tokens=sum(c.token_count for c in chunks),
            store=self.store.name,
            embedder=None,
            size_bytes=size,
            metadata={k: dict(c.most_common(max_values)) for k, c in sorted(values.items())},
            skipped=self._skipped,
        )

    def _ensure_refreshed(self) -> None:
        if not self._refreshed:
            self.refresh()

    def _load(self) -> tuple[dict[str, Document], list[SkippedDocument]]:
        documents: dict[str, Document] = {}
        skipped: list[SkippedDocument] = []
        for source in self.sources:
            for item in source.documents():
                if isinstance(item, SkippedDocument):
                    skipped.append(item)
                elif isinstance(item, Document):
                    if item.name in documents:
                        raise ValueError(
                            f"Two documents are named {item.name!r}. "
                            "Give the sources different prefixes."
                        )
                    documents[item.name] = item
                else:
                    raise TypeError(
                        f"{source!r} yielded {type(item).__name__}, "
                        "expected Document or SkippedDocument"
                    )
        return documents, skipped

    def __repr__(self) -> str:
        return f"Index({', '.join(map(repr, self.sources))})"


def _resolve_sources(sources: Iterable[SourceLike]) -> tuple[Source, ...]:
    items = list(sources)
    folders = [s for s in items if isinstance(s, (str, os.PathLike)) and Path(s).is_dir()]
    resolved: list[Source] = []
    for item in items:
        if not isinstance(item, (str, os.PathLike)):
            if not isinstance(item, Source):
                raise TypeError(f"Not a source: {item!r}")
            resolved.append(item)
            continue
        path = Path(item)
        if path.is_dir():
            prefix = path.resolve().name if len(folders) > 1 else None
            resolved.append(FolderSource(path, prefix=prefix))
        elif path.is_file():
            resolved.append(FileSource([path]))
        else:
            raise FileNotFoundError(f"No such file or folder: {path}")
    return tuple(resolved)


def _fingerprint(chunker: Chunker) -> str:
    fingerprint = getattr(chunker, "fingerprint", None)
    return fingerprint if isinstance(fingerprint, str) else f"{type(chunker).__qualname__}"


def _check_result(result: ChunkResult) -> None:
    name = result.document.name
    for chunk in result.chunks:
        if chunk.document != name:
            raise ValueError(f"Chunker returned a chunk of {chunk.document!r} for {name!r}")
