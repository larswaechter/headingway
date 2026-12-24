"""Core data types: documents, sections and chunks."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from typing import Any

HEADING_SEPARATOR = "\n\n"  # between the heading path and the text of a chunk
_SURROGATE = re.compile("[\\ud800-\\udfff]")


def valid_unicode(text: str) -> str:
    """Replace halves of characters, such as a cut-off emoji, which cannot be stored."""
    if not _SURROGATE.search(text):
        return text
    return text.encode("utf-16", "surrogatepass").decode("utf-16", "replace")


def heading_text(heading_path: tuple[str, ...], document: str) -> str:
    """A heading path as one line; text before the first heading gets the document's name."""
    return " > ".join(heading_path) or document


@dataclass(frozen=True, slots=True)
class Document:
    """A markdown document provided by a source.

    ``name`` is stable and unique within an index. It is used in citations, section
    references and filters, and to detect changes on refresh.
    """

    name: str
    text: str = field(repr=False)
    metadata: dict[str, Any] = field(default_factory=dict, hash=False)
    content_hash: str = field(init=False)

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("Document name must be a non-empty string")

        object.__setattr__(self, "text", valid_unicode(self.text))
        payload = json.dumps(
            [self.text, _canonical(self.metadata)],
            sort_keys=True,
            default=str,
            ensure_ascii=False,
        )
        object.__setattr__(
            self, "content_hash", hashlib.sha256(valid_unicode(payload).encode()).hexdigest()
        )


@dataclass(frozen=True, slots=True)
class SkippedDocument:
    """A document or folder a source could not load, with the reason."""

    name: str
    reason: str


@dataclass(frozen=True, slots=True)
class Section:
    """A node in a document's heading tree.

    Every document has a root section (level 0) whose id is the document name. It holds
    the text before the first heading. Other sections have ids like
    ``cards.md#card-settings``, using GitHub-style heading anchors.

    ``start_line`` and ``end_line`` are 1-based and inclusive. They cover the heading and
    the section's own text, not its subsections. A root section without text has
    ``end_line < start_line``.
    """

    id: str
    document: str
    level: int
    title: str
    parent_id: str | None
    position: int
    heading_path: tuple[str, ...]
    start_line: int
    end_line: int


@dataclass(frozen=True, slots=True)
class Chunk:
    """A piece of a section, the unit of search.

    ``text`` is what gets indexed and embedded. With heading paths enabled it starts with
    the section's heading path. Line numbers are 1-based, inclusive and refer to the
    original document text.

    Attributes:
        id: The section's id plus the chunk's number in it, such as ``cards.md#limits:0``.
        document: Name of the document.
        section_id: The section's reference, as used in citations.
        heading_path: Titles from the top heading down to the section.
        text: The indexed text.
        start_line: First line in the document.
        end_line: Last line in the document.
        token_count: Tokens in ``text``.
        metadata: The document's metadata.
    """

    id: str
    document: str
    section_id: str
    heading_path: tuple[str, ...]
    text: str = field(repr=False)
    start_line: int
    end_line: int
    token_count: int
    metadata: dict[str, Any] = field(default_factory=dict, hash=False, repr=False)

    @property
    def heading(self) -> str:
        """The heading path as one line, such as ``Cards > Limits``, or the document's name."""
        return heading_text(self.heading_path, self.document)

    @property
    def body(self) -> str:
        """``text`` without the heading path in front."""
        return self.text.removeprefix(self.heading + HEADING_SEPARATOR)

    @property
    def lines(self) -> str:
        """The line numbers as text, such as ``11-13`` or ``7``."""
        if self.start_line == self.end_line:
            return str(self.start_line)
        return f"{self.start_line}-{self.end_line}"


def _canonical(value: Any) -> Any:
    """Make metadata JSON-serializable with sortable keys, for hashing."""
    if isinstance(value, dict):
        return {str(k): _canonical(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        items = [_canonical(v) for v in value]
        return sorted(items, key=repr) if isinstance(value, (set, frozenset)) else items
    return value


@dataclass(frozen=True, slots=True)
class SearchResult:
    """A chunk found by a search, with its rank (1 = best) and scores.

    Attributes:
        chunk: The chunk found.
        score: The score results are ordered by. Only compares within one query.
        rank: Position in the results, from 1.
        mode: The search mode used.
        keyword_score: BM25 score, or ``None`` if no word matched or keywords were not used.
        vector_score: Cosine similarity, or ``None`` if vectors were not used.
        rerank_score: The reranker's score, or ``None`` without a reranker.
    """

    chunk: Chunk
    score: float
    rank: int
    mode: str
    keyword_score: float | None = None
    vector_score: float | None = None
    rerank_score: float | None = None


@dataclass(frozen=True, slots=True)
class RefreshReport:
    """What a refresh changed in the index.

    Attributes:
        added: Names of new documents.
        changed: Names of documents indexed again.
        removed: Names of documents no longer in the index, also because they were skipped.
        unchanged: Number of documents left as they were.
        skipped: Documents that could not be loaded, with the reason.
    """

    added: tuple[str, ...] = ()
    changed: tuple[str, ...] = ()
    removed: tuple[str, ...] = ()
    unchanged: int = 0
    skipped: tuple[SkippedDocument, ...] = ()


@dataclass(frozen=True, slots=True)
class IndexInfo:
    """Statistics about an index.

    Attributes:
        documents: Number of documents.
        sections: Number of sections.
        chunks: Number of chunks.
        tokens: Tokens in all chunks.
        store: Name of the store, ``memory`` or ``sqlite``.
        embedder: The embedder's identifier, or ``None``.
        size_bytes: Size of the index file, or ``None`` in memory.
        metadata: For each field, its most common values and how many documents have them.
        skipped: Documents the last refresh could not load.
    """

    documents: int
    sections: int
    chunks: int
    tokens: int
    store: str
    embedder: str | None
    size_bytes: int | None
    metadata: dict[str, dict[str, int]] = field(default_factory=dict, hash=False)
    skipped: tuple[SkippedDocument, ...] = ()


@dataclass(frozen=True, slots=True)
class Step:
    """One recorded step: a search, a context build or a tool call.

    ``details`` holds counts, timings and section references. Queries, arguments and
    text are included only when the index was created with ``capture_content=True``.

    Attributes:
        kind: ``search``, ``context`` or ``tool_call``.
        name: The tool's name for a tool call, otherwise the same as ``kind``.
        started_at: Start time, in seconds since the epoch.
        duration: Seconds it took.
        details: What happened. The keys depend on ``kind``.
    """

    kind: str
    name: str
    started_at: float
    duration: float
    details: dict[str, Any] = field(default_factory=dict, hash=False)
