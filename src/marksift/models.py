"""Core data types: documents, sections and chunks."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from typing import Any

_SURROGATE = re.compile("[\\ud800-\\udfff]")


def valid_unicode(text: str) -> str:
    """Replace halves of characters, such as a cut-off emoji, which cannot be stored."""
    if not _SURROGATE.search(text):
        return text
    return text.encode("utf-16", "surrogatepass").decode("utf-16", "replace")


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
    """A document a source could not load, with the reason."""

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
    """A chunk found by a search, with its rank (1 = best) and scores."""

    chunk: Chunk
    score: float
    rank: int
    mode: str
    keyword_score: float | None = None
    vector_score: float | None = None
    rerank_score: float | None = None


@dataclass(frozen=True, slots=True)
class RefreshReport:
    """What a refresh changed in the index."""

    added: tuple[str, ...] = ()
    changed: tuple[str, ...] = ()
    removed: tuple[str, ...] = ()
    unchanged: int = 0
    skipped: tuple[SkippedDocument, ...] = ()


@dataclass(frozen=True, slots=True)
class IndexInfo:
    """Statistics about an index."""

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
    """One recorded step: a search or a tool call.

    ``details`` holds counts, timings and section references. Queries, arguments and
    text are included only when the index was created with ``capture_content=True``.
    """

    kind: str
    name: str
    started_at: float
    duration: float
    details: dict[str, Any] = field(default_factory=dict, hash=False)
