# Troubleshooting

Start with the command line, which shows what is in the index without a model:

```sh
headingway info docs                        # documents, metadata fields, skipped files
headingway check docs                       # files and sections with problems
headingway chunks docs --document setup.md  # how a file was split
headingway search docs "reset the hub"      # what a query finds
```

## Search finds nothing

- **A filter hides everything.** `{"audience": "public"}` only matches files with that field. `headingway info` lists the fields in your docs.
- **The type differs.** `version: 2` in frontmatter is a number, so `{"version": "2"}` does not match it. See [Operators](guides/filters.md#operators).
- **The query contains quotes.** Quoted words must appear in the text. Remove the quotes.
- **Keyword search needs the same word form:** "refund" does not find "Refunds". Add an [embedder](guides/search.md#embedders).
- **The file is not in the index.** Only `.md` files are read by default; [convert other formats](guides/sources.md#other-file-formats) first. [`headingway check`](reference/cli.md#headingway-check) lists files that could not be read, and so does `index.info().skipped`.

## New content does not show up

- Call `refresh()`; there is no file watcher.
- `TextSource` keeps the texts it was given. For changing content, use [your own source](guides/sources.md#custom-sources).

## `EmbeddingError`

- **Could not reach the server:** check that it runs and that `base_url` ends in `/v1`, as in `http://localhost:11434/v1` for Ollama.
- **404 with Ollama:** the model is not there yet; run `ollama pull` with its name.
- **401 from OpenAI:** set `OPENAI_API_KEY` or pass `api_key`.
- **The dimensions differ:** the server now returns other vectors under the same model name. Delete the index file, or use a new one.
- **The server redirects:** headingway does not follow redirects, because the API key would go to the other address. Use the address from the error message as `base_url`, without `/embeddings`.

After a failed refresh, the index stays as it was:

- **In the same process,** call `refresh()` again. Texts that were already embedded are not embedded again.
- **After a restart,** your app answers from [an index file with the same settings](guides/web-app.md#keep-the-index-up-to-date) and warns "using the index from the last run". The next refresh embeds the unsaved texts again.
- **In a session,** hybrid searches [fall back to keywords](guides/observability.md#detect-embedder-outages) while the embedder is down.

## Index file errors

- **"exists but is not a headingway index file, or is damaged":** `index_path` points to another file, or to a broken index. headingway does not touch it. Choose another path, or delete the file if it is an old index; the next refresh builds it again.
- **"database is locked":** another process is writing to the file. Give [each process its own](guides/web-app.md#multiple-processes).
- **"The sources have no documents, but the index has …":** the folder is empty, for example because a drive is not mounted. The index keeps its content. If you removed the docs on purpose, delete the index file.
- **Everything is embedded again:** this happens when the embedder's model name or prefixes or `include_headings` changed, and after some headingway upgrades. The command line and your app must use the same settings to share a file.

## Search is slow

- With an embedder, install the `fast` extra: vector search is many times faster with numpy.
- A [reranker](guides/reranking.md) reads 20 candidates per search. Lower `rerank_candidates`, or run it on a GPU.
- The first search builds the index. Call `refresh()` when your app starts, and use `index_path` so later starts are fast.

## Wrong or incomplete answers

- **It does not search, or only once:** use `DEFAULT_INSTRUCTIONS`. Small local models rarely search again: use hybrid search, and try `outline_tool=False`.
- **It searched, but the answer is wrong:** look at `session.trace` and what the tools returned. If the right section is missing there, [tune the search](guides/tuning.md), starting with more results; if it is there, the problem is the model or the prompt.
- **Follow-up questions in a chat go wrong:** with `context()`, pass `history` or rewrite the question. See [Follow-up questions](guides/context.md#follow-up-questions).
- To measure instead of guess, see [Evaluation](guides/evaluation.md).
