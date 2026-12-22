"""Agentic RAG over markdown files."""

from .chunking import Chunker, ChunkResult, MarkdownChunker, github_slug
from .context import Context
from .embeddings import (
    Embedder,
    EmbeddingError,
    OpenAICompatibleEmbedder,
    SentenceTransformerEmbedder,
)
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
    Step,
)
from .rerankers import Reranker, SentenceTransformerReranker
from .search import Fusion, SearchMode
from .search_log import LoggedSearch, SearchLog
from .sources import FileSource, FolderSource, Source, TextSource
from .sqlite_store import SQLiteStore
from .stores import MemoryStore, Store
from .tokens import TokenCounter, estimate_tokens
from .tools import DEFAULT_INSTRUCTIONS, RetrievalSession, ToolResult, ToolSpec

__version__ = "0.1.0.dev0"

__all__ = [
    "DEFAULT_INSTRUCTIONS",
    "Chunk",
    "ChunkResult",
    "Chunker",
    "Context",
    "Document",
    "Embedder",
    "EmbeddingError",
    "FileSource",
    "Filter",
    "FilterSpec",
    "FolderSource",
    "Fusion",
    "Index",
    "IndexInfo",
    "LoggedSearch",
    "MarkdownChunker",
    "MemoryStore",
    "OpenAICompatibleEmbedder",
    "RefreshReport",
    "Reranker",
    "RetrievalSession",
    "SearchLog",
    "SearchMode",
    "SearchResult",
    "SentenceTransformerEmbedder",
    "SentenceTransformerReranker",
    "SQLiteStore",
    "Section",
    "SkippedDocument",
    "Step",
    "Source",
    "Store",
    "TextSource",
    "TokenCounter",
    "ToolResult",
    "ToolSpec",
    "estimate_tokens",
    "github_slug",
]
