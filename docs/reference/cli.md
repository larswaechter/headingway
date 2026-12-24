# CLI

The `headingway` command inspects and searches a folder or file, measures search quality, and serves it over MCP. None of the commands needs a language model.

```sh
headingway info PATH                 # documents, chunks and metadata in the index
headingway chunks PATH               # list the stored chunks
headingway check PATH                # find problems in your docs, such as broken frontmatter
headingway search PATH QUERY         # show what a query finds, with scores
headingway eval PATH QUESTIONS       # measure how often search finds the answers
headingway log FILE                  # show the weakest searches of a search log
headingway mcp PATH                  # serve search, outline and read to MCP clients
```

## Common options

All commands except `log` accept these:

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
| `--fusion FUSION` | How hybrid search combines keywords and vectors: `score` (weighted score fusion, default and recommended) or `rrf` (reciprocal rank fusion). See [Hybrid scoring](../guides/search.md#hybrid-scoring) |
| `--keyword-weight W` | Weight of keyword matches in hybrid search (default 0.3, with `rrf` 1) |
| `--reranker MODEL` | Rerank results with this cross-encoder, e.g. `BAAI/bge-reranker-v2-m3` (needs the `local` extra) |

`PATH` is one folder or file; for several, use the [Python API](../guides/sources.md). `headingway --version` prints the version, and `headingway COMMAND --help` lists the options.

Errors go to stderr with exit code 2. A search without matches is not an error and exits with 0.

## `headingway info`

Counts of documents, sections, chunks and tokens, the store and embedder, files that were skipped, and the metadata fields with their most common values. Useful to see which [filters](../guides/filters.md) you can use.

## `headingway chunks`

| Option | Meaning |
|---|---|
| `--document NAME` | Only chunks of this document |
| `--full` | Show the full chunk text |

## `headingway check`

Finds problems in the docs themselves:

| Problem | Why it matters |
|---|---|
| Files and folders not indexed: not readable, not UTF-8, or symbolic links that lead nowhere or outside the folder | Search cannot find them |
| Broken frontmatter: invalid YAML, or no closing `---` | It is ignored, and [filters](../guides/filters.md) on its fields hide the document |
| Documents without text, such as only a heading | Search cannot find them |
| Sections of more than 4 chunks, about 2,000 tokens by default | A citation points to the whole section. Subheadings make it more precise |
| Repeated headings in a document, below the same parent heading | Readers and models cannot tell these sections apart by their headings |

| Option | Meaning |
|---|---|
| `--all` | List everything found, not only the first 10 per problem |

The exit code is 1 if files or folders were not indexed or frontmatter is broken, so you can run it in the CI of your docs. The other problems are hints and don't change it.

## `headingway search`

| Option | Meaning |
|---|---|
| `-k`, `--limit N` | Number of results (default 5) |
| `--filter FILTER` | `KEY=VALUE` or a JSON object, e.g. `'{"tags": {"any": ["a", "b"]}}'` (repeatable). `KEY=VALUE` compares with text; use JSON for numbers and booleans: `'{"version": 2}'` |
| `--mode MODE` | `keyword`, `vector` or `hybrid` (default: hybrid with `--embedder`) |
| `--full` | Show the full chunk text |

Quote phrases for exact matches: `headingway search docs '"ERR_402"'`. If the query starts with a dash, put `--` before the folder and the query: `headingway search -- docs --verbose`.

## `headingway eval`

`QUESTIONS` is a YAML or JSON file with questions and the text that answers them, as described in [Evaluation](../guides/evaluation.md). The command prints recall@k and MRR, with an embedder for keyword, vector and hybrid search side by side.

| Option | Meaning |
|---|---|
| `-k N` | Results per question (default 5) |
| `--mode MODE` | Measure only `keyword`, `vector` or `hybrid` |
| `--by LABEL` | Also split the results by this label (repeatable). Questions without it are shown as `(none)` |
| `--failures` | List the questions whose evidence was not found, by the measured mode or, with several, by hybrid search |
| `--min-recall R` | Exit with 1 if recall@k is below `R` (0 to 1), for the same mode as `--failures`. For CI |

It warns on stderr about evidence that is in no chunk the question's `filters` allow, usually a typo in the questions. Low scores don't change the exit code unless you set `--min-recall`.

## `headingway log`

`FILE` is a JSON Lines file written by [`SearchLog`](../guides/observability.md#search-log). The command lists the searches with no results first, then those with the lowest scores.

| Option | Meaning |
|---|---|
| `-n N` | Number of searches (default 10). A log with several search modes gives this many for each |
| `--yaml` | Print them as a draft of a questions file for `headingway eval`, always in UTF-8. See [Draft questions from a search log](../guides/evaluation.md#draft-questions-from-a-search-log) |

## `headingway mcp`

| Option | Meaning |
|---|---|
| `--max-results N` | Cap on results per search (default 10) |
| `--filter FILTER` | Hide everything that does not match, as for `search` (repeatable) |
| `--no-outline` | Leave out the `outline` tool |
| `--refresh-interval SECONDS` | Pick up changed files before a tool call at most this often (default 30; 0 checks before every call) |
| `--no-instructions` | Send no usage instructions to the client |

See [MCP server](../guides/mcp.md).
