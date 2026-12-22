# CLI

The `marksift` command inspects and searches a folder or file, measures search quality, and serves it over MCP. None of the commands needs a language model.

```sh
marksift info PATH                 # documents, chunks and metadata in the index
marksift chunks PATH               # list the stored chunks
marksift search PATH QUERY         # show what a query finds, with scores
marksift eval PATH QUESTIONS       # measure how often search finds the answers
marksift mcp PATH                  # serve search, outline and read to MCP clients
```

## Common options

All commands accept these:

| Option | Meaning |
|---|---|
| `--include PATTERN` | Files to index (repeatable; default `**/*.md`) |
| `--exclude PATTERN` | Files to skip (repeatable). Replaces the defaults, so repeat them if you need them: `'**/.*'`, `'**/.*/**'` and `'**/node_modules/**'` |
| `--chunk-size TOKENS` | Maximum tokens per chunk (default 500) |
| `--chunk-overlap TOKENS` | Tokens that may be repeated when a section is split (default 50) |
| `--no-headings` | Do not start chunks with their heading path |
| `--index FILE` | Keep the index in this SQLite file, so later runs only process changed files. Always use the same embedder and chunk settings with one file: with others, or without `--embedder`, it is rebuilt and its embeddings are lost |
| `--embedder MODEL` | Embedding model for vector and hybrid search, e.g. `bge-m3` in Ollama |
| `--embedder-url URL` | OpenAI-compatible server for `--embedder`: a URL, or `openai` or `ollama` (default: Ollama on this machine). `openai` reads the key from `OPENAI_API_KEY`, which is not sent to any other server |
| `--embedder-key-env NAME` | Environment variable with the API key for `--embedder-url`, for other servers that need one. Pass the variable's name, not the key |
| `--fusion FUSION` | How hybrid search combines keywords and vectors: `score` (weighted score fusion, default and recommended) or `rrf` (reciprocal rank fusion). See [How hybrid scores](../guides/search.md#how-hybrid-scores) |
| `--keyword-weight W` | Weight of keyword matches in hybrid search (default 0.3, with `rrf` 1) |
| `--reranker MODEL` | Rerank results with this cross-encoder, e.g. `BAAI/bge-reranker-v2-m3` (needs the `local` extra) |

`PATH` is one folder or file; for several, use the [Python API](../guides/sources.md). `marksift --version` prints the version, and `marksift COMMAND --help` lists the options.

Errors go to stderr with exit code 2. A search without matches is not an error and exits with 0.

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
| `--filter FILTER` | `KEY=VALUE` or a JSON object, e.g. `'{"tags": {"any": ["a", "b"]}}'` (repeatable). `KEY=VALUE` compares with text; use JSON for numbers and booleans: `'{"version": 2}'` |
| `--mode MODE` | `keyword`, `vector` or `hybrid` (default: hybrid with `--embedder`) |
| `--full` | Show the full chunk text |

Quote phrases for exact matches: `marksift search docs '"ERR_402"'`.

## `marksift eval`

`QUESTIONS` is a YAML or JSON file with questions and the text that answers them, as described in [Measuring quality](../guides/evaluation.md). The command prints recall@k and MRR, with an embedder for keyword, vector and hybrid search side by side.

| Option | Meaning |
|---|---|
| `-k N` | Results per question (default 5) |
| `--mode MODE` | Measure only `keyword`, `vector` or `hybrid` |
| `--by LABEL` | Also split the results by this label (repeatable). Questions without it are shown as `(none)` |
| `--failures` | List the questions whose evidence was not found, by the measured mode or, with several, by hybrid search |
| `--min-recall R` | Exit with 1 if recall@k is below `R` (0 to 1), for the same mode as `--failures`. For CI |

It warns on stderr about evidence that is in no chunk the question's `filters` allow, usually a typo in the questions. Low scores don't change the exit code unless you set `--min-recall`.

## `marksift mcp`

| Option | Meaning |
|---|---|
| `--max-results N` | Cap on results per search (default 10) |
| `--filter FILTER` | Hide everything that does not match, as for `search` (repeatable) |
| `--no-outline` | Leave out the `outline` tool |
| `--refresh-interval SECONDS` | Pick up changed files before a tool call at most this often (default 30; 0 checks before every call) |
| `--no-instructions` | Send no usage instructions to the client |

See [MCP server](../guides/mcp.md).
