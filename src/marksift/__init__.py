"""Agentic RAG over markdown files."""

from .chunking import Chunker, ChunkResult, MarkdownChunker, github_slug
from .filters import Filter, FilterSpec
from .index import Index
from .models import (
    Chunk,
    Document,
    IndexInfo,
    RefreshReport,
    SearchResult,
    Section,
    SkippedDocument,
)
from .sources import FileSource, FolderSource, Source, TextSource
from .stores import MemoryStore, Store
from .tokens import TokenCounter, estimate_tokens

__version__ = "0.1.0.dev0"

__all__ = [
    "Chunk",
    "ChunkResult",
    "Chunker",
    "Document",
    "FileSource",
    "Filter",
    "FilterSpec",
    "FolderSource",
    "Index",
    "IndexInfo",
    "MarkdownChunker",
    "MemoryStore",
    "RefreshReport",
    "SearchResult",
    "Section",
    "SkippedDocument",
    "Source",
    "Store",
    "TextSource",
    "TokenCounter",
    "estimate_tokens",
    "github_slug",
]
