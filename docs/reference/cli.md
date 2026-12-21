# CLI

The `marksift` command inspects and searches a folder or file, and serves it over MCP. None of the commands needs a language model.

```sh
marksift info PATH                 # documents, chunks and metadata in the index
marksift chunks PATH               # list the stored chunks
marksift search PATH QUERY         # show what a query finds, with scores
marksift mcp PATH                  # serve search, outline and read to MCP clients
```

## Common options

All commands accept these:

| Option | Meaning |
|---|---|
| `--include PATTERN` | Files to index (repeatable; default `**/*.md`) |
| `--exclude PATTERN` | Files to skip (repeatable) |
| `--chunk-size TOKENS` | Maximum tokens per chunk (default 500) |
| `--chunk-overlap TOKENS` | Overlap when a section is split (default 50) |
| `--no-headings` | Do not start chunks with their heading path |
| `--index FILE` | Keep the index in this SQLite file, so later runs only process changed files |
| `--embedder MODEL` | Embedding model for vector and hybrid search, e.g. `bge-m3` in Ollama |
| `--embedder-url URL` | OpenAI-compatible server for `--embedder`: a URL, or `openai` or `ollama` (default: Ollama on this machine). `openai` reads the key from `OPENAI_API_KEY`, which is not sent to any other server |
| `--embedder-key-env NAME` | Environment variable with the API key for `--embedder-url`, for other servers that need one. Pass the variable's name, not the key |
| `--keyword-weight W` | Weight of keyword matches in hybrid search (default 0.3) |
| `--reranker MODEL` | Rerank results with this cross-encoder, e.g. `BAAI/bge-reranker-v2-m3` (needs the `local` extra) |

## `marksift info`

Counts of documents, sections, chunks and tokens, the store and embedder, files that were skipped, and the metadata fields with their most common values. Useful to see which [filters](../guides/filters.md) you can use.

## `marksift chunks`

| Option | Meaning |
|---|---|
| `--document NAME` | Only chunks of this document |
| `--full` | Show the full chunk text |

## `marksift search`

| Option | Meaning |
|---|---|
| `-k`, `--limit N` | Number of results (default 5) |
| `--filter FILTER` | `KEY=VALUE` or a JSON object, e.g. `'{"tags": {"any": ["a", "b"]}}'` (repeatable) |
| `--mode MODE` | `keyword`, `vector` or `hybrid` (default: hybrid with `--embedder`) |
| `--full` | Show the full chunk text |

Quote phrases for exact matches: `marksift search docs '"ERR_402"'`.

## `marksift mcp`

| Option | Meaning |
|---|---|
| `--max-results N` | Cap on results per search (default 10) |
| `--filter FILTER` | Hide everything that does not match, as for `search` (repeatable) |
| `--no-outline` | Leave out the `outline` tool |
| `--refresh-interval SECONDS` | Pick up changed files before a tool call at most this often (default 30; 0 checks before every call) |
| `--no-instructions` | Send no usage instructions to the client |

See [MCP server](../guides/mcp.md).
