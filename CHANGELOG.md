# Changelog

## 0.1.0 (not released yet)

The first release.

- **Index:** reads a folder of markdown files, splits them along their headings and updates only what changed. The index is kept in memory or in an SQLite file.
- **Search:** keyword, vector and hybrid search, with filters on frontmatter and optional rerankers.
- **Tools for a model:** `search`, `outline` and `read`, with definitions for OpenAI and Anthropic, limits per question and a check of the cited sources.
- **Classic RAG:** `index.context()` searches once and returns the text for the prompt.
- **Command line:** `headingway` with `info`, `chunks`, `check`, `search`, `eval`, `log` and `mcp`.
- **MCP server** for Claude Code, Cursor and other clients.
- **Quality:** `headingway eval` measures search on your own questions, and `SearchLog` records what users ask.
