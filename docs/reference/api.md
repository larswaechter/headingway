# Python API

Everything below is importable from `headingway`, unless a module is named.

## Index and sessions

::: headingway.Index

::: headingway.RetrievalSession

::: headingway.DEFAULT_INSTRUCTIONS

::: headingway.ToolResult

::: headingway.ToolSpec

::: headingway.Context

## Sources

::: headingway.FolderSource

::: headingway.FileSource

::: headingway.TextSource

::: headingway.Source

## Embedders

::: headingway.OpenAICompatibleEmbedder

::: headingway.SentenceTransformerEmbedder

::: headingway.Embedder

::: headingway.EmbeddingError

## Rerankers

::: headingway.SentenceTransformerReranker

::: headingway.Reranker

## Data

::: headingway.Document

::: headingway.Section

::: headingway.Chunk

::: headingway.SearchResult

::: headingway.SearchMode

::: headingway.Fusion

::: headingway.RefreshReport

::: headingway.IndexInfo

::: headingway.SkippedDocument

::: headingway.Step

## Filters

::: headingway.Filter

::: headingway.FilterSpec

## Observability

::: headingway.SearchLog

::: headingway.LoggedSearch

::: headingway.telemetry.OpenTelemetryHook

## MCP server

::: headingway.mcp_server.serve

## Evaluation

::: headingway.evaluation.load_cases

::: headingway.evaluation.evaluate_retrieval

::: headingway.evaluation.RetrievalCase

::: headingway.evaluation.RetrievalReport

::: headingway.evaluation.CaseResult

::: headingway.evaluation.contains_evidence

### Needle tests

::: headingway.evaluation.synthetic_haystack

::: headingway.evaluation.plant_needles

::: headingway.evaluation.plant_chains

::: headingway.evaluation.NeedleSet

::: headingway.evaluation.Needle

## Chunking and tokens

::: headingway.MarkdownChunker

::: headingway.Chunker

::: headingway.ChunkResult

::: headingway.github_slug

::: headingway.estimate_tokens

::: headingway.TokenCounter

## Storage

The `Store` interface may still change before 0.1. Its keyword search receives a parsed `Query` from `headingway.search`.

::: headingway.Store

::: headingway.search.Query

::: headingway.MemoryStore
    options:
      members: false

::: headingway.SQLiteStore
    options:
      members: false
