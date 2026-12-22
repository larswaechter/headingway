# Python API

Everything below is importable from `marksift`, unless a module is named.

## Index and sessions

::: marksift.Index

::: marksift.RetrievalSession

::: marksift.DEFAULT_INSTRUCTIONS

::: marksift.ToolResult

::: marksift.ToolSpec

::: marksift.Context

## Sources

::: marksift.FolderSource

::: marksift.FileSource

::: marksift.TextSource

::: marksift.Source

## Embedders

::: marksift.OpenAICompatibleEmbedder

::: marksift.SentenceTransformerEmbedder

::: marksift.Embedder

::: marksift.EmbeddingError

## Rerankers

::: marksift.SentenceTransformerReranker

::: marksift.Reranker

## Data

::: marksift.Document

::: marksift.Section

::: marksift.Chunk

::: marksift.SearchResult

::: marksift.SearchMode

::: marksift.Fusion

::: marksift.RefreshReport

::: marksift.IndexInfo

::: marksift.SkippedDocument

::: marksift.Step

## Filters

::: marksift.Filter

::: marksift.FilterSpec

## Observability

::: marksift.SearchLog

::: marksift.LoggedSearch

::: marksift.telemetry.OpenTelemetryHook

## MCP server

::: marksift.mcp_server.serve

## Evaluation

::: marksift.evaluation.load_cases

::: marksift.evaluation.evaluate_retrieval

::: marksift.evaluation.RetrievalCase

::: marksift.evaluation.RetrievalReport

::: marksift.evaluation.CaseResult

::: marksift.evaluation.contains_evidence

### Needle tests

::: marksift.evaluation.synthetic_haystack

::: marksift.evaluation.plant_needles

::: marksift.evaluation.plant_chains

::: marksift.evaluation.NeedleSet

::: marksift.evaluation.Needle

## Chunking and tokens

::: marksift.MarkdownChunker

::: marksift.Chunker

::: marksift.ChunkResult

::: marksift.github_slug

::: marksift.estimate_tokens

::: marksift.TokenCounter

## Storage

The `Store` interface may still change before 0.1. Its keyword search receives a parsed `Query` from `marksift.search`.

::: marksift.Store

::: marksift.search.Query

::: marksift.MemoryStore
    options:
      members: false

::: marksift.SQLiteStore
    options:
      members: false
